"""Matching by meaning for the scope rules (B4, 14 Nov 2026).

Before B4 an estimate line was out of scope when no word of it matched the adjuster's damage inventory, and an
invoice charge was "not in the estimate" when its words matched no estimate line. On real files that flagged most
lines: an adjuster writes "sheetrock" where the estimate says "drywall", an invoice "haul-off" where the estimate says
"debris removal". Now a line must fail every cheaper test before it is flagged (its code, its normalized description,
its words; rules/estimate.py and rules/financial.py) and then this one: the cosine similarity of its bge-m3 embedding
to the best candidate's must stay under THRESHOLD.

Guardrails, because the 4 GB GPU and the RAM are shared with the extraction and photo models:
- bge-m3 runs on the CPU only (`options.num_gpu = 0`): it never takes VRAM from the model on the GPU;
- it is called only when loading it cannot make Ollama unload another model: bge-m3 is already loaded on the CPU, or
  at most OTHERS_MAX other models are loaded and RAM_MB of memory is free (Ollama makes room for a CPU model by
  unloading another one when RAM is short). A copy of bge-m3 on the GPU, another process's measurement under the GPU
  lock, or Ollama being down all mean: no model call, words and codes only for the texts not cached yet;
- the provider's own embed() is not used: it unloads every other model first;
- vectors are cached by (model, text) in the `embeddings` table (only a hash of the text is kept). The rule run
  computes the missing ones; the screens read the cache only, so they show the rule run's answer and never call the
  model;
- SCOPE_EMBED=off turns meaning off (tests), SCOPE_EMBED=cached uses only vectors already cached.

A match by meaning only clears a scope flag. It is shown on the line with its score, and it never feeds the quantity
or price checks, which still need a match by code or words."""
from __future__ import annotations

import hashlib
import logging
import os

import httpx
import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import gpu_lock
from app.config import settings
from app.models import Embedding

log = logging.getLogger("rules.semantic")

VERSION = "scope-embed-v1"
THRESHOLD = 0.80  # cosine a match by meaning must reach; the demo's planted out-of-scope lines must stay under it
RAM_MB = 2600  # free RAM wanted before bge-m3 (about 1.2 GB) is loaded on the CPU
OTHERS_MAX = 1  # other models Ollama may hold while bge-m3 loads (the GPU guard keeps one on the card)
BATCH = 64
KEEP_ALIVE = "1m"  # long enough for the invoice rules right after the estimate rules, then the RAM is free again
TIMEOUT_S = 300
MAX_CHARS = 400
_tables: set[int] = set()


def mode() -> str:
    m = os.environ.get("SCOPE_EMBED", "on").strip().lower()
    return m if m in ("on", "cached", "off") else "on"


def model() -> str:
    return settings.model_embed


def clean(text) -> str:
    return " ".join(str(text or "").split())[:MAX_CHARS]


def key(text: str) -> str:
    return hashlib.sha1(f"{model()}\n{clean(text)}".encode()).hexdigest()


def _table(db: Session) -> None:
    """Scripts that open a database without init_db (counts on a copy) get the table too. It is made on the session's
    own connection: the rule run has written findings by now, and a second connection would wait on that open write
    until SQLite gives up ("database is locked")."""
    bind = db.get_bind()
    if id(bind) not in _tables:
        Embedding.__table__.create(bind=db.connection(), checkfirst=True)
        _tables.add(id(bind))


def cached(db: Session, texts: set[str]) -> dict[str, np.ndarray]:
    _table(db)
    keys = {key(t): t for t in texts}
    out: dict[str, np.ndarray] = {}
    ks = list(keys)
    for i in range(0, len(ks), 500):
        for e in db.scalars(select(Embedding).where(Embedding.key.in_(ks[i:i + 500]))):
            out[keys[e.key]] = np.frombuffer(e.vector, dtype=np.float32)
    return out


def _store(db: Session, vecs: dict[str, np.ndarray]) -> None:
    for t, v in vecs.items():
        k = key(t)
        if db.get(Embedding, k) is None:
            db.add(Embedding(key=k, model=model(), dim=int(v.shape[0]), vector=v.astype(np.float32).tobytes()))
    db.flush()


def _lock_taken() -> bool:
    """Another process measures under the machine-wide GPU lock (the same test as gpu_lock.wait_turn, also in the main
    checkout): a model loaded now would disturb its timings and memory."""
    if not gpu_lock.enabled():
        return False
    cur = gpu_lock.read()
    return bool(cur) and not (gpu_lock._mine(cur) or cur.get("allow_checkout") == gpu_lock.norm(gpu_lock.ROOT))


def _free_ram_mb() -> int | None:
    try:
        import psutil

        return int(psutil.virtual_memory().available / 2**20)
    except Exception:  # noqa: BLE001
        return None


