"""Invoices & financial validation (PRD 5.8, FIN-01..08, AC-042..047).

Invoice totals against their lines, duplicate invoices and charges, invoice lines against the current estimate, and
payment evidence. Every variance is potential leakage: it is grouped by category for a reviewer and counts as a
saving only after a reviewer confirms it (AC-046). Paid status comes from payment evidence a person verified, never
from an invoice label.

Fewer false flags (B4, 14 Nov 2026): an invoice charge matches an estimate line by the line code it carries, its
normalized description or its words, and failing those by meaning (rules/semantic.py). A match by meaning clears the
"not in estimate" flag but never feeds the quantity or price checks. The charges of one invoice that match no line
are one finding (with their count and sum), so a reviewer decides them together; the screen still marks each line.
"""
from __future__ import annotations

import re
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Claim, Payment
from app.money import usd
from app.modules.payments import backup as bk
from app.services import billing, facts
from app.modules.payments import payapp
from app.services.rules import estimate as est
from app.services.rules import semantic
from app.vision import grounding as g

D0 = Decimal("0")
TOLERANCE = Decimal("1.00")
MATCH_MIN = 0.5
CATEGORY = {"quantity": "Quantity above estimate", "price": "Price above estimate", "duplicate": "Duplicate charge",
            "out_of_scope": "Not in estimate", "total": "Invoice total"}
OVERHEAD = r"overhead|profit"
CODE_AT_START = re.compile(r"\s*\(?([A-Za-z]{1,3}-?\d{1,4})\)?(?:\s*[-:|.)]\s*|\s+)")  # "A1 - Water extraction"
REFS_MAX = 24  # source refs kept on a finding that groups many charges


def measure(billed: Decimal, allowed: Decimal, unit: str | None = None, money: bool = False) -> dict:
    """What was billed against what the estimate allows, for the page's allowed-vs-billed bar (guided review, 5 Dec 2026):
    both figures as printed values, and the allowed part's whole-percent share of what was billed (display only; the
    browser draws widths from it and adds no money)."""
    share = int(allowed * 100 / billed) if billed > 0 else 0
    fmt = est.money if money else est.plain
    return {"billed": fmt(billed), "allowed": fmt(allowed), "unit": unit or None, "money": money,
            "allowed_pct": max(0, min(100, share))}


def fval(f: dict, k: str) -> str | None:
    return (f.get(k) or {}).get("value")


def invoices(db: Session, claim: Claim) -> list[dict]:
    rows = facts.rows(db, claim.id, "invoice")
    ctx = bk.on()
    out = []
    for d in facts.docs_of(db, claim.id, "invoice"):
        f = facts.doc_fields(db, d)
        mine = [r for r in rows if r["document_id"] == d.id]
        lines = [est.to_line(r) for r in mine]
        pages = None
        if ctx:  # context-v1: a line read under a quantity-only header has no printed amount (services/backup.py)
            pages = bk.Pages.of(db, d)
            for r, l in zip(mine, lines):
                chk = (r.get("cell_checks") or {}).get("total")
                l["total_status"] = chk.get("status") if isinstance(chk, dict) else chk
                l["priced"] = pages.priced(l["refs"])
                if l["priced"] is False and (l["total"] is not None or l["unit_price"] is not None):
                    # kept as read in the stored output; here it is not money (CLM-90010: 2.00 DA read as $4.00)
                    l["read_amounts"] = {"total": est.money(l["total"]), "unit_price": est.money(l["unit_price"])}
                    l["total"] = l["unit_price"] = None
        if payapp.on():  # payapp-v1: the page rows, to read a G702/G703 pay application from
            from app.services.docs import pages_of

            page_rows = pages_of(db, d)
        else:
            page_rows = None
        out.append({"document": d, "fields": f, "number": fval(f, "invoice_number"), "vendor": fval(f, "vendor"),
                    "date": g.parse_date(fval(f, "invoice_date")), "total": g.to_decimal(fval(f, "total")),
                    "lines": lines, "pages": pages, "page_rows": page_rows})
    out.sort(key=lambda i: (i["date"] or i["document"].uploaded_at.date(), i["document"].uploaded_at))
    return out


class Lines:
    """The estimate lines the charges are matched against, each read once: its normalized code and description, its
    words and its action (lexical, best_match, closest), and per action of a charge the lines it may match by meaning
    (meaning). Each charge re-read every line's text before: on CLM-90009 (946 charges, ~600 lines) that was 4.4 s of
    the 6 s /financials and /supporting took (2 Dec 2026). The same comparisons in the same order, so the same matches.
    The functions below take a plain list too."""

    def __init__(self, lines: list[dict]):
        self.lines = lines
        self.codes = {g.norm(e["code"]): e for e in lines if e["code"]}
        self.words = [est.words(e["description"]) for e in lines]
        self.actions = [est.action(e["description"]) for e in lines]
        self.by_norm: dict[str, list[int]] = {}
        self.by_word: dict[str, list[int]] = {}
        for k, (e, ws) in enumerate(zip(lines, self.words)):
            self.by_norm.setdefault(g.norm(e["description"] or ""), []).append(k)
            for w in ws:
                self.by_word.setdefault(w, []).append(k)
        self._pools: dict[str | None, tuple[semantic.Vectors, list[dict], semantic.Pool]] = {}

    def sharing(self, ws: set[str]) -> list[int]:
        """The lines that share a word with `ws`, in line order (any other line's word overlap is 0)."""
        return sorted({k for w in ws for k in self.by_word.get(w, ())})

    def by_meaning(self, vectors: semantic.Vectors, la: str | None) -> tuple[list[dict], semantic.Pool]:
        """The lines a charge whose action is `la` may match by meaning, and their vectors."""
        got = self._pools.get(la)
        if got is None or got[0] is not vectors:
            ok = [e for e, ea in zip(self.lines, self.actions) if e["description"] and not (la and ea and la != ea)]
            got = self._pools[la] = (vectors, ok, vectors.pool([e["description"] for e in ok]))
        return got[1], got[2]


def _lines(lines: list[dict] | Lines) -> Lines:
    return lines if isinstance(lines, Lines) else Lines(lines)


def best_match(l: dict, lines: list[dict] | Lines) -> tuple[dict | None, float]:
    ix = _lines(lines)
    lw, la = est.words(l["description"]), est.action(l["description"])
    best, score = None, 0.0
    for k in ix.sharing(lw):  # a line with no word in common is never a match
        e, ew, ea = ix.lines[k], ix.words[k], ix.actions[k]
        if la and ea and la != ea:
            continue
        s = est.overlap(lw, ew)
        if l["unit"] and e["unit"] and l["unit"] == e["unit"]:
            s += 0.05  # same unit breaks ties
        if s > score:
            best, score = e, s
    return (best, score) if score >= MATCH_MIN else (None, score)


def _compatible(l: dict, e: dict) -> bool:
    la, ea = est.action(l["description"]), est.action(e["description"])
    return not (la and ea and la != ea)


def lexical(l: dict, lines: list[dict] | Lines) -> tuple[dict | None, float, str | None]:
    """(estimate line, score, how) for an invoice charge: by the line code it carries (a code cell, or a lettered code
    such as "A1" opening its description), its normalized description, then its words (best_match)."""
    ix = _lines(lines)
    m = CODE_AT_START.match(l["description"] or "")
    for c in (l.get("code"), m.group(1) if m else None):
        if c and re.search(r"[A-Za-z]", c) and g.norm(c) in ix.codes:  # a bare number may be the invoice's own row number
            return ix.codes[g.norm(c)], 1.0, "code"
    nd = g.norm(l["description"] or "")
    la = est.action(l["description"]) if nd else None
    same = [ix.lines[k] for k in ix.by_norm.get(nd, ()) if not (la and ix.actions[k] and la != ix.actions[k])] if nd else []
    if same:
        return next((e for e in same if l["unit"] and e["unit"] == l["unit"]), same[0]), 1.0, "description"
    e, score = best_match(l, ix)
    return (e, score, "words") if e is not None else (None, score, None)


def meaning(l: dict, lines: list[dict] | Lines, vectors: semantic.Vectors | None) -> tuple[dict | None, float | None]:
    """The estimate line closest in meaning to a charge no line matches otherwise, when it clears THRESHOLD."""
    if not vectors or not vectors.has(l["description"]):
        return None, None
    ok, pool = _lines(lines).by_meaning(vectors, est.action(l["description"]))
    best = pool.best(l["description"])
    if best and best[1] >= semantic.THRESHOLD:
        return ok[best[0]], round(best[1], 3)
    return None, round(best[1], 3) if best else None


