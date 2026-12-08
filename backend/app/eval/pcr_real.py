"""photo-context on REAL claims (7 Dec 2026): the user asked to test photo vs documents "on real claims instead of made up
ones to test real accuracy", from public files found online. Three never-seen claims, prepared from the downloads in
data/eval/real_claims/ (README there): a city's tornado damage assessment (Brookings), a homeowner's court exhibit
(Andersen: public adjuster's estimate by room, scanned photo report) and a homeowner's own Hurricane Helene claim
(insurer estimates + gallery photos). Local testing only: never seeded, shipped or shared.

Each claim goes in as such a file arrives: Brookings as its original PDF (the app cuts out the photos and reads their
captions); Helene as its two estimate PDFs and 27 photo files; Andersen as its estimate pages and 40 of its 235 photos
as files (the app finds no photo on its black-and-white scan pages, a finding of its own), 20 of its 59 photo-report
pages drawn at random (seed below) before any model or labeller sees a photo.

Statements are cut from the documents' own text (pages.json, the PDF's text layer or OCR) by this module, not by the
app: estimate line items with the room printed above them, report sentences that describe damage, and the captions
printed under Brookings' photos. Two Sonnet helpers then label, blind and apart, which statements each photo shows;
gold is where they agree. Pre-registered in pcr_prereg.json before the claims are filed; scored once.

    python -m app.eval.pcr_real statements   statements.json + sample.json (+ prints counts)
    python -m app.eval.pcr_real bundle       the upload files per claim -> data/eval/pcr/upload/<claim>/
    python -m app.eval.pcr_real labeltask    label_task.json (+ raw/ 1024 px copies) for the two labellers
    python -m app.eval.pcr_real freeze       pcr_prereg.json: plan, bars, code/data hashes (once, after labels)
    python -m app.eval.pcr_real file         the claims through the real intake and jobs (guarded environment)
    python -m app.eval.pcr_real score        once, after the freeze (same environment as file)
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
import time
from pathlib import Path

from app.config import settings

ROOT = Path(__file__).resolve().parents[2]  # backend/
SRC = settings.data_dir / "eval" / "real_claims"
OUT = settings.data_dir / "eval" / "pcr"
SEED = 20261207
ANDERSEN_PAGES = 20  # of its 59 photo-report pages (2 photos each) -> 40 photos

CLAIMS = {
    "brookings": {
        "claim_id": "CLM-96101", "insured": "Elias Brookings School (City of Springfield)",
        "address": "367 Hancock Street, Springfield, MA", "loss_date": "2011-06-01", "loss_type": "wind",
        "cause": "Tornado of June 1, 2011 damaged the school: roof, parapets, windows, walls, stair enclosure, "
                 "basement flooding and rooftop equipment.",
        "narrative_pages": [13, 14, 22, 23, 24, 25, 26, 27, 28, 42, 43, 44],
    },
    "andersen": {
        "claim_id": "CLM-96102", "insured": "Andersen residence (court exhibit)", "address": "Winter Garden, FL",
        "loss_date": "2024-10-09", "loss_type": "wind",
        "cause": "Hurricane damage to a two-storey house: roof, exterior stucco, and interior water damage.",
        "estimate_pages": list(range(10, 36)) + list(range(36, 42)),  # Lifeline 10-35, Baez 36-41 (first copies)
        "baez_pages": list(range(36, 42)),
    },
    "helene": {
        "claim_id": "CLM-96103", "insured": "Helene homeowner", "address": "Greenwood, SC", "loss_date": "2024-09-26",
        "loss_type": "wind",
        "cause": "Hurricane Helene wind and a fallen tree damaged the roof, roof framing, gutters and siding; water "
                 "entered rooms below.",
    },
}

UNITS = r"(?:SF|LF|EA|SQ|HR|SY|CF|DA|WK|MO|CY|LS|RM|GL|TN|PR|BF|DY|MH|SH)"
QTY = re.compile(rf"^\s*[\d,]+\.\d{{2}}\s*{UNITS}\b")
ITEM = re.compile(r"^\s*(\d{1,3})\.\s+(\S.*\S)\s*$")
DAMAGE = re.compile(r"\b(damag\w*|broken|blown|collaps\w*|crack\w*|missing|water|flood\w*|leak\w*|wet|torn|"
                    r"detach\w*|displac\w*|fail\w*|debris|bent|buckl\w*|dislodg\w*|shatter\w*|punctur\w*|sag\w*|"
                    r"stain\w*|mold|mould|rot\w*|lift\w*|ballooned|toppled|fallen|destroy\w*|ripped|loose)\b", re.IGNORECASE)
BOILER = re.compile(r"(?:dear |sincerely|very truly|phone|fax|www\.|@|suite \d|please (?:call|contact)|"
                    r"page \d+ of|case \d|pageid)", re.IGNORECASE)


def _pages(key: str) -> list[dict]:
    return json.loads((SRC / key / "pages.json").read_text(encoding="utf-8"))


def _photos(key: str) -> list[dict]:
    return json.loads((SRC / key / "photos.json").read_text(encoding="utf-8"))


def _clean(t: str) -> str:
    return " ".join((t or "").replace(" ", " ").split())


def _items(lines: list[str], room_of) -> list[tuple[str, str | None]]:
    """Estimate line items ("33. R&R Tarp - poly - w/sandbags -" + "per sq ft (lab & mat)") joined across their
    wrapped lines up to the quantity line; with the room `room_of(i)` says was printed above line i."""
    out, i = [], 0
    while i < len(lines):
        m = ITEM.match(lines[i])
        if not m:
            i += 1
            continue
        desc, j = [m.group(2)], i + 1
        while j < len(lines) and j <= i + 4 and not QTY.match(lines[j]) and not ITEM.match(lines[j]):
            desc.append(lines[j].strip())
            j += 1
        if j < len(lines) and QTY.match(lines[j]):
            text = _clean(" ".join(desc)).rstrip(" -")
            if len(text) >= 6:
                out.append((text, room_of(i)))
            i = j + 1
        else:
            i += 1
    return out


ROOM_WORDS = re.compile(r"\b(room|hall\w*|kitchen|bath\w*|bed\w*|closet|loft|stairs?|roof\w*|exterior|elevation|"
                        r"garage|attic|laundry|dining|living|family|foyer|entry|office|den|porch|debris|tree|framing|"
                        r"dwelling|interior|level|basement|utility|pantry|vanity|gutters?)\b", re.IGNORECASE)


def _room_name(line: str) -> str | None:
    """A line that names a room or area ("CONTINUED - Kitchen", "Hallway 2", "Subroom: Vanity Area/Room (1)"), else
    None (sizes, totals, page heads, item text)."""
    s = re.sub(r"^\s*(?:CONTINUED\s*-\s*|Subroom:\s*)", "", line.strip(), flags=re.IGNORECASE)
    s = re.sub(r"\s*\(\d+\)\s*$", "", s)
    if not s or len(s) > 40 or not s[0].isalpha() or re.search(r"[:'\"$@]|\d{2,}|\.\d", s):
        return None
    if re.match(r"(?i)(missing wall|opens into|totals?\b|area totals|grand total|labor minimum|page\b|height\b)", s):
        return s if False else None
    return s if ROOM_WORDS.search(s) else None


def _rooms_by_header(lines: list[str], marker, start: str | None) -> list[str | None]:
    """The room in force at each line: the nearest line naming a room within the 30 lines above `marker` (a column
    header or a room-size block); carried from the previous page (`start`)."""
    room, out = start, []
    heads = {}
    for k, l in enumerate(lines):
        if marker(l) and k > 0:
            prev = next((r for x in range(k - 1, max(-1, k - 31), -1) if (r := _room_name(lines[x]))), None)
            if prev:
                heads[k] = prev
    for k, l in enumerate(lines):
        if k + 1 in heads:
            room = heads[k + 1]
        out.append(room)
    return out


def _sentences(text: str) -> list[str]:
    t = _clean(text)
    parts = re.split(r"(?<=[.;!?])\s+(?=[A-Z(])|\s+(?=•)|\s+(?=\d\.\s+[A-Z])", t)
    return [p.strip(" •-") for p in parts]


def statements() -> dict:
    """{claim: [{"sid", "text", "room", "kind", "from"}]} from the documents' own text."""
    out = {}
    # Brookings: the captions printed under the photos, and the engineers' sentences that describe damage
    b, sts = CLAIMS["brookings"], []
    for p in _photos("brookings"):
        sts.append({"text": _clean(p["caption"]), "room": None, "kind": "caption",
                    "from": f"caption printed under a photo, page {p['page']}"})
    pages = {p["page"]: p["text"] for p in _pages("brookings")}
    shape = lambda l: re.sub(r"\d+", "#", _clean(l).lower())
    seen_on: dict[str, set[int]] = {}
    for n in b["narrative_pages"]:
        for l in pages.get(n, "").splitlines():
            if _clean(l):
                seen_on.setdefault(shape(l), set()).add(n)
    running = {k for k, v in seen_on.items() if len(v) >= 3}  # page heads and feet, not text
    for n in b["narrative_pages"]:
        body = "\n".join(l for l in pages.get(n, "").splitlines() if shape(l) not in running)
        for s in _sentences(body):
            if 30 <= len(s) <= 400 and DAMAGE.search(s) and not BOILER.search(s):
                sts.append({"text": s, "room": None, "kind": "report", "from": f"engineers' report, page {n}"})
    out["brookings"] = sts
    # Andersen: the public adjuster's estimate by room (Lifeline) and the restorer's estimate (Baez), first copies
    a, sts, room = CLAIMS["andersen"], [], None
    pages = {p["page"]: p["text"] for p in _pages("andersen")}
    for n in a["estimate_pages"]:
        lines = pages.get(n, "").splitlines()
        if n in a["baez_pages"]:
            rooms = [None] * len(lines)
        else:
            rooms = _rooms_by_header(lines, lambda l: l.strip() == "DESCRIPTION", room)
            room = rooms[-1] if rooms else room
        for text, r in _items(lines, lambda i, rooms=rooms: rooms[i]):
            sts.append({"text": text, "room": r, "kind": "estimate_line",
                        "from": f"{'restorer' if n in a['baez_pages'] else 'public adjuster'}'s estimate, page {n}"
                                + (f" (room printed above it: {r})" if r else "")})
    out["andersen"] = sts
    # Helene: State Farm's two estimates, line items with the area printed above them
    sts = []
    for doc in sorted({p["doc"] for p in _pages("helene")}):
        room = None
        for p in sorted((x for x in _pages("helene") if x["doc"] == doc), key=lambda x: x["page"]):
            lines = p["text"].splitlines()
            if not any("QUANTITY" in l for l in lines) and not any(QTY.match(l) for l in lines):
                continue
            rooms = _rooms_by_header(lines, lambda l: bool(re.search(r"SF Walls\s*$", l)), room)
            room = rooms[-1] if rooms else room
            for text, r in _items(lines, lambda i, rooms=rooms: rooms[i]):
                sts.append({"text": text, "room": r, "kind": "estimate_line",
                            "from": f"insurer's estimate ({'revised, Mar 2025' if 'Revised' in doc else 'Nov 2024'}), "
                                    f"page {p['page']}" + (f" (area printed above it: {r})" if r else "")})
    out["helene"] = sts
    for key, sts in out.items():  # one statement per wording and room; ids in order
        seen, keep = set(), []
        for x in sts:
            k = (x["text"].lower(), (x["room"] or "").lower())
            if x["text"] and k not in seen:
                seen.add(k)
                keep.append(x)
        out[key] = [{"sid": f"s{i:03d}", **x} for i, x in enumerate(keep, 1)]
    return out


