"""Persistence model. Rules baked in: machine outputs are never overwritten (corrections are separate
rows), audit_events is append-only (DB triggers), money is Decimal (Money type), every AI result follows
the PRD 6.1 output contract (AIOutput)."""
from __future__ import annotations

import os
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, Money, now

ROLES = {  # PRD v2.1 §4: exactly two interactive roles (+ the testing super admin)
    "leadership": "Leadership", "adjuster": "Adjuster",
    "super_admin": "Super admin",  # testing only: every permission (services/auth.can), settings.superadmin
}
# v1 role names still on old user rows / audit rows -> the v2.1 role (None: no longer an interactive role)
LEGACY_ROLE = {"claims_manager": "leadership", "claims_handler": "adjuster", "claims_adjuster": "adjuster",
               "claims_examiner": "adjuster", "finance_reviewer": "adjuster", "administrator": None, "auditor": None}
SUPER = "super_admin"
STAGES = [  # (key, label) - PRD v2.1 §5: the 7 claim modules; names from the client's prototype (7 Dec 2026)
    ("intake", "Claim Intake"), ("initial_review", "Initial Claim Review"), ("adjuster", "Adjuster Report"),
    ("estimate", "Estimate Report"), ("supporting", "Invoices"),
    ("sol", "Statement of Loss"), ("settlement", "Settlement & Closure"),
]
# v1 stage keys still on audit rows (append-only) and migrated data -> the v2.1 module that absorbed them
LEGACY_STAGE = {"coverage": "initial_review", "financials": "supporting", "closure": "settlement"}


def stage_key(key: str | None) -> str | None:
    """The v2.1 stage key for any key, old or new (old audit rows keep their v1 keys forever)."""
    return LEGACY_STAGE.get(key, key) if key else key


STAGE_STATUSES = ["not_started", "queued", "in_progress", "needs_review", "blocked", "completed", "failed", "waived"]
CLAIM_STATUSES = ["new", "intake_processing", "in_review", "pending_information", "pending_approval", "approved",
                  "payment_processing", "settled", "on_hold", "closed"]
# PRD v2.1 §6.4: the claim's validity / eligibility disposition (set by the Initial Claim Review rules; a person
# confirms an adverse one). It drives the Workbench queues.
DISPOSITIONS = {"eligible": "Eligible - Proceed", "needs_review": "Needs Review",
                "ineligible_candidate": "Ineligible - Rule Candidate", "ineligible_confirmed": "Ineligible - Rule Confirmed",
                "on_hold": "On Hold", "processing_failed": "Processing Failed"}
# PRD v2.1 §15.1 finding lifecycle; v1 names on old rows / old clients map onto it
FINDING_STATUSES = ["open", "under_review", "accepted", "rejected", "resolved", "waived", "unable_to_verify",
                    "not_applicable"]
