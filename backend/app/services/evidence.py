"""Photos as evidence (plan step 3b/3c, 19 Nov 2026): the texts of the claim file that describe each photo, split into
claims (vision/photo_claims.py) and checked one by one against the photo (photo-v4, vision/tasks/photo.py).

Texts that describe a photo:
- caption: the caption printed with it (fig-v1 keeps it, with its line ids, in the figure's `source`);
- report: each sentence of the claim's documents that cites it: "Photo 3", "Photos 4-7", "photos 2, 3 and 5", "P-03";
- damage_item: each adjuster damage-item row whose photo column cites it ("P-01, P-02").

Photo numbers are spelled as the adjuster rules spell them (photo_key: P-01, P1, PH-1 and "Photo 1" are all P1). A
figure takes its number from its caption, an uploaded photo from its file name. A number one photo of the claim carries
links from any document. A number several photos carry (each report numbers its own photos) links only from the file
the photo is printed in, or a part of it; anywhere else the reference is counted as ambiguous and left out.

Copies of one picture (the same photo in the report and in the estimate, or uploaded and also printed) are one photo
here: pHash within COPY_DISTANCE bits (same framing), or CROP_SEGMENTS matching regions of imagehash's crop-resistant
hash (a tighter crop; on the public sample photos two different photos never shared more than one region). The first
copy is checked once with the claims of every copy's texts and same-framed copies show that check. A crop is checked
on its own, with its own texts, because its frame and boxes differ.

Policy (14 Nov decision): a photo some text describes is checked in full; any other photo gets a quick tag until it is
opened or someone asks to check all photos."""
from __future__ import annotations

import hashlib
import io
import json
import re
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import new_id
from app.models import AIOutput, Document, Job
from app.services import audit, facts, storage
from app.services import photos as phs
from app.services.docs import children
from app.services.jobs import enqueue, handler, priority_for
from app.vision import imagecheck
from app.vision import photo_claims as pc

VERSION = "evidence-v1"
COPY_DISTANCE = 6  # pHash bits, as the same_photo signal (pipeline._image_signals)
CROP_SEGMENTS = 2  # matching regions of the crop-resistant hash
MAX_RANGE = 30  # "Photos 4-7" expands; "Photos 4-700" is not a run of photos
MAX_CLAIMS = 24  # per photo: captions first, then damage rows, then report sentences
INACTIVE = ("retired", "failed", "duplicate")
CHECKED = ("full", "tag")
OPEN_PRIORITY = 2  # a photo someone opened is checked before the rest of the queue
CONTEXT_BEFORE, CONTEXT_AFTER = 2, 1  # sentences of context a report sentence is read with (claims-v2)

_PHOTO_PREFIX = {"", "P", "PH", "PIC", "IMG"}  # rules/adjuster.photo_key (other session's branch) spells them alike
_REF = re.compile(r"\b([A-Z]{1,3})-?(\d{1,3})\b")
_CAPTION_REF = re.compile(r"\b(?:PHOTO(?:GRAPH)?|PIC(?:TURE)?|IMAGE|IMG)\s*(?:NO\.?\s*|#\s*)?[-:]?\s*([A-Z]{0,3})-?(\d{1,3})\b")
_NUM = r"[A-Z]{0,2}-?\d{1,3}"
_SEP = r"\s*(?:-|–|\bTO\b|\bTHROUGH\b|\bTHRU\b|,|\bAND\b|&)\s*"
_TEXT_REF = re.compile(r"\b(?:PHOTO(?:GRAPH)?S?|PICTURES?|PICS?|IMAGES?)\s*(?:NOS?\.?\s*|#\s*)?[-:]?\s*(" + _NUM + "(?:" + _SEP
                       + _NUM + r")*)\b")
