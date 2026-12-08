"""App settings, loaded from backend/.env (no extra dependency)."""
from __future__ import annotations

import os
import re
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent  # backend/

# modules-v1 (6 Dec 2026, app/modules/registry.py): where each setting came from. PROCESS_KEYS were set before
# backend/.env was read (a launcher, a sandbox, the test suite) and always win; ENV_FILE holds backend/.env's own values,
# which a choice made on Admin > Modules overrides.
PROCESS_KEYS: frozenset[str] = frozenset(os.environ)
ENV_FILE: dict[str, str] = {}


def _load_env() -> None:
    f = BASE / ".env"
    if not f.exists():
        return
    for raw in f.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            if k not in PROCESS_KEYS:
                ENV_FILE.setdefault(k, v)
            os.environ.setdefault(k, v)


_load_env()


def _int(name: str, default: int | None) -> int | None:
    v = os.environ.get(name, "").strip()
    return int(v) if v else default


def _on(name: str, default: str) -> bool:
    return os.environ.get(name, default).strip().lower() in ("on", "1", "true", "yes")


def _layers(spec: str) -> dict[str, list[tuple[int, int]]]:
    """GPU_LAYERS="qwen3.5:4b=33:3900/32:2800,qwen3:4b-instruct-2507-q4_K_M=37:3250" ->
    {model: [(layers, MB of VRAM it needs), ... fallbacks]}. The first step that fits the free VRAM is used; if none
    fits, Ollama places the model itself. Measured with scripts/fit_probe.py (MB = nvidia-smi with the model loaded)."""
    out: dict[str, list[tuple[int, int]]] = {}
    for item in (spec or "").split(","):
        model, _, rest = item.strip().rpartition("=")
        if not model:
            continue
        steps = []
        for step in rest.split("/"):
            n, _, mb = step.partition(":")
            try:
                steps.append((int(n), int(mb or 0)))
            except ValueError:
                continue
        if steps:
            out[model] = steps
    return out


def _ctx(spec: str) -> dict[str, int]:
    """NUM_CTX_MODEL="qwen3-vl:4b-instruct=4096" -> {model: context size}. Models not named use OLLAMA_NUM_CTX. Each
    model keeps one size, so it is not reloaded between calls. For models whose cache grows fast with the context
    (Qwen3-VL uses full attention: about 1.2 GB at 8192 tokens for the 4B), which a photo call (about 3k tokens) does
    not need. Extraction budgets (route._budget) assume OLLAMA_NUM_CTX: do not shrink the context of an extraction model."""
    out: dict[str, int] = {}
    for item in (spec or "").split(","):
        model, _, n = item.strip().rpartition("=")
        if model and n.strip().isdigit():
            out[model] = int(n)
    return out


def _ollama_url() -> str:
    """OLLAMA_URL with "localhost" read as 127.0.0.1. On Windows "localhost" resolves to ::1 first and Ollama listens on
    IPv4 only, so every request waited for the IPv6 attempt to fail: measured 14 Nov 2026, 2.41 s per /api/ps against
    0.26 s, about 7 s per extraction call (three requests each)."""
    url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").strip().rstrip("/")
    return re.sub(r"^(https?://)localhost(?=[:/]|$)", r"\g<1>127.0.0.1", url, flags=re.I)