def sample() -> dict:
    """Which photos each claim brings: all of Brookings' and Helene's; Andersen's from 20 photo-report pages drawn with
    SEED (2 photos a page)."""
    an = _photos("andersen")
    pages = sorted({p["page"] for p in an})
    pick = sorted(random.Random(SEED).sample(pages, ANDERSEN_PAGES))
    return {"brookings": [p["id"] for p in _photos("brookings")],
            "andersen": [p["id"] for p in an if p["page"] in pick],
            "helene": [p["id"] for p in _photos("helene")],
            "andersen_pages": pick, "seed": SEED}


def write_statements() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    st, sm = statements(), sample()
    (OUT / "statements.json").write_text(json.dumps(st, indent=1, ensure_ascii=False), encoding="utf-8")
    (OUT / "sample.json").write_text(json.dumps(sm, indent=1), encoding="utf-8")
    for k, v in st.items():
        kinds = {}
        for x in v:
            kinds[x["kind"]] = kinds.get(x["kind"], 0) + 1
        print(f"{k}: {len(v)} statements {kinds}; photos {len(sm[k])}; rooms {sorted({x['room'] for x in v if x['room']})[:12]}")


def _load(name: str):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def _photo(key: str, pid: str) -> dict:
    return next(p for p in _photos(key) if p["id"] == pid)