_P_REF = re.compile(r"\bPH?-(\d{1,3})\b")  # "P-03", "PH-3"; the hyphen keeps part numbers like "P3" out
_RANGE = re.compile(r"([A-Z]{0,2})-?(\d{1,3})\s*(?:-|–|\bTO\b|\bTHROUGH\b|\bTHRU\b)\s*([A-Z]{0,2})-?(\d{1,3})")
_ONE = re.compile(r"([A-Z]{0,2})-?(\d{1,3})")
_LIST = re.compile(r"\s*(?:,|\bAND\b|&)\s*")
_SPLIT = re.compile(r"(?i)(?<!\bno\.)(?<!\bnos\.)(?<=[.;!?])\s+|\n")
_FILE_EXT = re.compile(r"\.(?:PNG|JPE?G|GIF|TIFF?|BMP|HEIC|WEBP|PDF|DOCX?|XLSX?|MSG|EML|ZIP)\b")  # "image003.png"


# ---------------------------------------------------------------- photo numbers
def photo_key(letters: str, digits: str) -> str:
    """One spelling for a photo reference: P-01, P1, PH-1 and "Photo 1" are all P1; other prefixes keep theirs."""
    letters = (letters or "").upper()
    return f"{'P' if letters in _PHOTO_PREFIX else letters}{int(digits)}"


def _expand(group: str) -> list[str]:
    keys: list[str] = []
    for part in _LIST.split(group.strip()):
        part = part.strip()
        m = _RANGE.fullmatch(part)
        if m:
            la, a, lb, b = m.groups()
            lb = lb or la
            if photo_key(la, "0") == photo_key(lb, "0") and int(a) <= int(b) <= int(a) + MAX_RANGE:
                keys += [photo_key(la, str(n)) for n in range(int(a), int(b) + 1)]
            else:
                keys += [photo_key(la, a), photo_key(lb, b)]
            continue
        one = _ONE.fullmatch(part)
        if one:
            keys.append(photo_key(*one.groups()))
    return keys


def refs_in(text: str) -> list[tuple[str, int, int]]:
    """The photo references a text makes: (photo key, start, end), in order. A file name is not a reference: an email
    line listing "image003.png" among its attachments cites no photo 3 (28 Nov 2026, a real claim's email header)."""
    up = (text or "").upper()
    out: list[tuple[str, int, int]] = []
    for m in _TEXT_REF.finditer(up):
        if not _FILE_EXT.match(up, m.end()):
            out += [(k, m.start(), m.end()) for k in _expand(m.group(1))]
    for m in _P_REF.finditer(up):
        if not any(a <= m.start() < b for _, a, b in out) and not _FILE_EXT.match(up, m.end()):
            out.append((photo_key("P", m.group(1)), m.start(), m.end()))
    return sorted(out, key=lambda r: r[1])


def photo_keys(doc: Document) -> set[str]:
    """The number a photo carries: a figure's from its caption label, an uploaded photo's from its file name."""
    s = doc.source or {}
    if s.get("channel") == "figure":
        m = _CAPTION_REF.search(str(s.get("caption") or "").upper())
        return {photo_key(*m.groups())} if m else set()
    name = re.sub(r"[_.]", " ", (doc.filename or "").upper())
    m = _CAPTION_REF.search(name) or _REF.search(name)
    return {photo_key(*m.groups())} if m else set()


def _family(doc: Document) -> set[str]:
    """The file a text or photo belongs to: a figure's file, a part's parent file, or the document itself."""
    s = doc.source or {}
    if s.get("channel") == "figure":
        return {s.get("parent_id")} - {None}
    return {doc.id, doc.parent_id} - {None}


# ---------------------------------------------------------------- copies of one picture
_CROP: dict[str, object] = {}


def _crop_hash(doc: Document, compute: bool):
    """imagehash's crop-resistant hash, kept in the photo's meta once computed (a CPU job computes it, never a page
    request)."""
    import imagehash

    if doc.sha256 in _CROP:
        return _CROP[doc.sha256]
    kept = (doc.meta or {}).get("crop_hash")
    h = None
    if kept:
        try:
            h = imagehash.hex_to_multihash(kept)
        except Exception:  # noqa: BLE001 - a malformed value is computed again
            h = None
    if h is None and compute:
        from PIL import Image, ImageOps

        try:
            im = ImageOps.exif_transpose(Image.open(io.BytesIO(storage.abs_path(doc.storage_path).read_bytes())))
            h = imagehash.crop_resistant_hash(im.convert("RGB"))
            doc.meta = {**(doc.meta or {}), "crop_hash": str(h)}
        except Exception:  # noqa: BLE001 - an unreadable image is matched by pHash only
            h = None
    if h is not None:
        _CROP[doc.sha256] = h
    return h


