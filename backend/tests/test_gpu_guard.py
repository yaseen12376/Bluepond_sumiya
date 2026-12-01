"""GPU guard (services/gpu.py), its place in the GPU lane (jobs.py) and its API (api/system.py).

Everything that touches the machine is faked: the card (nvidia-smi), the per-app memory counters, Ollama, and closing
an app. No test reads this machine's GPU or closes anything on it."""
from __future__ import annotations

from types import SimpleNamespace

import pytest
from sqlalchemy import select

from app.config import settings
from app.db import SessionLocal, init_db
from app.models import AuditEvent
from app.services import gpu, jobs
from app.vision.providers import ollama
from tests.test_api_contract import client, login  # noqa: F401  (module-scoped app fixture)

LADDER = {"vl": [(37, 3900), (33, 2700)], "small": [(32, 2800)]}  # needs: vl 4050 / 2850 MB, small 2950 MB


@pytest.fixture(autouse=True)
def fresh_guard(monkeypatch):
    """Guard on, a clean state, the test ladder, and nothing slow or real underneath."""
    monkeypatch.setenv("GPU_GUARD", "on")
    monkeypatch.setenv("GPU_AUTOCLOSE", "steam,Discord")
    monkeypatch.setenv("GPU_WAIT_MAX_S", "0")
    monkeypatch.setattr(settings, "gpu_layers", LADDER)
    monkeypatch.setattr(gpu, "STATE", gpu.State())
    monkeypatch.setattr(gpu, "_holders_cache", {"at": 0.0, "value": []})
    gpu._closed.clear()
    monkeypatch.setattr(ollama.provider, "_placed", {})
    yield
    gpu._closed.clear()


class Machine:
    """A fake 4 GB card, Ollama and the apps on it. `apps`: name -> (pid, MB)."""

    def __init__(self, monkeypatch, apps: dict[str, tuple[int, int]], loaded: dict[str, int] | None = None,
                 auto_running: bool = True):
        self.apps = dict(apps)
        self.loaded = dict(loaded or {})  # model -> MB of VRAM it holds (weights in /api/ps, plus 300 MB of buffers)
        self.closed: list[str] = []
        self.unloaded: list[str] = []
        self.counter_reads = 0
        monkeypatch.setattr(gpu, "card", self.card)
        monkeypatch.setattr(gpu, "ollama_ps", lambda: [{"name": m, "size_vram": mb * 2**20} for m, mb in self.loaded.items()])
        monkeypatch.setattr(gpu, "unload_others", lambda model: None)
        monkeypatch.setattr(gpu, "_unload", self.unload)
        monkeypatch.setattr(gpu, "holders", self.holders)
        monkeypatch.setattr(gpu, "close_app", self.close)
        monkeypatch.setattr(gpu, "_auto_running", lambda: auto_running)

    def card(self):
        used = 8 + sum(mb for _, mb in self.apps.values()) + sum(mb + 300 for mb in self.loaded.values())
        return {"total_mb": 4096, "used_mb": used, "free_mb": 4096 - used}

    def unload(self, model):
        self.unloaded.append(model)
        self.loaded.pop(model, None)
        ollama.provider._placed.pop(model, None)

    def holders(self, c=None):
        self.counter_reads += 1
        out = []
        for name, (pid, mb) in self.apps.items():
            app = gpu.autoclose_match(name)
            out.append({"pid": pid, "name": name, "mb": mb, "app": app,
                        "kind": "protected" if gpu.protected(name) else ("auto" if app else "click")})
        return sorted(out, key=lambda h: -h["mb"])

    def close(self, pid, *, expect_name=None, auto):
        name = next(n for n, (p, _) in self.apps.items() if p == pid)
        assert name == expect_name and gpu.autoclose_match(name), "only listed apps are ever closed automatically"
        self.closed.append(name)
        del self.apps[name]
        return {"pid": pid, "name": name, "how": "closed", "ok": True, "windows": 1, "processes": 1}


