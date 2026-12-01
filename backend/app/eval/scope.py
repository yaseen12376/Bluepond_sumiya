"""scope-v1 eval (1 Dec 2026): does EVD.scope_photo (services/scope_photo.py) flag the texts that ask for more, or
less, than a photo of the whole item shows, and only those?

Texts and labels: app.eval.scope_texts (smaller / larger / fits / unseen, written by one agent who looked at each photo
and labelled again, blind, by another; disagreements decided by a third or dropped). Dev: the photos claims-v2 was tuned
on (app.eval.photo_texts.PHOTOS). Held out: the 30 Nov test photos (seed/photos_claims) and the 1 Dec photos
(seed/photos_scope). The pre-registration (data/eval/prereg_1dec.json, docs/scope_v1/prereg.md) froze the rule, the
fitting grid, the bars and the prior before the 1 Dec photos were downloaded; this eval reads them from there.

  python -m app.eval.scope --stage plan [--split all]       what each text asks for (code only): checkable texts per
                                                            label, the item boxes and photo readings still missing
  python -m app.eval.scope --stage v5 --split held          photo-v5 on the photos with no reading yet (GPU)
  python -m app.eval.scope --stage items --split dev|held   the item box of each photo and item a text needs (GPU)
  python -m app.eval.scope --stage score --split dev --fit  fit SCOPE_SMALL / SCOPE_BIG on dev (code only)
  python -m app.eval.scope --stage score --split held       once, at the dev fit (code only); a second run prints
                                                            the stored result

The text side is the app's own (descriptions.line_mention for an estimate line, text_mentions for a report sentence,
scope_photo.says); the photo side too (scope_photo.reading and verdict over photo-v5's kept and unsure boxes, the
item box from vision/tasks/item_box.read). Each text is about one photo, so the eval links it to that photo directly
(the app links a text to the photos it cites). Photo-v5 readings: the claims-v2 eval's cache
(data/eval/claim_check/v5.json: dev and 30 Nov photos read on 28 Nov, the 1 Dec photos by today's code); a cached photo
that today's panel step would split is read again into data/eval/scope/v5_reread.json. Item boxes:
data/eval/scope/items.json. Synthetic texts and openly licensed photos only.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import sys
import time
from pathlib import Path

from app import gpu_lock
from app.config import settings
from app.eval import claim_check as cce
from app.eval import prereg
from app.services import descriptions as ds
from app.services import photos as ph
from app.services import scope_photo as sp
from app.vision.tasks import item_box as ib

OUT = settings.data_dir / "eval" / "scope"
V5 = cce.OUT / "v5.json"
LABELS = ("smaller", "larger", "fits", "unseen")
FLAG = ("smaller", "larger")
SPLITS = {"dev": ("dev",), "test": ("test",), "scope": ("scope",), "held": ("test", "scope"), "all": ("dev", "test", "scope")}
DOC = {"estimate_line": "estimate", "report": "adjuster_report", "caption": "adjuster_report", "damage_item": "adjuster_report"}
HERE = Path(__file__).resolve()


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else "missing"


# ---------------------------------------------------------------- the eval set
def load(split: str) -> tuple[dict, list[dict]]:
    """(photos {name: (folder, what it shows)}, units [{id, split, photo, kind, text, label}])."""
    from app.eval import scope_texts as st

    sets = SPLITS[split]
    units = [{"id": f"{s}:{i}", "split": s, "photo": p, "kind": k, "text": t, "label": lab}
             for i, (p, s, k, t, lab) in enumerate(st.TEXTS) if s in sets]
    return {u["photo"]: st.PHOTOS[u["photo"]] for u in units}, units


SET_MODULE = {"dev": "photo_texts", "test": "photo_texts_test", "scope": "photo_texts_scope"}


def check_sets(units: list[dict]) -> list[str]:
    """Texts whose photo is not in its set as the pre-registration names it (dev: photo_texts.PHOTOS, test:
    photo_texts_test.PHOTOS, scope: photo_texts_scope.PHOTOS)."""
    import importlib

    have = {s: set(importlib.import_module(f"app.eval.{SET_MODULE[s]}").PHOTOS) for s in {u["split"] for u in units}}
    return sorted({f"{u['split']}:{u['photo']}" for u in units if u["photo"] not in have[u["split"]]})


def mentions(u: dict) -> list[tuple[ds.Mention, str]]:
    """The text's mentions of an item that ask for a lot ("big") or a little ("small"), read by the app's code."""
    base = {"kind": u["kind"], "document_id": "eval", "doc_type": DOC.get(u["kind"], "other")}
    if u["kind"] == "estimate_line":
        m = ds.line_mention({"description": u["text"]}, None, base)
        ms = [m] if m else []
    else:
        ms = ds.text_mentions(u["text"], base)
    return [(m, said) for m in ms if m.component in sp.ITEMS and m.present and (said := sp.says(m))]


def item_key(photo: str, item: str) -> str:
    return f"{photo}|{item}|{ib.PROMPT_VERSION}"


def needs(units: list[dict]) -> list[tuple[str, str]]:
    return sorted({(u["photo"], m.component) for u in units for m, _ in mentions(u)})


def v5_readings() -> dict:
    return {**cce._load(V5), **cce._load(OUT / "v5_reread.json")}


def boxes(entry: dict | None) -> tuple[list[dict], list[dict]]:
    """(kept, unsure) damage boxes, as services/scope_photo.photo_data gives them for a photo no one reviewed yet."""
    kept = [{**b, "index": i} for i, b in ph.kept(entry or {}, "needs_review")]
    unsure = [b for b in (entry or {}).get("observations") or [] if b.get("check") == "unsure"]
    return kept, unsure


def stale(photos: dict) -> list[str]:
    """Photos with a cached reading that today's panel step would split (read before it existed): read them again."""
    from app.vision import panels

    v5c = cce._load(V5)
    have = cce._load(OUT / "v5_reread.json")
    if not settings.photo_panels:
        return []
    return sorted(n for n in photos if n in v5c and n not in have and panels.find_panels(cce._image(n, photos)))