LEGACY_FINDING_STATUS = {"evidence_requested": "under_review", "confirmed": "accepted", "dismissed": "rejected"}
OPEN_FINDING = ("open", "under_review")  # still needs a person: counts as open everywhere
CHECK_OUTCOMES = ["pass", "flag", "review", "missing", "unable", "na"]  # rule_checks.outcome (PRD §3.1, §23.4)
REVIEW_STATUSES = ["unreviewed", "accepted", "corrected", "rejected", "superseded"]
# documents that no longer take part in the claim: an exact copy, a file that could not be read, or a segment that a
# re-split or "treat as one document" replaced (kept, with its outputs superseded, never deleted)
INACTIVE = ("duplicate", "failed", "retired")
PACKET = "packet"  # doc_type of a file that was split into child documents (not a DOC_TYPES class, no fields)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    username: Mapped[str] = mapped_column(String(60), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(40))
    title: Mapped[str | None] = mapped_column(String(120))
    password_hash: Mapped[str] = mapped_column(String(200))
    authority_limit: Mapped[Decimal | None] = mapped_column(Money)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Claim(Base):
    __tablename__ = "claims"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # CLM-78452
    policy_number: Mapped[str | None] = mapped_column(String(60))
    carrier: Mapped[str | None] = mapped_column(String(160))
    insured_name: Mapped[str | None] = mapped_column(String(160))
    property_address: Mapped[str | None] = mapped_column(String(240))
    property_type: Mapped[str | None] = mapped_column(String(80))
    loss_date: Mapped[date | None] = mapped_column(Date)
    reported_date: Mapped[date | None] = mapped_column(Date)
    loss_type: Mapped[str | None] = mapped_column(String(40))
    cause_of_loss: Mapped[str | None] = mapped_column(String(240))
    description: Mapped[str | None] = mapped_column(Text)
    reported_amount: Mapped[Decimal | None] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3), default="USD")
    contact: Mapped[dict | None] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(30), default="new")
    status_reason: Mapped[str | None] = mapped_column(String(240))
    priority: Mapped[str] = mapped_column(String(10), default="normal")
    assigned_to: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime)
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    # Business Segment (the client's prototype, 7 Dec 2026): "SMB" or "MMB", picked by a person, blank until then;
    # changed only through PATCH /api/claims/{id}, which writes an audit row
    business_segment: Mapped[str | None] = mapped_column(String(8))
    # "Remove claim" (services/removal.py): hidden from every list and its steps held; nothing deleted, restorable
    removed_at: Mapped[datetime | None] = mapped_column(DateTime)
    removed_by: Mapped[str | None] = mapped_column(String(40))  # users.id; None when the system removed it
    removed_reason: Mapped[str | None] = mapped_column(String(240))
    # PRD v2.1 §6.4 (DISPOSITIONS): machine-proposed by the Initial Claim Review rules, confirmed by a person
    disposition: Mapped[str | None] = mapped_column(String(30))
    disposition_reason: Mapped[str | None] = mapped_column(String(300))
    disposition_by: Mapped[str | None] = mapped_column(String(40))  # users.id once a person confirmed it, else None
    disposition_at: Mapped[datetime | None] = mapped_column(DateTime)
    hold_until: Mapped[date | None] = mapped_column(Date)  # on hold: next review date
    stages: Mapped[list[Stage]] = relationship(back_populates="claim", cascade="all, delete-orphan", order_by="Stage.seq")
    documents: Mapped[list[Document]] = relationship(back_populates="claim", cascade="all, delete-orphan")


class Stage(Base):
    __tablename__ = "stages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    key: Mapped[str] = mapped_column(String(30))
    seq: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(20), default="not_started")
    owner_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str | None] = mapped_column(String(240))
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    completed_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    claim: Mapped[Claim] = relationship(back_populates="stages")


class Document(Base):
    __tablename__ = "documents"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    filename: Mapped[str] = mapped_column(String(260))
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    mime: Mapped[str | None] = mapped_column(String(80))
    size: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(10))  # pdf | image
    storage_path: Mapped[str] = mapped_column(String(400))
    page_count: Mapped[int] = mapped_column(Integer, default=0)
    doc_type: Mapped[str | None] = mapped_column(String(30))  # machine classification
    doc_type_confidence: Mapped[float | None] = mapped_column(Float)
    doc_type_corrected: Mapped[str | None] = mapped_column(String(30))  # human correction (original kept)
    status: Mapped[str] = mapped_column(String(20), default="uploaded")  # uploaded|processing|processed|needs_review|failed|duplicate|retired
    status_detail: Mapped[str | None] = mapped_column(String(300))
    duplicate_of: Mapped[str | None] = mapped_column(String(40))
    ocr_used: Mapped[bool] = mapped_column(Boolean, default=False)
    meta: Mapped[dict | None] = mapped_column(JSON)  # exif, quality, phash, signals
    uploaded_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    uploaded_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    # child documents: a segment of a long file (its pages page_from..page_to stay on the parent) or an email attachment
    parent_id: Mapped[str | None] = mapped_column(String(40), index=True)
    page_from: Mapped[int | None] = mapped_column(Integer)
    page_to: Mapped[int | None] = mapped_column(Integer)
    # where it came from: {channel: upload|email|segment, message_id, part, content_id, received_at, ...}
    source: Mapped[dict | None] = mapped_column(JSON)
    claim: Mapped[Claim] = relationship(back_populates="documents")
    pages: Mapped[list[Page]] = relationship(back_populates="document", cascade="all, delete-orphan", order_by="Page.number")

    @property
    def effective_type(self) -> str | None:
        return self.doc_type_corrected or self.doc_type

    @property
    def is_segment(self) -> bool:
        """A page range of its parent's file: no bytes or pages of its own."""
        return bool(self.parent_id) and self.page_from is not None

    @property
    def active(self) -> bool:
        return self.status not in INACTIVE and self.effective_type != PACKET and not self.copies_a_page

    @property
    def copies_a_page(self) -> bool:
        """A picture of a page of another file of this claim (services/pagecopy.py, context-v1): with the PAGE_COPY
        switch on it stops counting as a document of its own. A reviewer's "Not a copy" (dismissed) stands."""
        if self.kind != "image" or os.environ.get("PAGE_COPY", "off").strip().lower() not in ("on", "1", "true", "yes"):
            return False
        pc = (self.meta or {}).get("page_copy") or {}
        return bool(pc.get("of")) and not pc.get("dismissed")


