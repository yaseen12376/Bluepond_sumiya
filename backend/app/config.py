"""App settings, loaded from backend/.env (no extra dependency)."""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent  # backend/
BUNDLE = BASE / "demo_bundle"  # the hosted demo's database and files (scripts/build_demo_bundle.py)


def _load_env() -> None:
    f = BASE / ".env"
    if not f.exists():
        return
    for raw in f.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


_load_env()


def _int(name: str, default: int | None) -> int | None:
    v = os.environ.get(name, "").strip()
    return int(v) if v else default


def _on(name: str, default: str) -> bool:
    return os.environ.get(name, default).strip().lower() in ("on", "1", "true", "yes")


# Vercel sets VERCEL=1 in its functions. There the API runs as a read-only demo: the code folder is read-only, so the
# bundled demo database and files are copied to a temp folder on a cold start, no model jobs run and Ollama is never
# called. Changes last only as long as that instance does.
HOSTED_DEMO = _on("HOSTED_DEMO", "on" if os.environ.get("VERCEL") else "off")
RUNTIME = Path(os.environ.get("DEMO_RUNTIME_DIR") or Path(tempfile.gettempdir()) / "pcr-demo")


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


class Settings:
    app_name = "Property Claim Review & Settlement"
    hosted_demo = HOSTED_DEMO
    app_secret = os.environ.get("APP_SECRET", "" if HOSTED_DEMO else "dev-secret-change-me")
    # the hosted demo has no fallback password: without DEMO_PASSWORD nobody can sign in there
    demo_password = os.environ.get("DEMO_PASSWORD", "" if HOSTED_DEMO else "demo")
    ollama_url = os.environ.get("OLLAMA_URL", "http://localhost:11434").rstrip("/")
    model_extract = os.environ.get("MODEL_EXTRACT", "qwen3.5:9b")
    model_fast = os.environ.get("MODEL_FAST", "qwen3.5:4b")
    model_second = os.environ.get("MODEL_SECOND", "gemma4:12b")
    model_photo = os.environ.get("MODEL_PHOTO", os.environ.get("MODEL_EXTRACT", "qwen3.5:9b"))
    model_embed = os.environ.get("MODEL_EMBED", "bge-m3")
    # text-only calls (digital pages) and image calls (scans, photos of documents) can use different models: a text model
    # carries no vision encoder, so it fits on the 4 GB card whole and runs several times faster
    model_text = os.environ.get("MODEL_TEXT", model_extract)
    model_vision = os.environ.get("MODEL_VISION", model_extract)
    num_ctx = _int("OLLAMA_NUM_CTX", 8192)
    num_gpu = _int("OLLAMA_NUM_GPU", None)  # None = let Ollama decide GPU layer offload
    num_gpu_text = _int("NUM_GPU_TEXT", None)  # layers on the GPU for text-only calls with MODEL_TEXT (None = Ollama decides)
    # layers per model, forced only while the card has room (else Ollama's own, more cautious placement is used)
    gpu_layers = _layers(os.environ.get("GPU_LAYERS", ""))
    model_seed = _int("MODEL_SEED", 42)  # sampling seed sent with every model call (reproducible re-runs)
    temperature = float(os.environ.get("MODEL_TEMPERATURE", "0") or 0)
    keep_alive = os.environ.get("OLLAMA_KEEP_ALIVE", "10m")
    extract_sparse = _on("EXTRACT_SPARSE", "off")  # ask only for the fields a page group actually prints
    segment = _on("SEGMENT", "on")  # split long multi-part PDFs into child documents
    docx_renderer = os.environ.get("DOCX_RENDERER", "word").strip().lower()  # word | python
    ocr_engine = os.environ.get("OCR_ENGINE", "rapidocr")
    second_opinion = os.environ.get("SECOND_OPINION", "off").lower() in ("on", "1", "true")
    run_jobs = os.environ.get("RUN_JOBS", "off" if HOSTED_DEMO else "on").lower() in ("on", "1", "true")
    ruleset = "RS-DEMO-1"
    data_dir = RUNTIME / "data" if HOSTED_DEMO else BASE / "data"
    # STORAGE_DIR lets tests and throwaway copies keep their files apart from the real store
    storage_dir = (Path(os.environ["STORAGE_DIR"]) if os.environ.get("STORAGE_DIR")
                   else RUNTIME / "storage" if HOSTED_DEMO else BASE / "storage")
    # STATIC_DIR lets a sandbox serve its own UI build while the real server keeps backend/static
    static_dir = Path(os.environ["STATIC_DIR"]) if os.environ.get("STATIC_DIR") else BASE / "static"
    token_hours = 12

    @property
    def db_url(self) -> str:
        own = f"sqlite:///{(self.data_dir / 'app.db').as_posix()}"
        # the hosted demo always runs on its own throwaway copy: its cold start resets every user's password
        return own if self.hosted_demo else os.environ.get("DATABASE_URL", own)


def _unpack_bundle(s: Settings) -> None:
    """Hosted demo cold start: copy the bundled database and files into the writable runtime folder, once."""
    if not s.app_secret:
        raise RuntimeError("Hosted demo: set APP_SECRET (a long random string) in the project's environment variables")
    db = s.data_dir / "app.db"
    if db.exists():
        return
    if not (BUNDLE / "app.db").exists():
        raise RuntimeError("Hosted demo: backend/demo_bundle/app.db is missing (run scripts/build_demo_bundle.py)")
    s.data_dir.mkdir(parents=True, exist_ok=True)
    if (BUNDLE / "storage").exists():
        shutil.copytree(BUNDLE / "storage", s.storage_dir, dirs_exist_ok=True)
    part = db.with_suffix(".part")
    shutil.copyfile(BUNDLE / "app.db", part)
    os.replace(part, db)  # last, so a half-copied bundle is never taken for a ready one


settings = Settings()
if settings.hosted_demo:
    _unpack_bundle(settings)
settings.data_dir.mkdir(parents=True, exist_ok=True)
settings.storage_dir.mkdir(parents=True, exist_ok=True)
