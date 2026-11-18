import os
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp(prefix="pcr_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_tmp / 'test.db').as_posix()}"
os.environ["STORAGE_DIR"] = str(_tmp / "storage")  # keep test uploads out of backend/storage
os.environ["RUN_JOBS"] = "off"
os.environ["GPU_LOCK"] = "off"  # tests never take or wait on the machine-wide GPU lock (test_gpu_lock turns it on)
os.environ["GPU_GUARD"] = "off"  # tests never read the card or close an app (test_gpu_guard turns it on, with fakes)
os.environ["GPU_AUTOCLOSE"] = ""  # and nothing is ever on the close-automatically list unless a test sets it
os.environ["OLLAMA_URL"] = "http://127.0.0.1:9"  # never the real Ollama: a call that slips past its fake fails at once, not on the shared GPU
os.environ["DEMO_PASSWORD"] = "test-pass"
os.environ["SCOPE_EMBED"] = "off"  # rules match by codes and words only: no embedding model in tests (test_rule_precision fakes one)
