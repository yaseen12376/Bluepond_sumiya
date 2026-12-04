"""llama.cpp's llama-server run directly (plan step 1c, 19 Nov 2026): the A/B against Ollama. Adopting it needs the
user's OK; until then only scripts/eval_llamacpp.py uses it.

Ollama 0.40 runs this same server (lib/ollama/llama-server.exe) for every model, with its own choice of flags: the vision
encoder stays on the CPU unless the whole model fits, the prompt cache may take 8 GB of RAM (LLAMA_ARG_CACHE_RAM caps it),
and there is no speculation. Run directly, the same binary with the same weights (Ollama's own blobs, so the A/B compares
the runtime and nothing else) can:
- load qwen3.5:4b without its vision tensors for text calls, so all its layers fit on the 4 GB card;
- keep a vision model's encoder on the GPU (llama-server offloads the projector by default);
- draft tokens from the prompt (--spec-type ngram-mod): extraction answers copy their input.

One server at a time, on 127.0.0.1 only, under the machine-wide GPU lock, and never while Ollama holds a model (two
runtimes on a 4 GB card would spill into shared memory). chat_json() has the Ollama provider's interface.

A1 (2 Dec 2026): a model may also be a folder of GGUFs downloaded directly (LLAMACPP_MODELS, default ~/models/<name>:
its model file and its mmproj*.gguf projector), as the Unsloth builds of Qwen3.6-35B-A3B and Gemma 4 26B-A4B come.
Those are mixture-of-experts models (the "-a3b" / "-a4b" in the name: 3 or 4 billion parameters active per token)
three times the card's size. LLAMACPP_MOE places them: "cpu" (default) keeps every expert in RAM and the rest (attention,
the shared weights, the projector) on the card (--cpu-moe); a number N keeps only the first N layers' experts in RAM
(--n-cpu-moe N); "fit" lets llama-server place them to fit the card (--fit on), which depends on the memory free at
start, so an eval uses "cpu" or a number."""
from __future__ import annotations

import base64
import json
import os
import subprocess
import time
import re
from pathlib import Path

import httpx

from app import gpu_lock
from app.config import settings
from app.vision.providers.ollama import GPU_LOCK, provider as ollama, salvage_json

EXE = Path(os.environ.get("LLAMA_SERVER") or Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "lib"
           / "ollama" / "llama-server.exe")
MODELS = Path(os.environ.get("OLLAMA_MODELS") or Path.home() / ".ollama" / "models")
PORT = int(os.environ.get("LLAMACPP_PORT", "8091"))
URL = f"http://127.0.0.1:{PORT}"
CACHE_RAM_MB = int(os.environ.get("LLAMACPP_CACHE_RAM", "1024"))
SPEC = os.environ.get("LLAMACPP_SPEC", "ngram-mod")  # "none" turns speculation off
LOG = settings.data_dir / "llamacpp.log"
LOCAL = Path(os.environ.get("LLAMACPP_MODELS") or Path.home() / "models")
MOE = (os.environ.get("LLAMACPP_MOE") or "cpu").strip().lower()
MOE_NAME = re.compile(r"-a\d+(?:\.\d+)?b(?![a-z0-9])", re.I)  # "qwen3.6-35b-a3b", "gemma-4-26b-a4b-it"
START_S = float(os.environ.get("LLAMACPP_START_S", "600"))
EXTRA = (os.environ.get("LLAMACPP_ARGS") or "").split()  # tuning flags for a bake-off run ("-b 1024 -ub 1024"), recorded  # a 13 GB model read from disk into a busy RAM takes minutes
# the CUDA build Ollama itself loads (its server.log: "loaded CUDA backend from ...\cuda_v13\ggml-cuda.dll")
CUDA_BACKEND = next((p for p in (EXE.parent / d / "ggml-cuda.dll" for d in ("cuda_v13", "cuda_v12")) if p.exists()), None)


def blobs(name: str) -> dict:
    """The GGUF files behind an Ollama model name: {"model": path, "projector": path | None}."""
    repo, _, tag = name.partition(":")
    repo = repo if "/" in repo else f"library/{repo}"
    man = MODELS / "manifests" / "registry.ollama.ai" / repo / (tag or "latest")
    out: dict = {"model": None, "projector": None}
    for layer in json.loads(man.read_text(encoding="utf-8"))["layers"]:
        path = MODELS / "blobs" / layer["digest"].replace(":", "-")
        if layer["mediaType"].endswith(".model"):
            out["model"] = path
        elif layer["mediaType"].endswith(".projector"):
            out["projector"] = path
    return out


def files(name: str) -> dict:
    """The GGUF files of a model: the folder LOCAL/<name> when there is one (its largest *.gguf that is not a
    projector, and its projector, F16 first), else an Ollama model name (blobs). {"model", "projector", "local", "moe"}."""
    d = LOCAL / name
    if d.is_dir():
        ggufs = sorted(d.glob("*.gguf"), key=lambda f: f.stat().st_size, reverse=True)
        proj = sorted((f for f in ggufs if f.name.lower().startswith("mmproj")),
                      key=lambda f: ("f16" not in f.name.lower(), f.stat().st_size))
        main = [f for f in ggufs if not f.name.lower().startswith("mmproj")]
        if not main:
            raise FileNotFoundError(f"No model GGUF in {d}")
        return {"model": main[0], "projector": proj[0] if proj else None, "local": True,
                "moe": bool(MOE_NAME.search(name))}
    return {**blobs(name), "local": False, "moe": False}


def placement(b: dict) -> list[str]:
    """Where the weights go. Ollama blobs: every layer on the card (as before). A local MoE model: LLAMACPP_MOE."""
    if not b["moe"]:
        return ["-ngl", "999"] + (["--fit", "off"] if b["local"] else [])
    if MOE == "fit":
        return ["--fit", "on"]
    return ["-ngl", "999", "--fit", "off"] + (["--n-cpu-moe", MOE] if MOE.isdigit() else ["--cpu-moe"])