# ---------------------------------------------------------------- stages (GPU)
def stage_v5(photos: dict) -> None:
    from app.vision.tasks import photo_v5 as v5

    v5c = cce._load(V5)
    cce.stage_v5(sorted(n for n in photos if n not in v5c), photos)  # the claims-v2 cache: C4 reads the same
    again = cce._load(OUT / "v5_reread.json")
    for n in stale(photos):
        t0 = time.time()
        r = v5.analyze_photo_v5(cce._image(n, photos))
        again[n] = {**{k: v for k, v in r.items() if k != "meta"}, "seconds": round(time.time() - t0, 1)}
        print(f"v5 again {n:40} {len(r['observations'])} box(es)", flush=True)
        cce._save(OUT / "v5_reread.json", again)


def stage_items(units: list[dict], photos: dict) -> None:
    cache = cce._load(OUT / "items.json")
    for photo, item in needs(units):
        k = item_key(photo, item)
        if k in cache:
            continue
        t0 = time.time()
        content, meta = ib.read(cce._image(photo, photos), item)
        cache[k] = {"content": content, "model": meta.get("model"), "prompt_version": meta.get("prompt_version"),
                    "box_raw": meta.get("box_raw"), "seconds": round(time.time() - t0, 1)}
        print(f"item {photo:38} {item:16} {content['present']:7} whole={content['whole']} {cache[k]['seconds']}s", flush=True)
        cce._save(OUT / "items.json", cache)


# ---------------------------------------------------------------- scoring (code only)
def verdict_of(u: dict, v5c: dict, items: dict, small: float, big: float) -> dict:
    """smaller / larger (a flag), not_flagged (measured, no flag), no_reading (the item not found, or no photo of the
    whole item), not_checked (the text names no item with an amount)."""
    ms = mentions(u)
    if not ms:
        return {"verdict": "not_checked", "measures": []}
    kept, unsure = boxes(v5c.get(u["photo"]))
    out: dict = {"verdict": "no_reading", "measures": []}
    for m, said in ms:
        r = sp.reading(u["photo"], u["photo"], (items.get(item_key(u["photo"], m.component)) or {}).get("content"), kept, unsure)
        if r is None:
            continue
        meas = {"item": m.component, "said": said, "share": r.share, "worst": r.worst, "whole": r.whole,
                "unsure": r.unsure, "unknown": r.unknown, "boxes": len(r.boxes)}
        out["measures"].append(meas)
        v = sp.verdict(said, [r], small, big)
        if v:
            return {"verdict": v[0], "measures": out["measures"]}
        if r.whole:
            out["verdict"] = "not_flagged"
    return out