# ---------------------------------------------------------------- names and readings
def test_never_closed_and_listed_names(monkeypatch):
    for name in ("python.exe", "Code", "WindowsTerminal", "claude", "ollama_llama_server", "explorer", "node", "dwm"):
        assert gpu.protected(name), name
    assert gpu.autoclose_match("steam.exe") == "steam" and gpu.autoclose_match("Discord") == "discord"
    assert gpu.autoclose_match("eldenring") is None and gpu.autoclose_match("python") is None
    monkeypatch.setenv("GPU_AUTOCLOSE", "EpicGamesLauncher")
    assert gpu.autoclose_match("EpicWebHelper.exe") == "epicgameslauncher"  # a launcher's helper goes with it


def test_side_session_servers_close_nothing_unless_told(monkeypatch):
    monkeypatch.delenv("GPU_AUTOCLOSE")
    monkeypatch.setattr(gpu.gpu_lock, "IS_MAIN", False)
    assert gpu.autoclose_names() == set()
    monkeypatch.setattr(gpu.gpu_lock, "IS_MAIN", True)
    assert gpu.autoclose_names() == {gpu.base(n) for n in gpu.DEFAULT_AUTOCLOSE}
    monkeypatch.setenv("GPU_AUTOCLOSE", "")
    assert gpu.autoclose_names() == set()


def test_counters_are_read_on_the_nvidia_adapter():
    text = ("pid_100_luid_0x0_0x111_phys_0=52428800\n"  # Intel adapter: 50 MB
            "pid_200_luid_0x0_0x222_phys_0=1048576000\npid_300_luid_0x0_0x222_phys_0=209715200\n")  # NVIDIA: 1000+200
    assert gpu.parse_counters(text, used_mb=1210) == {200: 1000, 300: 200}
    assert gpu.parse_counters(text, used_mb=60) == {100: 50}
    assert gpu.parse_counters("", used_mb=10) == {}


def test_need_steps():
    assert gpu.need_steps("vl") == (4050, 2850) and gpu.need_steps("small") == (2950, 2950)
    assert gpu.need_steps("unplanned") is None and gpu.need_mb("vl") == 4050


# ---------------------------------------------------------------- ensure
def test_planned_step_fits_go_without_reading_the_counters(monkeypatch):
    m = Machine(monkeypatch, {})
    v = gpu.ensure("vl")
    assert v.ok and v.reason == "fits" and m.counter_reads == 0 and gpu.STATE.state == "ok" and not gpu.STATE.fallback


def test_a_lower_step_runs_at_once_and_closes_nothing_that_cannot_reach_the_full_step(monkeypatch):
    m = Machine(monkeypatch, {"Discord": (11, 100), "chrome": (12, 488)})  # 3,500 MB free: 33 layers fit, 37 do not
    v = gpu.ensure("vl")
    assert v.ok and v.reason == "fits a lower step" and m.closed == [] and gpu.STATE.fallback


def test_listed_apps_are_closed_when_that_reaches_the_planned_step(monkeypatch):
    init_db()
    m = Machine(monkeypatch, {"steam": (21, 330), "Discord": (22, 230), "chrome": (23, 28)})  # 3,500 MB free
    v = gpu.ensure("vl")
    assert v.ok and v.reason == "fits" and m.closed == ["steam", "Discord"]  # biggest first, until 4,050 MB are free
    assert [h["name"] for h in v.holders] == ["chrome"] and not gpu.STATE.fallback
    with SessionLocal() as db:
        rows = db.scalars(select(AuditEvent).where(AuditEvent.action == "gpu.app_closed")).all()
    assert {r.entity_id for r in rows} >= {"steam", "Discord"} and all(r.actor_name == "GPU guard" for r in rows)
    assert [c["name"] for c in gpu.recent_closes()] == ["steam", "Discord"]


def test_no_step_fits_the_job_waits_listing_the_holders(monkeypatch):
    m = Machine(monkeypatch, {"chrome": (31, 1300), "ollama": (32, 300), "steam": (33, 200)})  # 2,288 MB free
    v = gpu.ensure("vl")
    assert not v.ok and v.reason == "Waiting for GPU memory: 2,288 MB free, 2,850 MB needed"
    assert m.closed == []  # closing steam (200 MB) would not be enough: nothing is closed
    s = gpu.status(include_holders=False)
    assert s["state"] == "waiting" and s["need_mb"] == 2850 and [h["name"] for h in s["holders"]] == ["chrome", "steam"]


