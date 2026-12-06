"""Create New Claim fills itself from the documents dropped on it, before any claim exists (prefill-v1, 30 Nov 2026).

Reading (CPU only, no model):
- The dropped files are staged under STORAGE_DIR/staging/<token>/. Staging creates no claim, document, job or audit
  row: nothing exists until the person presses Create Claim (or Save as Draft).
- A PDF is read as ingest reads it (vision/document.load_pdf: the text layer, RapidOCR for a scanned page), on its
  first READ_PAGES pages plus up to EXTRA_PAGES later pages that read as a loss notice (an FNOL inside a packet). The
  per-page reading is page-local, so the line ids ("p1:L12") are the ones ingest gives the filed document later and
  the stored source refs stay valid. An image is OCR'd as ingest does; an email is read through its reading copy.
  Word files and spreadsheets are read after the claim is created.
- The type is guessed by rules: classify's title and page-share priors with the FNOL scorer (no model call).
- Fields are read by the rules reader (vision/kv.py: "label: value" pairs copied from the printed line, with line ids
  and boxes). A type supplies only the fields it is a source for (SUPPLIES): contacts, the reported amount and the
  reported date come from a loss notice only. The description is copied from the lines after its label, the property
  type from an occupancy label, and the carrier, when no label names it, from the loss notice's letterhead.

Merging (merge()): per form field, the values every file gives are grouped by meaning (kv's comparison: "123 Lakeview
Ave" agrees with "123 Lakeview Ave, Chicago, IL 60614"). The group holding the most trusted source wins (TRUST: the
loss notice, then the policy for policy facts, the adjuster report, the estimate, anything else). A value is marked
for a person ("check") when the files print different values (the others are offered as alternatives), when only OCR
read it, when the same file prints another value under the same label, when it was inferred (a loss type from the
cause of loss, a property type from the occupancy, the carrier from the letterhead), or when it breaks a date rule.
This follows the three-tier pattern of document-extraction review (accept, pre-filled for confirmation, manual entry).

Scans (prefill job, gpu lane): when PREFILL_SCAN is on, a file with OCR pages gets one `prefill` job that asks the
extraction model (PREFILL_MODEL, qwen3.5:9b) to read its fields from the page images, grounded against the OCR lines
(extract.run_model + ground). It runs in the app's single gpu lane, after the GPU guard and gpu_lock.wait_turn, like
every model job. Agreement with OCR clears the OCR mark; a different reading becomes an alternative; a field only
the model found is filled and marked. Create Claim never waits for it.

Form pages (prefill-v1.1, 5 Dec 2026; with FORM_CHECK on). The rules reader joins a printed row across box edges, so
on CLM-90010's ACORD 1 notice it filled Property Address with "POLICE OR FIRE DEPARTMENT CONTACTED" (the next box's
title, p1:L44 "LOCATION OF LOSS | POLICE OR FIRE DEPARTMENT CONTACTED"), the carrier with "NAIC CODE", the insured with
"INSURED'S MAILING ADDRESS", the contact with "NAME:" and the contact phone with the agency's phone. On a text-layer
form page (vision/form.py, form-v1's box model) a reading is not taken when the pieces of its line that hold it are a
label of the form (a box's title, a "Label:", a field label, a heading) or a checkbox option (only a ticked option
answers the loss type), or when form-v1's box check rules its box out (another party's box: AGENCY, REPORTED TO; a
box for something else: MAILING ADDRESS). The next reading under the field's labels is used, else the field is left
for the person. A loss address printed over a box's rows and its continuation boxes (STREET, then CITY, STATE, ZIP)
is read whole; when no reading is left, the loss address is read from the form's own LOCATION OF LOSS box. Pages that
are not forms read as before.

Create Claim (file_claim): the staged files are filed as the claim's documents (intake.register, as an upload), and
every value the reader produced is stored as an ai_output (output_type "intake_prefill") with its source refs and the
reader's metadata. What the person did with it sets its review status: kept in the form = accepted; changed, cleared or
replaced by an alternative = a Correction row plus an audit row (the machine value stays as read).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import secrets
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

from app.config import settings
from app.vision import fnol as vfnol
from app.vision import form as vform
from app.vision import grounding as g
from app.vision import kv as kvmod
from app.vision import labels as lab
from app.vision.document import DocContent, Line
from app.vision.document import Page as VPage
from app.services.jobs import handler
from app.vision.schemas import TYPE_LABELS

log = logging.getLogger("prefill")

VERSION = "prefill-v1.2"  # 6 Dec: incident reports and estimate headers typed by rules; their fields; a street's city line
# (prefill-v1.1, 5 Dec: form pages read box by box with FORM_CHECK)
READ_PAGES = 6  # a PDF's first pages: where a notice, a declarations page or an estimate's header prints the claim
EXTRA_PAGES = 4  # later pages that read as a loss notice (an FNOL inside a packet), read as well
SCAN_LIMIT = 400  # pages whose text is looked at for those (text only, no rendering)
TTL_H = 24  # a staging folder nobody created a claim from is removed after this long
MAX_FILES = 40
TOKEN_RX = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
SCAN_ON: bool | None = None  # a test may force it; None: PREFILL_SCAN, read at call time (modules-v1: Admin > Modules)


def scan_on() -> bool:
    if SCAN_ON is not None:
        return SCAN_ON
    return os.environ.get("PREFILL_SCAN", "on").strip().lower() in ("on", "1", "true", "yes")


SCAN_MODEL = os.environ.get("PREFILL_MODEL", "").strip() or "qwen3.5:9b"
STAGE_PREFIX = "STAGE-"  # a prefill job's claim_id: no claim has it, so no claim screen counts the job

LOSS_TYPES = ["Water Damage", "Fire", "Wind / Hail", "Theft / Vandalism", "Mold", "Other"]
PROPERTY_TYPES = ["Commercial", "Residential", "Mixed use", "Industrial"]

# form field -> reader field
FORM = {"policy_number": "policy_number", "insured_name": "insured_name", "property_address": "property_address",
        "loss_date": "date_of_loss", "loss_type": "loss_type", "cause_of_loss": "cause_of_loss",
        "reported_date": "date_reported", "reported_amount": "reported_amount", "carrier": "carrier",
        "contact_name": "contact_name", "contact_phone": "contact_phone", "contact_email": "contact_email",
        "description": "loss_description", "property_type": "property_type", "id": "claim_number"}
READER = {v: k for k, v in FORM.items()}
LABEL = {"policy_number": "Policy Number", "insured_name": "Insured Name", "property_address": "Property Address",
         "loss_date": "Date of Loss", "loss_type": "Loss Type", "cause_of_loss": "Cause of Loss",
         "reported_date": "Reported Date", "reported_amount": "Reported Amount", "carrier": "Carrier",
         "contact_name": "Contact Name", "contact_phone": "Contact Phone", "contact_email": "Contact Email",
         "description": "Description", "property_type": "Property Type", "id": "Claim Number"}

_ANY = ("claim_number", "policy_number", "insured_name", "property_address", "date_of_loss")
_NOTICE = ("claim_number", "policy_number", "carrier", "insured_name", "property_address", "date_of_loss",
           "date_reported", "loss_type", "cause_of_loss", "reported_amount", "contact_name", "contact_phone",
           "contact_email", "loss_description", "property_type")
SUPPLIES: dict[str, tuple[str, ...]] = {
    "fnol": _NOTICE,
    "adjuster_report": (*_ANY, "carrier", "loss_type", "cause_of_loss", "property_type"),
    "policy": ("policy_number", "insured_name", "carrier", "property_type"),
    "estimate": (*_ANY, "carrier", "loss_type"),
    # prefill-v1.2: a site's incident report (a mall's security system, a property manager's log) is no loss notice,
    # but it is where the loss is first written down: its category, when it happened and its narrative
    "incident_report": (*_ANY, "loss_type", "loss_description"),
    "photo": (),
}
TYPE_EXTRA = {"incident_report": "Incident report"}  # a type only the intake reader gives (the filed file is classified)
KV_FIELDS = ("claim_number", "policy_number", "carrier", "insured_name", "property_address", "date_of_loss",
             "date_reported", "loss_type", "cause_of_loss", "reported_amount", "contact_name", "contact_phone",
             "contact_email")


def supplies(doc_type: str | None) -> tuple[str, ...]:
    return SUPPLIES.get(doc_type or "", _ANY)


def trust(doc_type: str | None, field: str) -> int:
    """Lower is more trusted. The loss notice first; the policy is the source of the policy's own facts."""
    if doc_type == "fnol":
        return 0
    if doc_type == "policy" and field in ("policy_number", "insured_name", "carrier"):
        return 1
    return {"adjuster_report": 2, "incident_report": 2, "policy": 3, "estimate": 4}.get(doc_type or "", 5)


