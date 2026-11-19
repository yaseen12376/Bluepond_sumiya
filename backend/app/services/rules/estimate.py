"""Estimate analysis (PRD 5.7, EST-01..08, AC-036..041): header reconciliation, version delta, duplicates and
quantity, unit-price and scope checks.

Deterministic, Decimal-only and cited: every flag carries the rule, the comparison source, the submitted value, the
reference value and the potential impact (AC-037). A flag is a potential variance for review. Nothing here calls an
item inflated or changes an amount: a flag becomes a settlement adjustment only when a reviewer confirms it.
"""
from __future__ import annotations

import re
from decimal import Decimal

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Claim
from app.money import fmt, q, usd
from app.services import facts, pricing
from app.services.rules import adjuster as adj
from app.vision import grounding as g

D0 = Decimal("0")
TOLERANCE = Decimal("1.00")  # RS-DEMO-1: printed totals reconcile with the lines within $1
QTY_TOLERANCE_PCT = Decimal("2")  # waste allowance before a quantity is flagged against the measured scope
PRICE_TOLERANCE_PCT = Decimal("5")
# Service lines a water loss supports without a matching damaged component (mitigation, general conditions).
GENERAL = r"extract|air mover|dehumid|antimicrob|moisture|mitigat|dumpster|debris|clean|protect|contain|permit|supervis|monitor"
STOP = {"and", "the", "per", "for", "with", "lump", "sum", "each", "period", "grade", "commercial", "large", "small", "new"}
REMOVE = r"remov|dispos|tear|demo"
INSTALL = r"install|replac|\bnew\b|finish"
HEADER = [("rcv", "RCV"), ("depreciation", "Depreciation"), ("acv", "ACV"), ("overhead_profit", "Overhead & profit")]
CATEGORY = {"quantity": "Quantity", "price": "Unit price", "duplicate": "Duplicate", "out_of_scope": "Scope"}


def money(x: Decimal | None) -> str | None:
    return fmt(x)


def plain(x: Decimal | None) -> str | None:
    return None if x is None else format(x.normalize(), "f")


def words(text: str | None) -> set[str]:
    return {w for w in re.findall(r"[a-z]{3,}", (text or "").lower()) if w not in STOP}


def action(text: str | None) -> str | None:
    t = (text or "").lower()
    return "remove" if re.search(REMOVE, t) else "install" if re.search(INSTALL, t) else None


def overlap(a: set[str], b: set[str]) -> float:
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0


def to_line(r: dict) -> dict:
    c = {k: ((v or {}).get("value") if isinstance(v, dict) else v) for k, v in (r.get("cells") or {}).items()}
    d = {k: g.to_decimal(c.get(k)) for k in ("qty", "unit_price", "total", "dep_pct", "depreciation", "acv")}
    acv = d["acv"] if d["acv"] is not None else (d["total"] - d["depreciation"]
                                                 if d["total"] is not None and d["depreciation"] is not None else None)
    return {"output_id": r["output_id"], "document_id": r["document_id"], "row": r["row"], "refs": r["refs"],
            "code": c.get("code"), "description": c.get("description"), "unit": (c.get("unit") or "").upper() or None,
            **{k: d[k] for k in ("qty", "unit_price", "total", "dep_pct", "depreciation")}, "acv": acv,
            "arith_ok": (r.get("arith") or {}).get("ok"), "method": r.get("method", "model"),
            "needs_review": r.get("needs_review"), "review_status": r.get("review_status")}


def line_view(l: dict) -> dict:
    return {**{k: l[k] for k in ("output_id", "document_id", "row", "refs", "code", "description", "unit", "arith_ok",
                                 "method", "needs_review", "review_status")},
            "qty": plain(l["qty"]), "unit_price": money(l["unit_price"]), "total": money(l["total"]),
            "dep_pct": plain(l["dep_pct"]), "depreciation": money(l["depreciation"]), "acv": money(l["acv"])}


def acv_share(l: dict, rcv_amount: Decimal) -> Decimal:
    """ACV part of an RCV amount on this line: the settlement is paid on ACV."""
    pct = l["dep_pct"] if l["dep_pct"] is not None else (
        (l["depreciation"] / l["total"] * 100) if l["depreciation"] is not None and l["total"] else D0)
    return q(rcv_amount * (Decimal(100) - pct) / Decimal(100))