def out_of_scope_groups(flags: list[dict], label: str | None) -> dict[str, dict]:
    """The charges of each invoice that match no estimate line, as one finding per invoice: {document_id: {invoice,
    lines, rows, amount, unprinted, unprinted_lines, title, detail, refs}}. `unprinted`: the part of the amount the
    invoice does not print where its charges point (the model's reading; counted, and marked on the screens)."""
    by: dict[str, list[dict]] = {}
    for f in flags:
        if f["category"] == "out_of_scope":
            by.setdefault(f["document_id"], []).append(f)
    out = {}
    for doc, fl in by.items():
        n, total = len(fl), sum((Decimal(f["amount"]) for f in fl if f["amount"]), D0)
        loose = [f for f in fl if f.get("amount_printed") is False and f["amount"] and Decimal(f["amount"])]
        inv = fl[0]["invoice"]
        if n == 1:
            title, detail = fl[0]["title"], fl[0]["detail"]
        else:
            title = f"{inv}: {n} charges are not in the estimate"
            detail = (f"No line of estimate {label or ''} matches {n} charges on this invoice, {usd(total)} in all. "
                      "One decision covers them; each is marked on the invoice.").replace("estimate  ", "estimate ")
        out[doc] = {"invoice": inv, "lines": n, "rows": [f["row"] for f in fl], "amount": est.money(total),
                    "unprinted": est.money(sum((Decimal(f["amount"]) for f in loose), D0)), "unprinted_lines": len(loose),
                    "title": title, "detail": detail, "refs": [r for f in fl for r in f["refs"]][:REFS_MAX]}
    return out


# ---------------------------------------------------------------- side by side (leak-v1, 30 Nov 2026)
# Each flag carries what a reviewer needs to confirm or deny it in one view: the invoice charge on one side, what it is
# checked against on the other (the estimate line, the earlier invoice's charge, the estimate's O&P, or, for a charge in
# no line, the estimate lines nearest it), the steps of the amount, and whether each amount used is printed where its
# line points (the cell checks). An amount the page does not print is the model's reading: it still counts as potential
# leakage (the user's choice, 30 Nov 2026) and every screen says so ("amount_printed": False).
CLOSEST = 3  # estimate lines shown beside a charge that matches none
NAME_MAX = 56
LEAD_NO = re.compile(r"^(\d{1,4})\.\s+(\S.*)$")


def item_name(l: dict) -> str:
    """What a charge or a line is, then where it is: "Dehumidifier - per 24 hour period (line 10)". The title used to
    lead with the invoice and a bare line number ("134281: 10 quantity above the estimate")."""
    desc = re.sub(r"\s+", " ", str(l.get("description") or "")).strip()
    code = str(l.get("code") or "").strip()
    m = LEAD_NO.match(desc)
    if m and not code:  # "320. Texture drywall": the line number the description opens with
        code, desc = m.group(1), m.group(2)
    if len(desc) > NAME_MAX:
        desc = desc[: NAME_MAX - 1].rstrip() + "…"
    where = f"line {code}" if code.isdigit() else code
    if desc:
        return f"{desc} ({where})" if where else desc
    return est.line_name(l)


def printed_all(*marks: bool | None) -> bool | None:
    """The amounts a figure is worked out from are all printed where their lines point (True), one is not (False: the
    model's reading), or they were not checked (None)."""
    if any(m is False for m in marks):
        return False
    return True if marks and all(m is True for m in marks) else None


def _pr(l: dict, k: str) -> bool | None:
    return (l.get("printed") or {}).get(k)


def field_printed(fields: dict, key: str) -> bool | None:
    return est.printed_cell((fields.get(key) or {}).get("check"))


def side_line(l: dict) -> dict:
    return {"output_id": l["output_id"], "document_id": l["document_id"], "row": l["row"], "code": l["code"],
            "description": l["description"], "name": item_name(l), "room": l.get("room"), "unit": l["unit"],
            "qty": est.plain(l["qty"]), "unit_price": est.money(l["unit_price"]), "total": est.money(l["total"]),
            "printed": l.get("printed") or {}, "refs": l["refs"] or []}


def side(role: str, label: str, document_id: str | None, lines: list[dict] | tuple = (), refs: list | None = None,
         values: list[dict] | None = None, note: str | None = None) -> dict:
    """One side of a comparison: who says it ("Invoice", "Estimate", "Earlier invoice"), the document, its lines, the
    other values it prints (an invoice's number and total, the estimate's O&P), and where."""
    ls = list(lines)
    return {"role": role, "label": label, "document_id": document_id, "lines": [side_line(x) for x in ls],
            "values": values or [], "note": note,
            "refs": (refs if refs is not None else [r for x in ls for r in x["refs"] or []])[:REFS_MAX]}


def step(label: str, value: Decimal | str | None, op: str | None = None, printed: bool | None = None,
         result: bool = False, unit: str | None = None, qty: bool = False) -> dict:
    """One step of how an amount is worked out ("Billed 4 EA" − "Estimate allows 1 EA" = "3 EA over" × ...). A
    quantity carries `qty` (and its unit); any other value is money."""
    v = None if value is None else (est.plain(value) if qty else est.money(value)) if isinstance(value, Decimal) else value
    return {"label": label, "value": v, "unit": unit, "qty": qty, "op": op, "printed": printed, "result": result}


def closest(l: dict, lines: list[dict] | Lines, n: int = CLOSEST) -> list[dict]:
    """The estimate lines nearest a charge that matches none, by the share of words they have in common: what a
    reviewer reads before agreeing the charge is not in the estimate."""
    ix = _lines(lines)
    lw = est.words(l["description"])
    scored = []
    for k in ix.sharing(lw):  # in line order, so equal scores keep their order in the sort below
        e = ix.lines[k]
        s = est.overlap(lw, ix.words[k])
        if s > 0:
            scored.append((s + (0.05 if l["unit"] and e["unit"] == l["unit"] else 0.0), e))
    scored.sort(key=lambda x: -x[0])
    return [{**side_line(e), "score": round(min(s, 1.0), 2)} for s, e in scored[:n]]


def inv_label(inv: dict) -> str:
    return f"Invoice {inv['number']}" if inv["number"] else inv["document"].filename


INVOICE_KEYS = (("invoice_number", "Invoice number"), ("vendor", "Vendor"), ("invoice_date", "Date"), ("total", "Total"))


def inv_values(inv: dict) -> list[dict]:
    """An invoice's header as one side of a duplicate check shows it."""
    return [{"label": lbl, "value": est.money(inv["total"]) if k == "total" else fval(inv["fields"], k),
             "money": k == "total", "printed": field_printed(inv["fields"], k)} for k, lbl in INVOICE_KEYS]


def inv_refs(inv: dict) -> list:
    return [r for k, _ in INVOICE_KEYS for r in (inv["fields"].get(k) or {}).get("refs") or []]


def billed_side(pairs: list[tuple[dict, dict]]) -> dict:
    """The charges billed against one estimate line, on one invoice or several."""
    invs = list({i["document"].id: i for i, _ in pairs}.values())
    return side("Invoice", inv_label(invs[0]) if len(invs) == 1 else f"{len(invs)} invoices", invs[0]["document"].id,
                [x for _, x in pairs])