def type_label(doc_type: str) -> str:
    return TYPE_LABELS.get(doc_type) or TYPE_EXTRA.get(doc_type, doc_type)


# prefill-v1.2: two layouts the type rules leave as "other", told apart by the labels page 1-2 print
INCIDENT_TITLE = re.compile(r"\bincident\b", re.I)
INCIDENT_LABELS = {"incident number", "incident category", "incident type", "incident status", "incident severity",
                   "narrative", "time of occurrence", "date of occurrence", "incident date", "incident location"}
ESTIMATE_LABELS = {"estimator", "date entered", "date inspected", "date received", "date est completed", "estimate",
                   "type of estimate", "type of loss", "date of loss"}


def _label_heads(content: DocContent, pages: int = 2) -> set[str]:
    """The labels printed on a file's first pages: each cell's text before its colon (or the whole cell), normalised."""
    heads: set[str] = set()
    for p in content.pages[:pages]:
        if not p.lines:
            continue
        for cs in kvmod.page_cells(content, p):
            for c in cs:
                n = lab.norm_label(c.text.split(":", 1)[0])
                if n and len(n.split()) <= 5:
                    heads.add(n)
    return heads


def _layout_type(content: DocContent) -> str | None:
    """An incident report: an "Incident" title in page 1's first lines and at least three incident labels ("Incident
    Number", "Incident category", "Narrative", "Time of Occurrence"). An estimate's header block (Xactimate and the
    like): "Price List" with at least two more estimate labels ("Estimator", "Date Entered", "Type of Loss")."""
    if not content.pages or not content.pages[0].lines:
        return None
    heads = _label_heads(content)
    first = content.pages[0].lines[:3]
    if any(INCIDENT_TITLE.search(ln.text) and len(ln.text.split()) <= 6 for ln in first) \
            and len(heads & INCIDENT_LABELS) >= 3:
        return "incident_report"
    if "price list" in heads and len(heads & ESTIMATE_LABELS) >= 2:
        return "estimate"
    return None


def rules_type(content: DocContent, email: bool = False) -> tuple[str, str | None]:
    """(the type the rules give a file, the FNOL scorer's level). No model: classify's title and page-share priors
    with the FNOL scorer; what they leave as "other" may still be an incident report or an estimate (prefill-v1.2)."""
    from app.vision.tasks import classify as C

    counts = C.family_counts(content)
    fn = vfnol.score(content, email=email)
    dt = C.fnol_prior(C.keyword_prior(content, counts), fn) or "other"
    if dt == "other":
        dt = _layout_type(content) or dt
    return dt, fn.level


# ---------------------------------------------------------------- staging store
_locks: dict[str, threading.Lock] = {}
_locks_guard = threading.Lock()
_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="prefill")  # one read at a time: CPU and OCR are shared
SYNC = False  # tests: read in the calling thread


def root() -> Path:
    return settings.storage_dir / "staging"


def folder(token: str) -> Path:
    if not TOKEN_RX.match(token or ""):
        raise KeyError("bad token")
    return root() / token


def _lock(token: str) -> threading.Lock:
    with _locks_guard:
        return _locks.setdefault(token, threading.Lock())


def load(token: str) -> dict | None:
    try:
        p = folder(token) / "session.json"
    except KeyError:
        return None
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _save(s: dict) -> None:
    s["updated_at"] = datetime.now().isoformat(timespec="seconds")
    f = folder(s["token"])
    f.mkdir(parents=True, exist_ok=True)
    tmp = f / "session.json.tmp"
    tmp.write_text(json.dumps(s, default=str), encoding="utf-8")
    os.replace(tmp, f / "session.json")


def update(token: str, fn) -> dict | None:
    """Read-modify-write of a session under its lock. `fn(session)` changes it in place."""
    with _lock(token):
        s = load(token)
        if s is None:
            return None
        fn(s)
        _save(s)
        return s


def sweep(max_age_h: float = TTL_H) -> int:
    """Remove staging folders nobody created a claim from within `max_age_h` hours."""
    n = 0
    base = root()
    if not base.exists():
        return 0
    cutoff = time.time() - max_age_h * 3600
    for d in base.iterdir():
        try:
            if d.is_dir() and (d / "session.json").exists() and (d / "session.json").stat().st_mtime < cutoff:
                shutil.rmtree(d, ignore_errors=True)
                n += 1
            elif d.is_dir() and not (d / "session.json").exists() and d.stat().st_mtime < cutoff:
                shutil.rmtree(d, ignore_errors=True)
                n += 1
        except OSError:
            continue
    return n


def drop(token: str) -> None:
    try:
        f = folder(token)
    except KeyError:
        return
    with _lock(token):  # a scan job finishing now cannot write the folder back
        shutil.rmtree(f, ignore_errors=True)
    with _locks_guard:
        _locks.pop(token, None)


def _safe_name(name: str) -> str:
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(name or "upload").name)[-80:]
    return stem or "upload"


def create(user_id: str, files: list[tuple[str, bytes, tuple[str, str]]]) -> dict:
    """A new staging session holding `files` [(name, bytes, (mime, kind))]; their reading starts at once."""
    try:
        sweep()
    except Exception:  # noqa: BLE001  (housekeeping never blocks a read)
        log.exception("staging sweep failed")
    token = secrets.token_urlsafe(18)
    s = {"token": token, "user_id": user_id, "version": VERSION, "created_at": datetime.now().isoformat(timespec="seconds"),
         "files": [], "reads": {}, "scan": {"status": "off"}}
    with _lock(token):
        _save(s)
    return add(token, files)


def add(token: str, files: list[tuple[str, bytes, tuple[str, str]]]) -> dict:
    keys: list[str] = []

    def put(s: dict) -> None:
        if len(s["files"]) + len(files) > MAX_FILES:
            raise ValueError(f"At most {MAX_FILES} files can be read before the claim is created")
        n = len(s["files"])
        for i, (name, data, (mime, kind)) in enumerate(files, start=n + 1):
            key = f"f{i}"
            rel = f"files/{key}__{_safe_name(name)}"
            p = folder(token) / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(data)
            s["files"].append({"key": key, "name": (name or "upload")[:250], "size": len(data), "mime": mime, "kind": kind,
                               "sha256": hashlib.sha256(data).hexdigest(), "path": rel, "status": "queued", "detail": None})
            keys.append(key)

    s = update(token, put)
    if s is None:
        raise KeyError("expired")
    for k in keys:
        if SYNC:
            read_one(token, k)
        else:
            _pool.submit(_safe_read, token, k)
    return load(token) or s


def remove_file(token: str, key: str) -> dict | None:
    def rm(s: dict) -> None:
        for f in s["files"]:
            if f["key"] == key and f["status"] != "removed":
                try:
                    (folder(token) / f["path"]).unlink(missing_ok=True)
                except OSError:
                    pass
                f["status"], f["detail"] = "removed", None
                s["reads"].pop(key, None)
                (s.get("scan") or {}).get("fields", {}).pop(key, None)
    return update(token, rm)


# ---------------------------------------------------------------- reading one file
def _safe_read(token: str, key: str) -> None:
    try:
        read_one(token, key)
    except Exception as e:  # noqa: BLE001  (a file that cannot be read is said so; the others go on)
        log.exception("prefill read failed for %s/%s", token, key)
        _set_file(token, key, status="failed", detail=f"Could not be read: {type(e).__name__}"[:200])


def _set_file(token: str, key: str, **kw) -> None:
    def put(s: dict) -> None:
        for f in s["files"]:
            if f["key"] == key and f["status"] != "removed":
                f.update(kw)
    update(token, put)