def unsafe() -> str | None:
    """Why the embedding model must not be called right now, or None when it is safe: it cannot take VRAM, and loading
    it cannot make Ollama unload another model."""
    if _lock_taken():
        return "another process holds the GPU lock"
    try:
        loaded = httpx.get(f"{settings.ollama_url}/api/ps", timeout=3).json().get("models", [])
    except (httpx.HTTPError, ValueError):
        return "Ollama is not running"
    name = model()
    mine = [m for m in loaded if m.get("name") in (name, f"{name}:latest") or m.get("model") in (name, f"{name}:latest")]
    if mine:
        return "a copy of the embedding model is on the GPU" if any(m.get("size_vram") for m in mine) else None
    if len(loaded) > OTHERS_MAX:
        return f"{len(loaded)} other models are loaded"
    free = _free_ram_mb()
    if free is None or free < RAM_MB:
        return f"{free} MB of RAM free, {RAM_MB} MB wanted" if free is not None else "free RAM unknown"
    return None


def cpu_embed(texts: list[str]) -> list[np.ndarray] | None:
    """Unit vectors from the embedding model on the CPU (num_gpu 0), or None when Ollama cannot give them."""
    out: list[np.ndarray] = []
    try:
        for i in range(0, len(texts), BATCH):
            r = httpx.post(f"{settings.ollama_url}/api/embed",
                           json={"model": model(), "input": texts[i:i + BATCH], "options": {"num_gpu": 0},
                                 "keep_alive": KEEP_ALIVE, "truncate": True}, timeout=TIMEOUT_S)
            r.raise_for_status()
            v = np.asarray(r.json()["embeddings"], dtype=np.float32)
            if v.ndim != 2 or v.shape[0] != len(texts[i:i + BATCH]):
                return None
            out.extend(v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9))
    except (httpx.HTTPError, ValueError, KeyError) as e:
        log.warning("embedding model unavailable: %s", e)
        return None
    return out


class Vectors:
    """The vectors of a set of texts: cached ones, plus (compute=True, SCOPE_EMBED=on) the model's for the rest when
    it is safe to call it. `info()` says what was used, for the screens and the counts."""

    def __init__(self, db: Session | None, texts, *, compute: bool = False):
        self.mode, self.why, self.computed = mode(), None, 0
        self.vec: dict[str, np.ndarray] = {}
        want = {clean(t) for t in texts if clean(t)}
        self.wanted = self.missing = len(want)
        if self.mode == "off" or db is None or not want:
            return
        self.vec = cached(db, want)
        missing = sorted(want - self.vec.keys())
        if missing and compute and self.mode == "on":
            self.why = unsafe()
            vs = cpu_embed(missing) if self.why is None else None
            if vs is not None:
                new = dict(zip(missing, vs))
                _store(db, new)
                self.vec.update(new)
                self.computed = len(new)
            elif self.why is None:
                self.why = "the embedding model did not answer"
        self.missing = self.wanted - len(self.vec)

    def __bool__(self) -> bool:
        return bool(self.vec)

    def has(self, text) -> bool:
        return clean(text) in self.vec

    def best(self, text, candidates: list[str]) -> tuple[int, float] | None:
        """(index, cosine) of the candidate closest in meaning to `text`, among those with a vector."""
        return Pool(self, candidates).best(text) if self.has(text) else None

    def pool(self, candidates: list[str]) -> Pool:
        """best() against one list of candidates for many texts (the estimate lines every invoice charge is matched to)."""
        return Pool(self, candidates)

    def info(self) -> dict:
        return {"version": VERSION, "model": model(), "threshold": THRESHOLD, "mode": self.mode,
                "texts": self.wanted, "with_vector": len(self.vec), "computed": self.computed, "skipped_because": self.why}


class Pool:
    """Vectors.best() over a fixed list of candidates: they are cleaned and their vectors stacked once, not once per
    text. The same matrix and the same product, so the same index and cosine (2 Dec 2026: re-stacking ~600 estimate
    lines for each of CLM-90009's 874 unmatched charges took 1.5 s of every /financials and /supporting call)."""

    def __init__(self, vectors: Vectors, candidates: list[str]):
        self.vec = vectors.vec
        self.idx = [i for i, c in enumerate(candidates) if clean(c) in self.vec]
        self.m = np.stack([self.vec[clean(candidates[i])] for i in self.idx]) if self.idx else None

    def best(self, text) -> tuple[int, float] | None:
        v = self.vec.get(clean(text))
        if v is None or not self.idx:
            return None
        s = self.m @ v
        j = int(np.argmax(s))
        return self.idx[j], float(s[j])
