"""photo-checks-v2's fresh, never-seen set (7 Dec 2026): Wikimedia Commons photos of building interiors and parts,
grouped into synthetic claims with documents, for one score of the photo-vs-documents match (PHOTO_CONTEXT=on) and
the reflection check v2 (PHOTO_WATER_CHECK=on). Pre-registered in app/eval/pc2_prereg.py before any photo was fetched.

The photos come through rooms_fresh's own harvester (licence, size and type rules; files ordered by SHA-1, so a rerun
picks the same ones), pointed at this set's folder and sources, leaving out every photo an earlier set took (title or
Commons SHA-1). Sources lean to what claim files hold: fire and smoke, water and flooding, mould, storm, broken glass,
and rooms with no damage (the context photos every file has).

    python -m app.eval.pc2_fresh fetch      harvest once, then download -> seed/photos_pc2_fresh/
    python -m app.eval.pc2_fresh sheets     contact sheets for the writer's screening (9 photos a sheet, ids printed)
    python -m app.eval.pc2_fresh render     claims_spec.json (the writer's) -> seed/out/pc2_fresh/<claim>/*.pdf
    python -m app.eval.pc2_fresh labeltask  every (photo, statement) pair of each claim for the blind labeller
    python -m app.eval.pc2_fresh score      once, after pc2_prereg freeze (same environment as file)
    python -m app.eval.pc2_fresh file       the claims through the real intake and jobs, in data/eval/pc2_fresh/app.db
                                            (refused unless DATABASE_URL, STORAGE_DIR, STORAGE_BACKEND=local and
                                            DB_MIRROR=off point it there)

The claims are the writer's (a Sonnet helper who looked at the photos): per claim an adjuster report (cause, damage by
room, notes, photo log, photo pages with "Photo N: Room - caption") and an estimate by room, with statements no photo
shows and photos no statement names. Its key (labels_writer.json) says, for every statement, which photos show what it
says. A second helper labels the offered (photo, statement) pairs blind; gold is where the two agree.
"""
from __future__ import annotations

import argparse
import json
import sys
from contextlib import contextmanager
from pathlib import Path

from app.config import settings
from app.eval import rooms_fresh as _rf

ROOT = Path(__file__).resolve().parents[2]  # backend/
SRC = ROOT / "seed" / "photos_pc2_fresh"
OUT = settings.data_dir / "eval" / "pc2_fresh"
SPLIT = "pc2"
# (set, subject, "cat" | "search", category or query, subcategory depth, most kept). Interiors yield better from
# categories than from searches (5 Dec: searches gave mostly exteriors and documents).
SOURCES = [
    ("pc2", "fire", "cat", "Fire damage", 1, 18),
    ("pc2", "fire", "search", 'burned OR burnt OR "fire damaged" interior room OR kitchen OR apartment OR house', 0, 12),
    ("pc2", "smoke", "search", 'soot OR "smoke damage" ceiling OR wall OR interior', 0, 10),
    ("pc2", "water", "cat", "Water damage", 1, 12),
    ("pc2", "water", "search", '"flooded basement" OR "flooded room" OR "flooded house" OR "flood damage" interior', 0, 12),
    ("pc2", "water", "search", '"standing water" OR puddle floor indoor OR interior OR basement', 0, 8),
    ("pc2", "mould", "search", 'mould OR mold wall OR ceiling interior OR bathroom OR damp', 0, 10),
    ("pc2", "storm", "search", '"storm damage" OR "hurricane damage" OR "tornado damage" interior OR ceiling OR roof', 0, 10),
    ("pc2", "glass", "cat", "Broken windows", 1, 10),
    ("pc2", "mixed", "cat", "Abandoned interiors", 1, 12),
    ("pc2", "mixed", "cat", "Damp", 1, 8),
    ("pc2", "shine", "search", '"polished floor" OR "shiny floor" OR "glossy floor" OR "wet floor" interior OR corridor OR hall', 0, 8),
    ("pc2", "context", "cat", "Living rooms", 1, 6),
    ("pc2", "context", "cat", "Kitchens in the United States", 1, 6),
]
_used_rf = _rf.used_before  # read before any patch