def total_context(inv: dict, checks: list[dict], flag) -> None:
    """context-v1 (services/backup.py): the invoice total against what its lines and its backup really print. Lines
    with no printed price are never added up against a dollar total; a quantity-only backup is tied to its own printed
    grand total; a mismatch is raised only on lines that are money, all read and found where they are printed."""
    trefs = (inv["fields"].get("total") or {}).get("refs") or []
    r = bk.total_check(inv.get("pages"), inv["total"], inv["lines"], trefs)
    bkp = r["backup"]
    checks.append({"document_id": inv["document"].id, "invoice": inv["number"], "lines_total": est.money(r["lines_total"]),
                   "printed": est.money(inv["total"]), "ok": r["ok"], "basis": r["basis"], "label": r["label"],
                   "compared": est.money(r["compared"]), "reason": r["reason"], "backup": bkp,
                   "adjustments": r["adjustments"], "unpriced": r["unpriced"], "version": r["version"]})
    if r["ok"] is not False:
        return
    tp = field_printed(inv["fields"], "total")
    if r["basis"] == "backup_differs":
        left = side("Backup", inv_label(inv), inv["document"].id, refs=bkp["refs"],
                    values=[{"label": bkp["label"].strip().capitalize(), "value": est.money(r["compared"]), "money": True,
                             "printed": True}])
        title = f"{inv['number']}: the invoice total differs from its backup's {bkp['label'].strip().lower()}"
        detail = (f"Its lines print quantities only, so they are not added up. Backup {bkp['label'].strip().lower()} "
                  f"(page {bkp['page']}) {usd(r['compared'])}; printed invoice total {usd(inv['total'])}.")
        first = step(f"Backup {bkp['label'].strip().lower()}", r["compared"], printed=True)
    else:
        left = side("Invoice lines", inv_label(inv), inv["document"].id, refs=[x for l in inv["lines"] for x in l["refs"] or []],
                    values=[{"label": r["label"] or "Lines add up to", "value": est.money(r["compared"]), "money": True,
                             "printed": None}])
        title = f"{inv['number']}: lines do not add up to the invoice total"
        detail = f"Lines total {usd(r['compared'])}; printed total {usd(inv['total'])}."
        first = step("The lines add up to", r["compared"])
    flag("total", inv, None, title, detail, D0, trefs + (bkp["refs"] if bkp else []),
         compare={"left": left,
                  "right": side("Printed total", inv_label(inv), inv["document"].id, refs=trefs,
                                values=[{"label": "Total", "value": est.money(inv["total"]), "money": True, "printed": tp}]),
                  "steps": [first, step("Printed total", inv["total"], "−", tp),
                            step("Difference", r["compared"] - inv["total"], "=", result=True)]})


def category_line(inv: dict, l: dict, d: dict, recon: list, flag, est_label: str, est_doc: str | None) -> bool:
    """payapp-v1: a pay application's category line against the estimate's category recap (services/payapp.py `d`).
    True when it was reconciled here: a match, or billed above the category's total (a "price" flag for the
    difference). False: no category decision, the line goes through the usual checks."""
    if d["status"] not in ("match", "over"):
        return False
    where = f"Recap by Category, page {d['page']}"
    row = {"invoice": inv["number"], "document_id": inv["document"].id, "line": est.line_view(l),
           "estimate": {"code": "Recap", "description": f"{d['category']} ({where})", "total": d["allowed"],
                        "refs": d["estimate_refs"]},
           "status": "match", "how": d["how"], "category": d["category"]}
    if d["status"] == "match":
        recon.append(row)
        return True
    billed, allowed = Decimal(d["billed"]), Decimal(d["allowed"])
    recon.append({**row, "status": "variance", "variance": ["price"]})
    printed = d.get("printed")
    flag("price", inv, l, f"{d['category']}: billed {usd(billed)} to date, the estimate's category totals {usd(allowed)}",
         f"The pay application bills {usd(billed)} to date for {d['category']}; the estimate's {where} totals "
         f"{usd(allowed)} for it.", billed - allowed, (d["billed_refs"] or []) + d["estimate_refs"],
         {"measure": measure(billed, allowed, money=True)},
         compare={"left": side("Invoice", inv_label(inv), inv["document"].id, [l]),
                  "right": side("Estimate", est_label, est_doc, refs=d["estimate_refs"],
                                values=[{"label": f"{d['category']} ({where})", "value": d["allowed"], "money": True,
                                         "printed": True}]),
                  "steps": [step("Billed to date", billed, printed=printed),
                            step("The estimate's category total", allowed, "−", True),
                            step("Above the estimate", billed - allowed, "=", result=True)]},
         printed=printed_all(printed, True))
    return True


def summary_line_flags(invs: list[dict], pays: dict[str, dict], skip: set[str], flag, est_label: str,
                       est_doc: str | None) -> None:
    """payapp-v1: a pay application's O&P or tax line billed above the estimate's summary value (a "price" flag)."""
    for inv in invs:
        card = (pays.get(inv["document"].id) or {}).get("pay_app")
        if not card or inv["document"].id in skip:
            continue
        for s in card["summary_lines"]:
            if s["status"] != "over":
                continue
            billed, allowed = Decimal(s["billed"]), Decimal(s["allowed"])
            flag("price", inv, None, f"{s['description']}: billed {usd(billed)}, the estimate's summary prints {usd(allowed)}",
                 f"The pay application bills {usd(billed)} for {s['description']}; the estimate's summary (page "
                 f"{s['page']}, “{s['label']}”) prints {usd(allowed)}.", billed - allowed,
                 s["billed_refs"] + s["estimate_refs"], {"subject": f"payapp:{s['key']}"},
                 compare={"left": side("Invoice", inv_label(inv), inv["document"].id, refs=s["billed_refs"],
                                       values=[{"label": s["description"], "value": s["billed"], "money": True,
                                                "printed": True}]),
                          "right": side("Estimate", est_label, est_doc, refs=s["estimate_refs"],
                                        values=[{"label": s["label"], "value": s["allowed"], "money": True,
                                                 "printed": True}]),
                          "steps": [step("Billed", billed, printed=True), step("The estimate's summary", allowed, "−", True),
                                    step("Above the estimate", billed - allowed, "=", result=True)]},
                 printed=True)


def job_context(db: Session, invs: list[dict], cur: dict | None) -> dict[str, dict]:
    """context-v1: for each invoice, whether the current estimate is the same job (services/backup.same_job). Only a
    "different" verdict changes anything: that invoice's charges are not compared with this estimate."""
    if not cur or not cur["lines"]:
        return {}
    epages = bk.Pages.of(db, cur["document"])
    claim = cur["document"].claim
    # the claim and policy numbers are on every document of the claim: never a job id (context-v1.1)
    same_claim = {claim.id, claim.policy_number or ""} if claim else set()
    est_ids = bk.job_ids(epages, cur["fields"], skip=same_claim)
    out = {}
    for inv in invs:
        skip = same_claim | {inv["number"] or "", fval(inv["fields"], "invoice_number") or "",
                             fval(inv["fields"], "claim_number") or "", fval(inv["fields"], "policy_number") or ""}
        inv_ids = bk.job_ids(inv.get("pages"), inv["fields"], skip=skip)
        out[inv["document"].id] = bk.same_job(inv_ids, est_ids, bk.same_work_share(inv["lines"], cur["lines"]))
    return out


