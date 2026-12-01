"""Photo triage eval (photo-v5, 26 Nov 2026): does the photo pipeline stop showing damage on photos that show none,
without missing the photos that do?

  python -m app.eval.triage --config v3 [--tag NAME] [--read-side 1024]      today's pipeline
  python -m app.eval.triage --config v5-a [--read-side 1280] [--only report]  photo-v5 (CONFIGS below)
  python -m app.eval.triage --claim CLM-90009 [--config v5-a]                  reviewers' clicks (counts only)
  python -m app.eval.triage --set collage --config v5-a+p                      two photos in one image (see below)

v5-a+p (panels on), v5-a+w (water check on) and v5-a+pw (both) are v5-a with the 30 Nov 2026 switches (PHOTO_PANELS,
PHOTO_WATER_CHECK) turned on for the run; every other config runs with both off, whatever backend/.env says.

Inputs (openly licensed photos and fictional documents, nothing from a real claim):
- seed/photos_triage (python -m seed.fetch_photos --set triage, labels.json): 25 photos that show no damage (elevators,
  lobbies, building fronts, signs, panels, labels, ceilings, floors, a roof, photographed documents) and 16 that do.
  Each is sent as an upload under a camera-like name (IMG_1001.jpg), so its file name gives nothing away; photo-v5
  also gets the text printed in it (OCR), as the app does.
- seed/out/TRIAGE/fire_report.pdf (python -m seed.generate_figures --triage): 8 photos printed in a report whose page
  heading sits right above uncaptioned context photos, found and captioned by load_pdf (as at ingest) and sent with the
  context pipeline.photo_context builds. One photo is printed twice: photo-v5 reuses the first copy's result.

Scores, per set and overall (a shown box: photo-v5 shows kept and unsure boxes; photo-v3 shows every observation):
- false damage: share of photos with no damage that show a box;
- missed damage: share of damage photos that show none; hidden: those of them not sent to a look either (filed as no
  damage);
- needs a look: share of photos sent to review (photo-v3: needs_review; photo-v5: the "look" group);
- wrong types: share of shown boxes on damage photos whose damage family (water, mould, fire, structure, other) is
  not one of the photo's labelled families;
- s/photo: wall-clock seconds per photo, model loads and swaps included (one photo at a time, as the app runs them);
- report: photos whose caption is the page heading, captions as they should be, copies reused.
Results: data/eval/triage_<tag>.json.

--set collage (30 Nov 2026, CLM-90011 p.4: one image holding two photos side by side, the full read put both boxes in
the left half): 24 two-up collages built in memory from the upload photos above, the same every run (seeded; both photos
resized to one height of 600 px, a gutter of 0 or 8 px white): 8 damage + clean, 8 clean + damage, 4 damage + damage of
different damage families, 4 clean + clean. Scored per panel (the panel's place is known from how the collage was
built): a shown box whose centre lies in panel k is "right panel" when panel k's labelled damage families include its
family, "wrong panel" when only the other panel's do, "false" when neither does; a damage panel without any shown box is
"missed". Also the whole image's group by kind of pair (clean + clean should be context; a pair with damage should not
be context: "hidden"), and in how many collages the panel step found the two photos. Results:
data/eval/triage_collage_<tag>.json.

--claim compares the stored photo outputs of a claim with its reviewers' clicks ("Looks right" = accepted, "No
damage here" = rejected, a dismissed box = a Correction "observation:<n>"), from data/app.db opened read-only, and
prints counts only. With --config it also re-runs that config on the clicked photos (nothing is written).
"""
from __future__ import annotations

import argparse
import io
import json
import random
import sqlite3
import sys
import time
from pathlib import Path

from PIL import Image

from app import gpu_lock
from app.config import settings
from app.vision import document as vdoc
from app.vision import figures as vfig
from app.vision import imagecheck
from app.vision.tasks.photo_v5 import FAMILY  # damage families (water, mould, fire, structure, other)