def summarize(rows: list[dict]) -> dict:
    by: dict = {lab: {"n": 0} for lab in LABELS}
    for r in rows:
        b = by[r["label"]]
        b["n"] += 1
        b[r["verdict"]] = b.get(r["verdict"], 0) + 1
    flagged = [r for r in rows if r["verdict"] in FLAG]
    right = sum(1 for r in flagged if r["verdict"] == r["label"])
    fits = [r for r in rows if r["label"] == "fits"]
    unseen = [r for r in rows if r["label"] == "unseen"]

    def caught(lab: str) -> str:
        return f"{by[lab].get(lab, 0)}/{by[lab]['n']}"

    g = {"flags": len(flagged), "right": right, "precision": round(right / len(flagged), 3) if flagged else None,
         "wilson_low": cce.wilson_low(right, len(flagged)),
         "fits_flagged": round(sum(1 for r in fits if r["verdict"] in FLAG) / len(fits), 3) if fits else None,
         "unseen_flagged": sum(1 for r in unseen if r["verdict"] in FLAG), "n_unseen": len(unseen),
         "smaller_caught": caught("smaller"), "larger_caught": caught("larger")}
    return {"by_label": by, "gates": g, "rows": rows}


def score(units: list[dict], v5c: dict, items: dict, small: float, big: float) -> dict:
    rows = [{**{k: u[k] for k in ("id", "split", "photo", "kind", "text", "label")}, **verdict_of(u, v5c, items, small, big)}
            for u in units]
    return summarize(rows)


def gates_pass(s: dict, bars: dict) -> bool:
    g = s["gates"]
    return ((g["precision"] or 0) >= bars["precision"] and (g["wilson_low"] or 0) >= bars["wilson_low"]
            and (g["fits_flagged"] or 0) <= bars["fits_flagged_max"]
            and g["unseen_flagged"] <= max(1, math.floor(bars["unseen_flagged_max_share"] * g["n_unseen"])))


def fit(units: list[dict], v5c: dict, items: dict, frozen: dict) -> dict:
    """On dev, the grid setting that passes the bars with the most right flags; ties: fewer wrong flags, then the
    stricter setting (the grid lists each key's strictest value first). None passing: the prior."""
    grid, bars, prior = frozen["grid"], frozen["bars"], frozen["prior"]
    best, tried, passing, table = None, 0, 0, []
    for small, big in itertools.product(grid["small"], grid["big"]):
        s = score(units, v5c, items, small, big)
        ok = gates_pass(s, bars)
        tried, passing = tried + 1, passing + ok
        g = s["gates"]
        table.append({"small": small, "big": big, "pass": ok, **{k: g[k] for k in ("flags", "right", "wilson_low")}})
        key = (ok, g["right"], -(g["flags"] - g["right"]))
        if best is None or key > best[0]:
            best = (key, small, big)
    if not best[0][0]:
        return {"small": prior["small"], "big": prior["big"], "from": "prior: no grid setting passes on dev",
                "tried": tried, "passing": 0, "table": table}
    return {"small": best[1], "big": best[2], "from": "dev fit", "tried": tried, "passing": passing, "table": table}


def gaps(units: list[dict], v5c: dict, items: dict, photos: dict) -> dict[str, list]:
    return {"v5": sorted({u["photo"] for u in units} - set(v5c)),
            "items": [f"{p}|{i}" for p, i in needs(units) if item_key(p, i) not in items],
            "stale": stale(photos)}


def fitted_with() -> dict:
    from app.eval import scope_texts

    return {"scope_eval": sha(HERE), "texts": sha(Path(scope_texts.__file__)), "prereg": sha(prereg.OUT)}