class Page(Base):
    __tablename__ = "pages"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    width: Mapped[int] = mapped_column(Integer)
    height: Mapped[int] = mapped_column(Integer)
    image_path: Mapped[str] = mapped_column(String(400))
    source: Mapped[str] = mapped_column(String(10))  # text | ocr | none
    lines: Mapped[list | None] = mapped_column(JSON)  # [{id,page,text,bbox,conf}]
    meta: Mapped[dict | None] = mapped_column(JSON)  # page profile: image cover, page x of y, keyword scores, flags
    document: Mapped[Document] = relationship(back_populates="pages")


class AIOutput(Base):
    """PRD 6.1 AI output contract."""
    __tablename__ = "ai_outputs"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # output_id
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    stage_key: Mapped[str | None] = mapped_column(String(30))
    document_id: Mapped[str | None] = mapped_column(ForeignKey("documents.id"), index=True)
    output_type: Mapped[str] = mapped_column(String(30))  # classification|extraction|line_item|comparison|summary|image_observation|suggestion
    key: Mapped[str | None] = mapped_column(String(80))  # e.g. field name, "line_items[3]"
    content: Mapped[dict] = mapped_column(JSON)
    source_refs: Mapped[list | None] = mapped_column(JSON)  # [{document_id,page,bbox,lines}]
    confidence: Mapped[float | None] = mapped_column(Float)
    model_metadata: Mapped[dict | None] = mapped_column(JSON)
    review_status: Mapped[str] = mapped_column(String(20), default="unreviewed")
    needs_review: Mapped[bool] = mapped_column(Boolean, default=False)
    reviewer_metadata: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Correction(Base):
    __tablename__ = "corrections"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    ai_output_id: Mapped[str | None] = mapped_column(ForeignKey("ai_outputs.id"))
    entity: Mapped[str] = mapped_column(String(40))  # ai_output | claim | document
    field: Mapped[str] = mapped_column(String(80))
    original_value: Mapped[str | None] = mapped_column(Text)
    corrected_value: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class AuditEvent(Base):
    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_id: Mapped[str | None] = mapped_column(String(40), index=True)
    actor_id: Mapped[str | None] = mapped_column(String(40))
    actor_name: Mapped[str | None] = mapped_column(String(120))
    actor_role: Mapped[str | None] = mapped_column(String(40))
    action: Mapped[str] = mapped_column(String(60))
    entity: Mapped[str | None] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(60))
    before: Mapped[dict | None] = mapped_column(JSON)
    after: Mapped[dict | None] = mapped_column(JSON)
    reason: Mapped[str | None] = mapped_column(Text)
    at: Mapped[datetime] = mapped_column(DateTime, default=now, index=True)
    # PRD v2.1 §15.4 provenance (nullable: rows before 29 Nov have none)
    stage_key: Mapped[str | None] = mapped_column(String(30))
    actor_type: Mapped[str | None] = mapped_column(String(10))  # user | system
    correlation_id: Mapped[str | None] = mapped_column(String(60))  # processing job id / request id
    model: Mapped[str | None] = mapped_column(String(80))
    rule_version: Mapped[str | None] = mapped_column(String(40))
    config_version: Mapped[str | None] = mapped_column(String(80))
    source_ref: Mapped[dict | None] = mapped_column(JSON)  # {document_id, page, lines|bbox|row|image}
    finding_id: Mapped[str | None] = mapped_column(String(40))


