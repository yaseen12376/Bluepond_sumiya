"""GPU guard: keep each model wholly where it was planned on the 4 GB card (written 11 Nov 2026, wired in 14 Nov).

Measured on this laptop (RTX 3050 Ti, 4 GB): qwen3.5:4b at 32/34 GPU layers answers a call in about 12 s. When other
apps held VRAM, Ollama placed it at 16/34 layers (25 s per call) or 5/34 (181 s). So before each GPU job the GPU lane
(`Runner._gpu_room` in services/jobs.py) calls `ensure(job.model)`:

1. other Ollama models are unloaded and their VRAM released (the provider's `ensure_only`). A copy of this model that
   is resident at another placement, or was left loaded by another process, is unloaded too: its own compute buffers,
   which /api/ps does not report, would read as another app's memory;
2. if free VRAM is below what the model's planned GPU_LAYERS step needs, the apps on GPU_AUTOCLOSE (game launchers and
   overlays, which the user agreed may be closed automatically) are closed: a window close, then after 5 s a
   terminate. Only as many as the shortfall needs are closed, and none when closing all of them could not cover it.
   Each close writes a `gpu.app_closed` audit event with no claim id. Without GPU_AUTOCLOSE only the main checkout's
   server closes apps; a worktree server (a side session's) lists them and waits;
3. if memory is still short, the job waits ("Waiting for GPU memory"), listing the other holders by name and MB, and
   checks again every 10 s. "Run anyway (slower)" in the header's GPU panel (api/system.py) lets the current batch run
   with Ollama's own placement, and so does a wait longer than GPU_WAIT_MAX_S (180 s by default; 0 waits for the
   click). The override lasts until the GPU queue runs dry (`end_batch`).

Never closed, even when listed: Windows processes, Ollama, Python and Node (this app and the other servers), Claude,
code editors and terminals. Any other holder is only listed; an administrator can close it with a click
(api/system.py). Nothing here concludes anything about an app: it only frees memory. GPU_GUARD=off turns it off.

Free VRAM comes from nvidia-smi. Per-process numbers come from the `GPU Process Memory` performance counters, because
nvidia-smi shows N/A per process on a WDDM laptop; both work without admin rights. psutil names the processes.
"""
from __future__ import annotations

import logging
import os
import re
import subprocess
import threading
import time
from collections import deque
from dataclasses import dataclass, field

import httpx

from app import gpu_lock
from app.config import settings

log = logging.getLogger("gpu")

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
SMI = ["nvidia-smi", "--query-gpu=memory.total,memory.used,memory.free", "--format=csv,noheader,nounits"]
COUNTER_PS = ("(Get-Counter '\\GPU Process Memory(*)\\Dedicated Usage' -ErrorAction SilentlyContinue).CounterSamples | "
              "ForEach-Object { $_.InstanceName + '=' + [int64]$_.CookedValue }")
_INSTANCE = re.compile(r"pid_(\d+)_luid_(0x[0-9a-f]+_0x[0-9a-f]+)_phys_\d+\s*=\s*(\d+)", re.I)
MARGIN_MB = 150  # the same headroom the provider's placement check keeps (providers/ollama.py)
OURS_OVERHEAD_MB = 110  # CUDA context and buffers of a loaded runner that /api/ps does not count
POLL_S = 10.0
CLOSE_WAIT_S = 5.0
LIST_MIN_MB = 1  # holders below this are not worth listing (an idle overlay holds a few KB)
WAIT_MAX_S = 180.0  # default for GPU_WAIT_MAX_S

DEFAULT_AUTOCLOSE = ["EpicGamesLauncher", "EOSOverlayRenderer-Win64-Shipping", "steam", "steamwebhelper", "Discord",
                     "NVIDIA Overlay", "NVIDIA Share", "Battle.net", "EADesktop", "UbisoftConnect", "GalaxyClient",
                     "RiotClientServices", "Overwolf"]
# helper processes that belong to a listed launcher: they hold its web view's GPU memory under their own name
HELPERS = {"epicwebhelper": "epicgameslauncher", "battle.net helper": "battle.net", "uplaywebcore": "ubisoftconnect",
           "upc": "ubisoftconnect", "galaxyclient helper": "galaxyclient", "riotclientux": "riotclientservices",
           "riotclientuxrender": "riotclientservices", "overwolfbrowser": "overwolf", "eabackgroundservice": "eadesktop",
           "qtwebengineprocess": None}

