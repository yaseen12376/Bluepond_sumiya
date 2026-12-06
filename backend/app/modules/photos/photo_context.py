"""Photo context (photo-context-v1, 6 Dec 2026): the Photos tab, simple and in context.

The user (6 Dec): "the photo section should be simple: the photo, what the AI said the damage is, and matching text
damage from the document fetched intelligently and contextually, so it is easy for the reviewer to understand the whole
picture first to get context, then match them according to text from same or different documents."

- story(): what happened, from the documents. The loss type, date and place the extracted fields give (each with its
  page), and up to three sentences of the file's narratives that say how it happened, word for word. Rules only. The
  cause is the documents' words, quoted and attributed to their document, never the app's own conclusion.
- statements(): every damage or repair statement the claim's documents make, word for word with its source (document,
  page, line ids): report, FNOL, incident and correspondence sentences; estimate lines (their room from rooms-v1's
  estimate reader, else the room heading printed above the line); damage-inventory rows; and captions that describe
  something ("jpg jpg" describes nothing).
- For each damaged spot of a photo (a box of its photo reading), the statements about the same surface and the same
  kind of damage: by words (a damage word of the same family, or the work a document does for that damage: soot ->
  clean, seal/prime; char -> R&R; water -> drying, extraction ...) or by meaning (bge-m3 cosine >= MEANING, the user's
  settled bar; cached vectors only on a page view, the photo_context job computes the missing ones on the CPU). The
  texts that cite the photo come first, then the texts about the photo's room, then the rest of the claim.
- The match label is the code's, from the photo reading, never a model's, and only where a document ties the text to
  the photo or its room (its caption, a photo-log line naming its file, the same room): "matches" (the close-up check
  confirmed the spot, or a reviewer accepted the photo), "fits_unconfirmed" (it could not). A sentence from elsewhere
  in the claim is "maybe" (shown for the reviewer to weigh, no verdict); "photo_only" when no text says it. Held out
  6 Dec (CLM-90009, blind judge): broad words ("water damage"), "-free" and "found nothing" negations, repair lines
  from another room and report sentences linked by figure number ("Images 5-8") were wrong far more often than right,
  so none of them makes a match. Photo readings describe visible damage only: nothing here concludes cause, coverage
  or safety.

PHOTO_CONTEXT=on turns it on (read at call time: off by default, and pinned off in tests). The job stores each result
as an ai_outputs row (output_type photo_context) with the quoted texts as its source_refs."""
from __future__ import annotations

import hashlib
import logging
import os
import re
import time
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import AIOutput, Claim, Correction, Document, Job, Page
from app.services import descriptions as ds
from app.services import evidence as ev
from app.services import facts
from app.services import photos as photo_svc
from app.services.jobs import LANES, enqueue, handler
from app.vision import photo_claims as pc
from app.vision.schemas import DOC_LABELS

log = logging.getLogger("photo_context")

VERSION = "photo-context-v1"
OUTPUT = "photo_context"
JOB = "photo_context"
LANES.setdefault(JOB, "cpu")  # rules and CPU vectors only: never the GPU lane
MEANING = 0.80  # bge-m3 cosine a match by meaning must reach (the user's settled bar, 24 Nov)
MAX_QUOTE = 240
QUOTES = 3  # per spot: the best first, the rest folded
STORY_QUOTES = 3
LETTERS = "ABCDEFGHIJKL"
TEXT_TYPES = ("adjuster_report", "engineering_report", "fnol", "correspondence", "other", "supporting_report",
              "statement_of_loss")
LABELS = {"matches": "Matches", "fits_unconfirmed": "Fits, not confirmed close up",
          "maybe": "Possibly, room not given", "photo_only": "No document ties a text to it"}


def on() -> bool:
    """PHOTO_CONTEXT=on (backend/.env), read at call time."""
    return os.environ.get("PHOTO_CONTEXT", "off").strip().lower() in ("on", "1", "true", "yes")


# ---------------------------------------------------------------- words (own map; services/terms.py may replace it)
# the work a document does or prices, by family
WORK_WORDS: list[tuple[str, str]] = [
    (r"r\s?&\s?r|r and r|remove (?:and|&) replace|replac\w*|tear[- ]?(?:out|off)|torn out|demo(?:lish\w*|lition)?\b|"
     r"flood ?cuts?", "replace"),
    (r"remov\w*|detach\w*|discard\w*|dispos\w*", "remove"),
    (r"clean\w*|hepa|wash\w*|scrub\w*|wip(?:e|ed|ing)\b|deodori[sz]\w*|thermal fog\w*|ozone|sanitiz\w*|"
     r"soot (?:sponge|removal)", "clean"),
    (r"seal(?:er|ed|ing|s)?\b|prim(?:e|er|ed|ing)\b|stain[- ]?block\w*|shellac|kilz|pva", "seal"),
    (r"(?:re)?paint(?:s|ed|ing)?\b", "paint"),
    (r"dry\b|dried|drying|dehu\w*|air movers?|desiccant", "dry"),
    (r"extract(?:ion|ed|ing)?\b|water removal|pump(?:ed|ing)? out", "extract"),
    (r"anti-?microbial|biocide|remediat\w*|encapsulat\w*|mou?ld treat\w*", "treat"),
    (r"haul\w*|debris removal|dumpster", "haul"),
    (r"repair\w*|patch\w*|skim\w*|re-?tap\w*", "repair"),
]
_WORK = [(re.compile(r"\b(?:" + rx + r")", re.I), v) for rx, v in WORK_WORDS]
# the work that answers each kind of visible damage: enough, with the same surface, to tie a text to the spot
WORK_FOR: dict[str, set[str]] = {
    "soot_smoke_staining": {"clean", "seal"},
    "burn_char": {"replace", "remove"},
    "water_staining": {"seal", "paint"},
    "delamination_peeling": {"seal", "paint", "repair"},
    "wet_saturated_material": {"dry", "extract", "replace", "remove"},
    "standing_water": {"extract", "dry"},
    "swelling_warping": {"replace", "remove"},
    "possible_microbial_growth": {"treat"},
    "cracking": {"repair", "replace"},
    "sagging_collapse": {"replace", "repair"},
    "broken_shattered": {"replace", "repair"},
    "missing_material": {"replace", "repair"},
    "debris": {"clean", "haul"},
    "rust_corrosion": {"replace", "clean"},
}
# estimate items (rooms-v1's estimate reader) -> photo parts
ITEM_PART = {"vinyl_floor": "floor", "carpet": "floor", "pad": "floor", "tile_floor": "floor", "wood_floor": "floor",
             "laminate": "floor", "floor": "floor", "drywall": "wall", "wall": "wall", "ceiling": "ceiling",
             "ceiling_tile": "ceiling", "baseboard": "baseboard_trim", "trim": "baseboard_trim", "door": "door",
             "window": "window", "cabinet": "cabinet_counter", "countertop": "cabinet_counter", "light": "fixture"}
