"""Fetch the layout model that finds photos on scanned sheets (vision/scan_figures.py): PP-DocLayoutV3 as ONNX
(PaddlePaddle, Apache-2.0, 130 MB), from the address rapid-layout 1.2 pins, into data/models/pp_doclayoutv3/. The file
is kept only if its SHA-256 is the pinned one. Without it, scanned sheets are read as before (no photos found on them).

  python scripts/fetch_layout_model.py"""
from __future__ import annotations

import hashlib
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.vision import scan_figures as sf  # noqa: E402


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main() -> None:
    dst = sf.MODEL
    if dst.is_file() and sha256(dst) == sf.SHA256:
        print(f"Already there and checked: {dst}")
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    part = dst.with_name(dst.name + ".part")
    print(f"Fetching {sf.URL}")
    urllib.request.urlretrieve(sf.URL, part)  # noqa: S310 (a fixed https address)
    got = sha256(part)
    if got != sf.SHA256:
        part.unlink(missing_ok=True)
        sys.exit(f"SHA-256 mismatch ({got}); nothing kept.")
    part.replace(dst)
    print(f"Saved and checked: {dst} ({dst.stat().st_size // 1_000_000} MB)")


if __name__ == "__main__":
    main()
