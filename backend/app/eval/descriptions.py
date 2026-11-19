"""Cross-document description eval (plan step 3d): one claim file written out as the reader leaves it (page lines,
inventory rows, estimate lines under their room headings, photo captions), with planted differences and with
statements that only look alike or only look different. CPU only: services/descriptions.py is rules, no model.

  python -m app.eval.descriptions

Scores: planted differences found (target >= 0.9), false differences per document pair (target <= 1) and the
seconds. Results: data/eval/descriptions/results.json."""
from __future__ import annotations

import json
import time
from itertools import combinations

from app.config import settings
from app.services import descriptions as ds
from app.services import evidence as ev

# a store's water loss, as six documents describe it
DOCS = [
    {"id": "ADJ", "type": "adjuster_report", "name": "Adjuster report.pdf", "pages": [[
        "INSPECTION NARRATIVE",
        "The entire east wall of the sales floor is peeling, and the drywall is saturated to 4 ft.",
        "Most of the west wall of the sales floor shows staining.",
        "Stockroom ceiling tiles are heavily stained and sagging. Most of them have mould spots.",
        "Standing water remains in a small area of the stockroom floor.",
        "We found mould growth on the lower drywall of the utility room walls.",
        "Break room base cabinets show minor swelling at the toe kick.",
        "The west elevation siding is cracked in places.",
        "Gondola shelving bases show moderate swelling.",
    ]], "rows": [
        {"id": "DMG-01", "component": "Drywall (lower 4 ft)", "location": "Sales floor - east wall",
         "damage_type": "Water saturation, swelling", "severity": "moderate", "measured": "2,000 SF"},
        {"id": "DMG-02", "component": "Ceiling tiles", "location": "Stockroom", "damage_type": "Water staining, sagging",
         "severity": "moderate", "measured": "640 SF"},
        {"id": "DMG-03", "component": "LVP flooring", "location": "Sales floor", "damage_type": "Cupping and plank separation",
         "severity": "severe", "measured": "1,200 SF"},
        {"id": "DMG-04", "component": "Baseboards", "location": "Sales floor perimeter", "damage_type": "Swelling, delamination",
         "severity": "moderate", "measured": "445 LF"},
        {"id": "DMG-08", "component": "Office ceiling tile", "location": "Office", "damage_type": "Old dry stain (pre-existing)",
         "severity": "minor", "measured": "1 tile"},
    ]},
    {"id": "ENG", "type": "engineering_report", "name": "Engineering report.pdf", "pages": [[
        "FINDINGS",
        "Only a small area of peeling paint was found at the base of the east wall on the sales floor.",
        "Moisture readings along the east wall of the sales floor were elevated.",
        "Minor staining was noted on the east wall of the sales floor.",
        "The ceiling tiles in the stockroom show minor staining; they can be cleaned and do not need to be replaced.",
        "No mould was found in the utility room.",
        "Cupping of the LVP flooring covers approximately 450 SF of the sales floor.",
        "About 400 LF of swollen baseboard was measured on the sales floor; the baseboards can be dried in place.",
        "No cracking was observed on the west elevation siding.",
        "The shelving bases on the sales floor show severe swelling.",
        "No soot was observed in the office.",
    ]]},
    {"id": "EST", "type": "estimate", "name": "Estimate.pdf", "pages": [[
        "Stockroom", "C4 R&R Ceiling tile - 2x4 acoustic", "C5 Clean ceiling grid",
        "Sales Floor", "B1 Remove and replace baseboard - 4\"", "B2 R&R LVP flooring", "B3 Drywall - hang, tape and finish",
        "Office", "D1 Seal and paint ceiling",
    ]], "lines": [{"page": 1, "line": 2, "code": "C4", "description": "R&R Ceiling tile - 2x4 acoustic", "qty": "640", "unit": "SF"},
                  {"page": 1, "line": 3, "code": "C5", "description": "Clean ceiling grid", "qty": "640", "unit": "SF"},
                  {"page": 1, "line": 5, "code": "B1", "description": "Remove and replace baseboard - 4\"", "qty": "445",
                   "unit": "LF"},
                  {"page": 1, "line": 6, "code": "B2", "description": "R&R LVP flooring", "qty": "1200", "unit": "SF"},
                  {"page": 1, "line": 7, "code": "B3", "description": "Drywall - hang, tape and finish", "qty": "2000",
                   "unit": "SF"},
                  {"page": 1, "line": 9, "code": "D1", "description": "Seal and paint ceiling", "qty": "120", "unit": "SF"}]},
    {"id": "PHO", "type": "other", "name": "Photo report.pdf",
     "captions": [{"page": 1, "photo": "PH4", "text": "Photo 4: Office ceiling - entire ceiling stained"},
                  {"page": 1, "photo": "PH2", "text": "Photo 2: Stockroom ceiling - stained and sagging tiles"}]},
    {"id": "FNOL", "type": "fnol", "name": "FNOL.pdf", "pages": [[
        "Water spread across the sales floor and stockroom, soaking drywall, ceiling tiles and 1,200 SF of LVP flooring.",
        "Water soaked the entire stockroom floor.",
        "The break room cabinets were destroyed.",
        "There is water damage in the utility room.",
    ]]},
    {"id": "LTR", "type": "correspondence", "name": "Contractor letter.pdf", "pages": [[
        "We saw a few spots of staining on the office ceiling (see Photo 4).",
        "The stockroom ceiling tiles are sagging (Photo 2).",
    ]]},
]
# (kind, area, component, side, the two documents)
TRUTH = [
    ("extent", "sales floor", "wall", "east", {"ADJ", "ENG"}),
    ("severity", "stockroom", "ceiling", None, {"ADJ", "ENG"}),
    ("presence", "utility room", "wall", None, {"ADJ", "ENG"}),
    ("action", "stockroom", "ceiling", None, {"EST", "ENG"}),
    ("quantity", "sales floor", "floor", None, {"ADJ", "ENG"}),
    ("extent", "office", "ceiling", None, {"PHO", "LTR"}),
    ("severity", "break room", "cabinet_counter", None, {"FNOL", "ADJ"}),
    ("presence", "exterior", "exterior", "west", {"ADJ", "ENG"}),
    ("action", "sales floor", "baseboard_trim", None, {"EST", "ENG"}),
    ("extent", "stockroom", "floor", None, {"FNOL", "ADJ"}),
]


