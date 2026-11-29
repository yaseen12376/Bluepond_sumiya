"""Local model provider (Ollama). One GPU lane: calls are serialised process-wide because the
laptop GPU has 4 GB and can hold one model at a time.

Sampling is fixed per task (temperature 0 by default, a seed, no presence/repeat penalty) so the same file gives the
same answer on re-run, which an audit trail needs; the model's own Modelfile defaults (qwen3.5 ships presence_penalty
1.5, which pushes extraction away from copying printed text) are always overridden. num_ctx stays constant, because a
different context size makes Ollama reload the model. A cut-off or broken JSON answer is salvaged field by field
(`salvage_json`) instead of being re-sent unchanged."""
from __future__ import annotations

import base64
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

import httpx

from app import checkpoints, gpu_lock
from app.config import settings

GPU_LOCK = threading.Lock()  # one call at a time in this process; app/gpu_lock.py coordinates across processes
_UNSET = object()  # no placement known for a model (`_placed`), unlike None: loaded at Ollama's own placement
# Ollama's server log: "loading model via llama-server" model=<weights>, then "offloaded 32/34 layers to GPU"
_LOADING = re.compile(rb'loading model via llama-server" model=(\S+)')
_OFFLOAD = re.compile(rb"offloaded (\d+)/(\d+) layers to GPU")
LOG_TAIL = 4 << 20


def ollama_log() -> Path | None:
    """Ollama's server log: OLLAMA_LOG, else where Ollama writes it on Windows (%LOCALAPPDATA%/Ollama) or elsewhere
    (~/.ollama/logs)."""
    env = os.environ.get("OLLAMA_LOG", "").strip()
    cands = [Path(env)] if env else []
    if os.environ.get("LOCALAPPDATA"):
        cands.append(Path(os.environ["LOCALAPPDATA"]) / "Ollama" / "server.log")
    cands.append(Path.home() / ".ollama" / "logs" / "server.log")
    return next((c for c in cands if c.is_file()), None)


class ProviderError(RuntimeError):
    pass


def call_stats(j: dict, wall_s: float) -> dict:
    """Per-call numbers from Ollama's response: where the time went and whether the output was cut off."""
    def sec(k: str) -> float:
        return round((j.get(k) or 0) / 1e9, 2)

    out_tok, gen_s = j.get("eval_count") or 0, sec("eval_duration")
    return {"prompt_tokens": j.get("prompt_eval_count"), "output_tokens": j.get("eval_count"),
            "latency_s": round(wall_s, 2), "load_s": sec("load_duration"), "prompt_eval_s": sec("prompt_eval_duration"),
            "gen_s": gen_s, "tok_s": round(out_tok / gen_s, 1) if gen_s else None, "done_reason": j.get("done_reason")}


# the per-call numbers worth keeping on a job or an eval entry (the options dict and model names stay in the AI output meta)
CALL_KEYS = ("pages", "images", "prompt_tokens", "output_tokens", "latency_s", "load_s", "prompt_eval_s", "gen_s", "tok_s",
             "done_reason", "num_ctx", "num_predict", "task", "model", "error", "salvaged", "split", "fields_asked",
             "num_gpu", "gpu_share", "vram_mb", "cached", "checkpoint")


def compact(meta: dict) -> dict:
    out = {k: meta[k] for k in CALL_KEYS if k in meta and meta[k] is not None}
    if "num_ctx" not in out and isinstance(meta.get("options"), dict) and "num_ctx" in meta["options"]:
        out["num_ctx"] = meta["options"]["num_ctx"]
    return out


# ---------------------------------------------------------------- answers read from token probabilities (probe)
PROBE_PREDICT = 16  # {"answer": "<option>"}: a few tokens
PROBE_TOP = 10


def _tok(s: str) -> str:
    return (s or "").strip().strip('"').strip().lower()