def bundle() -> dict[str, list[Path]]:
    """The files each claim is uploaded with, as such a claim arrives (see the module note)."""
    import shutil

    import fitz

    sm, up = _load("sample.json"), OUT / "upload"
    dl = SRC / "downloads"
    out = {}
    for key in CLAIMS:
        d = up / key
        d.mkdir(parents=True, exist_ok=True)
        files = []
        if key == "brookings":
            src = dl / "brookings" / "BROOKINGS_Emergency_Damage_AssessmentAPPENDIX.pdf"
            shutil.copyfile(src, d / src.name)
            files.append(d / src.name)
        elif key == "andersen":
            src = fitz.open(dl / "andersen" / "gov.uscourts.flmd.445510.1.1.pdf")
            ex = fitz.open()
            ex.insert_pdf(src, from_page=9, to_page=40)  # pages 10-41: the public adjuster's and restorer's estimates
            dst = d / "Andersen - estimates (exhibit pages 10-41).pdf"
            ex.save(dst)
            files.append(dst)
        else:
            for pdf in sorted((dl / "helene" / "pdf").glob("*.pdf")):
                shutil.copyfile(pdf, d / pdf.name)
                files.append(d / pdf.name)
        if key != "brookings":  # photos as their own files
            for pid in sm[key]:
                p = _photo(key, pid)
                dst = d / f"{pid}.jpg"
                shutil.copyfile(SRC / key / p["file"], dst)
                files.append(dst)
        out[key] = files
    return out