def _lines(page: list[str], n: int) -> list[dict]:
    return [{"id": f"p{n}:L{i}", "page": n, "text": t, "bbox": [0.08, 0.04 * i, 0.92, 0.04 * i + 0.025]}
            for i, t in enumerate(page, 1)]


def mentions_of(docs: list[dict]) -> list[ds.Mention]:
    """What services/descriptions.collect reads from the database, read from the fixture instead."""
    photos = {c["text"].split(":")[0].upper().replace("PHOTO ", "P"): c["photo"] for d in docs for c in d.get("captions", [])}
    out: list[ds.Mention] = []
    for d in docs:
        base = {"document_id": d["id"], "doc_type": d["type"]}
        for r in d.get("rows", []):
            out += ds.row_mentions(r, {**base, "kind": "damage_item", "page": 1, "label": r["id"]})
        if d["type"] == "estimate":
            for row in d.get("lines", []):
                page = d["pages"][row["page"] - 1]
                heads = [h for h in (ds.heading_area(t) for t in page[:row["line"] - 1]) if h]
                m = ds.line_mention(row, heads[-1] if heads else None,
                                    {**base, "kind": "estimate_line", "page": row["page"], "lines": [f"p1:L{row['line']}"]})
                if m:
                    out.append(m)
        elif d["type"] in ds.TEXT_TYPES:
            for n, page in enumerate(d.get("pages", []), 1):
                lines = _lines(page, n)

                def photos_of(ids, lines=lines):
                    text = " ".join(ln["text"] for ln in lines if ln["id"] in ids)
                    return [photos[k] for k, _, _ in ev.refs_in(text) if k in photos]

                out += ds.page_mentions(lines, {**base, "kind": "report", "page": n}, photos_of)
        for c in d.get("captions", []):
            out += ds.text_mentions(c["text"], {**base, "kind": "caption", "page": c["page"], "photos": [c["photo"]]})
    return out


def found_differences(mentions: list[ds.Mention]) -> list[dict]:
    """As descriptions.build shows them: each difference once, on its area's card or else on its photo's."""
    out, seen = [], set()
    for t in sorted(ds.group(mentions), key=lambda t: t.photo is not None):
        for d in ds.differences(t):
            k = (d["kind"], *sorted((id(d["a"]), id(d["b"]))))
            if k in seen:
                continue
            seen.add(k)
            out.append({"kind": d["kind"], "topic": t.key, "docs": {d["a"].document_id, d["b"].document_id},
                        "a_says": d["a_says"], "b_says": d["b_says"], "a": d["a"].text[:80], "b": d["b"].text[:80]})
    return out


def _matches(f: dict, t: tuple) -> bool:
    kind, area, comp, side, docs = t
    if f["kind"] != kind or f["docs"] != docs:
        return False
    if f["topic"][0] == "photo":
        return True
    return f["topic"][0] == area and f["topic"][1] == comp and (side is None or f["topic"][2] == side)


def run(docs: list[dict] | None = None, truth: list[tuple] | None = None) -> dict:
    docs, truth = docs or DOCS, truth or TRUTH
    t0 = time.time()
    mentions = mentions_of(docs)
    found = found_differences(mentions)
    secs = time.time() - t0
    hit = [t for t in truth if any(_matches(f, t) for f in found)]
    false = [f for f in found if not any(_matches(f, t) for t in truth)]
    pairs = {frozenset(p): 0 for p in combinations([d["id"] for d in docs], 2)}
    for f in false:
        pairs[frozenset(f["docs"])] = pairs.get(frozenset(f["docs"]), 0) + 1
    return {"planted": len(truth), "found": len(hit), "recall": round(len(hit) / len(truth), 3),
            "false": len(false), "max_false_per_pair": max(pairs.values()) if pairs else 0,
            "mentions": len(mentions), "no_area": sum(m.area is None for m in mentions), "seconds": round(secs, 3),
            "missed": [{"kind": t[0], "area": t[1], "component": t[2], "docs": sorted(t[4])} for t in truth if t not in hit],
            "false_differences": [{**f, "docs": sorted(f["docs"]), "topic": list(f["topic"])} for f in false]}


def main(argv=None) -> None:
    res = run()
    out = settings.data_dir / "eval" / "descriptions"
    out.mkdir(parents=True, exist_ok=True)
    (out / "results.json").write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")
    for k in ("planted", "found", "recall", "false", "max_false_per_pair", "mentions", "no_area", "seconds"):
        print(f"{k:20} {res[k]}")
    for m in res["missed"]:
        print("missed ", m)
    for f in res["false_differences"]:
        print("false  ", f)
    print("SUMMARY", json.dumps({k: res[k] for k in ("recall", "false", "max_false_per_pair", "seconds")}))


if __name__ == "__main__":
    main()