class LlamaServer:
    """The one llama-server process: started for a (model, vision) setup, replaced when the setup changes."""

    def __init__(self) -> None:
        self.proc: subprocess.Popen | None = None
        self.setup: tuple | None = None
        self.started_s: list[float] = []  # load time of each start, for the A/B table

    def args(self, model: str, vision: bool) -> list[str]:
        b = files(model)
        a = [str(EXE), "-m", str(b["model"]), "--host", "127.0.0.1", "--port", str(PORT), *placement(b),
             "-c", str(settings.ctx_for(model)), "-np", "1", "--cache-ram", str(CACHE_RAM_MB), "--jinja",
             "--reasoning-budget", "0", "-fa", "auto"]
        if vision:
            a += ["--mmproj", str(b["projector"] or b["model"])]  # qwen3.5 keeps its encoder in the model file
        if SPEC != "none" and not vision:
            a += ["--spec-type", SPEC]
        return a + EXTRA

    def ensure(self, model: str, vision: bool) -> None:
        setup = (model, vision)
        if self.proc is not None and self.proc.poll() is None and self.setup == setup:
            return
        self.stop()
        loaded = [m.get("name") for m in ollama._loaded()]
        if loaded:
            ollama._unload(loaded)  # the card is this server's alone
        env = {**os.environ, "PATH": os.pathsep.join([str(EXE.parent), str(EXE.parent / "cuda_v13"),
                                                      str(EXE.parent / "cuda_v12"), os.environ.get("PATH", "")])}
        if CUDA_BACKEND:  # llama.cpp loads backends from its own folder only; Ollama keeps CUDA in a subfolder
            env["GGML_BACKEND_PATH"] = str(CUDA_BACKEND)
        t0 = time.time()
        start = LOG.stat().st_size if LOG.exists() else 0
        log = open(LOG, "ab")  # noqa: SIM115 - the server writes to it for as long as it runs
        self.proc = subprocess.Popen(self.args(model, vision), stdout=log, stderr=subprocess.STDOUT, env=env,
                                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        deadline = t0 + START_S
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"llama-server exited with {self.proc.returncode}; see {LOG}")
            try:
                if httpx.get(f"{URL}/health", timeout=2).status_code == 200:
                    break
            except httpx.HTTPError:
                pass
            time.sleep(0.5)
        else:  # the loop ran out without a healthy answer
            self.stop()
            raise RuntimeError(f"llama-server did not start; see {LOG}")
        with open(LOG, "rb") as f:  # a CPU-only start would make the A/B meaningless (19 Nov: 12 tok/s, no GPU)
            f.seek(start)
            if b"no usable GPU found" in f.read():
                self.stop()
                raise RuntimeError(f"llama-server found no GPU (CUDA backend {CUDA_BACKEND}); see {LOG}")
        self.setup = setup
        self.started_s.append(round(time.time() - t0, 2))

    def stop(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(20)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        self.proc, self.setup = None, None


server = LlamaServer()


def chat_json(*, model: str, system: str, prompt: str, schema: dict, images: list[bytes] | None = None,
              task: str = "extract", num_predict: int | None = None, timeout: float = 1200) -> tuple[dict, dict]:
    """One structured call, as providers.ollama.OllamaProvider.chat_json (same answer salvage on a cut-off)."""
    content: list | str = prompt
    if images:
        content = [*({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b).decode()}}
                     for b in images), {"type": "text", "text": prompt}]
    body = {"messages": [{"role": "system", "content": system}, {"role": "user", "content": content}],
            "temperature": settings.temperature, "seed": settings.model_seed, "top_k": 20, "top_p": 0.95,
            "max_tokens": int(num_predict) if num_predict else -1, "cache_prompt": True,
            "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {"type": "json_schema", "json_schema": {"name": "answer", "schema": schema}}}
    gpu_lock.wait_turn()
    t0 = time.time()
    with GPU_LOCK:
        server.ensure(model, bool(images))
        r = httpx.post(f"{URL}/v1/chat/completions", json=body, timeout=timeout)
    if r.status_code != 200:
        raise RuntimeError(f"llama-server {r.status_code}: {r.text[:300]}")
    j = r.json()
    ch = (j.get("choices") or [{}])[0]
    text = (ch.get("message") or {}).get("content") or ""
    t = j.get("timings") or {}
    gen_s = round((t.get("predicted_ms") or 0) / 1000, 2)
    meta = {"provider": "llamacpp", "model": model, "task": task, "think": False, "temperature": settings.temperature,
            "seed": settings.model_seed, "prompt_tokens": t.get("prompt_n"), "output_tokens": t.get("predicted_n"),
            "latency_s": round(time.time() - t0, 2), "load_s": 0.0, "prompt_eval_s": round((t.get("prompt_ms") or 0) / 1000, 2),
            "gen_s": gen_s, "tok_s": round(t["predicted_n"] / gen_s, 1) if gen_s and t.get("predicted_n") else None,
            "done_reason": "length" if ch.get("finish_reason") == "length" else "stop", "images": len(images or []),
            "draft_tokens": t.get("draft_n"), "draft_accepted": t.get("draft_n_accepted"),
            "num_ctx": settings.ctx_for(model), "num_predict": num_predict,
            "options": {"spec": SPEC, "placement": placement(files(model)), "extra": EXTRA}}
    try:
        data = json.loads(text)
        if not isinstance(data, dict):
            raise json.JSONDecodeError("not an object", text, 0)
    except json.JSONDecodeError:
        data, partial = salvage_json(text)
        meta["salvaged"] = partial
    return data, meta