def test_waiting_ends_after_GPU_WAIT_MAX_S(monkeypatch):
    Machine(monkeypatch, {"chrome": (41, 2000)})
    monkeypatch.setenv("GPU_WAIT_MAX_S", "60")
    t = [1000.0]
    monkeypatch.setattr(gpu.time, "time", lambda: t[0])
    assert not gpu.ensure("vl").ok and gpu.STATE.since == 1000.0
    t[0] = 1059.0
    assert not gpu.ensure("vl").ok
    t[0] = 1061.0
    v = gpu.ensure("vl")
    assert v.ok and v.override and gpu.STATE.state == "override" and gpu.STATE.override_why == "timeout"
    gpu.end_batch()
    assert gpu.STATE.state == "idle" and not gpu.STATE.override


def test_run_anyway_lasts_until_the_queue_runs_dry(monkeypatch):
    Machine(monkeypatch, {"chrome": (51, 2000)})
    assert not gpu.ensure("vl").ok
    s = gpu.run_anyway("Hannah Lee")
    assert s["state"] == "override" and s["override_by"] == "Hannah Lee" and s["override_why"] == "click"
    assert gpu.ensure("vl").ok and gpu.ensure("small").ok  # the rest of the batch runs too
    gpu.end_batch()
    assert not gpu.ensure("vl").ok and gpu.STATE.state == "waiting"


def test_a_copy_at_a_lower_step_runs_through_the_batch_and_is_measured_again_at_the_next(monkeypatch):
    m = Machine(monkeypatch, {"chrome": (61, 500)}, loaded={"vl": 2700})
    ollama.provider._placed["vl"] = 33
    v = gpu.ensure("vl")  # a new batch: measured with it unloaded; 37 layers still do not fit, 33 do
    assert v.ok and v.reason == "fits a lower step" and m.unloaded == ["vl"] and gpu.STATE.fallback
    m.loaded["vl"], ollama.provider._placed["vl"] = 2700, 33  # the provider loaded it at 33 layers
    del m.apps["chrome"]  # the app was closed by hand mid-batch
    v = gpu.ensure("vl")
    assert v.ok and m.unloaded == ["vl"]  # same batch: it keeps running at 33 layers, no reload per job
    gpu.end_batch()
    v = gpu.ensure("vl")
    assert v.ok and v.reason == "fits" and m.unloaded == ["vl", "vl"] and not gpu.STATE.fallback  # 37 layers next


def test_a_copy_left_by_another_process_is_measured_unloaded(monkeypatch):
    m = Machine(monkeypatch, {}, loaded={"vl": 3300})  # this process never placed it
    v = gpu.ensure("vl")
    assert m.unloaded == ["vl"] and v.ok and v.reason == "fits"
    m2 = Machine(monkeypatch, {}, loaded={"vl": 3300})
    ollama.provider._placed["vl"] = 37  # placed here as planned and still resident: nothing to do
    assert gpu.ensure("vl").reason == "resident as planned" and m2.unloaded == []


def test_a_copy_at_ollamas_own_placement_is_kept_during_a_run_anyway(monkeypatch):
    m = Machine(monkeypatch, {"chrome": (71, 2000)}, loaded={"vl": 1500})
    ollama.provider._placed["vl"] = None
    gpu.run_anyway("Hannah Lee")
    assert gpu.ensure("vl").ok and m.unloaded == []  # no reload on every job of the batch
    gpu.end_batch()
    assert not gpu.ensure("vl").ok and m.unloaded == ["vl"]  # a new batch measures afresh, and waits


def test_guard_off_or_no_plan_means_go(monkeypatch):
    m = Machine(monkeypatch, {"chrome": (81, 3000)})
    assert gpu.ensure("unplanned").reason == "no planned placement"
    monkeypatch.setenv("GPU_GUARD", "off")
    assert gpu.ensure("vl").reason == "guard off" and gpu.status(include_holders=False)["state"] == "off"
    assert m.counter_reads == 0


