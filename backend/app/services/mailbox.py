"""Mail intake (PRD v2.1 §7.1): a background poller over a watched folder of .eml files (backend/data/inbox) and,
when IMAP_HOST is set, an IMAP mailbox. Settings are read from the environment here:

  MAILBOX_POLL=off          do not start the thread (POST /api/intake/scan still works)
  MAILBOX_POLL_SECONDS=60   poll interval
  MAILBOX_DIR=...           watched folder (default backend/data/inbox)
  IMAP_HOST, IMAP_PORT=993, IMAP_USER, IMAP_FOLDER=INBOX
  IMAP_PASSWORD             basic auth (many providers no longer allow it)
  IMAP_OAUTH_TOKEN          XOAUTH2 bearer token (Gmail and Microsoft 365 need OAuth)

Every email is kept as an intake source record (intake_items). One known claim number -> the email is attached to that
claim (its attachments are filed when the email is read, each on its own) and the claim is submitted; no number,
several, or an unknown one -> the Ambiguous Intake queue. Nothing is attached on a weak match. Duplicates are found by
Message-ID, file hash and attachment hashes, and ignored with an audit event."""
from __future__ import annotations

import hashlib
import imaplib
import logging
import os
import shutil
import threading
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal, new_id, now
from app.intake import claimno, mail
from app.models import Claim, IntakeItem
from app.services import audit, intake, storage

log = logging.getLogger("mailbox")
_lock = threading.Lock()  # one poll at a time (the thread and "Check inbox now")
_stop = threading.Event()
_thread: threading.Thread | None = None
STATE: dict = {"last_run": None, "last_result": None, "last_error": None, "totals": {}, "runs": 0}


def inbox_dir() -> Path:
    return Path(os.environ.get("MAILBOX_DIR") or (settings.data_dir / "inbox"))


def imap_on() -> bool:
    return bool(os.environ.get("IMAP_HOST"))


def status() -> dict:
    return {"folder": str(inbox_dir()), "folder_waiting": len(list(inbox_dir().glob("*.eml"))) if inbox_dir().exists() else 0,
            "imap": {"enabled": imap_on(), "host": os.environ.get("IMAP_HOST") or None,
                     "folder": os.environ.get("IMAP_FOLDER", "INBOX"),
                     "auth": "oauth" if os.environ.get("IMAP_OAUTH_TOKEN") else "password" if os.environ.get("IMAP_PASSWORD") else None},
            "running": bool(_thread and _thread.is_alive()), "interval_seconds": _interval(), **STATE}


def _interval() -> int:
    try:
        return max(5, int(os.environ.get("MAILBOX_POLL_SECONDS", "60")))
    except ValueError:
        return 60


# ---------- one email ----------

def _known(db: Session):
    return lambda cid: (c := db.get(Claim, cid)) is not None and c.removed_at is None


def _received(h: dict) -> datetime | None:
    try:
        d = parsedate_to_datetime(h["date"]) if h.get("date") and " " in h["date"] else datetime.fromisoformat(h["date"])
        return d.replace(tzinfo=None)
    except (TypeError, ValueError):
        return None


def process_email(db: Session, data: bytes, *, channel: str = "folder", name: str = "message.eml") -> dict:
    """File or queue one raw email. Returns {outcome: attached|ambiguous|duplicate|failed, ...}; never raises for a bad
    email (it is reported as failed) and never attaches one to a claim it only weakly matches."""
    sha = hashlib.sha256(data).hexdigest()
    try:
        if not intake.looks_like_email(data):
            raise intake.Unsupported("not an email message")
        parsed = mail.parse(data)
    except Exception as e:  # noqa: BLE001
        audit.record(db, "intake.email_failed", entity="intake_item", entity_id=sha[:12], after={"file": name, "sha256": sha},
                     reason=f"{type(e).__name__}: {e}"[:300], actor="intake")
        db.commit()
        return {"outcome": "failed", "file": name, "reason": str(e)[:200]}
    h = parsed.headers
    mid = h.get("message_id") or f"sha:{sha}"
    atts = [{"filename": a.filename, "size": len(a.data), "mime": a.content_type, "sha256": hashlib.sha256(a.data).hexdigest()}
            for a in parsed.attachments if not a.inline]
    # duplicates: same Message-ID, same file, or every attachment already seen on an earlier email
    prior = list(db.scalars(select(IntakeItem).where(IntakeItem.status != "failed")))
    why = None
    if any(p.message_id == mid for p in prior):
        why = "same Message-ID"
    elif any(p.sha256 == sha for p in prior):
        why = "identical email file"
    elif atts:
        seen = {a["sha256"] for p in prior for a in (p.attachments or []) if a.get("sha256")}
        if all(a["sha256"] in seen for a in atts):
            why = "every attachment was already received"
    if why:
        audit.record(db, "intake.duplicate_ignored", entity="intake_item", entity_id=mid[:60],
                     after={"subject": h.get("subject"), "from": h.get("from"), "sha256": sha, "attachments": len(atts)},
                     reason=f"Duplicate email ignored: {why}", actor="intake")
        db.commit()
        return {"outcome": "duplicate", "file": name, "reason": why}

    known = _known(db)
    sources = [("subject", h.get("subject") or ""), ("body", parsed.body)]
    for a in parsed.attachments:
        sources.append(("filename", a.filename))
        sources.append(("attachment", claimno.pdf_text(a.data)))
    cands = claimno.find(sources, known)
    claim_id, why_not = claimno.decide(cands)
    _, rel = storage.save_original(data, name)
    item = IntakeItem(id=new_id("INT"), channel=channel, status="ambiguous", reason=why_not, message_id=mid, sha256=sha,
                      sender=h.get("from"), recipients=", ".join(x for x in (h.get("to"), h.get("cc")) if x) or None,
                      subject=(h.get("subject") or "")[:500], received_at=_received(h), body_excerpt=parsed.body[:1500],
                      attachments=atts, candidates=cands, storage_path=rel)
    db.add(item)
    db.flush()
    claim = db.get(Claim, claim_id) if claim_id else None
    if claim is not None and claim.locked:
        claim, why_not = None, f"{claim_id} is closed and locked"
        item.reason = why_not
    if claim is None:
        audit.record(db, "intake.email_ambiguous", entity="intake_item", entity_id=item.id, after={
            "subject": item.subject, "from": item.sender, "candidates": [c["claim_id"] for c in cands]}, reason=why_not,
            actor="intake")
        db.commit()
        return {"outcome": "ambiguous", "file": name, "item_id": item.id, "reason": why_not}
    doc = intake.item_file(db, item, claim, None)
    item.status, item.claim_id, item.document_id, item.decided_at = "attached", claim.id, doc.id, now()
    item.reason = None
    audit.record(db, "intake.email_attached", claim_id=claim.id, entity="intake_item", entity_id=item.id,
                 after={"document_id": doc.id, "subject": item.subject, "from": item.sender, "found_in": cands[0]["where"],
                        "attachments": len(atts)}, reason=f"One claim number ({claim.id}) found in the {cands[0]['where']}",
                 actor="intake")
    submitted = intake.auto_submit(db, claim, source="mail intake")
    db.commit()
    return {"outcome": "attached", "file": name, "claim_id": claim.id, "document_id": doc.id, "item_id": item.id,
            "submitted": submitted}