def same_picture(a: Document, b: Document, compute: bool = False) -> str | None:
    """"same" (pHash: same framing), "crop" (a tighter crop of one picture) or None."""
    pa, pb = (a.meta or {}).get("phash"), (b.meta or {}).get("phash")
    if pa and pb and imagecheck.hamming(pa, pb) <= COPY_DISTANCE:
        return "same"
    ha, hb = _crop_hash(a, compute), _crop_hash(b, compute)
    if ha is not None and hb is not None and ha.hash_diff(hb)[0] >= CROP_SEGMENTS:
        return "crop"
    return None


# ---------------------------------------------------------------- texts that describe a photo
@dataclass
class Text:
    kind: str  # caption | report | damage_item
    text: str
    document_id: str | None
    page: int | None
    lines: list[str] = field(default_factory=list)
    bbox: list | None = None
    output_id: str | None = None
    label: str | None = None  # the damage item's id, or the photo number the sentence cites
    # claims-v2: the sentences around a report sentence (two before, one after), so the reader knows what "it" or
    # "the same area" stands for. Not a source: the statement's words are the sentence's own
    context: str = ""
    # claims-v2: a damage-item row's photo keys, from its photo column ("P3, P4" -> ["P3", "P4"]): a row that lists
    # several photos is one unit about all of them (read once, its photos a set), never one unit per photo
    keys: list[str] = field(default_factory=list)

    def source(self) -> dict:
        d = {"kind": self.kind, "document_id": self.document_id, "page": self.page, "lines": self.lines,
             "bbox": self.bbox, "output_id": self.output_id, "label": self.label, "text": self.text[:400]}
        return {k: v for k, v in d.items() if v not in (None, [], "")}


def _union(boxes: list) -> list | None:
    boxes = [b for b in boxes if b]
    if not boxes:
        return None
    return [round(min(b[0] for b in boxes), 4), round(min(b[1] for b in boxes), 4), round(max(b[2] for b in boxes), 4),
            round(max(b[3] for b in boxes), 4)]


def _page_text(lines: list[dict]) -> tuple[str, list[tuple[int, int, dict]]]:
    """A page's lines as one text: a line that wraps (no end mark, and long or followed by lower case) runs on with a
    space, any other line starts a new one. Returns the text and each line's span in it."""
    out, spans = "", []
    for ln in lines:
        t = (ln.get("text") or "").strip()
        if not t:
            continue
        if out:
            prev = out[spans[-1][0]:]
            out += " " if not re.search(r"[.;:!?]$", prev) and (t[:1].islower() or len(prev) > 60) else "\n"
        spans.append((len(out), len(out) + len(t), ln))
        out += t
    return out, spans


def _sentences(text: str) -> list[tuple[int, int]]:
    out, start = [], 0
    for m in _SPLIT.finditer(text):
        if m.start() > start:
            out.append((start, m.start()))
        start = m.end()
    if start < len(text):
        out.append((start, len(text)))
    return out


def _holder(db: Session, doc: Document, page: int, parts: dict[str, list[Document]]) -> Document:
    """The document a page's text is cited as: the part of a split file that holds the page, or the file itself."""
    if doc.id not in parts:
        parts[doc.id] = [k for k in children(db, doc) if k.is_segment and k.status not in INACTIVE]
    return next((k for k in parts[doc.id] if k.page_from <= page <= (k.page_to or k.page_from)), doc)


def _row_text(v: dict) -> str:
    comp, dmg, sev = (str(v.get(k) or "").strip() for k in ("component", "damage_type", "severity"))
    s = f"{dmg} on the {comp}" if dmg and comp else dmg or comp
    return (s + (f", {sev}" if sev else "") + ".") if s else ""


