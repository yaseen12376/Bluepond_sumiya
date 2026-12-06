"""Photo-to-log pairing (context-v1 part D; the user's choice 6 Dec: "AI suggests, reviewer confirms").

A photo log ("P-01: Water stain on the living room ceiling") describes photos that were uploaded under names of their
own, so no number ties an upload to its entry, and the report sentences that cite "Photo 1" reach no picture. For each
uploaded photo with no number, the photo model is asked one multiple-choice question: which entry is about this
photo's scene, or none. Code reads the option probabilities (provider.probe), then hands the entries out in one
assignment over all the claim's unnumbered photos (photolog-v2 = "V1-assign", app/eval/photo_pairing_v2.py): each
entry goes to at most one photo, the one that fits it best overall, so a photo with no entry loses a look-alike entry
to the photo it belongs to. An entry is suggested only above the bars fitted on dev and scored once on held-out photos
(6 Dec: 42 of 43 right, data/eval/context_v1/pairing2_heldout_V1-assign.json). A suggestion is an ai_outputs row
(output_type "suggestion") with source refs to the entry's printed line and the photo; it changes nothing until a
reviewer accepts it.

The claims check keeps the file's words out of its own photo questions (gate G14). This question has to show the
entries, but it asks only which one is about the scene, never whether what an entry says is true.
"""
from __future__ import annotations

import hashlib
import math
import os
import re
import time

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db import new_id
from app.models import AIOutput, Job
from app.services import jobs
from app.services.jobs import enqueue, handler

SIDE = 1024  # the photo check's image size (vision/claim_check.SIDE)
VERSION = "photolog-v2"
NONE = "none"
LETTERS = "ABCDEFGHIJKL"  # never N: the "none" option begins with n
MAX_ENTRIES = len(LETTERS)
JOB = "photo_log"
PREFIX = "photo_log:"  # ai_outputs.key of a suggestion: photo_log:<photo number> ("photo_log:-" when none was made)
# the bars a suggestion must clear, fitted on dev and frozen before the held-out run
# (data/eval/context_v1/pairing2_fit_V1-assign.json): the photo's probability of its assigned entry, and the
# assignment's own margin, p * (1 - exp(-delta)), delta = how much worse (in nats) the best assignment gets without
# that pair
P_MIN = 0.95
MARGIN = 0.45
jobs.LANES.setdefault(JOB, "gpu")


def on() -> bool:
    """PHOTO_PAIRING=on (backend/.env). Off by default: a restart of the live server asks no new questions."""
    return os.environ.get("PHOTO_PAIRING", "off").strip().lower() in ("on", "1", "true", "yes")


_PREFIX = re.compile(r"^\s*(?:photo|picture|image|ph?)[\s-]*\d+\s*[:.\-|]\s*", re.I)
# a photo number where a log row starts: "P-01 |", "PH-3", "Photo 12:" (the evidence index's spellings)
_ROW_KEY = re.compile(r"\b(?:PH?-(\d{1,3})|(?:PHOTO(?:GRAPH)?|PIC(?:TURE)?|IMAGE)\s*(?:NO\.?\s*|#\s*)?(\d{1,3}))\b", re.I)


def own_part(text: str, key: str) -> str:
    """The part of a text about one photo number: from that number to the next one ("P-08 | Office tile ... P-09 |
    Utility room ..." -> the P-08 part). A text citing one number is kept whole."""
    want = int(re.sub(r"\D", "", key) or -1)
    ms = list(_ROW_KEY.finditer(text))
    nums = [int(m.group(1) or m.group(2)) for m in ms]
    if want not in nums:
        return text
    i = nums.index(want)
    row = re.match(r"\s*[|:]", text[ms[i].end():])  # "P-09 | Utility room ...": a log row starts at its number
    if len(set(nums)) < 2 and not row:
        return text  # "Water pooled in the pit (Photo 3)": the whole sentence is about the photo
    start = ms[i].start() if row or i > 0 else 0
    return text[start:ms[i + 1].start() if i + 1 < len(ms) else len(text)]
_PAREN = re.compile(r"\s*\((?:see\s+)?(?:photos?|pictures?|p)[\s-]*\d+(?:\s*(?:,|and|&|-)\s*\d+)*\)", re.I)
_INLINE = re.compile(r"\b(?:photos?|pictures?)\s+\d+(?:\s*(?:,|and|&)\s*\d+)*", re.I)