WINDOWS = {"system", "system idle process", "idle", "registry", "secure system", "memory compression", "smss", "csrss",
           "wininit", "winlogon", "services", "lsass", "lsaiso", "svchost", "dwm", "explorer", "fontdrvhost", "sihost",
           "taskhostw", "ctfmon", "runtimebroker", "shellexperiencehost", "startmenuexperiencehost", "shellhost",
           "searchhost", "searchapp", "searchui", "searchindexer", "textinputhost", "lockapp", "logonui", "conhost",
           "audiodg", "spoolsv", "wudfhost", "dllhost", "applicationframehost", "systemsettings", "securityhealthsystray",
           "securityhealthservice", "msmpeng", "nissrv", "smartscreen", "dashost", "werfault", "wermgr", "useroobebroker",
           "widgets", "widgetservice", "phoneexperiencehost", "crossdeviceresume", "msedgewebview2", "gamebar",
           "gamebarftserver", "gameinputsvc", "nvcontainer", "nvdisplay.container", "nvsphelper64", "nvidia web helper",
           "igfxem", "igfxcuiservice", "igfxext", "intelcphdcpsvc", "mpdefendercoreservice", "trustedinstaller"}
APP = {"ollama", "ollama app", "ollama_llama_server", "python", "pythonw", "py", "node", "uvicorn"}
EDITORS = {"code", "code - insiders", "cursor", "windsurf", "devenv", "rider64", "idea64", "pycharm64", "webstorm64",
           "clion64", "goland64", "datagrip64", "fleet", "notepad", "notepad++", "sublime_text", "zed", "nvim", "vim",
           "gvim", "atom", "emacs"}
TERMINALS = {"windowsterminal", "wt", "openconsole", "cmd", "powershell", "pwsh", "powershell_ise", "bash", "mintty",
             "git-bash", "sh", "alacritty", "wezterm", "wezterm-gui", "hyper", "tabby", "conemu", "conemu64", "kitty",
             "warp", "terminal"}


def _env_list(name: str, default: list[str]) -> list[str]:
    raw = os.environ.get(name)
    return default if raw is None else [x.strip() for x in raw.split(",") if x.strip()]


def enabled() -> bool:
    return os.environ.get("GPU_GUARD", "on").strip().lower() not in ("off", "0", "false", "no")


def autoclose_names() -> set[str]:
    """Apps the guard may close on its own. GPU_AUTOCLOSE lists them (empty: none). Without it the main checkout's
    server uses DEFAULT_AUTOCLOSE and a worktree server closes nothing: side sessions never close the user's apps."""
    return {base(n) for n in _env_list("GPU_AUTOCLOSE", DEFAULT_AUTOCLOSE if gpu_lock.IS_MAIN else [])}


def wait_max_s() -> float:
    """How long a GPU job waits for memory before it runs anyway with Ollama's own placement (GPU_WAIT_MAX_S; 0 waits
    until someone clicks Run anyway). Processing never stalls for good because nobody is watching."""
    try:
        return max(0.0, float(os.environ.get("GPU_WAIT_MAX_S", WAIT_MAX_S)))
    except ValueError:
        return WAIT_MAX_S


def base(name: str | None) -> str:
    """Process name as matched here: lower case, without ".exe"."""
    n = (name or "").strip().lower()
    return n[:-4] if n.endswith(".exe") else n


def protected(name: str | None) -> bool:
    n = base(name)
    return (not n or n in WINDOWS or n in APP or n in EDITORS or n in TERMINALS or n.startswith(("claude", "python"))
            or n.startswith("ollama"))


def autoclose_match(name: str | None) -> str | None:
    """The listed app a process belongs to (itself, or a launcher whose helper it is), or None."""
    n = base(name)
    if protected(n):
        return None
    listed = autoclose_names()
    if n in listed:
        return n
    owner = HELPERS.get(n)
    return owner if owner and owner in listed else None


# ---------------------------------------------------------------- readings
def card() -> dict | None:
    """Total, used and free MB from nvidia-smi, or None (no NVIDIA driver, or the card did not answer)."""
    try:
        out = subprocess.run(SMI, capture_output=True, text=True, timeout=8, creationflags=NO_WINDOW).stdout.strip()
        total, used, free = (int(float(x)) for x in out.splitlines()[0].split(","))
        return {"total_mb": total, "used_mb": used, "free_mb": free}
    except Exception:  # noqa: BLE001
        return None


