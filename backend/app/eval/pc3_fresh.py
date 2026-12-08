"""photo-context v3's fresh, never-seen set: REAL public claims found online (8 Dec 2026), prepared for blind labelling.

Pre-registered in app/eval/pc3_prereg.py (plan written 7 Dec 23:46, before any search or download). The claims are court
exhibits the user approved one by one (downloads in data/eval/real_claims2/downloads/<claim>/, README there). Local
testing only: never seeded, shipped or shared (real names and addresses).

Each claim here is a TWIA (Texas Windstorm Insurance Association) claim file from one federal complaint (S.D. Tex.
3:26-cv-00271, Document 1, exhibits cut by the filer at 200 pages): per claim, English Xactimate estimates (several
versions, area headings such as "Front Elevation" or "Game Room"), a Leading Edge adjuster's loss report, and colour
photo sheets with an area label and a caption printed beside each photo. The Spanish duplicates in the same exhibits
are left out. The documents the app receives are the claim's English estimate and loss-report pages; the photos arrive
as a photo-sheet PDF (the app cuts the pictures out, as it does for a report PDF). What is left out, and why, is in
SPEC below and in the README: the choice was made from the page texts before any model or labeller saw a photo.

Statements are cut from the documents' own text by this module (pages.json), not by the app: estimate line items with
the area printed above them, report sentences that describe damage, and the captions printed beside the sampled photos.
Two Sonnet helpers then label, blind and apart, which statements each photo shows (and, new in pc3, whether the photo
is outdoor or indoor and whether damage can be judged on it at all). Gold is where they agree.

    python -m app.eval.pc3_fresh process     photos + page texts + index per claim -> data/eval/real_claims2/<claim>/
    python -m app.eval.pc3_fresh statements  statements.json + sample.json (+ prints counts)
    python -m app.eval.pc3_fresh bundle      the upload files per claim -> data/eval/pc3/upload/<claim>/
    python -m app.eval.pc3_fresh labeltask   label_task_<claim>.json (+ raw/ 1024 px copies) for the two labellers
    python -m app.eval.pc3_fresh labelcheck  both labels complete? + gold counts and agreement per claim

    python -m app.eval.pc3_fresh file        after the freeze: the claims through the real intake (guarded env, below)
    python -m app.eval.pc3_fresh score       once: A pooled (the verdict), per claim, outdoor vs indoor, W, unreadable

Filing and scoring need DATABASE_URL=sqlite:///<backend>/data/eval/pc3/app.db, STORAGE_DIR=<backend>/data/eval/pc3/storage,
STORAGE_BACKEND=local, DB_MIRROR=off and PHOTO_CONTEXT, PHOTO_CONTEXT_V3, PHOTO_EXTERIOR, PHOTO_WATER_CHECK all =on.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path

from app.config import settings

ROOT = Path(__file__).resolve().parents[2]  # backend/
SRC = settings.data_dir / "eval" / "real_claims2"
DL = SRC / "downloads"
OUT = settings.data_dir / "eval" / "pc3"
SEED = 20261208
CAP = 60  # photos a claim (pc3_prereg SELECTION["photos"])
DHASH_DUP = 6  # Hamming distance on a 64-bit dHash under which two photos are the same picture

# (kind, exhibit, first page, last page), 1-based, in the claim's own PDFs. kind: estimate | report.
# Exhibit "1-N" of the complaint is downloads/<claim>/gov.uscourts.txsd.2103461.1.N.pdf. Chosen from the page texts:
# English estimate prints (area headings, line items, summaries) and the adjuster's loss report; left out: Spanish
# copies, audit trails and audit summaries (software logs), policy forms, letters, e-mails, roof-measurement reports.
SPEC = {
    "bell": {
        "claim_id": "CLM-97101", "insured": "Bell residence (TWIA claim file, court exhibit)",
        "address": "Jamaica Beach, TX", "loss_date": "2024-07-08", "loss_type": "wind",
        "cause": "Windstorm of 8 July 2024: wind damage to the roof, siding, decking and window screens, and wind-driven "
                 "rain damage to a bathroom ceiling from the ridge vent (adjuster's loss report).",
        "docs": [("estimate", "3", 47, 66), ("report", "3", 67, 72)],
        "sheets": [("4", 1, 51), ("7", 1, 13), ("7", 47, 97), ("3", 150, 200)],
    },
    "mohun": {
        "claim_id": "CLM-97102", "insured": "Mohun residence (TWIA claim file, court exhibit)",
        "address": "Galveston, TX", "loss_date": "2024-07-08", "loss_type": "wind",
        "cause": "Windstorm of 8 July 2024: high winds damaged the siding, fascia, soffits, window wraps and screens, and "
                 "water entered the game room through the storm-created opening (adjuster's loss report).",
        "docs": [("estimate", "13", 59, 80), ("report", "13", 81, 84), ("estimate", "12", 87, 96),
                 ("report", "12", 97, 99)],
        "sheets": [("13", 87, 200), ("12", 1, 21), ("12", 139, 195), ("18", 1, 53)],
    },
    "stewart": {
        "claim_id": "CLM-97103", "insured": "Stewart property (TWIA claim file, court exhibit)",
        "address": "Galveston, TX", "loss_date": "2024-07-08", "loss_type": "wind",
        "cause": "Windstorm of 8 July 2024: wind damage to the roof, to the siding on the front, right and left "
                 "elevations, and to the detached garage and fencing (adjuster's loss report).",
        "docs": [("estimate", "19", 37, 49), ("estimate", "19", 60, 72), ("estimate", "21", 26, 38),
                 ("report", "21", 39, 42)],
        "sheets": [("20", 1, 100), ("21", 1, 14), ("21", 43, 100), ("19", 168, 200)],
    },
}
CLAIMS = SPEC  # the label-task code reads CLAIMS[key]["claim_id"], ["cause"]
FILE = "gov.uscourts.txsd.2103461.1.{n}.pdf"

UNITS = r"(?:SF|LF|EA|SQ|HR|SY|CF|DA|WK|MO|CY|LS|RM|GL|TN|PR|BF|DY|MH|SH)"
QTY = re.compile(rf"^\s*[\d,]+\.\d{{2}}\s*{UNITS}\b")
ITEM = re.compile(r"^\s*(\d{1,3})\.\s+(\S.*\S)\s*$")
NUMERIC = re.compile(r"^[\s\d,\.\-\(\)\$%]+$")
DAMAGE = re.compile(r"\b(damag\w*|broken|blown|collaps\w*|crack\w*|missing|water|flood\w*|leak\w*|wet|torn|detach\w*|"
                    r"displac\w*|fail\w*|debris|bent|buckl\w*|dislodg\w*|shatter\w*|punctur\w*|sag\w*|stain\w*|mold|"
                    r"mould|rot\w*|lift\w*|ballooned|toppled|fallen|destroy\w*|ripped|loose|wind)\b", re.IGNORECASE)
NEGATIVE = re.compile(r"\b(no (?:visible )?(?:wind )?damage|none (?:claimed|provided|observed)|not (?:accepted|claimed|"
                      r"applicable)|damages not accepted)\b", re.IGNORECASE)
BOILER = re.compile(r"(?:dear |sincerely|very truly|phone|fax|www\.|@|suite \d|please (?:call|contact)|page \d+ of|"
                    r"case \d|pageid|policy number|claim number|catastrophe|file number|attention:|enclosures|"
                    r"\bp\.?o\.? box|salvage|subrogation|attic inspected|interpreter)", re.IGNORECASE)
# lines that are never an area heading: numbers and measurements, page numbers, sketch labels, column heads
NOT_HEADING = re.compile(r"^(?:[\d\(\)\$\.\-,'\"\s]+|\d.*|page:?\s*\d+.*|ceiling height.*|height:.*|totals?:?\b.*|"
                         r"description|quantity.*|\(?[A-Z]\)?|[A-Z]{1,2}\d{1,2}(?:\s*\(\d+\))?|[A-Z0-9]+_[A-Z0-9_]+|"
                         r"texas windstorm.*|p\.o\. box.*|austin, tx.*|"
                         r".*\b(?:surface area|total ridge|number of squares|perimeter|walls|floor|ceiling)\b.*)$",
                         re.IGNORECASE)
LEADS = (r"(?:Front|Right|Left|Rear|Back) (?:elevation|slope)|Roof|Exterior|Interior|Other Structures|Detached garage|"
         r"Bathroom|Game room|Living Room|Kitchen|Bedroom\w*")


def _clean(t: str) -> str:
    return " ".join((t or "").replace("\xa0", " ").split())


def _pdf(key: str, ex: str) -> Path:
    return DL / key / FILE.format(n=ex)


def _load(name: str):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def _pages(key: str) -> list[dict]:
    return json.loads((SRC / key / "pages.json").read_text(encoding="utf-8"))


def _photos(key: str) -> list[dict]:
    return json.loads((SRC / key / "photos.json").read_text(encoding="utf-8"))


def _photo(key: str, pid: str) -> dict:
    return next(p for p in _photos(key) if p["id"] == pid)


# ------------------------------------------------------------------------------------------------ process
def _dhash(img) -> int:
    g = img.convert("L").resize((9, 8))
    px = list(g.getdata())
    bits = 0
    for r in range(8):
        for c in range(8):
            bits = (bits << 1) | (1 if px[r * 9 + c] > px[r * 9 + c + 1] else 0)
    return bits


def _sheet_photos(key: str, ex: str, first: int, last: int) -> list[dict]:
    """Every photo on the English photo-sheet pages first..last of an exhibit, with the area label and the caption
    printed beside it (the sheet puts the picture on the left and "Risk/Exterior - 42-Front Elevation", "Date Taken:"
    and the caption on the right)."""
    import fitz
    from PIL import Image

    d = fitz.open(_pdf(key, ex))
    out = []
    for pno in range(first, last + 1):
        page = d[pno - 1]
        if not re.search(r"Photo Sheet", _clean(page.get_text())[:200], re.IGNORECASE):
            continue
        infos = [i for i in page.get_image_info() if min(i["width"], i["height"]) >= 200
                 and fitz.Rect(i["bbox"]).width >= 200]
        infos.sort(key=lambda i: i["bbox"][1])
        blocks = [b for b in page.get_text("blocks") if b[4].strip()]
        for k, im in enumerate(infos, 1):
            r = fitz.Rect(im["bbox"])
            nxt = infos[k]["bbox"][1] - 6 if k < len(infos) else page.rect.height
            side = sorted((b for b in blocks if b[0] >= r.x1 - 10 and r.y0 - 6 <= b[1] < nxt), key=lambda b: (b[1], b[0]))
            lines = [_clean(l) for b in side for l in b[4].splitlines() if _clean(l)]
            if "eagleview" in " ".join(lines).lower():  # aerial roof-measurement imagery (map-like), not a damage photo
                continue
            label, cap, seen_date, skip_next = [], [], False, False
            for l in lines:
                if skip_next:  # the photographer's name, on the line after a bare "Taken By:"
                    skip_next = False
                    continue
                if re.match(r"date taken", l, re.IGNORECASE):
                    seen_date = True
                    continue
                if re.match(r"taken by\b", l, re.IGNORECASE):  # who took it: metadata, not a statement
                    skip_next = bool(re.fullmatch(r"taken by:?", l, re.IGNORECASE))
                    continue
                if re.match(r"^\d{1,2}/\d{1,2}/\d{2,4}\b", l):
                    continue
                (cap if seen_date else label).append(l)
            pix = page.get_pixmap(dpi=200, clip=r)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
            out.append({"id": f"{key}_e{ex}_p{pno:03d}_{k}", "exhibit": f"1-{ex}", "page": pno, "k": k,
                        "bbox_pt": [round(v, 1) for v in r], "label": _clean(" ".join(label)),
                        "caption": _clean(" ".join(cap)), "size": [img.width, img.height], "dhash": _dhash(img),
                        "_img": img})
    return out


def process() -> dict:
    """Per claim: every English photo on the listed sheets (deduped across the overlapping exhibits), the sample of at
    most CAP photos (pages drawn with SEED, a page only when none of its photos repeats one already drawn), the page
    texts of the claim's documents, and an index. Reads downloads/ only."""
    import fitz

    stats = {}
    for key, c in SPEC.items():
        out = SRC / key
        (out / "photos").mkdir(parents=True, exist_ok=True)
        # documents: pages in order, numbered as in the claim's upload PDF
        pages, n = [], 0
        for kind, ex, a, b in c["docs"]:
            d = fitz.open(_pdf(key, ex))
            for pno in range(a, b + 1):
                n += 1
                pages.append({"doc": f"{c['claim_id']} estimate and loss report.pdf", "page": n, "kind": kind,
                              "src": f"exhibit 1-{ex} page {pno}", "text": d[pno - 1].get_text()})
        (out / "pages.json").write_text(json.dumps(pages, indent=1, ensure_ascii=False), encoding="utf-8")
        # photos on the listed sheets, first copy kept
        allp, seen = [], []
        for ex, a, b in c["sheets"]:
            for p in _sheet_photos(key, ex, a, b):
                dup = next((q["id"] for q in seen if bin(q["dhash"] ^ p["dhash"]).count("1") <= DHASH_DUP), None)
                p["dup_of"] = dup
                if dup is None:
                    seen.append(p)
                allp.append(p)
        # sample: sheet pages in seeded order; a page joins only if none of its photos repeats one already drawn
        by_page: dict[tuple, list[dict]] = {}
        for p in allp:
            by_page.setdefault((p["exhibit"], p["page"]), []).append(p)
        keys = sorted(by_page)
        random.Random(SEED).shuffle(keys)
        picked, drawn = [], []
        for kk in keys:
            if len(drawn) >= CAP:
                break
            ps = by_page[kk]
            if any(p["dup_of"] for p in ps) or len(drawn) + len(ps) > CAP:
                continue
            if any(bin(q["dhash"] ^ p["dhash"]).count("1") <= DHASH_DUP for p in ps for q in drawn):
                continue
            picked.append(kk)
            drawn += ps
        sampled = {p["id"] for p in drawn}
        rows = []
        for p in allp:  # only the sampled photos are saved as files; the index lists every photo found
            im = p.pop("_img")
            if p["id"] in sampled:
                im.save(out / "photos" / f"{p['id']}.jpg", quality=92)
            rows.append({**p, "file": f"photos/{p['id']}.jpg" if p["id"] in sampled else None,
                         "sampled": p["id"] in sampled, "dhash": f"{p['dhash']:016x}"})
        (out / "photos.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
        stats[key] = {"photos_on_sheets": len(allp), "distinct": len(seen), "sampled": len(sampled),
                      "sample_pages": sorted(picked), "document_pages": n}
    return stats


# ------------------------------------------------------------------------------------------------ statements
def _room_at(lines: list[str], start: str | None) -> list[str | None]:
    """The area in force at each line: the nearest non-empty line above a "DESCRIPTION" header ("CONTINUED - Game
    Room" -> "Game Room"; "Risk / Exterior / Front Elevation / DESCRIPTION" -> "Front Elevation"); carried across pages."""
    room, out = start, []
    for i, l in enumerate(lines):
        if l.strip() == "DESCRIPTION":
            # walk up past page numbers, dimensions, sketch labels ("F3", "R5 (1)"), measurement lines ("7.92 Total
            # Ridge Length") to the nearest line that reads as a heading
            j = i - 1
            while j >= 0 and (j > i - 40) and (not lines[j].strip() or NOT_HEADING.match(lines[j].strip())):
                j -= 1
            if j >= 0 and j > i - 40:
                name = re.sub(r"^\s*CONTINUED\s*-\s*", "", lines[j].strip(), flags=re.IGNORECASE)
                if name:
                    room = name
        out.append(room)
    return out


def _items(lines: list[str], rooms: list[str | None]) -> list[tuple[str, str | None]]:
    """Estimate line items: "1.  Remove Siding - vinyl" then "386.00 SF" (quantity line); the description may wrap
    before the quantity or, after the six money lines, onto one short continuation line ("with aluminum sheet")."""
    out, i = [], 0
    while i < len(lines):
        m = ITEM.match(lines[i])
        if not m:
            i += 1
            continue
        desc, j = [m.group(2)], i + 1
        while j < len(lines) and j <= i + 3 and not QTY.match(lines[j]) and not ITEM.match(lines[j]):
            desc.append(lines[j].strip())
            j += 1
        if j < len(lines) and QTY.match(lines[j]):
            k = j + 1
            while k < len(lines) and k <= j + 9 and NUMERIC.match(lines[k]):
                k += 1
            if (k < len(lines) and len(lines[k].strip()) <= 40 and not ITEM.match(lines[k]) and lines[k].strip()
                    and not re.match(r"(?i)(totals?|total:|continued|description|debris|labor|summary|recap|options|auto "
                                     r"calc|bundle)", lines[k].strip())
                    and not lines[k].strip().endswith(".")):
                desc.append(lines[k].strip())
            text = _clean(" ".join(desc)).rstrip(" -")
            if len(text) >= 6:
                out.append((text, rooms[i]))
            i = j + 1
        else:
            i += 1
    return out


def _sentences(text: str) -> list[str]:
    """Sentences, also cut before an area lead ("Front elevation: ...", "Game room: ...") so a heading line does not
    glue onto the sentence above it."""
    t = _clean(text)
    parts = re.split(rf"(?<=[.;!?])\s+(?=[A-Z(])|\s+(?=•)|\s+(?=(?:{LEADS})\s*:\s*\S)", t, flags=re.IGNORECASE)
    return [p.strip(" •-") for p in parts]


AREA_LEAD = re.compile(rf"^({LEADS})\s*:\s*\S", re.IGNORECASE)


def _area(label: str) -> str | None:
    """The area a photo sheet's label names: "Risk/Exterior - 42-Front Elevation" -> "Front Elevation"; "Risk/Dwelling/
    Flat Roof - 71- Roof" -> "Flat Roof"; "Risk/Dwelling - 1-Risk" -> "Dwelling" (the photo number is dropped)."""
    m = re.match(r"^Risk/?(.*?)\s*-\s*\d+\s*-\s*(.*)$", label.strip())
    if not m:
        return re.sub(r"^Risk/?", "", label).strip(" /-") or None
    last = (m.group(1).strip("/").split("/") or [""])[-1].strip()
    name = m.group(2).strip()
    return (name if name and name.lower() not in last.lower() and name.lower() != "risk" else last) or None


def statements() -> dict:
    """{claim: [{"sid", "text", "room", "kind", "from"}]} from the documents' own text and the sampled photos' captions."""
    out = {}
    sm = _load("sample.json") if (OUT / "sample.json").exists() else None
    for key, c in SPEC.items():
        sts, room = [], None
        for p in _pages(key):
            lines = p["text"].splitlines()
            if p["kind"] == "estimate":
                rooms = _room_at(lines, room)
                room = rooms[-1] if rooms else room
                for text, r in _items(lines, rooms):
                    sts.append({"text": text, "room": r, "kind": "estimate_line",
                                "from": f"insurer's estimate, claim-file page {p['page']}"
                                        + (f" (area printed above it: {r})" if r else "")})
            else:
                for s in _sentences(p["text"]):
                    s = re.sub(r"^(?:No|Yes)\s+(?=[A-Z]{3,})", "", s)  # a checkbox word glued to the next heading
                    if (25 <= len(s) <= 400 and DAMAGE.search(s) and not BOILER.search(s) and not NEGATIVE.search(s)
                            and not s.endswith(":") and not s.startswith("N/A")):
                        m = AREA_LEAD.match(s)
                        sts.append({"text": s, "room": m.group(1) if m else None, "kind": "report",
                                    "from": f"adjuster's loss report, claim-file page {p['page']}"})
        ids = set(sm[key]["photos"]) if sm else {x["id"] for x in _photos(key) if x["sampled"]}
        for ph in _photos(key):
            if ph["id"] in ids and len(ph["caption"]) >= 4:
                sts.append({"text": ph["caption"], "room": _area(ph["label"]), "kind": "caption",
                            "from": f"caption printed beside a photo, exhibit {ph['exhibit']} page {ph['page']}"})
        seen, keep = set(), []
        for x in sts:  # one statement per wording and area; ids in order
            k = (x["text"].lower(), (x["room"] or "").lower())
            if x["text"] and k not in seen:
                seen.add(k)
                keep.append(x)
        out[key] = [{"sid": f"s{i:03d}", **x} for i, x in enumerate(keep, 1)]
    return out


def sample() -> dict:
    sm = {key: {"photos": [p["id"] for p in _photos(key) if p["sampled"]]} for key in SPEC}
    sm["seed"], sm["cap"] = SEED, CAP
    return sm


def write_statements() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    sm = sample()
    (OUT / "sample.json").write_text(json.dumps(sm, indent=1), encoding="utf-8")
    st = statements()
    (OUT / "statements.json").write_text(json.dumps(st, indent=1, ensure_ascii=False), encoding="utf-8")
    (OUT / "claims.json").write_text(json.dumps({k: {x: y for x, y in v.items() if x not in ("docs", "sheets")}
                                                  for k, v in SPEC.items()}, indent=1, ensure_ascii=False), encoding="utf-8")
    for k, v in st.items():
        kinds = {}
        for x in v:
            kinds[x["kind"]] = kinds.get(x["kind"], 0) + 1
        print(f"{k}: {len(v)} statements {kinds}; photos {len(sm[k]['photos'])}; areas "
              f"{sorted({x['room'] for x in v if x['room'] and x['kind'] != 'caption'})[:10]}")


# ------------------------------------------------------------------------------------------------ bundle + label task
def bundle() -> dict[str, list[Path]]:
    """The files each claim is uploaded with: its English estimate and loss-report pages as one PDF, and its sampled
    photo-sheet pages as another (a photo report, as such a claim arrives)."""
    import fitz

    sm, up = _load("sample.json"), OUT / "upload"
    out = {}
    for key, c in SPEC.items():
        d = up / key
        d.mkdir(parents=True, exist_ok=True)
        docs = fitz.open()
        for kind, ex, a, b in c["docs"]:
            src = fitz.open(_pdf(key, ex))
            docs.insert_pdf(src, from_page=a - 1, to_page=b - 1)
        f1 = d / f"{c['claim_id']} estimate and loss report.pdf"
        docs.save(f1)
        ids = set(sm[key]["photos"])
        want = sorted({(p["exhibit"], p["page"]) for p in _photos(key) if p["id"] in ids},
                      key=lambda t: (int(t[0].split("-")[1]), t[1]))
        sheets = fitz.open()
        for exh, pno in want:
            src = fitz.open(_pdf(key, exh.split("-")[1]))
            sheets.insert_pdf(src, from_page=pno - 1, to_page=pno - 1)
        f2 = d / f"{c['claim_id']} photo sheets.pdf"
        sheets.save(f2)
        out[key] = [f1, f2]
    return out


def label_task() -> dict:
    """One task per claim for the blind labellers: the claim's statements once, then each sampled photo (a 1024 px
    copy, nothing drawn on it) with what its sheet prints beside it. Written before any model reads these claims."""
    from PIL import Image, ImageOps

    st, sm = _load("statements.json"), _load("sample.json")
    tasks = {}
    for key, c in SPEC.items():
        raw = OUT / "raw" / key
        raw.mkdir(parents=True, exist_ok=True)
        photos = []
        for pid in sm[key]["photos"]:
            p = _photo(key, pid)
            dst = raw / f"{pid}.jpg"
            if not dst.exists():
                im = ImageOps.exif_transpose(Image.open(SRC / key / p["file"])).convert("RGB")
                im.thumbnail((1024, 1024))
                im.save(dst, quality=90)
            photos.append({"photo": f"{c['claim_id']}:{pid}", "image": str(dst), "printed_label": p["label"] or None,
                           "printed_caption": p["caption"] or None,
                           "note": "from the insurer's photo sheet: the area label and caption printed beside the "
                                   "picture (they can be wrong or empty; the image decides)"})
        tasks[key] = {"claim": c["claim_id"], "about": c["cause"],
                      "statements": [{"id": x["sid"], "text": x["text"], "from": x["from"]} for x in st[key]],
                      "photos": photos}
        (OUT / f"label_task_{key}.json").write_text(json.dumps(tasks[key], indent=1, ensure_ascii=False),
                                                    encoding="utf-8")
    return tasks


# ------------------------------------------------------------------------------------------------ labels
def _labels(side: str, key: str) -> dict:
    p = OUT / f"labels_{side}" / f"{key}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def labels_complete() -> list[str]:
    """What is missing from the two labels (empty when every photo of every task is labelled by both, with its scene
    and readable answers)."""
    bad = []
    for key in SPEC:
        if not (OUT / f"label_task_{key}.json").exists():
            bad.append(f"no label task for {key}")
            continue
        task = _load(f"label_task_{key}.json")
        want = {p["photo"] for p in task["photos"]}
        sids = {x["id"] for x in task["statements"]}
        for side in "ab":
            got = (_labels(side, key).get("photos") or {})
            if want - set(got):
                bad.append(f"{side}/{key}: {len(want - set(got))} photos missing")
            odd = {s for v in got.values() for s in (v.get("yes") or []) + (v.get("cannot_tell") or [])} - sids
            if odd:
                bad.append(f"{side}/{key}: unknown statement ids {sorted(odd)[:5]}")
            no_scene = [k for k, v in got.items() if v.get("scene") not in ("outdoor", "indoor", "cannot_tell")]
            no_read = [k for k, v in got.items() if v.get("readable") not in ("yes", "no")]
            if no_scene:
                bad.append(f"{side}/{key}: {len(no_scene)} photos without a valid scene")
            if no_read:
                bad.append(f"{side}/{key}: {len(no_read)} photos without a valid readable")
    return bad


def gold() -> dict:
    """{"pairs": {(claim_id, pid, sid): bool}, "water", "scene": {(claim_id, pid): "outdoor"|"indoor"}, "readable":
    {(claim_id, pid): bool}, "counts": per claim}: where both labellers agree, no cannot-tell."""
    pairs, water, scene, readable, counts = {}, {}, {}, {}, {}
    for key, c in SPEC.items():
        cid, task = c["claim_id"], _load(f"label_task_{key}.json")
        la, lb = (_labels(s, key).get("photos") or {} for s in "ab")
        n = {"photos": len(task["photos"]), "pairs": 0, "both_yes": 0, "both_no": 0, "disagree": 0, "a_only": 0,
             "b_only": 0, "unsure": 0, "a_yes": 0, "b_yes": 0, "water_yes": 0, "water_no": 0, "scene_agree": 0,
             "scene_outdoor": 0, "scene_indoor": 0, "readable_agree": 0, "unreadable": 0}
        for p in task["photos"]:
            pa, pb = la.get(p["photo"]) or {}, lb.get(p["photo"]) or {}
            pid = p["photo"].split(":", 1)[1]
            ya, yb = set(pa.get("yes") or []), set(pb.get("yes") or [])
            ua, ub = set(pa.get("cannot_tell") or []), set(pb.get("cannot_tell") or [])
            n["a_yes"] += len(ya)
            n["b_yes"] += len(yb)
            for x in task["statements"]:
                s = x["id"]
                n["pairs"] += 1
                if not pa or not pb or s in ua or s in ub:
                    n["unsure"] += 1
                    continue
                if (s in ya) != (s in yb):
                    n["disagree"] += 1
                    n["a_only" if s in ya else "b_only"] += 1
                    continue
                pairs[(cid, pid, s)] = s in ya
                n["both_yes" if s in ya else "both_no"] += 1
            wa, wb = pa.get("water"), pb.get("water")
            if wa == wb and wa in ("yes", "no"):
                water[(cid, pid)] = wa == "yes"
                n[f"water_{wa}"] += 1
            sa, sb = pa.get("scene"), pb.get("scene")
            if sa == sb and sa in ("outdoor", "indoor"):
                scene[(cid, pid)] = sa
                n["scene_agree"] += 1
                n[f"scene_{sa}"] += 1
            ra, rb = pa.get("readable"), pb.get("readable")
            if ra == rb and ra in ("yes", "no"):
                readable[(cid, pid)] = ra == "yes"
                n["readable_agree"] += 1
                n["unreadable"] += 1 if ra == "no" else 0
        m = n["both_yes"] + n["both_no"] + n["disagree"]  # Cohen's kappa on the pairs neither marked cannot tell
        if m:
            pa_ = (n["both_yes"] + n["both_no"]) / m
            ra_, rb_ = (n["both_yes"] + n["a_only"]) / m, (n["both_yes"] + n["b_only"]) / m
            pe = ra_ * rb_ + (1 - ra_) * (1 - rb_)
            n["kappa"] = round((pa_ - pe) / (1 - pe), 3) if pe < 1 else None
        counts[cid] = n
    return {"pairs": pairs, "water": water, "scene": scene, "readable": readable, "counts": counts}


# ------------------------------------------------------------------------------------------------ filing (after the freeze)
def _guard_env() -> Path:
    """Writes only under data/eval/pc3: its own database and store, no mirror, local files."""
    import os

    db, store = settings.db_url, os.environ.get("STORAGE_DIR", "")
    want = (OUT / "app.db").resolve()
    ok = (db.startswith("sqlite:///") and Path(db.split("sqlite:///", 1)[1]).resolve() == want
          and store and Path(store).resolve() == (OUT / "storage").resolve()
          and settings.storage_backend == "local" and os.environ.get("DB_MIRROR", "").lower() == "off")
    if not ok:
        raise SystemExit("refused: set DATABASE_URL=sqlite:///<backend>/data/eval/pc3/app.db, "
                         "STORAGE_DIR=<backend>/data/eval/pc3/storage, STORAGE_BACKEND=local, DB_MIRROR=off")
    return want


SWITCHES = ("PHOTO_CONTEXT", "PHOTO_CONTEXT_V3", "PHOTO_EXTERIOR", "PHOTO_WATER_CHECK")  # pc3_prereg RULES["what"]


def _switches_on() -> None:
    import os

    off = [s for s in SWITCHES if os.environ.get(s, "").lower() != "on"]
    if off:
        raise SystemExit("refused: set " + ", ".join(f"{s}=on" for s in off) + " (the switches under test)")


def file_claims() -> list[str]:
    """The three claims through the real intake (pcr_real.file_claims' way: each upload file registered as an upload
    registers it, the job runner until no job is left while holding the machine's GPU lock, then the room question for
    each photo no document places), with the switches under test on. Users get a random password: nobody signs in."""
    import secrets
    import time
    from datetime import date
    from decimal import Decimal

    from sqlalchemy import func, select

    from app.eval import pc3_prereg as pr

    pr.guard(scoring=False)
    _guard_env()
    _switches_on()
    if not settings.photo_water_check:
        raise SystemExit("refused: settings.photo_water_check is off")
    from app import (
        gpu_lock,
        models,  # noqa: F401
    )
    from app.db import SessionLocal, init_db
    from app.models import Claim, Job, User
    from app.services import audit, intake, workflow
    from app.services.auth import hash_password
    from seed.seed import USERS

    init_db()
    done = []
    with SessionLocal() as db:
        pw = hash_password(secrets.token_hex(16))
        for uid, un, name, role, title, lim in USERS:
            if db.get(User, uid) is None:
                db.add(User(id=uid, username=un, name=name, role=role, title=title, password_hash=pw,
                            authority_limit=Decimal(lim) if lim else None))
        db.flush()
        handler = db.get(User, "U-HANDLER")
        for key, c in SPEC.items():
            cid = c["claim_id"]
            if db.get(Claim, cid) is not None:
                continue
            files = sorted((OUT / "upload" / key).iterdir(), key=lambda f: f.name)
            claim = Claim(id=cid, policy_number=f"REAL-{cid[-5:]}", carrier="Real public claim (local test)",
                          insured_name=c["insured"], property_address=c["address"],
                          property_type="Residential - single family",
                          loss_date=date.fromisoformat(c["loss_date"]), reported_date=date.fromisoformat(c["loss_date"]),
                          loss_type=c["loss_type"], cause_of_loss=c["cause"][:300], description=c["cause"][:1000],
                          reported_amount=Decimal("15000.00"), status="intake_processing", priority="normal",
                          assigned_to="U-EXAMINER", created_by="U-HANDLER")
            db.add(claim)
            workflow.ensure_stages(db, claim)
            audit.record(db, "claim.created", user=handler, claim_id=cid, entity="claim", entity_id=cid,
                         actor="app.eval.pc3_fresh")
            for f in files:
                intake.register(db, claim, f.name, f.read_bytes(), user=handler)
            workflow.refresh(db, cid)
            done.append(cid)
        db.commit()

    from app.services import pipeline  # noqa: F401  (registers the job handlers)
    from app.services.jobs import runner

    with gpu_lock.hold("pc3 fresh real claims: filing"):
        runner.after_job = workflow.refresh
        runner.start()
        t0, last = time.time(), None
        try:
            while True:
                free = __import__("shutil").disk_usage("C:/").free // 2**20
                if free < 5000:
                    raise SystemExit(f"stopped: C: has {free} MB free")
                with SessionLocal() as db:
                    rows = dict(db.execute(select(Job.status, func.count()).group_by(Job.status)).all())
                    cur = db.scalars(select(Job).where(Job.status == "running")).all()
                line = " ".join(f"{k}={v}" for k, v in sorted(rows.items())) + "  " + "; ".join(
                    f"{j.kind}:{j.claim_id}" for j in cur)
                if line != last:
                    print(f"[{time.time() - t0:6.0f}s] {line}", flush=True)
                    last = line
                if not rows.get("queued") and not rows.get("running"):
                    break
                time.sleep(5)
        finally:
            runner.stop()
        from app.modules.photos import context_check as cc
        from app.modules.photos import photo_context as pcx
        from app.services import photos as photo_svc

        with SessionLocal() as db:
            for c in SPEC.values():
                cid = c["claim_id"]
                todo = cc.missing(pcx.wanted_checks(db, cid), cc.stored(db, cid))
                n = cc.answer(db, cid, todo) if todo else 0
                m = photo_svc.mark_unreadable(db, cid)
                db.commit()
                print(f"room question {cid}: {len(todo)} photos, {n} model calls; unreadable {m}", flush=True)
    return done


# ------------------------------------------------------------------------------------------------ scoring (once)
def photo_map(db, key: str, cid: str) -> dict[str, str]:
    """{app photo document id: labelled photo id}: the figure the app cut from the photo-sheet PDF whose perceptual
    hash is within 12 of the labelled photo (pc3_prereg RULES["photos"])."""
    from sqlalchemy import select

    from app.models import Document
    from app.services import storage
    from app.vision import imagecheck

    want = set(_load("sample.json")[key]["photos"])
    hashes = {pid: imagecheck.phash((OUT / "raw" / key / f"{pid}.jpg").read_bytes()) for pid in want}
    out = {}
    for d in db.scalars(select(Document).where(Document.claim_id == cid, Document.kind == "image")):
        if (d.source or {}).get("channel") != "figure" or not d.storage_path:
            continue
        h = imagecheck.phash(storage.abs_path(d.storage_path).read_bytes())
        best = min(hashes.items(), key=lambda kv: imagecheck.hamming(h, kv[1]))
        if imagecheck.hamming(h, best[1]) <= 12:
            out[d.id] = best[0]
    return out


def _join(text: str, place: str | None, sts: list[dict], room_of: dict) -> list[str]:
    """pc3_prereg RULES["join"]: the statements a quote prints; on a tie, those printed in the quote's own area."""
    from app.eval import pcr_real
    from app.modules.photos import photo_context as pcx

    hit = pcr_real._hits(text, sts)
    if len(hit) > 1 and place:
        near = [h for h in hit if room_of.get(h) and pcx.same_place(place, room_of[h])]
        hit = near or hit
    return hit


def score_once() -> dict:
    """Score A once (pc3_prereg RULES): every quote the app shows, joined to the statements and to the gold."""
    import time

    from sqlalchemy import select

    from app.eval import pc3_prereg as pr
    from app.eval.pc2_dev import wilson_low

    pr.guard(scoring=True)
    _guard_env()
    _switches_on()
    from app.db import SessionLocal
    from app.models import AIOutput, Document
    from app.modules.photos import photo_context as pcx

    g = gold()
    st = _load("statements.json")
    sm = _load("sample.json")
    rows, water_rows, maps, unread = [], [], {}, []
    with SessionLocal() as db:
        for key, c in SPEC.items():
            cid, sts = c["claim_id"], st[key]
            room_of = {x["sid"]: x["room"] for x in sts}
            pm = photo_map(db, key, cid)
            maps[cid] = {"app_photos": len(pm), "labelled": len(sm[key]["photos"]),
                         "labelled_not_made": sorted(set(sm[key]["photos"]) - set(pm.values()))}
            r = pcx.read(db, cid)
            by_key = {x.key: x for x in r.statements}
            res = pcx.build(db, cid)
            for did, ph in (res.get("photos") or {}).items():
                pid = pm.get(did)
                for row in ph.get("rows") or []:
                    for qi, q in enumerate(row.get("quotes") or []):
                        s = by_key.get(q.get("key"))
                        text, place = (s.text if s else q.get("text") or ""), (s.place if s else None)
                        hit = _join(text, place, sts, room_of)
                        sid, gl, why = None, None, None
                        if not hit:
                            why = "unjoined"
                        elif pid is None:
                            why = "photo not labelled"
                        else:
                            gs = {g["pairs"].get((cid, pid, h)) for h in hit}
                            if len(hit) == 1:
                                sid, gl = hit[0], gs.pop()
                                why = None if gl is not None else "pair not in gold"
                            elif len(gs) == 1 and None not in gs:
                                sid, gl = "|".join(hit), gs.pop()
                            else:
                                why = "ambiguous"
                        rows.append({"claim": cid, "photo": pid, "doc": did, "sid": sid, "label": row.get("label"),
                                     "lead": qi == 0, "gold": gl, "why": why, "place": place,
                                     "tier": (q.get("tier") if isinstance(q, dict) else None), "text": text[:200]})
            for o in db.scalars(select(AIOutput).where(AIOutput.claim_id == cid,
                                                       AIOutput.output_type == "image_observation",
                                                       AIOutput.review_status != "superseded")):
                pid = pm.get(o.document_id)
                gw = g["water"].get((cid, pid)) if pid else None
                for b in (o.content or {}).get("observations") or []:
                    if b.get("damage_type") == "standing_water":
                        water_rows.append({"claim": cid, "photo": pid, "check": b.get("check"),
                                           "by": b.get("checked_by"), "gold": gw, "shown": True})
                for b in (o.content or {}).get("withheld") or []:
                    if b.get("damage_type") == "standing_water":
                        water_rows.append({"claim": cid, "photo": pid, "check": "dropped", "by": b.get("reason"),
                                           "gold": gw, "shown": False})
            for did, pid in pm.items():
                d = db.get(Document, did)
                q = ((d.meta or {}).get("quality") or {}) if d else {}
                unread.append({"claim": cid, "photo": pid, "marked": bool(q.get("unreadable")),
                               "gold_readable": g["readable"].get((cid, pid))})

    sid_kind = {(SPEC[k]["claim_id"], x["sid"]): x for k in SPEC for x in st[k]}

    def prec(rs):
        k = [x for x in rs if x["gold"] is not None]
        right = sum(1 for x in k if x["gold"])
        return {"rows": len(k), "right": right, "precision": round(right / len(k), 3) if k else None,
                "wilson_low": wilson_low(right, len(k)), "not_scored": len(rs) - len(k)}

    def arm(cids: set[str], photos: set | None = None, keep=lambda k: True) -> dict:
        rs = [x for x in rows if x["claim"] in cids and (photos is None or (x["claim"], x["photo"]) in photos)]
        match = prec([x for x in rs if x["label"] == "matches"])
        decide = prec([x for x in rs if x["label"] in ("fits_unconfirmed", "maybe")])
        yes = {k for k, v in g["pairs"].items() if v and k[0] in cids and (photos is None or (k[0], k[1]) in photos)
               and keep(k)}
        shown = {(x["claim"], x["photo"], s) for x in rs if x["sid"] for s in x["sid"].split("|")}
        cov = round(len(yes & shown) / len(yes), 3) if yes else None
        mb, sb = pr.MATCH_BARS, pr.SHOW_BARS
        ok = bool(match["rows"] >= mb["min_rows"] and (match["precision"] or 0) >= mb["precision"]
                  and match["wilson_low"] >= mb["wilson_low"] and (cov or 0) >= sb["coverage"]
                  and (decide["precision"] or 0) >= sb["decide_precision"])
        whys = {}
        for x in rs:
            if x["why"]:
                whys[x["why"]] = whys.get(x["why"], 0) + 1
        return {"pass": ok, "matches": match, "decide": decide, "lead_quotes": prec([x for x in rs if x["lead"]]),
                "all_quotes": prec(rs), "coverage": cov, "gold_yes": len(yes), "gold_yes_shown": len(yes & shown),
                "quotes": len(rs), "not_scored_why": whys,
                "labels_shown": {lb: sum(1 for x in rs if x["label"] == lb) for lb in sorted({x["label"] for x in rs})}}

    ids = {c["claim_id"] for c in SPEC.values()}
    outdoor = {k for k, v in g["scene"].items() if v == "outdoor"}
    indoor = {k for k, v in g["scene"].items() if v == "indoor"}
    kept = [x for x in water_rows if x["shown"] and x["check"] == "kept" and x["gold"] is not None]
    out = {"A_all": arm(ids),  # the verdict (pc3_prereg RULES["decides"]); everything below is reported only
           "per_claim": {c: arm({c}) for c in sorted(ids)},
           "outdoor_photos": arm(ids, outdoor), "indoor_photos": arm(ids, indoor),
           "coverage_without_captions": arm(ids, keep=lambda k: (sid_kind.get((k[0], k[2])) or {}).get("kind")
                                            != "caption")["coverage"],
           "coverage_without_absence": arm(ids, keep=lambda k: not NEGATIVE.search(
               (sid_kind.get((k[0], k[2])) or {}).get("text") or ""))["coverage"],
           "W": {"boxes": len(water_rows), "kept_scored": len(kept), "kept_right": sum(1 for x in kept if x["gold"]),
                 "real_water_hidden": sum(1 for x in water_rows if not x["shown"] and x["gold"] is True),
                 "rows": water_rows},
           "unreadable": {"marked_right": sum(1 for x in unread if x["marked"] and x["gold_readable"] is False),
                          "marked_wrong": sum(1 for x in unread if x["marked"] and x["gold_readable"] is True),
                          "missed": sum(1 for x in unread if not x["marked"] and x["gold_readable"] is False),
                          "gold_unreadable": sum(1 for x in unread if x["gold_readable"] is False),
                          "photos": len(unread)},
           "gold_counts": g["counts"], "photo_maps": maps, "rows": rows}
    (OUT / "results.json").write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    pr.mark_scored()
    out["scored_at"] = time.strftime("%Y-%m-%d %H:%M:%S %z")
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["process", "statements", "bundle", "labeltask", "labelcheck", "file", "score"])
    a = ap.parse_args(argv)
    getattr(sys.stdout, "reconfigure", lambda **_: None)(encoding="utf-8")
    if a.what == "process":
        for k, s in process().items():
            print(f"{k}: {s}")
    elif a.what == "statements":
        write_statements()
    elif a.what == "bundle":
        for k, fs in bundle().items():
            print(f"{k}: {len(fs)} files ({sum(f.stat().st_size for f in fs) / 1e6:.1f} MB): " + ", ".join(f.name for f in fs))
    elif a.what == "labeltask":
        for k, t in label_task().items():
            print(f"{k}: {len(t['photos'])} photos x {len(t['statements'])} statements = "
                  f"{len(t['photos']) * len(t['statements'])} pairs -> {OUT / f'label_task_{k}.json'}")
    elif a.what == "labelcheck":
        print("; ".join(labels_complete()) or "both labels complete")
        for cid, n in gold()["counts"].items():
            print(cid, n)
    elif a.what == "file":
        print("filed:", file_claims())
    else:
        out = score_once()

        def line(x):
            return (f"pass={x['pass']} matches {x['matches']['right']}/{x['matches']['rows']} decide "
                    f"{x['decide']['right']}/{x['decide']['rows']} coverage {x['gold_yes_shown']}/{x['gold_yes']} "
                    f"({x['coverage']}) quotes {x['quotes']} not scored {x['not_scored_why']}")
        print("A pooled:", line(out["A_all"]))
        for cid, x in out["per_claim"].items():
            print(f"  {cid}:", line(x))
        print("  outdoor photos:", line(out["outdoor_photos"]))
        print("  indoor photos:", line(out["indoor_photos"]))
        print("coverage without captions", out["coverage_without_captions"], "without absence statements",
              out["coverage_without_absence"])
        print("W:", {k: v for k, v in out["W"].items() if k != "rows"})
        print("unreadable:", out["unreadable"])


if __name__ == "__main__":
    main()
