"""A1 bake-off, test 1 (2 Dec 2026): photo safety. The photo-v5 triage eval (app.eval.triage: 49 photos, 30 with no
damage and 19 with damage) with every photo call routed to one candidate model, so the candidate is scored on the same
photos, prompts and pipeline as the live photo model (qwen3-vl:4b-instruct, config v5-a). Gate (27 Nov rule): missed
damage <= 5%, then the lowest false-damage rate; ties go to the faster model.

  python scripts/bakeoff_triage.py --model qwen3.6-35b-a3b --runtime llamacpp --tag A1_qwen36
  python scripts/bakeoff_triage.py --model gemma4:12b --runtime ollama --tag A1_gemma4_12b
  LLAMACPP_ARGS="-b 2048 -ub 1024" python scripts/bakeoff_triage.py ...   (the tuned batch sizes of the 2 Dec smoke run)

llamacpp: a folder ~/models/<model> of GGUFs (vision/providers/llamacpp.py; LLAMACPP_MOE places the experts) or an
Ollama model's own blobs. ollama: the model name is swapped into each call, nothing else changes.

The whole run holds the machine-wide GPU lock. Besides data/eval/triage_<tag>.json (app.eval.triage), it writes
data/eval/triage_<tag>_resources.json: the llama-server's peak RAM, the machine's lowest free RAM, peak VRAM, server
start times and the wall-clock time. Nothing in the app's settings or database changes."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import psutil  # noqa: E402

from app import gpu_lock  # noqa: E402
from app.config import settings  # noqa: E402
from app.vision.providers import llamacpp as lc  # noqa: E402
from app.vision.providers.ollama import provider  # noqa: E402

PEAK = {"server_rss_gb": 0.0, "self_rss_gb": 0.0, "vram_mb": 0, "avail_min_gb": 1e9, "pagefile_used_max_gb": 0.0}
DONE = threading.Event()


def _sample() -> None:
    me = psutil.Process()
    while not DONE.is_set():
        p = lc.server.proc
        if p is not None and p.poll() is None:
            try:
                PEAK["server_rss_gb"] = max(PEAK["server_rss_gb"], psutil.Process(p.pid).memory_info().rss / 2**30)
            except psutil.Error:
                pass
        try:
            PEAK["self_rss_gb"] = max(PEAK["self_rss_gb"], me.memory_info().rss / 2**30)
        except psutil.Error:
            pass
        PEAK["avail_min_gb"] = min(PEAK["avail_min_gb"], psutil.virtual_memory().available / 2**30)
        PEAK["pagefile_used_max_gb"] = max(PEAK["pagefile_used_max_gb"], psutil.swap_memory().used / 2**30)
        try:
            out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                                 capture_output=True, text=True, timeout=10,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.strip()
            PEAK["vram_mb"] = max(PEAK["vram_mb"], int(out.splitlines()[0]))
        except Exception:  # noqa: BLE001  (a missed sample only lowers the peak's precision)
            pass
        time.sleep(2)


def route(model: str, runtime: str) -> None:
    """Every provider.chat_json call (photo_v5's quick look, full read and box check) goes to `model`."""
    original = provider.chat_json

    def via_llamacpp(*, model: str, system: str, prompt: str, schema: dict, images=None, task: str = "extract",
                     num_predict=None, timeout: float = 1200, think=None, _target=model):  # noqa: ARG001
        return lc.chat_json(model=_target, system=system, prompt=prompt, schema=schema, images=images, task=task,
                            num_predict=num_predict, timeout=max(timeout, 1800))

    def via_ollama(**kw):
        return original(**{**kw, "model": model})

    provider.chat_json = via_llamacpp if runtime == "llamacpp" else via_ollama  # type: ignore[method-assign]


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--model", required=True)
    ap.add_argument("--runtime", choices=("llamacpp", "ollama"), required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("--config", default="v5-a", help="app.eval.triage config whose pipeline runs (default v5-a, live)")
    ap.add_argument("--read-side", type=int, default=settings.photo_read_side)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--only", choices=("upload", "report"))
    a = ap.parse_args(argv)

    from app.eval import triage

    route(a.model, a.runtime)
    th = threading.Thread(target=_sample, daemon=True)
    th.start()
    t0 = time.time()
    err = None
    args = ["--config", a.config, "--tag", a.tag, "--read-side", str(a.read_side)]
    args += ["--limit", str(a.limit)] if a.limit else []
    args += ["--only", a.only] if a.only else []
    try:
        with gpu_lock.hold(f"A1 bake-off test 1 (photo safety): {a.model} on {a.runtime}"):
            triage.main(args)
    except BaseException as e:  # noqa: BLE001  (the resources file is written either way)
        err = f"{type(e).__name__}: {e}"
        raise
    finally:
        lc.server.stop()
        DONE.set()
        th.join(5)
        res = {"model": a.model, "runtime": a.runtime, "config": a.config, "read_side": a.read_side,
               "limit": a.limit, "only": a.only, "wall_s": round(time.time() - t0, 1), "error": err,
               "llamacpp": {"starts_s": lc.server.started_s, "extra": lc.EXTRA, "moe": lc.MOE} if a.runtime == "llamacpp" else None,
               "peak": {k: round(v, 2) for k, v in PEAK.items()}}
        out = settings.data_dir / "eval" / f"triage_{a.tag}_resources.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(res, indent=1), encoding="utf-8")
        print("RESOURCES", json.dumps(res), flush=True)


if __name__ == "__main__":
    main()