def _loss_pages(path: Path, start: int, total: int) -> list[int]:
    """Pages after the first READ_PAGES whose text reads as a loss notice (title or 3+ loss-notice words), each with
    the page after it (a notice runs on), at most EXTRA_PAGES."""
    import fitz

    from app.vision.tasks import classify as C

    title = re.compile(C.RULES[0][0], re.I)
    out: list[int] = []
    with fitz.open(path) as pdf:
        for n in range(start, min(total, SCAN_LIMIT) + 1):
            t = pdf[n - 1].get_text("text") or ""
            head = " ".join(t.split()[:40])
            if title.search(head) or len(C.FAMILY_RX["fnol"].findall(t)) >= 3:
                for m in (n, n + 1):
                    if m <= total and m not in out and len(out) < EXTRA_PAGES:
                        out.append(m)
            if len(out) >= EXTRA_PAGES:
                break
    return out


def _renumber(content: DocContent, numbers: list[int]) -> None:
    """Pages of a subset PDF get their numbers in the original file back (and their line ids with them)."""
    for p, n in zip(content.pages, numbers):
        if p.number == n:
            continue
        p.number = n
        for ln in p.lines:
            ln.page = n
            ln.id = re.sub(r"^p\d+:", f"p{n}:", ln.id)


def read_pdf(path: Path, work: Path) -> tuple[DocContent, int]:
    """(the pages read, the file's page count). The first READ_PAGES pages and any loss-notice pages after them, each
    read by load_pdf exactly as ingest reads it (page-local, so the line ids are the filed document's)."""
    import fitz

    from app.vision import document as vdoc

    with fitz.open(path) as pdf:
        total = len(pdf)
    if total <= READ_PAGES:
        return vdoc.load_pdf(path), total
    pages = list(range(1, READ_PAGES + 1)) + _loss_pages(path, READ_PAGES + 1, total)
    sub = work / f"{path.stem}.read.pdf"
    with fitz.open(path) as src, fitz.open() as out:
        for n in pages:
            out.insert_pdf(src, from_page=n - 1, to_page=n - 1)
        out.save(sub)
    content = vdoc.load_pdf(sub)
    _renumber(content, pages)
    return content, total


def read_one(token: str, key: str) -> None:
    from app.vision import document as vdoc
    from app.vision.tasks import classify as C

    s = load(token)
    if s is None:
        return
    f = next((x for x in s["files"] if x["key"] == key), None)
    if f is None or f["status"] == "removed":
        return
    _set_file(token, key, status="reading")
    t0 = time.time()
    base = folder(token)
    src = base / f["path"]
    kind = f["kind"]
    email = kind == "email"
    work = base / "work"
    work.mkdir(exist_ok=True)
    if kind == "pdf":
        content, total = read_pdf(src, work)
    elif kind == "image":
        content, total = vdoc.load_image(src, ocr=True), 1
    elif email:
        from app.intake import mail

        copy = work / f"{key}.copy.pdf"
        copy.write_bytes(mail.reading_copy(mail.parse(src.read_bytes())))
        content, total = read_pdf(copy, work)
    else:
        _set_file(token, key, status="skipped", detail="Read after the claim is created", seconds=round(time.time() - t0, 1))
        return
    try:
        chk = C.photo_check(content) if kind == "image" else None
        if chk and chk["kind"] == "photo":
            dt, how, level = "photo", "photo check", None
        else:
            dt, level = rules_type(content, email=email)
            how = "rules"
        reads = read_fields(content, dt)
    finally:
        if content.path is not None:
            kvmod._FITZ.pop(str(content.path), None)
    _keep_pages(base, key, content, reads)
    sources = {p.source for p in content.pages}
    ocr_pages = [p.number for p in content.pages if p.source == "ocr"]

    def put(s: dict) -> None:
        for x in s["files"]:
            if x["key"] == key and x["status"] != "removed":
                x.update(status="read", detail=None, doc_type=dt, doc_label=type_label(dt), type_how=how,
                         fnol=level, pages=total, pages_read=[p.number for p in content.pages], ocr_pages=ocr_pages,
                         source="mixed" if len(sources) > 1 else (sources.pop() if sources else "none"),
                         seconds=round(time.time() - t0, 1))
                s["reads"][key] = reads
    if update(token, put) is None:
        return
    if ocr_pages and dt != "photo" and supplies(dt):
        queue_scan(token, key, content, dt, reads)


def _keep_pages(base: Path, key: str, content: DocContent, reads: dict) -> None:
    """The read pages' images (for the source view) and, for OCR pages, their lines (for the scan job)."""
    d = base / "pages" / key
    d.mkdir(parents=True, exist_ok=True)
    meta = []
    for p in content.pages:
        img = p.image
        if img:
            ext = "jpg" if img[:3] == b"\xff\xd8\xff" else "png"
            (d / f"p{p.number}.{ext}").write_bytes(img)
        meta.append({"number": p.number, "width": p.width, "height": p.height, "source": p.source,
                     "lines": [ln.to_dict() for ln in p.lines] if p.source == "ocr" else None})
    (d / "pages.json").write_text(json.dumps(meta), encoding="utf-8")


def page_image(token: str, key: str, n: int) -> Path | None:
    d = folder(token) / "pages" / key
    for ext in ("png", "jpg"):
        p = d / f"p{int(n)}.{ext}"
        if p.exists():
            return p
    return None


# ---------------------------------------------------------------- the fields of one document
def _line_info(content: DocContent, ids: list[str]) -> tuple[str, float | None, bool]:
    """(the printed text of the cited lines, the lowest OCR score among them, whether any is an OCR line)."""
    lmap = content.line_map()
    ls = [lmap[i] for i in ids if i in lmap]
    confs = [ln.conf for ln in ls if ln.conf is not None]
    return " / ".join(ln.text for ln in ls), (round(min(confs), 3) if confs else None), bool(confs)


def _not_a_value(f: vform.Form, s: vform.Seg, name: str) -> bool:
    """A piece of a form page that cannot be field `name`'s value: a section heading, a checkbox option (only a ticked
    option answers the loss type), or a label: one printed before any value in its ruled box (the box's title, or the
    title's second line), a "Label:", or a field label of labels.py."""
    if s.kind == "heading":
        return True
    if s.kind == "choice":
        return name != "loss_type" or not s.text.lower().startswith("[x]")
    if s.kind != "label":
        return False
    t = s.text.strip()
    c = f.cells[s.cell]
    title = c.ruled and not any(x.kind in ("value", "inline", "choice") and x.y1 <= s.y0 + 0.3 * s.h for x in c.segs)
    return title or t.endswith(":") or lab.is_label(t)


def _form_page(content: DocContent, line_id: str | None) -> vform.Form | None:
    ln = content.line_map().get(line_id) if line_id else None
    f = vform.read(content, ln.page) if ln is not None else None
    return f if f is not None and f.is_form else None


def _not_taken(content: DocContent, name: str, value, lines: list[str]) -> str | None:
    """Why a reading on a text-layer form page is not the field's (None when it may stand, or the page is no form)."""
    f = _form_page(content, lines[-1] if lines else None)
    if f is None:
        return None
    segs = f.segs_for(lines[-1], str(value))
    if segs and all(_not_a_value(f, s, name) for s in segs):
        return f"“{segs[0].text}” is printed as a label of the form, not a value"
    v = vform.check_value(content, name, value, lines)
    if v is not None and v.outcome == "bad":
        return f"printed in the «{v.label}» box" if v.label else (v.reason or "printed in another field's box")
    return None


_COUNTRY = re.compile(r"(?i)u\.?s\.?a?\.?|united states(?: of america)?")