# ---------------------------------------------------------------- versions (EST-01/02, AC-036/039)
def versions(db: Session, claim: Claim) -> list[dict]:
    rows = facts.rows(db, claim.id, "estimate")
    out = []
    for d in facts.docs_of(db, claim.id, "estimate"):
        f = facts.doc_fields(db, d)
        ver = g.to_decimal((f.get("version") or {}).get("value"))
        out.append({"document": d, "fields": f, "version": int(ver) if ver is not None else None,
                    "lines": [to_line(r) for r in rows if r["document_id"] == d.id]})
    out.sort(key=lambda v: (v["version"] if v["version"] is not None else 0, v["document"].uploaded_at))
    for i, v in enumerate(out):
        v["label"] = f"v{v['version']}" if v["version"] is not None else f"Estimate {i + 1}"
    return out


def hval(v: dict, key: str) -> Decimal | None:
    return g.to_decimal((v["fields"].get(key) or {}).get("value"))


def hrefs(v: dict, *keys: str) -> list:
    return [r for k in keys for r in (v["fields"].get(k) or {}).get("refs") or []]


def reconcile(v: dict) -> list[dict]:
    """AC-038: line items reconcile to the printed header totals within the configured tolerance."""
    lines = v["lines"]
    lt = sum((l["total"] for l in lines if l["total"] is not None), D0)
    rcv, dep, acv, op = (hval(v, k) for k in ("rcv", "depreciation", "acv", "overhead_profit"))
    checks = []

    def add(code: str, label: str, computed: Decimal | None, printed: Decimal | None, refs: list, basis: str):
        if computed is None or printed is None:
            checks.append({"code": code, "label": label, "ok": None, "computed": money(computed), "printed": money(printed),
                           "difference": None, "basis": "Not enough values read to check", "refs": refs})
            return
        diff = printed - computed
        checks.append({"code": code, "label": label, "ok": abs(diff) <= TOLERANCE, "computed": money(computed),
                       "printed": money(printed), "difference": money(diff), "basis": basis, "refs": refs})

    add("rcv", "Line items + overhead & profit = RCV", lt + (op or D0) if lines else None, rcv, hrefs(v, "rcv", "overhead_profit"),
        f"{len(lines)} line items total {usd(lt)}" + (f" + overhead & profit {usd(op)}" if op is not None else ""))
    add("acv", "RCV − depreciation = ACV", rcv - dep if rcv is not None and dep is not None else None, acv,
        hrefs(v, "rcv", "depreciation", "acv"), "Printed RCV less printed depreciation")
    line_dep = [l["depreciation"] for l in lines]
    if lines and all(x is not None for x in line_dep):
        add("depreciation", "Line depreciation = total depreciation", sum(line_dep, D0), dep, hrefs(v, "depreciation"),
            f"Sum of depreciation on {len(lines)} lines")
    bad = [l for l in lines if l["arith_ok"] is False]
    checks.append({"code": "lines", "label": "Each line: quantity × unit price = total", "ok": not bad if lines else None,
                   "computed": None, "printed": None, "difference": None,
                   "basis": f"{len(lines) - len(bad)} of {len(lines)} lines check out" + (f"; check {', '.join(str(l['code'] or l['row']) for l in bad)}" if bad else ""),
                   "refs": [r for l in bad for r in l["refs"]][:6]})
    return checks


def _key(l: dict) -> str:
    return l["code"] or g.norm(l["description"] or "")