def build(db: Session, claim: Claim, embed: str = "cached") -> dict:
    """The invoice checks. embed="compute" (the rule run) may ask the embedding model for the vectors it lacks; the
    screens use "cached" (est.build)."""
    invs = invoices(db, claim)
    eb = est.build(db, claim, embed=embed)
    cur = eb["current"]
    elines = cur["lines"] if cur else []
    op_header = est.hval(cur, "overhead_profit") if cur else None
    flags: list[dict] = []

    est_label = f"Estimate {cur['label']}" if cur else "Estimate"
    est_doc = cur["document"].id if cur else None

    def flag(cat: str, inv: dict, l: dict | None, title: str, detail: str, amount: Decimal, refs: list, extra: dict | None = None,
             compare: dict | None = None, printed: bool | None = None):
        flags.append({"category": cat, "category_label": CATEGORY[cat], "invoice": inv["number"], "document_id": inv["document"].id,
                      "row": l["row"] if l else None, "title": title, "detail": detail, "amount": est.money(amount),
                      "refs": refs, "compare": compare, "amount_printed": printed, **(extra or {})})

    # invoice totals (AC-042)
    checks = []
    for inv in invs:
        if bk.on():
            total_context(inv, checks, flag)
            continue
        lt = sum((l["total"] for l in inv["lines"] if l["total"] is not None), D0)
        ok = inv["total"] is not None and inv["lines"] and abs(lt - inv["total"]) <= TOLERANCE
        checks.append({"document_id": inv["document"].id, "invoice": inv["number"], "lines_total": est.money(lt),
                       "printed": est.money(inv["total"]), "ok": bool(ok) if inv["lines"] and inv["total"] is not None else None})
        if inv["lines"] and inv["total"] is not None and not ok:
            trefs = (inv["fields"].get("total") or {}).get("refs") or []
            tp = field_printed(inv["fields"], "total")
            flag("total", inv, None, f"{inv['number']}: lines do not add up to the invoice total",
                 f"Lines total {usd(lt)}; printed total {usd(inv['total'])}.", D0, trefs,
                 compare={"left": side("Invoice lines", inv_label(inv), inv["document"].id,
                                       refs=[r for x in inv["lines"] for r in x["refs"] or []],
                                       values=[{"label": f"{len(inv['lines'])} lines add up to", "value": est.money(lt), "money": True,
                                                "printed": None}]),
                          "right": side("Printed total", inv_label(inv), inv["document"].id, refs=trefs,
                                        values=[{"label": "Total", "value": est.money(inv["total"]), "money": True, "printed": tp}]),
                          "steps": [step("The lines add up to", lt), step("Printed total", inv["total"], "−", tp),
                                    step("Difference", lt - inv["total"], "=", result=True)]})

    # payapp-v1 (PAY_APPS): billing corrections that net to zero, and a G702/G703 pay application's category, O&P and
    # tax lines against the estimate's category recap and summary (services/payapp.py)
    pays: dict[str, dict] = {}
    if payapp.on():
        from app.services.docs import pages_of

        est_pages = pages_of(db, cur["document"]) if cur else None
        for inv in invs:
            pays[inv["document"].id] = payapp.review(inv, est_pages, est_doc)
    decided = {(did, row): d for did, r in pays.items() for row, d in r["lines"].items()}
    corrected = {k for k, d in decided.items() if d["status"] == "correction"}

    # duplicates (FIN-03, AC-043): same number, same vendor+amount+date, or charges already billed by the vendor
    dup_lines: set[tuple[str, int]] = set()
    for j, b in enumerate(invs):
        for a in invs[:j]:
            same_no = b["number"] and a["number"] and g.norm(b["number"]) == g.norm(a["number"])
            same_vad = (b["vendor"] and a["vendor"] and g.norm(b["vendor"]) == g.norm(a["vendor"])
                        and b["total"] is not None and b["total"] == a["total"] and b["date"] == a["date"])
            if same_no or same_vad:
                why = "the same invoice number" if same_no else "the same vendor, amount and date"
                bp = field_printed(b["fields"], "total")
                flag("duplicate", b, None, f"{b['number']} may duplicate {a['number']}", f"Both carry {why}.",
                     b["total"] or D0, (b["fields"].get("invoice_number") or {}).get("refs", []) + (a["fields"].get("invoice_number") or {}).get("refs", []),
                     {"other": a["number"], "other_document_id": a["document"].id, "match": why},
                     compare={"left": side("This invoice", inv_label(b), b["document"].id, refs=inv_refs(b), values=inv_values(b)),
                              "right": side("Earlier invoice", inv_label(a), a["document"].id, refs=inv_refs(a), values=inv_values(a)),
                              "same": why, "steps": [step("Billed again", b["total"], printed=bp, result=True)]},
                     printed=bp)
                dup_lines |= {(b["document"].id, l["row"]) for l in b["lines"]}
                break
        else:
            for l in b["lines"]:
                if (b["document"].id, l["row"]) in corrected:
                    continue  # a billing correction's lines bill nothing together: never "billed again"
                bl = billing.bills_for(l["description"], l.get("code"))
                for a in invs[:j]:
                    if not (b["vendor"] and a["vendor"] and g.norm(b["vendor"]) == g.norm(a["vendor"])):
                        continue
                    # bills-v1: the same work on the same item, or a word-for-word copy (services/billing.py); sharing
                    # words was enough until 1 Dec 2026
                    hit = m = None
                    for x in a["lines"]:
                        bx = billing.bills_for(x["description"], x.get("code"))
                        m = billing.compare(x, bx, l, bl)
                        if m["kind"]:
                            hit = x
                            break
                    if hit:
                        both = (billing.shared_phrase(m, bx).lower() if m["kind"] == "work"
                                else "the same description, quantity and price")
                        flag("duplicate", b, l, f"{item_name(l)}: also billed on {inv_label(a)}",
                             f"Billed again after “{hit['description']}” ({usd(hit['total'])}) on {a['number']} "
                             f"by the same vendor: both bill {both}.", l["total"] or D0, l["refs"] + hit["refs"],
                             {"other": a["number"], "other_document_id": a["document"].id,
                              "match": "same vendor, same work on the same item" if m["kind"] == "work"
                              else "same vendor, word-for-word copy"},
                             compare={"left": side("This invoice", inv_label(b), b["document"].id, [l]),
                                      "right": side("Earlier invoice", inv_label(a), a["document"].id, [hit]),
                                      # read after "Both carry" in the side-by-side drawer (components/Compare.tsx)
                                      "same": f"the same vendor and the same charge: {both}",
                                      "steps": [step("Charged again", l["total"], printed=_pr(l, "total"), result=True)]},
                             printed=_pr(l, "total"))
                        dup_lines.add((b["document"].id, l["row"]))
                        break

    # invoice lines against the current estimate (FIN-02/04): by code, description or words, then by meaning
    # context-v1: an invoice for another job than the current estimate's is not compared with it (services/backup.py)
    jobs = job_context(db, invs, cur) if bk.on() else {}
    other_job = {d for d, j in jobs.items() if j["verdict"] == "different"}

    def plain_charge(inv: dict, l: dict) -> bool:
        return (inv["document"].id, l["row"]) not in dup_lines and inv["document"].id not in other_job and not (
            re.search(OVERHEAD, l["description"] or "", re.I) and op_header is not None) and (
            (inv["document"].id, l["row"]) not in decided)

    ix = Lines(elines)  # each estimate line read once for all the charges
    lex = {(inv["document"].id, l["row"]): lexical(l, ix) for inv in invs for l in inv["lines"] if plain_charge(inv, l)}
    vec = None
    if elines and semantic.mode() != "off":
        need = [l["description"] for inv in invs for l in inv["lines"]
                if l["description"] and (inv["document"].id, l["row"]) in lex and lex[(inv["document"].id, l["row"])][0] is None]
        if need:
            vec = semantic.Vectors(db, need + [e["description"] for e in elines if e["description"]],
                                   compute=embed == "compute")
    matched: dict[str, list[tuple[dict, dict]]] = {}
    recon = []
    for inv in invs:
        for l in inv["lines"]:
            key = (inv["document"].id, l["row"])
            if key in dup_lines:
                recon.append({"invoice": inv["number"], "document_id": inv["document"].id, "line": est.line_view(l),
                              "estimate": None, "status": "duplicate"})
                continue
            pd = decided.get(key)
            if pd and pd["status"] == "correction":  # payapp-v1: lines that net to zero bill nothing, never leakage
                recon.append({"invoice": inv["number"], "document_id": inv["document"].id, "line": est.line_view(l),
                              "estimate": None, "status": "correction",
                              "correction": {"rows": pd["rows"], "net": pd["net"]}})
                continue
            if pd and key[0] not in other_job and elines is not None:  # a pay application's category line
                if category_line(inv, l, pd, recon, flag, est_label, est_doc):
                    continue
            if key[0] in other_job:  # another job's estimate: nothing to reconcile the charge with here
                recon.append({"invoice": inv["number"], "document_id": inv["document"].id, "line": est.line_view(l),
                              "estimate": None, "status": "separate_scope", "why": "different_job"})
                continue
            if not elines:  # PRD v2.1 §12.2: an invoice-only file is kept; its reconciliation waits for an estimate or scope
                recon.append({"invoice": inv["number"], "document_id": inv["document"].id, "line": est.line_view(l),
                              "estimate": None, "status": "pending"})
                continue
            if re.search(OVERHEAD, l["description"] or "", re.I) and op_header is not None:
                ok = l["total"] is not None and abs(l["total"] - op_header) <= TOLERANCE
                recon.append({"invoice": inv["number"], "document_id": inv["document"].id, "line": est.line_view(l),
                              "estimate": {"code": "O&P", "description": "Overhead & profit (estimate header)",
                                           "total": est.money(op_header)}, "status": "match" if ok else "variance"})
                if l["total"] is not None and l["total"] > op_header + TOLERANCE:
                    hp = field_printed(cur["fields"], "overhead_profit")
                    flag("price", inv, l, f"Overhead & profit: billed {usd(l['total'])}, the estimate allows {usd(op_header)}",
                         f"Billed {usd(l['total'])}; estimate {usd(op_header)}.", l["total"] - op_header,
                         l["refs"] + est.hrefs(cur, "overhead_profit"),
                         compare={"left": side("Invoice", inv_label(inv), inv["document"].id, [l]),
                                  "right": side("Estimate", est_label, est_doc, refs=est.hrefs(cur, "overhead_profit"),
                                                values=[{"label": "Overhead & profit", "value": est.money(op_header), "money": True,
                                                         "printed": hp}]),
                                  "steps": [step("Billed", l["total"], printed=_pr(l, "total")),
                                            step("Estimate allows", op_header, "−", hp),
                                            step("Above the estimate", l["total"] - op_header, "=", result=True)]},
                         printed=printed_all(_pr(l, "total"), hp))
                continue
            e, score, how = lex.get(key) or lexical(l, ix)
            if e is None:
                e, sim = meaning(l, ix, vec)
                if e is not None:  # clears the flag; the quantity and price checks still need a match by code or words
                    recon.append({"invoice": inv["number"], "document_id": inv["document"].id, "line": est.line_view(l),
                                  "estimate": est.line_view(e), "status": "match", "score": sim, "how": "meaning"})
                    continue
                tried = bool(vec) and vec.has(l["description"])
                recon.append({"invoice": inv["number"], "document_id": inv["document"].id, "line": est.line_view(l),
                              "estimate": None, "status": "not_in_estimate"})
                how = f"code, description or words{' or meaning' if tried else ''}"
                flag("out_of_scope", inv, l, f"{item_name(l)}: not in the estimate",
                     f"No line of estimate {cur['label'] if cur else ''} matches this charge by {how}.", l["total"] or D0, l["refs"],
                     # no total read on the line (a quantity, no price): it adds nothing, and the page says "no amount
                     # read" rather than $0.00 (guided review, 5 Dec 2026)
                     {"unread": True} if l["total"] is None else None,
                     compare={"left": side("Invoice", inv_label(inv), inv["document"].id, [l]),
                              "right": side("Estimate", est_label, est_doc, refs=[],
                                            note=f"No line matches this charge by {how}."),
                              "closest": closest(l, ix),
                              "steps": [step("Not in the estimate", l["total"] or D0, printed=_pr(l, "total"), result=True)]},
                     printed=_pr(l, "total"))
                continue
            matched.setdefault(e["code"] or str(e["row"]), []).append((inv, l))
            recon.append({"invoice": inv["number"], "document_id": inv["document"].id, "line": est.line_view(l),
                          "estimate": est.line_view(e), "status": "match", "score": round(score, 2), "how": how})

    if pays:
        summary_line_flags(invs, pays, other_job, flag, est_label, est_doc)

    # PRD v2.1 §12.2: reconciliation waits "until a comparable estimate or supported scope is available". An invoice
    # none of whose charges matches any estimate line (a mitigation contractor's or an expert's bill against a repair
    # estimate) has no comparable scope in it: one review callout for the invoice, not an "out of scope" flag per charge.
    # An invoice with at least one matching charge keeps its per-charge flags (CLM-78452's AquaDry invoice).
    hit = {r["document_id"] for r in recon if r["status"] in ("match", "variance")}
    separate = {inv["document"].id for inv in invs if elines and inv["document"].id not in hit
                and any(r["document_id"] == inv["document"].id and r["status"] == "not_in_estimate" for r in recon)}
    separate |= other_job
    if separate:
        flags[:] = [f for f in flags if not (f["category"] == "out_of_scope" and f["document_id"] in separate)]
        for r in recon:
            if r["document_id"] in separate and r["status"] == "not_in_estimate":
                r["status"] = "separate_scope"

    by_code = {(e["code"] or str(e["row"])): e for e in elines}
    variance_rows: dict[tuple[str, int], list[str]] = {}
    for code, pairs in matched.items():
        e = by_code[code]
        if e["unit"] == "LS" or any(l["unit"] == "LS" for _, l in pairs):
            billed = sum((l["total"] or D0 for _, l in pairs), D0)
            if e["total"] is not None and billed > e["total"] + TOLERANCE:
                inv, l = pairs[-1]
                bp = printed_all(*[_pr(x, "total") for _, x in pairs])
                flag("price", inv, l, f"{item_name(e)}: billed {usd(billed)}, the estimate allows {usd(e['total'])}",
                     f"Billed {usd(billed)} against {usd(e['total'])} for “{e['description']}”.", billed - e["total"],
                     [r for _, x in pairs for r in x["refs"]] + e["refs"], {"measure": measure(billed, e["total"], money=True)},
                     compare={"left": billed_side(pairs), "right": side("Estimate", est_label, est_doc, [e]),
                              "steps": [step("Billed", billed, printed=bp), step("Estimate allows", e["total"], "−", _pr(e, "total")),
                                        step("Above the estimate", billed - e["total"], "=", result=True)]},
                     printed=printed_all(bp, _pr(e, "total")))
                variance_rows.setdefault((inv["document"].id, l["row"]), []).append("price")
            continue
        if e["qty"] is not None and e["unit_price"] is not None:
            qty = sum((l["qty"] or D0 for _, l in pairs), D0)
            unit = e["unit"] or ""
            if qty > e["qty"]:
                inv, l = pairs[-1]
                bq = printed_all(*[_pr(x, "qty") for _, x in pairs])
                billed_q, allowed_q = (f"{est.plain(x)} {unit}".strip() for x in (qty, e["qty"]))
                flag("quantity", inv, l, f"{item_name(e)}: billed {billed_q}, the estimate allows {allowed_q}",
                     f"Billed {est.plain(qty)} {e['unit']} against {est.plain(e['qty'])} {e['unit']} in estimate "
                     f"{cur['label']} at {usd(e['unit_price'])}.", (qty - e["qty"]) * e["unit_price"],
                     [r for _, x in pairs for r in x["refs"]] + e["refs"],
                     {"estimate_code": code, "measure": measure(qty, e["qty"], unit)},
                     compare={"left": billed_side(pairs), "right": side("Estimate", est_label, est_doc, [e]),
                              "steps": [step("Billed", qty, printed=bq, unit=unit, qty=True),
                                        step("Estimate allows", e["qty"], "−", _pr(e, "qty"), unit=unit, qty=True),
                                        step("Over the estimate", qty - e["qty"], "=", unit=unit, qty=True),
                                        step("Estimate unit price", e["unit_price"], "×", _pr(e, "unit_price")),
                                        step("Potential leakage", (qty - e["qty"]) * e["unit_price"], "=", result=True)]},
                     printed=printed_all(bq, _pr(e, "qty"), _pr(e, "unit_price")))
                variance_rows.setdefault((inv["document"].id, l["row"]), []).append("quantity")
            for inv, l in pairs:
                if l["unit_price"] is not None and l["unit_price"] > e["unit_price"]:
                    q = min(l["qty"] or D0, e["qty"])
                    qp = _pr(l, "qty") if (l["qty"] or D0) <= e["qty"] else _pr(e, "qty")
                    flag("price", inv, l, f"{item_name(e)}: billed {usd(l['unit_price'])} a unit, the estimate prices it at "
                         f"{usd(e['unit_price'])}",
                         f"Billed {usd(l['unit_price'])} / {l['unit']} against {usd(e['unit_price'])} in estimate "
                         f"{cur['label']}, on {est.plain(q)} {e['unit']}.", (l["unit_price"] - e["unit_price"]) * q,
                         l["refs"] + e["refs"],
                         {"estimate_code": code, "measure": measure(l["unit_price"], e["unit_price"], "a unit", money=True)},
                         compare={"left": side("Invoice", inv_label(inv), inv["document"].id, [l]),
                                  "right": side("Estimate", est_label, est_doc, [e]),
                                  "steps": [step("Billed a unit", l["unit_price"], printed=_pr(l, "unit_price")),
                                            step("Estimate a unit", e["unit_price"], "−", _pr(e, "unit_price")),
                                            step("Above the estimate a unit", l["unit_price"] - e["unit_price"], "="),
                                            step("On", q, "×", qp, unit=unit, qty=True),
                                            step("Potential leakage", (l["unit_price"] - e["unit_price"]) * q, "=", result=True)]},
                         printed=printed_all(_pr(l, "unit_price"), _pr(e, "unit_price"), qp))
                    variance_rows.setdefault((inv["document"].id, l["row"]), []).append("price")
    for r in recon:
        if r["status"] == "match" and (r["document_id"], r["line"]["row"]) in variance_rows:
            r["status"] = "variance"
            r["variance"] = variance_rows[(r["document_id"], r["line"]["row"])]
    groups = out_of_scope_groups(flags, cur["label"] if cur else None)
    for f in flags:  # each charge stays marked on its invoice line; the decision is taken once per invoice
        grp = groups.get(f["document_id"]) if f["category"] == "out_of_scope" else None
        if grp and grp["lines"] > 1:
            f["detail"] += f" One finding covers the {grp['lines']} such charges on {grp['invoice']} ({usd(grp['amount'])})."
            f["group"] = {k: grp[k] for k in ("lines", "amount", "unprinted", "unprinted_lines")}
    return {"invoices": invs, "checks": checks, "reconciliation": recon, "flags": flags, "estimate": cur,
            "out_of_scope": groups, "pending": bool(invs) and not elines,
            "separate_scope": [{"document_id": i["document"].id, "invoice": i["number"] or i["document"].filename,
                                "vendor": i["vendor"], "lines": len(i["lines"]), "total": est.money(i["total"]),
                                "refs": (i["fields"].get("total") or {}).get("refs") or [],
                                "why": "different_job" if i["document"].id in other_job else "no_match",
                                "job": jobs.get(i["document"].id)}
                               for i in invs if i["document"].id in separate],
            "jobs": jobs,
            # payapp-v1 (PAY_APPS): each pay application's card, and the billing corrections found on any invoice
            "pay_apps": {did: r["pay_app"] for did, r in pays.items() if r.get("pay_app") and did not in other_job},
            "corrections": {did: r["corrections"] for did, r in pays.items() if r.get("corrections")},
            "pending_invoices": pending_invoices(invs, elines),
            "meaning": vec.info() if vec else {"version": semantic.VERSION, "mode": semantic.mode(), "texts": 0},
            "rule_version": settings.ruleset}