def used_before() -> tuple[set[str], set[str]]:
    """Every photo an earlier set took: rooms_fresh's list (Track A's candidates and the fixed lists of
    seed/fetch_photos.py) plus every candidates/sources list under seed/photos_* (the 4 and 5 Dec fresh sets, scope,
    claims, rooms), kept or not."""
    titles, sha1s = _used_rf()
    for f in (ROOT / "seed").glob("photos_*/*.json"):
        if f.parent == SRC or f.name not in ("candidates.json", "sources.json"):
            continue
        try:
            rows = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for r in rows if isinstance(rows, list) else []:
            if isinstance(r, dict):
                if r.get("title"):
                    titles.add(_rf._norm(r["title"]))
                if r.get("sha1"):
                    sha1s.add(r["sha1"])
    return titles, sha1s


@contextmanager
def patched():
    """rooms_fresh's functions pointed at this set's folders, split and sources for the call."""
    saved = _rf.SRC, _rf.OUT, _rf.SPLIT, _rf.SOURCES, _rf.used_before
    _rf.SRC, _rf.OUT, _rf.SPLIT, _rf.SOURCES, _rf.used_before = SRC, OUT, SPLIT, SOURCES, used_before
    try:
        yield _rf
    finally:
        _rf.SRC, _rf.OUT, _rf.SPLIT, _rf.SOURCES, _rf.used_before = saved


def fetch() -> None:
    from app.eval import pc2_prereg

    if not pc2_prereg.PLAN.exists():
        sys.exit("no plan: run python -m app.eval.pc2_prereg plan before any fetch")
    with patched() as rf:
        rf.fetch()


# ---------------------------------------------------------------- the writer's claims
SPEC = OUT / "claims_spec.json"
PDFS = ROOT / "seed" / "out" / "pc2_fresh"
SHEETS = OUT / "sheets"
CLAIM_BASE = 95100  # CLM-95101 ... (no earlier claim uses the range)


def photos_got() -> list[dict]:
    f = SRC / "sources.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else []


