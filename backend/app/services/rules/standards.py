"""Standards evidence checks and labour benchmarks (PRD v2.1 §18-§19). Evidence checks look for documentation a
technical standard's checklist expects; they never say "non-compliant", only "evidence not found / review". Each check
is written to the ledger (passes too), and a review finding carries source refs. Labour lines are compared with BLS
OEWS wages as a signal for clear outliers only; no amount is ever reduced here."""
from __future__ import annotations

import re
from decimal import Decimal

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Claim
from app.services import bls, facts
from app.services import standards as std

STAGE = "supporting"
EQUIPMENT = r"dehumidif|air mover|air-mover|axial|centrifugal|scrubber|hepa|negative air|desiccant|fan\b"
DAY_UNITS = {"DAY", "DAYS", "DA", "DY", "D"}


def _v(f: dict, k: str) -> str:
    return str(((f.get(k) or {}).get("value")) or "").strip()


def _reports(db: Session, claim_id: str) -> list[dict]:
    out = []
    for d in facts.docs_of(db, claim_id, "supporting_report"):
        f = facts.doc_fields(db, d)
        out.append({"doc": d, "kind": _v(f, "report_kind").lower(),
                    "text": " ".join(_v(f, k) for k in ("cause_stated", "findings", "readings", "equipment_days", "company")).lower(),
                    "readings": _v(f, "readings"), "equipment_days": _v(f, "equipment_days"),
                    "refs": [{"document_id": d.id, "page": d.page_from or 1}]})
    return out


def _lines(db: Session, claim: Claim) -> list[dict]:
    from app.services.rules import estimate as est

    out = []
    vs = est.versions(db, claim)
    if vs:
        out += [{**l, "src": "estimate"} for l in vs[-1]["lines"]]
    out += [{**est.to_line(r), "src": "invoice"} for r in facts.rows(db, claim.id, "invoice")]
    return out


def _policy_text(db: Session, claim: Claim) -> str:
    f = facts.fields(db, claim.id, "policy")
    return " ".join([claim.carrier or "", claim.policy_number or ""] + [str(v.get("value") or "") for v in f.values()])


def _refs(l: dict) -> list:
    return l.get("refs") or [{"document_id": l.get("document_id"), "page": 1}]


def _log_days(text: str) -> int | None:
    n = [int(x) for x in re.findall(r"(\d{1,3})\s*(?:-|\s)?\s*(?:days?|d\b)", text or "")]
    return max(n) if n else None


def _evidence(sink, check_id: str, label: str, ok: bool, db: Session, found: str, missing: str, refs: list | None = None) -> None:
    ref = std.tech_ref(db, check_id) or {}
    cite = f"{ref.get('standard_id', '')} {ref.get('edition') or ''}; {ref.get('section_ref') or ''}".strip("; ")
    if ok:
        sink.check(STAGE, check_id, label, "pass", value=found, reference=cite, refs=refs)
    else:
        sink.add(STAGE, check_id, f"{label}: evidence not found", severity="low", category="standards",
                 detail=f"{missing} A review prompt, not a finding of non-compliance; a qualified reviewer decides. "
                        f"Technical reference: {cite}.", refs=refs or [], data={"outcome": "review", "reference": cite,
                                                                                "mapping": ref.get("mapping")})


def _where(db: Session, claim: Claim) -> str | None:
    """The address whose jurisdiction applies: the loss location (ctx-compare-v1: documents first), else the record's."""
    if settings.ctx_compare:
        from app.services.rules.record_check import loss_address
        return loss_address(db, claim)
    return claim.property_address


