"""Claim-reader eval (claims-v2, step 1): does the reader take from each caption, report sentence or damage row the
claims a careful reader would, and nothing else? The texts and their gold claims: app.eval.claim_texts (synthetic,
no real claim text). No photo is involved: this is the text model alone. A text is read once (as the app reads a
unit); the claims about the case's photo are scored.

  python -m app.eval.claim_reader [--model qwen3.5:4b] [--only <case id>] [--think]

A read claim matches a gold claim when it says the same thing: the same polarity (present, or possible = present;
absent), a part the gold claim allows, a damage type the gold claim allows (or both name none), and the same scope
(this photo / the photos together). Scores:
- describes: the cases the reader rightly says describe the photo, or rightly say do not;
- recall: gold claims matched; precision: read claims that match a gold claim (optional gold claims count neither way);
- polarity flips: a read claim that matches a gold claim in all but polarity (the worst error: a "no mould" read as
  "mould" would flag a photo with no mould as contradicting its text); flips the code checks caught (doubtful, so
  never checked against a photo) are counted apart from the ones that would reach the photo;
- invented: read claims on texts that describe nothing, or that turn what no photo can show into a claim.
Results: data/eval/claim_reader_<model>/results.json.
"""
from __future__ import annotations

import argparse
import json
import sys
import time

from app import gpu_lock
from app.config import settings
from app.eval import claim_texts as ct

SCOPE = {"one": "photo", "together": "set", "each": "set", "comparison": "comparison"}


def as_gold(c: dict) -> list[dict]:
    """A reader claim in the gold claims' terms: one per condition (the gold set splits "spotting and corrosion" in
    two, as a present statement needs each of its conditions shown)."""
    base = {"polarity": "absent" if c["assertion"] == "absent" else "present", "part": c["part"],
            "scope": SCOPE.get(c.get("scope"), "photo"), "checkable": c.get("checkable"), "why_not": c.get("why_not"),
            "assertion": c["assertion"], "quote": c.get("quote"), "subject": c.get("visual_subject")}
    conds = c.get("conditions") or []
    if c["assertion"] == "absent" and conds:
        return [{**base, "damage": sorted({d for x in conds for d in x["damage"]})}]
    return [{**base, "damage": sorted(x["damage"])} for x in conds] or [{**base, "damage": []}]


def matches(read: dict, gold: dict, polarity: bool = True) -> bool:
    if polarity and read.get("polarity") != gold["polarity"]:
        return False
    if read.get("part") not in gold["part"]:
        return False
    rd = set(read.get("damage") or [])
    if gold["damage"]:
        if not rd & set(gold["damage"]):
            return False
    elif rd and gold["polarity"] == "present":
        return False
    return (read.get("scope") or "photo") == gold["scope"]


def score_case(case: dict, claims: list[dict]) -> dict:
    claims = [c for c in claims if c["assertion"] in ("present", "absent", "possible")]
    gold = case["claims"]
    used: set[int] = set()
    matched, flipped, flipped_caught = 0, 0, 0
    for g in gold:
        hit = next((i for i, r in enumerate(claims) if i not in used and matches(r, g)), None)
        if hit is not None:
            used.add(hit)
            matched += 1
            continue
        flip = next((i for i, r in enumerate(claims) if i not in used and matches(r, g, polarity=False)), None)
        if flip is not None:
            used.add(flip)
            if claims[flip].get("checkable"):
                flipped += 1
            else:
                flipped_caught += 1
    extra = [r for i, r in enumerate(claims) if i not in used]
    optional = case.get("optional") or case.get("optional_claims")
    return {"id": case["id"], "describes_ok": bool(claims) == case["describes"] or bool(optional),
            "gold": 0 if optional and not gold else len(gold), "matched": matched, "flipped": flipped,
            "flipped_caught": flipped_caught, "read": len(claims), "extra": 0 if optional else len(extra),
            "extra_checkable": 0 if optional else sum(1 for r in extra if r.get("checkable")),
            "invented": sum(1 for r in claims if r.get("checkable")) if not case["describes"] else 0,
            "extra_claims": extra}