SEED = Path(__file__).resolve().parents[2] / "seed"
TRIAGE = SEED / "photos_triage"
REPORT = SEED / "out" / "TRIAGE"
QWEN = "qwen3-vl:4b-instruct"
MINICPM = "minicpm-v4.6:latest"
GEMMA = "gemma4:12b"
# v3 = today's photo-v3 (one full read per photo); v5-*: photo-v5 with the models of each step
CONFIGS = {
    "v3": {"pipeline": "v3", "read": QWEN},
    "v5-a": {"pipeline": "v5", "quick": QWEN, "read": QWEN, "second": None},
    "v5-b": {"pipeline": "v5", "quick": MINICPM, "read": QWEN, "second": None},
    "v5-c": {"pipeline": "v5", "quick": QWEN, "read": QWEN, "second": MINICPM},
    "v5-d": {"pipeline": "v5", "quick": QWEN, "read": QWEN, "second": GEMMA},
    # 30 Nov 2026: v5-a with the panel step (one image, several photos) and/or the water check (a reflection is not water)
    "v5-a+p": {"pipeline": "v5", "quick": QWEN, "read": QWEN, "second": None, "panels": True},
    "v5-a+w": {"pipeline": "v5", "quick": QWEN, "read": QWEN, "second": None, "water_check": True},
    "v5-a+pw": {"pipeline": "v5", "quick": QWEN, "read": QWEN, "second": None, "panels": True, "water_check": True},
}
COPY_DISTANCE = 6  # pHash bits: the same picture (services/evidence.COPY_DISTANCE)


def _printed(lines) -> list[dict]:
    return [{"text": l.text, "conf": l.conf} for l in lines]


def upload_items() -> list[dict]:
    labels = json.loads((TRIAGE / "labels.json").read_text(encoding="utf-8"))
    out = []
    for i, x in enumerate(labels, 1):
        data = (TRIAGE / x["file"]).read_bytes()
        out.append({"set": "upload", "id": x["file"], "data": data, "damage": x["damage"], "types": x["types"],
                    "scene": x["scene"], "ctx": {"where": "upload", "filename": f"IMG_{1000 + i}.jpg"}})
    return out


def report_items() -> list[dict]:
    """The report's photos as load_pdf finds them (captions included), matched to truth.json by box."""
    import fitz

    truth = json.loads((REPORT / "truth.json").read_text(encoding="utf-8"))
    name = next(iter(truth["files"]))
    c = vdoc.load_pdf(REPORT / name)
    found = [(p.number, f) for p in c.pages for f in (p.meta or {}).get("figures") or [] if f["kind"] == "photo"]
    per_page: dict[int, int] = {}
    for n, _ in found:
        per_page[n] = per_page.get(n, 0) + 1
    out = []
    with fitz.open(REPORT / name) as d:
        for t in truth["figures"]:
            best = max(((vfig._iou(f["bbox"], t["bbox"]), n, f) for n, f in found if n == t["page"]),
                       key=lambda x: x[0], default=None)
            if not best or best[0] < 0.5:
                out.append({"set": "report", "id": f"p{t['page']}#{t['k']}", "missing": True, **_truth(t)})
                continue
            _, n, f = best
            ctx = {"where": "figure", "doc_type": truth["files"][name]["doc_type"], "filename": name, "page": n,
                   "k": f["k"], "of": per_page[n], "caption": f["caption"], "nearby": f["nearby"]}
            out.append({"set": "report", "id": f"p{n}#{f['k']}", "data": vfig.crop(d[n - 1], f["bbox"]), "ctx": ctx,
                        "caption_found": f["caption"], "nearby_found": f["nearby"], **_truth(t),
                        "heading": truth["heading"]})
    return out


def _truth(t: dict) -> dict:
    return {"photo": t["photo"], "damage": t["damage"], "types": t["types"], "caption_true": t["caption"],
            "copy_of": t.get("copy_of"), "under_heading": t.get("under_heading")}