def label_task() -> dict:
    """One task per claim for the blind labellers: the claim's statements once, then each photo (a 1024 px copy,
    nothing drawn on it) with what the source says about it. Written before any model reads these claims."""
    from PIL import Image, ImageOps

    st, sm = _load("statements.json"), _load("sample.json")
    tasks = {}
    for key, c in CLAIMS.items():
        raw = OUT / "raw" / key
        raw.mkdir(parents=True, exist_ok=True)
        photos = []
        for pid in sm[key]:
            p = _photo(key, pid)
            dst = raw / f"{pid}.jpg"
            if not dst.exists():
                im = ImageOps.exif_transpose(Image.open(SRC / key / p["file"])).convert("RGB")
                im.thumbnail((1024, 1024))
                im.save(dst, quality=90)
            ctx = ({"printed_under_it": p["caption"], "report_section": p.get("section")} if key == "brookings" else
                   {"owner_caption": p["caption"],
                    "note": "the homeowner's own caption from their photo gallery; not part of the claim documents"}
                   if key == "helene" else
                   {"photo_number": p.get("photo_no"),
                    "note": "a page of the public adjuster's photo report, scanned in black and white; no caption"})
            photos.append({"photo": f"{c['claim_id']}:{pid}", "image": str(dst), **ctx})
        tasks[key] = {"claim": c["claim_id"], "about": c["cause"],
                      "statements": [{"id": x["sid"], "text": x["text"], "from": x["from"]} for x in st[key]],
                      "photos": photos}
        (OUT / f"label_task_{key}.json").write_text(json.dumps(tasks[key], indent=1, ensure_ascii=False),
                                                    encoding="utf-8")
    return tasks


# ---------------------------------------------------------------- the freeze (after both labels, before any read)
FREEZE = OUT / "prereg.json"
SCORED = OUT / "scored.json"
CODE = ["app/eval/pcr_real.py", "app/eval/pc2_fresh.py", "app/eval/pc2_prereg.py",
        "app/modules/photos/photo_context.py", "app/modules/photos/context_check.py", "app/vision/tasks/photo_v5.py",
        "app/vision/claim_check.py", "app/vision/photo_claims.py", "app/vision/providers/ollama.py",
        "app/services/photos.py", "app/services/intake.py", "app/vision/document.py", "app/vision/figures.py"]
RULES = {
    "what": ("Real accuracy of photo vs documents (photo-context-v2, PHOTO_CONTEXT=on: each photo's rows with quotes "
             "from the claim's documents) on three real public claims nobody tuned on. Nothing goes live on this "
             "score by itself: live is 'story' (the user's choice, 7 Dec); passing here is the condition for offering "
             "'on' again."),
    "gold": ("Two Sonnet labellers, blind and apart (label_brief.md), label every (photo, statement) pair of each "
             "claim: yes / no / cannot tell. Gold is a pair both say yes or both say no; a pair they disagree on, or "
             "either marks cannot tell, is left out and counted. Statements are cut from the documents' own text by "
             "this module (pages.json), so the pairs labelled do not depend on what the app offers."),
    "join": ("A quote the app shows is joined to the statements by its words (pc2_fresh.join_statement's tests: one "
             "contains the other, or 0.85 alike). When several fit equally, the ones printed in the quote's own room "
             "are kept; if several still fit, the quote is scored when they all have the same gold for the photo, "
             "else left out and counted (ambiguous). A quote no statement fits is counted (unjoined), never scored."),
    "photos": ("A labelled photo is the app's photo when it is the uploaded file of that name (Andersen, Helene), or "
               "the figure the app cut from Brookings' pages whose perceptual hash is within 12 of it. A labelled "
               "photo the app never made still counts in coverage (its gold yes pairs were not shown)."),
    "decides": ("A on all three claims pooled, on pc2's bars (MATCH_BARS, SHOW_BARS). Each claim is reported on its "
                "own, and the pool without Andersen (black-and-white scans) beside it. W (reflection check, live "
                "since 13:41) is reported only: water gold is where both labellers agree."),
    "once": "Scored once, in the environment the claims were filed in. Nothing is tuned on these claims.",
}


