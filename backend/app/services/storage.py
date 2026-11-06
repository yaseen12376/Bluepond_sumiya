"""Originals are immutable and content-addressed (sha256); derived page images live separately."""
from __future__ import annotations

import hashlib
from pathlib import Path

from app.config import settings

ORIG = settings.storage_dir / "originals"
DERIVED = settings.storage_dir / "derived"


def save_original(data: bytes, filename: str) -> tuple[str, str]:
    sha = hashlib.sha256(data).hexdigest()
    ext = Path(filename).suffix.lower()[:8]
    rel = Path("originals") / sha[:2] / f"{sha}{ext}"
    p = settings.storage_dir / rel
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    return sha, rel.as_posix()


def abs_path(rel: str) -> Path:
    p = (settings.storage_dir / rel).resolve()
    if settings.storage_dir.resolve() not in p.parents:
        raise ValueError("path outside storage")
    return p


def derived_path(doc_id: str, name: str) -> tuple[Path, str]:
    rel = Path("derived") / doc_id / name
    p = settings.storage_dir / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    return p, rel.as_posix()