def sheets(per: int = 9) -> list[Path]:
    """Contact sheets, 3 x 3 photos at 420 px with each photo's id (its file stem) printed under it."""
    from PIL import Image, ImageDraw, ImageOps

    rows = [r for r in photos_got() if r.get("file") and (SRC / r["file"]).exists()]
    SHEETS.mkdir(parents=True, exist_ok=True)
    out = []
    for k in range(0, len(rows), per):
        sheet = Image.new("RGB", (3 * 430, 3 * 460), "white")
        d = ImageDraw.Draw(sheet)
        for i, r in enumerate(rows[k:k + per]):
            im = ImageOps.exif_transpose(Image.open(SRC / r["file"])).convert("RGB")
            im.thumbnail((420, 420))
            x, y = (i % 3) * 430 + 5, (i // 3) * 460 + 5
            sheet.paste(im, (x, y))
            d.text((x, y + 425), Path(r["file"]).stem, fill=(0, 0, 0))
        p = SHEETS / f"sheet_{k // per + 1:02d}.jpg"
        sheet.save(p, quality=85)
        out.append(p)
    index = {Path(r["file"]).stem: str(SRC / r["file"]) for r in rows}  # the writer opens a photo by its id
    (OUT / "photo_index.json").write_text(json.dumps(index, indent=1), encoding="utf-8")
    return out


def claim_id(n: int) -> str:
    return f"CLM-{CLAIM_BASE + n}"


def printed(n: int, p: dict) -> str:
    """The caption as the photo sheet prints it under Photo n (and in the photo log). Every third photo prints no
    room, as many real photo sheets do, so the room question is tested (set before any label, 7 Dec)."""
    return p["caption"] if n % 3 == 0 else f"{p['room']} - {p['caption']}"


def spec() -> list[dict]:
    claims = json.loads(SPEC.read_text(encoding="utf-8"))["claims"]
    for n, c in enumerate(claims, 1):
        c["claim_id"] = claim_id(n)
    return claims


def photo_path(file: str) -> Path:
    """A photo the writer names by id ("fr_0a1b2c3d4e5f") or by its path under the set folder."""
    for r in photos_got():
        if r.get("file") and (Path(r["file"]).stem == Path(file).stem):
            return SRC / r["file"]
    raise SystemExit(f"no such photo in the set: {file}")


def render(c: dict, out: Path) -> dict[str, Path]:
    """The adjuster report (with its photo log and photo pages) and the estimate of one claim."""
    from PIL import Image as PILImage
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.platypus import Image, PageBreak, Paragraph, Spacer, Table, TableStyle

    from seed import generate_docs as gen
    from seed import generate_rooms as gr

    cid = c["claim_id"]
    d = out / cid
    d.mkdir(parents=True, exist_ok=True)
    files = {"adjuster_report": d / "adjuster_report.pdf", "estimate": d / "estimate.pdf"}
    grid = TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#888888")), ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                       ("VALIGN", (0, 0), (-1, -1), "TOP"), ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e8edf5")),
                       ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold")])
    cell = ParagraphStyle("cell", parent=gen.P, fontSize=8.5, leading=10.5)
    rows = [["Room", "Damage observed", "Extent"]] + [
        [Paragraph(r["room"], cell), Paragraph(x["text"], cell), Paragraph(x.get("extent") or "", cell)]
        for r in c["rooms"] for x in r.get("damage") or []]
    dmg = Table(rows, colWidths=[1.3 * inch, 4.1 * inch, 1.4 * inch], repeatRows=1)
    dmg.setStyle(grid)
    photos = c.get("photos") or []
    log = Table([["Photo", "Description"]] + [[str(n), Paragraph(printed(n, p), cell)]
                                               for n, p in enumerate(photos, 1)],
                colWidths=[0.7 * inch, 6.1 * inch], repeatRows=1)
    log.setStyle(grid)
    s = [
        Paragraph("Lakeshore Field Adjusting - Independent Adjusters", gen.SMALL),
        Paragraph("FIELD ADJUSTER REPORT", gen.H1),
        gen.kv_table([("Claim number", cid), ("Insured", c["insured"]), ("Policy number", c.get("policy") or f"HO3-{cid[-5:]}11"),
                      ("Loss location", c["address"]), ("Date of loss", gen.long_date(c["loss_date"])),
                      ("Type of loss", c["loss_type"].title()), ("Adjuster", "Dana Whitfield, Lakeshore Field Adjusting"),
                      ("Inspection method", "On site")]),
        Paragraph("1. Cause and origin", gen.H2), Paragraph(c["cause"], gen.P),
        Paragraph("2. Damage by room", gen.H2), dmg,
        Paragraph("3. Notes", gen.H2),
    ] + [Paragraph(n["text"], gen.P) for n in c.get("notes") or []] + [
        Paragraph("4. Assumptions and limitations", gen.H2),
        Paragraph("Findings are based on visible conditions on the inspection date. Concealed areas were not opened. "
                  "Coverage determinations are reserved to the carrier.", gen.P),
    ]
    if photos:
        s += [Paragraph("5. Photo log", gen.H2), log, PageBreak()]
        centred = ParagraphStyle("caption", parent=gen.P, alignment=TA_CENTER)
        for n, p in enumerate(photos, 1):
            img = photo_path(p["file"])
            with PILImage.open(img) as im:
                w, h = im.size
            k = min(4.6 * inch / w, 3.3 * inch / h)
            s += [Image(str(img), width=w * k, height=h * k), Spacer(1, 4),
                  Paragraph(f"Photo {n}: {printed(n, p)}", centred), Spacer(1, 22)]
            if n % 2 == 0 and n < len(photos):
                s.append(PageBreak())
    gen.build(files["adjuster_report"], s, f"Field Adjuster Report - {cid}")
    rooms = [(r["room"], gr._dims(*(r.get("size") or [12, 10])),
              [(x["desc"], f"{float(x['qty']):.2f}", x["unit"], f"{float(x['price']):.2f}", 1, 0, 10, "", False)
               for x in r.get("lines") or []]) for r in c["rooms"] if r.get("lines")]
    head = {"vendor": "Northgate Restoration Inc.", "est_id": f"NGR-{cid[-5:]}", "dated": "11/20/2026",
            "estimate_date": "2026-11-20",
            "address": "2210 Harbor Road, Racine, WI 53403    (262) 555-0148    License 207-118842",
            "fields": [("Insured:", c["insured"]), ("Property:", c["address"]), ("Claim Number:", cid),
                       ("Date of Loss:", gen.us_date(c["loss_date"])), ("Estimate:", f"NGR-{cid[-5:]}"),
                       ("Price List:", "WIRA8X_NOV26"), ("Date Est. Completed:", "11/20/2026")]}
    gen.xact_estimate(files["estimate"], "rr", rooms, head)
    return files


def render_all() -> list[Path]:
    out = []
    for c in spec():
        out += list(render(c, PDFS).values())
    return out


def _guard_env() -> Path:
    """The filing writes only under data/eval/pc2_fresh: its own database and store, no mirror, local files."""
    import os

    db = settings.db_url
    store = os.environ.get("STORAGE_DIR", "")
    want = (OUT / "app.db").resolve()
    ok = (db.startswith("sqlite:///") and Path(db.split("sqlite:///", 1)[1]).resolve() == want
          and store and Path(store).resolve() == (OUT / "storage").resolve()
          and settings.storage_backend == "local" and os.environ.get("DB_MIRROR", "").lower() == "off")
    if not ok:
        raise SystemExit("refused: set DATABASE_URL=sqlite:///<backend>/data/eval/pc2_fresh/app.db, "
                         "STORAGE_DIR=<backend>/data/eval/pc2_fresh/storage, STORAGE_BACKEND=local, DB_MIRROR=off")
    return want


def file_claims() -> list[str]:
    """Every claim of the spec through the real intake: the two PDFs registered as an upload registers them, then the
    job runner (pages, figures cut into photos, typing, extraction, photo readings, rooms, claim checks, photo context)
    until no job is left, then photo-context-v2's room question for each photo no document gives a room (what a page
    view would queue). Runs with the switches under test on: PHOTO_CONTEXT=on, PHOTO_WATER_CHECK=on. Users get a random
    password: nobody signs in here."""
    import secrets
    import time
    from datetime import date
    from decimal import Decimal

    from sqlalchemy import func, select

    _guard_env()
    import os

    if not settings.photo_water_check or os.environ.get("PHOTO_CONTEXT", "").lower() != "on":
        raise SystemExit("refused: set PHOTO_CONTEXT=on and PHOTO_WATER_CHECK=on (the switches under test)")
    from app import models  # noqa: F401
    from app.db import SessionLocal, init_db
    from app.models import Claim, Job, User
    from app.services import audit, intake, workflow
    from app.services.auth import hash_password
    from seed.seed import USERS

    init_db()  # as a server's start-up: tables, columns, audit triggers, the v2.1 migration
    done = []
    with SessionLocal() as db:
        pw = hash_password(secrets.token_hex(16))
        for uid, un, name, role, title, lim in USERS:
            if db.get(User, uid) is None:
                db.add(User(id=uid, username=un, name=name, role=role, title=title, password_hash=pw,
                            authority_limit=Decimal(lim) if lim else None))
        db.flush()
        handler = db.get(User, "U-HANDLER")
        for c in spec():
            cid = c["claim_id"]
            if db.get(Claim, cid) is not None:
                continue
            files = render(c, PDFS)
            claim = Claim(id=cid, policy_number=f"HO3-{cid[-5:]}11", carrier="Lakeshore Mutual Insurance Co.",
                          insured_name=c["insured"], property_address=c["address"],
                          property_type="Residential - single family", loss_date=date.fromisoformat(c["loss_date"]),
                          reported_date=date.fromisoformat(c["loss_date"]), loss_type=c["loss_type"],
                          cause_of_loss=c["cause"][:300], description=c["cause"][:1000],
                          reported_amount=Decimal(str(c.get("amount") or "15000.00")), status="intake_processing",
                          priority="normal", assigned_to="U-EXAMINER", created_by="U-HANDLER")
            db.add(claim)
            workflow.ensure_stages(db, claim)
            audit.record(db, "claim.created", user=handler, claim_id=cid, entity="claim", entity_id=cid,
                         actor="app.eval.pc2_fresh")
            for path in files.values():
                intake.register(db, claim, path.name, path.read_bytes(), user=handler)
            workflow.refresh(db, cid)
            done.append(cid)
        db.commit()

    from app.services import pipeline  # noqa: F401  (registers the job handlers)
    from app.services.jobs import runner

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
        for c in spec():
            cid = c["claim_id"]
            todo = cc.missing(pcx.wanted_checks(db, cid), cc.stored(db, cid))
            n = cc.answer(db, cid, todo) if todo else 0
            db.commit()
            print(f"room question {cid}: {len(todo)} photos, {n} model calls", flush=True)
    return done


def statements_of(c: dict) -> list[dict]:
    """Every statement of a claim as the documents print it, with the id its key and labels use."""
    out = []
    for r in c["rooms"]:
        for x in r.get("damage") or []:
            out.append({"sid": x["id"], "text": x["text"], "room": r["room"], "kind": "report",
                        "from": f"adjuster report, damage-by-room table (room printed with it: {r['room']})"})
        for x in r.get("lines") or []:
            out.append({"sid": x["id"], "text": x["desc"], "room": r["room"], "kind": "estimate_line",
                        "from": f"estimate line (room printed with it: {r['room']})"})
    for x in c.get("notes") or []:
        out.append({"sid": x["id"], "text": x["text"], "room": None, "kind": "report", "from": "adjuster report note"})
    for n, p in enumerate(c.get("photos") or [], 1):
        out.append({"sid": p["id"], "text": printed(n, p), "room": p["room"] if n % 3 else None, "kind": "caption",
                    "from": f"photo log line and caption under Photo {n}"})
    return out


def label_task() -> list[dict]:
    """The blind labeller's task: every photo of every claim (a 1024 px copy, nothing drawn on it), the caption printed
    under it, and every statement of its claim. Written before any model reads the fresh claims."""
    from PIL import Image, ImageOps

    task = []
    raw = OUT / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    key = json.loads((OUT / "labels_writer.json").read_text(encoding="utf-8"))
    for c in spec():
        sts = statements_of(c)
        scope = (key.get(c["key"]) or {}).get("scope") or {}  # which item to size on which photo, never its share
        for n, p in enumerate(c.get("photos") or [], 1):
            dst = raw / f"{c['claim_id']}_{p['id']}.jpg"
            if not dst.exists():
                im = ImageOps.exif_transpose(Image.open(photo_path(p["file"]))).convert("RGB")
                im.thumbnail((1024, 1024))
                im.save(dst, quality=88)
            task.append({"photo": f"{c['claim_id']}:{p['id']}", "image": str(dst),
                         "room": p["room"], "printed_under_it": f"Photo {n}: {printed(n, p)}",
                         "statements": [{"id": f"{c['claim_id']}:{p['id']}:{x['sid']}", "text": x["text"],
                                         "from": x["from"]} for x in sts],
                         "items": [{"id": f"{c['claim_id']}:{e}", "item": t["item"]} for e, t in scope.items()
                                   if t.get("photo") == p["id"]]})
    (OUT / "label_task.json").write_text(json.dumps(task, indent=1, ensure_ascii=False), encoding="utf-8")
    return task


# ---------------------------------------------------------------- scoring (once, after the freeze)
def _norm(t: str) -> str:
    import re

    return " ".join(re.sub(r"[^a-z0-9]+", " ", (t or "").lower()).split())


def join_statement(text: str, sts: list[dict]) -> str | None:
    """The spec statement a read statement prints (its words contain the spec's, or the other way round, or they are
    nearly the same); None when none or more than one fits (a merged row is left out and counted)."""
    import difflib

    t = _norm(text)
    if not t:
        return None
    hits = []
    for x in sts:
        n = _norm(x["text"])
        if len(n) >= 10 and (n in t or (len(t) >= 10 and t in n)):
            hits.append((1.0, x["sid"]))
        else:
            r = difflib.SequenceMatcher(None, t, n).ratio()
            if r >= 0.85:
                hits.append((r, x["sid"]))
    if not hits:
        return None
    hits.sort(reverse=True)
    if len(hits) > 1 and hits[1][0] >= hits[0][0] and hits[1][1] != hits[0][1]:
        return None
    return hits[0][1]


def twins(text: str, sts: list[dict]) -> list[str]:
    """The spec statements printed word for word as `text` ("Paint the walls - two coats" in two rooms). Settled before
    the freeze (7 Dec): such a quote is scored when every twin has the same gold for the photo, else left out."""
    t = _norm(text)
    return [x["sid"] for x in sts if t and _norm(x["text"]) == t]


def gold() -> dict:
    """{(claim_id, photo id, sid): True | False} where the writer's key and the blind labels agree (no cannot-tell),
    and the water and whole-item golds the same way."""
    key = json.loads((OUT / "labels_writer.json").read_text(encoding="utf-8"))
    blind = json.loads((OUT / "labels_blind.json").read_text(encoding="utf-8"))
    pairs, water, items, n = {}, {}, {}, {"pairs": 0, "pairs_disagree": 0, "pairs_unsure": 0}
    for c in spec():
        k = key.get(c["key"]) or {}
        shows, unsure = k.get("shows") or {}, k.get("unsure") or {}
        for p in c.get("photos") or []:
            for x in statements_of(c):
                n["pairs"] += 1
                b = ((blind.get("pairs") or {}).get(f"{c['claim_id']}:{p['id']}:{x['sid']}") or {}).get("label")
                if p["id"] in (unsure.get(x["sid"]) or []) or b in (None, "cannot_tell"):
                    n["pairs_unsure"] += 1
                    continue
                w = p["id"] in (shows.get(x["sid"]) or [])
                if w != (b == "yes"):
                    n["pairs_disagree"] += 1
                    continue
                pairs[(c["claim_id"], p["id"], x["sid"])] = w
            wb = (blind.get("water") or {}).get(f"{c['claim_id']}:{p['id']}")
            ww = (k.get("water") or {}).get(p["id"])
            if ww == wb and ww in ("yes", "no"):
                water[(c["claim_id"], p["id"])] = ww == "yes"
        for e, t in (k.get("scope") or {}).items():
            ib = (blind.get("items") or {}).get(f"{c['claim_id']}:{e}")
            if t.get("share") == ib and ib in ("small", "large", "between"):
                items[(c["claim_id"], e)] = {"photo": t["photo"], "item": t["item"], "share": ib}
    return {"pairs": pairs, "water": water, "items": items, "counts": n}


def photo_map(db, cid: str, c: dict) -> dict[str, str]:
    """{photo document id: spec photo id}, by the nearest perceptual hash of the photo cut from the report's page."""
    from sqlalchemy import select

    from app.models import Document
    from app.services import storage
    from app.vision import imagecheck

    want = {p["id"]: imagecheck.phash(photo_path(p["file"]).read_bytes()) for p in c.get("photos") or []}
    out = {}
    for d in db.scalars(select(Document).where(Document.claim_id == cid, Document.kind == "image")):
        h = imagecheck.phash(storage.abs_path(d.storage_path).read_bytes())
        best = min(want.items(), key=lambda kv: imagecheck.hamming(h, kv[1]), default=None)
        if best and imagecheck.hamming(h, best[1]) <= 12:
            out[d.id] = best[0]
    return out


def score_items(items: dict, obs: dict) -> dict:
    """C (reported only, pc2_prereg.ITEM_BARS): the whole-item check v2 (scope_v2: SAM 3 share, thresholds fitted on
    dev) on each gold whole-item test whose item the check covers; a "small" or "large" call against gold."""
    import re

    from app.eval import pc2_prereg as pr
    from app.eval import scope as s1
    from app.eval import scope_v2 as sv
    from app.eval.pc2_dev import wilson_low

    params = json.loads((sv.OUT / "fit.json").read_text(encoding="utf-8")).get("params")
    by_claim = {c["claim_id"]: c for c in spec()}
    rows = []
    for (cid, e), t in sorted(items.items()):
        comp = next((c for c, ws in sv.ITEM_WORDS.items()
                     if any(re.search(rf"\b{re.escape(w)}", t["item"].lower()) for w, _ in ws)), None)
        row = {"claim": cid, "test": e, "photo": t["photo"], "item": t["item"], "component": comp, "gold": t["share"],
               "call": None}
        if comp is None or params is None:
            rows.append({**row, "why": "not an item the check covers" if comp is None else "no dev setting passed"})
            continue
        phrase = sv.item_phrase(comp, t["item"])
        photo = next(x for x in by_claim[cid]["photos"] if x["id"] == t["photo"])
        rec = sv.segment(photo_path(photo["file"]).read_bytes(), [phrase] + sv.DAMAGE_PHRASES)
        kept, _ = s1.boxes(obs.get((cid, t["photo"])))
        m = sv.item_reading(rec, phrase, comp, kept)
        rows.append({**row, "phrase": phrase, "call": sv.call(m, params),
                     "measure": {k: v for k, v in (m or {}).items() if k != "per"}})
    calls = [r for r in rows if r["call"] in ("small", "large")]
    right = sum(1 for r in calls if r["call"] == r["gold"])
    prec = round(right / len(calls), 3) if calls else None
    b = pr.ITEM_BARS
    return {"decides": b["decides"], "params": params, "in_scope": sum(1 for r in rows if r["component"]),
            "calls": len(calls), "right": right, "precision": prec, "wilson_low": wilson_low(right, len(calls)),
            "meets_bars": bool(len(calls) >= b["min_calls"] and (prec or 0) >= b["precision"]), "rows": rows}


def score_once() -> dict:
    """A: every quote on a photo row against gold; W: the standing-water boxes against the water gold; C (reported
    only): the whole-item check v2 on the item tests it covers. Refused unless frozen, unchanged since, and never
    scored."""
    import os

    from sqlalchemy import select

    from app.eval import pc2_prereg as pr
    from app.models import AIOutput
    from app.modules.photos import photo_context as pcx

    pr.guard()
    _guard_env()
    os.environ["PHOTO_CONTEXT"] = "on"
    from app.db import SessionLocal

    g = gold()
    rows_out, unjoined, water_rows, obs = [], 0, [], {}
    with SessionLocal() as db:
        for c in spec():
            cid = c["claim_id"]
            sts = statements_of(c)
            pm = photo_map(db, cid, c)
            r = pcx.read(db, cid)
            by_key = {x.key: x for x in r.statements}
            res = pcx.build(db, cid)
            for did, ph in (res.get("photos") or {}).items():
                pid = pm.get(did)
                for row in ph["rows"]:
                    for qi, q in enumerate(row["quotes"]):
                        st = by_key.get(q["key"])
                        sid = join_statement(st.text if st else q["text"], sts)
                        gl = g["pairs"].get((cid, pid, sid)) if pid and sid else None
                        if sid is None and pid:
                            tw = twins(st.text if st else q["text"], sts)
                            gs = {g["pairs"].get((cid, pid, x)) for x in tw}
                            if len(tw) > 1 and len(gs) == 1 and None not in gs:
                                sid, gl = "|".join(tw), gs.pop()
                        if sid is None:
                            unjoined += 1
                        rows_out.append({"claim": cid, "photo": pid, "sid": sid, "label": row["label"],
                                         "lead": qi == 0, "gold": gl, "text": (st.text if st else q["text"])[:160]})
            for o in db.scalars(select(AIOutput).where(AIOutput.claim_id == cid,
                                                       AIOutput.output_type == "image_observation",
                                                       AIOutput.review_status != "superseded")):
                pid = pm.get(o.document_id)
                if pid:
                    obs[(cid, pid)] = o.content or {}
                gw = g["water"].get((cid, pid)) if pid else None
                for b in (o.content or {}).get("observations") or []:
                    if b.get("damage_type") == "standing_water":
                        water_rows.append({"claim": cid, "photo": pid, "check": b.get("check"),
                                           "by": b.get("checked_by"), "gold": gw, "shown": True})
                for b in (o.content or {}).get("withheld") or []:
                    if b.get("damage_type") == "standing_water":
                        water_rows.append({"claim": cid, "photo": pid, "check": "dropped", "by": b.get("reason"),
                                           "gold": gw, "shown": False})
    from app.eval.pc2_dev import wilson_low

    def prec(rs):
        k = [x for x in rs if x["gold"] is not None]
        right = sum(1 for x in k if x["gold"])
        return {"rows": len(k), "right": right, "precision": round(right / len(k), 3) if k else None,
                "wilson_low": wilson_low(right, len(k)), "not_in_gold": len(rs) - len(k)}

    match = prec([x for x in rows_out if x["label"] == "matches"])
    decide = prec([x for x in rows_out if x["label"] in ("fits_unconfirmed", "maybe")])
    yes = {k for k, v in g["pairs"].items() if v}
    shown = {(x["claim"], x["photo"], s) for x in rows_out for s in str(x["sid"]).split("|")}
    coverage = round(len(yes & shown) / len(yes), 3) if yes else None
    mb, sb, wb = pr.MATCH_BARS, pr.SHOW_BARS, pr.WATER_BARS
    a_pass = bool(match["rows"] >= mb["min_rows"] and (match["precision"] or 0) >= mb["precision"]
                  and match["wilson_low"] >= mb["wilson_low"] and (coverage or 0) >= sb["coverage"]
                  and (decide["precision"] or 0) >= sb["decide_precision"])
    kept = [x for x in water_rows if x["shown"] and x["check"] == "kept" and x["gold"] is not None]
    hidden = [x for x in water_rows if not x["shown"] and x["gold"] is True and "reflect" in str(x["by"]).lower()]  # WATER_REASON
    w = {"kept": len(kept), "kept_right": sum(1 for x in kept if x["gold"]),
         "kept_precision": round(sum(1 for x in kept if x["gold"]) / len(kept), 3) if kept else None,
         "real_water_hidden_by_check": len(hidden),
         "unsure_by_check": sum(1 for x in water_rows if x["shown"] and x["by"] == "water_check"),
         "rows": water_rows}
    w_pass = bool(w["real_water_hidden_by_check"] <= wb["real_water_hidden_max"]
                  and (w["kept"] < wb["kept_min"] or (w["kept_precision"] or 0) >= wb["kept_precision"]))
    out = {"A": {"pass": a_pass, "matches": match, "decide": decide, "coverage": coverage,
                 "gold_yes": len(yes), "unjoined_quotes": unjoined},
           "W": {"pass": w_pass, **{k: v for k, v in w.items() if k != "rows"}},
           "C": score_items(g["items"], obs),
           "gold_counts": g["counts"], "rows": rows_out, "water_rows": water_rows}
    (OUT / "results.json").write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    pr.mark_scored()
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["fetch", "sheets", "render", "labeltask", "file", "score"])
    a = ap.parse_args(argv)
    getattr(sys.stdout, "reconfigure", lambda **_: None)(encoding="utf-8")
    if a.what == "fetch":
        fetch()
    elif a.what == "sheets":
        print(f"{len(sheets())} sheets -> {SHEETS}")
    elif a.what == "render":
        print("\n".join(str(p) for p in render_all()))
    elif a.what == "labeltask":
        t = label_task()
        print(f"{len(t)} photos, {sum(len(x['statements']) for x in t)} pairs, "
              f"{sum(len(x['items']) for x in t)} items -> {OUT / 'label_task.json'}")
    elif a.what == "file":
        print("filed:", ", ".join(file_claims()) or "nothing new")
    elif a.what == "score":
        r = score_once()
        print(json.dumps({k: r[k] for k in ("A", "W", "gold_counts")}, indent=1))


if __name__ == "__main__":
    main()
