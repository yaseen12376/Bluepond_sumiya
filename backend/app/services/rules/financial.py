"""Invoices & financial validation (PRD 5.8, FIN-01..08, AC-042..047).

Invoice totals against their lines, duplicate invoices and charges, invoice lines against the current estimate, and
payment evidence. Every variance is potential leakage: it is grouped by category for a reviewer and counts as a
saving only after a reviewer confirms it (AC-046). Paid status comes from payment evidence a person verified, never
from an invoice label.
"""
from __future__ import annotations

import re
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Claim, Payment
from app.money import usd
from app.services import facts
from app.services.rules import estimate as est
from app.vision import grounding as g

D0 = Decimal("0")
TOLERANCE = Decimal("1.00")
MATCH_MIN = 0.5
CATEGORY = {"quantity": "Quantity above estimate", "price": "Price above estimate", "duplicate": "Duplicate charge",
            "out_of_scope": "Not in estimate", "total": "Invoice total"}
OVERHEAD = r"overhead|profit"


def fval(f: dict, k: str) -> str | None:
    return (f.get(k) or {}).get("value")


def invoices(db: Session, claim: Claim) -> list[dict]:
    rows = facts.rows(db, claim.id, "invoice")
    out = []
    for d in facts.docs_of(db, claim.id, "invoice"):
        f = facts.doc_fields(db, d)
        out.append({"document": d, "fields": f, "number": fval(f, "invoice_number"), "vendor": fval(f, "vendor"),
                    "date": g.parse_date(fval(f, "invoice_date")), "total": g.to_decimal(fval(f, "total")),
                    "lines": [est.to_line(r) for r in rows if r["document_id"] == d.id]})
    out.sort(key=lambda i: (i["date"] or i["document"].uploaded_at.date(), i["document"].uploaded_at))
    return out


def best_match(l: dict, lines: list[dict]) -> tuple[dict | None, float]:
    lw, la = est.words(l["description"]), est.action(l["description"])
    best, score = None, 0.0
    for e in lines:
        ew = est.words(e["description"])
        s = est.overlap(lw, ew)
        if not (lw & ew) or (la and est.action(e["description"]) and la != est.action(e["description"])):
            continue
        if l["unit"] and e["unit"] and l["unit"] == e["unit"]:
            s += 0.05  # same unit breaks ties
        if s > score:
            best, score = e, s
    return (best, score) if score >= MATCH_MIN else (None, score)