def _rel(p: Path) -> str:
    return p.resolve().relative_to(ROOT).as_posix()


def _data_files() -> list[str]:
    fs = [OUT / "statements.json", OUT / "sample.json", OUT / "label_brief.md"]
    fs += sorted(OUT.glob("label_task_*.json")) + sorted((OUT / "labels_a").glob("*.json"))
    fs += sorted((OUT / "labels_b").glob("*.json")) + sorted(f for f in (OUT / "upload").rglob("*") if f.is_file())
    return [_rel(f) for f in fs]


def _state() -> dict:
    from app.eval import pc2_prereg as pr
    from app.eval import prereg_fresh as pf0

    return json.loads(json.dumps({
        "code": {f: pf0.sha(f) for f in CODE}, "data": {f: pf0.sha(f) for f in _data_files()},
        "models": pr.digests(), "bars": {"match": pr.MATCH_BARS, "show": pr.SHOW_BARS, "water": pr.WATER_BARS},
        "rules": RULES}, default=str))


def _labels(side: str, key: str) -> dict:
    p = OUT / f"labels_{side}" / f"{key}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def labels_complete() -> list[str]:
    """What is missing from the two labels (empty when every photo of every task is labelled by both)."""
    bad = []
    for key in CLAIMS:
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
    return bad


def freeze() -> dict:
    if FREEZE.exists():
        sys.exit(f"{FREEZE} exists: the freeze is written once")
    if (OUT / "app.db").exists():
        sys.exit("the claims were filed already: the freeze must come before any read")
    bad = labels_complete()
    if bad:
        sys.exit("labels incomplete: " + "; ".join(bad))
    d = {"frozen_at": time.strftime("%Y-%m-%d %H:%M:%S %z"), **_state()}
    FREEZE.write_text(json.dumps(d, indent=1), encoding="utf-8")
    return d


def verify() -> list[str] | None:
    if not FREEZE.exists():
        return None
    d, now = json.loads(FREEZE.read_text(encoding="utf-8")), _state()
    bad = [f"{f} changed" for f, h in {**d["code"], **d["data"]}.items() if {**now["code"], **now["data"]}.get(f) != h]
    bad += [f"{f} added" for f in now["data"] if f not in d["data"]]
    bad += [f"model {m}: {now['models'].get(m)}, frozen {v}" for m, v in d["models"].items() if now["models"].get(m) != v]
    bad += ["bars differ"] if now["bars"] != d["bars"] else []
    return bad


def guard(scoring: bool) -> None:
    bad = verify()
    if bad is None:
        sys.exit("not frozen: run python -m app.eval.pcr_real freeze first")
    if bad:
        sys.exit("changed since the freeze: " + "; ".join(bad))
    if scoring and SCORED.exists():
        sys.exit(f"already scored at {json.loads(SCORED.read_text(encoding='utf-8'))['scored_at']} (scored once)")


# ---------------------------------------------------------------- filing (the real intake and jobs, guarded)
def _guard_env() -> Path:
    """Writes only under data/eval/pcr: its own database and store, no mirror, local files."""
    import os

    db, store = settings.db_url, os.environ.get("STORAGE_DIR", "")
    want = (OUT / "app.db").resolve()
    ok = (db.startswith("sqlite:///") and Path(db.split("sqlite:///", 1)[1]).resolve() == want
          and store and Path(store).resolve() == (OUT / "storage").resolve()
          and settings.storage_backend == "local" and os.environ.get("DB_MIRROR", "").lower() == "off")
    if not ok:
        raise SystemExit("refused: set DATABASE_URL=sqlite:///<backend>/data/eval/pcr/app.db, "
                         "STORAGE_DIR=<backend>/data/eval/pcr/storage, STORAGE_BACKEND=local, DB_MIRROR=off")
    return want


