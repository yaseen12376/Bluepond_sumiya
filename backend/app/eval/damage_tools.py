"""A2 (plan A2, meeting item 6): open detection tools beside the room photo reader, on the same blind-labelled Commons
photos as the photo eval (rooms_photo's manifest and labels).

- OWLv2 (google/owlv2-base-patch16-ensemble, Apache-2.0, 620 MB): detect-then-count the fixtures D2 counts, from text
  queries. Every box and score is cached, so each item's score threshold is chosen on the dev split only (exact counts
  against the labels) and then fixed. Its counts go through D2's own count path (photo_room.count_verdict) in place of
  the reader's point-then-count, keeping the reader's view, and are gated as the photo eval gates the reader
  (rooms_photo._gate): the comparison is like for like.
- SAM 2.1 (facebook/sam2.1-hiera-small, Apache-2.0, 184 MB) refines the reader's damage boxes into masks, so it can only
  help where the reader drew boxes: `boxes` reports that coverage first.
A tool is adopted only if, on held-out photos, it improves a gate over the reader alone (plan A2); otherwise it is shown
nowhere and the finding is written up.

  python -m app.eval.damage_tools owl --split dev [--cpu]   OWLv2 boxes for every usable photo, cached (GPU lock)
  python -m app.eval.damage_tools tune                      each item's threshold on dev (exact counts), saved
  python -m app.eval.damage_tools score --split dev         OWLv2 counts through D2's path, beside the reader's
  python -m app.eval.damage_tools boxes                     damaged surfaces the reader boxed (SAM 2.1's input)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from decimal import Decimal

from app.config import settings
from app.eval import rooms_photo as rph

OUT = rph.OUT / "owl"
OWL = "google/owlv2-base-patch16-ensemble"
# the reader's own item words (vision/tasks/room_photo.py ITEMS), as short detection queries
QUERIES = {"light": ["a ceiling light fixture", "a pendant light", "a chandelier", "a wall sconce",
                     "a flush mount ceiling light", "a vanity light bar"],
           "recessed_light": ["a recessed ceiling light", "a round can light in the ceiling"],
           "fan": ["a ceiling fan"],
           "toilet": ["a toilet"],
           "water_heater": ["a water heater tank", "a hot water heater"]}
TEXTS = [q for qs in QUERIES.values() for q in qs]
ITEM_OF = [it for it, qs in QUERIES.items() for _ in qs]
FLOOR = 0.05  # boxes kept in the cache (a threshold is chosen above it)
GRID = (0.05, 0.075, 0.1, 0.125, 0.15, 0.2, 0.25, 0.3, 0.35, 0.4, 0.5)
SAME = 0.3  # IoU at which two boxes are one fixture
TUNE_ORDER = ("fan", "recessed_light", "toilet", "water_heater", "light")  # light last: a fan's or a can's box wins


def _iou(a, b) -> float:
    ix, iy = max(0.0, min(a[2], b[2]) - max(a[0], b[0])), max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix * iy
    u = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / u if u > 0 else 0.0


def _inside(a, b) -> bool:
    cx, cy = (a[0] + a[2]) / 2, (a[1] + a[3]) / 2
    return b[0] <= cx <= b[2] and b[1] <= cy <= b[3]


def counts(boxes: list[list[float]], tau: dict[str, float]) -> dict[str, int]:
    """Fixtures per item: boxes over the item's threshold, one per place (non-maximum suppression); a light where a fan
    or a recessed light was found is that fixture."""
    kept: dict[str, list] = {}
    for it in QUERIES:
        bs = sorted((b for b in boxes if ITEM_OF[int(b[5])] == it and b[4] >= tau[it]), key=lambda b: -b[4])
        keep: list = []
        for b in bs:
            if all(_iou(b, k) < SAME for k in keep):
                keep.append(b)
        kept[it] = keep
    other = kept["fan"] + kept["recessed_light"]
    kept["light"] = [b for b in kept["light"] if all(_iou(b, o) < SAME and not _inside(b, o) for o in other)]
    return {it: len(v) for it, v in kept.items()}


def _cache(split: str) -> dict:
    p = OUT / f"boxes_{split}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def owl(split: str, cpu: bool = False) -> dict:
    """OWLv2 boxes (score >= FLOOR) for every usable photo of a split, cached by the photo's SHA-256."""
    import contextlib

    import torch
    from PIL import Image
    from transformers import Owlv2ForObjectDetection, Owlv2Processor

    from app import gpu_lock

    OUT.mkdir(parents=True, exist_ok=True)
    d, p = _cache(split), OUT / f"boxes_{split}.json"
    todo = [m for m in rph.members(split) if m["sha256"] not in d]
    dev = "cpu" if cpu or not torch.cuda.is_available() else "cuda"
    if dev == "cpu":
        torch.set_num_threads(2)  # beside a running GPU read: leave the CPU to it
    hold = contextlib.nullcontext() if dev == "cpu" else gpu_lock.hold(f"a2 owlv2 ({split})")
    with hold:
        proc = Owlv2Processor.from_pretrained(OWL)
        model = Owlv2ForObjectDetection.from_pretrained(OWL).to(dev).eval()
        for i, m in enumerate(todo):
            t0 = time.perf_counter()
            img = Image.open(rph.SRC / m["file"]).convert("RGB")
            side = max(img.size)  # the processor pads to a square: boxes come back in the padded frame
            inp = proc(text=[TEXTS], images=img, return_tensors="pt").to(dev)
            with torch.no_grad():
                out = model(**inp)
            post = getattr(proc, "post_process_grounded_object_detection", None) or proc.post_process_object_detection
            r = post(outputs=out, threshold=FLOOR, target_sizes=torch.tensor([[side, side]], device=dev))[0]
            boxes = [[round(float(v), 1) for v in b] + [round(float(s), 4), int(lab)]
                     for b, s, lab in zip(r["boxes"].tolist(), r["scores"].tolist(), r["labels"].tolist())]
            d[m["sha256"]] = {"file": m["file"], "size": list(img.size), "boxes": boxes,
                              "sec": round(time.perf_counter() - t0, 2), "device": dev}
            if i % 10 == 9 or i == len(todo) - 1:
                p.write_text(json.dumps(d), encoding="utf-8")
                print(f"{i + 1}/{len(todo)}", flush=True)
    return d