def test_manual_close_refuses_protected_and_vanished_apps(monkeypatch):
    init_db()
    listed = [{"pid": 91, "name": "chrome", "mb": 900, "kind": "click", "app": None},
              {"pid": 92, "name": "ollama", "mb": 300, "kind": "protected", "app": None}]
    monkeypatch.setattr(gpu, "holders", lambda c=None: listed)
    done = []
    monkeypatch.setattr(gpu, "close_app", lambda pid, *, expect_name=None, auto: done.append((pid, expect_name, auto))
                        or {"pid": pid, "name": expect_name, "how": "closed", "ok": True, "windows": 1, "processes": 1})
    admin = SimpleNamespace(id="U-ADMIN", name="Avery Admin", role="administrator")
    assert gpu.manual_close(93, "notepad", admin)["error"] == "That app no longer holds GPU memory"
    assert gpu.manual_close(92, "ollama", admin)["error"] == "This process is never closed"
    assert gpu.manual_close(91, "chrome", admin)["ok"] and done == [(91, "chrome", False)]
    assert gpu.recent_closes()[-1]["by"] == "Avery Admin"


# ---------------------------------------------------------------- the GPU lane
class _Db:
    def __init__(self):
        self.commits = 0

    def commit(self):
        self.commits += 1


def _lane(monkeypatch, verdicts):
    r = jobs.Runner()
    monkeypatch.setattr(r._wake["gpu"], "wait", lambda timeout=None: True)
    calls = []

    def fake_ensure(model):
        calls.append(model)
        v = verdicts.pop(0) if verdicts else gpu.Verdict(ok=True)
        if isinstance(v, Exception):
            raise v
        return v

    monkeypatch.setattr(gpu, "ensure", fake_ensure)
    return r, calls


def test_a_gpu_job_waits_with_its_reason_then_runs_with_a_fresh_start(monkeypatch):
    wait = gpu.Verdict(ok=False, reason="Waiting for GPU memory: 2,288 MB free, 2,850 MB needed")
    r, calls = _lane(monkeypatch, [wait, wait, gpu.Verdict(ok=True)])
    job = SimpleNamespace(id=1, model="vl", message="Running", started_at="before")
    seen = []
    db = _Db()
    db.commit = lambda: seen.append(job.message)
    assert r._gpu_room(db, job) is True
    assert calls == ["vl", "vl", "vl"] and seen == [wait.reason, "Running"]  # one write per new reason, then Running
    assert job.started_at != "before"


def test_a_failing_guard_never_fails_the_job(monkeypatch):
    r, _ = _lane(monkeypatch, [RuntimeError("counters unreadable")])
    assert r._gpu_room(_Db(), SimpleNamespace(id=2, model="vl", message="Running", started_at=None)) is True


def test_a_stopping_server_leaves_the_waiting_job_for_the_next_start(monkeypatch):
    r, _ = _lane(monkeypatch, [gpu.Verdict(ok=False, reason="Waiting")] * 50)
    monkeypatch.setattr(r._wake["gpu"], "wait", lambda timeout=None: r._stop.set())
    assert r._gpu_room(_Db(), SimpleNamespace(id=3, model="vl", message="Running", started_at=None)) is False


def test_jobs_without_a_model_or_with_the_guard_off_go_straight_on(monkeypatch):
    r, calls = _lane(monkeypatch, [gpu.Verdict(ok=False, reason="Waiting")])
    assert r._gpu_room(_Db(), SimpleNamespace(id=4, model=None, message="Running", started_at=None))
    monkeypatch.setenv("GPU_GUARD", "off")
    assert r._gpu_room(_Db(), SimpleNamespace(id=5, model="vl", message="Running", started_at=None)) and calls == []