def _whole_address(content: DocContent, kv: kvmod.KV) -> kvmod.KV:
    """A loss address read from one row of a ruled box (the STREET line) is read whole: the box's next value rows and
    its untitled continuation boxes (CITY, STATE, ZIP under STREET), each judged the loss location's own box; at most
    three rows, a country name left out."""
    f = _form_page(content, kv.lines[-1])
    if f is None:
        return kv
    segs = [s for s in f.segs_for(kv.lines[-1], kv.raw) if s.kind in ("value", "inline")]
    if len(segs) != 1 or not f.cells[segs[0].cell].ruled:  # an unruled page is one open cell: its next rows are others
        return kv
    s0 = segs[0]
    more = []
    for ci in [s0.cell] + f._continuations(s0.cell):
        for s in sorted(f.cells[ci].segs, key=lambda x: (x.row, x.x0)):
            if s is s0 or s.kind not in ("value", "inline") or (ci == s0.cell and s.row <= s0.row):
                continue
            if vform.judge(kv.field, f.context(s)).outcome == "bad":
                return kv
            more.append(s)
    first = kv.raw.split(":", 1)[1] if s0.kind == "inline" and ":" in kv.raw else kv.raw  # "STREET: 1840 ..."
    texts = [first.strip(" ,")]
    used = []
    for s in more[:2]:
        t = (s.text.split(":", 1)[1] if s.kind == "inline" and ":" in s.text else s.text).strip(" ,")
        if t and not _COUNTRY.fullmatch(t):
            texts.append(t)
            used.append(s.line)
    if not used:
        return kv
    lmap = content.line_map()
    kv.value = kv.raw = ", ".join(texts)
    kv.lines = list(dict.fromkeys(kv.lines + used))
    boxes = [kv.bbox] + [lmap[i].bbox for i in used if i in lmap]
    kv.bbox = [round(min(b[0] for b in boxes), 4), round(min(b[1] for b in boxes), 4),
               round(max(b[2] for b in boxes), 4), round(max(b[3] for b in boxes), 4)]
    return kv


def _own_box(content: DocContent, name: str) -> kvmod.KV | None:
    """The loss address printed in the form's own LOCATION OF LOSS box (form-v1.4's filled_own_box), when no reading
    under the field's labels is left: the box's first value with a number in it, read whole. "Same as mailing address"
    and a name printed in the box are left for the person."""
    hit = vform.filled_own_box(content, name, [p.number for p in content.pages][:READ_PAGES])
    if hit is None:
        return None
    page, label = hit
    f = vform.read(content, page)
    for s in f.segs:
        if s.kind not in ("value", "inline"):
            continue
        v = vform.judge(name, f.context(s))
        if v.outcome != "ok" or v.label != label:
            continue
        raw = (s.text.split(":", 1)[1] if s.kind == "inline" and ":" in s.text else s.text).strip()
        if vform._SAME_AS.search(raw) or not re.search(r"\d", raw):
            return None
        ln = content.line_map()[s.line]
        kv = kvmod.KV(name, raw, raw, lab.norm_label(label), "box", page, [s.line], [round(x, 4) for x in ln.bbox], s.box)
        return _whole_address(content, kv)
    return None


_CITY_LINE = re.compile(r"^\s*[A-Za-z][A-Za-z .'-]{1,40}?\s*,\s*[A-Z]{2}\s+\d{5}(?:-\d{4})?\s*$")
_HAS_ZIP = re.compile(r"\b[A-Z]{2},?\s+\d{5}\b|\b\d{5}(?:-\d{4})?\s*$")


def _city_line(content: DocContent, kv: kvmod.KV) -> kvmod.KV:
    """A street read from a "Label: value" row of a page that is no form ("Property: | 3710 Rt 9") goes on in the
    line directly under it, in the value's own column ("Freehold , NJ 07728", an estimate's header): read whole
    ("3710 Rt 9, Freehold, NJ 07728"). Only a line that is just a city, a state and a ZIP; a ruled box's rows are
    form-v1's (_whole_address), and a value that already has a ZIP is left as read (prefill-v1.2)."""
    if kv.value_box is None or not kv.lines or _HAS_ZIP.search(kv.raw or ""):
        return kv
    f = _form_page(content, kv.lines[-1])
    if f is not None and any(f.cells[s.cell].ruled for s in f.segs_for(kv.lines[-1], str(kv.raw or kv.value))):
        return kv  # a ruled box: its rows and continuation boxes are form-v1's
    page = next((p for p in content.pages if p.number == kv.page), None)
    ids = [ln.id for ln in page.lines] if page is not None else []
    if kv.lines[-1] not in ids:
        return kv
    i = ids.index(kv.lines[-1])
    if i + 1 >= len(ids):
        return kv
    ln, nxt = page.lines[i], page.lines[i + 1]
    cells = kvmod.page_cells(content, page)[i + 1]
    if len(cells) != 1 or abs(cells[0].x0 - kv.value_box[0]) > 0.02 \
            or nxt.bbox[1] - ln.bbox[3] > kvmod.BELOW_GAP * kvmod._line_h(ln) or not _CITY_LINE.match(cells[0].text):
        return kv
    city = re.sub(r"\s+,", ",", " ".join(cells[0].text.split()))  # "Freehold , NJ 07728" -> "Freehold, NJ 07728"
    kv.value = kv.raw = f"{(kv.raw or str(kv.value)).strip(' ,')}, {city}"
    kv.lines = list(dict.fromkeys(kv.lines + [nxt.id]))
    kv.bbox = [round(min(kv.bbox[0], nxt.bbox[0]), 4), round(min(kv.bbox[1], nxt.bbox[1]), 4),
               round(max(kv.bbox[2], nxt.bbox[2]), 4), round(max(kv.bbox[3], nxt.bbox[3]), 4)]
    kv.value_box = [kv.value_box[0], kv.value_box[1], max(kv.value_box[2], round(cells[0].x1, 4)), round(nxt.bbox[3], 4)]
    return kv


# an incident report's date of loss: "Date : Jul-26-2025" in a row under its "Time of Occurrence" heading
OCCURRENCE_HEADS = {"time of occurrence", "date of occurrence", "date and time of occurrence", "date time of occurrence",
                    "occurrence"}
OCCURRENCE_DATE = {"date", "date of occurrence", "occurrence date", "incident date", "date of incident"}
INCIDENT_KIND_LABELS = {"incident category", "incident type", "type of incident", "category of incident"}
NARRATIVE_LABELS = {"narrative", "incident narrative", "narrative of incident"}
_MON_DASH = re.compile(r"\b([A-Za-z]{3,9})-(\d{1,2})-(\d{4})\b")  # "Jul-26-2025"


def _occurrence_date(content: DocContent) -> dict | None:
    """The first "Date" cell (with its value after a colon) in the three lines under an occurrence heading, read as a
    date ("Jul-26-2025" read as "Jul 26, 2025"). The reported date beside it ("DateTime Submitted") is not taken: an
    incident report's submission is not the claim's report."""
    for p in content.pages:
        if not p.lines:
            continue
        cells = kvmod.page_cells(content, p)
        for i, ln in enumerate(p.lines):
            if len(cells[i]) != 1 or lab.norm_label(cells[i][0].text) not in OCCURRENCE_HEADS:
                continue
            for k in range(i + 1, min(len(p.lines), i + 4)):
                for c in cells[k]:
                    if ":" not in c.text:
                        continue
                    head, raw = c.text.split(":", 1)
                    if lab.norm_label(head) not in OCCURRENCE_DATE:
                        continue
                    got = kvmod.extract_value("date_of_loss", "date", _MON_DASH.sub(r"\1 \2, \3", raw))
                    if got is None:
                        continue
                    vl = p.lines[k]
                    ids = [ln.id, vl.id]
                    text, conf, ocr = _line_info(content, ids)
                    return {"value": got[0], "raw": raw.strip(), "label": f"{lab.norm_label(ln.text)} › date",
                            "how": "below_heading", "page": p.number, "lines": ids, "bbox": [round(v, 4) for v in vl.bbox],
                            "value_box": [round(c.x0, 4), round(vl.bbox[1], 4), round(c.x1, 4), round(vl.bbox[3], 4)],
                            "text": text, "conf": conf, "ocr": ocr, "alternatives": [], "origin": "label"}
    return None


