"""Whole-item check v2 (photo-checks-v2, 7 Dec 2026): the item and its damage outlined by SAM 3 (Meta's promptable
concept segmentation, arXiv 2511.16719), so "how much of the door is damaged" is measured on pixels instead of guessed
from a box.

Why v1 failed its held-out score (HANDOFF 47): its "smaller" side never fired (0 of 32). It needed a damage box from the
photo reader on the item (NEEDS_A_BOX), and the photo model's item box was often cut at the frame, so the photo was not
judged. v2 takes the item's outline from SAM 3 (the item phrase the text names), and the damage from SAM 3's outlines
of damage phrases (rust, hole, crack, broken glass, burn, stain, peeling paint) inside the item, beside the photo
reader's kept boxes. The share is |damage within the item| / |item|, on the item's own pixels.

Dev: every text of app.eval.scope_texts (the 28 Nov / 30 Nov / 1 Dec sets; their one held-out score was spent on 1 Dec,
so all are dev now). The fresh set's whole-item tests (app.eval.pc2_fresh, labels "small" / "large" / "between") are
scored once after the freeze.

    python -m app.eval.scope_v2 sam          SAM 3 outlines for every (photo, item) a text needs (CPU; cached)
    python -m app.eval.scope_v2 score        the v2 rule on dev, with the thresholds grid (code only)
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import numpy as np

from app.config import settings

OUT = settings.data_dir / "eval" / "scope_v2"
MODEL = "facebook/sam3"
GRID = 128  # masks are kept as GRID x GRID bit grids (enough for shares; ~2 KB a mask)
ITEM_WORDS = {  # component -> (word in the text -> SAM phrase); the first phrase is the fallback
    "door": [("garage door", "garage door"), ("door", "door")],
    "window": [("window", "window"), ("glass", "window")],
    "cabinet_counter": [("counter", "countertop"), ("vanity", "vanity cabinet"), ("cabinet", "cabinet")],
    "fixture": [("light", "light fixture"), ("lamp", "lamp"), ("fixture", "light fixture"), ("fan", "ceiling fan")],
    "equipment": [("panel", "electrical panel"), ("motor", "motor"), ("machine", "machine"), ("unit", "machine")],
    "appliance": [("refrigerator", "refrigerator"), ("fridge", "refrigerator"), ("stove", "stove"),
                  ("range", "stove"), ("oven", "oven"), ("washer", "washing machine"), ("dryer", "dryer"),
                  ("dishwasher", "dishwasher"), ("water heater", "water heater"), ("appliance", "appliance")],
    "plumbing": [("urinal", "urinal"), ("toilet", "toilet"), ("sink", "sink"), ("basin", "sink"),
                 ("tub", "bathtub"), ("faucet", "faucet"), ("shower", "shower")],
    "shelving": [("shelv", "shelf"), ("shelf", "shelf"), ("rack", "rack")],
    "signage": [("sign", "sign")],
}
DAMAGE_PHRASES = ["rust", "hole", "crack", "broken glass", "burn mark", "stain", "peeling paint", "dent",
                  "missing piece"]


def item_phrase(component: str, text: str) -> str:
    t = text.lower()
    for word, phrase in ITEM_WORDS.get(component, []):
        if re.search(rf"\b{re.escape(word)}", t):
            return phrase
    opts = ITEM_WORDS.get(component)
    return opts[-1][1] if opts else component.replace("_", " ")


# ---------------------------------------------------------------- SAM 3 (CPU by default: the GPU is Ollama's)
_model = None


def _load(device: str = "cpu"):
    global _model
    if _model is None:
        import torch
        from transformers import Sam3Model, Sam3Processor

        torch.set_num_threads(max(1, (torch.get_num_threads() or 4)))
        proc = Sam3Processor.from_pretrained(MODEL)
        model = Sam3Model.from_pretrained(MODEL).to(device).eval()
        _model = (proc, model, device)
    return _model


def pack(mask: np.ndarray) -> str:
    from PIL import Image

    small = np.array(Image.fromarray(mask.astype(np.uint8) * 255).resize((GRID, GRID), Image.NEAREST)) > 127
    return np.packbits(small.reshape(-1)).tobytes().hex()


def unpack(h: str) -> np.ndarray:
    return np.unpackbits(np.frombuffer(bytes.fromhex(h), dtype=np.uint8))[: GRID * GRID].reshape(GRID, GRID).astype(bool)


def segment(image: bytes, phrases: list[str], threshold: float = 0.3) -> dict[str, list[dict]]:
    """Every instance SAM 3 finds for each phrase: {"score", "box" (0-1 x0 y0 x1 y1), "area" (share of the photo),
    "mask" (packed GRID x GRID bits)}. The image is encoded once and reused for every phrase."""
    import io

    import torch
    from PIL import Image, ImageOps

    proc, model, device = _load()
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(image))).convert("RGB")
    im.thumbnail((1280, 1280))
    w, h = im.size
    out: dict[str, list[dict]] = {}
    with torch.inference_mode():
        px = proc(images=im, return_tensors="pt").to(device)
        vis = model.get_vision_features(pixel_values=px.pixel_values)
        for ph in phrases:
            ti = proc(text=ph, return_tensors="pt").to(device)
            o = model(vision_embeds=vis, input_ids=ti.input_ids, attention_mask=ti.get("attention_mask"))
            r = proc.post_process_instance_segmentation(o, threshold=threshold, mask_threshold=0.5,
                                                        target_sizes=[(h, w)])[0]
            got = []
            for s, b, m in zip(r["scores"].tolist(), r["boxes"].tolist(), r["masks"]):
                m = m.cpu().numpy().astype(bool)
                got.append({"score": round(float(s), 4),
                            "box": [round(b[0] / w, 4), round(b[1] / h, 4), round(b[2] / w, 4), round(b[3] / h, 4)],
                            "area": round(float(m.mean()), 5), "mask": pack(m)})
            out[ph] = got
    return out


# ---------------------------------------------------------------- dev: the scope texts
def _load_json(f: Path) -> dict:
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def _save(f: Path, d: dict) -> None:
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d), encoding="utf-8")
    tmp.replace(f)


def units() -> tuple[dict, list[dict]]:
    from app.eval import scope as s1

    photos, us = s1.load("all")
    for u in us:
        u["mentions"] = [{"component": m.component, "said": said, "phrase": item_phrase(m.component, u["text"])}
                         for m, said in s1.mentions(u)]
    return photos, us


def stage_sam(limit: int | None = None) -> None:
    from app.eval import claim_check as cce

    photos, us = units()
    cache = _load_json(OUT / "sam.json")
    need: dict[str, set[str]] = {}
    for u in us:
        for m in u["mentions"]:
            need.setdefault(u["photo"], set()).add(m["phrase"])
    for n, (photo, items) in enumerate(sorted(need.items())[:limit]):
        rec = cache.setdefault(photo, {})
        todo = [p for p in sorted(items) + DAMAGE_PHRASES if p not in rec]
        if not todo:
            continue
        t0 = time.time()
        rec.update(segment(cce._image(photo, photos), todo))
        _save(OUT / "sam.json", cache)
        print(f"{n + 1:3}/{len(need)} {photo:40} {len(todo)} phrases {time.time() - t0:5.1f}s "
              f"items {[(p, len(rec[p])) for p in sorted(items)]}", flush=True)


def measure(rec: dict, phrase: str, v5_boxes: list[list[float]], min_score: float = 0.5) -> dict | None:
    """The item's outline (the best-scoring instance of its phrase) and the damage on it: by SAM's damage outlines and
    by the photo reader's kept boxes. None when SAM finds no such item."""
    inst = [x for x in rec.get(phrase) or [] if x["score"] >= min_score]
    if not inst:
        return None
    best = max(inst, key=lambda x: (x["score"], x["area"]))
    item = unpack(best["mask"])
    n = item.sum()
    if n == 0:
        return None
    dmg = np.zeros_like(item)
    per = {}
    for ph in DAMAGE_PHRASES:
        acc = np.zeros_like(item)
        for x in rec.get(ph) or []:
            if x["score"] >= min_score:
                acc |= unpack(x["mask"])
        per[ph] = round(float((acc & item).sum() / n), 4)
        dmg |= acc
    box = np.zeros_like(item)
    for b in v5_boxes:
        x0, y0, x1, y1 = (int(round(v * GRID)) for v in b)
        box[max(0, y0):min(GRID, y1 + 1), max(0, x0):min(GRID, x1 + 1)] = True
    bx = best["box"]
    edges = sum([bx[0] <= 0.01, bx[1] <= 0.01, bx[2] >= 0.99, bx[3] >= 0.99])
    return {"score": best["score"], "item_area": best["area"], "edges": edges,
            "share_sam": round(float((dmg & item).sum() / n), 4), "share_box": round(float((box & item).sum() / n), 4),
            "per": per}