def pay_ledger(sink, b: dict) -> None:
    """payapp-v1: the check ledger rows of the pay applications and billing corrections (passes included)."""
    names = {i["document"].id: i["number"] or i["document"].filename for i in b["invoices"]}
    for did, groups in (b.get("corrections") or {}).items():
        for g_ in groups:
            rows = g_["rows"]
            sink.check("supporting", f"FIN.correction[{did}:{rows[0]}]",
                       f"Invoice {names.get(did)}: lines {rows[0]}-{rows[-1]} net to {usd(g_['net'])}", "pass",
                       value=g_["net"], refs=g_["refs"][:REFS_MAX],
                       reason="A billing correction: together these lines bill nothing, so none of them is leakage ("
                              + "; ".join(f"{d or '?'} {usd(a)}" for d, a in zip(g_["descriptions"], g_["amounts"])) + ").")
    for did, card in (b.get("pay_apps") or {}).items():
        n = names.get(did)
        cats = card["categories"]
        sink.check("supporting", f"FIN.pay_app[{did}]", f"Invoice {n}: read as an AIA pay application (G702/G703)", "pass",
                   reason=f"{card['matched']} of {len(cats) + len(card['unmatched'])} category lines match the estimate's "
                          f"Recap by Category" + (f" (page {card['recap_page']})" if card["recap_page"] else "")
                          + (f"; {card['over']} billed above it" if card["over"] else "") + ".",
                   refs=[r for c in cats for r in c["estimate_refs"]][:REFS_MAX])
        for s in card["summary_lines"]:
            sink.check("supporting", f"FIN.pay_app_summary[{did}:{s['key']}]",
                       f"Invoice {n}: {s['description']} against the estimate's summary",
                       {"match": "pass", "over": "flag", "unable": "unable"}[s["status"]], value=s["billed"],
                       reference=s["allowed"], refs=s["billed_refs"] + s["estimate_refs"],
                       reason=None if s["allowed"] else "The estimate's summary does not print this value.")
        for i, c in enumerate(card["g702_checks"]):
            sink.check("supporting", f"FIN.pay_app_g702[{did}:{i}]", f"Invoice {n}: {c['label']}",
                       "pass" if c["ok"] else "review", value=c["computed"], reference=c["printed"], refs=c["refs"])
        cv = card.get("contract_vs_rcv")
        if cv:
            sink.check("supporting", f"FIN.contract_sum[{did}]", f"Invoice {n}: original contract sum against the estimate's RCV",
                       "pass" if cv["ok"] else "review", value=cv["contract_sum"], reference=cv["rcv"], refs=cv["refs"],
                       reason=None if cv["ok"] else f"The pay application's contract sum {usd(cv['contract_sum'])} is not "
                                                    f"the estimate's replacement cost value {usd(cv['rcv'])} (page {cv['rcv_page']}).")