def option_probs(logprobs: list, options: list[str], answer: str) -> tuple[dict, list]:
    """The options' probabilities at the answer value's first token. Ollama returns, for each generated token, its
    top alternatives; the value's first token is the first one after the key's colon that begins the answer given.
    A token counts for the one option it begins ("Yes", " yes" and "yes" all begin "yes"); a token that begins two
    options, or none, counts for neither. Renormalised over the options; {} when the position is not found."""
    want = _tok(answer)
    opts = {o: _tok(o) for o in options}
    colon = False
    for t in logprobs or []:
        raw = t.get("token") or ""
        if not colon:
            colon = ":" in raw
            continue
        k = _tok(raw)
        if not k or not want.startswith(k):
            continue
        tops = t.get("top_logprobs") or []
        mass = {o: 0.0 for o in options}
        for x in tops:
            kk = _tok(x.get("token") or "")
            hits = [o for o, n in opts.items() if kk and n.startswith(kk)]
            if len(hits) == 1:
                mass[hits[0]] += 2.718281828459045 ** float(x.get("logprob", -99.0))
        total = sum(mass.values())
        top = [{"token": x.get("token"), "logprob": round(float(x.get("logprob", -99.0)), 4)} for x in tops]
        return ({o: round(v / total, 4) for o, v in mass.items()} if total > 0 else {}), top
    return {}, []


# ---------------------------------------------------------------- JSON salvage
_DEC = json.JSONDecoder()


def _ws(s: str, i: int) -> int:
    while i < len(s) and s[i] in " \t\r\n":
        i += 1
    return i


def _partial_array(s: str, i: int) -> tuple[list, bool]:
    """Complete elements of a JSON array that may be cut off. Returns (elements, complete)."""
    out: list = []
    i = _ws(s, i + 1)
    while i < len(s):
        if s[i] == "]":
            return out, True
        try:
            v, i = _DEC.raw_decode(s, i)
        except json.JSONDecodeError:
            return out, False
        out.append(v)
        i = _ws(s, i)
        if i < len(s) and s[i] == ",":
            i = _ws(s, i + 1)
    return out, False


def salvage_json(text: str) -> tuple[dict, list[str]]:
    """Keep every complete top-level field of a cut-off or broken JSON object.

    Returns (data, partial): `partial` names the keys whose value was cut off. For an array (table rows) the complete
    elements are kept and the key is listed as partial; any other cut-off value is dropped. Never raises."""
    s = text or ""
    i = _ws(s, 0)
    if i >= len(s) or s[i] != "{":
        return {}, []
    data: dict = {}
    partial: list[str] = []
    i = _ws(s, i + 1)
    while i < len(s) and s[i] != "}":
        try:
            key, i = _DEC.raw_decode(s, i)
        except json.JSONDecodeError:
            break
        i = _ws(s, i)
        if i >= len(s) or s[i] != ":" or not isinstance(key, str):
            break
        i = _ws(s, i + 1)
        if i >= len(s):
            partial.append(key)
            break
        try:
            v, i = _DEC.raw_decode(s, i)
        except json.JSONDecodeError:
            if s[i] == "[":
                rows, _ = _partial_array(s, i)
                if rows:
                    data[key] = rows
            partial.append(key)
            break
        data[key] = v
        i = _ws(s, i)
        if i < len(s) and s[i] == ",":
            i = _ws(s, i + 1)
    return data, partial


# ---------------------------------------------------------------- HTTP
_client: httpx.Client | None = None
_client_lock = threading.Lock()


def _http() -> httpx.Client:
    """One keep-alive connection pool for every Ollama request. A fresh httpx.get() builds a client (and its SSL
    context) per call: 0.26 s per request measured on 14 Nov 2026, against a few ms on a kept-alive connection."""
    global _client
    with _client_lock:
        if _client is None:
            _client = httpx.Client(timeout=60, limits=httpx.Limits(max_keepalive_connections=4, keepalive_expiry=60))
        return _client


def _get(url: str, **kw) -> httpx.Response:
    return _http().get(url, **kw)


def _post(url: str, **kw) -> httpx.Response:
    return _http().post(url, **kw)


# ---------------------------------------------------------------- GPU status
_smi_cache: dict = {"at": 0.0, "value": None}


def _nvidia_smi() -> dict | None:
    if time.time() - _smi_cache["at"] < 10:
        return _smi_cache["value"]
    val = None
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used,memory.total,utilization.gpu",
                              "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=5).stdout.strip()
        used, total, util = (int(x.strip()) for x in out.splitlines()[0].split(","))
        val = {"used_mb": used, "total_mb": total, "util_pct": util}
    except Exception:  # noqa: BLE001  (no NVIDIA driver, or a busy card)
        val = None
    _smi_cache.update(at=time.time(), value=val)
    return val