def run_photo(cfg: dict, data: bytes, ctx: dict | None, printed: list[dict] | None, read_side: int,
              reuse: dict | None = None) -> dict:
    """One photo through the config's pipeline, as the app runs it. Returns the stored content plus meta."""
    if cfg["pipeline"] == "v3":
        from app.vision.tasks.photo import analyze_photo

        return analyze_photo(data, cfg["read"], max_side=read_side, context=ctx)
    from app.vision.tasks import photo_v5

    if reuse is not None:
        return photo_v5.reuse(reuse, ctx)
    return photo_v5.analyze_photo_v5(data, context=ctx, printed=printed, quick_model=cfg["quick"],
                                     read_model=cfg["read"], second_model=cfg["second"], read_side=read_side,
                                     panels=bool(cfg.get("panels")), water_check=bool(cfg.get("water_check")))


def outcome(r: dict, pipeline: str) -> dict:
    """What a reviewer sees of one result: the boxes shown, whether it went to review, its group."""
    obs = r.get("observations") or []
    if pipeline == "v3":
        shown = obs
        look = bool(r.get("review"))
        group = "look" if look and obs else ("damage" if obs else "context")
        flag = r.get("caption_match") in ("no", "partly")  # photo-v3 sends these to review
    else:
        shown = [o for o in obs if o.get("check") in ("kept", "unsure")]
        group = r.get("group")
        look = group == "look"
        flag = bool(r.get("caption_mismatch"))
    return {"group": group, "look": look, "shown": [{"component": o.get("component"), "damage_type": o.get("damage_type"),
                                                     "check": o.get("check")} for o in shown],
            "withheld": len(r.get("withheld") or []), "subject": r.get("subject"), "caption_match": r.get("caption_match"),
            "caption_note": r.get("caption_note"), "caption_flag": flag}


def score(rows: list[dict]) -> dict:
    ok = [r for r in rows if "error" not in r and not r.get("missing")]
    clean = [r for r in ok if not r["damage"]]
    dmg = [r for r in ok if r["damage"]]
    false = [r for r in clean if r["shown"]]
    missed = [r for r in dmg if not r["shown"]]
    hidden = [r for r in missed if not r["look"]]  # filed as no damage: not even sent to a person
    boxes = [(b, r) for r in dmg for b in r["shown"]]
    wrong = [b for b, r in boxes if FAMILY.get(b["damage_type"], "other") not in {FAMILY.get(t, "other") for t in r["types"]}]
    secs = [r["seconds"] for r in ok]
    pct = (lambda a, b: round(100 * len(a) / len(b), 1) if b else None)
    return {"photos": len(rows), "errors": len(rows) - len(ok), "clean": len(clean), "damage": len(dmg),
            "false_damage_pct": pct(false, clean), "false_damage": f"{len(false)}/{len(clean)}",
            "missed_damage_pct": pct(missed, dmg), "missed_damage": f"{len(missed)}/{len(dmg)}",
            "hidden_damage": f"{len(hidden)}/{len(dmg)}",
            "look_pct": pct([r for r in ok if r["look"]], ok), "look": f"{sum(r['look'] for r in ok)}/{len(ok)}",
            "wrong_types_pct": pct(wrong, boxes), "wrong_types": f"{len(wrong)}/{len(boxes)}",
            "s_per_photo": round(sum(secs) / len(secs), 1) if secs else None, "total_s": round(sum(secs), 1),
            "false_photos": [r["id"] for r in false], "missed_photos": [r["id"] for r in missed]}


