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
    monkeypatch.setattr(gl, "main_alive", lambda: False)
    assert gl.main_busy() == 0  # :8000 is down, so its queue is paused
    monkeypatch.setattr(gl, "main_alive", lambda: True)
    assert gl.main_busy() == 2


def test_only_the_claims_app_on_8000_counts_as_the_main_app(monkeypatch):
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    answer = {"code": 200, "body": b""}

    class H(BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(answer["code"])
            self.end_headers()
            self.wfile.write(answer["body"])

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        monkeypatch.setattr(gl, "MAIN_HEALTH", f"http://127.0.0.1:{srv.server_address[1]}/api/health")
        answer.update(code=200, body=json.dumps({"ok": True, "jobs": {"running": 1}}).encode())
        assert gl.main_alive()
        answer.update(code=500, body=b"Internal Server Error")
        assert gl.main_alive()  # the app itself, failing: still the user's app
        answer.update(code=404, body=b'{"detail":"Not Found"}')
        assert not gl.main_alive()  # another program on the port (a different project's mock server)
        answer.update(code=200, body=b"<html>hello</html>")
        assert not gl.main_alive()
        answer.update(code=200, body=b'{"status": "ok"}')
        assert not gl.main_alive()
    finally:
        srv.shutdown()
        srv.server_close()