def delta(a: dict, b: dict) -> dict:
    """EST-02 / AC-039: align equivalent lines across two versions; prior values stay visible."""
    A, B = {_key(l): l for l in a["lines"]}, {_key(l): l for l in b["lines"]}
    changes = []
    for k, lb in B.items():
        la = A.get(k)
        if la is None:
            changes.append({"kind": "added", "code": lb["code"], "description": lb["description"], "before": None,
                            "after": line_view(lb), "fields": [], "delta": money(lb["total"] or D0)})
            continue
        fields = [f for f in ("qty", "unit", "unit_price", "total") if la[f] != lb[f]]
        if fields:
            kind = "quantity" if "qty" in fields else "rate" if "unit_price" in fields else "changed"
            changes.append({"kind": kind, "code": lb["code"], "description": lb["description"], "before": line_view(la),
                            "after": line_view(lb), "fields": fields, "delta": money((lb["total"] or D0) - (la["total"] or D0))})
    for k, la in A.items():
        if k not in B:
            changes.append({"kind": "removed", "code": la["code"], "description": la["description"], "before": line_view(la),
                            "after": None, "fields": [], "delta": money(-(la["total"] or D0))})
    order = {"added": 0, "removed": 1, "quantity": 2, "rate": 3, "changed": 4}
    changes.sort(key=lambda c: (order[c["kind"]], c["code"] or ""))
    header = []
    for k, label in HEADER:
        x, y = hval(a, k), hval(b, k)
        header.append({"key": k, "label": label, "before": money(x), "after": money(y),
                       "delta": money(y - x) if x is not None and y is not None else None})
    return {"from": a["label"], "to": b["label"], "from_document": a["document"].id, "to_document": b["document"].id,
            "changes": changes, "header": header,
            "lines_delta": money(sum((Decimal(c["delta"]) for c in changes), D0))}


# ---------------------------------------------------------------- flags on the current version (EST-03..06)
def measured(text: str | None) -> tuple[Decimal, str] | None:
    m = re.fullmatch(r"\s*(\d[\d,]*(?:\.\d+)?)\s*([A-Za-z]{1,4})\s*", text or "")
    return (g.to_decimal(m.group(1)), m.group(2).upper()) if m else None