def report_checks(rows: list[dict]) -> dict:
    rep = [r for r in rows if r["set"] == "report" and not r.get("missing")]
    norm = (lambda s: " ".join((s or "").lower().split()))
    return {"photos_found": f"{len(rep)}/{sum(1 for r in rows if r['set'] == 'report')}",
            "heading_as_caption": sum(1 for r in rep if norm(r["caption_found"]) == norm(r["heading"])),
            "heading_as_nearby": sum(1 for r in rep if any(norm(x) == norm(r["heading"]) for x in r["nearby_found"])),
            "captions_ok": f"{sum(norm(r['caption_found']) == norm(r['caption_true']) for r in rep)}/{len(rep)}",
            # every caption of the report is true: a flag here sends a photo to a look for nothing
            "true_captions_flagged": f"{sum(1 for r in rep if r.get('caption_flag'))}/"
                                     f"{sum(1 for r in rep if r.get('caption_found'))}",
            "copies_reused": f"{sum(1 for r in rep if r.get('reused'))}/{sum(1 for r in rep if r.get('copy_of'))}"}


def run(config: str, read_side: int, only: str | None, limit: int | None) -> dict:
    cfg = CONFIGS[config]
    items = ([] if only == "report" else upload_items()) + ([] if only == "upload" else report_items())
    if limit:
        items = items[:limit]
    rows, done = [], []  # done: (phash, result) of this set's photos, for copies (photo-v5)
    for it in items:
        row = {k: v for k, v in it.items() if k not in ("data", "ctx")}
        if it.get("missing"):
            rows.append(row)
            print(f"  {it['id']:32s} NOT FOUND by load_pdf", flush=True)
            continue
        printed = None
        if cfg["pipeline"] == "v5":
            printed = _printed(vdoc.load_image(it["data"], ocr=True).pages[0].lines)
        ph = imagecheck.phash(it["data"])
        reuse = None
        if cfg["pipeline"] == "v5":
            reuse = next((r for s, h, r in done if s == it["set"] and imagecheck.hamming(h, ph) <= COPY_DISTANCE), None)
        t0 = time.time()
        try:
            r = run_photo(cfg, it["data"], it["ctx"], printed, read_side, reuse)
        except Exception as e:  # noqa: BLE001  (a failed call counts against the config)
            row.update(error=f"{type(e).__name__}: {e}"[:300], seconds=round(time.time() - t0, 2))
            rows.append(row)
            print(f"  {it['id']:32s} FAILED {row['error'][:80]}", flush=True)
            continue
        secs = round(time.time() - t0, 2)
        if cfg["pipeline"] == "v5" and reuse is None:
            done.append((it["set"], ph, r))
        o = outcome(r, cfg["pipeline"])
        row.update(o, seconds=secs, reused=reuse is not None, checks=r.get("checks"),
                   verdict=r.get("verdict"), agreement=r.get("agreement"))
        rows.append(row)
        tag = "DMG " if it["damage"] else "     "
        print(f"  {tag}{it['id']:32s} {o['group'] or '-':8s} shown={len(o['shown'])} withheld={o['withheld']} "
              f"{secs:5.1f}s :: {(o['subject'] or '')[:50]}", flush=True)
    res = {"config": config, "models": cfg, "read_side": read_side, "overall": score(rows),
           "upload": score([r for r in rows if r["set"] == "upload"]),
           "report": {**score([r for r in rows if r["set"] == "report"]), **report_checks(rows)}, "rows": rows}
    return res


# ---------------------------------------------------------------- collages: two photos in one image (--set collage)
COLLAGE_SEED = 30112026  # fixed: the same 24 collages every run
COLLAGE_HEIGHT = 600     # both photos are resized to this height
COLLAGE_GUTTERS = (0, 8)  # px of white between the photos, alternating
COLLAGE_KINDS = (("damage+clean", 8), ("clean+damage", 8), ("damage+damage", 4), ("clean+clean", 4))


def _families(types) -> set[str]:
    return {FAMILY.get(t, "other") for t in types}


def _cycle(pool: list, n: int, rng: random.Random) -> list:
    """n items from the pool in a seeded order, each once before any is used again."""
    out: list = []
    while len(out) < n:
        out += rng.sample(pool, len(pool))
    return out[:n]