# ---------- sources ----------

def _move(path: Path, sub: str) -> None:
    dest = inbox_dir() / sub
    dest.mkdir(parents=True, exist_ok=True)
    target = dest / path.name
    if target.exists():
        target = dest / f"{datetime.now():%Y%m%d-%H%M%S}-{path.name}"
    shutil.move(str(path), str(target))


def poll_folder(db: Session) -> list[dict]:
    d = inbox_dir()
    d.mkdir(parents=True, exist_ok=True)
    out = []
    for p in sorted(d.glob("*.eml")):
        try:
            res = process_email(db, p.read_bytes(), channel="folder", name=p.name)
        except Exception as e:  # noqa: BLE001
            db.rollback()
            res = {"outcome": "failed", "file": p.name, "reason": f"{type(e).__name__}: {e}"[:200]}
        try:
            _move(p, "failed" if res["outcome"] == "failed" else "processed")
        except OSError as e:
            log.warning("could not move %s: %s", p.name, e)
        out.append(res)
    return out


def poll_imap(db: Session) -> list[dict]:
    host, user = os.environ["IMAP_HOST"], os.environ.get("IMAP_USER", "")
    out = []
    conn = imaplib.IMAP4_SSL(host, int(os.environ.get("IMAP_PORT", "993")), timeout=30)
    try:
        if token := os.environ.get("IMAP_OAUTH_TOKEN"):
            conn.authenticate("XOAUTH2", lambda _: f"user={user}\x01auth=Bearer {token}\x01\x01".encode())
        else:
            conn.login(user, os.environ.get("IMAP_PASSWORD", ""))
        conn.select(os.environ.get("IMAP_FOLDER", "INBOX"))
        _, found = conn.search(None, "UNSEEN")
        for num in (found[0] or b"").split():
            _, msg = conn.fetch(num, "(BODY.PEEK[])")
            raw = next((x[1] for x in msg if isinstance(x, tuple)), b"")
            try:
                res = process_email(db, raw, channel="imap", name=f"imap-{num.decode()}.eml")
            except Exception as e:  # noqa: BLE001
                db.rollback()
                res = {"outcome": "failed", "file": f"imap-{num.decode()}", "reason": str(e)[:200]}
            if res["outcome"] != "failed":
                conn.store(num, "+FLAGS", "\\Seen")  # a failed one stays unread so it is retried / seen by a person
            out.append(res)
    finally:
        try:
            conn.logout()
        except Exception:  # noqa: BLE001
            pass
    return out


def poll_once() -> dict:
    """One pass over every source; returns the counts. Safe to call while the thread runs (they take turns)."""
    with _lock:
        results, error = [], None
        with SessionLocal() as db:
            try:
                results += poll_folder(db)
            except Exception as e:  # noqa: BLE001
                error = f"folder: {type(e).__name__}: {e}"
                log.exception("folder poll failed")
            if imap_on():
                try:
                    results += poll_imap(db)
                except Exception as e:  # noqa: BLE001
                    error = f"imap: {type(e).__name__}: {e}"[:300]
                    log.warning("imap poll failed: %s", e)
        counts = {k: sum(r["outcome"] == k for r in results) for k in ("attached", "ambiguous", "duplicate", "failed")}
        STATE.update(last_run=now().isoformat(), last_result=counts, last_error=error, runs=STATE["runs"] + 1)
        tot = STATE["totals"]
        for k, v in counts.items():
            tot[k] = tot.get(k, 0) + v
        return {"counts": counts, "results": results, "error": error}


# ---------- thread ----------

def _loop() -> None:
    while not _stop.is_set():
        try:
            poll_once()
        except Exception:  # noqa: BLE001  (the poller must never die)
            log.exception("mailbox poll failed")
        _stop.wait(_interval())


def start() -> None:
    global _thread
    if os.environ.get("MAILBOX_POLL", "on").lower() in ("off", "0", "false", "no") or (_thread and _thread.is_alive()):
        return
    _stop.clear()
    _thread = threading.Thread(target=_loop, name="mailbox-poller", daemon=True)
    _thread.start()


def stop() -> None:
    global _thread
    _stop.set()
    if _thread:
        _thread.join(timeout=5)
    _thread = None
