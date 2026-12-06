"""Azure Blob storage for the claim files (Track C step 1, 5 Dec 2026; meeting of 2 Dec: Azure Blob, built on a local
stand-in first). services/storage.py keeps its local folder as the working copy every reader opens (PyMuPDF, OpenCV
and the file responses need a path); with STORAGE_BACKEND=blob the container is the store of record:

- a new file is written to the folder and uploaded (an original under its sha256 name, so an upload is never repeated);
- a file the folder lacks (a fresh server, a cleaned disk) is downloaded on first use;
- a removed file is deleted from both.

Locally the container is Azurite's (UseDevelopmentStorage=true: Azurite on 127.0.0.1:10000, its well-known development
account; started by scripts/azurite.cmd). On Azure, AZURE_STORAGE_CONNECTION_STRING names the real account. Blob names
are the storage-relative paths (originals/ab/<sha256>.pdf, derived/<doc id>/p1.png, reports/<claim>/...).
"""
from __future__ import annotations

import hashlib
import logging
from pathlib import Path

from app.config import settings

log = logging.getLogger("storage.blob")
DEV = "UseDevelopmentStorage=true"
_client = None


def container():
    """The container client (created on first use; the container too, if it is missing)."""
    global _client
    if _client is None:
        from azure.core.exceptions import ResourceExistsError
        from azure.storage.blob import BlobServiceClient

        # short waits and few retries: an unreachable store fails fast and storage.py goes on from the folder
        svc = BlobServiceClient.from_connection_string(settings.blob_connection or DEV, retry_total=2,
                                                       connection_timeout=5, read_timeout=60)
        c = svc.get_container_client(settings.blob_container)
        try:
            c.create_container()
        except ResourceExistsError:
            pass
        _client = c
    return _client


def reset() -> None:
    """Forget the client (tests, or after the settings change)."""
    global _client
    _client = None


def _md5(p: Path) -> bytes:
    h = hashlib.md5()  # noqa: S324 - Blob's own content check, not security
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.digest()


def exists(name: str) -> bool:
    return container().get_blob_client(name).exists()


def upload(path: Path, name: str, *, overwrite: bool = True) -> bool:
    """The local file as blob `name`, with its MD5 so the service checks the bytes. False when it was already there and
    `overwrite` is off (originals: content-addressed, so the same name is the same bytes)."""
    from azure.core.exceptions import ResourceExistsError
    from azure.storage.blob import ContentSettings

    try:
        with path.open("rb") as f:
            container().upload_blob(name, f, overwrite=overwrite,
                                    content_settings=ContentSettings(content_md5=bytearray(_md5(path))))
        return True
    except ResourceExistsError:
        return False


def download(name: str, path: Path) -> bool:
    """Blob `name` into the local file (written whole, then moved into place). False when there is no such blob."""
    from azure.core.exceptions import ResourceNotFoundError

    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    try:
        with tmp.open("wb") as f:
            container().download_blob(name).readinto(f)
    except ResourceNotFoundError:
        tmp.unlink(missing_ok=True)
        return False
    tmp.replace(path)
    return True


def delete(name: str) -> bool:
    from azure.core.exceptions import ResourceNotFoundError

    try:
        container().delete_blob(name, delete_snapshots="include")
        return True
    except ResourceNotFoundError:
        return False


def delete_prefix(prefix: str) -> int:
    """Every blob under a folder-like prefix ("derived/DOC-1/"); returns how many went."""
    names = [b.name for b in container().list_blobs(name_starts_with=prefix)]  # listed first: no deleting mid-page
    return sum(delete(n) for n in names)


def listing(prefix: str | None = None) -> dict[str, int]:
    """{blob name: size} under a prefix."""
    return {b.name: b.size for b in container().list_blobs(name_starts_with=prefix)}