def pending_invoices(invs: list[dict], elines: list[dict]) -> list[str | None]:
    """PRD v2.1 §12.2: with no line of the current estimate to reconcile against, every invoice waits (its number).
    The Supporting page reads this without the checks (api/settlement.py supporting_view)."""
    return [i["number"] for i in invs] if not elines else []


def finding_key(f: dict) -> str:
    """The finding a flag belongs to: per charge, except the charges not in the estimate, one finding per invoice."""
    row = 0 if f["category"] == "out_of_scope" else (f["row"] or 0)
    # a flag on no line of its own (a pay application's O&P or tax line, payapp-v1) names what it is about
    return f"{f['document_id']}:{row}:{f['category']}" + (f":{f['subject']}" if f.get("subject") else "")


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


# ---------------------------------------------------------------- supporting reports (PRD v2.1 §12.1)
KIND_LABEL = {"plumber": "Plumber / leak-detection", "drying": "Drying / moisture log", "fire": "Fire", "police": "Police / incident",
              "weather": "Weather", "engineering": "Engineering", "mold": "Mold / microbial", "technician": "Technician",
              "flood": "Flood", "impact": "Impact", "other": "Other"}
KIND_PERIL = {"plumber": "water", "drying": "water", "fire": "fire", "police": "theft", "weather": "storm", "flood": "flood",
              "impact": "impact", "mold": "mold", "technician": "machinery", "engineering": "other", "other": "other"}
PERIL_LABEL = {"water": "Escape of water / pipe burst", "fire": "Fire / explosion", "theft": "Vandalism / theft / break-in",
               "storm": "Storm / wind / hail / lightning", "flood": "Flood", "impact": "Impact / vehicle collision",
               "subsidence": "Subsidence / landslip", "machinery": "Machinery breakdown", "mold": "Mold / microbial damage",
               "other": "Other supporting evidence"}
PERIL_WORDS = [("flood", r"flood"), ("fire", r"\bfire|explosion|smoke"), ("theft", r"theft|vandal|burglar|break-?in|stolen"),
               ("storm", r"wind|hail|storm|lightning|tornado|hurricane"), ("impact", r"impact|vehicle|collision"),
               ("subsidence", r"subsidence|landslip|landslide|sinkhole"), ("machinery", r"machinery|breakdown|equipment failure"),
               ("mold", r"mou?ld|microbial|fung"), ("water", r"water|pipe|leak|burst|plumb|sprinkler")]
# What each peril's evidence usually includes: (key, label, report kinds that satisfy it). "invoice" and "moisture" are special.
EXPECTED: dict[str, list[tuple[str, str, tuple[str, ...]]]] = {
    "water": [("plumber", "Plumber or leak-detection report", ("plumber",)),
              ("invoice", "Source repair invoice", ("invoice",)),
              ("moisture", "Moisture readings or drying log", ("drying", "moisture"))],
    "fire": [("fire", "Fire department or fire investigation report", ("fire",))],
    "theft": [("police", "Police or incident report", ("police",))],
    "storm": [("weather", "Official weather record", ("weather",))],
    "flood": [("flood", "Flood authority record or waterline documentation", ("flood",))],
    "impact": [("police", "Police or incident report", ("police", "impact"))],
    "subsidence": [("engineering", "Structural or geotechnical engineer report", ("engineering",))],
    "machinery": [("technician", "Technician report", ("technician",))],
    "mold": [("mold", "Mold inspection or remediation report", ("mold",))],
}
KIND_GUESS = [("drying", r"dry|moist|psychro"), ("plumber", r"plumb|leak"), ("fire", r"fire"), ("police", r"police|incident|fir\b"),
              ("weather", r"weather|noaa"), ("flood", r"flood"), ("mold", r"mou?ld|iep|remediat"), ("technician", r"technician|service"),
              ("engineering", r"engineer|geotech")]
GENERIC_NAME = {"llc", "inc", "corp", "company", "group", "associates", "services", "restoration", "construction", "consulting",
                "engineering", "engineers", "and", "the", "ltd", "llp", "structural", "report", "fee", "expert", "p.e."}