# ---------------------------------------------------------------- the v2 rule, fitted on dev
# Each key's strictest value first (scope.fit's tie rule). share: "sam" (SAM's damage outlines in the item) or "max"
# (that or the photo reader's kept boxes, whichever is larger: a damage SAM misses is not read as no damage).
FIT_GRID = {"small": [0.1, 0.2, 0.3], "big": [0.6, 0.45, 0.3], "edges": [0, 1], "share": ["max", "sam"]}
SEV = {"minor": 1, "moderate": 2, "severe": 3}
# A text that replaces a part of the item ("bowl only", "louver blades, left sash", "the glass") does not ask for the
# whole item, so it is not checked as one (dev 7 Dec: the only two wrong flags with the item whole in frame).
PART_ONLY = re.compile(r"\b(?:only|blades?|sash(?:es)?|panes?|glass|glazing|handles?|hinges?|locks?|knobs?|hardware|"
                       r"bowl|seat|lid)\b", re.I)


def item_reading(rec: dict, phrase: str, component: str, kept: list[dict]) -> dict | None:
    """SAM's item outline and the damage on it (measure), with the worst severity of the reader's kept boxes of the
    same part."""
    mine = [b for b in kept if b.get("component") == component and b.get("bbox")]
    m = measure(rec, phrase, [b["bbox"] for b in mine])
    if m is None:
        return None
    return {**m, "worst": max((SEV.get(b.get("severity") or "", 0) for b in mine), default=0)}