@dataclass
class Group:
    """One picture: its first copy (checked), the other copies, the numbers it carries and the texts about it."""
    primary: Document
    copies: list[tuple[Document, str]] = field(default_factory=list)  # (copy, "same" | "crop")
    keys: set[str] = field(default_factory=set)
    texts: list[Text] = field(default_factory=list)
    own: dict[str, list[Text]] = field(default_factory=dict)  # each copy's own texts (a crop is checked with these)

    @property
    def ids(self) -> list[str]:
        return [self.primary.id] + [d.id for d, _ in self.copies]

    def how(self, doc_id: str) -> str | None:
        return "first" if doc_id == self.primary.id else next((h for d, h in self.copies if d.id == doc_id), None)

    def claims_for(self, doc_id: str | None = None) -> list[pc.Claim]:
        """The claims to check on `doc_id` (the first copy: every copy's texts; a crop: its own)."""
        texts = self.texts if doc_id in (None, self.primary.id) or self.how(doc_id) == "same" else self.own.get(doc_id, [])
        order = {"caption": 0, "damage_item": 1, "report": 2}
        out, seen = [], set()
        for t in sorted(texts, key=lambda t: order.get(t.kind, 3)):
            for c in pc.claims_from_text(t.text, t.source()):
                k = (c.key(), c.source.get("kind"), c.source.get("document_id"), c.source.get("page"), c.quote)
                if k not in seen:
                    seen.add(k)
                    out.append(c)
        return out[:MAX_CLAIMS]

    def fingerprint(self, doc_id: str | None = None) -> str:
        rows = sorted(json.dumps(c.to_dict(), sort_keys=True, default=str) for c in self.claims_for(doc_id))
        return hashlib.sha1("\n".join(rows).encode()).hexdigest()[:16]


@dataclass
class Index:
    groups: list[Group]
    stats: dict
    # photo numbers the file's texts cite that no photo carries ("P-01" in a photo log, the uploads named by content):
    # number -> the texts citing it (context-v1 photo-log pairing, services/photolog.py)
    unlinked: dict[str, list[Text]] = field(default_factory=dict)

    def group_of(self, doc_id: str) -> Group | None:
        return next((g for g in self.groups if doc_id in g.ids), None)


def photos_of(db: Session, claim_id: str) -> list[Document]:
    q = select(Document).where(Document.claim_id == claim_id, Document.kind == "image").order_by(Document.uploaded_at,
                                                                                                 Document.id)
    return [d for d in db.scalars(q) if d.status not in INACTIVE and d.effective_type == "photo" and not d.copies_a_page]