def collage_pairs(labels: list[dict], seed: int = COLLAGE_SEED) -> list[tuple[str, dict, dict]]:
    """(kind, left label, right label) of the collages, from labels.json: the same every run. damage + damage pairs
    share no damage family (so a box can be told to be on the wrong photo)."""
    rng = random.Random(seed)
    dmg = sorted((x for x in labels if x["damage"]), key=lambda x: x["file"])
    clean = sorted((x for x in labels if not x["damage"]), key=lambda x: x["file"])
    n_dmg = sum(n for k, n in COLLAGE_KINDS if k in ("damage+clean", "clean+damage"))  # one damage photo each
    n_clean = sum(n * (2 if k == "clean+clean" else 1) for k, n in COLLAGE_KINDS if "clean" in k)
    dpool = iter(_cycle(dmg, n_dmg, rng))
    cpool = iter(_cycle(clean, n_clean, rng))
    disjoint = [(a, b) for i, a in enumerate(dmg) for b in dmg[i + 1:]
                if not _families(a["types"]) & _families(b["types"])]
    out: list[tuple[str, dict, dict]] = []
    for kind, n in COLLAGE_KINDS:
        if kind == "damage+damage":
            picks = rng.sample(disjoint, n)
            out += [(kind, *(p if rng.random() < 0.5 else p[::-1])) for p in picks]
        else:
            for _ in range(n):
                a, b = ((next(dpool), next(cpool)) if kind == "damage+clean" else
                        (next(cpool), next(dpool)) if kind == "clean+damage" else (next(cpool), next(cpool)))
                out.append((kind, a, b))
    return out


def make_collage(left: bytes, right: bytes, gutter: int) -> tuple[bytes, list[list[float]]]:
    """The two photos side by side at one height with `gutter` px of white between them (JPEG, in memory), and each
    photo's x range (0-1) in the result."""
    ims = []
    for data in (left, right):
        im = vdoc.open_image(data)
        ims.append(im.resize((max(1, round(im.width * COLLAGE_HEIGHT / im.height)), COLLAGE_HEIGHT), Image.LANCZOS))
    W = ims[0].width + gutter + ims[1].width
    canvas = Image.new("RGB", (W, COLLAGE_HEIGHT), (255, 255, 255))
    canvas.paste(ims[0], (0, 0))
    canvas.paste(ims[1], (ims[0].width + gutter, 0))
    buf = io.BytesIO()
    canvas.save(buf, "JPEG", quality=90)
    return buf.getvalue(), [[0.0, round(ims[0].width / W, 4)], [round((ims[0].width + gutter) / W, 4), 1.0]]


def collage_items() -> list[dict]:
    labels = json.loads((TRIAGE / "labels.json").read_text(encoding="utf-8"))
    out = []
    for i, (kind, a, b) in enumerate(collage_pairs(labels)):
        gutter = COLLAGE_GUTTERS[i % len(COLLAGE_GUTTERS)]
        data, xs = make_collage((TRIAGE / a["file"]).read_bytes(), (TRIAGE / b["file"]).read_bytes(), gutter)
        panels = [{"file": x["file"], "damage": x["damage"], "types": x["types"], "families": sorted(_families(x["types"])),
                   "x": rng_x} for x, rng_x in zip((a, b), xs)]
        out.append({"set": "collage", "id": f"c{i + 1:02d} {kind}", "data": data, "kind": kind, "gutter": gutter,
                    "panels": panels, "ctx": {"where": "upload", "filename": f"IMG_{2000 + i + 1}.jpg"}})
    return out


def _panel_at(bbox, panels: list[dict]) -> int | None:
    """The index of the panel a box's centre lies in (in a gutter: the nearest panel); None for a box with no place."""
    if not bbox or len(bbox) != 4:
        return None
    cx = (bbox[0] + bbox[2]) / 2
    inside = [i for i, p in enumerate(panels) if p["x"][0] <= cx <= p["x"][1]]
    if inside:
        return inside[0]
    return min(range(len(panels)), key=lambda i: min(abs(cx - panels[i]["x"][0]), abs(cx - panels[i]["x"][1])))