def parse_counters(text: str, used_mb: int | None = None) -> dict[int, int]:
    """`pid_N_luid_X_phys_0=bytes` lines -> {pid: MB} on one adapter. A laptop lists the Intel and NVIDIA adapters by
    LUID; the NVIDIA one is the adapter whose total is closest to nvidia-smi's used memory (else the largest)."""
    by: dict[str, dict[int, int]] = {}
    for m in _INSTANCE.finditer(text or ""):
        pid, luid, b = int(m.group(1)), m.group(2).lower(), int(m.group(3))
        by.setdefault(luid, {})
        by[luid][pid] = by[luid].get(pid, 0) + b
    if not by:
        return {}

    def total(k: str) -> float:
        return sum(by[k].values()) / 2**20

    if used_mb is not None:
        luid = min(by, key=lambda k: (abs(total(k) - used_mb), -total(k)))
    else:
        luid = max(by, key=total)
    return {pid: round(b / 2**20) for pid, b in by[luid].items()}


def process_vram(used_mb: int | None = None) -> dict[int, int] | None:
    """{pid: MB of dedicated GPU memory}, or None when the counters could not be read."""
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", COUNTER_PS], capture_output=True,
                             text=True, timeout=20, creationflags=NO_WINDOW).stdout
    except Exception:  # noqa: BLE001
        return None
    return parse_counters(out, used_mb)


def ollama_ps() -> list[dict]:
    from app.vision.providers.ollama import _get  # the provider's kept-alive connection

    try:
        return _get(f"{settings.ollama_url}/api/ps", timeout=5).json().get("models", []) or []
    except (httpx.HTTPError, ValueError):
        return []


def _names(pids) -> dict[int, dict]:
    """pid -> {name, parent} for the pids that still exist."""
    import psutil

    out = {}
    for pid in pids:
        try:
            p = psutil.Process(pid)
            par = p.parent()
            out[pid] = {"name": p.name(), "parent": par.name() if par else None}
        except psutil.Error:
            continue
    return out


def holders(c: dict | None = None, vram: dict[int, int] | None = None) -> list[dict]:
    """Processes holding GPU memory, biggest first: {pid, name, mb, kind}. kind: "auto" (a listed launcher or overlay,
    closed when memory is short), "protected" (never closed) or "click" (an administrator may close it)."""
    c = c if c is not None else card()
    vram = vram if vram is not None else process_vram((c or {}).get("used_mb"))
    if not vram:
        return []
    named = _names([p for p, mb in vram.items() if mb >= LIST_MIN_MB])
    out = []
    for pid, info in named.items():
        name = re.sub(r"\.exe$", "", info["name"], flags=re.I)
        app = autoclose_match(name)
        kind = "protected" if protected(name) else ("auto" if app else "click")
        out.append({"pid": pid, "name": name, "mb": vram[pid], "kind": kind, "app": app})
    return sorted(out, key=lambda h: (-h["mb"], h["name"].lower()))


def need_steps(model: str | None) -> tuple[int, int] | None:
    """(MB for the planned placement, MB for the lowest forced step), margins included, or None if none is planned.
    Below the lowest GPU_LAYERS step Ollama places the model itself, part of it on the CPU (several times slower)."""
    ladder = settings.gpu_layers.get(model or "")
    if not ladder or not ladder[0][1]:
        return None
    return ladder[0][1] + MARGIN_MB, min(n for _, n in ladder if n) + MARGIN_MB


def need_mb(model: str | None) -> int | None:
    """VRAM the model's planned placement needs (GPU_LAYERS first step plus the margin), or None if none is planned."""
    steps = need_steps(model)
    return steps[0] if steps else None


def planned_layers(model: str | None) -> int | None:
    ladder = settings.gpu_layers.get(model or "")
    return ladder[0][0] if ladder else None


def free_for_model(c: dict | None, loaded: list[dict] | None = None) -> int | None:
    """What the card would have free with every Ollama model unloaded: total minus what other apps hold."""
    if not c:
        return None
    loaded = ollama_ps() if loaded is None else loaded
    ours = sum((m.get("size_vram") or 0) / 2**20 + OURS_OVERHEAD_MB for m in loaded)
    return int(c["total_mb"] - max(0.0, c["used_mb"] - ours))


def unload_others(model: str) -> None:
    """Every other Ollama model out, with its VRAM released (the provider waits for /api/ps, then for nvidia-smi), so
    the reading taken next is not a model on its way out."""
    from app.vision.providers.ollama import provider

    provider.ensure_only(model)


