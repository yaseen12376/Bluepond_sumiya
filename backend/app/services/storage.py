"""Originals are immutable and content-addressed (sha256); derived page images live separately.

Where the files live (Track C, 5 Dec 2026). The storage folder is the working copy every reader opens: PyMuPDF, OpenCV
and the file responses need a path on disk. With STORAGE_BACKEND=blob, Azure Blob (services/blob.py) is the store of
record under the same relative names:

- save_original uploads a new original (once: its name is its content hash);
- a caller that writes a file under the folder itself (page images, reading copies, reports, exports) calls keep();
- abs_path brings a file the folder lacks back from Blob (a fresh server, a cleaned disk);
- remove deletes from both; sync uploads what Blob lacks (the files from before the switch, or an upload that failed).

A Blob error never stops the work: the folder still has the file, the error is logged and the next sync uploads it.
With STORAGE_BACKEND=local (the default) nothing here calls Blob.

    python -m app.services.storage sync      # upload what Blob lacks (run from backend/, Azurite or Azure reachable)
"""
from __future__ import annotations

import hashlib
import logging
import shutil
from pathlib import Path

from app.config import settings

ORIG = settings.storage_dir / "originals"
DERIVED = settings.storage_dir / "derived"
SCRATCH = ("staging",)  # intake's scratch folders under storage: never uploaded
log = logging.getLogger("storage")


def on_blob() -> bool:
    return settings.storage_backend == "blob"


def _name(path: str | Path) -> str:
    """The storage-relative name (the blob name) of a relative or absolute path inside the storage folder."""
    root = settings.storage_dir.resolve()
    p = Path(path)
    p = (p if p.is_absolute() else root / p).resolve()
    if root not in p.parents:
        raise ValueError("path outside storage")
    return p.relative_to(root).as_posix()


def _upload(p: Path, name: str, *, overwrite: bool) -> None:
    from app.services import blob

    try:
        blob.upload(p, name, overwrite=overwrite)
    except Exception as e:  # noqa: BLE001 - the folder keeps the file; sync uploads it later
        log.warning("blob upload failed for %s: %s", name, e)


def save_original(data: bytes, filename: str) -> tuple[str, str]:
    sha = hashlib.sha256(data).hexdigest()
    ext = Path(filename).suffix.lower()[:8]
    rel = Path("originals") / sha[:2] / f"{sha}{ext}"
    p = settings.storage_dir / rel
    if not p.exists():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    if on_blob():
        _upload(p, rel.as_posix(), overwrite=False)  # the same name is the same bytes: a second upload is a no-op
    return sha, rel.as_posix()


def abs_path(rel: str) -> Path:
    p = (settings.storage_dir / rel).resolve()
    if settings.storage_dir.resolve() not in p.parents:
        raise ValueError("path outside storage")
    if on_blob() and not p.exists():
        from app.services import blob

        try:
            if blob.download(_name(p), p):
                log.info("brought %s back from blob", rel)
        except Exception as e:  # noqa: BLE001 - the caller sees the missing file as before
            log.warning("blob download failed for %s: %s", rel, e)
    return p


def exists(rel: str) -> bool:
    """The file is in the folder, or (on Blob) in the container."""
    p = (settings.storage_dir / rel).resolve()
    if settings.storage_dir.resolve() not in p.parents:
        return False
    if p.is_file():
        return True
    if not on_blob():
        return False
    from app.services import blob

    try:
        return blob.exists(_name(p))
    except Exception as e:  # noqa: BLE001
        log.warning("blob check failed for %s: %s", rel, e)
        return False


def keep(path: str | Path) -> None:
    """A file a caller just wrote under the storage folder (relative or absolute path): uploaded when on Blob."""
    if not on_blob():
        return
    name = _name(path)
    _upload(settings.storage_dir / name, name, overwrite=True)


def derived_path(doc_id: str, name: str) -> tuple[Path, str]:
    rel = Path("derived") / doc_id / name
    p = settings.storage_dir / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    return p, rel.as_posix()


def remove(rels: list[str]) -> int:
    """Delete files or folders (storage-relative paths) from the folder and, on Blob, from the container. A path that
    leaves the storage folder is skipped. Returns how many paths were found and removed somewhere."""
    done = 0
    for rel in rels:
        try:
            name = _name(rel)
        except ValueError:
            continue
        p = settings.storage_dir / name
        hit = False
        try:
            if p.is_dir():
                shutil.rmtree(p)
                hit = True
            elif p.exists():
                p.unlink()
                hit = True
        except OSError as e:  # a file held open elsewhere (Windows) stays behind
            log.warning("could not remove %s: %s", name, e)
        if on_blob():
            from app.services import blob

            try:
                hit = blob.delete(name) | (blob.delete_prefix(name + "/") > 0) or hit
            except Exception as e:  # noqa: BLE001
                log.warning("blob delete failed for %s: %s", name, e)
        done += hit
    return done


def sync() -> dict:
    """Upload every file of the folder that the container lacks (or holds at another size). Skips the scratch folders
    and cut-off downloads (*.part). Returns {"uploaded", "already", "skipped", "failed"}."""
    from app.services import blob

    root = settings.storage_dir
    have = blob.listing()
    out = {"uploaded": 0, "already": 0, "skipped": 0, "failed": 0}
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        name = p.relative_to(root).as_posix()
        if name.split("/", 1)[0] in SCRATCH or p.name.endswith(".part"):
            out["skipped"] += 1
            continue
        if have.get(name) == p.stat().st_size:
            out["already"] += 1
            continue
        try:
            blob.upload(p, name, overwrite=True)
            out["uploaded"] += 1
        except Exception as e:  # noqa: BLE001
            log.warning("sync: upload failed for %s: %s", name, e)
            out["failed"] += 1
    return out


if __name__ == "__main__":
    import json
    import sys

    if sys.argv[1:] != ["sync"]:
        sys.exit("usage: python -m app.services.storage sync")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("azure").setLevel(logging.WARNING)  # not every HTTP request
    print(json.dumps({"container": settings.blob_container, **sync()}))