class Job(Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_id: Mapped[str] = mapped_column(String(40), index=True)
    document_id: Mapped[str | None] = mapped_column(String(40), index=True)
    kind: Mapped[str] = mapped_column(String(30))  # ingest|classify|extract|photo|second_opinion|crosscheck
    lane: Mapped[str] = mapped_column(String(10), default="gpu")  # cpu | gpu
    model: Mapped[str | None] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(15), default="queued", index=True)  # queued|running|done|failed|held (claim removed)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    priority: Mapped[int] = mapped_column(Integer, default=5)
    payload: Mapped[dict | None] = mapped_column(JSON)
    message: Mapped[str | None] = mapped_column(String(300))
    error: Mapped[str | None] = mapped_column(Text)
    run_after: Mapped[datetime | None] = mapped_column(DateTime)  # retry backoff
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime)


class Finding(Base):
    """Rule- or AI-generated exception candidate; a person dispositions it."""
    __tablename__ = "findings"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    stage_key: Mapped[str] = mapped_column(String(30))
    code: Mapped[str] = mapped_column(String(60))
    category: Mapped[str | None] = mapped_column(String(40))  # validation|completeness|duplicate|quantity|price|scope|authenticity|...
    severity: Mapped[str] = mapped_column(String(10), default="medium")  # info|low|medium|high|blocker
    title: Mapped[str] = mapped_column(String(240))
    detail: Mapped[str | None] = mapped_column(Text)
    amount: Mapped[Decimal | None] = mapped_column(Money)
    source_refs: Mapped[list | None] = mapped_column(JSON)
    data: Mapped[dict | None] = mapped_column(JSON)
    origin: Mapped[str] = mapped_column(String(10), default="rule")  # rule | ai
    rule_version: Mapped[str | None] = mapped_column(String(30))
    status: Mapped[str] = mapped_column(String(20), default="open")  # open|evidence_requested|confirmed|dismissed|resolved|waived
    disposition: Mapped[dict | None] = mapped_column(JSON)  # {by, at, reason, amount}
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Decision(Base):
    __tablename__ = "decisions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    stage_key: Mapped[str] = mapped_column(String(30))
    subject: Mapped[str] = mapped_column(String(120))  # e.g. coverage item key
    decision: Mapped[str] = mapped_column(String(40))
    rationale: Mapped[str | None] = mapped_column(Text)
    source_refs: Mapped[list | None] = mapped_column(JSON)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    superseded: Mapped[bool] = mapped_column(Boolean, default=False)


class Payment(Base):
    __tablename__ = "payments"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    payment_ref: Mapped[str] = mapped_column(String(60))
    kind: Mapped[str] = mapped_column(String(20))  # prior | settlement
    amount: Mapped[Decimal] = mapped_column(Money)
    payee: Mapped[str | None] = mapped_column(String(160))
    paid_on: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="requested")  # requested|sent|confirmed|verified
    evidence_document_id: Mapped[str | None] = mapped_column(String(40))
    recorded_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    currency: Mapped[str | None] = mapped_column(String(3))
    calculation_id: Mapped[str | None] = mapped_column(String(40))  # settlement payments: the approved calculation
    external_ref: Mapped[str | None] = mapped_column(String(80))  # reference from the payment platform
    note: Mapped[str | None] = mapped_column(Text)  # verification / confirmation evidence
    confirmed_by: Mapped[str | None] = mapped_column(String(40))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime)