# ---------------------------------------------------------------- main
def plan(split: str) -> None:
    photos, units = load(split)
    v5c, items = v5_readings(), cce._load(OUT / "items.json")
    per: dict = {lab: {"n": 0, "checkable": 0} for lab in LABELS}
    off = []
    for u in units:
        per[u["label"]]["n"] += 1
        if mentions(u):
            per[u["label"]]["checkable"] += 1
        else:
            off.append(u)
    gap = gaps(units, v5c, items, photos)
    print(f"{split}: {len(photos)} photos, {len(units)} texts", json.dumps(per))
    if bad := check_sets(units):
        print("!! photos outside their pre-registered set:", bad)
    print(f"item boxes needed {len(needs(units))}, missing {len(gap['items'])}; photo readings missing {len(gap['v5'])}; "
          f"to read again (panels) {len(gap['stale'])}")
    for u in off[:12]:
        print(f"  not checkable: [{u['label']}] {u['kind']}: {u['text'][:110]}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--stage", required=True, choices=["plan", "v5", "items", "score"])
    ap.add_argument("--split", default="all", choices=list(SPLITS))
    ap.add_argument("--fit", action="store_true", help="fit the thresholds on dev")
    a = ap.parse_args(argv)
    getattr(sys.stdout, "reconfigure", lambda **_: None)(encoding="utf-8")
    if a.stage == "plan":
        return plan(a.split)
    photos, units = load(a.split)
    if a.stage in ("v5", "items"):
        with gpu_lock.hold(f"eval scope ({a.split})"):
            (stage_v5(photos) if a.stage == "v5" else stage_items(units, photos))
        return
    if a.split not in ("dev", "held"):
        sys.exit("score dev (with --fit to fit) or held (once, at the dev fit)")
    frozen = prereg.frozen()["scope_v1"]
    if bad := check_sets(units):
        sys.exit("photos outside their pre-registered set: " + ", ".join(bad))
    v5c, items = v5_readings(), cce._load(OUT / "items.json")
    if any((gap := gaps(units, v5c, items, photos)).values()):
        sys.exit("the cache has gaps (they would read as no reading): " + json.dumps({k: len(v) for k, v in gap.items()})
                 + "; run --stage v5 and --stage items first")
    if a.split == "dev":
        if a.fit:
            f = fit(units, v5c, items, frozen)
            f["fitted_with"] = fitted_with()
            cce._save(OUT / "fit.json", f)
            print(f"fit: small {f['small']}, big {f['big']} ({f['from']}; {f['passing']}/{f['tried']} settings pass)")
        f = cce._load(OUT / "fit.json") or {**frozen["prior"], "from": "prior (not fitted yet)"}
        s = score(units, v5c, items, f["small"], f["big"])
        cce._save(OUT / "dev_results.json", {"thresholds": {k: f[k] for k in ("small", "big", "from")}, **s,
                                              "pass": gates_pass(s, frozen["bars"])})
        print("dev at", f["small"], f["big"], "pass", gates_pass(s, frozen["bars"]), json.dumps(s["gates"]))
        return
    done = cce._load(OUT / "held_results.json")
    if done:
        print(f"the held-out photos were scored once ({done['scored_at']}); stored result:")
        print(json.dumps({k: done[k] for k in ("thresholds", "pass", "gates", "by_split")}, indent=1))
        return
    f = cce._load(OUT / "fit.json")
    if not f:
        sys.exit("fit on dev first: --stage score --split dev --fit")
    if f.get("fitted_with") != fitted_with():
        sys.exit("the eval, its texts or the pre-registration changed since the dev fit: fit on dev again first")
    if bad := prereg.verify("scope_v1"):
        sys.exit("the 1 Dec pre-registration froze these, and they changed: " + "; ".join(bad))
    s = score(units, v5c, items, f["small"], f["big"])
    by_split = {k: summarize([r for r in s["rows"] if r["split"] == k])["gates"] for k in SPLITS["held"]}
    res = {"scored_at": time.strftime("%Y-%m-%d %H:%M:%S %z"), "thresholds": {k: f[k] for k in ("small", "big", "from")},
           "pass": gates_pass(s, frozen["bars"]), "gates": s["gates"], "by_split": by_split, "by_label": s["by_label"],
           "rows": s["rows"]}
    cce._save(OUT / "held_results.json", res)
    print("held out at", f["small"], f["big"], "pass", res["pass"], json.dumps(s["gates"]))
    for k, g in by_split.items():
        print(f"  {k}: {json.dumps(g)}")
    for r in s["rows"]:
        if r["verdict"] in FLAG and r["verdict"] != r["label"]:
            print(f"  !! [{r['label']}] flagged {r['verdict']}: {r['photo'][:30]} {r['text'][:90]}")


if __name__ == "__main__":
    main()