def index(db: Session, claim_id: str, compute: bool = False) -> Index:
    """Every photo of the claim as one picture per group of copies, with the texts that describe it. `compute`: work
    out crop hashes still missing (CPU jobs only; a page request matches copies by what is already stored)."""
    photos = photos_of(db, claim_id)
    # a number a reviewer gave a photo by accepting a photo-log pairing (services/photolog.py, context-v1)
    from app.modules.photos.photolog import accepted_keys

    paired = accepted_keys(db, claim_id)

    def keys_of(d: Document) -> set[str]:
        return photo_keys(d) | ({paired[d.id]} if d.id in paired else set())

    groups: list[Group] = []
    for d in photos:
        g, how = None, None
        for cand in groups:
            how = next((h for h in (same_picture(d, x, compute) for x in [cand.primary] + [c for c, _ in cand.copies])
                        if h), None)
            if how:
                g = cand
                break
        if g is None:
            groups.append(Group(primary=d, keys=set(keys_of(d))))
        else:
            g.copies.append((d, how))
            g.keys |= keys_of(d)
    rank = {d.id: i for i, d in enumerate(photos)}
    for g in groups:  # the copy with the most detail (largest file) is the one checked; ties: the first one filed
        members = [g.primary] + [c for c, _ in g.copies]
        best = max(members, key=lambda m: (m.size or 0, -rank[m.id]))
        if best.id != g.primary.id:
            # each other copy's relation to the one checked; a copy that matched only through another is a crop
            g.copies = [(m, same_picture(m, best, compute) or "crop") for m in members if m.id != best.id]
            g.primary = best
    by_doc = {d.id: g for g in groups for d in [g.primary] + [c for c, _ in g.copies]}
    by_key: dict[str, list[Document]] = {}
    for d in photos:
        for k in keys_of(d):
            by_key.setdefault(k, []).append(d)
    unlinked: dict[str, list[Text]] = {}
    stats = {"photos": len(photos), "distinct": len(groups), "copies": len(photos) - len(groups),
             "texts": {"caption": 0, "report": 0, "damage_item": 0}, "refs_unlinked": 0, "refs_ambiguous": 0,
             "headings_dropped": 0}

    def attach(doc: Document, t: Text) -> None:
        g = by_doc[doc.id]
        if not any(x.kind == t.kind and x.document_id == t.document_id and x.page == t.page and x.text == t.text
                   for x in g.texts):
            g.texts.append(t)
            stats["texts"][t.kind] += 1
        g.own.setdefault(doc.id, [])
        if t not in g.own[doc.id]:
            g.own[doc.id].append(t)

    def link(key: str, family: set[str]) -> list[Document]:
        """The photos a reference names: the one picture that carries the number (however many copies of it), else
        the one in the file the text is in. Two different pictures there, or none: ambiguous, left out."""
        cands = by_key.get(key, [])
        if not cands:
            stats["refs_unlinked"] += 1
            return []
        if len({id(by_doc[p.id]) for p in cands}) == 1:
            return cands
        here = [p for p in cands if _family(p) & family]
        if len({id(by_doc[p.id]) for p in here}) == 1:
            return here
        stats["refs_ambiguous"] += 1
        return []

    # captions, and the lines they sit on (kept out of the report sentences below)
    line_maps: dict[tuple[str, int], dict[str, dict]] = {}
    caption_ids: set[tuple[str, int, str]] = set()
    files: dict[str, Document] = {}
    for d in photos:
        s = d.source or {}
        if s.get("channel") != "figure" or not s.get("parent_id"):
            continue
        for lid in s.get("caption_lines") or []:
            caption_ids.add((s["parent_id"], s.get("page"), lid))
    docs = db.scalars(select(Document).where(Document.claim_id == claim_id, Document.kind != "image")).all()
    parts: dict[str, list[Document]] = {}
    for f in docs:
        if f.status in INACTIVE or f.is_segment:
            continue
        files[f.id] = f
        for p in f.pages:
            lines = [ln for ln in (p.lines or []) if ln.get("id")]
            line_maps[(f.id, p.number)] = {ln["id"]: ln for ln in lines}
            text, spans = _page_text(lines)
            if not text or not _TEXT_REF.search(text.upper()) and not _P_REF.search(text.upper()):
                continue
            holder = _holder(db, f, p.number, parts)
            fam = _family(holder) | {f.id}
            sents = _sentences(text)
            for j, (a, b) in enumerate(sents):
                sent = text[a:b]
                refs = refs_in(sent)
                if not refs:
                    continue
                used = [ln for s0, s1, ln in spans if s0 < b and s1 > a]
                if used and all((f.id, p.number, ln["id"]) in caption_ids for ln in used):
                    continue  # a photo's own caption: read with the photo
                before = " ".join(text[x:y].strip() for x, y in sents[max(0, j - CONTEXT_BEFORE):j])
                after = " ".join(text[x:y].strip() for x, y in sents[j + 1:j + 1 + CONTEXT_AFTER])
                ctx = "\n".join(s for s in (f"Before: {before[-600:]}" if before else "",
                                            f"After: {after[:300]}" if after else "") if s)
                t = Text("report", sent.strip(), holder.id, p.number, [ln["id"] for ln in used],
                         _union([ln.get("bbox") for ln in used]), label=", ".join(dict.fromkeys(k for k, _, _ in refs)),
                         context=ctx)
                for k in dict.fromkeys(k for k, _, _ in refs):
                    hits = link(k, fam)
                    for photo in hits:
                        attach(photo, t)
                    if not by_key.get(k):
                        unlinked.setdefault(k, []).append(t)
    for d in photos:
        s = d.source or {}
        if s.get("channel") != "figure" or not str(s.get("caption") or "").strip():
            continue
        # the caption a reviewer sees: a page heading or footer printed over the photo ("Fire Report", "Photo") is not
        # a caption (photos.shown_caption, as photo-v5 reads it; 28 Nov 2026: 87 of a real claim's 110 linked photos
        # had only a heading as their "text")
        cap, cap_lines, _ = phs.shown_caption(db, s)
        cap = cap.strip()
        if not cap:
            stats["headings_dropped"] += 1
            continue
        lm = line_maps.get((s.get("parent_id"), s.get("page")), {})
        ids = [lid for lid in cap_lines if lid in lm]
        attach(d, Text("caption", cap, s.get("parent_id"), s.get("page"), ids, _union([lm[i].get("bbox") for i in ids])))
    # damage-item rows that cite photos in their photo column
    for r in facts.rows(db, claim_id, "adjuster_report", "damage_items"):
        v = {k: (x or {}).get("value") if isinstance(x, dict) else x for k, x in (r.get("cells") or {}).items()}
        keys = list(dict.fromkeys(photo_key(a, n) for a, n in _REF.findall(str(v.get("photo_refs") or "").upper())))
        text = _row_text(v)
        if not keys or not text:
            continue
        refs = r.get("refs") or []
        row_doc = db.get(Document, r["document_id"])
        fam = _family(row_doc) if row_doc is not None else set()
        t = Text("damage_item", text, r["document_id"], (refs[0] if refs else {}).get("page"),
                 [lid for ref in refs for lid in ref.get("lines") or []], _union([ref.get("bbox") for ref in refs]),
                 output_id=r["output_id"], label=str(v.get("id") or "") or None, keys=keys)
        for k in keys:
            for photo in link(k, fam):
                attach(photo, t)
            if not by_key.get(k):
                unlinked.setdefault(k, []).append(t)
    return Index(groups, stats, unlinked)