def _kv_read(content: DocContent, name: str) -> dict | None:
    keep = None
    if settings.form_check:
        def keep(c: kvmod.KV) -> bool:
            return _not_taken(content, name, c.raw or c.value, c.lines) is None
    kv = kvmod.read_field(content, "fnol", name, keep=keep)
    if settings.form_check and name in vform.SPLIT:
        kv = _whole_address(content, kv) if kv is not None else _own_box(content, name)
    if kv is not None and name in vform.SPLIT:
        kv = _city_line(content, kv)
    if kv is None:
        return None
    text, conf, ocr = _line_info(content, kv.lines)
    alts = [{"value": a["value"], "raw": a.get("raw"), "page": a.get("page"), "lines": a.get("lines")}
            for a in kv.alternatives]
    return {"value": kv.value, "raw": kv.raw, "label": kv.label, "how": kv.how, "page": kv.page, "lines": kv.lines,
            "bbox": kv.bbox, "value_box": kv.value_box, "text": text, "conf": conf, "ocr": ocr, "alternatives": alts,
            "origin": "label"}


DESC_LABELS = {"description", "loss description", "description of loss", "description of the loss",
               "description of loss and damage", "description of damage", "damage description", "details of loss",
               "loss narrative", "what happened", "description of occurrence", "incident description",
               "description of incident", "describe the loss", "description of the incident"}
PROP_LABELS = {"property type", "type of property", "occupancy", "occupancy type", "building type", "type of building",
               "type of structure", "risk type", "property use", "use of property", "building use", "property class"}
MAX_DESC_LINES = 8
MAX_DESC_CHARS = 900


RUN_GAP = 0.02  # a paragraph line the cell splitter cut at a wide space ("fire.   There was ...") is still one line


def _one_run(cells: list) -> bool:
    """Whether a line's cells are one run of text: each starts within RUN_GAP of the one before (a second column
    starts far to the right). A line of one cell always is (prefill-v1.2: a narrative went on past such a line)."""
    return all(b.x0 - a.x1 <= RUN_GAP for a, b in zip(cells, cells[1:]))


def _cell_label(text: str, labels: set[str]) -> tuple[str, str] | None:
    """(label, inline value) when the printed cell is one of `labels` ("Description: water came ..." gives the text
    after the colon)."""
    head, inline = text, ""
    if ":" in text:
        head, inline = text.split(":", 1)
    n = lab.norm_label(head)
    if n in labels:
        return n, inline.strip()
    return None


def _labelled(content: DocContent, labels: set[str], block: bool) -> dict | None:
    """The first value printed after one of `labels`: the rest of the label's cell, the next cell on its line, or the
    line below. With `block`, the value goes on over the lines that follow in the value's column (a wrapped
    paragraph), stopping at a gap, a new label or a heading."""
    for p in content.pages:
        if not p.lines:
            continue
        cells = kvmod.page_cells(content, p)
        for i, ln in enumerate(p.lines):
            if len(cells[i]) == 1 and kvmod._HEADING.match(ln.text):
                continue
            for ci, cell in enumerate(cells[i]):
                hit = _cell_label(cell.text, labels)
                if not hit:
                    continue
                label, inline = hit
                nxt = cells[i][ci + 1] if ci + 1 < len(cells[i]) else None
                if inline:
                    texts, x0, start = [inline], cell.x0, i
                elif nxt is not None and not lab.is_label(nxt.text):
                    texts, x0, start = [nxt.text], nxt.x0, i
                elif i + 1 < len(p.lines) and len(cells[i + 1]) >= 1 and not lab.is_label(cells[i + 1][0].text) \
                        and p.lines[i + 1].bbox[1] - ln.bbox[3] <= kvmod.BELOW_GAP * kvmod._line_h(ln):
                    texts, x0, start = [p.lines[i + 1].text], cells[i + 1][0].x0, i + 1
                else:
                    continue
                ids = [ln.id] if start == i else [ln.id, p.lines[start].id]
                last = p.lines[start]
                if block:
                    for k in range(start + 1, min(len(p.lines), start + 1 + MAX_DESC_LINES)):
                        nl, cs = p.lines[k], cells[k]
                        if not cs or abs(cs[0].x0 - x0) > 0.04 or not _one_run(cs):
                            break
                        if nl.bbox[1] - last.bbox[3] > 1.2 * kvmod._line_h(last):
                            break
                        if kvmod._HEADING.match(nl.text) or lab.is_label(cs[0].text) or _cell_label(cs[0].text, labels):
                            break
                        texts.append(" ".join(c.text for c in cs))
                        ids.append(nl.id)
                        last = nl
                value = " ".join(t.strip() for t in texts if t.strip())
                if block and len(value) > MAX_DESC_CHARS:
                    value = value[:MAX_DESC_CHARS].rsplit(" ", 1)[0] + " …"
                if sum(ch.isalpha() for ch in value) < 2:
                    continue
                vlines = [x for x in ids if x != ln.id] or [ln.id]
                lmap = content.line_map()
                box = [round(min(lmap[x].bbox[0] for x in vlines), 4), round(min(lmap[x].bbox[1] for x in vlines), 4),
                       round(max(lmap[x].bbox[2] for x in vlines), 4), round(max(lmap[x].bbox[3] for x in vlines), 4)]
                text, conf, ocr = _line_info(content, ids)
                return {"value": value, "raw": value, "label": label, "how": "block" if block else "same_line",
                        "page": p.number, "lines": ids, "bbox": box, "value_box": None, "text": text, "conf": conf,
                        "ocr": ocr, "alternatives": [], "origin": "label"}
    return None


# the suffix: "Company" before "Co", and a whole word ("Summit Ridge Insurance Company" was read as "... Insurance Co")
INSURER = re.compile(r"\b((?:[A-Z][\w&.'’-]*\s+){0,5}?(?:[A-Z][\w&.'’-]*\s+)?(?:Insurance|Mutual|Assurance|Casualty|"
                     r"Indemnity|Underwriters|Insurers)(?:\s+(?:Insurance|Mutual|Assurance|Casualty))?"
                     r"(?:\s+(?:Company|Corporation|Co\.?|Corp\.?|Group|Inc\.?|Ltd\.?|LLC|plc)(?!\w))?)")


def _letterhead_carrier(content: DocContent) -> dict | None:
    """A loss notice that labels no carrier names it in its letterhead ("Great Lakes Mutual Insurance Co. -
    Commercial Property Claims"): an insurer-like name on page 1's first lines. Marked for a person."""
    if not content.pages:
        return None
    p = content.pages[0]
    for ln in p.lines[:6]:
        m = INSURER.search(ln.text)
        if not m:
            continue
        name = m.group(1).strip(" -–,|")
        if len(name.split()) < 2 or name.lower().startswith(("first notice", "notice", "property loss")):
            continue
        if settings.form_check and _not_taken(content, "carrier", name, [ln.id]):
            continue  # on a form, an insurer-like name in the AGENCY box is the agency, not the carrier
        text, conf, ocr = _line_info(content, [ln.id])
        return {"value": name, "raw": name, "label": "letterhead", "how": "letterhead", "page": p.number,
                "lines": [ln.id], "bbox": [round(v, 4) for v in ln.bbox], "value_box": None, "text": text, "conf": conf,
                "ocr": ocr, "alternatives": [], "origin": "letterhead"}
    return None


def read_fields(content: DocContent, doc_type: str) -> dict[str, dict]:
    """{reader field: read} for the fields this type supplies."""
    want = supplies(doc_type)
    out: dict[str, dict] = {}
    for name in KV_FIELDS:
        if name in want:
            r = _kv_read(content, name)
            if r is not None:
                out[name] = r
    incident = doc_type == "incident_report"
    if incident and "loss_type" not in out:  # "Incident category : Fire (Building)" (shown as Fire, marked)
        r = _labelled(content, INCIDENT_KIND_LABELS, block=False)
        if r is not None:
            out["loss_type"] = r
    if incident and "date_of_loss" not in out:
        r = _occurrence_date(content)
        if r is not None:
            out["date_of_loss"] = r
    if "loss_description" in want:
        r = _labelled(content, DESC_LABELS | NARRATIVE_LABELS if incident else DESC_LABELS, block=True)
        if r is not None:
            out["loss_description"] = r
    if "property_type" in want:
        r = _labelled(content, PROP_LABELS, block=False)
        if r is not None:
            out["property_type"] = r
    if "carrier" in want and "carrier" not in out and doc_type == "fnol":
        r = _letterhead_carrier(content)
        if r is not None:
            out["carrier"] = r
    return out


