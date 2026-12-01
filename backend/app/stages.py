"""PRD v2.1 stage registry (§5): the one place that says which document types feed which claim module, which
documents a module cannot do without, and which modules gate settlement. Every older per-file copy of these maps
(pipeline, workflow, review, rules/initial, api/settlement) reads from here."""
from __future__ import annotations

from app.models import LEGACY_STAGE, STAGES, stage_key

STAGE_KEYS = [k for k, _ in STAGES]
LABELS = dict(STAGES)
LABELS.update({old: LABELS[new] for old, new in LEGACY_STAGE.items()})  # old audit rows still render

# document type -> the module that reviews it
STAGE_FOR_TYPE = {
    "fnol": "initial_review", "policy": "initial_review", "sov": "initial_review", "endorsement": "initial_review",
    "adjuster_report": "adjuster", "photo": "adjuster",
    "estimate": "estimate",
    "invoice": "supporting", "supporting_report": "supporting", "engineering_report": "supporting",
    "correspondence": "supporting",
    "statement_of_loss": "sol",
    "settlement_letter": "settlement",
    "other": "intake",
}
# module -> the document types it reviews (the inverse of STAGE_FOR_TYPE, document modules only)
STAGE_DOCS: dict[str, set[str]] = {}
for _t, _s in STAGE_FOR_TYPE.items():
    if _s not in ("intake", "settlement"):
        STAGE_DOCS.setdefault(_s, set()).add(_t)
# documents a module cannot be reviewed without (missing -> blocked). Supporting reports, invoices and the Statement
# of Loss may legitimately not exist yet (PRD §12.2: an invoice can arrive later), so those modules only note it.
REQUIRED_DOCS = {"initial_review": ("fnol", "policy"), "adjuster": ("adjuster_report",), "estimate": ("estimate",)}
OPTIONAL_NOTE = {"supporting": "No supporting reports or invoices received yet",
                 "sol": "No Statement of Loss received yet"}
# the review modules that must be signed off (or waived) before the settlement can be recommended
REVIEW_STAGES = ["initial_review", "adjuster", "estimate", "supporting", "sol"]
GATES = {"settlement": REVIEW_STAGES}
ACTIONS = {"intake": "Submit Claim Intake", "initial_review": "Complete Initial Claim Review",
           "adjuster": "Review Adjuster Findings", "estimate": "Review Estimate Exceptions",
           "supporting": "Review Supporting Reports & Invoices", "sol": "Reconcile the Statement of Loss",
           "settlement": "Complete Settlement & Closure"}
ACTIONS.update({old: ACTIONS[new] for old, new in LEGACY_STAGE.items()})
# URL segment of each module's screen (frontend src/stages.ts mirrors this)
ROUTES = {"intake": "documents", "initial_review": "initial-review", "adjuster": "adjuster", "estimate": "estimate",
          "supporting": "supporting", "sol": "sol", "settlement": "settlement"}


def label(key: str | None) -> str:
    return LABELS.get(key or "", (key or "").replace("_", " ").title())


def route(key: str | None) -> str:
    return ROUTES.get(stage_key(key) or "", "")


__all__ = ["STAGE_KEYS", "LABELS", "STAGE_FOR_TYPE", "STAGE_DOCS", "REQUIRED_DOCS", "OPTIONAL_NOTE", "REVIEW_STAGES",
           "GATES", "ACTIONS", "ROUTES", "label", "route", "stage_key"]
