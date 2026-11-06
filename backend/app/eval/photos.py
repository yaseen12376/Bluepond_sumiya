"""Photo bake-off: run damage analysis on a folder of photos, save box overlays + JSON + timing.

  python -m app.eval.photos --model qwen3.5:9b [--dir seed/photos_src]"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.config import settings
from app.vision.cli import draw_boxes
from app.vision.document import image_for_model
from app.vision.tasks.photo import analyze_photo


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=settings.model_photo)
    ap.add_argument("--dir", default=str(settings.data_dir.parent / "seed" / "photos_src"))
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    out = settings.data_dir / "eval" / f"photos_{a.model.replace(':', '_')}"
    out.mkdir(parents=True, exist_ok=True)
    res, total = {}, 0.0
    for f in sorted(Path(a.dir).glob("*.jpg")):
        data = f.read_bytes()
        r = analyze_photo(data, a.model)
        total += r["meta"]["latency_s"]
        res[f.name] = r
        draw_boxes(image_for_model(data, 1024)[0], [(o["bbox"], f"{o['damage_type']} ({o['severity']})")
                                                    for o in r["observations"] if o["bbox"]], out / f"{f.stem}_boxes.jpg")
        print(f"{f.name:40s} {len(r['observations'])} obs  {r['meta']['latency_s']:6.1f}s  "
              f"{r['meta'].get('output_tokens')}tok  flags={len(r['guardrail_flags'])}  {r['summary'][:90]}", flush=True)
        for o in r["observations"]:
            print(f"      - {o['component']}/{o['damage_type']}/{o['severity']} box={o['bbox']} :: {o['description'][:80]}", flush=True)
    (out / "results.json").write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")
    print(f"TOTAL {total:.0f}s for {len(res)} photos -> {out}", flush=True)


if __name__ == "__main__":
    main()