# ---------------------------------------------------------------- values for the form
_LOSS = [("Water Damage", r"water|pipe|plumb|leak|burst|sewer|back-?up|freez|frozen|sprinkler|flood|overflow|drain|"
                          r"ice dam|supply line"),
         ("Fire", r"fire|smoke|lightning|explosion|soot|burn"),
         ("Wind / Hail", r"wind|hail|storm|tornado|hurricane|cyclone|derecho"),
         ("Theft / Vandalism", r"theft|burglar|vandal|break-?in|stolen|robbery|malicious"),
         ("Mold", r"mou?ld|fung")]
_LOSS_EXACT = {"water", "water damage", "fire", "wind", "hail", "wind hail", "wind and hail", "theft", "vandalism",
               "theft vandalism", "theft and vandalism", "mold", "mould"}
_NEG = re.compile(r"\b(?:no|not|without|non)\s+(?:\w+\s+){0,2}$", re.I)


def loss_option(text: str) -> str | None:
    """The form's loss type for a printed loss type or cause: the category named first (not after "no")."""
    best: tuple[int, str] | None = None
    for option, rx in _LOSS:
        for m in re.finditer(rx, text or "", re.I):
            if _NEG.search((text or "")[:m.start()][-30:]):
                continue
            if best is None or m.start() < best[0]:
                best = (m.start(), option)
            break
    return best[1] if best else None


def property_option(text: str) -> tuple[str | None, bool]:
    """(the form's property type, whether the printed text names it exactly)."""
    t = (text or "").lower()
    if re.search(r"mixed[\s-]*use", t):
        return "Mixed use", True
    for option, exact, rx in (("Industrial", "industrial", r"warehouse|factory|plant|manufactur|distribution"),
                              ("Residential", "residential", r"apartment|condo|multi-?family|dwelling|home|house|residence|"
                                                             r"habitational|townhome|duplex"),
                              ("Commercial", "commercial", r"retail|office|restaurant|store|shop|hotel|motel|mercantile|"
                                                           r"business|church|school")):
        if re.search(rf"\b{exact}\b", t):
            return option, True
    for option, _, rx in (("Industrial", "", r"warehouse|factory|plant|manufactur|distribution"),
                          ("Residential", "", r"apartment|condo|multi-?family|dwelling|home|house|residence|habitational|"
                                              r"townhome|duplex"),
                          ("Commercial", "", r"retail|office|restaurant|store|shop|hotel|motel|mercantile|business|"
                                             r"church|school")):
        if re.search(rx, t):
            return option, False
    return None, False


def _amount_text(raw: str, canonical: str) -> str:
    """The printed amount as the form shows it: the printed digits and separators, without "$" ("185,000.00")."""
    t = re.sub(r"[^\d.,]", "", raw or "")
    try:
        if t and Decimal(t.replace(",", "")) == Decimal(canonical):
            return t
    except (InvalidOperation, ValueError):
        pass
    return canonical


def _claim_no(value: str) -> str | None:
    from app.intake import claimno

    m = claimno.STRONG.fullmatch((value or "").strip())
    return claimno.normalise(value) if m else None


def form_value(name: str, r: dict) -> tuple[str | None, list[str]]:
    """(the value the form field takes, reasons a person should check it) for one read."""
    v, raw = r.get("value"), r.get("raw") or ""
    reasons: list[str] = []
    if v in (None, ""):
        return None, reasons
    if name == "loss_type":
        opt = loss_option(str(raw or v)) or loss_option(str(v))
        if opt is None:
            return "Other", [f"Printed “{raw or v}”, which is none of the listed types"]
        if g.norm(str(v)) not in _LOSS_EXACT and g.norm(str(raw)) not in _LOSS_EXACT:
            reasons.append(f"Printed “{raw or v}”, shown as {opt}")
        return opt, reasons
    if name == "property_type":
        opt, exact = property_option(str(v))
        if opt is None:
            return None, reasons
        if not exact:
            reasons.append(f"Printed “{v}”, shown as {opt}")
        return opt, reasons
    if name == "reported_amount":
        if "(" in raw or re.search(r"-\s*\$?\d", raw) or str(v).startswith("-"):
            reasons.append("Printed as a negative amount")
        return _amount_text(raw, str(v)), reasons
    if name == "claim_number":
        return _claim_no(str(v)), reasons
    if name == "contact_email":
        return str(v).strip().lower(), reasons
    return str(v).strip(), reasons


def _same(name: str, a: str, b: str) -> bool:
    if a is None or b is None:
        return False
    if name in ("loss_type", "property_type", "claim_number"):
        return a == b
    if name == "reported_amount":
        try:
            return Decimal(a.replace(",", "")) == Decimal(b.replace(",", ""))
        except (InvalidOperation, ValueError):
            return a == b
    return kvmod._same(a, b, g.kind_of(name), name)


def _source(f: dict, r: dict) -> dict:
    return {"file": f["key"], "name": f["name"], "doc_type": f.get("doc_type"), "doc_label": f.get("doc_label"),
            "page": r.get("page"), "lines": r.get("lines") or [], "bbox": r.get("bbox"), "value_box": r.get("value_box"),
            "text": r.get("text"), "label": r.get("label"), "how": r.get("how"), "ocr": bool(r.get("ocr")),
            "conf": r.get("conf"), "origin": r.get("origin"), "printed": r.get("raw")}


def _today() -> date:
    return date.today()


def merge(s: dict) -> dict[str, dict]:
    """{form field: merged value} over the session's read files (and the scan job's readings)."""
    files = {f["key"]: f for f in s["files"] if f["status"] == "read"}
    cands: dict[str, list[tuple[dict, dict, str, list[str]]]] = {}
    for key, reads in (s.get("reads") or {}).items():
        f = files.get(key)
        if f is None:
            continue
        model = ((s.get("scan") or {}).get("fields") or {}).get(key) or {}
        for name, r in reads.items():
            val, reasons = form_value(name, r)
            if val is None:
                continue
            cands.setdefault(name, []).append((f, r, val, reasons))
        for name, r in model.items():  # a field only the model found on a scan, on the line it cited
            if name in reads or r.get("value") in (None, "") or r.get("check") != "verified":
                continue
            val, reasons = form_value(name, r)
            if val is not None:
                cands.setdefault(name, []).append((f, r, val, reasons))
    # a loss type nobody printed: inferred from the cause of loss
    if "loss_type" not in cands and "cause_of_loss" in cands:
        f, r, val, _ = sorted(cands["cause_of_loss"], key=lambda c: trust(c[0].get("doc_type"), "cause_of_loss"))[0]
        opt = loss_option(val)
        if opt:
            cands["loss_type"] = [(f, {**r, "origin": "inferred"}, opt, ["Not printed: inferred from the cause of loss"])]
    out: dict[str, dict] = {}
    for name, cs in cands.items():
        form = READER.get(name)
        if form is None:
            continue
        groups: list[list[tuple]] = []
        for c in sorted(cs, key=lambda c: (trust(c[0].get("doc_type"), name), bool(c[1].get("ocr")), c[0]["key"])):
            for gr in groups:
                if _same(name, gr[0][2], c[2]):
                    gr.append(c)
                    break
            else:
                groups.append([c])
        groups.sort(key=lambda gr: (min(trust(c[0].get("doc_type"), name) for c in gr), -len(gr)))
        win = groups[0]
        # the value shown: a text-layer reading before an OCR one, then the most trusted file
        head = sorted(win, key=lambda c: (bool(c[1].get("ocr")), trust(c[0].get("doc_type"), name)))[0]
        f, r, val, reasons = head
        reasons = list(reasons)
        model = (((s.get("scan") or {}).get("fields") or {}).get(f["key"]) or {}).get(name)
        all_ocr = all(c[1].get("ocr") for c in win)
        if all_ocr and r.get("origin") != "model":
            if model and model.get("value") not in (None, "") and _same(name, form_value(name, model)[0] or "", val):
                pass  # the model read the same value from the page image: the OCR reading is confirmed
            else:
                reasons.append("Read by OCR from a scanned page" + (f" (OCR was {r['conf']:.0%} sure)"
                                                                     if r.get("conf") is not None and r["conf"] < 0.9 else ""))
        if r.get("origin") == "model":
            reasons.append("Only the model found this on the scanned page")
        if r.get("origin") == "letterhead":
            reasons.append("From the letterhead, not a labelled field")
        for a in (r.get("alternatives") or []) if r.get("origin") != "inferred" else []:
            av, _ = form_value(name, {**r, "value": a.get("value"), "raw": a.get("raw") or a.get("value")})
            if av is not None and not _same(name, av, val):
                reasons.append(f"The same file also prints “{a.get('raw') or a.get('value')}” under this label"
                               f" (p. {a.get('page')})")
                break
        alts = []
        for gr in groups[1:]:
            a = gr[0]
            alts.append({"value": a[2], "printed": a[1].get("raw"), "sources": [_source(c[0], c[1]) for c in gr]})
        # a different model reading is offered only when the line it cites prints it ("relocated": the value is
        # printed elsewhere on the page, e.g. the reported date taken for the date of loss, which is a confusion)
        if model and model.get("value") not in (None, "") and model.get("check") == "verified":
            mv = form_value(name, model)[0]
            if mv is not None and not _same(name, mv, val) and not any(_same(name, mv, a["value"]) for a in alts):
                alts.append({"value": mv, "printed": model.get("raw"), "sources": [_source(f, model)], "model": True})
        if alts:
            reasons.insert(0, "The documents print different values" if any(not a.get("model") for a in alts)
                           else "The model reads this scanned page differently")
        if name in ("date_of_loss", "date_reported"):
            try:
                d = date.fromisoformat(val)
                if d > _today():
                    reasons.append("This date is in the future")
            except ValueError:
                pass
        sources = [_source(c[0], c[1]) for c in win]
        out[form] = {"field": form, "label": LABEL[form], "reader_field": name, "value": val, "printed": r.get("raw"),
                     "status": "check" if reasons else "ok", "reasons": reasons, "sources": sources,
                     "alternatives": alts, "origin": r.get("origin", "label"),
                     "agree": len({c[0]["key"] for c in win})}
    lo, rd = out.get("loss_date"), out.get("reported_date")
    if lo and rd and rd["value"] < lo["value"]:
        rd["reasons"].append("Reported before the date of loss")
        rd["status"] = "check"
    return out


