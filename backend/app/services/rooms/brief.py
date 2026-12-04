"""rooms-v1 "what to check" lines (plan A3 part 5, 3 Dec 2026): one plain line per open room flag, written by the text
model (MODEL_BRIEF) from that flag's facts only, under the Bottom line's guards (services/insights.check: every number
and date must be one the facts hold, no forbidden claim, no saving) plus two of its own: the line names no room but the
flag's, and accuses no one. The template line (checks.py `check`) stands until the model's line passes; a line that
fails is kept for audit and never asked for again for the same facts. Rules decide the flags; the model only phrases
the advice."""
from __future__ import annotations

import hashlib
import json
import re

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import new_id
from app.models import OPEN_FINDING, AIOutput, Finding, Job
from app.services import insights, jobs
from app.services.rooms import align
from app.vision import providers

VERSION = "room-check-v1"
OUTPUT = JOB = "room_check"
PRIORITY = 4
CHARS = (20, 260)
SENTENCES = (1, 2)
SYSTEM = ("You write one plain sentence telling a property claim reviewer what to check about one flagged estimate item, "
          "from the facts given and nothing else. Say what to look at in the file or on site to settle the question. "
          "Write every number exactly as the facts write it, and add no number, date, room or item the facts do not "
          "hold. The flag is a question for the reviewer, not a finding: never say the work is wrong, excessive or "
          "unnecessary, never mention fraud, cause or coverage, and never call an amount a saving.")
SCHEMA = {"type": "object", "properties": {"line": {"type": "string"}}, "required": ["line"]}
ACCUSE = re.compile(r"\b(?:excessive\w*|inflat\w*|padd(?:ed|ing)|overbill\w*|overcharg\w*|wrong(?:ly)?|unnecessar\w*|"
                    r"unjustifi\w*|improper\w*|bogus|scam\w*)\b", re.I)


def facts_of(data: dict) -> dict:
    """The flag's facts, as the model sees them: the room, the item, the question, the estimate's lines, the report's
    words, the water category and the template's advice."""
    d = data or {}
    lines = [{"description": l.get("description"),
              "quantity": " ".join(str(x) for x in (l.get("qty"), l.get("unit")) if x not in (None, "")) or None}
             for l in d.get("lines") or []]
    return {"room": (d.get("room") or {}).get("label"), "item": (d.get("item") or "").replace("_", " ") or None,
            "question": d.get("verdict_label"), "estimate_lines": lines,
            "adjuster_report_says": [s.get("text") for s in (d.get("statements") or [])[:3]],
            "water_category": (d.get("water") or {}).get("category"), "advice": d.get("check")}


def facts_hash(f: dict) -> str:
    return hashlib.sha256(json.dumps(f, sort_keys=True, default=str).encode()).hexdigest()[:12]


def key_of(finding_id: str, h: str) -> str:
    return f"{OUTPUT}:{finding_id}:{h}"


def check(text: str, f: dict) -> dict:
    """insights.check's guards (numbers, dates, forbidden claims, saving) at this line's length, plus: no room but the
    flag's, and no accusing word."""
    c = insights.check(text, f, sentences=SENTENCES, chars=CHARS)
    own = align.name_of(f.get("room") or "")
    rooms = sorted({n.label for _, _, n in align.rooms_named(text) if own is None or n.key != own.key})
    accuse = sorted({m.lower() for m in ACCUSE.findall(text or "")})
    return {**c, "ok": c["ok"] and not rooms and not accuse, "other_rooms": rooms, "accusing": accuse}


def write(f: dict, model: str | None = None) -> tuple[str, dict]:
    model = model or settings.model_brief
    prompt = "Facts (JSON):\n" + json.dumps(f, ensure_ascii=False, indent=1) + "\n\nWrite the line."
    data, meta = providers.chat_json(model=model, system=SYSTEM, prompt=prompt, schema=SCHEMA, task="summary",
                                     num_predict=160)
    return " ".join(str((data or {}).get("line") or "").split()), meta


def _open_flags(db: Session, claim_id: str) -> list[Finding]:
    return list(db.scalars(select(Finding).where(Finding.claim_id == claim_id, Finding.code.like("ROOM.%"),
                                                 Finding.status.in_(OPEN_FINDING)).order_by(Finding.id)))


def stored(db: Session, claim_id: str) -> dict[str, AIOutput]:
    """{key: the line stored for those facts}."""
    return {o.key: o for o in db.scalars(select(AIOutput).where(AIOutput.claim_id == claim_id,
                                                                AIOutput.output_type == OUTPUT))}


def due(db: Session, claim_id: str) -> list[tuple[Finding, dict, str]]:
    have = stored(db, claim_id)
    out = []
    for row in _open_flags(db, claim_id):
        f = facts_of(row.data or {})
        h = facts_hash(f)
        if f.get("advice") and key_of(row.id, h) not in have:
            out.append((row, f, h))
    return out


def queue(db: Session, claim_id: str) -> bool:
    """After a rule pass: one room_check job when an open room flag has no line for its current facts."""
    if not settings.rooms or not due(db, claim_id):
        return False
    if db.scalar(select(Job.id).where(Job.claim_id == claim_id, Job.kind == JOB, Job.status.in_(("queued", "running")))):
        return False
    jobs.enqueue(db, JOB, claim_id, model=settings.model_brief, payload={"setup": "text"}, priority=PRIORITY,
                 message="Waiting to phrase what to check for each room flag")
    return True


def line_for(finding_id: str | None, data: dict, cache: dict | None = None) -> dict:
    """The advice a flag shows: the model's line when it passed its checks for these facts, else the template."""
    f = facts_of(data)
    out = {"text": f.get("advice"), "source": "template"}
    if not finding_id or not f.get("advice"):
        return out
    have = cache if cache is not None else {}
    o = have.get(key_of(finding_id, facts_hash(f)))
    if o is not None and (o.content or {}).get("check", {}).get("ok"):
        return {"text": o.content["text"], "source": "ai", "output_id": o.id, "template": out["text"],
                "model": (o.model_metadata or {}).get("model")}
    return out


jobs.LANES.setdefault(JOB, "gpu")


@jobs.handler(JOB)
def room_check_job(db: Session, job: Job) -> None:
    todo = due(db, job.claim_id)
    db.commit()  # no write lock held while the model answers
    ok = n = 0
    try:
        for row, f, h in todo:
            text, meta = write(f, job.model)
            chk = check(text, f)
            db.add(AIOutput(id=new_id("AIO"), claim_id=job.claim_id, stage_key="estimate", document_id=None,
                            output_type=OUTPUT, key=key_of(row.id, h),
                            content={"text": text, "facts": f, "facts_hash": h, "check": chk, "finding_id": row.id,
                                     "version": VERSION},
                            source_refs=(row.source_refs or [])[:2],
                            model_metadata={"provider": meta.get("server"), **insights_meta(meta),
                                            "prompt_version": VERSION},
                            needs_review=False))
            db.commit()
            n += 1
            ok += bool(chk["ok"])
    finally:
        providers.release(job.model or settings.model_brief)
    job.message = f"Phrased {ok} of {n} room flag(s); the template stands for the rest" if n > ok else \
        f"Phrased {n} room flag(s)"


def insights_meta(meta: dict) -> dict:
    from app.vision.providers.ollama import compact

    return {**compact(meta), "model": meta.get("model"), "server": meta.get("server")}