class Settings:
    app_name = "Property Claim Review & Settlement"
    app_secret = os.environ.get("APP_SECRET", "dev-secret-change-me")
    demo_password = os.environ.get("DEMO_PASSWORD", "demo")
    # super admin for testing (26 Nov 2026): the account "superadmin" holds every permission, skips the settlement
    # controls (each skip is recorded as an override on the approval and in the audit trail) and can delete a claim
    # permanently. Created or updated at startup (main.ensure_super_admin); SUPERADMIN=off sets it inactive at the next
    # start. Reachable wherever the app is, the public tunnel included: turn it off before sharing the link
    superadmin = _on("SUPERADMIN", "off")
    superadmin_password = os.environ.get("SUPERADMIN_PASSWORD", "")
    # 8 Dec 2026: a second login with the same powers, username "test" (services/auth.ensure_test_admin); off when
    # SUPERADMIN is off or this is empty
    testadmin_password = os.environ.get("TESTADMIN_PASSWORD", "")
    ollama_url = _ollama_url()
    model_extract = os.environ.get("MODEL_EXTRACT", "qwen3.5:9b")
    model_fast = os.environ.get("MODEL_FAST", "qwen3.5:4b")
    model_second = os.environ.get("MODEL_SECOND", "gemma4:12b")
    # photos: measured 14 Nov 2026 on 8 photos and 11 photos printed in PDFs. Qwen3-VL 4B took 166 s for the 8 against
    # 245 s for qwen3.5:4b, with the same caption checks, box IoU 0.933 against 0.91, and no cut-off answers. On a 4 GB
    # card it needs its GPU_LAYERS entry (.env.example), else Ollama keeps part of it on the CPU
    model_photo = os.environ.get("MODEL_PHOTO", "qwen3-vl:4b-instruct")
    model_embed = os.environ.get("MODEL_EMBED", "bge-m3")
    # text-only calls (digital pages) and image calls (scans, photos of documents) can use different models: a text model
    # carries no vision encoder, so it fits on the 4 GB card whole and runs several times faster
    model_text = os.environ.get("MODEL_TEXT", model_extract)
    model_vision = os.environ.get("MODEL_VISION", model_extract)
    num_ctx = _int("OLLAMA_NUM_CTX", 8192)
    # per-model context size (photo models), see _ctx. Qwen3-VL photo calls use about 1.5k tokens in and up to 1.1k out
    num_ctx_model = _ctx(os.environ.get("NUM_CTX_MODEL", "qwen3-vl:4b-instruct=4096,qwen3-vl:2b-instruct=4096"))
    num_gpu = _int("OLLAMA_NUM_GPU", None)  # None = let Ollama decide GPU layer offload
    num_gpu_text = _int("NUM_GPU_TEXT", None)  # layers on the GPU for text-only calls with MODEL_TEXT (None = Ollama decides)
    # layers per model, forced only while the card has room (else Ollama's own, more cautious placement is used)
    gpu_layers = _layers(os.environ.get("GPU_LAYERS", ""))
    model_seed = _int("MODEL_SEED", 42)  # sampling seed sent with every model call (reproducible re-runs)
    temperature = float(os.environ.get("MODEL_TEMPERATURE", "0") or 0)
    keep_alive = os.environ.get("OLLAMA_KEEP_ALIVE", "10m")
    extract_sparse = _on("EXTRACT_SPARSE", "off")  # ask only for the fields a page group actually prints
    # form-v1 (5 Dec 2026, vision/form.py): form pages are read box by box, each value with the label of its box, and
    # the field hints say which box a field comes from (FORM_VIEW); a value printed in another field's box (the loss
    # location from the insured's mailing address, the policy number from the agency customer id) is ruled out, asked
    # again once, and the evidence viewer shows only the box a citation sits in (FORM_CHECK). Off until its held-out
    # eval passes and the user says go.
    form_view = _on("FORM_VIEW", "off")
    form_check = _on("FORM_CHECK", "off")
    form_types = frozenset(t.strip() for t in os.environ.get("FORM_TYPES", "fnol,adjuster_report").split(",") if t.strip())
    # form-v1.5: when the box check turns an answer down, the re-ask also names the field's own box(es) holding a value
    # of the right kind ("the «CONTACT PHONE #» box"). Off until round 6 (app/eval/form_v1_r6.py) passes and the user says go.
    form_name_boxes = _on("FORM_NAME_BOXES", "off")
    # form-v1.6-1.9: a loss type left empty on a form with no KIND / TYPE OF LOSS box at all is asked once more, from the
    # DESCRIPTION OF LOSS box. v1.6, v1.7, v1.8 failed rounds 7-9. v1.9 = v1.7's question + a "Less sure" note with the box
    # for the reviewer (extract._mark_described); off until round 10 (form_v1_r10.py) passes and the user says go.
    form_kind_desc = _on("FORM_KIND_DESC", "off")
    # ctx-compare-v1 (8 Dec 2026, rules/record_check.py): the claim record is checked against the FNOL field by field and
    # role by role (policy number, insured, date of loss, type of loss, loss location; a record value printed in another
    # FNOL box is named), the rules that pick the peril read the documents before the typed record, and the adjuster's
    # loss location is matched as an address, not as text. Off until the user says go.
    ctx_compare = _on("CTX_COMPARE", "off")
    segment = _on("SEGMENT", "on")  # split long multi-part PDFs into child documents
    docx_renderer = os.environ.get("DOCX_RENDERER", "word").strip().lower()  # word | python
    ocr_engine = os.environ.get("OCR_ENGINE", "rapidocr")
    second_opinion = os.environ.get("SECOND_OPINION", "off").lower() in ("on", "1", "true")
    # a closer look (300 DPI crop, MODEL_REREAD) at extracted values the confidence signals dispute (vision/reread.py)
    reread = _on("REREAD", "on")
    run_jobs = os.environ.get("RUN_JOBS", "on").lower() in ("on", "1", "true")
    # photo-v4 (19 Nov 2026, services/evidence.py): each photo is described blind and every claim of the texts that
    # describe it is checked; photos nothing describes get a quick tag until opened. v3: one caption check per photo.
    # v3 stays the default until v4 passes its eval gate (app.eval.photo_claims: false claims accepted <= 10%, true
    # claims confirmed >= 90%, <= 10 s a photo)
    photo_check = os.environ.get("PHOTO_CHECK", "v3").strip().lower()
    # photo-v5 (26 Nov 2026, tasks/photo_v5.py, docs/photo_v5.md): a quick look first, a full read only when it is
    # needed, every box checked close up, a second opinion on unsure boxes, the code settling each photo (damage, needs a
    # look, context). v3 stays the default until v5 passes its gates (app.eval.triage)
    photo_pipeline = os.environ.get("PHOTO_PIPELINE", "v3").strip().lower()
    # claims-v2 (28 Nov 2026, vision/claim_reader.py + vision/claim_check.py, docs/claims_v2.md): PHOTO_CHECK=v5 reads
    # each caption, report sentence and damage row once in context (MODEL_CLAIMS), then checks each statement against
    # its photo with questions code builds, a second model agreeing on every flag (MODEL_CLAIMS_SECOND). Needs
    # PHOTO_PIPELINE=v5 (its stored boxes are evidence)
    model_claims = os.environ.get("MODEL_CLAIMS", "").strip() or model_fast
    model_claims_second = os.environ.get("MODEL_CLAIMS_SECOND", "qwen3.5:4b").strip()
    photo_quick_model = os.environ.get("PHOTO_QUICK_MODEL", "").strip()  # empty: MODEL_PHOTO
    photo_second_model = os.environ.get("PHOTO_SECOND_MODEL", "").strip()  # empty: no second opinion
    photo_read_side = _int("PHOTO_READ_SIDE", 1024)  # long side (px) of the full read's image
    # 30 Nov 2026 (CLM-90011 p.4: one image holding two photos side by side). Measured on dev: 24 two-photo collages,
    # damage panels missed 8 -> 3, no new false boxes; the 49 single dev photos read the same (none split). HANDOFF 38.
    photo_panels = os.environ.get("PHOTO_PANELS", "off").strip().lower() in ("on", "1", "true", "yes")
    # 30 Nov 2026 (CLM-90011 p.4: a lamp's reflection on a glossy floor read as standing water): a close-up
    # multiple-choice check that can only drop or downgrade a standing_water box. FAILED its dev smoke test: it answered
    # "reflection" (>= 0.96) for every floor, the flooded storage room and a matte tile floor too, so it would drop
    # real water. Leave it off (HANDOFF 38).
    photo_water_check = os.environ.get("PHOTO_WATER_CHECK", "off").strip().lower() in ("on", "1", "true", "yes")
    # scope-v1 (1 Dec 2026, services/scope_photo.py, vision/tasks/item_box.py): the whole-item check behind
    # EVD.scope_photo. A text replaces an item (or calls its damage severe) and every photo of the whole item shows minor
    # damage on a small share of it, or the reverse. A blind read finds the item's box; the share is box geometry, not a
    # model's answer. Off until it passes its held-out gate (precision >= 0.9 with a Wilson lower bound >= 0.80). The two
    # shares are provisional until fitted on the dev photos (app.eval.scope --fit)
    photo_scope = os.environ.get("PHOTO_SCOPE", "off").strip().lower() in ("on", "1", "true", "yes")
    # rooms-v1 (2 Dec 2026, services/rooms/): the estimate and the adjuster report read separately, then checked room
    # by room (replacement vs the report's words, counts, overlapping work, paint coats). Off until its dry run passes
    # and the user says to switch it on, so a restart never picks up half-finished work
    rooms = _on("ROOMS", "off")
    # rooms-v1 photo reads (vision/tasks/room_photo.py, services/rooms/photo_room.py): off (default); shadow = each
    # estimate and adjuster-report photo is read on its own and shown on its room's card as a note, never a flag; on =
    # reserved for after the photo paths pass their held-out gate (plan part 8) and the user's OK (until it is built,
    # on reads as shadow). Needs ROOMS=on
    room_photo = (os.environ.get("ROOM_PHOTO", "off").strip().lower() or "off")
    # the models of rooms-v1 and the Bottom line (plan A1): their own settings, so a stronger model can go in without
    # touching the frozen MODEL_PHOTO / MODEL_FAST. "llamacpp:<name>" runs a model through llama.cpp
    # (vision/providers/__init__.py). Empty: today's photo and text models
    model_room_photo = os.environ.get("MODEL_ROOM_PHOTO", "").strip() or model_photo
    # photo check A (5 Dec 2026, HANDOFF 63-65): with ROOM_PHOTO=on and this second model, each room photo is read by
    # both models (MODEL_ROOM_PHOTO with rp-1, this one with rp3, vision/tasks/room_photo_pair.py) and combined, so a
    # surface is light-at-most only when both say so; and a light-at-most grade counts only when both models answer
    # yes, at least ROOM_PHOTO_THERE sure, to "is any <surface> inside this photo?". Passed its never-seen test (fresh2,
    # 113 photos) at 0.9: 96 of 100 flags right. Empty: one reader, and ROOM_PHOTO=on raises no photo flag
    model_room_photo_second = os.environ.get("MODEL_ROOM_PHOTO_SECOND", "").strip()
    room_photo_there = float(os.environ.get("ROOM_PHOTO_THERE", "0.9"))
    # the room checks shown as notes on the Rooms tab, never flags: scope (D1) and overlap (D3) failed held-out
    # (HANDOFF 58); count and paint passed and flag
    rooms_notes_only = frozenset(s.strip() for s in os.environ.get("ROOMS_NOTES_ONLY", "ROOM.scope,ROOM.overlap").split(",")
                                 if s.strip())
    model_brief = os.environ.get("MODEL_BRIEF", "").strip() or model_fast
    scope_small = float(os.environ.get("SCOPE_SMALL", "0.15"))  # at most this share of the item damaged: "small"
    scope_big = float(os.environ.get("SCOPE_BIG", "0.5"))  # at least this share: "large"
    ruleset = "RS-DEMO-1"
    # the claims the made-up demo price list (services/pricing.py ITEMS) may check: the seeded demo claim. Every other
    # claim's unit prices are checked against applicable public records only, and a line no applicable record covers is
    # not price-checked (plan step 4, 19 Nov 2026)
    demo_claims = frozenset(s.strip() for s in os.environ.get("DEMO_CLAIMS", "CLM-78452").split(",") if s.strip())
    data_dir = BASE / "data"
    # STORAGE_DIR lets tests and throwaway copies keep their files apart from the real store
    storage_dir = Path(os.environ["STORAGE_DIR"]) if os.environ.get("STORAGE_DIR") else BASE / "storage"
    # Track C (5 Dec 2026): STORAGE_BACKEND=blob keeps every claim file in Azure Blob as the store of record, the folder
    # above as its working copy (services/storage.py, services/blob.py). With no connection string it is Azurite, the
    # local stand-in (scripts/azurite.cmd); "local" (the default) never calls Blob.
    storage_backend = os.environ.get("STORAGE_BACKEND", "local").strip().lower()
    blob_connection = os.environ.get("AZURE_STORAGE_CONNECTION_STRING", "").strip()
    blob_container = os.environ.get("BLOB_CONTAINER", "claims").strip()
    # Track C step 2 (5 Dec 2026): DB_MIRROR=mongo keeps a copy of every table in MongoDB while SQLite stays the database
    # the app reads and writes (services/mirror.py, services/mongo.py). Locally MongoDB Community 8.0 as a one-machine
    # replica set (scripts/mongo.cmd); on Azure, MONGO_URL names Azure DocumentDB. "off" (the default) never calls Mongo.
    db_mirror = os.environ.get("DB_MIRROR", "off").strip().lower()
    mongo_url = os.environ.get("MONGO_URL", "mongodb://127.0.0.1:27017/?directConnection=true").strip()
    mongo_db = os.environ.get("MONGO_DB", "claims").strip()
    # STATIC_DIR lets a sandbox serve its own UI build while the real server keeps backend/static
    static_dir = Path(os.environ["STATIC_DIR"]) if os.environ.get("STATIC_DIR") else BASE / "static"
    token_hours = 12

    def ctx_for(self, model: str) -> int:
        return self.num_ctx_model.get(model, self.num_ctx)

    @property
    def db_url(self) -> str:
        return os.environ.get("DATABASE_URL", f"sqlite:///{(self.data_dir / 'app.db').as_posix()}")


settings = Settings()
settings.data_dir.mkdir(parents=True, exist_ok=True)
settings.storage_dir.mkdir(parents=True, exist_ok=True)