def build(db: Session, claim: Claim) -> dict:
    invs = invoices(db, claim)
    eb = est.build(db, claim)
    cur = eb["current"]
    elines = cur["lines"] if cur else []
    op_header = est.hval(cur, "overhead_profit") if cur else None
    flags: list[dict] = []

    def flag(cat: str, inv: dict, l: dict | None, title: str, detail: str, amount: Decimal, refs: list, extra: dict | None = None):
        flags.append({"category": cat, "category_label": CATEGORY[cat], "invoice": inv["number"], "document_id": inv["document"].id,
                      "row": l["row"] if l else None, "title": title, "detail": detail, "amount": est.money(amount),
                      "refs": refs, **(extra or {})})

    # invoice totals (AC-042)
    checks = []
    for inv in invs:
        lt = sum((l["total"] for l in inv["lines"] if l["total"] is not None), D0)
        ok = inv["total"] is not None and inv["lines"] and abs(lt - inv["total"]) <= TOLERANCE
        checks.append({"document_id": inv["document"].id, "invoice": inv["number"], "lines_total": est.money(lt),
                       "printed": est.money(inv["total"]), "ok": bool(ok) if inv["lines"] and inv["total"] is not None else None})
        if inv["lines"] and inv["total"] is not None and not ok:
            flag("total", inv, None, f"{inv['number']}: lines do not add up to the invoice total",
                 f"Lines total {usd(lt)}; printed total {usd(inv['total'])}.", D0,
                 (inv["fields"].get("total") or {}).get("refs") or [])

    # duplicates (FIN-03, AC-043): same number, same vendor+amount+date, or charges already billed by the vendor
    dup_lines: set[tuple[str, int]] = set()
    for j, b in enumerate(invs):
        for a in invs[:j]:
            same_no = b["number"] and a["number"] and g.norm(b["number"]) == g.norm(a["number"])
            same_vad = (b["vendor"] and a["vendor"] and g.norm(b["vendor"]) == g.norm(a["vendor"])
                        and b["total"] is not None and b["total"] == a["total"] and b["date"] == a["date"])
            if same_no or same_vad:
                why = "the same invoice number" if same_no else "the same vendor, amount and date"
                flag("duplicate", b, None, f"{b['number']} may duplicate {a['number']}", f"Both carry {why}.",
                     b["total"] or D0, (b["fields"].get("invoice_number") or {}).get("refs", []) + (a["fields"].get("invoice_number") or {}).get("refs", []),
                     {"other": a["number"], "other_document_id": a["document"].id, "match": why})
                dup_lines |= {(b["document"].id, l["row"]) for l in b["lines"]}
                break
        else:
            for l in b["lines"]:
                for a in invs[:j]:
                    if not (b["vendor"] and a["vendor"] and g.norm(b["vendor"]) == g.norm(a["vendor"])):
                        continue
                    hit = next((x for x in a["lines"] if len(est.words(x["description"]) & est.words(l["description"])) >= 2
                                and est.overlap(est.words(x["description"]), est.words(l["description"])) >= 0.6), None)
                    if hit:
                        flag("duplicate", b, l, f"{b['number']}: “{l['description']}” repeats a charge on {a['number']}",
                             f"Billed again after “{hit['description']}” ({usd(hit['total'])}) on {a['number']} "
                             f"by the same vendor.", l["total"] or D0, l["refs"] + hit["refs"],
                             {"other": a["number"], "other_document_id": a["document"].id, "match": "same vendor, similar charge"})
                        dup_lines.add((b["document"].id, l["row"]))
                        break

    # invoice lines against the current estimate (FIN-02/04)
    matched: dict[str, list[tuple[dict, dict]]] = {}
    recon = []
    for inv in invs:
        for l in inv["lines"]:
            key = (inv["document"].id, l["row"])
            if key in dup_lines:
                recon.append({"invoice": inv["number"], "document_id": inv["document"].id, "line": est.line_view(l),
                              "estimate": None, "status": "duplicate"})
                continue
            if re.search(OVERHEAD, l["description"] or "", re.I) and op_header is not None:
                ok = l["total"] is not None and abs(l["total"] - op_header) <= TOLERANCE
                recon.append({"invoice": inv["number"], "document_id": inv["document"].id, "line": est.line_view(l),
                              "estimate": {"code": "O&P", "description": "Overhead & profit (estimate header)",
                                           "total": est.money(op_header)}, "status": "match" if ok else "variance"})
                if l["total"] is not None and l["total"] > op_header + TOLERANCE:
                    flag("price", inv, l, f"{inv['number']}: overhead & profit above the estimate",
                         f"Billed {usd(l['total'])}; estimate {usd(op_header)}.", l["total"] - op_header,
                         l["refs"] + est.hrefs(cur, "overhead_profit"))
                continue
            e, score = best_match(l, elines)
            if e is None:
                recon.append({"invoice": inv["number"], "document_id": inv["document"].id, "line": est.line_view(l),
                              "estimate": None, "status": "not_in_estimate"})
                flag("out_of_scope", inv, l, f"{inv['number']}: “{l['description']}” is not in the estimate",
                     f"No line of estimate {cur['label'] if cur else ''} matches this charge.", l["total"] or D0, l["refs"])
                continue
            matched.setdefault(e["code"] or str(e["row"]), []).append((inv, l))
            recon.append({"invoice": inv["number"], "document_id": inv["document"].id, "line": est.line_view(l),
                          "estimate": est.line_view(e), "status": "match", "score": round(score, 2)})

    by_code = {(e["code"] or str(e["row"])): e for e in elines}
    variance_rows: dict[tuple[str, int], list[str]] = {}
    for code, pairs in matched.items():
        e = by_code[code]
        if e["unit"] == "LS" or any(l["unit"] == "LS" for _, l in pairs):
            billed = sum((l["total"] or D0 for _, l in pairs), D0)
            if e["total"] is not None and billed > e["total"] + TOLERANCE:
                inv, l = pairs[-1]
                flag("price", inv, l, f"{code}: billed amount above the estimate", f"Billed {usd(billed)} against "
                     f"{usd(e['total'])} for “{e['description']}”.", billed - e["total"], [r for _, x in pairs for r in x["refs"]] + e["refs"])
                variance_rows.setdefault((inv["document"].id, l["row"]), []).append("price")
            continue
        if e["qty"] is not None and e["unit_price"] is not None:
            qty = sum((l["qty"] or D0 for _, l in pairs), D0)
            if qty > e["qty"]:
                inv, l = pairs[-1]
                flag("quantity", inv, l, f"{inv['number']}: {code} quantity above the estimate",
                     f"Billed {est.plain(qty)} {e['unit']} against {est.plain(e['qty'])} {e['unit']} in estimate "
                     f"{cur['label']} at {usd(e['unit_price'])}.", (qty - e["qty"]) * e["unit_price"],
                     [r for _, x in pairs for r in x["refs"]] + e["refs"], {"estimate_code": code})
                variance_rows.setdefault((inv["document"].id, l["row"]), []).append("quantity")
            for inv, l in pairs:
                if l["unit_price"] is not None and l["unit_price"] > e["unit_price"]:
                    q = min(l["qty"] or D0, e["qty"])
                    flag("price", inv, l, f"{inv['number']}: {code} unit price above the estimate",
                         f"Billed {usd(l['unit_price'])} / {l['unit']} against {usd(e['unit_price'])} in estimate "
                         f"{cur['label']}, on {est.plain(q)} {e['unit']}.", (l["unit_price"] - e["unit_price"]) * q,
                         l["refs"] + e["refs"], {"estimate_code": code})
                    variance_rows.setdefault((inv["document"].id, l["row"]), []).append("price")
    for r in recon:
        if r["status"] == "match" and (r["document_id"], r["line"]["row"]) in variance_rows:
            r["status"] = "variance"
            r["variance"] = variance_rows[(r["document_id"], r["line"]["row"])]
    return {"invoices": invs, "checks": checks, "reconciliation": recon, "flags": flags, "estimate": cur,
            "rule_version": settings.ruleset}