def file_claims() -> list[str]:
    """The three claims through the real intake (each upload file registered as an upload registers it), then the job
    runner until no job is left (holding the machine's GPU lock, so the live app's own jobs go first), then
    photo-context-v2's room question for each photo no document gives a room, as a page view queues it. With the
    switches under test on: PHOTO_CONTEXT=on, PHOTO_WATER_CHECK=on. Users get a random password: nobody signs in."""
    import os
    import secrets
    from datetime import date
    from decimal import Decimal

    from sqlalchemy import func, select

    guard(scoring=False)
    _guard_env()
    if not settings.photo_water_check or os.environ.get("PHOTO_CONTEXT", "").lower() != "on":
        raise SystemExit("refused: set PHOTO_CONTEXT=on and PHOTO_WATER_CHECK=on (the switches under test)")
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
        for key, c in CLAIMS.items():
            cid = c["claim_id"]
            if db.get(Claim, cid) is not None:
                continue
            files = sorted((OUT / "upload" / key).iterdir(), key=lambda f: (f.suffix.lower() != ".pdf", f.name))
            claim = Claim(id=cid, policy_number=f"REAL-{cid[-5:]}", carrier="Real public claim (local test)",
                          insured_name=c["insured"], property_address=c["address"],
                          property_type="Residential - single family" if key != "brookings" else "Commercial - school",
                          loss_date=date.fromisoformat(c["loss_date"]), reported_date=date.fromisoformat(c["loss_date"]),
                          loss_type=c["loss_type"], cause_of_loss=c["cause"][:300], description=c["cause"][:1000],
                          reported_amount=Decimal("15000.00"), status="intake_processing", priority="normal",
                          assigned_to="U-EXAMINER", created_by="U-HANDLER")
            db.add(claim)
            workflow.ensure_stages(db, claim)
            audit.record(db, "claim.created", user=handler, claim_id=cid, entity="claim", entity_id=cid,
                         actor="app.eval.pcr_real")
            for f in files:
                intake.register(db, claim, f.name, f.read_bytes(), user=handler)
            workflow.refresh(db, cid)
            done.append(cid)
        db.commit()

    from app.services import pipeline  # noqa: F401  (registers the job handlers)
    from app.services.jobs import runner

    with gpu_lock.hold("pcr real claims: filing"):
        runner.after_job = workflow.refresh
        runner.start()
        t0, last = time.time(), None
        try:
            while True:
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

        with SessionLocal() as db:
            for c in CLAIMS.values():
                cid = c["claim_id"]
                todo = cc.missing(pcx.wanted_checks(db, cid), cc.stored(db, cid))
                n = cc.answer(db, cid, todo) if todo else 0
                db.commit()
                print(f"room question {cid}: {len(todo)} photos, {n} model calls", flush=True)
    return done


# ---------------------------------------------------------------- scoring (once, after the freeze)
def gold() -> dict:
    """{"pairs": {(claim_id, pid, sid): bool}, "water": {(claim_id, pid): bool}, "counts": per claim}: where both
    labellers agree, no cannot-tell."""
    pairs, water, counts = {}, {}, {}
    for key, c in CLAIMS.items():
        cid, task = c["claim_id"], _load(f"label_task_{key}.json")
        la, lb = (_labels(s, key).get("photos") or {} for s in "ab")
        n = {"pairs": 0, "both_yes": 0, "both_no": 0, "disagree": 0, "a_only": 0, "b_only": 0, "unsure": 0,
             "a_yes": 0, "b_yes": 0, "water_yes": 0, "water_no": 0}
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
        # Cohen's kappa on the pairs neither marked cannot tell
        m = n["both_yes"] + n["both_no"] + n["disagree"]
        if m:
            pa_ = (n["both_yes"] + n["both_no"]) / m
            ra, rb = (n["both_yes"] + n["a_only"]) / m, (n["both_yes"] + n["b_only"]) / m
            pe = ra * rb + (1 - ra) * (1 - rb)
            n["kappa"] = round((pa_ - pe) / (1 - pe), 3) if pe < 1 else None
        counts[cid] = n
    return {"pairs": pairs, "water": water, "counts": counts}