def flags(v: dict, inventory: list[dict], cov_decisions: dict[str, dict],
          where: dict | None = None) -> tuple[list[dict], list[dict], list[dict]]:
    """(flags, benchmarked lines, scope rows) for one estimate version. `where`: the loss's {"state", "loss_date"},
    which decide the public price records that may flag a line (pricing.REGION_POLICY)."""
    out, bench, scope = [], [], []
    lines = v["lines"]

    def flag(category: str, l: dict, title: str, rule: str, source: str, submitted: str, reference: str | None,
             rcv_impact: Decimal, refs: list, extra: dict | None = None):
        out.append({"category": category, "category_label": CATEGORY[category], "code": l["code"], "line": line_view(l),
                    "title": title, "rule": rule, "source": source, "submitted": submitted, "reference": reference,
                    "rcv_impact": money(rcv_impact), "acv_impact": money(acv_share(l, rcv_impact)),
                    "refs": l["refs"] + refs, **(extra or {})})

    # duplicates within the version (EST-05): near-identical work, same kind of action
    for j, b in enumerate(lines):
        for a in lines[:j]:
            wa, wb = words(a["description"]), words(b["description"])
            if len(wa & wb) >= 2 and overlap(wa, wb) >= 0.6 and action(a["description"]) == action(b["description"]):
                flag("duplicate", b, f"{b['code'] or 'Line'} may repeat {a['code'] or 'an earlier line'}",
                     "Near-duplicate description with the same kind of work", f"Line {a['code'] or a['row']} of this estimate",
                     f"{b['description']} · {usd(b['total'])}", f"{a['description']} · {usd(a['total'])}",
                     b["total"] or D0, a["refs"], {"other": line_view(a)})
                break

    # quantities against the adjuster's measured scope (EST-03)
    items = [i for i in inventory if not i.get("pre_existing")]
    for l in lines:
        if l["qty"] is None or not l["unit"] or l["unit_price"] is None:
            continue
        lt = adj.terms(l["description"])
        hits = [(i, m) for i in items if lt & adj.terms(i["values"].get("component"))
                for m in [measured(i["values"].get("measured"))] if m and m[1] == l["unit"]]
        if not hits:
            continue
        meas = sum((m[0] for _, m in hits), D0)
        if l["qty"] > meas * (1 + QTY_TOLERANCE_PCT / 100):
            over = l["qty"] - meas
            ids = ", ".join(str(i["item_id"] or i["values"].get("component")) for i, _ in hits)
            flag("quantity", l, f"{l['code']} quantity is above the adjuster's measured scope",
                 f"Estimate quantity vs measured quantity (+{QTY_TOLERANCE_PCT}% allowance)", f"Adjuster inventory {ids}",
                 f"{plain(l['qty'])} {l['unit']}", f"{plain(meas)} {l['unit']} measured", over * l["unit_price"],
                 [r for i, _ in hits for r in i.get("refs") or []], {"variance_qty": plain(over)})

    # unit prices against public records, or the demo reference on the seeded demo claim only (EST-04, AC-040; the
    # region policy and the demo scope are in pricing.py). Every priced line gets a row: a line nothing covers reads
    # "No public record" (basis "none") and is never flagged
    where = where or {}
    demo_list = bool(where.get("demo_list"))
    for l in lines:
        if l["unit_price"] is None or l["qty"] is None:
            continue
        ref = pricing.reference_for(l["description"], l["unit"], where.get("state"), where.get("loss_date"), demo_list)
        if not ref:
            bench.append({"code": l["code"], "description": l["description"], "unit": l["unit"],
                          "unit_price": money(l["unit_price"]), "reference": None, "reference_label": None,
                          "basis": "none", "within": None, "refs": l["refs"], "pricing_version": pricing.VERSION,
                          "policy": pricing.REGION_POLICY, "public": None})
            continue
        row = {"code": l["code"], "description": l["description"], "unit": l["unit"], "unit_price": money(l["unit_price"]),
               "reference": money(ref["unit_price"]), "reference_label": ref["label"], "basis": ref["basis"],
               "within": None, "refs": l["refs"], "pricing_version": pricing.VERSION, "policy": pricing.REGION_POLICY,
               "public": ref["public"]}
        bench.append(row)
        if ref["unit_price"] is None:  # public records shown as context only: nothing to check against
            continue
        above = l["unit_price"] > ref["unit_price"] * (1 + PRICE_TOLERANCE_PCT / 100)
        row["within"] = not above
        if above:
            public = ref["basis"] == "public"
            flag("price", l, f"{l['code']} unit price is above the {'public records' if public else 'reference'}",
                 f"Unit price vs {'the highest applicable public record' if public else 'reference'} "
                 f"(+{PRICE_TOLERANCE_PCT}% tolerance)", pricing.source_text(ref),
                 f"{usd(l['unit_price'])} / {l['unit']}", f"{usd(ref['unit_price'])} / {ref['unit']} ({ref['label']})",
                 (l["unit_price"] - ref["unit_price"]) * l["qty"], [],
                 {"pricing_version": pricing.VERSION, "pricing_basis": ref["basis"]})

    # scope against the adjuster inventory and coverage decisions (EST-06)
    for l in lines:
        desc = l["description"] or ""
        row = {"code": l["code"], "description": desc, "total": money(l["total"]), "refs": l["refs"], "items": []}
        scope.append(row)
        if re.search(GENERAL, desc, re.I):
            row.update(status="general", note="Mitigation or general conditions: supported by the loss without a damage item")
            continue
        lt, lw = adj.terms(desc), words(desc)
        hits = [i for i in inventory if (lt & adj.terms(i["values"].get("component")))
                or overlap(lw, words(i["values"].get("component"))) >= 0.5]
        current = [i for i in hits if not i.get("pre_existing")]
        nc = [i for i in current if (cov_decisions.get(i["subject"]) or {}).get("decision") == "not_covered"]
        row["items"] = [{"item_id": i["item_id"], "component": i["values"].get("component"), "pre_existing": bool(i.get("pre_existing")),
                         "coverage": (cov_decisions.get(i["subject"]) or {}).get("decision"), "refs": i.get("refs") or []} for i in hits]
        row.update(status="no_match" if not hits else "pre_existing_only" if not current
                   else "not_covered" if nc and len(nc) == len(current) else "in_scope",
                   note=None)
        if not hits:
            flag("out_of_scope", l, f"{l['code']} is not in the adjuster's damage inventory",
                 "Estimate line without a matching damage item", "Adjuster inventory", desc, "No matching damage item",
                 l["total"] or D0, [])
        elif not current:
            flag("out_of_scope", l, f"{l['code']} matches only damage noted as pre-existing",
                 "Estimate line linked only to pre-existing damage", "Adjuster inventory",
                 desc, ", ".join(str(i["item_id"]) for i in hits), l["total"] or D0, [r for i in hits for r in i.get("refs") or []])
        else:
            if nc and len(nc) == len(current):
                flag("out_of_scope", l, f"{l['code']} is linked to an item decided not covered",
                     "Estimate line vs coverage decision", "Coverage review", desc,
                     ", ".join(f"{i['item_id']}: not covered" for i in nc), l["total"] or D0, [r for i in nc for r in i.get("refs") or []])
    return out, bench, scope