# ---------------------------------------------------------------- the API's view
def view(s: dict, exists=None) -> dict:
    """What the form needs: each file's state, the merged fields, the scan job's state. `exists(claim_id)` says
    whether a claim number named by the files is taken."""
    files = [{k: f.get(k) for k in ("key", "name", "size", "kind", "status", "detail", "doc_type", "doc_label", "pages",
                                    "pages_read", "ocr_pages", "source", "seconds", "fnol")} for f in s["files"]
             if f["status"] != "removed"]
    fields = merge(s)
    notes = []
    cid = fields.get("id")
    if cid and exists is not None and exists(cid["value"]):
        notes.append({"kind": "claim_exists", "claim_id": cid["value"],
                      "text": f"These documents name {cid['value']}, which already exists."})
        fields.pop("id")
    reading = any(f["status"] in ("queued", "reading") for f in files)
    scan = dict(s.get("scan") or {"status": "off"})
    scan.pop("fields", None)
    return {"token": s["token"], "version": VERSION, "status": "reading" if reading else "done", "files": files,
            "fields": fields, "scan": scan, "notes": notes,
            "counts": {"filled": len(fields), "check": sum(1 for f in fields.values() if f["status"] == "check"),
                       "read": sum(1 for f in files if f["status"] == "read")}}


# ---------------------------------------------------------------- scans: the model, in the gpu lane
def queue_scan(token: str, key: str, content: DocContent, doc_type: str, reads: dict) -> None:
    """One gpu-lane job reads the scan's fields from its page images (the app's single model lane)."""
    if not scan_on() or not settings.run_jobs:
        update(token, lambda s: s.__setitem__("scan", {**(s.get("scan") or {}), "status": "off",
                                                       "message": "Scanned pages are read by OCR only"}))
        return
    from app.db import SessionLocal
    from app.services.jobs import enqueue

    fields = [n for n in KV_FIELDS if n in supplies(doc_type)]
    with SessionLocal() as db:
        job = enqueue(db, "prefill", f"{STAGE_PREFIX}{token[:30]}", key, model=SCAN_MODEL,
                      payload={"setup": "vision", "token": token, "key": key, "doc_type": doc_type, "fields": fields},
                      priority=1, dedupe=False, message="Reading a scanned page for the intake form")
        db.commit()
        jid = job.id

    def put(s: dict) -> None:
        sc = s.setdefault("scan", {})
        sc.update(status="waiting", model=SCAN_MODEL, message="Waiting for the GPU to read the scanned pages")
        sc.setdefault("jobs", {})[key] = jid
    update(token, put)


def _scan_content(token: str, key: str) -> DocContent | None:
    d = folder(token) / "pages" / key
    p = d / "pages.json"
    if not p.exists():
        return None
    pages = []
    for m in json.loads(p.read_text(encoding="utf-8")):
        if m["source"] != "ocr" or not m.get("lines"):
            continue
        img = page_image(token, key, m["number"])
        lines = [Line(x["id"], x["page"], x["text"], tuple(x["bbox"]), x.get("conf")) for x in m["lines"]]
        pages.append(VPage(m["number"], m["width"], m["height"], None, "ocr", lines,
                           loader=(lambda q=img: q.read_bytes()) if img else None))
    return DocContent("pdf", pages) if pages else None


@handler("prefill")
def scan_job(db, job) -> None:
    """The `prefill` gpu job: the extraction model reads the scan's fields (grounded against the OCR lines)."""
    from app.vision.tasks import extract as ex

    pl = job.payload or {}
    token, key = pl.get("token", ""), pl.get("key", "")
    s = load(token)
    if s is None or not any(f["key"] == key and f["status"] == "read" for f in s["files"]):
        job.message = "Skipped: the form was closed, the file removed or the claim created"
        return
    content = _scan_content(token, key)
    if content is None:
        job.message = "Skipped: no scanned page to read"
        return
    update(token, lambda s: (s.setdefault("scan", {}).update(status="running", message="The model is reading the scanned pages")))
    fields = [n for n in pl.get("fields") or KV_FIELDS if n in KV_FIELDS]
    t0 = time.time()
    raws, metas = ex.run_model(content, "fnol", job.model or SCAN_MODEL, images="auto", only_fields=fields)
    res = ex.ground(raws, content, "fnol", only_fields=fields)
    got: dict[str, dict] = {}
    for name, fv in res["fields"].items():
        if not fv.get("value") or fv["check"]["status"] not in ("verified", "relocated", "partial"):
            continue
        refs = fv["check"].get("refs") or [{}]
        ids = fv["check"].get("lines") or []
        text, conf, _ = _line_info(content, ids)
        got[name] = {"value": fv["value"], "raw": fv.get("raw_value") or fv["value"], "label": "model", "how": "model",
                     "page": refs[0].get("page"), "lines": ids, "bbox": refs[0].get("bbox"), "value_box": None,
                     "text": text, "conf": conf, "ocr": True, "alternatives": [], "origin": "model",
                     "check": fv["check"]["status"]}
    meta = {"model": job.model or SCAN_MODEL, "prompt_version": ex.PROMPT_VERSION, "calls": len(metas),
            "latency_s": round(time.time() - t0, 1)}

    def put(s: dict) -> None:
        sc = s.setdefault("scan", {})
        sc.setdefault("fields", {})[key] = got
        sc.setdefault("meta", {})[key] = meta
        left = [k for k, jid in (sc.get("jobs") or {}).items() if k not in sc["fields"]]
        sc.update(status="waiting" if left else "done",
                  message=f"The model read {len(got)} field(s) from the scanned pages" if not left else sc.get("message"))
    update(token, put)
    job.message = f"Read {len(got)} field(s) from the scanned pages"


def cancel_scan(db, token: str) -> None:
    """Queued scan jobs of a session that is over are marked done (Skipped); a running one ends without writing."""
    from sqlalchemy import update as sql_update

    from app.db import now
    from app.models import Job

    db.execute(sql_update(Job).where(Job.kind == "prefill", Job.claim_id == f"{STAGE_PREFIX}{token[:30]}",
                                     Job.status == "queued")
               .values(status="done", finished_at=now(), message="Skipped: the claim was created or the form closed"))