def _hits(text: str, sts: list[dict]) -> list[str]:
    """The statements a quote prints, at the best fit (pc2_fresh.join_statement's tests, every tie kept)."""
    import difflib

    from app.eval.pc2_fresh import _norm

    t = _norm(text)
    if not t:
        return []
    hits = []
    for x in sts:
        n = _norm(x["text"])
        if len(n) >= 10 and (n in t or (len(t) >= 10 and t in n)) or n == t:
            hits.append((1.0, x["sid"]))
        else:
            r = difflib.SequenceMatcher(None, t, n).ratio()
            if r >= 0.85:
                hits.append((r, x["sid"]))
    if not hits:
        return []
    best = max(h[0] for h in hits)
    return sorted({s for r, s in hits if r >= best})


def photo_map(db, key: str, cid: str) -> dict[str, str]:
    """{app photo document id: labelled photo id} (see RULES["photos"])."""
    from sqlalchemy import select

    from app.models import Document
    from app.services import storage
    from app.vision import imagecheck

    sm = _load("sample.json")
    want = set(sm[key])
    docs = list(db.scalars(select(Document).where(Document.claim_id == cid, Document.kind == "image")))
    if key != "brookings":
        return {d.id: Path(d.filename).stem for d in docs if Path(d.filename).stem in want and d.status != "duplicate"}
    hashes = {pid: imagecheck.phash((OUT / "raw" / key / f"{pid}.jpg").read_bytes()) for pid in want}
    out = {}
    for d in docs:
        if (d.source or {}).get("channel") != "figure":
            continue
        h = imagecheck.phash(storage.abs_path(d.storage_path).read_bytes())
        best = min(hashes.items(), key=lambda kv: imagecheck.hamming(h, kv[1]))
        if imagecheck.hamming(h, best[1]) <= 12:
            out[d.id] = best[0]
    return out