def collage_row(item: dict, r: dict, pipeline: str = "v5") -> dict:
    """One collage's result as a row: each shown box (photo-v5: kept and unsure; photo-v3: every observation) with the
    panel its centre lies in and its class: "right" (that panel's labelled families include the box's family), "wrong"
    (only the other panel's do), "false" (neither's), "unplaced" (the box has no place); and per panel how many boxes it
    got."""
    panels = [{**p, "boxes": 0} for p in item["panels"]]
    obs = r.get("observations") or []
    shown = obs if pipeline == "v3" else [o for o in obs if o.get("check") in ("kept", "unsure")]
    boxes = []
    for o in shown:
        k = _panel_at(o.get("bbox"), panels)
        fam = FAMILY.get(o.get("damage_type"), "other")
        if k is None:
            cls = "unplaced"
        else:
            panels[k]["boxes"] += 1
            own = set(panels[k]["families"])
            other = set().union(*(set(p["families"]) for i, p in enumerate(panels) if i != k))
            cls = "right" if fam in own else "wrong" if fam in other else "false"
        boxes.append({"damage_type": o.get("damage_type"), "check": o.get("check"), "bbox": o.get("bbox"),
                      "panel": None if k is None else k + 1, "panel_found": o.get("panel"), "family": fam, "cls": cls})
    group = r.get("group") if pipeline != "v3" else ("damage" if obs else "context")
    return {"set": "collage", "id": item["id"], "kind": item["kind"], "gutter": item["gutter"], "panels": panels,
            "boxes": boxes, "group": group, "look": group == "look",
            "found": len((r.get("meta") or {}).get("panels") or []),  # photos the panel step found (0: read whole)
            "withheld": len(r.get("withheld") or []), "subject": r.get("subject")}


def score_collage(rows: list[dict]) -> dict:
    """The collage set's counts (rows from collage_row, plus "seconds"; a row with "error" counts as an error only)."""
    ok = [r for r in rows if "error" not in r]
    boxes = [b for r in ok for b in r["boxes"]]
    n = {c: sum(1 for b in boxes if b["cls"] == c) for c in ("right", "wrong", "false", "unplaced")}
    dmg = [p for r in ok for p in r["panels"] if p["damage"]]
    clean = [p for r in ok for p in r["panels"] if not p["damage"]]
    missed = [p for p in dmg if not p["boxes"]]
    on_clean = [p for p in clean if p["boxes"]]
    has_dmg = [r for r in ok if r["kind"] != "clean+clean"]
    hidden = [r for r in has_dmg if r["group"] == "context"]  # a pair with damage filed as no damage
    pct = (lambda a, b: round(100 * a / b, 1) if b else None)
    groups: dict[str, dict[str, int]] = {}
    for r in ok:
        g = groups.setdefault(r["kind"], {})
        g[r["group"] or "-"] = g.get(r["group"] or "-", 0) + 1
    secs = [r["seconds"] for r in ok if r.get("seconds") is not None]
    return {"collages": len(rows), "errors": len(rows) - len(ok), "boxes": len(boxes), **{f"{k}_panel": v for k, v in n.items()
            if k in ("right", "wrong")}, "false": n["false"], "unplaced": n["unplaced"],
            "right_panel_pct": pct(n["right"], len(boxes)), "wrong_panel_pct": pct(n["wrong"], len(boxes)),
            "false_pct": pct(n["false"], len(boxes)), "damage_panels": len(dmg), "missed": f"{len(missed)}/{len(dmg)}",
            "missed_pct": pct(len(missed), len(dmg)), "clean_panels": len(clean),
            "clean_panels_with_a_box": f"{len(on_clean)}/{len(clean)}",
            "hidden_collages": f"{len(hidden)}/{len(has_dmg)}", "groups": groups,
            "panels_found": f"{sum(1 for r in ok if r['found'] >= 2)}/{len(ok)}",
            "s_per_collage": round(sum(secs) / len(secs), 1) if secs else None,
            "missed_list": [f"{r['id']} #{i + 1}" for r in ok for i, p in enumerate(r["panels"])
                            if p["damage"] and not p["boxes"]],
            "wrong_list": [f"{r['id']} {b['damage_type']}" for r in ok for b in r["boxes"] if b["cls"] == "wrong"]}


