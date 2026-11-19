"""The machine-wide GPU lock (app/gpu_lock.py): hold and release, stale locks, who may pass, the main app's queue."""
import json
import os
import sqlite3
import subprocess
import sys
import threading
import time

import pytest

from app import gpu_lock as gl


@pytest.fixture()
def lk(tmp_path, monkeypatch):
    monkeypatch.setenv("GPU_LOCK", "on")
    monkeypatch.setenv("GPU_LOCK_PATH", str(tmp_path / "gpu.lock"))
    monkeypatch.delenv("GPU_LOCK_TOKEN", raising=False)
    monkeypatch.setattr(gl, "POLL_S", 0.02)
    monkeypatch.setattr(gl, "main_busy", lambda: 0)
    monkeypatch.setattr(gl, "IS_MAIN", False)
    return tmp_path / "gpu.lock"


def _write(path, pid, **extra):
    info = {"owner": "other session", "pid": pid, "pid_started": gl._started(pid), "at": time.time(),
            "started": "now", "token": "t-other", **extra}
    path.write_text(json.dumps(info), encoding="utf-8")


def _dead_pid() -> int:
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def _blocks(fn, release) -> None:
    """`fn` must still be waiting after a short while, and finish once `release()` frees the lock."""
    done = threading.Event()
    t = threading.Thread(target=lambda: (fn(), done.set()), daemon=True)
    t.start()
    time.sleep(0.2)
    assert not done.is_set()
    release()
    t.join(3)
    assert done.is_set()


def test_hold_writes_the_lock_and_removes_it(lk):
    with gl.hold("eval short set") as info:
        assert lk.exists() and info["pid"] == os.getpid()
        assert gl.read()["owner"] == "eval short set"
    assert not lk.exists()


def test_hold_is_reentrant_in_one_process(lk):
    with gl.hold("outer"):
        with gl.hold("inner") as inner:
            assert inner["owner"] == "outer"
        assert lk.exists()  # the inner block does not release the outer hold
    assert not lk.exists()


def test_a_child_started_under_the_lock_shares_it(lk, monkeypatch):
    _write(lk, os.getppid(), token="t-parent")
    monkeypatch.setenv("GPU_LOCK_TOKEN", "t-parent")
    with gl.hold("child") as info:
        assert info["token"] == "t-parent"
    assert lk.exists()  # still the parent's lock
    gl.wait_turn()  # and the child's model calls pass


def test_a_lock_whose_process_has_gone_is_removed(lk):
    _write(lk, _dead_pid(), pid_started=None)
    assert gl.read() is None and not lk.exists()


def test_a_reused_pid_does_not_keep_an_old_lock(lk):
    _write(lk, os.getpid(), pid_started=1.0)  # this pid, but a different process start time
    assert gl.read() is None and not lk.exists()


def test_hold_waits_for_another_live_holder(lk):
    _write(lk, os.getppid())

    def take():
        with gl.hold("mine"):
            pass

    _blocks(take, lk.unlink)


def test_hold_without_waiting_raises_busy(lk):
    _write(lk, os.getppid())
    with pytest.raises(gl.Busy):
        with gl.hold("mine", wait=False):
            pass


def test_hold_waits_while_the_main_app_works(lk, monkeypatch):
    jobs = {"n": 3}
    monkeypatch.setattr(gl, "main_busy", lambda: jobs["n"])

    def take():
        with gl.hold("mine"):
            pass

    _blocks(take, lambda: jobs.update(n=0))


def test_wait_turn_passes_when_free_allowed_or_in_the_main_checkout(lk, monkeypatch):
    gl.wait_turn()  # no lock at all
    _write(lk, os.getppid(), allow_checkout=gl.norm(gl.ROOT))
    gl.wait_turn()  # a replay against this checkout's own server
    _write(lk, os.getppid())
    monkeypatch.setattr(gl, "IS_MAIN", True)
    gl.wait_turn()  # the main app never waits


def test_wait_turn_pauses_a_worktree_server_while_another_session_measures(lk):
    _write(lk, os.getppid(), allow_checkout=gl.norm(gl.ROOT.parent / "some-other-worktree"))
    _blocks(gl.wait_turn, lk.unlink)


def test_the_lock_can_be_turned_off(tmp_path, monkeypatch):
    monkeypatch.setenv("GPU_LOCK", "off")
    monkeypatch.setenv("GPU_LOCK_PATH", str(tmp_path / "gpu.lock"))
    with gl.hold("x") as info:
        assert info is None and not (tmp_path / "gpu.lock").exists()


def test_main_queue_counts_only_while_the_main_app_answers(tmp_path, monkeypatch):
    db = tmp_path / "app.db"
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE jobs (status TEXT)")
    con.executemany("INSERT INTO jobs VALUES (?)", [("running",), ("queued",), ("done",)])
    con.commit()
    con.close()
    monkeypatch.setattr(gl, "MAIN_DB", db)
    monkeypatch.setattr(gl, "main_idle", lambda: False)
    monkeypatch.setattr(gl, "main_alive", lambda: False)
    assert gl.main_busy() == 0  # :8000 is down, so its queue is paused
    monkeypatch.setattr(gl, "main_alive", lambda: True)
    assert gl.main_busy() == 2
    monkeypatch.setattr(gl, "main_idle", lambda: True)
    assert gl.main_busy() == 0  # :8000 is up for browsing with its job runner paused (RUN_JOBS=off)


def _answers(monkeypatch, *bodies):
    seen = list(bodies)
    monkeypatch.setattr(gl, "IDLE_RECHECK_S", 0)
    monkeypatch.setattr(gl, "_health", lambda: seen.pop(0) if len(seen) > 1 else seen[0])


def test_a_paused_job_runner_is_idle_at_once(monkeypatch):
    _answers(monkeypatch, {"jobs": {"running": 0, "lanes": {"cpu": None, "gpu": None}, "paused": True}},
             {"jobs": {"running": 1, "lanes": {"gpu": 7}}})  # never asked again: the flag is enough
    assert gl.main_idle()


def test_idle_lanes_count_as_idle_only_on_two_looks(monkeypatch):
    idle = {"jobs": {"running": 0, "lanes": {"cpu": None, "gpu": None}}}
    _answers(monkeypatch, idle, idle)
    assert gl.main_idle()
    _answers(monkeypatch, idle, {"jobs": {"running": 1, "lanes": {"cpu": None, "gpu": 12}}})
    assert not gl.main_idle()  # it was between two jobs


def test_a_working_lane_or_an_unknown_answer_counts_as_working(monkeypatch):
    for body in ({"jobs": {"running": 1, "lanes": {"gpu": 3}, "paused": False}}, {"ok": True}, {"jobs": "?"}, None):
        _answers(monkeypatch, body)
        assert not gl.main_idle()