def score_once() -> dict:
    import os

    from sqlalchemy import select

    guard(scoring=True)
    _guard_env()
    os.environ["PHOTO_CONTEXT"] = "on"
    from app.db import SessionLocal
    from app.eval import pc2_prereg as pr
    from app.eval.pc2_dev import wilson_low
    from app.models import AIOutput
    from app.modules.photos import photo_context as pcx

    g = gold()
    st = _load("statements.json")
    rows, water_rows, maps, photos_seen = [], [], {}, {}
    with SessionLocal() as db:
        for key, c in CLAIMS.items():
            cid, sts = c["claim_id"], st[key]
            room_of = {x["sid"]: x["room"] for x in sts}
            pm = photo_map(db, key, cid)
            maps[cid] = {"app_photos": len(pm), "labelled": len(_load("sample.json")[key]),
                         "labelled_not_made": sorted(set(_load("sample.json")[key]) - set(pm.values()))}
            r = pcx.read(db, cid)
            by_key = {x.key: x for x in r.statements}
            res = pcx.build(db, cid)
            for did, ph in (res.get("photos") or {}).items():
                pid = pm.get(did)
                photos_seen.setdefault(cid, {})[pid or did] = len(ph.get("rows") or [])
                for row in ph.get("rows") or []:
                    for qi, q in enumerate(row.get("quotes") or []):
                        s = by_key.get(q.get("key"))
                        text, place = (s.text if s else q.get("text") or ""), (s.place if s else None)
                        hit = _hits(text, sts)
                        if len(hit) > 1 and place:
                            near = [h for h in hit if room_of.get(h) and pcx.same_place(place, room_of[h])]
                            hit = near or hit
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
                                     "lead": qi == 0, "gold": gl, "why": why, "place": place, "text": text[:200]})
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

    def prec(rs):
        k = [x for x in rs if x["gold"] is not None]
        right = sum(1 for x in k if x["gold"])
        return {"rows": len(k), "right": right, "precision": round(right / len(k), 3) if k else None,
                "wilson_low": wilson_low(right, len(k)), "not_scored": len(rs) - len(k)}

    def arm(cids: set[str]) -> dict:
        rs = [x for x in rows if x["claim"] in cids]
        match = prec([x for x in rs if x["label"] == "matches"])
        decide = prec([x for x in rs if x["label"] in ("fits_unconfirmed", "maybe")])
        yes = {k for k, v in g["pairs"].items() if v and k[0] in cids}
        made = {(c, p) for c in cids for p in set(_load("sample.json")[next(k for k, v in CLAIMS.items()
                                                                            if v["claim_id"] == c)])
                if p not in maps[c]["labelled_not_made"]}
        shown = {(x["claim"], x["photo"], s) for x in rs if x["sid"] for s in x["sid"].split("|")}
        cov = round(len(yes & shown) / len(yes), 3) if yes else None
        yes_made = {k for k in yes if (k[0], k[1]) in made}
        cov_made = round(len(yes_made & shown) / len(yes_made), 3) if yes_made else None
        mb, sb = pr.MATCH_BARS, pr.SHOW_BARS
        ok = bool(match["rows"] >= mb["min_rows"] and (match["precision"] or 0) >= mb["precision"]
                  and match["wilson_low"] >= mb["wilson_low"] and (cov or 0) >= sb["coverage"]
                  and (decide["precision"] or 0) >= sb["decide_precision"])
        whys = {}
        for x in rs:
            if x["why"]:
                whys[x["why"]] = whys.get(x["why"], 0) + 1
        return {"pass": ok, "matches": match, "decide": decide, "lead_quotes": prec([x for x in rs if x["lead"]]),
                "all_quotes": prec(rs), "coverage": cov, "coverage_on_photos_the_app_made": cov_made,
                "gold_yes": len(yes), "gold_yes_shown": len(yes & shown), "quotes": len(rs), "not_scored_why": whys,
                "labels_shown": {lb: sum(1 for x in rs if x["label"] == lb) for lb in sorted({x["label"] for x in rs})}}

    ids = {c["claim_id"] for c in CLAIMS.values()}
    and_id = CLAIMS["andersen"]["claim_id"]
    kept = [x for x in water_rows if x["shown"] and x["check"] == "kept" and x["gold"] is not None]
    out = {"A_all": arm(ids), "A_without_andersen": arm(ids - {and_id}),
           "per_claim": {c: arm({c}) for c in sorted(ids)},
           "W": {"boxes": len(water_rows), "kept_scored": len(kept), "kept_right": sum(1 for x in kept if x["gold"]),
                 "real_water_hidden": sum(1 for x in water_rows if not x["shown"] and x["gold"] is True),
                 "rows": water_rows},
           "gold_counts": g["counts"], "photo_maps": maps, "rows_per_photo": photos_seen, "rows": rows}
    (OUT / "results.json").write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    SCORED.write_text(json.dumps({"scored_at": time.strftime("%Y-%m-%d %H:%M:%S %z")}), encoding="utf-8")
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["statements", "bundle", "labeltask", "labelcheck", "freeze", "verify", "file",
                                     "score"])
    a = ap.parse_args(argv)
    getattr(sys.stdout, "reconfigure", lambda **_: None)(encoding="utf-8")
    if a.what == "statements":
        write_statements()
    elif a.what == "bundle":
        for k, fs in bundle().items():
            print(f"{k}: {len(fs)} files ({sum(f.stat().st_size for f in fs) / 1e6:.1f} MB): "
                  + ", ".join(f.name for f in fs[:3]) + (" ..." if len(fs) > 3 else ""))
    elif a.what == "labeltask":
        for k, t in label_task().items():
            print(f"{k}: {len(t['photos'])} photos x {len(t['statements'])} statements = "
                  f"{len(t['photos']) * len(t['statements'])} pairs -> {OUT / f'label_task_{k}.json'}")
    elif a.what == "labelcheck":
        print("; ".join(labels_complete()) or "both labels complete")
        for cid, n in gold()["counts"].items():
            print(cid, n)
    elif a.what == "freeze":
        d = freeze()
        print(f"frozen {d['frozen_at']} -> {FREEZE}; {len(d['code'])} code files, {len(d['data'])} data files, "
              f"models {d['models']}")
    elif a.what == "verify":
        bad = verify()
        print("not frozen yet" if bad is None else "unchanged" if not bad else "; ".join(bad))
    elif a.what == "file":
        print("filed:", file_claims())
    else:
        out = score_once()
        for name in ("A_all", "A_without_andersen"):
            x = out[name]
            print(f"{name}: pass={x['pass']} matches {x['matches']} decide {x['decide']} coverage {x['coverage']} "
                  f"(on photos made {x['coverage_on_photos_the_app_made']}) gold_yes {x['gold_yes']}")
        for cid, x in out["per_claim"].items():
            print(f"  {cid}: matches {x['matches']['right']}/{x['matches']['rows']} decide "
                  f"{x['decide']['right']}/{x['decide']['rows']} coverage {x['coverage']} quotes {x['quotes']} "
                  f"not scored {x['not_scored_why']}")
        print("W:", {k: v for k, v in out["W"].items() if k != "rows"})


if __name__ == "__main__":
    main()