def run_collage(config: str, read_side: int, limit: int | None = None) -> dict:
    """The collage set through one config (one collage at a time, as the app runs photos). Needs the models: run it
    only on the GPU."""
    cfg = CONFIGS[config]
    items = collage_items()[:limit] if limit else collage_items()
    rows = []
    for it in items:
        printed = _printed(vdoc.load_image(it["data"], ocr=True).pages[0].lines) if cfg["pipeline"] == "v5" else None
        t0 = time.time()
        try:
            r = run_photo(cfg, it["data"], it["ctx"], printed, read_side)
        except Exception as e:  # noqa: BLE001  (a failed call counts against the config)
            rows.append({"id": it["id"], "kind": it["kind"], "error": f"{type(e).__name__}: {e}"[:300],
                         "seconds": round(time.time() - t0, 2)})
            print(f"  {it['id']:30s} FAILED {rows[-1]['error'][:80]}", flush=True)
            continue
        row = collage_row(it, r, cfg["pipeline"])
        row.update(seconds=round(time.time() - t0, 2), verdict=r.get("verdict"), checks=r.get("checks"))
        rows.append(row)
        cls = ",".join(f"{b['cls']}@{b['panel']}" for b in row["boxes"]) or "no box"
        print(f"  {it['id']:30s} {row['group'] or '-':8s} found={row['found']} {cls} {row['seconds']:5.1f}s", flush=True)
    return {"config": config, "models": cfg, "read_side": read_side, "collage": score_collage(rows), "rows": rows}


# ---------------------------------------------------------------- reviewers' clicks on a real claim (counts only)
def claim_mode(claim_id: str, config: str | None, read_side: int, db_path: Path | None = None) -> dict:
    """Stored photo outputs against the reviewers' clicks. The database is opened read-only; only counts are kept."""
    from app.services import photos as ph

    db = db_path or settings.data_dir / "app.db"
    con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    outs = con.execute("SELECT id, document_id, review_status, needs_review, content FROM ai_outputs WHERE claim_id = ? "
                       "AND output_type = 'image_observation' AND review_status != 'superseded'", (claim_id,)).fetchall()
    corr = con.execute("SELECT ai_output_id, field, corrected_value FROM corrections WHERE claim_id = ? AND entity = "
                       "'ai_output' AND field LIKE 'observation:%'", (claim_id,)).fetchall()
    dismissed: dict[str, set[int]] = {}
    for c in corr:
        if c["corrected_value"] == "dismissed":
            dismissed.setdefault(c["ai_output_id"], set()).add(int(c["field"].split(":", 1)[1]))
    groups: dict[str, int] = {}
    pairs: dict[str, int] = {}
    clicked = []
    for o in outs:
        content = json.loads(o["content"]) if isinstance(o["content"], str) else o["content"]
        g = ph.derive(content)["group"] or "none"
        groups[g] = groups.get(g, 0) + 1
        click = {"accepted": "looks_right", "corrected": "looks_right", "rejected": "no_damage_here"}.get(o["review_status"])
        if click:
            pairs[f"{click} / {g}"] = pairs.get(f"{click} / {g}", 0) + 1
            clicked.append((o, content, click))
    res = {"claim": claim_id, "photo_outputs": len(outs), "stored_groups": groups,
           "clicks": {"looks_right": sum(1 for _, _, c in clicked if c == "looks_right"),
                      "no_damage_here": sum(1 for _, _, c in clicked if c == "no_damage_here"),
                      "boxes_dismissed": sum(len(v) for v in dismissed.values())},
           "click_vs_stored_group": pairs}
    if config and clicked:
        cfg = CONFIGS[config]
        truth_damage = {}
        for o, content, click in clicked:  # what the reviewer's click says the photo shows
            shown = [i for i, b in enumerate(content.get("observations") or []) if i not in dismissed.get(o["id"], set())]
            truth_damage[o["id"]] = click == "looks_right" and ph.derive(content)["group"] == "damage" and bool(shown)
        rows = []
        for o, content, click in clicked:
            doc = con.execute("SELECT storage_path, meta FROM documents WHERE id = ?", (o["document_id"],)).fetchone()
            from app.services import storage

            data = storage.abs_path(doc["storage_path"]).read_bytes()
            lines = con.execute("SELECT lines FROM pages WHERE document_id = ? AND number = 1",
                                (o["document_id"],)).fetchone()
            printed = json.loads(lines["lines"]) if lines and lines["lines"] else []
            t0 = time.time()
            r = run_photo(cfg, data, content.get("context"), printed, read_side)
            out = outcome(r, cfg["pipeline"])
            rows.append({"damage": truth_damage[o["id"]], "shown": out["shown"], "look": out["look"], "types": [],
                         "id": "-", "seconds": round(time.time() - t0, 2)})
        s = score(rows)
        res["rerun"] = {k: s[k] for k in ("photos", "false_damage", "missed_damage", "look", "s_per_photo")}
    con.close()
    return res