# ---------------------------------------------------------------- payments (FIN-07)
def payment_evidence(db: Session, claim: Claim) -> list[dict]:
    """Payment records read from correspondence (e.g. a payment advice); each is verified by a person before use."""
    recorded = {p.evidence_document_id: p for p in db.scalars(select(Payment).where(Payment.claim_id == claim.id))}
    out = []
    for d in facts.docs_of(db, claim.id, "correspondence"):
        f = facts.doc_fields(db, d)
        amount = g.to_decimal(fval(f, "amount"))
        if amount is None:
            continue
        p = recorded.get(d.id)
        out.append({"document_id": d.id, "filename": d.filename, "payment_ref": fval(f, "payment_ref"),
                    "amount": est.money(amount), "date": fval(f, "payment_date"), "sender": fval(f, "sender"),
                    "refs": [r for k in ("payment_ref", "amount", "payment_date") for r in (f.get(k) or {}).get("refs") or []],
                    "fields": {k: f[k] for k in ("payment_ref", "amount", "payment_date") if k in f},
                    "payment_id": p.id if p else None, "status": p.status if p else "unverified"})
    return out


def run(db: Session, claim_id: str, sink) -> None:
    claim = db.get(Claim, claim_id)
    b = build(db, claim)
    for f in b["flags"]:
        sink.add("financials", f"FIN.{f['category']}", f["title"], severity="high" if f["category"] == "duplicate" else "medium",
                 category=f["category"], key=f"{f['document_id']}:{f['row'] or 0}:{f['category']}",
                 amount=Decimal(f["amount"]) if f["amount"] and Decimal(f["amount"]) else None,
                 detail=f["detail"] + (" Potential leakage for review; it is not a saving until a reviewer confirms it."
                                       if f["category"] != "total" else ""),
                 refs=f["refs"], data={k: f[k] for k in ("invoice", "category_label", "other", "match", "estimate_code") if k in f})
    for p in payment_evidence(db, claim):
        if p["status"] == "unverified":
            sink.add("financials", "FIN.payment_unverified", f"Payment {p['payment_ref'] or ''} on file is not verified".replace("  ", " "),
                     severity="medium", category="payment", key=p["document_id"], amount=Decimal(p["amount"]),
                     detail=f"{p['filename']} records a payment of {usd(p['amount'])}. Verify it before it is deducted as a prior payment.",
                     refs=p["refs"])