def _labelled(split: str) -> list[tuple[dict, dict]]:
    d = _cache(split)
    return [(m, d[m["sha256"]]) for m in rph.members(split) if m["sha256"] in d]


def tune() -> dict:
    """Each item's threshold on the dev split: the most photos with the labelled count exactly (ties: the higher
    threshold, fewer false boxes). Saved to owl/thresholds.json."""
    rows = _labelled("dev")
    tau = {it: 0.3 for it in QUERIES}
    report = {}
    for it in TUNE_ORDER:
        best = None
        for t in GRID:
            trial = {**tau, it: t}
            ok = n = 0
            for m, x in rows:
                c = (m["label"].get("counts") or {}).get(it)
                if isinstance(c, int):
                    n += 1
                    ok += counts(x["boxes"], trial)[it] == c
            if best is None or ok > best[1] or (ok == best[1] and t > best[0]):
                best = (t, ok, n)
        tau[it] = best[0]
        report[it] = {"threshold": best[0], "exact": best[1], "of": best[2]}
    out = {"tuned_at": time.strftime("%Y-%m-%d %H:%M:%S %z"), "split": "dev", "thresholds": tau, "dev_exact": report,
           "queries": QUERIES, "same_iou": SAME}
    (OUT / "thresholds.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def score(split: str, model: str | None = None) -> dict:
    """OWLv2's counts through D2's count path, beside the reader's, on the same photos and pairs (rooms_photo.score)."""
    from app.services.rooms import photo_room as pr

    model = model or settings.model_room_photo
    tau = json.loads((OUT / "thresholds.json").read_text(encoding="utf-8"))["thresholds"]
    reads = json.loads(rph.cache_path(model).read_text(encoding="utf-8"))
    rows = {"reader": [], "owlv2": []}
    exact = Counter()
    for m, x in _labelled(split):
        r = reads.get(m["sha256"])
        if m["set"] != "count" or not r or "content" not in r:
            continue
        lab, rd = m["label"], rph._as_room(r["content"])
        oc = counts(x["boxes"], tau)
        mine = {**rd, "items": [{"item": it, "count": oc[it], "reads_agree": True} for it in QUERIES]}
        got = {c["item"]: c for c in rd.get("items") or []}
        for it in rph.COUNT_ITEMS + ("recessed_light",):
            c = (lab.get("counts") or {}).get(it)
            if not isinstance(c, int):
                continue
            g = got.get(it) or {}
            exact[("reader", it)] += bool(g.get("reads_agree") and g.get("count") == c)
            exact[("owlv2", it)] += oc[it] == c
            exact[("n", it)] += 1
            if it == "recessed_light" or c < 1:
                continue
            kinds = ([("fits", c), ("extra", c + 1)] if lab["view"] == "whole_room" else
                     [("unseen", c + 1)] if lab["view"] in ("part_of_room", "close_up") else [])
            for pair, ea in kinds:
                for who, read in (("reader", rd), ("owlv2", mine)):
                    verdict, _ = pr.count_verdict(Decimal(ea), [read], it)
                    rows[who].append({"file": m["file"], "item": it, "pair": pair, "label": c, "ea": ea,
                                      "flagged": verdict == "count_differs"})
    out = {"split": split, "model": model, "thresholds": tau, "scored_at": time.strftime("%Y-%m-%d %H:%M:%S %z"),
           "exact_counts": {it: {"of": exact[("n", it)], "reader": exact[("reader", it)],
                                 "owlv2": exact[("owlv2", it)]} for it in rph.COUNT_ITEMS + ("recessed_light",)},
           "count_path": {who: rph._gate(rs) if rs else None for who, rs in rows.items()}}
    (OUT / f"score_{split}.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def boxes(model: str | None = None) -> dict:
    """SAM 2.1's input: how many damaged surfaces (light, moderate or heavy) the reader drew boxes for, per split."""
    model = model or settings.model_room_photo
    reads = json.loads(rph.cache_path(model).read_text(encoding="utf-8"))
    out = {}
    for split in ("dev", "held"):
        n = b = 0
        for m in rph.members(split, "condition"):
            r = reads.get(m["sha256"])
            for s in (r or {}).get("content", {}).get("surfaces") or []:
                if s.get("condition") in ("light", "moderate", "heavy"):
                    n += 1
                    b += bool(s.get("boxes"))
        out[split] = {"damaged_surfaces": n, "with_boxes": b}
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["owl", "tune", "score", "boxes"])
    ap.add_argument("--split", choices=["dev", "held"], default="dev")
    ap.add_argument("--model")
    ap.add_argument("--cpu", action="store_true")
    a = ap.parse_args(argv)
    getattr(sys.stdout, "reconfigure", lambda **_: None)(encoding="utf-8")
    if a.what == "owl":
        d = owl(a.split, a.cpu)
        print(len(d), "photos with OWLv2 boxes")
    elif a.what == "tune":
        print(json.dumps(tune()["dev_exact"], indent=1))
    elif a.what == "score":
        o = score(a.split, a.model)
        print(json.dumps(o["exact_counts"], indent=1))
        for who, g in o["count_path"].items():
            print(who, json.dumps({k: g[k] for k in ("flags", "right", "precision", "wilson_low", "found",
                                                     "fits_flagged", "unseen_flagged", "gate")} if g else None))
    else:
        print(json.dumps(boxes(a.model), indent=1))


if __name__ == "__main__":
    main()