# ---------------------------------------------------------------- closing apps
def _post_close(pids: set[int]) -> int:
    """Ask every top-level window of these processes to close (WM_CLOSE, what a click on X or `taskkill` sends)."""
    if os.name != "nt" or not pids:
        return 0
    import ctypes
    from ctypes import wintypes

    user32 = ctypes.windll.user32
    found: list = []
    proto = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, _lp):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids:
            found.append(hwnd)
        return True

    user32.EnumWindows(proto(cb), 0)
    for h in found:
        user32.PostMessageW(h, 0x0010, 0, 0)  # WM_CLOSE
    return len(found)


def close_app(pid: int, *, expect_name: str | None = None, auto: bool, wait_s: float = CLOSE_WAIT_S) -> dict:
    """Close one app: a window close to it (and its helpers), then after `wait_s` a terminate of what is left.
    Refuses protected processes, and a pid whose name changed since it was listed (pids are reused)."""
    import psutil

    try:
        p = psutil.Process(pid)
        name = re.sub(r"\.exe$", "", p.name(), flags=re.I)
    except psutil.Error:
        return {"pid": pid, "name": expect_name, "how": "gone", "ok": True}
    if expect_name and base(name) != base(expect_name):
        return {"pid": pid, "name": name, "how": "refused", "ok": False, "error": "A different app now has that process id"}
    if protected(name):
        return {"pid": pid, "name": name, "how": "refused", "ok": False, "error": "This process is never closed"}
    group = [p]
    try:
        for ch in p.children(recursive=True):
            try:
                cn = ch.name()
            except psutil.Error:
                continue
            # an automatic close takes the launcher's own helpers only: never a game it started
            if not protected(cn) and (not auto or autoclose_match(cn)):
                group.append(ch)
    except psutil.Error:
        pass
    windows = _post_close({x.pid for x in group})
    _gone, alive = psutil.wait_procs(group, timeout=wait_s)
    how = "closed"
    if alive:
        for x in alive:
            try:
                x.terminate()
            except psutil.Error:
                pass
        _gone, alive = psutil.wait_procs(alive, timeout=3)
        how = "terminated" if not alive else "failed"
    return {"pid": pid, "name": name, "how": how, "ok": how != "failed", "windows": windows, "processes": len(group),
            **({"error": "The app did not exit (access denied?)"} if how == "failed" else {})}


def _audit(result: dict, *, user=None, auto: bool, extra: dict | None = None) -> None:
    from app.db import SessionLocal
    from app.services import audit

    try:
        with SessionLocal() as db:
            audit.record(db, "gpu.app_closed", user=user, entity="process", entity_id=str(result.get("name"))[:60],
                         actor="GPU guard", reason=("Freed GPU memory for the local model" if auto else "Closed by an administrator"),
                         after={**{k: result.get(k) for k in ("name", "pid", "how", "windows", "processes")}, "auto": auto,
                                **(extra or {})})
            db.commit()
    except Exception:  # noqa: BLE001  (the close happened; a failed audit write is logged, not raised)
        log.exception("could not write the gpu.app_closed audit event")


# ---------------------------------------------------------------- lane state
_lock = threading.Lock()
_closed: deque = deque(maxlen=30)
_seq = [0]


@dataclass
class State:
    state: str = "idle"  # idle | ok | waiting | override | unknown ("off" is reported by status() when disabled)
    model: str | None = None
    free_mb: int | None = None
    need_mb: int | None = None
    since: float | None = None
    checked_at: float | None = None
    holders: list[dict] = field(default_factory=list)
    message: str | None = None
    override_by: str | None = None
    override: bool = False
    override_why: str | None = None  # "click" (Run anyway) | "timeout" (waited GPU_WAIT_MAX_S)
    fallback: bool = False  # running at a lower GPU_LAYERS step than planned (a few seconds slower, all on the GPU)


STATE = State()
_holders_cache: dict = {"at": 0.0, "value": []}


def _note_close(result: dict, mb: int | None, auto: bool, by: str | None) -> dict:
    with _lock:
        _seq[0] += 1
        item = {"id": _seq[0], "at": time.time(), "name": result.get("name"), "pid": result.get("pid"), "mb": mb,
                "how": result.get("how"), "auto": auto, "by": by}
        _closed.append(item)
    return item


def recent_closes() -> list[dict]:
    with _lock:
        return [dict(c) for c in _closed]