def _settle_vram(tries: int = 12, pause: float = 0.25) -> None:
    """After an unload: read nvidia-smi afresh (not the 10 s cache) until the used memory stops falling. The runner frees
    its VRAM as it exits, a moment after /api/ps stops listing the model."""
    last = None
    for _ in range(tries):
        _smi_cache["at"] = 0.0
        card = _nvidia_smi()
        if not card or (last is not None and card["used_mb"] >= last):
            return
        last = card["used_mb"]
        time.sleep(pause)


class OllamaProvider:
    name = "ollama"

    def __init__(self, url: str | None = None):
        self.url = (url or settings.ollama_url).rstrip("/")
        self._caps: dict[str, list[str]] = {}
        self.fallback: dict | None = None  # the last time forced GPU layers did not fit and Ollama placed the model itself
        self._placed: dict[str, int | None] = {}  # model -> GPU layers it was last loaded with (None: Ollama's own)
        self._blobs: dict[str, str | None] = {}  # model -> weights file name (layers())
        self._log_pos, self._log_load = 0, None  # Ollama log: bytes scanned, weights of the load being read
        self._log_layers: dict[str, dict] = {}  # weights file -> {"gpu", "total"} of its latest load
        self._log_lock = threading.Lock()

    def health(self) -> dict:
        try:
            r = _get(f"{self.url}/api/tags", timeout=5)
            r.raise_for_status()
            return {"ok": True, "models": [m["name"] for m in r.json().get("models", [])]}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def capabilities(self, model: str) -> list[str]:
        """From /api/show, cached. Ollama answers 400 when `think` is sent to a model without the thinking capability."""
        if model not in self._caps:
            try:
                r = _post(f"{self.url}/api/show", json={"model": model}, timeout=30)
            except httpx.HTTPError:
                return []
            if r.status_code != 200:
                return []
            try:
                self._caps[model] = list(r.json().get("capabilities") or [])
            except ValueError:
                return []
        return self._caps[model]

    def _loaded(self) -> list[dict]:
        try:
            return _get(f"{self.url}/api/ps", timeout=5).json().get("models", [])
        except (httpx.HTTPError, ValueError):
            return []

    def gpu_status(self) -> dict:
        """What is loaded and how much of it sits in VRAM. `degraded` means layers that should be on the GPU run on the
        CPU (several times slower), usually because another app holds GPU memory. `layers`: {"gpu", "total"} of the
        model's latest load, as Ollama's server log prints it (None when the log is not readable)."""
        models = []
        for m in self._loaded():
            size, vram = m.get("size") or 0, m.get("size_vram") or 0
            forced = m.get("name") in settings.gpu_layers
            models.append({"name": m.get("name"), "size_mb": round(size / 2**20), "vram_mb": round(vram / 2**20),
                           "on_gpu": round(vram / size, 3) if size else None, "forced_layers": forced,
                           "expires_at": m.get("expires_at"), "layers": self.layers(m.get("name") or ""),
                           "planned_layers": (settings.gpu_layers.get(m.get("name") or "") or [(None, 0)])[0][0]})
        recent_fallback = bool(self.fallback and time.time() - self.fallback["at"] < 1800)
        degraded = recent_fallback or any(not m["forced_layers"] and (m["on_gpu"] or 0) < 0.9 for m in models)
        hint = None
        if degraded:
            hint = ("Part of the model runs on the CPU because the GPU is short of memory. Close other apps that use the "
                    "GPU (game launchers, video calls) to speed up processing.")
        return {"models": models, "card": _nvidia_smi(), "degraded": degraded, "fallback": self.fallback if recent_fallback else None,
                "hint": hint}

    def _fits(self, model: str, need_mb: int) -> tuple[bool, int | None]:
        """Will `model` with forced layers fit? Free = card total minus what other apps hold (ours are unloaded first)."""
        card = _nvidia_smi()
        if not need_mb or not card:
            return True, None
        ours = sum((m.get("size_vram") or 0) / 2**20 + 110 for m in self._loaded())
        free = card["total_mb"] - max(0, card["used_mb"] - ours)
        return free >= need_mb + 150, int(free)

    def placement(self, model: str) -> dict:
        """Where the model sat for the call just made: the share of it in VRAM (size_vram / size from /api/ps) and the
        MB. qwen3.5:4b at its planned 32 layers reads 0.749 (2,660 of 3,553 MB); a model pushed partly onto the CPU by
        other apps reads lower. Kept in every call's metadata, so a slow run can be told from a short card."""
        for m in self._loaded():
            if m.get("name") == model and m.get("size"):
                vram = m.get("size_vram") or 0
                return {"gpu_share": round(vram / m["size"], 3), "vram_mb": round(vram / 2**20)}
        return {}

    def _blob(self, model: str) -> str | None:
        """The model's weights file name (sha256-...), from the FROM line /api/show gives; cached."""
        if model not in self._blobs:
            name = None
            try:
                r = _post(f"{self.url}/api/show", json={"model": model}, timeout=10)
                if r.status_code == 200:
                    mf = re.search(r"^FROM\s+(.+)$", r.json().get("modelfile") or "", re.M)
                    if mf:
                        name = re.split(r"[\\/]", mf.group(1).strip())[-1]
            except (httpx.HTTPError, ValueError):
                return None  # not cached: Ollama may be starting
            self._blobs[model] = name if name and name.startswith("sha256") else None
        return self._blobs[model]

    def layers(self, model: str) -> dict | None:
        """{"gpu": 32, "total": 34}: how many of the model's layers its latest load put on the GPU, as Ollama's server
        log prints it ("offloaded 32/34 layers to GPU", after "loading model ... model=<weights>"). The total is not
        block_count + 1 for every model (qwen3.5:4b has 32 blocks and loads as 34 layers), so it is read, not guessed.
        The log is scanned incrementally: only what was written since the last look (at most its last 4 MB)."""
        blob = self._blob(model) if model else None
        if not blob:
            return None
        self._scan_log()
        return self._log_layers.get(blob)

    def _scan_log(self) -> None:
        log = ollama_log()
        if log is None:
            return
        with self._log_lock:
            try:
                size = log.stat().st_size
                if size < self._log_pos:  # a new log (Ollama restarted): start over
                    self._log_pos, self._log_load = 0, None
                if size == self._log_pos:
                    return
                start = max(self._log_pos, size - LOG_TAIL)
                with open(log, "rb") as fh:
                    fh.seek(start)
                    chunk = fh.read(size - start)
            except OSError:
                return
            cut = chunk.rfind(b"\n")
            if cut < 0:
                return
            chunk = chunk[:cut + 1]  # whole lines only; the rest is read next time
            events = sorted([(m.start(), "load", m.group(1)) for m in _LOADING.finditer(chunk)]
                            + [(m.start(), "off", m) for m in _OFFLOAD.finditer(chunk)], key=lambda e: e[0])
            for _, what, val in events:
                if what == "load":
                    self._log_load = re.split(rb"[\\/]", val)[-1].decode(errors="replace")
                elif self._log_load:
                    self._log_layers[self._log_load] = {"gpu": int(val.group(1)), "total": int(val.group(2))}
            self._log_pos = start + len(chunk)

    def _resident(self, model: str) -> bool:
        return any(m.get("name") == model for m in self._loaded())

    def _unload(self, names: list[str]) -> None:
        """Unload `names` (keep_alive 0). Returns once they are gone and the VRAM they held reads as released."""
        if not names:
            return
        for name in names:
            _post(f"{self.url}/api/generate", json={"model": name, "keep_alive": 0}, timeout=60)
        for _ in range(40):  # wait until the VRAM is actually released
            if not any(m["name"] in names for m in _get(f"{self.url}/api/ps", timeout=5).json().get("models", [])):
                break
            time.sleep(0.5)
        _settle_vram()

    def ensure_only(self, model: str) -> None:
        """4 GB GPU: unload every other model so the requested one gets all of the VRAM. Returns once the memory is
        released, so the forced-layer check made next (options) sees the card as other apps leave it."""
        try:
            loaded = [m["name"] for m in _get(f"{self.url}/api/ps", timeout=5).json().get("models", [])]
            self._unload([n for n in loaded if n != model])
        except httpx.HTTPError:
            return

    def _first_fit(self, model: str, ladder: list[tuple[int, int]]) -> tuple[int | None, int | None]:
        free = None
        for n, need in ladder:  # the first step that fits the free VRAM
            fits, free = self._fits(model, need)
            if fits:
                return n, free
        return None, free

    def options(self, model: str, *, images: bool, num_predict: int | None) -> dict:
        o = {"temperature": settings.temperature, "seed": settings.model_seed, "top_k": 20, "top_p": 0.95,
             "presence_penalty": 0, "repeat_penalty": 1, "num_ctx": settings.ctx_for(model)}
        if num_predict:
            o["num_predict"] = int(num_predict)
        layers = settings.num_gpu
        ladder = settings.gpu_layers.get(model)
        if ladder:
            layers, free = None, None
            placed = self._placed.get(model, _UNSET)
            if placed is not _UNSET and (placed is None or any(n == placed for n, _ in ladder)) and self._resident(model):
                # still resident with the placement this process gave it (None: Ollama's own): keep it. Re-checking
                # would count the model's own compute buffers (which /api/ps does not report) as taken and flip between
                # steps, reloading the model on every call. The GPU guard (services/gpu.py) unloads it before a job
                # when the card has room for a better step again.
                layers = placed
            else:
                layers, free = self._first_fit(model, ladder)
                if layers != ladder[0][0] and self._resident(model):
                    # left loaded by another process (this one holds no placement for it): its own compute buffers read
                    # as taken. Unload it and check the card again (14 Nov: the figure eval ran the photo 4B at 33
                    # layers because the photo eval before it had left the model loaded at 37)
                    try:
                        self._unload([model])
                        layers, free = self._first_fit(model, ladder)
                    except (httpx.HTTPError, ValueError):
                        pass  # keep the first answer
                self._placed[model] = layers  # None too: loaded at Ollama's own placement, kept while resident
            if layers != ladder[0][0]:  # not the planned placement: forcing more would spill into shared memory
                self.fallback = {"model": model, "at": time.time(), "free_mb": free, "need_mb": ladder[0][1], "layers": layers}
            elif self.fallback and self.fallback.get("model") == model:
                self.fallback = None  # back to the planned placement
        if not images and settings.num_gpu_text is not None and model == settings.model_text:
            layers = settings.num_gpu_text  # explicit override for text-only calls
        if layers is not None:
            o["num_gpu"] = layers
        return o

    def chat_json(self, *, model: str, system: str, prompt: str, schema: dict, images: list[bytes] | None = None,
                  task: str = "extract", num_predict: int | None = None, timeout: float = 1200,
                  think: bool | None = None) -> tuple[dict, dict]:
        """One structured call. Returns (data, meta). A cut-off (`done_reason == "length"`) or invalid JSON answer is
        salvaged: complete fields are kept and `meta["salvaged"]` lists the cut-off keys, so the caller can split the
        request instead of repeating it. Raises ProviderError only when Ollama itself fails. Inside a job, the answer is
        checkpointed (app/checkpoints.py): a restarted or retried job gets it back for the same request, at no GPU cost.
        `think`: a thinking model thinks only when this is True (off by default; ignored for other models)."""
        ck = checkpoints.key(model=model, system=system, prompt=prompt, schema=schema, images=images,
                             task=task if not think else f"{task}+think", num_predict=num_predict) \
            if checkpoints.current() is not None else None
        hit = checkpoints.get(ck) if ck else None
        if hit:
            return hit[0], {**hit[1], "checkpoint": True}
        user: dict = {"role": "user", "content": prompt}
        if images:
            user["images"] = [base64.b64encode(b).decode() for b in images]
        can_think = "thinking" in self.capabilities(model)
        gpu_lock.wait_turn()  # a worktree server pauses while another session measures on the GPU
        t0 = time.time()
        with GPU_LOCK:
            # other models out first: the compute buffers of a model still loaded (which /api/ps does not report) would
            # count as another app's VRAM, and the forced-layer check would step down, or give up, for nothing
            self.ensure_only(model)
            options = self.options(model, images=bool(images), num_predict=num_predict)
            body = {"model": model, "stream": False, "format": schema, "keep_alive": settings.keep_alive,
                    "messages": [{"role": "system", "content": system}, user], "options": options}
            if can_think:
                body["think"] = bool(think)
            try:
                r = _post(f"{self.url}/api/chat", json=body, timeout=timeout)
            except httpx.HTTPError as e:
                raise ProviderError(f"Ollama unreachable at {self.url}: {e}") from e
            placed = self.placement(model) if r.status_code == 200 else {}
        if r.status_code != 200:
            raise ProviderError(f"Ollama {r.status_code}: {r.text[:300]}")
        j = r.json()
        content = (j.get("message") or {}).get("content", "")
        meta = {"provider": self.name, "model": model, "task": task, "think": body.get("think"),
                "temperature": options["temperature"], "seed": settings.model_seed, **call_stats(j, time.time() - t0),
                "images": len(images or []), "options": options, "num_predict": options.get("num_predict"),
                "num_ctx": options["num_ctx"], "num_gpu": options.get("num_gpu"), **placed}
        try:
            data = json.loads(content)
            if not isinstance(data, dict):
                raise json.JSONDecodeError("not an object", content, 0)
        except json.JSONDecodeError:
            # salvaged (a list, maybe empty) = the answer is incomplete: keys missing from `data` were never answered,
            # which is not the same as answered empty; the list names keys whose value was cut off mid-way
            data, partial = salvage_json(content)
            meta["salvaged"] = partial
        if ck:
            checkpoints.put(ck, data, meta)
        return data, meta

    def probe(self, *, model: str, prompt: str, options: list[str], images: list[bytes] | None = None,
              system: str = "", task: str = "probe", timeout: float = 600) -> tuple[dict, dict]:
        """One question whose answer is one of `options` (claims-v2, 28 Nov 2026). The answer is read from the
        probabilities of its first token (Ollama's logprobs; case and spacing variants merged, renormalised over the
        options), so code can set its own bar instead of taking the model's word. Returns ({"answer", "p": {option:
        probability}, "top": the raw top tokens at that position}, meta). The image goes before the question, so a
        run of questions about one image reuses Ollama's cached image (about 0.8 s a follow-up, 28 Nov). Checkpointed
        like chat_json. Raises ProviderError only when Ollama itself fails."""
        schema = {"type": "object", "properties": {"answer": {"type": "string", "enum": list(options)}},
                  "required": ["answer"]}
        ck = checkpoints.key(model=model, system=system, prompt=prompt, schema=schema, images=images,
                             task=f"{task}+logprobs", num_predict=PROBE_PREDICT) if checkpoints.current() is not None else None
        hit = checkpoints.get(ck) if ck else None
        if hit:
            return hit[0], {**hit[1], "checkpoint": True}
        user: dict = {"role": "user", "content": prompt}
        if images:
            user["images"] = [base64.b64encode(b).decode() for b in images]
        msgs = ([{"role": "system", "content": system}] if system else []) + [user]
        can_think = "thinking" in self.capabilities(model)
        gpu_lock.wait_turn()
        t0 = time.time()
        with GPU_LOCK:
            self.ensure_only(model)
            opts = self.options(model, images=bool(images), num_predict=PROBE_PREDICT)
            body = {"model": model, "stream": False, "format": schema, "keep_alive": settings.keep_alive,
                    "messages": msgs, "options": opts, "logprobs": True, "top_logprobs": PROBE_TOP}
            if can_think:
                body["think"] = False
            try:
                r = _post(f"{self.url}/api/chat", json=body, timeout=timeout)
            except httpx.HTTPError as e:
                raise ProviderError(f"Ollama unreachable at {self.url}: {e}") from e
            placed = self.placement(model) if r.status_code == 200 else {}
        if r.status_code != 200:
            raise ProviderError(f"Ollama {r.status_code}: {r.text[:300]}")
        j = r.json()
        try:
            answer = str(json.loads((j.get("message") or {}).get("content", "") or "{}").get("answer") or "")
        except (json.JSONDecodeError, AttributeError):
            answer = ""
        p, top = option_probs(j.get("logprobs") or [], list(options), answer)
        data = {"answer": answer, "p": p, "top": top}
        meta = {"provider": self.name, "model": model, "task": task, "think": body.get("think"),
                "temperature": opts["temperature"], "seed": settings.model_seed, **call_stats(j, time.time() - t0),
                "images": len(images or []), "num_ctx": opts["num_ctx"], "num_gpu": opts.get("num_gpu"), **placed}
        if ck:
            checkpoints.put(ck, data, meta)
        return data, meta

    def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        """Embeddings on the CPU (num_gpu 0): bge-m3 is small, and loading it on the 4 GB card would unload the
        extraction model and cost a reload. It takes no GPU turn and unloads nothing."""
        r = _post(f"{self.url}/api/embed", json={"model": model or settings.model_embed, "input": texts, "keep_alive": "2m",
                                                  "options": {"num_gpu": 0}}, timeout=300)
        r.raise_for_status()
        return r.json()["embeddings"]


provider = OllamaProvider()