EXPERT_LIKE = re.compile(r"engineer|consult|expert|surveyor|assessor|geotech|laborator|inspection|\bP\.?E\.?\b", re.I)
ONE_LINE_MAX = 150


def reported_peril(db: Session, claim: Claim) -> str | None:
    """The peril the claim reports (claim fields, then the FNOL and the adjuster report), as a PERIL_LABEL key."""
    record = [claim.loss_type, claim.cause_of_loss]
    texts = [] if settings.ctx_compare else list(record)  # ctx-compare-v1: the documents first, the typed record last
    for t, names in (("fnol", ("loss_type", "cause_of_loss")), ("adjuster_report", ("cause_of_loss",))):
        f = facts.fields(db, claim.id, t)
        texts += [(f.get(n) or {}).get("value") for n in names]
    if settings.ctx_compare:
        texts += record
    for t in texts:
        for key, pat in PERIL_WORDS:
            if t and re.search(pat, str(t), re.I):
                return key
    return None


def report_kind(d, f: dict) -> str:
    if d.effective_type == "engineering_report":
        return "engineering"
    v = (fval(f, "report_kind") or "").lower()
    for k in KIND_LABEL:
        if k != "other" and k in v:
            return k
    for k, pat in KIND_GUESS:
        if re.search(pat, v + " " + d.filename, re.I):
            return k
    return "other"


def _first_sentence(t: str | None) -> str:
    t = re.sub(r"\s+", " ", (t or "").strip())
    s = re.split(r"(?<=[.!?])\s", t, maxsplit=1)[0]
    return s if len(s) <= ONE_LINE_MAX else s[: ONE_LINE_MAX - 1].rstrip() + "…"


def one_line(kind: str, f: dict) -> str:
    """A single-line summary built from the extracted fields (PRD v2.1 §12.1: no long narrative on the main UI)."""
    who, when = fval(f, "company") or fval(f, "author"), g.parse_date(fval(f, "report_date"))
    head = f"{KIND_LABEL[kind]} report received" + (f" from {who}" if who else "") + (f" ({when.strftime('%d %b %Y')})" if when else "")
    body = _first_sentence(fval(f, "findings") or fval(f, "cause_stated") or fval(f, "readings"))
    return head + (f"; {body}" if body else "")


def supporting_reports(db: Session, claim: Claim) -> list[dict]:
    docs = facts.docs_of(db, claim.id, "supporting_report") + facts.docs_of(db, claim.id, "engineering_report")
    out = []
    for d in docs:
        f = facts.doc_fields(db, d)
        kind = report_kind(d, f)
        refs = [r for k in ("findings", "cause_stated", "readings", "report_kind") for r in (f.get(k) or {}).get("refs") or []][:6]
        out.append({"document_id": d.id, "filename": d.filename, "kind": kind, "kind_label": KIND_LABEL[kind], "peril": KIND_PERIL[kind],
                    "company": fval(f, "company"), "author": fval(f, "author"), "report_number": fval(f, "report_number"),
                    "date": fval(f, "report_date"), "cause": fval(f, "cause_stated"), "has_readings": bool(fval(f, "readings") or fval(f, "equipment_days")),
                    "one_line": one_line(kind, f), "refs": refs})
    out.sort(key=lambda r: (r["peril"], r["date"] or "", r["filename"]))
    return out


def evidence_groups(reports: list[dict], peril: str | None, n_invoices: int) -> list[dict]:
    """Reports grouped by peril, with the reported peril's expected evidence that has not arrived (callouts, not accusations)."""
    kinds = {r["kind"] for r in reports} | {"moisture" for r in reports if r["has_readings"]}
    groups: dict[str, dict] = {}
    for r in reports:
        groups.setdefault(r["peril"], {"peril": r["peril"], "label": PERIL_LABEL[r["peril"]], "reported": r["peril"] == peril,
                                       "reports": [], "missing": [], "received": []})["reports"].append(r)
    if peril and peril in EXPECTED:
        grp = groups.setdefault(peril, {"peril": peril, "label": PERIL_LABEL[peril], "reported": True, "reports": [], "missing": [],
                                        "received": []})
        for key, label, want in EXPECTED[peril]:
            have = n_invoices > 0 if key == "invoice" else bool(kinds & set(want))
            (grp["received"] if have else grp["missing"]).append({"key": key, "label": label})
    for grp in groups.values():
        grp["reported"] = grp["peril"] == peril
    return sorted(groups.values(), key=lambda x: (not x["reported"], x["label"]))


# ---------------------------------------------------------------- expert invoices (PRD v2.1 §12.3)
def _tokens(text: str | None) -> set[str]:
    return {w for w in re.findall(r"[a-z]{4,}", (text or "").lower()) if w not in GENERIC_NAME}


def parse_experts(text: str | None) -> list[dict]:
    """The experts an adjuster report names: "Name, role, fee $3,850.00; ..." -> [{text, tokens, fee}]."""
    out = []
    for part in re.split(r";|\n", text or ""):
        if not part.strip():
            continue
        m = (re.search(r"\$\s?([\d,]+(?:\.\d{1,2})?)", part) or re.search(r"fee\D{0,12}([\d,]+(?:\.\d{1,2})?)", part, re.I)
             or re.search(r"(?<![\w.,-])(\d{1,3}(?:,\d{3})*\.\d{2}|\d+\.\d{2})(?![\d.])", part))  # the reader's bare "3850.00"
        out.append({"text": part.strip(), "tokens": _tokens(part), "fee": g.to_decimal(m.group(1)) if m else None})
    return out


def expert_invoices(db: Session, claim: Claim, invs: list[dict]) -> list[dict]:
    """Each expert-fee invoice against the expert the latest adjuster report names: identity and amount. An invoice that is
    not clearly tied to a named expert is a review callout, never assumed invalid."""
    named, src = [], None
    for d in facts.docs_of(db, claim.id, "adjuster_report"):
        f = facts.doc_fields(db, d)
        if fval(f, "experts"):
            named, src = parse_experts(fval(f, "experts")), (d, f["experts"])
    out = []
    for inv in invs:
        vend = inv["vendor"] or ""
        hit = next((e for e in named if _tokens(vend) & e["tokens"]), None)
        if not hit and not EXPERT_LIKE.search(vend):
            continue
        row = {"invoice": inv["number"], "document_id": inv["document"].id, "vendor": vend, "amount": est.money(inv["total"]),
               "expert": hit["text"] if hit else None, "fee": est.money(hit["fee"]) if hit and hit["fee"] is not None else None,
               "difference": None, "status": "not_tied", "refs": (inv["fields"].get("total") or {}).get("refs") or [],
               "expert_refs": src[1].get("refs") if src and hit else []}
        if hit and hit["fee"] is not None and inv["total"] is not None:
            diff = inv["total"] - hit["fee"]
            row["difference"] = est.money(diff)
            row["status"] = "match" if abs(diff) <= TOLERANCE else "fee_differs"
        elif hit:
            row["status"] = "unable"
        out.append(row)
    return out


def supporting_build(db: Session, claim: Claim, invs: list[dict] | None = None) -> dict:
    """What the Supporting Reports & Invoices page adds to the invoice checks: reports by peril with missing-evidence
    callouts, invoices still pending reconciliation, expert invoices against the fee the adjuster report states.
    `invs`: the claim's invoices() when the caller has read them already."""
    invs = invoices(db, claim) if invs is None else invs
    reports = supporting_reports(db, claim)
    peril = reported_peril(db, claim)
    exp = expert_invoices(db, claim, invs)
    return {"peril": peril, "peril_label": PERIL_LABEL.get(peril) if peril else None, "reports": reports,
            "groups": evidence_groups(reports, peril, len(invs)), "expert_invoices": exp,
            "invoice_count": len(invs), "estimate_untouched": "A later invoice updates invoice findings only; the estimate version is not rewritten."}


