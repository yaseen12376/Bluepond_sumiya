"""How much of each model fits on the 4 GB card, and how fast it runs there (Phase 0 measurement).

    python scripts/fit_probe.py [--skip-image] [--out data/eval/fit_probe.json]
        [--configs model@layers,...] [--image-models model,...] [--image-gpu auto,30] [--num-ctx 8192]

For each configuration: unload everything, make one cold call (includes the load) and one warm call with the same
prompt, then read /api/ps (size, size_vram) and nvidia-smi. The prompt is the synthetic policy's text layer, so no
claim data is involved. Prints numbers only. Holds the machine-wide GPU lock (app/gpu_lock.py) while it runs, so it
waits for another session's measurement and for the main app's queue.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app import gpu_lock  # noqa: E402
from app.vision import document  # noqa: E402
from app.vision.document import image_for_model  # noqa: E402

URL = "http://127.0.0.1:11434"
GT = BACKEND / "seed" / "out" / "CLM-78452"
TEXT_MODEL = "qwen3:4b-instruct-2507-q4_K_M"
VL_MODEL = "qwen3.5:4b"
NUM_CTX = int(sys.argv[sys.argv.index("--num-ctx") + 1]) if "--num-ctx" in sys.argv else 8192  # as NUM_CTX_MODEL sets it
SCHEMA = {"type": "object", "properties": {n: {"type": "object", "properties": {
    "value": {"type": "string"}, "lines": {"type": "array", "items": {"type": "string"}}}, "required": ["value", "lines"]}
    for n in ("policy_number", "named_insured", "period_start", "period_end", "deductible")},
    "required": ["policy_number", "named_insured", "period_start", "period_end", "deductible"]}


def caps(model: str) -> list[str]:
    try:
        return httpx.post(f"{URL}/api/show", json={"model": model}, timeout=30).json().get("capabilities") or []
    except httpx.HTTPError:
        return []


def unload_all() -> None:
    for m in httpx.get(f"{URL}/api/ps", timeout=10).json().get("models", []):
        httpx.post(f"{URL}/api/generate", json={"model": m["name"], "keep_alive": 0}, timeout=60)
    for _ in range(60):
        if not httpx.get(f"{URL}/api/ps", timeout=10).json().get("models"):
            return
        time.sleep(0.5)


def smi() -> int | None:
    try:
        out = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=10).stdout.strip()
        return int(out.splitlines()[0])
    except Exception:  # noqa: BLE001
        return None


def call(model: str, prompt: str, num_gpu: int | None, images: list[bytes] | None = None) -> dict:
    import base64

    opts = {"temperature": 0, "seed": 42, "num_ctx": NUM_CTX, "num_predict": 256, "top_k": 20, "top_p": 0.95,
            "presence_penalty": 0, "repeat_penalty": 1}
    if num_gpu is not None:
        opts["num_gpu"] = num_gpu
    user = {"role": "user", "content": prompt}
    if images:
        user["images"] = [base64.b64encode(b).decode() for b in images]
    body = {"model": model, "stream": False, "format": SCHEMA, "keep_alive": "5m", "options": opts,
            "messages": [{"role": "system", "content": "Extract the fields. Cite line ids. Use only printed text."}, user]}
    if "thinking" in caps(model):
        body["think"] = False
    t0 = time.time()
    try:
        r = httpx.post(f"{URL}/api/chat", json=body, timeout=900)
    except httpx.HTTPError as e:
        return {"error": f"{type(e).__name__}"}
    wall = round(time.time() - t0, 2)
    if r.status_code != 200:
        return {"error": f"HTTP {r.status_code}", "wall_s": wall}
    j = r.json()
    ev, ev_s = j.get("eval_count") or 0, (j.get("eval_duration") or 0) / 1e9
    pe, pe_s = j.get("prompt_eval_count") or 0, (j.get("prompt_eval_duration") or 0) / 1e9
    ok_json = True
    try:
        json.loads((j.get("message") or {}).get("content", ""))
    except json.JSONDecodeError:
        ok_json = False
    return {"wall_s": wall, "load_s": round((j.get("load_duration") or 0) / 1e9, 2), "prompt_tokens": pe,
            "prompt_tok_s": round(pe / pe_s, 1) if pe_s else None, "output_tokens": ev,
            "gen_tok_s": round(ev / ev_s, 1) if ev_s else None, "done_reason": j.get("done_reason"), "json_ok": ok_json}


def placement(model: str) -> dict:
    for m in httpx.get(f"{URL}/api/ps", timeout=10).json().get("models", []):
        if m["name"] == model:
            size, vram = m.get("size") or 0, m.get("size_vram") or 0
            return {"size_mb": round(size / 2**20), "vram_mb": round(vram / 2**20),
                    "on_gpu": round(vram / size, 3) if size else None}
    return {}


def main() -> int:
    with gpu_lock.hold("fit_probe"):
        return _probe()


def _probe() -> int:
    doc = document.load(GT / "policy.pdf")
    text = doc.text(max_chars=6000)
    prompt = "Fields: policy_number, named_insured, period_start, period_end, deductible.\n\nDocument lines:\n" + text
    configs = [(VL_MODEL, None), (VL_MODEL, 22), (VL_MODEL, 26), (VL_MODEL, 30), (TEXT_MODEL, None)]
    if "--configs" in sys.argv:  # e.g. --configs qwen3:4b-instruct-2507-q4_K_M@37,qwen3.5:4b@33 (@auto = Ollama decides)
        configs = []
        for item in sys.argv[sys.argv.index("--configs") + 1].split(","):
            m, _, ng = item.rpartition("@")
            configs.append((m, None if ng == "auto" else int(ng)))
    image_gpu = [None]
    if "--image-gpu" in sys.argv:
        image_gpu = [None if x == "auto" else int(x) for x in sys.argv[sys.argv.index("--image-gpu") + 1].split(",")]
    results = []
    for model, ng in configs:
        unload_all()
        base = smi()
        cold = call(model, prompt, ng)
        warm = call(model, prompt, ng) if "error" not in cold else {}
        res = {"model": model, "num_gpu": ng if ng is not None else "auto", "task": "text", "gpu_mb_before": base,
               "gpu_mb_loaded": smi(), **placement(model), "cold": cold, "warm": warm}
        results.append(res)
        print(f"{model:34s} num_gpu={res['num_gpu']!s:5s} on_gpu={res.get('on_gpu')} vram={res.get('vram_mb')}MB"
              f"/{res.get('size_mb')}MB  cold load={cold.get('load_s')}s  warm gen={warm.get('gen_tok_s')} tok/s"
              f"  prompt={warm.get('prompt_tok_s')} tok/s  {cold.get('error') or ''}", flush=True)
    if "--skip-image" not in sys.argv:
        scan = document.load(GT / "fnol_scanned.pdf")
        p1 = scan.pages[0]
        img = image_for_model(p1.image, 1280)[0]
        iprompt = ("Fields: policy_number, named_insured, period_start, period_end, deductible (empty if not printed)."
                   "\n\nThe page image is attached.\n\nDocument lines:\n" + scan.text(pages=[1], max_chars=4000))
        image_models = sys.argv[sys.argv.index("--image-models") + 1].split(",") if "--image-models" in sys.argv else [VL_MODEL]
        for vm in image_models:
            for ng in image_gpu:
                unload_all()
                base = smi()
                cold = call(vm, iprompt, ng, [img])
                warm = call(vm, iprompt, ng, [img]) if "error" not in cold else {}
                res = {"model": vm, "num_gpu": ng if ng is not None else "auto", "task": "image", "num_ctx": NUM_CTX,
                       "gpu_mb_before": base, "gpu_mb_loaded": smi(), **placement(vm), "cold": cold, "warm": warm}
                results.append(res)
                print(f"{vm:34s} IMAGE {res['num_gpu']!s:5s} ctx={NUM_CTX} on_gpu={res.get('on_gpu')} vram={res.get('vram_mb')}MB"
                      f"/{res.get('size_mb')}MB  gpu={res.get('gpu_mb_loaded')}MB  cold load={cold.get('load_s')}s  "
                      f"warm gen={warm.get('gen_tok_s')} tok/s  prompt={warm.get('prompt_tok_s')} tok/s  "
                      f"wall={warm.get('wall_s')}s {cold.get('error') or ''}", flush=True)
    unload_all()
    out = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else BACKEND / "data" / "eval" / "fit_probe.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"at": time.strftime("%Y-%m-%d %H:%M"), "results": results}, indent=2), encoding="utf-8")
    print(f"saved {out.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