def entry_text(t: str) -> str:
    """A text as a photo-log entry, its photo number taken out ("P-01: Water stain ..." -> "Water stain ...")."""
    t = _PREFIX.sub("", t)
    t = _PAREN.sub("", t)
    t = _INLINE.sub("the photo", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:1].upper() + t[1:]


_FORBID = 1e6  # the cost of a pair that may not be made (a reviewer rejected it)


def _min_assign(cost: list[list[float]]) -> tuple[list[int], float]:
    """Each row to its own column at the least total cost (Hungarian method with potentials; rows <= columns).
    Returns (the column of each row, the total). Pure Python: the rows here are log entries, at most MAX_ENTRIES."""
    n, m = len(cost), len(cost[0]) if cost else 0
    inf = float("inf")
    u, v, owner, way = [0.0] * (n + 1), [0.0] * (m + 1), [0] * (m + 1), [0] * (m + 1)
    for i in range(1, n + 1):
        owner[0], j0 = i, 0
        minv, used = [inf] * (m + 1), [False] * (m + 1)
        while True:
            used[j0] = True
            i0, delta, j1 = owner[j0], inf, 0
            for j in range(1, m + 1):
                if not used[j]:
                    cur = cost[i0 - 1][j - 1] - u[i0] - v[j]
                    if cur < minv[j]:
                        minv[j], way[j] = cur, j0
                    if minv[j] < delta:
                        delta, j1 = minv[j], j
            for j in range(m + 1):
                if used[j]:
                    u[owner[j]] += delta
                    v[j] -= delta
                else:
                    minv[j] -= delta
            j0 = j1
            if owner[j0] == 0:
                break
        while j0:
            j1 = way[j0]
            owner[j0] = owner[j1]
            j0 = j1
    col = [0] * n
    for j in range(1, m + 1):
        if owner[j]:
            col[owner[j] - 1] = j - 1
    return col, sum(cost[r][col[r]] for r in range(n))


def assign(answers: list[dict | None], p_min: float = P_MIN, margin: float = MARGIN,
           forbid: set[tuple[int, str]] | frozenset = frozenset()) -> list[tuple[str | None, float | None]]:
    """photolog-v2: the entries handed out in one assignment over all the photos (the one with the highest total log
    probability; each photo takes one entry or none, each entry goes to at most one photo; `forbid` holds (photo
    index, letter) pairs a reviewer rejected). A photo's assigned entry is suggested only when its probability is at
    least p_min and the assignment's margin, p * (1 - exp(-delta)), is at least `margin`, delta being how much worse
    the best assignment gets without that pair. Returns (letter or None, that margin) per photo; the same decisions as
    the scored eval (photo_pairing_v2.assign_rows, then photo_pairing.decide)."""
    letters = sorted({k for a in answers for k in (a or {}) if k != NONE})
    n, m = len(answers), len(letters)
    out: list[tuple[str | None, float | None]] = [(None, None)] * n
    if not n or not m:
        return out

    def nll(a: dict | None, k: str) -> float:
        return -math.log(max((a or {}).get(k, 0.0), 1e-9))

    none = [nll(a, NONE) for a in answers]
    # a row per entry; a column per photo (the entry costs that photo's -log p(entry) in place of its -log p(none)),
    # then one "left without a photo" column per entry
    cost = [[_FORBID if (i, k) in forbid else nll(a, k) - none[i] for i, a in enumerate(answers)] + [0.0] * m
            for k in letters]
    cols, total = _min_assign(cost)
    for r, c in enumerate(cols):
        if c >= n or cost[r][c] >= _FORBID:
            continue
        k = letters[r]
        without = [row[:] for row in cost]
        without[r][c] = _FORBID
        delta = _min_assign(without)[1] - total
        pk = (answers[c] or {}).get(k, 0.0)
        am = pk * (1.0 - math.exp(-delta))
        out[c] = (k if pk >= p_min and am >= margin else None, round(am, 4))
    return out