def cached_holders(max_age: float = 8.0) -> list[dict]:
    if time.time() - _holders_cache["at"] > max_age:
        _holders_cache.update(at=time.time(), value=holders())
    return _holders_cache["value"]


@dataclass
class Verdict:
    ok: bool
    free_mb: int | None = None
    need_mb: int | None = None
    closed: list[dict] = field(default_factory=list)
    holders: list[dict] = field(default_factory=list)
    reason: str = ""
    override: bool = False


_UNSET = object()


def _override_on() -> bool:
    with _lock:
        return STATE.override


def _auto_running() -> bool:
    """Whether any app on the close-automatically list runs at all (process names only: no counter read)."""
    if not autoclose_names():
        return False
    import psutil

    for p in psutil.process_iter(["name"]):
        if autoclose_match(p.info.get("name")):
            return True
    return False


def _make_room(free: int, target: int, hs: list[dict], model: str, need: int) -> tuple[int, list[dict]]:
    """Close listed apps, biggest first, until `target` MB are free. Only when closing all of them reaches it."""
    cands = [h for h in hs if h["kind"] == "auto"]
    closed: list[dict] = []
    if not cands or free + sum(h["mb"] for h in cands) < target:
        return free, closed
    for h in cands:
        r = close_app(h["pid"], expect_name=h["name"], auto=True)
        item = _note_close(r, h["mb"], True, None)
        _audit(r, auto=True, extra={"mb": h["mb"], "free_mb_before": free, "need_mb": need, "model": model})
        closed.append({**r, "mb": h["mb"], "id": item["id"]})
        log.warning("gpu guard: %s %s (%s MB) to make room for %s", r["how"], r["name"], h["mb"], model)
        free = _settle(free)
        if free >= target:
            break
    return free, closed


def ensure(model: str | None) -> Verdict:
    """Before a GPU job: make room for `model` on the GPU, or say why not (the lane then waits).

    The card fits the planned (first) GPU_LAYERS step: go. It fits a lower step: go as well, after closing listed apps
    if that reaches the planned step (the provider picks the step; a lower one is a few seconds slower per call, all on
    the GPU). It fits no step: close listed apps if that is enough, else wait until there is room, someone clicks Run
    anyway, or GPU_WAIT_MAX_S passes.

    A resident copy of the model is unloaded first, so the card is measured without its compute buffers (which /api/ps
    does not report), when another process left it loaded, or when a new batch starts and it sits below its planned
    step. Within a batch a copy at a lower step (or at Ollama's own placement during a Run anyway) keeps running: no
    reload on every job."""
    if not enabled() or not model:
        return Verdict(ok=True, reason="guard off")
    steps = need_steps(model)
    if steps is None:
        return Verdict(ok=True, reason="no planned placement")
    full, least = steps
    from app.vision.providers.ollama import GPU_LOCK, provider

    closed: list[dict] = []
    others: list[dict] = []
    with _lock:
        fresh = STATE.state == "idle"  # the first job since the GPU queue ran dry (or since the server started)
    with GPU_LOCK:  # never between another thread's model call and its answer
        unload_others(model)
        resident = any(m.get("name") == model for m in ollama_ps())
        placed = provider._placed.get(model, _UNSET) if resident else _UNSET
        if resident and placed == planned_layers(model):
            _set(State(state="ok", model=model, need_mb=full, checked_at=time.time()))
            return Verdict(ok=True, need_mb=full, reason="resident as planned")
        on_step = resident and placed is not _UNSET and placed is not None  # ours, at a lower forced step
        keep = (on_step and not fresh) or (resident and placed is None and _override_on())
        if resident and not keep:
            _unload(model)
            resident = on_step = False
        c = card()
        if c is None:
            _set(State(state="unknown", model=model, need_mb=full, checked_at=time.time(), message="nvidia-smi did not answer"))
            return Verdict(ok=True, need_mb=full, reason="no card reading")
        free = free_for_model(c)  # a resident copy of the model counts as free
        if free < full:
            short = free < least and not resident  # no step fits: the job would wait
            if short or _auto_running():
                hs = holders(c)
                _holders_cache.update(at=time.time(), value=hs)
                target = full if free + sum(h["mb"] for h in hs if h["kind"] == "auto") >= full else least
                if target == full or short:
                    free, closed = _make_room(free, target, hs, model, full)
                others = [h for h in hs if h["pid"] not in {x["pid"] for x in closed} and h["kind"] != "protected"]
        if on_step and free >= full:
            _unload(model)  # room for the planned step again: the next load goes there
    if resident or free >= least:
        _set(State(state="ok", model=model, free_mb=free, need_mb=full, checked_at=time.time(),
                   fallback=free < full, holders=others[:8]))
        return Verdict(ok=True, free_mb=free, need_mb=full, closed=closed, holders=others,
                       reason="fits" if free >= full else "fits a lower step")
    msg = f"Waiting for GPU memory: {free:,} MB free, {least:,} MB needed"
    with _lock:
        override, by, why = STATE.override, STATE.override_by, STATE.override_why
        since = STATE.since if STATE.state in ("waiting", "override") and STATE.since else time.time()
    limit = wait_max_s()
    if not override and limit and time.time() - since >= limit:
        override, by, why = True, None, "timeout"
        log.warning("gpu guard: %s waited %.0f s for %s MB; running with Ollama's own placement", model,
                    time.time() - since, least)
    _set(State(state="override" if override else "waiting", model=model, free_mb=free, need_mb=least, since=since,
               checked_at=time.time(), holders=others[:8], message=msg, override=override, override_by=by,
               override_why=why))
    return Verdict(ok=override, free_mb=free, need_mb=least, closed=closed, holders=others, reason=msg, override=override)