def main(argv=None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", choices=sorted(CONFIGS))
    ap.add_argument("--tag", help="results file name (default: the config, plus the read side when not 1024)")
    ap.add_argument("--read-side", type=int, default=1024, help="long side of the full read's image (1024 or 1280)")
    ap.add_argument("--only", choices=("upload", "report"))
    ap.add_argument("--set", dest="photo_set", choices=("triage", "collage"), default="triage",
                    help="triage: the upload photos and the report (default); collage: 24 two-up collages (see the top)")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--claim", help="compare a claim's reviewer clicks with its photo outputs (counts only)")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    if a.claim:
        if a.config:
            with gpu_lock.hold(f"eval triage claim ({a.config})"):
                res = claim_mode(a.claim, a.config, a.read_side)
        else:
            res = claim_mode(a.claim, None, a.read_side)
        print(json.dumps(res, indent=1))
        return
    if not a.config:
        ap.error("--config is required (or --claim)")
    if not (TRIAGE / "labels.json").exists():
        ap.error("no test photos: python -m seed.fetch_photos --set triage")
    if a.photo_set == "collage":
        if a.only:
            ap.error("--only goes with the triage set, not the collage set")
        tag = a.tag or (a.config + ("" if a.read_side == 1024 else f"_{a.read_side}"))
        with gpu_lock.hold(f"eval triage collage ({tag})"):
            res = run_collage(a.config, a.read_side, a.limit)
        out = settings.data_dir / "eval" / f"triage_collage_{tag}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
        print("collage:", json.dumps({k: v for k, v in res["collage"].items() if not k.endswith("_list")}),
              flush=True)
        print(f"-> {out}", flush=True)
        return
    if a.only != "upload" and not (REPORT / "truth.json").exists():
        from seed.generate_figures import build_fire_report
        build_fire_report()
    tag = a.tag or (a.config + ("" if a.read_side == 1024 else f"_{a.read_side}"))
    with gpu_lock.hold(f"eval triage ({tag})"):
        res = run(a.config, a.read_side, a.only, a.limit)
    out = settings.data_dir / "eval" / f"triage_{tag}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    for k in ("overall", "upload", "report"):
        print(k + ":", json.dumps({x: v for x, v in res[k].items() if not x.endswith("_photos")}), flush=True)
    print(f"-> {out}", flush=True)


if __name__ == "__main__":
    main()