def pairing_question(entries: list[str]) -> tuple[str, list[str]]:
    """The prompt and its options for one photo against a log's entries (at most MAX_ENTRIES)."""
    entries = entries[:MAX_ENTRIES]
    letters = list(LETTERS[:len(entries)])
    listed = "\n".join(f"{k}. {t}" for k, t in zip(letters, entries))
    prompt = ("These are the entries of a claim file's photo log. Each entry is about one photo, but the log does not "
              "say which photo is which, and an entry can be wrong about the damage or condition it describes.\n\n"
              f"{listed}\n\n"
              "Which entry is about the place and the things this photo shows? Answer with its letter. If no entry is "
              "about this photo's scene, answer none.")
    return prompt, letters + [NONE]


# ---------------------------------------------------------------- the claim's photos and log entries
def accepted_keys(db: Session, claim_id: str) -> dict[str, str]:
    """photo document id -> the photo number a reviewer accepted for it. Only accepted pairs link texts to photos."""
    q = select(AIOutput).where(AIOutput.claim_id == claim_id, AIOutput.output_type == "suggestion",
                               AIOutput.key.like(PREFIX + "%"), AIOutput.review_status == "accepted")
    return {o.document_id: o.content["key"] for o in db.scalars(q) if o.document_id and (o.content or {}).get("key")}


def work(db: Session, claim_id: str) -> tuple[list[dict], list]:
    """(entries, photos): the photo numbers the file cites that no photo carries, each with its text (the first,
    shortest citing text), and the photo groups that carry no number."""
    from app.services import evidence as ev

    ix = ev.index(db, claim_id)
    entries = []
    for k, texts in ix.unlinked.items():
        t = min(texts, key=lambda x: _rank(x, k))
        entries.append({"key": k, "text": entry_text(own_part(t.text, k))[:240], "document_id": t.document_id, "page": t.page,
                        "lines": t.lines, "bbox": t.bbox})
    entries.sort(key=lambda e: e["key"])
    photos = [g for g in ix.groups if not g.keys]
    return entries[:MAX_ENTRIES], photos


def _rank(t, key: str) -> tuple:
    """Which text stands for a photo number in the log: its own log row ("P-03 | Stockroom ceiling - stained ..."),
    else a damage row, else a caption, else the fullest report sentence; never a scrap of under three words."""
    part = own_part(t.text, key)
    words = len(entry_text(part).split())
    row = bool(_ROW_KEY.match(part.lstrip())) and bool(re.match(r"\s*[|:]", _ROW_KEY.sub("", part.lstrip(), count=1)))
    cls = 0 if row else 1 if t.kind == "damage_item" else 2 if t.kind == "caption" else 3
    return (words < 3, cls, -min(words, 30))


def fingerprint(entries: list[dict]) -> str:
    return hashlib.sha1("\n".join(f"{e['key']}|{e['text']}" for e in entries).encode()).hexdigest()[:12]


def asked(db: Session, claim_id: str) -> dict[str, AIOutput]:
    """photo document id -> its latest live pairing output (a suggestion or a "none")."""
    q = select(AIOutput).where(AIOutput.claim_id == claim_id, AIOutput.output_type == "suggestion",
                               AIOutput.key.like(PREFIX + "%"), AIOutput.review_status != "superseded").order_by(AIOutput.created_at)
    return {o.document_id: o for o in db.scalars(q) if o.document_id}


def due(db: Session, claim_id: str) -> tuple[list[dict], list]:
    """The photos still to ask against today's entries: not asked yet, or asked against another set of entries and
    not decided by a reviewer."""
    entries, photos = work(db, claim_id)
    if not entries or not photos:
        return entries, []
    fp, prev = fingerprint(entries), asked(db, claim_id)
    todo = []
    for g in photos:
        o = prev.get(g.primary.id)
        if o is None or ((o.content or {}).get("entries_fp") != fp and o.review_status == "unreviewed"):
            todo.append(g)
    return entries, todo


def queue(db: Session, claim_id: str) -> Job | None:
    if not on():
        return None
    _, todo = due(db, claim_id)
    if not todo:
        return None
    from app.config import settings

    return enqueue(db, JOB, claim_id, model=settings.model_photo, payload={"setup": "vision"}, priority=6,
                   message="Waiting to suggest which photo-log entry each unnumbered photo is")