def run(db: Session, claim_id: str, sink) -> None:
    claim = db.get(Claim, claim_id)
    if claim is None:
        return
    reports = _reports(db, claim_id)
    lines = _lines(db, claim)
    record = [claim.loss_type or "", claim.cause_of_loss or ""]
    if settings.ctx_compare:  # ctx-compare-v1: a typed record naming another peril than the FNOL does not pick standards
        from app.services.rules import record_check
        have, _ = record_check.fnol_perils(facts.fields(db, claim.id, "fnol"))
        if have and not (record_check.perils(" ".join(record)) & have):
            record = []  # the conflict itself is flagged at Initial Claim Review (ICR.record[loss_type])
    peril = " ".join(record + [claim.description or ""] + [r["kind"] for r in reports])
    est_text = " ".join(l.get("description") or "" for l in lines if l["src"] == "estimate")
    active = std.activated(peril, _policy_text(db, claim), est_text)
    rrefs = [x for r in reports for x in r["refs"]]

    if "IICRC-S500" in active:
        has_read = [r for r in reports if r["readings"]]
        _evidence(sink, "STD.water.moisture_readings", "Moisture readings documented", bool(has_read), db,
                  f"{len(has_read)} report(s) with readings",
                  "No moisture readings or moisture map were found in the supporting reports.", [x for r in has_read for x in r["refs"]] or rrefs)
        logs = [r for r in reports if r["kind"] in ("drying", "technician") or r["equipment_days"]]
        _evidence(sink, "STD.water.drying_log", "Drying log documented", bool(logs), db, f"{len(logs)} report(s) with drying record",
                  "No daily drying log or completion record was found.", [x for r in logs for x in r["refs"]] or rrefs)
        eq = [l for l in lines if re.search(EQUIPMENT, l.get("description") or "", re.I) and (l.get("unit") or "") in DAY_UNITS
              and l.get("qty") is not None]
        if eq:
            logged = max((d for d in (_log_days(r["equipment_days"]) for r in reports) if d), default=None)
            billed = max(l["qty"] for l in eq)
            over = [l for l in eq if logged and l["qty"] > logged]
            refs = [x for l in (over or eq) for x in _refs(l)]
            if logged is None:
                _evidence(sink, "STD.water.equipment_days", "Equipment days match the drying log", False, db, "",
                          f"{len(eq)} equipment line(s) bill up to {billed} day(s) but no equipment days were found in a drying log.", refs)
            elif over:
                _evidence(sink, "STD.water.equipment_days", "Equipment days match the drying log", False, db, "",
                          f"Equipment is billed up to {billed} day(s); the drying log shows {logged} day(s).", refs)
            else:
                sink.check(STAGE, "STD.water.equipment_days", "Equipment days match the drying log", "pass",
                           value=f"{billed} billed", reference=f"{logged} logged", refs=refs)
        else:
            sink.check(STAGE, "STD.water.equipment_days", "Equipment days match the drying log", "na", reason="No equipment-day lines billed")
        plumb = [r for r in reports if r["kind"] == "plumber" or re.search(r"\bprv\b|pressure.reducing|plumb|pipe|supply line", r["text"])]
        _evidence(sink, "STD.water.cause_documentation", "Source / plumbing repair documented", bool(plumb), db,
                  f"{len(plumb)} report(s)", "No plumber report or repair documentation (for example PRV or supply line) was found.",
                  [x for r in plumb for x in r["refs"]] or rrefs)
    if "IICRC-S520" in active:
        m = [r for r in reports if r["kind"] == "mold" or "mold" in r["text"]]
        _evidence(sink, "STD.mold.inspection", "Mold inspection / protocol documented", bool(m), db, f"{len(m)} report(s)",
                  "No mold inspection, preliminary determination or remediation protocol was found.", [x for r in m for x in r["refs"]] or rrefs)
    if "IICRC-S700" in active:
        f = [r for r in reports if r["kind"] == "fire" or re.search(r"fire (department|marshal|report)|impact", r["text"])]
        _evidence(sink, "STD.fire.report", "Fire report documented", bool(f), db, f"{len(f)} report(s)",
                  "No fire department / investigation report was found for the fire or smoke claim.", [x for r in f for x in r["refs"]] or rrefs)
    if "FEMA-NFIP" in active:
        w = [r for r in reports if r["kind"] == "flood" or "waterline" in r["text"] or "water line" in r["text"]]
        _evidence(sink, "STD.flood.waterline", "Waterline / flood evidence documented", bool(w), db, f"{len(w)} report(s)",
                  "No waterline measurement or flood evidence was found for the NFIP claim.", [x for r in w for x in r["refs"]] or rrefs)
    if "ICC-AHJ" in active:
        jur = std.jurisdiction_for(db, _where(db, claim))
        cl = [l for l in lines if l["src"] == "estimate" and re.search(std.CODE_WORDS, l.get("description") or "", re.I)]
        support = [r for r in reports if re.search(r"permit|code|inspection record", r["text"])]
        ref = jur["label"] or f"{jur['name']} (AHJ)"
        if support:
            sink.check(STAGE, "STD.code.upgrade_support", "Code-upgrade items supported", "pass",
                       value=f"{len(support)} supporting report(s)", reference=ref, refs=[x for r in support for x in r["refs"]])
        else:
            sink.add(STAGE, "STD.code.upgrade_support", "Code-upgrade items: support not found", severity="low", category="standards",
                     detail=(f"{len(cl)} estimate line(s) mention a code upgrade or permit; no code citation, permit or inspection record "
                             f"was found. Reference: {ref}. Whether Ordinance or Law coverage applies is for a person to review."),
                     refs=[x for l in cl for x in _refs(l)], data={"outcome": "review", "reference": ref})
    wages(db, claim, lines, sink)


def wages(db: Session, claim: Claim, lines: list[dict], sink) -> None:
    """PRD §19: hourly labour lines vs BLS OEWS for the claim's metro area. Flags clear outliers only."""
    jur = std.jurisdiction_for(db, _where(db, claim))
    area = jur.get("bls_area")
    unavailable = []
    for l in lines:
        if l["src"] != "estimate" or not bls.is_hourly(l.get("unit")) or l.get("unit_price") is None:
            continue
        mapped = bls.map_trade(l.get("description"))
        bench = bls.benchmark_for(db, mapped[0], area) if mapped and area else None
        res = bls.compare(Decimal(l["unit_price"]), bench)
        key = f"{l['document_id']}:{l['row']}"
        label = f"Labour rate vs local benchmark: {(l.get('description') or '')[:60]}"
        if res["status"] == "outlier":
            sink.add("estimate", "EST.labour_rate", label, severity="low", category="benchmark", key=key, refs=_refs(l),
                     detail=res["text"] + f" Mapped trade: {res['occupation']} (confidence {mapped[1]}). A benchmark signal, not a determination of overcharge.",
                     data={"outcome": "review", "value": res["rate"], "reference": res["reference"], "benchmark": res})
        elif res["status"] == "within":
            sink.check("estimate", f"EST.labour_rate[{key}]", label, "pass", value=f"${res['rate']}/hr",
                       reference=res["reference"], refs=_refs(l), data=res)
        else:
            unavailable.append(l)
    if unavailable:
        sink.check("estimate", "EST.labour_rate.unavailable", "Labour rate vs local benchmark", "unable",
                   value=f"{len(unavailable)} hourly line(s)", reason="Benchmark unavailable", refs=[x for l in unavailable for x in _refs(l)])
