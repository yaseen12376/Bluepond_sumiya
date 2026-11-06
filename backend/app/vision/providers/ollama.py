"""Local model provider (Ollama). One GPU lane: calls are serialised process-wide because the
laptop GPU has 4 GB and can hold one model at a time."""
from __future__ import annotations

import base64
import json
import threading
import time

import httpx

from app.config import settings

GPU_LOCK = threading.Lock()


class ProviderError(RuntimeError):
    pass


class OllamaProvider:
    name = "ollama"

    def __init__(self, url: str | None = None):
        self.url = (url or settings.ollama_url).rstrip("/")

    def health(self) -> dict:
        try:
            r = httpx.get(f"{self.url}/api/tags", timeout=5)
            r.raise_for_status()
            return {"ok": True, "models": [m["name"] for m in r.json().get("models", [])]}
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "error": str(e)}

    def ensure_only(self, model: str) -> None:
        """4 GB GPU: unload every other model so the requested one gets all of the VRAM."""
        try:
            loaded = [m["name"] for m in httpx.get(f"{self.url}/api/ps", timeout=5).json().get("models", [])]
            others = [n for n in loaded if n != model]
            for name in others:
                httpx.post(f"{self.url}/api/generate", json={"model": name, "keep_alive": 0}, timeout=60)
            for _ in range(40 if others else 0):  # wait until the VRAM is actually released
                if all(m["name"] == model for m in httpx.get(f"{self.url}/api/ps", timeout=5).json().get("models", [])):
                    break
                time.sleep(0.5)
        except httpx.HTTPError:
            return

    def chat_json(self, *, model: str, system: str, prompt: str, schema: dict, images: list[bytes] | None = None,
                  think: bool = False, temperature: float = 0.1, num_ctx: int | None = None,
                  timeout: float = 1200) -> tuple[dict, dict]:
        user: dict = {"role": "user", "content": prompt}
        if images:
            user["images"] = [base64.b64encode(b).decode() for b in images]
        # fixed seed: the same file and prompt give the same answer on re-run, which an audit trail needs
        options = {"temperature": temperature, "seed": settings.model_seed, "num_ctx": num_ctx or settings.num_ctx}
        if settings.num_gpu is not None:
            options["num_gpu"] = settings.num_gpu
        body = {"model": model, "stream": False, "format": schema, "think": think, "keep_alive": "10m",
                "messages": [{"role": "system", "content": system}, user], "options": options}
        t0 = time.time()
        with GPU_LOCK:
            self.ensure_only(model)
            try:
                r = httpx.post(f"{self.url}/api/chat", json=body, timeout=timeout)
            except httpx.HTTPError as e:
                raise ProviderError(f"Ollama unreachable at {self.url}: {e}") from e
        if r.status_code != 200:
            raise ProviderError(f"Ollama {r.status_code}: {r.text[:300]}")
        j = r.json()
        content = (j.get("message") or {}).get("content", "")
        try:
            data = json.loads(content)
        except json.JSONDecodeError as e:
            raise ProviderError(f"Model returned invalid JSON: {content[:300]}") from e
        meta = {"provider": self.name, "model": model, "think": think, "temperature": temperature, "seed": settings.model_seed,
                "prompt_tokens": j.get("prompt_eval_count"), "output_tokens": j.get("eval_count"),
                "latency_s": round(time.time() - t0, 2), "load_s": round((j.get("load_duration") or 0) / 1e9, 2),
                "images": len(images or [])}
        return data, meta

    def embed(self, texts: list[str], model: str | None = None) -> list[list[float]]:
        with GPU_LOCK:
            self.ensure_only(model or settings.model_embed)
            r = httpx.post(f"{self.url}/api/embed", json={"model": model or settings.model_embed, "input": texts, "keep_alive": "2m"}, timeout=300)
        r.raise_for_status()
        return r.json()["embeddings"]


provider = OllamaProvider()