CAUSE = re.compile(r"\b(?:caus\w*|due to|result(?:ed|ing)? (?:from|in)|origin\w*|start(?:ed|ing)?|ignit\w*|overheat\w*|"
                   r"short(?:ed)? ?circuit\w*|spark\w*|burst|broke|fail(?:ed|ure)?|leak\w*|overflow\w*|backed up|"
                   r"sprinklers?|suppress\w*|extinguish\w*|lightning|storm|wind|hail|flood\w*|freez\w*|frozen|"
                   r"discovered|found|noticed|activated|alarm|smoke|fire|water|pipe|roof)\b", re.I)
EVENT = re.compile(r"\b(?:fire|water|smoke|pipe|leak|storm|wind|hail|flood|sprinkler|burst|roof|lightning)\b", re.I)
NOT_STORY = re.compile(r"\b(?:coverage|covered|policy|deductible|exclu\w*|liab\w*|subrogat\w*|reserve|premium|insurer|"
                       r"indemn\w*|payment|invoice|estimate|scope|compared|supplement\w*|recommend\w*|amount)\b|"
                       r"\$\s?\d", re.I)
STRONG_CAUSE = re.compile(r"\b(?:caus\w*|due to|origin\w*|ignit\w*|overheat\w*|short(?:ed)? ?circuit\w*|spark\w*|burst|"
                          r"broke|fail(?:ed|ure)?|leak\w*|overflow\w*|backed up|sprinklers?|suppress\w*|extinguish\w*|"
                          r"lightning|storm|wind|hail|flood\w*|freez\w*|frozen)\b", re.I)
PRE_EXISTING = re.compile(r"\b(?:pre-?existing|prior (?:damage|loss|leak)|old (?:dry )?stain\w*|long[- ]term|"
                          r"before the (?:loss|date))", re.I)
GENERIC = {"room", "rooms", "area", "areas", "floor", "level", "the", "of", "and", "main", "1st", "2nd", "3rd", "first",
           "second", "third", "subroom", "continued", "unit", "store", "shop", "building", "bldg", "general", "side",
           "north", "south", "east", "west", "upper", "lower", "back", "front", "rear", "left", "right", "interior",
           "exterior", "a", "an", "at", "in", "on", "to", "llc", "inc", "ltd", "co", "corp", "company"}


def work_of(text: str) -> set[str]:
    out = set()
    for rx, v in _WORK:
        for m in rx.finditer(text or ""):
            if not pc._negated(text, m.start()):
                out.add(v)
    return out


def parts_of(text: str) -> set[str]:
    """The photo parts a text names; drywall on its own is the wall (as photo_claims has it)."""
    hits = pc._hits(pc._COMP, text or "")
    parts = {h[2] for h in hits if h[2] != pc.MATERIAL}
    return parts or ({"wall"} if hits else set())


def damage_of(text: str) -> tuple[set[str], set[str]]:
    """(damage types a text says are there, damage types it says are not there)."""
    yes, no = set(), set()
    for a, _, dtypes in pc._hits(pc._DMG, text or ""):
        (no if pc._negated(text, a) else yes).update(dtypes)
    return yes, no


def place_tokens(label: str | None) -> frozenset[str]:
    words = re.findall(r"[a-z][a-z']+|\d+", (label or "").lower().replace("_", " "))
    return frozenset(w.rstrip("s") if len(w) > 4 and w.endswith("s") else w for w in words if w not in GENERIC)


def same_place(a: str | None, b: str | None) -> bool:
    if not a or not b:
        return False
    if ds.area_key(a) == ds.area_key(b):
        return True
    return bool(place_tokens(a) & place_tokens(b))