def call(m: dict | None, p: dict) -> str | None:
    """"small" / "large" / "between" for the share of the item the photo shows damaged; None when SAM found no such
    item or the item runs off more than p["edges"] frame edges (the whole item is not in frame)."""
    if m is None or m["edges"] > p["edges"]:
        return None
    share = m["share_sam"] if p["share"] == "sam" else max(m["share_sam"], m["share_box"])
    return "small" if share <= p["small"] and m["worst"] < 3 else "large" if share >= p["big"] else "between"


def verdict_v2(said: str, m: dict | None, p: dict) -> str:
    c = call(m, p)
    if c is None:
        return "no_reading"
    return "smaller" if said == "big" and c == "small" else "larger" if said == "small" and c == "large" else "not_flagged"


def dev_rows(p: dict) -> list[dict]:
    from app.eval import scope as s1

    _, us = units()
    sam, v5c = _load_json(OUT / "sam.json"), s1.v5_readings()
    rows = []
    for u in us:
        v = "not_checked" if not u["mentions"] or PART_ONLY.search(u["text"]) else "no_reading"
        kept, _ = s1.boxes(v5c.get(u["photo"]))
        for x in (u["mentions"] if v != "not_checked" else []):
            got = verdict_v2(x["said"], item_reading(sam.get(u["photo"]) or {}, x["phrase"], x["component"], kept), p)
            if got in ("smaller", "larger"):
                v = got
                break
            if got == "not_flagged":
                v = got
        rows.append({**{k: u[k] for k in ("id", "photo", "kind", "text", "label")}, "verdict": v})
    return rows


def fit_dev() -> dict:
    """Every FIT_GRID setting on dev against the frozen scope bars (prereg.BARS); the passing one with the most right flags,
    then the fewest wrong, then the strictest. None passing: reported, and the check stays off."""
    import itertools

    from app.eval import prereg
    from app.eval import scope as s1

    table, best = [], None
    for vals in itertools.product(*FIT_GRID.values()):
        p = dict(zip(FIT_GRID, vals))
        s = s1.summarize(dev_rows(p))
        g, ok = s["gates"], s1.gates_pass(s, prereg.BARS)
        table.append({**p, "pass": ok, **{k: g[k] for k in ("flags", "right", "precision", "wilson_low", "fits_flagged",
                                                           "unseen_flagged", "smaller_caught", "larger_caught")}})
        key = (ok, g["right"], -(g["flags"] - g["right"]))
        if best is None or key > best[0]:
            best = (key, p, g)
    out = {"params": best[1] if best[0][0] else None, "best": {**best[1], **best[2]}, "passing": sum(r["pass"] for r in table),
           "tried": len(table), "bars": prereg.BARS, "table": table}
    _save(OUT / "fit.json", out)
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["sam", "score"])
    ap.add_argument("--limit", type=int)
    a = ap.parse_args(argv)
    getattr(sys.stdout, "reconfigure", lambda **_: None)(encoding="utf-8")
    if a.what == "sam":
        stage_sam(a.limit)
    else:
        f = fit_dev()
        for r in sorted(f["table"], key=lambda r: (-r["pass"], -r["right"], r["flags"] - r["right"]))[:12]:
            print(r)
        print("passing", f["passing"], "of", f["tried"], "->", f["params"])


if __name__ == "__main__":
    main()