def test_the_gpu_lane_ends_a_run_anyway_when_its_queue_runs_dry(monkeypatch):
    Machine(monkeypatch, {"chrome": (51, 2000)})
    assert not gpu.ensure("vl").ok
    gpu.run_anyway("Hannah Lee")
    for lane in ("cpu", "gpu"):
        r = jobs.Runner()
        monkeypatch.setattr(r, "_next", lambda db, lane: None)  # its queue is empty
        monkeypatch.setattr(r._wake[lane], "wait", lambda timeout=None, r=r: r._stop.set())  # one pass of the loop
        r._loop(lane)
        assert gpu.STATE.override == (lane == "cpu")  # only the GPU lane's empty queue ends the batch
    assert gpu.STATE.state == "idle" and not gpu.ensure("vl").ok  # the next job is measured afresh, and waits


# ---------------------------------------------------------------- API
def test_gpu_api_roles_origin_and_audit(client, monkeypatch):  # noqa: F811
    monkeypatch.setattr(gpu, "holders", lambda c=None: [{"pid": 7, "name": "chrome", "mb": 900, "kind": "click", "app": None}])
    login(client, "hannah")
    s = client.get("/api/system/gpu").json()
    assert {"state", "holders", "closed", "auto_close", "wait_max_s", "fallback"} <= set(s)
    assert s["holders"][0]["name"] == "chrome"
    assert client.get("/api/health").json()["guard"]["state"] in ("idle", "ok", "waiting", "override", "unknown")

    login(client, "hannah")
    r = client.post("/api/system/gpu/run-anyway")
    assert r.status_code == 200 and r.json()["override_by"] == "Hannah Lee"
    with SessionLocal() as db:
        assert db.scalars(select(AuditEvent).where(AuditEvent.action == "gpu.run_anyway")).first().actor_name == "Hannah Lee"

    assert client.post("/api/system/gpu/close", json={"pid": 7, "name": "chrome"}).status_code == 403  # not an admin
    me = client.post("/api/auth/login", json={"username": "superadmin", "password": settings.superadmin_password}).json()
    calls = []  # PRD v2.1: platform operations are the super admin's
    monkeypatch.setattr(gpu, "manual_close", lambda pid, name, user: calls.append((pid, name, user.name))
                        or {"ok": True, "how": "closed", "pid": pid, "name": name})
    bad = client.post("/api/system/gpu/close", json={"pid": 7, "name": "chrome"}, headers={"Origin": "https://example.org"})
    assert bad.status_code == 403 and calls == []
    ok = client.post("/api/system/gpu/close", json={"pid": 7, "name": "chrome"}, headers={"Origin": "http://testserver"})
    assert ok.status_code == 200 and calls == [(7, "chrome", me["name"])]
    monkeypatch.setattr(gpu, "manual_close", lambda pid, name, user: {"ok": False, "error": "This process is never closed"})
    refused = client.post("/api/system/gpu/close", json={"pid": 7, "name": "ollama"})
    assert refused.status_code == 409 and "never closed" in refused.text
    assert client.post("/api/system/gpu/close", json={"pid": 0, "name": ""}).status_code == 422


# ---------------------------------------------------------------- provider
def test_a_model_ollama_placed_itself_is_not_reloaded_on_every_call(monkeypatch):
    p = ollama.OllamaProvider("http://ollama.test")
    monkeypatch.setattr(settings, "gpu_layers", {"m": [(33, 3900), (32, 2800)]})
    resident = {"m": False}
    unloaded = []
    monkeypatch.setattr(p, "_fits", lambda m, need: (False, 2100))
    monkeypatch.setattr(p, "_resident", lambda m: resident["m"])
    monkeypatch.setattr(p, "_unload", lambda names: unloaded.extend(names))
    assert "num_gpu" not in p.options("m", images=True, num_predict=None) and p._placed == {"m": None}
    resident["m"] = True  # loaded at Ollama's own placement by that call
    assert "num_gpu" not in p.options("m", images=True, num_predict=None) and unloaded == []  # kept, not reloaded
    p._placed.clear()  # a new process: it never placed the resident copy, so it re-checks (and unloads it)
    p.options("m", images=True, num_predict=None)
    assert unloaded == ["m"]