def clip(text: str, at: int | None = None, limit: int = MAX_QUOTE) -> str:
    """The text, word for word, cut to `limit` characters around position `at` with an ellipsis where it was cut."""
    t = " ".join((text or "").split())
    if len(t) <= limit:
        return t
    at = len(t) // 2 if at is None else max(0, min(at, len(t)))
    a = max(0, min(at - limit // 3, len(t) - limit))
    b = min(len(t), a + limit)
    a = t.rfind(" ", 0, a + 1) + 1 if a else 0
    b = t.find(" ", b) if b < len(t) and t.find(" ", b) != -1 else len(t)
    return ("…" if a else "") + t[a:b].strip() + ("…" if b < len(t) else "")


# Words that name one or two damage kinds ("stained" -> water or soot staining). A broad word ("water damage", "damaged")
# names six or more and says nothing a photo can show on its own: held out 6 Dec, "extensive water damage to the walls,
# ceilings, and flooring" beside a peeling or a sooty wall was judged right 1 time in 10.
SPECIFIC_WORDS = [(re.compile(r"\b(?:" + rx + r")", re.I), dts) for rx, dts in pc.DAMAGE_WORDS if len(dts) <= 2]
# "stain-free", "water spot- and streak- free", "free of stains": none there
FREE_OF = re.compile(r"\b(?:[a-z]+-?\s*(?:,|and|or)\s*)*[a-z]+-\s*free\b|\b[a-z]+\s+free\b(?!\s+of)|\bfree\s+(?:of|from)\s+"
                     r"(?:[a-z]+\s*(?:,|and|or)?\s*){1,4}", re.I)


# ---------------------------------------------------------------- what the documents say
@dataclass
class Statement:
    kind: str  # report | estimate_line | inventory | caption
    document_id: str
    doc_type: str | None
    page: int | None
    text: str  # word for word, as printed (clipped)
    lines: list[str] = field(default_factory=list)
    bbox: list | None = None
    place: str | None = None  # the area or room it is about, as printed
    place_how: str | None = None  # own | sentence before | estimate room | heading above | location
    parts: set[str] = field(default_factory=set)
    damage: set[str] = field(default_factory=set)
    negated: set[str] = field(default_factory=set)
    work: set[str] = field(default_factory=set)
    pairs: set[tuple] = field(default_factory=set)  # (part or None, damage type) the text says is there
    not_pairs: set[tuple] = field(default_factory=set)  # ... and says is not there ("no mould on the ceiling")
    output_id: str | None = None
    label: str | None = None  # the estimate line's number, the inventory id
    order: int = 0
    names_photos: set[str] = field(default_factory=set)  # photo documents it names by file name (a photo log)
    specific: set[str] = field(default_factory=set)  # damage kinds a specific word names ("stained"; not "water damage")

    @property
    def key(self) -> str:
        return hashlib.sha1(f"{self.kind}|{self.document_id}|{self.page}|{','.join(self.lines)}|{self.output_id}|"
                            f"{self.text}".encode()).hexdigest()[:12]

    def refs(self) -> list[dict]:
        r = {"document_id": self.document_id, "page": self.page, "bbox": self.bbox, "lines": self.lines,
             "output_id": self.output_id}
        return [{k: v for k, v in r.items() if v not in (None, [], "")}]

    @property
    def describes(self) -> bool:
        return bool(self.parts and (self.damage or self.negated or self.work))

    def read_words(self, text: str | None = None, ctx=None):
        """Parts, damage and the part each damage word is said of (descriptions.sentence_mentions: "ceiling stained,
        wall base swollen" stains the ceiling and swells the wall), and the work it does. Returns the context the
        sentence leaves for the next one of its paragraph."""
        t = text if text is not None else self.text
        ms, nxt = ds.sentence_mentions(t, {"kind": "report", "document_id": self.document_id, "doc_type": self.doc_type},
                                       ctx)
        for m in ms:
            for d in m.damage:
                (self.pairs if m.present else self.not_pairs).add((m.component, d))
            if m.component:
                self.parts.add(m.component)
            if m.present:
                self.damage.update(m.damage)
            else:
                self.negated.update(m.damage)
        self.parts |= parts_of(ds._mask(t, ds.areas_in(t)))
        self.work |= work_of(t)
        bare = FREE_OF.sub(" ", t)  # "water spot- and streak- free" says there is none
        self.specific |= {d for rx, dts in SPECIFIC_WORDS if rx.search(bare) for d in dts}
        return nxt, ms


_ROW_NO = re.compile(r"^\s*\d{1,4}[.)]\s+")
_CONTINUED = re.compile(r"(?i)^\s*continued\s*[-–—:]\s*(.+?)\s*$")
_SUBROOM = re.compile(r"(?i)^\s*sub-?room\s*:\s*(.+?)\s*(?:\(\d+\))?\s*$")


def _heading_rooms(pages: dict[tuple[str, int], list[dict]]) -> dict[tuple[str, int, str], str]:
    """{(document, page, line id): the room printed above it} for estimate pages: "CONTINUED - Bridal Shop Floor",
    "Fitting Room | Height: 10'", carried on across pages in page order."""
    out: dict[tuple[str, int, str], str] = {}
    from app.modules.rooms import est_side

    for did in sorted({d for d, _ in pages}):
        current = None
        for n in sorted(p for d, p in pages if d == did):
            lines = pages[(did, n)]
            texts = [(ln.get("text") or "").strip() for ln in lines]
            for i, ln in enumerate(lines):
                t = texts[i]
                m = _CONTINUED.match(t)
                nxt = texts[i + 1] if i + 1 < len(texts) else ""
                if m and len(m.group(1)) <= 48:
                    current = m.group(1)
                elif (re.match(r"(?i)^\s*(?:ceiling\s+)?height\s*:", nxt) and 0 < len(t) <= 40
                      and not _SUBROOM.match(t) and not est_side._MONEY.search(t)):
                    current = t
                elif est_side.TOTALS_NAME.match(t) and not est_side.SINGLE_TOTAL.match(t):
                    out[(did, n, ln.get("id"))] = current
                    current = None
                    continue
                if ln.get("id") and current:
                    out[(did, n, ln["id"])] = current
    return out


def _pages(db: Session, doc_ids) -> dict[tuple[str, int], list[dict]]:
    out: dict[tuple[str, int], list[dict]] = {}
    ids = [i for i in doc_ids if i]
    for k in range(0, len(ids), 200):
        for p in db.scalars(select(Page).where(Page.document_id.in_(ids[k:k + 200]))):
            out[(p.document_id, p.number)] = [ln for ln in (p.lines or []) if isinstance(ln, dict) and ln.get("id")]
    return out


_CELL_SKIP = re.compile(r"^\s*(?:[-$(]?\s*[\d,]+(?:\.\d+)?\s*\)?\s*%?\s*(?:sf|lf|ea|hr|sy|sq|cy|day|days|wk|mo)?|"
                        r"(?:sf|lf|ea|hr|sy|sq|cy|each|units?|n/?a|-+)|[a-z]{0,3}[-.]?\d{1,4}[a-z]?|\d{1,2}/\d{1,2}/\d{2,4})\s*$",
                        re.I)


def cells_text(text: str) -> str:
    """A table row's words without its numbers, units, codes and amounts ("8. Clean the walls and ceiling - Light |
    17,573. SF | 0.00 | 0.40 ..." -> "Clean the walls and ceiling - Light"): the description cells, word for word."""
    cells = [c.strip() for c in (text or "").split("|")]
    keep = [c for c in cells if c and not _CELL_SKIP.match(c) and re.search(r"[A-Za-z]{3}", c)]
    return _ROW_NO.sub("", " ".join(keep)).strip()


def _printed(pages, refs: list[dict]) -> tuple[str, list[str], int | None, str | None]:
    """The description words of a table row's own lines, the line ids, the page and the document."""
    for r in refs or []:
        did, n, ids = r.get("document_id"), r.get("page"), list(r.get("lines") or [])
        lines = [ln for ln in pages.get((did, n), []) if ln.get("id") in ids]
        if lines:
            return " ".join(t for t in (cells_text(ln.get("text") or "") for ln in lines) if t), ids, n, did
    r = (refs or [{}])[0]
    return "", list(r.get("lines") or []), r.get("page"), r.get("document_id")


def _estimate_statements(db: Session, claim: Claim, docs: dict[str, Document]) -> list[Statement]:
    from app.modules.rooms import est_side
    from app.services.rules import estimate as est

    out: list[Statement] = []
    v = est.current_version(db, claim)
    if v is None:
        return out
    v = est.effective(db, claim.id, v)
    doc = v["document"]
    pages = _pages(db, {doc.id, doc.parent_id})
    by_number = {n: ls for (d, n), ls in pages.items() if d == doc.id}
    e = est_side.read(v, by_number)
    heads = _heading_rooms(pages)
    for l in e.get("lines") or []:
        if l.get("excluded"):
            continue
        refs = l.get("refs") or []
        text, ids, page, did = _printed(pages, refs)
        text = text or (l.get("description") or "").strip()
        if not text:
            continue
        room = l.get("room")
        place, how = (room.label, "estimate room") if room is not None else (None, None)
        if place is None:
            place = next((heads.get((did or doc.id, page, i)) for i in ids if heads.get((did or doc.id, page, i))), None)
            how = "heading above" if place else None
        d = docs.get(did or doc.id)
        st = Statement("estimate_line", did or doc.id, d.effective_type if d else "estimate", page, text[:600], ids,
                       ev._union([r.get("bbox") for r in refs]), place, how, output_id=l.get("output_id"),
                       label=str(l.get("code") or "") or None)
        st.read_words()
        st.parts |= {q for x in (l.get("surfaces") or []) for q in [ITEM_PART.get(x, x)] if q in pc.COMPONENT_LABEL}
        st.work = _ops(l) or st.work
        out.append(st)
    return out


def _ops(line: dict) -> set[str]:
    ops = {str(o) for o in (line.get("ops") or [])}
    return {o for o in ops if o in {"replace", "remove", "clean", "seal", "paint", "repair", "dry", "extract", "treat",
                                    "haul"}}


def page_text(lines: list[dict]) -> tuple[str, list[tuple[int, int, dict]]]:
    """evidence._page_text, except that a table row (a line with cells) starts a statement of its own: the rows of a
    photo log ("2 | ceiling_sheetrock_peeling.jpg | Operatory ceiling, paint peeling") are one statement each, not one
    run-on sentence across rows. A line without cells after it still runs on ("Description | On the morning ... from a"
    / "burst supply pipe ...")."""
    out, spans = "", []
    for ln in lines:
        t = (ln.get("text") or "").strip()
        if not t:
            continue
        if out:
            prev = out[spans[-1][0]:]
            row = " | " in t
            run_on = not re.search(r"[.;:!?]$", prev) and (t[:1].islower() or len(prev) > 60)
            out += ds.NEWLINE if row or not run_on else " "
        spans.append((len(out), len(out) + len(t), ln))
        out += t
    return out, spans


_LEAD = re.compile(r"^\s*(?:description|narrative|remarks?|comments?|notes?|details?|summary|loss description|"
                   r"description of (?:the )?loss(?: and damage)?)\s*:?\s+", re.I)
CHECKBOX = re.compile(r"\[\s*[xX✓ ]?\s*\]")


def _report_statements(db: Session, claim_id: str, docs: dict[str, Document], table_lines: set) -> list[Statement]:
    out: list[Statement] = []
    parts: dict[str, list[Document]] = {}
    for f in docs.values():
        if f.status in ev.INACTIVE or f.is_segment or f.kind == "image":
            continue
        for p in f.pages:
            holder = ev._holder(db, f, p.number, parts)
            if holder.effective_type not in TEXT_TYPES:
                continue
            lines = [ln for ln in (p.lines or []) if isinstance(ln, dict) and ln.get("id")
                     and (f.id, p.number, ln["id"]) not in table_lines and (holder.id, p.number, ln["id"]) not in table_lines]
            text, spans = page_text(lines)
            text = text.replace(" | ", "   ")  # a form's cell edge (same length: the line spans still hold)
            ctx = None
            prev_end = 0
            for a, b in ds.sentences(text):
                if ds.NEWLINE in text[prev_end:a]:
                    ctx = None  # a new paragraph: its area is its own
                prev_end = b
                raw = text[a:b]
                sent = " ".join(_LEAD.sub("", raw).split())
                if len(sent) < 12:
                    continue
                st = Statement("report", holder.id, holder.effective_type, p.number, sent[:600])
                before = ctx.area if ctx is not None else None
                ctx, ms = st.read_words(sent, ctx)
                own = ds.areas_in(sent)
                area = (own[0][2], own[0][3]) if own else before
                if not (st.parts or st.damage or st.negated or CAUSE.search(sent)):
                    continue
                used = [ln for s0, s1, ln in spans if s0 < b and s1 > a]
                st.lines = [ln["id"] for ln in used]
                st.bbox = ev._union([ln.get("bbox") for ln in used])
                st.place = area[1] if area else None
                st.place_how = ("own" if own else "sentence before") if area else None
                out.append(st)
    return out


def _inventory_statements(db: Session, claim_id: str, docs, table_lines: set, pages_cache: dict) -> list[Statement]:
    out: list[Statement] = []
    for r in facts.rows(db, claim_id, "adjuster_report", "damage_items"):
        v = {k: (x or {}).get("value") if isinstance(x, dict) else x for k, x in (r.get("cells") or {}).items()}
        refs = r.get("refs") or []
        for x in refs:
            for lid in x.get("lines") or []:
                table_lines.add((x.get("document_id"), x.get("page"), lid))
        missing = {x.get("document_id") for x in refs} - {d for d, _ in pages_cache}
        if missing:
            pages_cache.update(_pages(db, missing))
        printed, ids, page, did = _printed(pages_cache, refs)
        loc = str(v.get("location") or "").strip()
        row = ev._row_text(v)
        text = printed or (f"{loc}: {row}" if loc else row)
        if not text.strip():
            continue
        area, label = ds.area_of_location(loc)
        st = Statement("inventory", did or r["document_id"], "adjuster_report", page, text[:600], ids,
                       ev._union([x.get("bbox") for x in refs]), label or loc or None, "location" if loc else None,
                       output_id=r["output_id"], label=str(v.get("id") or "") or None)
        for m in ds.row_mentions(v, {"kind": "damage_item", "document_id": st.document_id, "doc_type": "adjuster_report"}):
            for d in m.damage:
                (st.pairs if m.present else st.not_pairs).add((m.component, d))
            if m.component:
                st.parts.add(m.component)
            (st.damage if m.present else st.negated).update(m.damage)
        st.parts |= parts_of(str(v.get("component") or ""))
        st.work |= work_of(text)
        out.append(st)
    return out


# ---------------------------------------------------------------- the claim, read once per change
@dataclass
class Read:
    statements: list[Statement]
    links: dict[str, set[str]]  # photo document id -> keys of the statements that cite it (caption, row, sentence)
    story: dict
    seconds: float


_CACHE: dict[str, tuple[tuple, Read]] = {}


def _stamp(db: Session, claim_id: str) -> tuple:
    a = db.execute(select(func.count(AIOutput.id), func.max(AIOutput.created_at)).where(AIOutput.claim_id == claim_id)).one()
    c = db.execute(select(func.count(Correction.id), func.max(Correction.id)).where(Correction.claim_id == claim_id)).one()
    d = db.execute(select(func.count(Document.id), func.max(Document.uploaded_at)).where(Document.claim_id == claim_id)).one()
    s = db.execute(select(func.group_concat(Document.status)).where(Document.claim_id == claim_id)).scalar()
    return tuple(a) + tuple(c) + tuple(d) + (hashlib.sha1((s or "").encode()).hexdigest()[:8],)


def read(db: Session, claim_id: str) -> Read:
    stamp = _stamp(db, claim_id)
    hit = _CACHE.get(claim_id)
    if hit and hit[0] == stamp:
        return hit[1]
    t0 = time.time()
    claim = db.get(Claim, claim_id)
    docs = {d.id: d for d in db.scalars(select(Document).where(Document.claim_id == claim_id))}
    table_lines: set = set()
    pages_cache: dict = {}
    inv = _inventory_statements(db, claim_id, docs, table_lines, pages_cache)
    rep = _report_statements(db, claim_id, docs, table_lines)
    try:
        est_lines = _estimate_statements(db, claim, docs)
    except Exception:  # noqa: BLE001 - an estimate the rooms reader cannot read leaves its lines out, not the tab
        log.exception("estimate lines for %s", claim_id)
        est_lines = []
    statements = inv + rep + est_lines
    links: dict[str, set[str]] = {}
    ix = ev.index(db, claim_id)
    by_output = {s.output_id: s for s in statements if s.kind == "inventory" and s.output_id}
    for g in ix.groups:
        keys: set[str] = set()
        for t in g.texts:
            if t.kind == "caption":
                st = Statement("caption", t.document_id, docs[t.document_id].effective_type if t.document_id in docs
                               else None, t.page, " ".join(t.text.split())[:600], list(t.lines), t.bbox)
                for a, b in ds.sentences(t.text):
                    st.read_words(t.text[a:b])
                hits = ds.areas_in(t.text)
                if hits:
                    st.place, st.place_how = hits[0][3], "own"
                if st.parts or st.damage or st.negated or hits or _says_something(t.text):  # "jpg jpg" is nothing
                    statements.append(st)
                    keys.add(st.key)
            elif t.kind == "damage_item" and t.output_id in by_output:
                keys.add(by_output[t.output_id].key)
            # not a report sentence linked by its figure number: held out 6 Dec, "(Images 5-8)" and "Image 21" across
            # three reports' enclosures tied sentences to photos they do not show (68 of 90 did not fit the photo)
        for d in g.ids:
            links[d] = keys
    by_name = _photo_names(docs)
    for i, s in enumerate(statements):
        s.order = i
        low = s.text.lower()
        for rx, did in by_name:
            if rx.search(low):
                s.names_photos.add(did)
                links.setdefault(did, set()).add(s.key)
    r = Read(statements, links, story(db, claim, docs, [s for s in statements if s.kind == "report"]),
             round(time.time() - t0, 3))
    _CACHE[claim_id] = (stamp, r)
    return r


_EMPTY_WORDS = re.compile(r"\b(?:jpe?g|png|heic|gif|bmp|tiff?|photo|photos|image|images|picture|pic|img|dsc|figure|"
                          r"fig|page|attached|attachment|documents?)\b", re.I)


def _names_something(text: str) -> bool:
    """A caption with at least one real word left once file types and "photo" are set aside."""
    return bool(re.search(r"[A-Za-z]{3,}", _EMPTY_WORDS.sub(" ", text or "")))


def _says_something(text: str) -> bool:
    """A caption that says something of the photo with no part, damage or room word: three real words or more, not a
    page heading in capitals ("SUBROGATION", "Fire Report" are the page's, held out 6 Dec)."""
    words = re.findall(r"[A-Za-z]{2,}", _EMPTY_WORDS.sub(" ", text or ""))
    return _names_something(text) and len(words) >= 3 and not (text or "").isupper()


def _photo_names(docs: dict[str, Document]) -> list[tuple[re.Pattern, str]]:
    """How a text names each photo of the claim by its file name: "ceiling_water_damage.jpg", or its stem when the
    stem is distinctive (5+ characters with a letter); never "2" or "IMG_1"."""
    out = []
    for d in docs.values():
        if d.kind != "image" or not d.filename or (d.source or {}).get("channel") == "figure":
            continue
        name = d.filename.lower()
        stem = re.sub(r"\.[a-z0-9]{2,5}$", "", name)
        alts = [re.escape(name)]
        if len(stem) >= 5 and re.search(r"[a-z]{3}", stem) and not re.fullmatch(r"(?:img|dsc|photo|image|pic)[\W_]*\d+", stem):
            alts.append(re.escape(stem))
        out.append((re.compile(r"(?<![\w-])(?:" + "|".join(alts) + r")(?![\w-])"), d.id))
    return out


# ---------------------------------------------------------------- what happened
def _fact(f: dict | None, docs: dict[str, Document]) -> dict | None:
    if not f or f.get("value") in (None, "", []):
        return None
    refs = f.get("refs") or []
    did = refs[0].get("document_id") if refs else f.get("document_id")
    d = docs.get(did or "")
    return {"value": str(f.get("value")), "refs": refs[:2], "document_id": did, "document": d.filename if d else None,
            "doc_type_label": DOC_LABELS.get(d.effective_type or "", None) if d else None,
            "page": refs[0].get("page") if refs else None}


def _when(v: str) -> str:
    try:
        d = date.fromisoformat(v[:10])
        return f"{d.day} {d.strftime('%B %Y')}"
    except ValueError:
        return v


def story(db: Session, claim: Claim, docs: dict[str, Document], sentences: list[Statement]) -> dict:
    """The facts the extracted fields give, then the narrative sentences that say how it happened, word for word."""
    order = ("fnol", "adjuster_report", "engineering_report", "supporting_report", "estimate")
    got: dict[str, dict] = {}
    for dt in order:
        for name, f in facts.fields(db, claim.id, dt).items():
            got.setdefault(name, f)
    what = _fact(got.get("loss_type"), docs) or _fact(got.get("cause_of_loss"), docs)
    if what is None and claim.loss_type:
        what = {"value": claim.loss_type, "refs": [], "document": None, "page": None}
    when = _fact(got.get("date_of_loss"), docs)
    if when is None and claim.loss_date:
        when = {"value": str(claim.loss_date), "refs": [], "document": None, "page": None}
    if when:
        when = {**when, "value": _when(when["value"])}
    where = _fact(got.get("loss_location"), docs) or _fact(got.get("property_address"), docs)
    if where is None and claim.property_address:
        where = {"value": claim.property_address, "refs": [], "document": None, "page": None}
    cause = _fact(got.get("cause_of_loss"), docs)
    if cause and what and cause["value"] == what["value"]:
        cause = None
    # narrative sentences: the event and how it happened, in the documents' words (early pages, the first notice and
    # incident reports first); never one about coverage, money or the policy
    scored = []
    for s in sentences:
        words = len(s.text.split())
        if not 7 <= words <= 70 or NOT_STORY.search(s.text) or not EVENT.search(s.text) or CHECKBOX.search(s.text):
            continue
        hits = {m.group(0).lower() for m in CAUSE.finditer(s.text)}
        strong = {m.group(0).lower() for m in STRONG_CAUSE.finditer(s.text)}
        if len(hits) < 2 or not strong:
            continue
        rank = (len(hits) + 2 * len(strong) + (2 if s.doc_type == "fnol" else 0) + (1 if (s.page or 9) <= 2 else 0)
                - (s.page or 1) * 0.05)
        scored.append((rank, s))
    picked: list[Statement] = []
    for _, s in sorted(scored, key=lambda x: -x[0]):
        if len(picked) >= STORY_QUOTES:
            break
        if any(_overlap(s.text, p.text) > 0.6 for p in picked):
            continue
        picked.append(s)
    picked.sort(key=lambda s: s.order)
    names = {d.id: d.filename for d in docs.values()}
    return {"what": what, "when": when, "where": where, "cause": cause,
            "quotes": [quote_view(s, names, at=0) for s in picked],
            "place_words": sorted(set().union(*(place_tokens(" ".join(re.findall(r"\b[A-Z][a-zA-Z]{2,}\b", s.text)))
                                                for s in picked)) if picked else [])}


def _overlap(a: str, b: str) -> float:
    wa, wb = set(a.lower().split()), set(b.lower().split())
    return len(wa & wb) / max(1, min(len(wa), len(wb)))


def quote_view(s: Statement, names: dict[str, str], *, at: int | None = None, focus: str | None = None) -> dict:
    """A statement as the screen shows it: word for word, cut to MAX_QUOTE characters around `at`, else around the
    first word of `focus` (the spot's part) it contains."""
    if at is None and focus:
        words = [rx for rx, c in pc.COMPONENT_WORDS if c == focus]
        m = re.search(r"\b(?:" + "|".join(words) + r")", s.text, re.I) if words else None
        at = m.start() if m else 0
    return {"key": s.key, "kind": s.kind, "text": clip(s.text, at if at is not None else 0), "document_id": s.document_id,
            "document": names.get(s.document_id), "doc_type": s.doc_type,
            "doc_type_label": DOC_LABELS.get(s.doc_type or "", None), "page": s.page, "place": s.place,
            "label": s.label, "refs": s.refs()}


# ---------------------------------------------------------------- photos
def spot_words(o: dict) -> str:
    return f"{pc.DAMAGE_LABEL.get(o.get('damage_type') or '', 'damage')} on the " \
           f"{pc.COMPONENT_LABEL.get(o.get('component') or '', (o.get('component') or 'surface').replace('_', ' '))}"


def spot_text(o: dict) -> str:
    """What the meaning match compares: the spot in words, then the reading's own description of it."""
    d = (o.get("description") or "").strip()
    return f"{spot_words(o)}: {d}" if d else spot_words(o)


def _panels(content: dict) -> dict[int, dict]:
    ps = content.get("panels") or []
    if len(ps) > 1:
        return {i + 1: {"k": i + 1, "letter": LETTERS[i], "name": p.get("name"), "group": p.get("group")}
                for i, p in enumerate(ps[:len(LETTERS)])}
    seen = sorted({o.get("panel") for o in content.get("observations") or [] if o.get("panel")})
    return {k: {"k": k, "letter": LETTERS[i], "name": None, "group": None} for i, k in enumerate(seen[:len(LETTERS)])} \
        if len(seen) > 1 else {}


def _room_of(db: Session, doc: Document) -> tuple[str | None, str | None]:
    """The room the documents give a photo (rooms-v1's room_photo reading: its caption, an inventory row or report
    sentence citing it, or the estimate heading above it)."""
    o = db.scalars(select(AIOutput).where(AIOutput.document_id == doc.id, AIOutput.output_type == "room_photo",
                                          AIOutput.review_status != "superseded")).first()
    room = ((o.content or {}).get("room") or {}) if o is not None else {}
    if room.get("label") and room.get("how") not in (None, "none"):
        return room["label"], str(room.get("how"))
    return None, None


@dataclass
class Spot:
    idx: list[int]
    panel: int | None
    component: str
    damage: str
    severity: str | None
    check: str | None
    words: str
    text: str


def spots_of(content: dict, review_status: str, gone: set[int]) -> list[Spot]:
    """One spot per marked area (one per panel, part and damage type), never one a reviewer set aside; none on a photo
    a reviewer said shows no damage."""
    if review_status in ("rejected", "superseded"):
        return []
    out: dict[tuple, Spot] = {}
    for i, o in enumerate(content.get("observations") or []):
        if i in gone or not o.get("component") or not o.get("damage_type"):
            continue
        k = (o.get("panel"), o["component"], o["damage_type"])
        if k in out:
            s = out[k]
            s.idx.append(i)
            if o.get("check") in (None, "kept"):
                s.check = o.get("check")
            if photo_svc.SEVERITY.get(o.get("severity") or "", 0) > photo_svc.SEVERITY.get(s.severity or "", 0):
                s.severity = o.get("severity")
            continue
        out[k] = Spot([i], o.get("panel"), o["component"], o["damage_type"], o.get("severity"), o.get("check"),
                      spot_words(o), spot_text(o))
    return list(out.values())


TIER = {"cited": 3, "same room": 2, "best fit": 2, "claim": 1}
TIED = ("cited", "same room")  # a document ties the text to the photo or its room


def _fits(sp: Spot, s: Statement, cited: bool = False) -> str | None:
    """How a statement says what a spot shows. "words": it says this damage, in a specific word, of this part (a text
    that names the photo too: held out 6 Dec, a caption with no part, "Water pooling on top of elevator car", is not
    the wall the spot marks); or it is an estimate line or inventory row that does on this part the work that answers
    this damage (soot -> clean or seal; char -> R&R). "not": it says this damage is not there. Else None. `cited` is
    kept for the callers: a text that names the photo meets the same test."""
    fam = _family(sp.damage)
    said = {(c, d) for c, d in s.pairs if d in fam and d in s.specific}
    if any(c == sp.component for c, _ in said):
        return "words"
    if any(c == sp.component for c, d in s.not_pairs if d in fam):
        return "not"
    if (s.kind in ("estimate_line", "inventory") and sp.component in s.parts and not said
            and s.work & WORK_FOR.get(sp.damage, set())):
        return "work"
    return None


def _tier(s: Statement, cited: set[str], place: str | None, place_how: str | None, photo: str | None = None) -> str | None:
    if s.key in cited:
        return "cited"
    if s.names_photos and photo not in s.names_photos:
        return None  # a photo log line about another photo
    if place:
        if s.place and same_place(s.place, place):
            return "best fit" if place_how == "best fit" else "same room"
        if s.place and place_how != "best fit":
            return None  # about another room
    return "claim"


def match_photo(content: dict, review_status: str, gone: set[int], statements: list[Statement], cited: set[str],
                place: str | None, place_how: str | None, vec=None, photo: str | None = None) -> list[dict]:
    """The rows of one photo: one per damaged spot with the statements that say it, best first, and one per damage a
    text citing the photo names that the reading did not mark."""
    accepted = review_status in ("accepted", "corrected")
    spots = spots_of(content, review_status, gone)
    rows = []
    pool = [s for s in statements if s.describes or s.key in cited]
    vpool = vec.pool([s.text for s in pool]) if vec else None
    for sp in spots:
        cands = []
        for s in pool:
            tier = _tier(s, cited, place, place_how, photo)
            if tier is None:
                continue
            how = _fits(sp, s, tier == "cited")
            # held out 6 Dec: "says it is not there" read negations too loosely ("inspected for corrosion and found
            # nothing" counted as corrosion), and a repair line from another or no named room fitted 4 times in 39
            if how is None or how == "not" or (how == "work" and tier not in ("cited", "same room")):
                continue
            score = (TIER[tier] * 10 + (3 if how == "words" else 2) + (0.5 if s.kind != "estimate_line" else 0)
                     - (5 if PRE_EXISTING.search(s.text) else 0))
            cands.append((score, s, how, None, tier))
        if vec and vpool is not None and vec.has(sp.text):
            got = {id(c[1]) for c in cands}
            sims = vpool.m @ vec.vec[ds_clean(sp.text)] if vpool.m is not None else []
            for j, sim in zip(vpool.idx, sims):
                s = pool[j]
                if id(s) in got or float(sim) < MEANING:
                    continue
                tier = _tier(s, cited, place, place_how, photo)
                if tier not in ("cited", "same room"):  # unproven (it added no quote on the held-out claims)
                    continue
                cands.append((TIER[tier] * 10 + 2.5 - (5 if PRE_EXISTING.search(s.text) else 0), s, "meaning",
                              round(float(sim), 3), tier))
        cands.sort(key=lambda c: (-c[0], c[1].order))
        picked, texts = [], set()
        for c in cands:
            if c[1].text in texts:
                continue
            texts.add(c[1].text)
            picked.append(c)
            if len(picked) >= QUOTES:
                break
        confirmed = sp.check in (None, "kept") or accepted
        # a verdict only where a document ties the text to this photo or its room (a caption, a photo-log line, the
        # same room); a sentence from elsewhere in the claim is shown for the reviewer to weigh, without one (held out
        # 6 Dec: 13 of 19 such sentences were about the spot, short of the 9 in 10 a verdict needs)
        picked.sort(key=lambda c: (c[4] not in TIED, -c[0], c[1].order))
        tied = any(c[4] in TIED for c in picked)
        label = ("matches" if confirmed else "fits_unconfirmed") if tied else "maybe" if picked else "photo_only"
        rows.append({"spot": {"observations": sp.idx, "panel": sp.panel, "component": sp.component,
                              "damage": sp.damage, "severity": sp.severity, "check": sp.check, "words": sp.words,
                              "confirmed": confirmed},
                     "quotes": [{"statement": c[1], "how": c[2], "score": c[3], "tier": c[4]} for c in picked],
                     "label": label})
    # No "not seen in the photo" rows: held out 6 Dec, 4 of 90 were right (negations read as damage, and report
    # sentences citing "Images 5-8" linked to the wrong photos). A text that names the photo is shown as it is
    # (build's "named"), without a verdict.
    return rows


def _family(d: str) -> set[str]:
    """The damage types the same words cover: "stains" are water or soot staining; the water family is one."""
    fam = {d}
    for _, dtypes in pc.DAMAGE_WORDS:
        if d in dtypes and len(dtypes) <= 2:
            fam |= set(dtypes)
    return fam


def ds_clean(text: str) -> str:
    from app.services.rules import semantic

    return semantic.clean(text)


def _best_fit(content: dict, review_status: str, gone: set[int], statements: list[Statement], words: list[str]) -> str | None:
    """The room whose statements say the most of what the photo shows (a photo whose room no document gives). The
    story's names ("Azaria Bridal") break ties toward the room they name ("Bridal Shop Floor"). None when no room
    stands out."""
    spots = spots_of(content, review_status, gone)
    if not spots:
        return None
    score: dict[str, float] = {}
    label: dict[str, str] = {}
    for s in statements:
        if not s.place or not s.describes or s.names_photos or PRE_EXISTING.search(s.text):
            continue
        k = " ".join(sorted(place_tokens(s.place))) or ds.area_key(s.place)
        hit = sum(1 for sp in spots if _fits(sp, s) in ("words", "work"))
        if hit:
            score[k] = score.get(k, 0) + hit
            label.setdefault(k, s.place)
    if not score:
        return None
    want = set(words)
    for k in score:
        if want & set(k.split()):
            score[k] += 0.5 * max(score.values())
    best = sorted(score.items(), key=lambda x: -x[1])
    if len(best) > 1 and best[1][1] >= best[0][1] * 0.95:
        return None
    return label[best[0][0]]


def build(db: Session, claim_id: str, *, compute: bool = False) -> dict:
    """The Photos tab's context: the story, then each photo's rows (GET /claims/{id}/photo-context)."""
    t0 = time.time()
    r = read(db, claim_id)
    names = {d.id: d.filename for d in db.scalars(select(Document).where(Document.claim_id == claim_id))}
    docs = {d.id: d for d in db.scalars(select(Document).where(Document.claim_id == claim_id, Document.kind == "image"))}
    outs = {o.document_id: o for o in db.scalars(select(AIOutput).where(
        AIOutput.claim_id == claim_id, AIOutput.output_type == "image_observation", AIOutput.review_status != "superseded"))}
    gone = photo_svc.dismissed(db, [o.id for o in outs.values()])
    vec = _vectors(db, r, outs, compute)
    words = r.story.get("place_words") or []
    photos: dict[str, dict] = {}
    used: set[str] = set()
    for did, o in outs.items():
        d = docs.get(did)
        if d is None or d.effective_type != "photo":
            continue
        c = o.content or {}
        g = gone.get(o.id, set())
        cited = r.links.get(did, set())
        place, how = _room_of(db, d)
        if place is None:
            for s in r.statements:
                if s.key in cited and s.place:
                    place, how = s.place, "cited"
                    break
        named, said = [], set()
        for s in sorted((s for s in r.statements if s.key in cited), key=lambda s: (s.kind != "caption", s.order)):
            if s.text.lower() not in said:  # a caption printed twice is named once
                said.add(s.text.lower())
                named.append(s)
        if place is None and not named:
            place = _best_fit(c, o.review_status, g, r.statements, words)
            how = "best fit" if place else None
        rows = match_photo(c, o.review_status, g, r.statements, cited, place, how, vec, did)
        for row in rows:
            for q in row["quotes"]:
                used.add(q["statement"].key)
        labels = [row["label"] for row in rows]
        status = ("decide" if any(x in ("fits_unconfirmed", "maybe") for x in labels)
                  else "match" if "matches" in labels else "none")
        photos[did] = {"output_id": o.id, "place": {"label": place, "how": how}, "panels": list(_panels(c).values()),
                       "status": status, "rows": [_row_view(x, names, _panels(c)) for x in rows],
                       "named": [quote_view(s, names) for s in named[:2]],
                       "cited": len(cited)}
    told = {q["key"] for q in r.story.get("quotes") or []}
    missing = _unphotographed(r.statements, used, told, names)
    counts = {"match": sum(p["status"] == "match" for p in photos.values()),
              "decide": sum(p["status"] == "decide" for p in photos.values()),
              "unphotographed": len(missing)}
    return {"enabled": True, "version": VERSION, "story": {k: v for k, v in r.story.items() if k != "place_words"},
            "counts": counts, "unphotographed": missing[:40], "photos": photos,
            "meaning": vec.info() if vec is not None else {"threshold": MEANING, "mode": "off"},
            "stats": {"statements": len(r.statements), "read_seconds": r.seconds,
                      "seconds": round(time.time() - t0, 3)}}


def _row_view(row: dict, names: dict[str, str], panels: dict[int, dict]) -> dict:
    sp = row.get("spot")
    if sp is not None:
        p = panels.get(sp.get("panel") or 0)
        sp = {**sp, "letter": p["letter"] if p else None,
              "part_label": pc.COMPONENT_LABEL.get(sp["component"], sp["component"]),
              "damage_label": pc.DAMAGE_LABEL.get(sp["damage"], sp["damage"])}
    return {"spot": sp, "label": row["label"], "label_text": LABELS[row["label"]], "says": row.get("says"),
            "quotes": [{**quote_view(q["statement"], names, focus=(row.get("spot") or {}).get("component")),
                        "how": q["how"], "score": q["score"], "tier": q["tier"]} for q in row["quotes"]]}


# "removed" reads as missing material; in a report it is mostly work done ("Equipment removed: 21 Sep")
MISSING = re.compile(r"\b(?:missing|gone|torn (?:off|away)|blown (?:off|away)|detached|fell|fallen)\b", re.I)


def _unphotographed(statements: list[Statement], used: set[str], told: set[str], names: dict[str, str]) -> list[dict]:
    """Damage or repair a document states, by place and part, that no photo's row quotes: one entry per place and part
    (its first statement), in document order. Not a photo log line that names a photo of the claim (that photo is its
    picture), not a sentence the story card already quotes, and a report sentence only when it names damage (a line
    like "Equipment removed" is work, not damage to photograph)."""
    covered = {(ds.area_key(statements_place(s)), p) for s in statements if s.key in used for p in s.parts}
    seen: dict[tuple, dict] = {}
    for s in statements:
        if s.kind not in ("estimate_line", "report", "inventory") or not s.parts or s.names_photos or s.key in told:
            continue
        damage = s.damage if s.kind != "report" or MISSING.search(s.text) else s.damage - {"missing_material"}
        if not (damage or (s.kind != "report" and (s.work - {"haul"}))):
            continue
        for p in sorted(s.parts):
            k = (ds.area_key(statements_place(s)), p)
            if k in covered or k in seen:
                continue
            seen[k] = {**quote_view(s, names, focus=p), "part": p, "part_label": pc.COMPONENT_LABEL.get(p, p)}
    return list(seen.values())


def statements_place(s: Statement) -> str:
    return s.place or ""


# ---------------------------------------------------------------- meaning (bge-m3, cached vectors)
def _texts(r: Read, outs: dict[str, AIOutput]) -> list[str]:
    spots = [spot_text(o) for out in outs.values() for o in (out.content or {}).get("observations") or []
             if o.get("component") and o.get("damage_type")]
    return spots + [s.text for s in r.statements if s.describes]


def _vectors(db: Session, r: Read, outs: dict[str, AIOutput], compute: bool):
    from app.services.rules import semantic

    if semantic.mode() == "off":
        return None
    return semantic.Vectors(db, _texts(r, outs), compute=compute)


def missing_vectors(db: Session, claim_id: str) -> int:
    from app.services.rules import semantic

    if semantic.mode() != "on":
        return 0
    r = read(db, claim_id)
    outs = {o.document_id: o for o in db.scalars(select(AIOutput).where(
        AIOutput.claim_id == claim_id, AIOutput.output_type == "image_observation", AIOutput.review_status != "superseded"))}
    if not outs:
        return 0
    return semantic.Vectors(db, _texts(r, outs)).missing


def current(db: Session, claim_id: str) -> AIOutput | None:
    return db.scalars(select(AIOutput).where(AIOutput.claim_id == claim_id, AIOutput.output_type == OUTPUT,
                                             AIOutput.review_status != "superseded")
                      .order_by(AIOutput.created_at.desc())).first()


def needs_job(db: Session, claim_id: str, res: dict) -> bool:
    """The stored result (ai_outputs) is missing, from another version, or no longer what the screen shows, or a
    text still has no vector. Not again within 10 minutes of a failed run."""
    from datetime import timedelta

    from app.db import now

    last = current(db, claim_id)
    c = (last.content or {}) if last is not None else {}
    if c.get("version") == VERSION and c.get("counts") == res.get("counts") and not missing_vectors(db, claim_id):
        return False
    failed = db.scalars(select(Job).where(Job.claim_id == claim_id, Job.kind == JOB, Job.status == "failed")
                        .order_by(Job.id.desc())).first()
    return not (failed is not None and failed.finished_at is not None
                and failed.finished_at > now() - timedelta(minutes=10))


def queue(db: Session, claim_id: str) -> Job | None:
    """The CPU job that computes the missing vectors and stores the result, unless one is waiting or running."""
    busy = db.scalars(select(Job).where(Job.claim_id == claim_id, Job.kind == JOB,
                                        Job.status.in_(("queued", "running")))).first()
    if busy is not None:
        return busy
    return enqueue(db, JOB, claim_id, priority=8, message="Matching photos to the documents")


@handler(JOB)
def context_job(db: Session, job: Job) -> None:
    from app.services import audit

    if not on():
        job.message = "Photo context is switched off"
        return
    res = build(db, job.claim_id, compute=True)
    db.query(AIOutput).filter(AIOutput.claim_id == job.claim_id, AIOutput.output_type == OUTPUT,
                              AIOutput.review_status != "superseded").update({"review_status": "superseded"})
    refs, seen = [], set()
    for p in res["photos"].values():
        for row in p["rows"]:
            for q in row["quotes"]:
                for ref in q["refs"]:
                    k = (ref.get("document_id"), ref.get("page"), tuple(ref.get("lines") or []))
                    if k not in seen and len(refs) < 400:
                        seen.add(k)
                        refs.append(ref)
    from app.db import new_id

    meaning = res.get("meaning") or {}
    db.add(AIOutput(id=new_id("AIO"), claim_id=job.claim_id, stage_key="adjuster", document_id=None,
                    output_type=OUTPUT, key=f"{OUTPUT}:{VERSION}",
                    content={"version": VERSION, "counts": res["counts"],
                             "photos": {k: {"status": v["status"], "place": v["place"],
                                            "rows": [{"spot": (x["spot"] or {}).get("observations"), "label": x["label"],
                                                      "quotes": [{"key": q["key"], "how": q["how"], "score": q["score"],
                                                                  "tier": q["tier"]} for q in x["quotes"]]}
                                                     for x in v["rows"]]}
                                        for k, v in res["photos"].items()}},
                    source_refs=refs, confidence=None, needs_review=False,
                    model_metadata={"provider": "ollama", "model": meaning.get("model"), "threshold": MEANING,
                                    "embed": meaning, "version": VERSION}))
    audit.record(db, "photo.context_built", claim_id=job.claim_id, entity="claim", entity_id=job.claim_id,
                 after={"version": VERSION, **res["counts"], "vectors": meaning.get("with_vector"),
                        "computed": meaning.get("computed")}, actor="photo_context", model=meaning.get("model"))
    job.message = (f"{res['counts']['match']} photos match the texts, {res['counts']['decide']} to decide; "
                   f"{meaning.get('computed') or 0} new vectors")[:300]