class Calculation(Base):
    __tablename__ = "calculations"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    kind: Mapped[str] = mapped_column(String(30), default="settlement")
    ruleset: Mapped[str] = mapped_column(String(30))
    inputs: Mapped[dict] = mapped_column(JSON)
    steps: Mapped[list] = mapped_column(JSON)
    result: Mapped[dict] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft|submitted|approved|rejected|returned|superseded
    created_by: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Approval(Base):
    __tablename__ = "approvals"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    calculation_id: Mapped[str] = mapped_column(ForeignKey("calculations.id"))
    level: Mapped[int] = mapped_column(Integer)  # 1 examiner, 2 manager, 3 final
    label: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), default="not_started")  # not_started|pending|approved|rejected|info_requested
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"))
    comment: Mapped[str | None] = mapped_column(Text)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime)
    amount: Mapped[Decimal | None] = mapped_column(Money)  # amount approved at this level
    authority_rule: Mapped[str | None] = mapped_column(String(240))  # routing / authority rule applied


# ---------------------------------------------------------------- matching by meaning (B4, 14 Nov 2026)
from sqlalchemy import LargeBinary  # noqa: E402  (appended with the table below)


class Embedding(Base):
    """A text's vector for matching by meaning (services/rules/semantic.py), one per (model, text). Only a hash of the
    text is kept, never the text itself. The rule run fills it; the screens read it, so they give the rule run's answer
    without calling a model."""
    __tablename__ = "embeddings"
    key: Mapped[str] = mapped_column(String(64), primary_key=True)  # sha1 of the model name and the cleaned text
    model: Mapped[str] = mapped_column(String(60))
    dim: Mapped[int] = mapped_column(Integer)
    vector: Mapped[bytes] = mapped_column(LargeBinary)  # float32, unit length
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class CallCheckpoint(Base):
    """A model answer a running job got, stored the moment it arrived (app/checkpoints.py), so a job cut short by a
    server restart, or retried after an error, resumes at the call it had reached. Deleted when the job ends."""
    __tablename__ = "call_checkpoints"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[int] = mapped_column(Integer, index=True)
    key: Mapped[str] = mapped_column(String(64))  # sha256 of the request: model, prompts, schema, images, budget
    task: Mapped[str | None] = mapped_column(String(30))
    data: Mapped[dict | None] = mapped_column(JSON)
    meta: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class JobLease(Base):
    """The server process running a running job, with its heartbeat (services/jobs.py). A server re-queues only
    running jobs that no live server holds: its own from before a restart, or a dead server's."""
    __tablename__ = "job_leases"
    job_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False)
    owner: Mapped[str] = mapped_column(String(40))  # the job runner's instance id, one per server process
    pid: Mapped[int | None] = mapped_column(Integer)
    pid_started: Mapped[float | None] = mapped_column(Float)  # with the pid: a reused pid is not the same process
    claimed_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    heartbeat_at: Mapped[datetime] = mapped_column(DateTime, default=now)


# ---------------------------------------------------------------- PRD v2.1 (29 Nov 2026)
class SchemaMeta(Base):
    """One-time data migrations already applied to this database (db.migrate_v21)."""
    __tablename__ = "schema_meta"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)
    value: Mapped[str | None] = mapped_column(String(200))
    at: Mapped[datetime] = mapped_column(DateTime, default=now)