def run(db: Session, claim_id: str, sink) -> None:
    claim = db.get(Claim, claim_id)
    b = build(db, claim, embed="compute")
    note = " Potential leakage for review; it is not a saving until a reviewer confirms it."
    for f in b["flags"]:
        if f["category"] == "out_of_scope":
            continue  # one finding per invoice, below
        sink.add("supporting", f"FIN.{f['category']}", f["title"], severity="high" if f["category"] == "duplicate" else "medium",
                 category=f["category"], key=finding_key(f),
                 amount=Decimal(f["amount"]) if f["amount"] and Decimal(f["amount"]) else None,
                 detail=f["detail"] + (note if f["category"] != "total" else ""),
                 refs=f["refs"], data={k: f[k] for k in ("invoice", "category_label", "other", "match", "estimate_code") if k in f})
    for doc, grp in b["out_of_scope"].items():
        amount = Decimal(grp["amount"])
        sink.add("supporting", "FIN.out_of_scope", grp["title"], severity="medium", category="out_of_scope",
                 key=finding_key({"document_id": doc, "category": "out_of_scope", "row": None}),
                 amount=amount if amount else None, detail=grp["detail"] + note, refs=grp["refs"],
                 data={"invoice": grp["invoice"], "category_label": CATEGORY["out_of_scope"], "lines": grp["lines"],
                       "rows": grp["rows"]})
    for p in payment_evidence(db, claim):
        if p["status"] == "unverified":
            sink.add("supporting", "FIN.payment_unverified", f"Payment {p['payment_ref'] or ''} on file is not verified".replace("  ", " "),
                     severity="medium", category="payment", key=p["document_id"], amount=Decimal(p["amount"]),
                     detail=f"{p['filename']} records a payment of {usd(p['amount'])}. Verify it before it is deducted as a prior payment.",
                     refs=p["refs"])

    # ---- v2.1 ledger rows (passes too) and the new findings
    flagged_docs = {(f["document_id"], f["category"]) for f in b["flags"]}
    for inv, chk in zip(b["invoices"], b["checks"]):
        n, did = inv["number"] or inv["document"].filename, inv["document"].id
        refs = (inv["fields"].get("total") or {}).get("refs") or []
        if chk["ok"] is True and chk.get("basis") in ("backup", "backup_adjusted"):  # context-v1
            b_ = chk["backup"]
            adj = f", after the invoice's printed adjustments ({', '.join(usd(a) for a in chk['adjustments'])})" if chk["adjustments"] else ""
            sink.check("supporting", f"FIN.total[{did}]", f"Invoice {n}: total matches its backup's {b_['label'].strip().lower()}",
                       "pass", value=chk["compared"], reference=chk["printed"], refs=refs + b_["refs"],
                       reason=f"{b_['label'].strip().capitalize()} {usd(chk['compared'])} on page {b_['page']} of its backup{adj}."
                              + (" Its lines print quantities only, so they are not added up as money." if chk.get("unpriced") else ""))
        elif chk["ok"] is True:
            sink.check("supporting", f"FIN.total[{did}]", f"Invoice {n}: lines add up to the printed total", "pass",
                       value=chk.get("compared") or chk["lines_total"], reference=chk["printed"], refs=refs)
        elif chk["ok"] is None and chk.get("reason"):
            sink.check("supporting", f"FIN.total[{did}]", f"Invoice {n}: lines against the printed total", "unable",
                       reason=chk["reason"], refs=refs)
        if (did, "duplicate") not in flagged_docs:
            sink.check("supporting", f"FIN.duplicate[{did}]", f"Invoice {n}: no duplicate found", "pass", refs=refs)
        if (b.get("jobs") or {}).get(did, {}).get("verdict") == "different":
            sink.check("supporting", f"FIN.reconcile[{did}]", f"Invoice {n}: reconciled to the estimate", "unable",
                       reason="The estimate on file is for a different job, so the invoice's charges are not compared with it.",
                       refs=refs)
        elif did in {s["document_id"] for s in b["separate_scope"]}:
            sink.check("supporting", f"FIN.reconcile[{did}]", f"Invoice {n}: reconciled to the estimate", "unable",
                       reason="No charge on it matches a line of the estimate: it is reconciled with its own scope "
                              "(drying and equipment logs for mitigation, the adjuster report for an expert fee).", refs=refs)
        elif b["pending"]:
            sink.check("supporting", f"FIN.reconcile[{did}]", f"Invoice {n}: reconciled to the estimate", "unable",
                       reason="Pending reconciliation: no estimate or supported scope yet. The invoice is kept and indexed.", refs=refs)
        elif not any(f["document_id"] == did and f["category"] in ("quantity", "price", "out_of_scope") for f in b["flags"]):
            sink.check("supporting", f"FIN.reconcile[{did}]", f"Invoice {n}: reconciled to the estimate", "pass", refs=refs)
    pay_ledger(sink, b)
    sb = supporting_build(db, claim)
    expert_docs ={e["document_id"] for e in sb["expert_invoices"] if e["status"] != "not_tied"}
    for s in b["separate_scope"]:
        if s["document_id"] in expert_docs:
            continue  # an expert fee tied to the adjuster report's expert is checked against that fee (FIN.expert_fee)
        j = s.get("job") or {}
        if s.get("why") == "different_job":  # context-v1: one note, no charge compared with another job's estimate
            ij, ej = (j.get("invoice_ids") or ["?"])[0], (j.get("estimate_ids") or ["?"])[0]
            cur_label = b["estimate"]["label"] if b["estimate"] else ""
            sink.add("supporting", "FIN.separate_scope", f"{s['invoice']}: no priced estimate for its job ({ij}) in the file",
                     severity="low", category="reconciliation", key=s["document_id"],
                     detail=f"Invoice {s['invoice']} bills job {ij}; estimate {cur_label} is job {ej}, a different job "
                            f"({j.get('matched_lines', 0)} of the invoice's {j.get('lines', 0)} lines read are printed in it). "
                            "Its charges are not compared with another job's estimate. Ask for the priced estimate of "
                            f"job {ij}, or accept the invoice as billed: a reviewer decides.",
                     refs=s["refs"], data={"invoice": s["invoice"], "outcome": "review", "why": "different_job", "job": j})
            continue
        sink.add("supporting", "FIN.separate_scope", f"{s['invoice']}: no charge matches the estimate; reconcile it with its own scope",
                 severity="low", category="reconciliation", key=s["document_id"],
                 detail=f"None of the {s['lines']} charges on {s['invoice']}" + (f" ({s['vendor']}, {usd(s['total'])})" if s["total"] else "")
                        + f" matches a line of estimate {b['estimate']['label'] if b['estimate'] else ''}. A mitigation bill is compared "
                          "with the drying log and equipment records, an expert's fee with the adjuster report. It is not assumed "
                          "out of scope; a reviewer decides.",
                 refs=s["refs"], data={"invoice": s["invoice"], "outcome": "review"})
    for e in sb["expert_invoices"]:
        did, n = e["document_id"], e["invoice"] or e["vendor"]
        if e["status"] == "fee_differs":
            # one difference, one finding: Adjuster Findings raises it beside the report that states the fee
            # (ADJ.expert_fee_vs_invoice, PRD v2.1 §9.4); counting it here too would double the leakage identified
            sink.check("supporting", f"FIN.expert_fee[{did}]", f"{n}: expert invoice against the stated fee", "review",
                       value=e["amount"], reference=e["fee"], refs=e["refs"] + (e["expert_refs"] or []),
                       reason=f"{e['vendor']} bills {usd(e['amount'])}; the adjuster report states {usd(e['fee'])}. "
                              "Raised once, under Adjuster Report (expert fee vs invoice).")
        elif e["status"] == "match":
            sink.check("supporting", f"FIN.expert_fee[{did}]", f"{n}: expert invoice matches the stated fee", "pass",
                       value=e["amount"], reference=e["fee"], refs=e["refs"])
        elif e["status"] == "not_tied":
            sink.add("supporting", "FIN.expert_untied", f"{n}: expert invoice is not clearly tied to a reported expert",
                     severity="low", category="expert_fee", key=did,
                     detail=f"{e['vendor']} looks like an expert fee, but the adjuster report does not name it. Review the engagement; "
                            "the fee is not assumed invalid.", refs=e["refs"], data={"invoice": n, "outcome": "review"})
        else:
            sink.check("supporting", f"FIN.expert_fee[{did}]", f"{n}: expert invoice against the stated fee", "unable",
                       reason="The adjuster report names the expert but no fee.", refs=e["refs"])
    if sb["reports"]:
        for grp in sb["groups"]:
            for it in grp["received"]:
                sink.check("supporting", f"SUP.evidence.{grp['peril']}.{it['key']}", it["label"], "pass")
            for it in grp["missing"]:
                sink.check("supporting", f"SUP.evidence.{grp['peril']}.{it['key']}", it["label"], "missing",
                           reason=f"{grp['label']}: not received yet. Request it or note why it is not needed.")
    elif not b["invoices"]:
        sink.check("supporting", "SUP.reports", "Supporting reports and invoices", "na", reason="None received yet")
