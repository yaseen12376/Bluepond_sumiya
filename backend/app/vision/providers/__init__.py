"""Model providers. A model setting may name a llama.cpp model, "llamacpp:<name>" (plan A1, 2 Dec 2026): its calls go to
providers.llamacpp (one llama-server, run from the model's own GGUF folder or Ollama's blobs); any other name is an
Ollama model. Only the settings that are new with rooms-v1 (MODEL_ROOM_PHOTO, MODEL_BRIEF) route through here: the
frozen readers keep calling providers.ollama themselves."""
from __future__ import annotations

LLAMACPP = "llamacpp:"


def split(model: str) -> tuple[str, str]:
    """("llamacpp" | "ollama", the model's own name)."""
    m = (model or "").strip()
    return ("llamacpp", m[len(LLAMACPP):].strip()) if m.lower().startswith(LLAMACPP) else ("ollama", m)


def chat_json(*, model: str, system: str, prompt: str, schema: dict, images: list[bytes] | None = None,
              task: str = "extract", num_predict: int | None = None, timeout: float = 1200) -> tuple[dict, dict]:
    """One structured call on the provider the model's name picks. Returns (data, meta); meta["server"] says which."""
    server, name = split(model)
    if server == "llamacpp":
        from app.vision.providers import llamacpp

        data, meta = llamacpp.chat_json(model=name, system=system, prompt=prompt, schema=schema, images=images,
                                        task=task, num_predict=num_predict, timeout=timeout)
    else:
        from app.vision.providers.ollama import provider

        data, meta = provider.chat_json(model=name, system=system, prompt=prompt, schema=schema, images=images,
                                        task=task, num_predict=num_predict, timeout=timeout)
    return data, {**meta, "server": server}


def release(model: str) -> None:
    """After a batch on a llama.cpp model: stop its server, so Ollama gets the card back (two runtimes on a 4 GB card
    would spill into shared memory). Nothing to do for an Ollama model: Ollama unloads it on its own schedule."""
    if split(model)[0] == "llamacpp":
        from app.vision.providers import llamacpp

        llamacpp.server.stop()
