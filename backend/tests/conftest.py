import os
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp(prefix="pcr_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_tmp / 'test.db').as_posix()}"
os.environ["STORAGE_DIR"] = str(_tmp / "storage")  # keep test uploads out of backend/storage
os.environ["RUN_JOBS"] = "off"
os.environ["DEMO_PASSWORD"] = "test-pass"