@handler(JOB)
def photo_log_job(db: Session, job: Job) -> None:
    from app.config import settings
    from app.services import audit, storage
    from app.vision.document import image_for_model
    from app.vision.providers.ollama import OllamaProvider

    if not on():
        job.message = "Skipped: photo-log pairing is switched off (PHOTO_PAIRING)"
        return
    entries, todo = due(db, job.claim_id)
    if not todo:
        job.message = "Every unnumbered photo was already asked against the photo log"
        return
    prov, model = OllamaProvider(), settings.model_photo
    prompt, options = pairing_question([e["text"] for e in entries])
    by_letter = dict(zip(options, entries))
    fp, prev = fingerprint(entries), asked(db, job.claim_id)
    answers, metas = [], []
    t0 = time.time()
    for g in todo:
        data, _, _ = image_for_model(storage.abs_path(g.primary.storage_path).read_bytes(), SIDE)
        d, m = prov.probe(model=model, prompt=prompt, options=options, images=[data], task=JOB)
        answers.append(d.get("p") or {})
        metas.append({"provider": "ollama", **m})
    # the claim's other unnumbered photos still open against these same entries take part with their stored answers,
    # so each entry goes to the photo that fits it best across the claim (the eval asks a log's photos together)
    todo_ids = {g.primary.id for g in todo}
    _, photos = work(db, job.claim_id)
    stored = [(g, prev[g.primary.id]) for g in photos if g.primary.id not in todo_ids and g.primary.id in prev
              and prev[g.primary.id].review_status == "unreviewed"
              and (prev[g.primary.id].content or {}).get("entries_fp") == fp and (prev[g.primary.id].content or {}).get("p")]
    pool = list(todo) + [g for g, _ in stored]
    pool_answers = answers + [o.content["p"] for _, o in stored]
    pool_metas = metas + [{**(o.model_metadata or {}), "reassigned_from": o.id} for _, o in stored]
    # a pair a reviewer rejected against these entries is never suggested again
    index = {g.primary.id: i for i, g in enumerate(pool)}
    q = select(AIOutput).where(AIOutput.claim_id == job.claim_id, AIOutput.output_type == "suggestion",
                               AIOutput.key.like(PREFIX + "%"), AIOutput.review_status == "rejected")
    forbid = {(index[o.document_id], o.content["letter"]) for o in db.scalars(q)
              if o.document_id in index and (o.content or {}).get("entries_fp") == fp and (o.content or {}).get("letter")}
    made = changed = 0
    for i, (g, a, (s, am), m) in enumerate(zip(pool, pool_answers, assign(pool_answers, forbid=forbid), pool_metas)):
        old = prev.get(g.primary.id)
        if i >= len(todo) and (old.content or {}).get("letter") == s:
            continue  # a stored answer whose pick stands: its output stays as it is
        if old is not None and old.review_status == "unreviewed":
            db.execute(update(AIOutput).where(AIOutput.id == old.id).values(review_status="superseded"))
        changed += i >= len(todo)
        e = by_letter.get(s) if s else None
        content = {"kind": "photo_log_pair", "key": e["key"] if e else None, "entry": e["text"] if e else None,
                   "p": a, "letter": s, "assign_margin": am, "options": {k: v["key"] for k, v in by_letter.items()},
                   "entries_fp": fp, "version": VERSION, "th": {"P_MIN": P_MIN, "MARGIN": MARGIN, "rule": "assignment"}}
        refs = ([{"document_id": e["document_id"], "page": e["page"], "lines": e["lines"], "bbox": e["bbox"], "role": "text"}]
                if e else []) + [{"document_id": g.primary.id, "page": 1, "role": "photo"}]
        o = AIOutput(id=new_id("AIO"), claim_id=job.claim_id, stage_key="adjuster", document_id=g.primary.id,
                     output_type="suggestion", key=PREFIX + (e["key"] if e else "-"), content=content, source_refs=refs,
                     confidence=a.get(s) if s else None, model_metadata=m, needs_review=bool(e), review_status="unreviewed")
        db.add(o)
        if e:
            made += 1
            audit.record(db, "photo_log.suggested", claim_id=job.claim_id, entity="ai_output", entity_id=o.id,
                         actor="system", model=model, rule_version=VERSION,
                         after={"photo": g.primary.id, "key": e["key"], "p": a.get(s), "assign_margin": am},
                         source_ref=refs[0])
    job.message = (f"{made} photo(s) given a suggested photo-log entry for review: {len(todo)} asked, {changed} earlier "
                   f"answer(s) re-assigned ({len(entries)} entries, {time.time() - t0:.0f}s)")