# ---------------------------------------------------------------- the check, in the photo job
def latest(db: Session, doc_id: str, output_type: str = "image_observation") -> AIOutput | None:
    return db.scalars(select(AIOutput).where(AIOutput.document_id == doc_id, AIOutput.output_type == output_type,
                                             AIOutput.review_status != "superseded")
                      .order_by(AIOutput.created_at.desc())).first()


def tag_result(data: bytes, model: str, ctx: dict | None) -> dict:
    """The quick tag in photo-v3's result shape: no boxes yet, not sent to review."""
    from app.vision.tasks import photo as ph

    tag, meta = ph.tag_photo(data, model)
    kind = tag["image_kind"]
    return {"is_damage_photo": kind == "damage_photo" and tag["damage_visible"] == "yes", "area": "",
            "subject": tag["subject"], "image_kind": kind, "framing": None, "caption_match": "none", "caption_note": "",
            "context": ctx or None, "image_quality": None, "observations": [], "merged_duplicates": 0,
            "components": [{"name": c, "fully_in_frame": None} for c in tag["components"]], "limitations": [],
            "summary": "", "claims": [], "claims_counts": pc.summary([]), "guardrail_flags": tag["guardrail_flags"],
            "review": bool(tag["guardrail_flags"]), "check": "tag", "tag": tag,
            "meta": {**meta, "postprocess": ph.POSTPROCESS_VERSION, "context_sent": False}}


def _claim_refs(doc: Document, c: dict) -> list[dict]:
    """A claim's evidence: the text lines that make it, the photo with the box the verdict rests on, and for a photo
    printed in a file the same box on that file's page."""
    src = c.get("source") or {}
    refs = [{"document_id": src["document_id"], "page": src.get("page"), "bbox": src.get("bbox"),
             "lines": src.get("lines") or [], "role": "text"}] if src.get("document_id") else []
    box = c.get("box")
    refs.append({"document_id": doc.id, "page": 1, "bbox": box, "role": "photo"})
    s = doc.source or {}
    fb = s.get("bbox")
    if s.get("channel") == "figure" and fb:
        w, h = fb[2] - fb[0], fb[3] - fb[1]
        on_page = [round(fb[0] + box[0] * w, 4), round(fb[1] + box[1] * h, 4), round(fb[0] + box[2] * w, 4),
                   round(fb[1] + box[3] * h, 4)] if box else fb
        refs.append({"document_id": s.get("parent_id"), "page": s.get("page"), "bbox": on_page, "via": "figure",
                     "role": "photo"})
    return refs