def build(db: Session, claim: Claim) -> dict:
    from app.api.stages import decisions_for  # local import: the API module imports the rules

    vs = versions(db, claim)
    current = vs[-1] if vs else None
    inventory = adj.build(db, claim)["inventory"] if current else []
    loss = loss_state(db, claim)
    where = {"state": loss["state"], "loss_date": claim.loss_date, "demo_list": pricing.demo_list_for(claim.id)}
    fl, bench, scope = flags(current, inventory, decisions_for(db, claim.id, "coverage"), where) if current else ([], [], [])
    return {"versions": vs, "current": current, "reconciliation": reconcile(current) if current else [],
            "deltas": [delta(a, b) for a, b in zip(vs, vs[1:])], "flags": fl, "benchmarks": bench, "scope": scope,
            "price_coverage": price_coverage(current, bench, where["demo_list"]) if current else None,
            "loss_state": loss, "rule_version": settings.ruleset}


STATE_FROM = (("fnol", "property_address"), ("adjuster_report", "loss_location"))


def loss_state(db: Session, claim: Claim) -> dict:
    """The loss's state for the region policy (pricing.REGION_POLICY) and where it was read: the claim's property
    address, else the FNOL's property address, else the adjuster report's loss location (effective values, so a
    person's correction wins), with the refs of the words it was read from."""
    st = pricing.state_of(claim.property_address)
    if st:
        return {"state": st, "from": "claim", "refs": []}
    for doc_type, name in STATE_FROM:
        f = facts.fields(db, claim.id, doc_type).get(name)
        st = pricing.state_of(f["value"] if f else None)
        if st:
            return {"state": st, "from": doc_type, "refs": f.get("refs") or []}
    return {"state": None, "from": None, "refs": []}


def price_coverage(v: dict, bench: list[dict], demo_list: bool) -> dict:
    """How many of an estimate version's lines have an applicable public record (counts only, plan step 4): priced
    lines checked against an applicable record, shown with context records only, checked against the demo list (the
    demo claim only), and with no record."""
    n = {k: sum(1 for r in bench if r["basis"] == b) for k, b in
         (("applicable", "public"), ("context", "context"), ("demo", "demo"), ("none", "none"))}
    return {"lines": len(v["lines"]), "priced": len(bench), **n, "demo_list": demo_list, "version": pricing.VERSION}


def run(db: Session, claim_id: str, sink) -> None:
    claim = db.get(Claim, claim_id)
    b = build(db, claim)
    if not b["current"]:
        return
    cur = b["current"]
    for c in b["reconciliation"]:
        if c["ok"] is False:
            sink.add("estimate", f"EST.reconcile.{c['code']}", f"Estimate {cur['label']}: {c['label'].lower()} does not reconcile",
                     severity="high", category="reconciliation", key=cur["document"].id,
                     detail=f"Computed {c['computed'] or '—'}, printed {c['printed'] or '—'} (difference {c['difference'] or '—'}). "
                            f"{c['basis']}." if c["computed"] else c["basis"], refs=c["refs"])
    for f in b["flags"]:
        sink.add("estimate", f"EST.{f['category']}", f["title"], severity="medium", category=f["category"],
                 key=f"{cur['document'].id}:{f['code']}", amount=Decimal(f["acv_impact"]),
                 detail=f"{f['rule']}. Submitted {f['submitted']}; reference {f['reference'] or '—'} ({f['source']}). "
                        f"Potential impact {f['rcv_impact']} RCV / {f['acv_impact']} ACV. A potential variance for review, "
                        "not a finding of overcharging.",
                 refs=f["refs"], data={**{k: f[k] for k in ("code", "rule", "source", "submitted", "reference", "rcv_impact",
                                                            "acv_impact", "category_label")},
                                       **{k: f[k] for k in ("pricing_version", "pricing_basis") if k in f}})
