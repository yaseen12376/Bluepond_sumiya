"""Track C step 1 (5 Dec 2026): claim files in Azure Blob (services/blob.py), the local folder as the working copy
(services/storage.py). An in-memory container stands in for Blob; one test talks to Azurite when it runs on
127.0.0.1:10000 (scripts/azurite.cmd) and is skipped otherwise."""
from __future__ import annotations

import socket
from pathlib import Path

import pytest

from app.config import settings
from app.services import blob, storage


class FakeBlob:
    """The few container calls services/blob.py makes, kept in a dict."""

    def __init__(self):
        self.data: dict[str, bytes] = {}

    def get_blob_client(self, name):
        outer = self

        class C:
            def exists(self):
                return name in outer.data
        return C()

    def upload_blob(self, name, f, overwrite=True, content_settings=None):
        from azure.core.exceptions import ResourceExistsError

        if name in self.data and not overwrite:
            raise ResourceExistsError("exists")
        self.data[name] = f.read()

    def download_blob(self, name):
        from azure.core.exceptions import ResourceNotFoundError

        if name not in self.data:
            raise ResourceNotFoundError("missing")
        body = self.data[name]

        class D:
            def readinto(self, f):
                f.write(body)
        return D()

    def delete_blob(self, name, delete_snapshots=None):
        from azure.core.exceptions import ResourceNotFoundError

        if self.data.pop(name, None) is None:
            raise ResourceNotFoundError("missing")

    def list_blobs(self, name_starts_with=None):
        class B:
            def __init__(self, n, s):
                self.name, self.size = n, s
        return [B(n, len(b)) for n, b in sorted(self.data.items()) if not name_starts_with or n.startswith(name_starts_with)]


@pytest.fixture()
def on(tmp_path, monkeypatch):
    fake = FakeBlob()
    monkeypatch.setattr(settings, "storage_dir", tmp_path / "storage")
    monkeypatch.setattr(settings, "storage_backend", "blob")
    monkeypatch.setattr(blob, "_client", fake)
    (tmp_path / "storage").mkdir()
    yield fake
    blob.reset()


def test_local_is_the_default_and_never_calls_blob(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    monkeypatch.setattr(settings, "storage_backend", "local")
    monkeypatch.setattr(blob, "container", lambda: (_ for _ in ()).throw(AssertionError("blob called")))
    sha, rel = storage.save_original(b"%PDF-1 a", "a.pdf")
    assert storage.abs_path(rel).read_bytes() == b"%PDF-1 a" and storage.exists(rel)
    storage.keep(rel)
    storage.remove([rel])
    assert not storage.exists(rel)


def test_an_original_is_uploaded_once_under_its_sha(on):
    sha, rel = storage.save_original(b"%PDF-1 claim", "Estimate.PDF")
    assert rel == f"originals/{sha[:2]}/{sha}.pdf" and on.data[rel] == b"%PDF-1 claim"
    storage.save_original(b"%PDF-1 claim", "copy.pdf")
    assert list(on.data) == [rel]


def test_a_missing_working_copy_comes_back_from_blob(on):
    _, rel = storage.save_original(b"photo bytes", "p.jpg")
    p = storage.abs_path(rel)
    p.unlink()  # a fresh server, or a cleaned disk
    assert storage.exists(rel)
    assert storage.abs_path(rel).read_bytes() == b"photo bytes"
    with pytest.raises(ValueError):
        storage.abs_path("../outside.txt")  # never outside the storage folder


def test_written_files_are_kept_and_removed_in_both(on):
    fp, rel = storage.derived_path("DOC-1", "p1.png")
    fp.write_bytes(b"page one")
    storage.keep(rel)
    tp, _ = storage.derived_path("DOC-1", "t1.jpg")
    tp.write_bytes(b"thumb")
    storage.keep(tp)  # an absolute path under the folder works too
    assert on.data[rel] == b"page one" and on.data["derived/DOC-1/t1.jpg"] == b"thumb"
    assert storage.remove(["derived/DOC-1"]) == 1  # a folder: every blob under it, and the local copy
    assert not any(n.startswith("derived/DOC-1/") for n in on.data) and not fp.exists()


def test_sync_uploads_what_blob_lacks_and_skips_the_rest(on):
    root = settings.storage_dir
    (root / "originals" / "ab").mkdir(parents=True)
    (root / "originals" / "ab" / "abc.pdf").write_bytes(b"old upload")
    (root / "derived" / "D1").mkdir(parents=True)
    (root / "derived" / "D1" / "p1.png").write_bytes(b"png")
    (root / "derived" / "D1" / "p1.png.part").write_bytes(b"half")  # a download cut off: never uploaded
    (root / "staging").mkdir()
    (root / "staging" / "x.pdf").write_bytes(b"scratch")  # intake scratch: never uploaded
    first = storage.sync()
    assert first == {"uploaded": 2, "already": 0, "skipped": 2, "failed": 0}
    assert sorted(on.data) == ["derived/D1/p1.png", "originals/ab/abc.pdf"]
    assert storage.sync() == {"uploaded": 0, "already": 2, "skipped": 2, "failed": 0}


def test_the_app_paths_go_through_blob(on):
    from app.api.settlement import _stored
    from app.services import removal

    fp, rel = storage.derived_path("DOC-9", "p1.png")
    fp.write_bytes(b"page")
    storage.keep(rel)
    rp = settings.storage_dir / "reports" / "CLM-1" / "final_report.pdf"
    rp.parent.mkdir(parents=True)
    rp.write_bytes(b"%PDF report")
    storage.keep(rp)
    rp.unlink()  # a cleaned disk: the download link still works
    assert _stored("reports/CLM-1/final_report.pdf").read_bytes() == b"%PDF report"
    assert removal.drop_files(["derived/DOC-9", "reports/CLM-1", "derived/none", "../x"]) == 2  # a purged claim
    assert on.data == {} and not fp.exists()


def _azurite() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 10000), timeout=0.3):
            return True
    except OSError:
        return False


@pytest.mark.skipif(not _azurite(), reason="Azurite is not running on 127.0.0.1:10000 (scripts/azurite.cmd)")
def test_against_azurite(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "storage_dir", tmp_path)
    monkeypatch.setattr(settings, "storage_backend", "blob")
    monkeypatch.setattr(settings, "blob_connection", "")
    monkeypatch.setattr(settings, "blob_container", "test-claims")
    blob.reset()
    try:
        sha, rel = storage.save_original(b"azurite round trip " + Path(__file__).name.encode(), "r.txt")
        storage.abs_path(rel).unlink()
        assert storage.abs_path(rel).read_bytes().startswith(b"azurite round trip")
        assert storage.remove([rel]) == 1 and not blob.exists(rel)
    finally:
        blob.container().delete_container()
        blob.reset()