def _observation(db: Session, doc: Document, r: dict, extra: dict | None = None) -> AIOutput:
    from app.services import pipeline as pl

    obs = r["observations"]
    conf = round(sum(o["confidence"] for o in obs) / len(obs), 3) if obs else None
    o = AIOutput(id=new_id("AIO"), claim_id=doc.claim_id, stage_key="adjuster", document_id=doc.id,
                 output_type="image_observation", key="photo",
                 content={**{k: v for k, v in r.items() if k != "meta"}, **(extra or {})},
                 source_refs=pl.photo_refs(doc, obs), confidence=conf, model_metadata=pl._meta(r["meta"]),
                 needs_review=bool(r["review"]) and not (extra or {}).get("copy_of"))
    db.add(o)
    return o


def store(db: Session, doc: Document, r: dict, group: Group) -> list[AIOutput]:
    """The photo's outputs: the observation (photo-v3's shape, so the viewer and review queue keep working) and one
    `photo_claim` per claim (PRD 6.1: source refs to the text lines and to the photo and box; the verdict is the
    code's, from the model's answers). Copies framed the same show the first copy's check."""
    from app.services import pipeline as pl

    pl._supersede(db, doc.id, ("image_observation", "photo_claim"))
    copies = [{"document_id": d.id, "how": h} for d, h in group.copies] if group.primary.id == doc.id else []
    first = _observation(db, doc, r, {"copies": copies, "evidence_version": VERSION})
    meta = pl._meta({k: v for k, v in r["meta"].items() if k in ("model", "prompt_version", "claims_version", "calls",
                                                                    "latency_s", "box_format")})
    outs = [first]
    for c in r.get("claims") or []:
        doubtful = c["verdict"] in ("partly_supported", "not_supported")
        o = AIOutput(id=new_id("AIO"), claim_id=doc.claim_id, stage_key="adjuster", document_id=doc.id,
                     output_type="photo_claim", key=f"{c['attribute']}:{c['asserted']}"[:80],
                     content={"version": VERSION, "claims_version": pc.VERSION, "attribute": c["attribute"],
                              "asserted": c["asserted"], "quote": c["quote"], "component": c.get("component"),
                              "damage": c.get("damage") or [], "source": c.get("source") or {},
                              "verdict": c["verdict"], "observed": c.get("observed") or "", "why": c.get("why") or "",
                              "box": c.get("box"), "answers": c.get("answers") or {}, "observation_id": first.id,
                              "copies": copies},
                     source_refs=_claim_refs(doc, c), confidence=None, model_metadata=meta, needs_review=doubtful)
        db.add(o)
        outs.append(o)
    for d, how in group.copies if group.primary.id == doc.id else []:
        if how == "same":
            pl._supersede(db, d.id, ("image_observation", "photo_claim"))
            _observation(db, d, r, {"copy_of": doc.id, "copy_how": how, "claims": [], "evidence_version": VERSION})
            if d.status in ("uploaded", "processing", "needs_review"):
                d.status = "processed"
    return outs