def summary(rows: list[dict]) -> dict:
    g = sum(r["gold"] for r in rows)
    m = sum(r["matched"] for r in rows)
    counted = sum(r["matched"] + r["flipped"] + r["flipped_caught"] + r["extra"] for r in rows)
    return {"cases": len(rows), "describes": f"{sum(r['describes_ok'] for r in rows)}/{len(rows)}",
            "recall": f"{m}/{g}", "recall_pct": round(100 * m / g, 1) if g else None,
            "precision": f"{m}/{counted}", "precision_pct": round(100 * m / counted, 1) if counted else None,
            "polarity_flips_reaching_photo": sum(r["flipped"] for r in rows),
            "polarity_flips_caught": sum(r["flipped_caught"] for r in rows),
            "extra": sum(r["extra"] for r in rows), "extra_checkable": sum(r["extra_checkable"] for r in rows),
            "invented": sum(r["invented"] for r in rows)}


def run(model: str, only: str | None, think: bool) -> dict:
    from app.vision import claim_reader as cr

    res: dict = {"model": model, "version": cr.VERSION, "prompt": cr.READER_PROMPT_VERSION, "think": think,
                 "cases": []}
    cache: dict[tuple, tuple[dict, float]] = {}
    for case in ct.CASES:
        if only and only not in case["id"]:
            continue
        own = case["kind"] in ("caption", "damage_item")
        key = (case["text"], case["kind"], tuple(case["refs"]), case["photo"] if own else None)
        if key not in cache:
            t0 = time.time()
            read = cr.read_unit(case["text"], kind=case["kind"], refs=case["refs"] or [case["photo"]],
                                target=case["photo"] if own else None, model=model, think=think)
            cache[key] = (read, round(time.time() - t0, 1))
        read, s = cache[key]
        mine = [g for c in cr.claims_for_photo(read, case["photo"]) for g in as_gold(c)]
        row = {**score_case(case, mine), "seconds": s, "claims": mine, "dropped": read.get("dropped"),
               "not_visual": read.get("not_visual"), "notes": read.get("notes")}
        res["cases"].append(row)
        ok = row["matched"] == row["gold"] and not row["flipped"] and not row["extra_checkable"] and row["describes_ok"]
        print(f"{'ok' if ok else '--'} {case['id']:24} gold {row['gold']} matched {row['matched']} flipped "
              f"{row['flipped']}/{row['flipped_caught']} extra {row['extra']} {s:5.1f}s", flush=True)
        if not ok:
            for c in mine:
                print(f"      read {c['assertion']:9} {c['part']:16} {','.join(c['damage'][:4]) or '-':52} {c['scope']:5}"
                      f" {'chk' if c['checkable'] else 'no:' + str(c['why_not'])[:30]} «{(c['quote'] or '')[:50]}»",
                      flush=True)
            for g in case["claims"]:
                print(f"      gold {g['polarity']:9} {'|'.join(g['part']):16} {','.join(g['damage'][:4]) or '-':52} "
                      f"{g['scope']}", flush=True)
    res["summary"] = summary(res["cases"])
    reads = list(cache.values())
    res["units"] = len(reads)
    res["seconds_per_unit"] = round(sum(s for _, s in reads) / max(len(reads), 1), 1)
    return res


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--model", default=None, help="the text model (default: the claim reader's)")
    ap.add_argument("--only", default=None, help="cases whose id contains this")
    ap.add_argument("--think", action="store_true", help="let a thinking model think")
    ap.add_argument("--tag", default="", help="a suffix for the results folder")
    a = ap.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")
    from app.vision import claim_reader as cr

    model = a.model or cr.default_model()
    with gpu_lock.hold(f"eval claim reader ({model})"):
        res = run(model, a.only, a.think)
    name = f"claim_reader_{model.replace(':', '_').replace('/', '_')}{'_think' if a.think else ''}{a.tag}"
    out = settings.data_dir / "eval" / name
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")
    print("SUMMARY", json.dumps({**res["summary"], "units": res["units"], "s_per_unit": res["seconds_per_unit"],
                                 "model": model, "think": a.think}))


if __name__ == "__main__":
    main()