# ---------------------------------------------------------------- Create Claim: file the documents, store the readings
def _final_values(body: dict, claim_id: str) -> dict[str, str | None]:
    """The submitted form, as text the merged values compare with."""
    c = body.get("contact") or {}

    def t(v):
        if v is None:
            return None
        s_ = str(v).strip()
        return s_ or None
    out = {k: t(body.get(k)) for k in ("policy_number", "insured_name", "property_address", "loss_type", "cause_of_loss",
                                       "carrier", "property_type", "description")}
    out["loss_date"] = body["loss_date"].isoformat() if isinstance(body.get("loss_date"), date) else t(body.get("loss_date"))
    out["reported_date"] = (body["reported_date"].isoformat() if isinstance(body.get("reported_date"), date)
                            else t(body.get("reported_date")))
    ra = body.get("reported_amount")
    out["reported_amount"] = None if ra is None else str(ra)
    out["contact_name"], out["contact_phone"], out["contact_email"] = t(c.get("name")), t(c.get("phone")), t(c.get("email"))
    out["id"] = claim_id
    return out


def _equal(form: str, machine: str | None, final: str | None) -> bool:
    if machine is None or final is None:
        return machine is None and final is None
    if form == "reported_amount":
        try:
            return Decimal(str(machine).replace(",", "")) == Decimal(str(final).replace(",", ""))
        except (InvalidOperation, ValueError):
            return False
    if form == "contact_email":
        return machine.strip().lower() == final.strip().lower()
    return machine.strip() == final.strip()


def file_claim(db, claim, prefill: dict, body: dict, user) -> dict:
    """At Create Claim: the staged files become the claim's documents and every reading an ai_output, with the
    person's edits stored apart (Correction + audit). Returns what was filed; the caller commits."""
    from app.db import new_id, now
    from app.models import AIOutput, Correction
    from app.services import audit, intake

    token = str(prefill.get("token") or "")
    flags: dict = prefill.get("fields") or {}
    s = load(token) if TOKEN_RX.match(token) else None
    if s is None or s.get("user_id") != user.id:
        return {"filed": [], "missing": "expired"}
    files = [f for f in s["files"] if f["status"] not in ("removed",)]
    pool = intake.dedupe_pool(db, claim.id)
    docs: dict[str, object] = {}
    filed = []
    for f in files:
        p = folder(token) / f["path"]
        if not p.exists():
            continue
        d = intake.register(db, claim, f["name"], p.read_bytes(), user=user, sniffed=(f["mime"], f["kind"]), pool=pool,
                            source={"channel": "upload", "prefill": VERSION})
        docs[f["key"]] = d
        filed.append({"key": f["key"], "document_id": d.id, "filename": d.filename})
    merged = merge(s) if any(f["status"] == "read" for f in files) else {}
    final = _final_values(body, claim.id)
    scan_meta = (s.get("scan") or {}).get("meta") or {}
    outcomes: dict[str, str] = {}
    n_out = n_corr = 0
    for form, m in merged.items():
        src = m["sources"][0]
        doc = docs.get(src["file"])
        if doc is None:
            continue
        fl = flags.get(form) or {}
        machine, fin = m["value"], final.get(form)
        if form == "id" and not fl.get("filled"):
            continue  # a claim number the form generated itself is no correction of the files'
        if _equal(form, machine, fin):
            outcome = "accepted"
        elif fl.get("filled"):
            outcome = "rejected" if fin is None else "corrected"
        elif fin is None:
            outcome = "not_used"
        else:
            outcome = "corrected"
        outcomes[form] = outcome
        refs = [{"document_id": docs[x["file"]].id, "page": x["page"], "bbox": x["bbox"], "lines": x["lines"],
                 "text": x.get("text"), "value_box": x.get("value_box")} for x in m["sources"] if x["file"] in docs]
        alts = [{"value": a["value"], "printed": a.get("printed"), "model": bool(a.get("model")),
                 "refs": [{"document_id": docs[x["file"]].id, "page": x["page"], "bbox": x["bbox"], "lines": x["lines"],
                           "text": x.get("text")} for x in a["sources"] if x["file"] in docs]} for a in m["alternatives"]]
        used_model = m.get("origin") == "model" or any(a.get("model") for a in m["alternatives"]) or \
            bool(scan_meta.get(src["file"]) and src.get("ocr"))
        meta = {"provider": "rules", "reader": kvmod.VERSION, "labels": lab.VERSION, "prefill": VERSION,
                "form": vform.VERSION if settings.form_check else None, "how": src.get("how"), "label": src.get("label"), "ocr": bool(src.get("ocr")), "model": None,
                "doc_type_guess": src.get("doc_type"), "type_method": "rules"}
        if used_model:
            meta.update(provider="rules + ollama", model=scan_meta.get(src["file"], {}).get("model") or SCAN_MODEL,
                        prompt_version=scan_meta.get(src["file"], {}).get("prompt_version"),
                        latency_s=scan_meta.get(src["file"], {}).get("latency_s"))
        reviewed = outcome != "not_used"
        o = AIOutput(id=new_id("AIO"), claim_id=claim.id, stage_key="intake", document_id=doc.id,
                     output_type="intake_prefill", key=m["reader_field"],
                     content={"field": form, "label": m["label"], "value": machine, "printed": m.get("printed"),
                              "status": m["status"], "reasons": m["reasons"], "origin": m.get("origin"),
                              "agree": m.get("agree"), "alternatives": alts, "final_value": fin, "outcome": outcome,
                              "filled": bool(fl.get("filled"))},
                     source_refs=refs, confidence=None, model_metadata=meta,
                     needs_review=m["status"] == "check" and reviewed,
                     review_status={"accepted": "accepted", "corrected": "corrected", "rejected": "rejected"}.get(outcome,
                                                                                                                 "unreviewed"),
                     reviewer_metadata={"by": user.name, "user_id": user.id, "role": user.role, "at": now().isoformat(),
                                        "action": "intake_form", "opened_source": bool(fl.get("opened")),
                                        "confirmed": bool(fl.get("confirmed")),
                                        # still marked Check at Create Claim: the form asked once, and the person
                                        # chose to create anyway
                                        "asked_at_create": bool(fl.get("asked"))} if reviewed else None)
        db.add(o)
        n_out += 1
        if outcome in ("corrected", "rejected"):
            if outcome == "rejected":
                why = "Cleared in the intake form before Create Claim"
            elif not fl.get("filled"):
                why = "Kept the value typed before the documents were read"
            elif any(_equal(form, a["value"], fin) for a in m["alternatives"]):
                why = "Chose another value printed in the documents"
            else:
                why = "Edited in the intake form before Create Claim"
            db.add(Correction(claim_id=claim.id, ai_output_id=o.id, entity="ai_output", field=m["reader_field"],
                              original_value=machine, corrected_value=fin, reason=why, user_id=user.id))
            audit.record(db, "ai_output.reject" if outcome == "rejected" else "ai_output.correct", user=user,
                         claim_id=claim.id, entity="ai_output", entity_id=o.id, stage_key="intake",
                         before={"review_status": "unreviewed", "value": machine, "field": form},
                         after={"review_status": o.review_status, "value": fin, "field": form}, reason=why,
                         model=meta.get("model"), rule_version=VERSION,
                         source_ref=refs[0] if refs else None)
            n_corr += 1
    audit.record(db, "claim.prefilled", user=user, claim_id=claim.id, entity="claim", entity_id=claim.id, stage_key="intake",
                 after={"reader": VERSION, "documents": len(filed), "read": sum(1 for f in files if f["status"] == "read"),
                        "fields": outcomes, "check": sorted(k for k, m in merged.items() if m["status"] == "check"),
                        "corrections": n_corr},
                 rule_version=VERSION, model=next((v.get("model") for v in scan_meta.values()), None))
    cancel_scan(db, token)
    return {"filed": filed, "outputs": n_out, "corrections": n_corr,
            "not_staged": [f["key"] for f in files if f["key"] not in docs]}


def finish(token: str) -> None:
    """After the claim's commit: the staged copies go (the filed originals are in storage now)."""
    drop(token)