def photo_job(db: Session, job: Job, doc: Document, data: bytes, ctx: dict) -> None:
    """photo-v4 for one photo (pipeline.photo_job hands over here when PHOTO_CHECK=v4)."""
    from app.services import pipeline as pl
    from app.vision.tasks import photo as ph

    payload = job.payload or {}
    ix = index(db, doc.claim_id, compute=True)
    g = ix.group_of(doc.id) or Group(primary=doc)
    how = g.how(doc.id)
    if how == "same":
        first = latest(db, g.primary.id)
        if first is not None and (first.content or {}).get("check") in CHECKED:
            pl._supersede(db, doc.id, ("image_observation", "photo_claim"))
            r = {**first.content, "meta": first.model_metadata or {}}
            _observation(db, doc, r, {"copy_of": g.primary.id, "copy_how": how, "claims": []})
            doc.status = "processed"
            job.message = f"The same photo as {g.primary.filename}: its check is shown"
            db.commit()
            return
    claims = g.claims_for(doc.id)
    prev = latest(db, doc.id)
    prev_c = (prev.content or {}) if prev is not None else {}
    full = bool(payload.get("full")) or bool(claims) or prev_c.get("check") == "full"
    desc = prev_c.get("description") if payload.get("recheck") and prev_c.get("check") == "full" else None
    db.commit()  # no session work during the model calls
    if full:
        r = ph.analyze_photo_v4(data, job.model, context=ctx, claims=claims, desc=desc)
        if desc is not None:
            r["guardrail_flags"] = list(dict.fromkeys((prev_c.get("guardrail_flags") or []) + r["guardrail_flags"]))
        r.update(check="full", claims_fingerprint=g.fingerprint(doc.id))
    else:
        r = tag_result(data, job.model, ctx)
    doc = db.get(Document, job.document_id)
    if doc is None or doc.status in INACTIVE:
        return
    store(db, doc, r, g)
    doc.status = "needs_review" if r["review"] else "processed"
    n = r["claims_counts"]
    job.message = (f"{len(r['observations'])} damage observation(s); {len(r['claims'])} claim(s) from the file's text: "
                   f"{n['supported']} supported, {n['partly_supported']} partly, {n['not_supported']} not, "
                   f"{n['cannot_tell']} cannot tell" if full else
                   f"Quick tag: {r['subject'] or 'photo'}; damage visible: {r['tag']['damage_visible']}")
    audit.record(db, "photo.analyzed", claim_id=doc.claim_id, entity="document", entity_id=doc.id,
                 after={"check": r["check"], "observations": len(r["observations"]), "claims": n,
                        "guardrail_flags": len(r["guardrail_flags"]), "caption_match": r["caption_match"],
                        "copies": len(g.copies) if g.primary.id == doc.id else 0, "reused_description": desc is not None},
                 actor=r["meta"].get("model"))
    enqueue(db, "crosscheck", doc.claim_id, message="Waiting for rule checks")


def queue_check(db: Session, doc: Document, *, full: bool = True, recheck: bool = False,
                priority: int | None = None) -> Job:
    return enqueue(db, "photo", doc.claim_id, doc.id, model=settings.model_photo,
                   payload={"setup": "vision", "full": full, "recheck": recheck},
                   priority=priority if priority is not None else priority_for("photo"),
                   message="Waiting for the photo check")


@handler("evidence")
def evidence_job(db: Session, job: Job) -> None:
    """After a document is read: photos whose describing texts changed since their check are checked again (only the
    new questions; the stored blind description is reused). Photos not checked yet are left to their own job."""
    ix = index(db, job.claim_id, compute=True)
    queued = 0
    for g in ix.groups:
        for d in [g.primary] + [c for c, h in g.copies if h == "crop"]:
            last = latest(db, d.id)
            if last is None:
                continue  # its photo job has not run: it reads the texts when it does
            c = last.content or {}
            if c.get("copy_of"):
                continue
            claims = g.claims_for(d.id)
            if c.get("check") == "full" and c.get("claims_fingerprint") == g.fingerprint(d.id):
                continue
            if c.get("check") != "full" and not claims:
                continue  # nothing describes it: the quick tag (or the photo-v3 analysis) stands
            queue_check(db, d, recheck=c.get("check") == "full")
            queued += 1
    t = ix.stats["texts"]
    job.message = (f"{ix.stats['distinct']} photo(s), {t['caption']} caption(s), {t['report']} report sentence(s), "
                   f"{t['damage_item']} damage row(s); {queued} queued for a check")


def queue_evidence(db: Session, claim_id: str) -> None:
    if settings.photo_check == "v5":  # claims-v2: the claims job finds the photos whose texts changed itself
        from app.services import claims_check

        claims_check.queue(db, claim_id)
        return
    if settings.photo_check == "v4":
        enqueue(db, "evidence", claim_id, priority=priority_for("photo"),
                message="Linking photos to the text that describes them")