class IntakeItem(Base):
    """An email (or other intake source) that could not be tied to exactly one claim: PRD §7.1 Unassigned /
    Ambiguous Intake queue. Nothing is attached to a claim until a person assigns it."""
    __tablename__ = "intake_items"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    channel: Mapped[str] = mapped_column(String(20))  # folder | imap | upload
    status: Mapped[str] = mapped_column(String(20), default="ambiguous")  # ambiguous|assigned|discarded|attached|failed|duplicate
    reason: Mapped[str | None] = mapped_column(String(300))
    message_id: Mapped[str | None] = mapped_column(String(300), index=True)
    sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    sender: Mapped[str | None] = mapped_column(String(300))
    recipients: Mapped[str | None] = mapped_column(Text)
    subject: Mapped[str | None] = mapped_column(String(500))
    received_at: Mapped[datetime | None] = mapped_column(DateTime)
    body_excerpt: Mapped[str | None] = mapped_column(Text)
    attachments: Mapped[list | None] = mapped_column(JSON)  # [{filename, size, mime, sha256}]
    candidates: Mapped[list | None] = mapped_column(JSON)  # claim numbers seen: [{claim_id, where, known}]
    storage_path: Mapped[str | None] = mapped_column(String(400))  # the original .eml, immutable
    claim_id: Mapped[str | None] = mapped_column(String(40), index=True)  # once assigned / attached
    document_id: Mapped[str | None] = mapped_column(String(40))  # the email document created on attach
    decided_by: Mapped[str | None] = mapped_column(String(40))
    decided_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class RuleCheck(Base):
    """Every configured check evaluated on a claim, including the ones that passed (PRD §3.1: "pass / verified" stays
    out of the default UI but is retained; §23.4: the Audit Checklist lists all of them). Rebuilt on each rules run."""
    __tablename__ = "rule_checks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    claim_id: Mapped[str] = mapped_column(String(40), index=True)
    stage_key: Mapped[str] = mapped_column(String(30))
    check_id: Mapped[str] = mapped_column(String(80))  # e.g. ICR.dol_in_term, EST.L08_op_rate
    label: Mapped[str] = mapped_column(String(240))
    outcome: Mapped[str] = mapped_column(String(10))  # CHECK_OUTCOMES
    value: Mapped[str | None] = mapped_column(Text)  # extracted / submitted value (as printed, full precision)
    reference: Mapped[str | None] = mapped_column(Text)  # compared / reference value
    reason: Mapped[str | None] = mapped_column(Text)
    source_refs: Mapped[list | None] = mapped_column(JSON)
    data: Mapped[dict | None] = mapped_column(JSON)
    finding_id: Mapped[str | None] = mapped_column(String(40))
    rule_version: Mapped[str | None] = mapped_column(String(40))
    seq: Mapped[int] = mapped_column(Integer, default=0)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ChecklistExport(Base):
    """A generated export workbook (PRD §23.3-23.4): a point-in-time snapshot, written once, never regenerated."""
    __tablename__ = "checklist_exports"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    claim_id: Mapped[str | None] = mapped_column(String(40), index=True)
    kind: Mapped[str] = mapped_column(String(30), default="audit_checklist")  # audit_checklist|audit_trail|estimate_findings
    path: Mapped[str] = mapped_column(String(400))
    sha256: Mapped[str] = mapped_column(String(64))
    ruleset: Mapped[str | None] = mapped_column(String(40))
    scope: Mapped[dict | None] = mapped_column(JSON)  # filters / selected document versions
    created_by: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class Standard(Base):
    """Technical reference catalogue (PRD §18.7): standard id, edition, status, licence. Never its protected text."""
    __tablename__ = "standards"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # IICRC-S500
    title: Mapped[str] = mapped_column(String(240))
    edition: Mapped[str | None] = mapped_column(String(80))
    status_date: Mapped[date | None] = mapped_column(Date)
    effective_from: Mapped[date | None] = mapped_column(Date)
    effective_to: Mapped[date | None] = mapped_column(Date)
    status_note: Mapped[str | None] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(String(400))
    license_status: Mapped[str | None] = mapped_column(String(40))  # licensed|not_licensed|public_guidance
    applies_to: Mapped[list | None] = mapped_column(JSON)  # perils / work types
    mapping_version: Mapped[str | None] = mapped_column(String(20))
    meta: Mapped[dict | None] = mapped_column(JSON)


class StandardMapping(Base):
    """A checklist item mapped to a standard's section (PRD §18.7 rule mapping), versioned."""
    __tablename__ = "standard_mappings"
    id: Mapped[str] = mapped_column(String(60), primary_key=True)  # S500-M01@v1
    standard_id: Mapped[str] = mapped_column(String(40), index=True)
    version: Mapped[str] = mapped_column(String(20))
    check_id: Mapped[str] = mapped_column(String(80))
    section_ref: Mapped[str | None] = mapped_column(String(160))  # identifier / topic only, never the text
    intent: Mapped[str] = mapped_column(Text)
    required_evidence: Mapped[list | None] = mapped_column(JSON)
    output_type: Mapped[str] = mapped_column(String(20), default="review")  # review|flag|info
    limitations: Mapped[str | None] = mapped_column(Text)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    approved_by: Mapped[str | None] = mapped_column(String(120))  # expert validation (PRD §18.7); None = pending


