import os
import sys
import tempfile
from pathlib import Path

_tmp = Path(tempfile.mkdtemp(prefix="pcr_test_"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_tmp / 'test.db').as_posix()}"
os.environ["STORAGE_DIR"] = str(_tmp / "storage")  # keep test uploads out of backend/storage
os.environ["RUN_JOBS"] = "off"
os.environ["DB_MIRROR"] = "off"  # never a copy into the live Mongo, whatever backend/.env says (sandboxes too); test_mirror uses a fake
os.environ["GPU_LOCK"] = "off"  # tests never take or wait on the machine-wide GPU lock (test_gpu_lock turns it on)
os.environ["GPU_GUARD"] = "off"  # tests never read the card or close an app (test_gpu_guard turns it on, with fakes)
os.environ["GPU_AUTOCLOSE"] = ""  # and nothing is ever on the close-automatically list unless a test sets it
os.environ["OLLAMA_URL"] = "http://127.0.0.1:9"  # never the real Ollama: a call that slips past its fake fails at once, not on the shared GPU
os.environ["DEMO_PASSWORD"] = "test-pass"
# the testing super admin, with a test password (never the one in backend/.env); sandboxes load these too
os.environ["SUPERADMIN"] = "on"
os.environ["SUPERADMIN_PASSWORD"] = "test-super"
os.environ["INVOICE_CONTEXT"] = "off"  # context-v1 off whatever backend/.env says (test_context_v1 turns it on per test)
os.environ["PAGE_COPY"] = "off"
os.environ["PHOTO_PAIRING"] = "off"
os.environ["SCOPE_PAGES"] = "off"  # scope-pages-v1 off whatever backend/.env says (test_scope_pages turns it on)
os.environ["SUMMARY_BLOCK"] = "off"  # summary-v1 off whatever backend/.env says (test_terms_v1 turns it on per test)
os.environ["PAY_APPS"] = "off"  # payapp-v1 off whatever backend/.env says (test_terms_v1 turns it on per test)
os.environ["SCOPE_EMBED"] = "off"  # rules match by codes and words only: no embedding model in tests (test_rule_precision fakes one)
os.environ["PHOTO_PANELS"] = "off"  # photo-v5 switches at their defaults, whatever backend/.env says (tests that want them on pass them)
os.environ["PHOTO_WATER_CHECK"] = "off"
os.environ["PHOTO_SCOPE"] = "off"  # scope-v1 off whatever backend/.env says (test_scope_photo turns it on per test)
os.environ["PHOTO_CONTEXT"] = "off"  # photo-context-v1 off whatever backend/.env says (test_photo_context turns it on per test)
os.environ["PHOTO_CONTEXT_V3"] = "off"  # photo-context v3 off whatever backend/.env says (test_photo_context_v3 sets it)
os.environ["PHOTO_EXTERIOR"] = "off"  # the outdoor photo read off whatever backend/.env says (test_photo_v5_outdoor sets it)
# Photos: the code's default pipeline and check (v3) whatever backend/.env switches on (PHOTO_CHECK=v5 since 1 Dec);
# photo-v5 and claims-v2 tests set v5 themselves. Under pytest only: scripts/sandbox*.py run this file for the test
# password, and a sandbox follows backend/.env like :8000.
if "pytest" in sys.modules:
    os.environ.update(PHOTO_PIPELINE="v3", PHOTO_CHECK="v3", PHOTO_QUICK_MODEL="", PHOTO_SECOND_MODEL="",
                      PHOTO_READ_SIDE="")
    os.environ["ROOMS"] = "off"  # rooms-v1 off whatever backend/.env says (test_rooms_checks turns it on per test)
    os.environ["FORM_KIND_DESC"] = "off"  # form-v1.10 off whatever backend/.env says (live since 14:46 6 Dec); test_form_context turns it on per test
    # the room checks as held-out scored them, every code a flag: the go-live's notes-only codes (scope, overlap, the
    # live default) and photo check A are test_rooms_live's, which sets them itself
    os.environ.update(ROOMS_NOTES_ONLY="", ROOM_PHOTO="off", MODEL_ROOM_PHOTO_SECOND="")