def _settle(before: int) -> int:
    """Free MB once a closed app's memory is released (polled briefly)."""
    free = before
    for _ in range(6):
        time.sleep(0.5)
        free = free_for_model(card()) or free
        if free > before:
            break
    return free


def _unload(model: str) -> None:
    """Unload `model` and wait until its VRAM reads as released; its next load picks the placement step that fits."""
    from app.vision.providers.ollama import provider

    try:
        provider._unload([model])
    except (httpx.HTTPError, ValueError):
        pass
    provider._placed.pop(model, None)


def _set(s: State) -> None:
    global STATE
    with _lock:
        if s.state not in ("waiting", "override"):
            s.override, s.override_by, s.override_why = STATE.override, STATE.override_by, STATE.override_why
        STATE = s


def run_anyway(by: str | None) -> dict:
    """Let the current batch run without waiting (Ollama places the model itself, slower)."""
    with _lock:
        STATE.override, STATE.override_by, STATE.override_why = True, by, "click"
        if STATE.state == "waiting":
            STATE.state = "override"
    return status(include_holders=False)


def end_batch() -> None:
    """The GPU queue ran dry: an override lasts for one batch only."""
    with _lock:
        STATE.override, STATE.override_by, STATE.override_why = False, None, None
        if STATE.state in ("waiting", "override", "ok"):
            STATE.state = "idle"


def manual_close(pid: int, name: str, user) -> dict:
    """An administrator's click on Close for one listed app (api/system.py checks the role and the origin)."""
    hs = cached_holders(max_age=0)
    h = next((x for x in hs if x["pid"] == pid), None)
    if h is None:
        return {"ok": False, "how": "refused", "error": "That app no longer holds GPU memory"}
    if h["kind"] == "protected":
        return {"ok": False, "how": "refused", "error": "This process is never closed"}
    r = close_app(pid, expect_name=name, auto=False)
    if r.get("how") != "refused":
        _note_close(r, h["mb"], False, getattr(user, "name", None))
        _audit(r, user=user, auto=False, extra={"mb": h["mb"]})
    _holders_cache["at"] = 0.0
    return r


def status(include_holders: bool = True) -> dict:
    """What the header chip and its GPU panel show. Without holders it reads no counters (cheap: /api/health)."""
    with _lock:
        s = STATE
        out = {"state": s.state if enabled() else "off", "model": s.model, "free_mb": s.free_mb, "need_mb": s.need_mb,
               "since": s.since, "checked_at": s.checked_at, "message": s.message, "override": s.override,
               "override_by": s.override_by, "override_why": s.override_why, "fallback": s.fallback,
               "planned_layers": planned_layers(s.model or settings.model_text), "enabled": enabled(),
               "wait_max_s": wait_max_s()}
        waiting_holders = list(s.holders)
    out["closed"] = recent_closes()
    if include_holders:
        out["holders"] = [h for h in cached_holders() if h["kind"] != "protected" or h["mb"] >= 64]
    else:
        out["holders"] = waiting_holders
    names = autoclose_names()
    out["autoclose"] = sorted(names)
    out["auto_close"] = bool(names)
    return out