class Jurisdiction(Base):
    """Authority having jurisdiction and its adopted code editions (PRD §18.5), plus labour taxability."""
    __tablename__ = "jurisdictions"
    id: Mapped[str] = mapped_column(String(60), primary_key=True)  # US-IL-CHICAGO
    name: Mapped[str] = mapped_column(String(160))
    state: Mapped[str | None] = mapped_column(String(2))
    county: Mapped[str | None] = mapped_column(String(80))
    city: Mapped[str | None] = mapped_column(String(80))
    zip_prefixes: Mapped[list | None] = mapped_column(JSON)
    codes: Mapped[list | None] = mapped_column(JSON)  # [{discipline, code, edition, effective_from, amendments, source_url}]
    verified: Mapped[bool] = mapped_column(Boolean, default=False)
    verified_at: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(Text)
    labor_taxable: Mapped[str | None] = mapped_column(String(20))  # yes|no|depends (repair labour to real property)
    tax_note: Mapped[str | None] = mapped_column(Text)
    bls_area: Mapped[str | None] = mapped_column(String(10))  # OEWS area code, e.g. 16980


class WageBenchmark(Base):
    """BLS OEWS wage figures for one occupation in one area (PRD §19.3), with source, period and basis."""
    __tablename__ = "wage_benchmarks"
    id: Mapped[str] = mapped_column(String(60), primary_key=True)  # 16980:47-2031:May 2025
    area_code: Mapped[str] = mapped_column(String(10), index=True)
    area_name: Mapped[str | None] = mapped_column(String(160))
    soc_code: Mapped[str] = mapped_column(String(10))
    occupation: Mapped[str] = mapped_column(String(160))
    reference_period: Mapped[str] = mapped_column(String(20))  # "May 2025"
    hourly_mean: Mapped[Decimal | None] = mapped_column(Money)
    hourly_median: Mapped[Decimal | None] = mapped_column(Money)
    hourly_p75: Mapped[Decimal | None] = mapped_column(Money)
    hourly_p90: Mapped[Decimal | None] = mapped_column(Money)
    source: Mapped[str] = mapped_column(String(120), default="BLS OEWS")
    series: Mapped[dict | None] = mapped_column(JSON)  # the series ids used
    retrieved_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class ModuleSetting(Base):
    """A switch set on Admin > Modules (modules-v1, app/modules/registry.py): it wins over backend/.env and loses to the
    server's own environment. One row per switch; clearing the choice deletes the row (every change is in
    audit_events as "module.switch")."""
    __tablename__ = "module_settings"
    key: Mapped[str] = mapped_column(String(60), primary_key=True)  # FORM_KIND_DESC, or MODULE_PHOTOS for a whole module
    value: Mapped[str] = mapped_column(String(40))
    updated_by: Mapped[str | None] = mapped_column(String(40))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class RuleCheckEdit(Base):
    """Rule Checks (the client's prototype, 7 Dec 2026): a person's layer over one flagged line item of an estimate rule
    (a finding): the Corrected Amount, corrected values shown in the table, comments, and "Delete" as hidden with a
    reason. The finding, the estimate's machine values and the rules' results are never changed here; every change
    writes an audit row (rulecheck.*)."""
    __tablename__ = "rule_check_edits"
    finding_id: Mapped[str] = mapped_column(ForeignKey("findings.id"), primary_key=True)
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    corrected_amount: Mapped[Decimal | None] = mapped_column(Money)
    # the values a person corrected in the table ({"rcv": "12.00", "page": 3, "description": ...}); None keeps the item's own
    values: Mapped[dict | None] = mapped_column(JSON)
    comments: Mapped[list | None] = mapped_column(JSON)  # [{"text", "by", "user_id", "at"}], add-only
    hidden_at: Mapped[datetime | None] = mapped_column(DateTime)
    hidden_by: Mapped[str | None] = mapped_column(String(40))
    hidden_reason: Mapped[str | None] = mapped_column(String(300))
    updated_by: Mapped[str | None] = mapped_column(String(40))
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=now, onupdate=now)
