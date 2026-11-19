"""Download the public price sources listed in app/services/price_records.json and check each file's sha256.

    python -m seed.fetch_price_sources [--force]

Each source goes to its own folder, backend/data/pricing_sources/<id>/source.pdf (git-ignored: the PDFs are not
committed, and downloaded files are kept apart from code). The records cite pages of the checked version, so a file
whose sha256 differs is kept as source.new.pdf and reported, never put in place of the checked copy: check the
records against it before changing price_records.json. Exit 1 when a source is missing or has changed.

Some hosts refuse scripted downloads (19 Nov 2026: maine.gov answers 403 to this script). The script does not try to get
around a refusal: save the file from its URL by hand to the path it prints, and run it again to check the sha256.
"""
from __future__ import annotations

import hashlib
import sys
import time
import urllib.request
from pathlib import Path

from app.config import settings
from app.services import pricing

UA = "Mozilla/5.0 (public price-source fetch)"


def path_of(source_id: str) -> Path:
    return settings.data_dir / "pricing_sources" / source_id / "source.pdf"


def fetch(url: str, tries: int = 4) -> bytes:
    last: Exception | None = None
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=90) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001  (some servers reset long transfers: try again)
            last = e
            time.sleep(2 * (i + 1))
    raise RuntimeError(f"could not download after {tries} tries: {type(last).__name__}: {last}")


def main(argv: list[str] | None = None) -> int:
    force = "--force" in (sys.argv[1:] if argv is None else argv)
    bad = 0
    for s in pricing.sources():
        p = path_of(s["id"])
        if p.exists() and not force and hashlib.sha256(p.read_bytes()).hexdigest() == s["sha256"]:
            print(f"{s['id']}: present, sha256 matches", flush=True)
            continue
        try:
            data = fetch(s["url"])
        except RuntimeError as e:
            print(f"{s['id']}: FAILED {e}. If the host refuses scripted downloads, save {s['url']} by hand as {p}",
                  flush=True)
            bad += 1
            continue
        sha = hashlib.sha256(data).hexdigest()
        p.parent.mkdir(parents=True, exist_ok=True)
        if sha != s["sha256"]:
            (p.parent / "source.new.pdf").write_bytes(data)
            print(f"{s['id']}: CHANGED at the source (sha256 {sha[:12]}..., {len(data)} bytes), kept as source.new.pdf",
                  flush=True)
            bad += 1
            continue
        p.write_bytes(data)
        print(f"{s['id']}: downloaded, sha256 matches ({len(data)} bytes)", flush=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
