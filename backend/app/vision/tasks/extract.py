"""Field + table extraction with cited line ids, then deterministic grounding of every value."""
from __future__ import annotations

import re
from decimal import Decimal

from app.config import settings
from app.money import q as money_q
from app.vision import grounding as g
from app.vision import tables as layout
from app.vision.document import DocContent, image_for_model
from app.vision.providers.ollama import provider
from app.vision.schemas import CRITICAL, DOC_LABELS, FIELDS, TABLES, extraction_schema

PROMPT_VERSION = "extract-v2"  # v2: estimate rows carry dep %, depreciation and ACV; text-layer tables read deterministically
MAX_GROUP_CHARS = 9000
NARRATIVE = {"summary", "loss_description", "notes", "findings"}  # paraphrase allowed; cited, not string-verified
TEXT_COLS = {"description", "unit", "component", "location", "severity", "photo_refs", "title", "summary", "ref"}

SYSTEM = """You extract data from insurance claim documents for a claims examiner.
Rules:
- Use only what is printed in the document. Never guess or invent values. If a field is not in the document, return value "" and lines [].
- Every value must cite the ids of the document lines that contain it, e.g. ["p1:L12"]. Lines are given as [id] text; " | " separates columns.
- Copy names, identifiers and wording exactly as printed.
- Money and quantities: plain digits with an optional decimal point, no currency symbols or thousands separators (e.g. 185000.00, 2400).
- Dates: YYYY-MM-DD.
- confidence: high = clearly printed; medium = partly legible or read from layout; low = uncertain."""


def _prompt(doc_type: str, fields: list[tuple[str, str]], table, text: str, has_images: bool) -> str:
    parts = [f"Document type: {DOC_LABELS.get(doc_type, doc_type)}.", "", "Fields to extract:"]
    parts += [f"- {n}: {d}" for n, d in fields]
    if table:
        tname, tdesc, cols = table
        parts += ["", f"Table '{tname}': list {tdesc}. One entry per row; skip header, subtotal and total rows. "
                  f"For each row give lines (the row's line ids) and: " + ", ".join(f"{c} ({d})" for c, d in cols) + "."]
    if has_images:
        parts += ["", "The page image is attached. Use it to read checkboxes, handwriting and unclear text, "
                  "but always cite the line ids from the text below."]
    parts += ["", "Document lines:", text]
    return "\n".join(parts)


def _groups(doc: DocContent, use_images: bool) -> list[list[int]]:
    groups, cur, n = [], [], 0
    for p in doc.pages:
        size = sum(len(l.text) + 10 for l in p.lines)
        if cur and (n + size > MAX_GROUP_CHARS or (use_images and len(cur) >= 2)):
            groups.append(cur)
            cur, n = [], 0
        cur.append(p.number)
        n += size
    if cur:
        groups.append(cur)
    return groups


def run_model(doc: DocContent, doc_type: str, model: str, images: str = "auto",
              only_fields: list[str] | None = None) -> tuple[list[dict], list[dict]]:
    """Call the model per page group. Returns (raw outputs, metas)."""
    spec = FIELDS.get(doc_type, FIELDS["other"])
    fields = [(n, d) for n, d in spec if not only_fields or n in only_fields]
    table = None if only_fields else TABLES.get(doc_type)
    schema = extraction_schema(doc_type, [n for n, _ in fields] if only_fields else None)
    raws, metas = [], []
    for grp in _groups(doc, images != "never"):
        pages = [p for p in doc.pages if p.number in grp]
        imgs = []
        if images == "always" or (images == "auto" and any(p.source in ("ocr", "none") for p in pages)):
            imgs = [image_for_model(p.image, 1280)[0] for p in pages]
        text = doc.text(pages=grp)
        est = len(text) / 3 + 1400 * len(imgs) + 60 * len(fields) + (2500 if table else 0) + 600
        ctx = settings.num_ctx if est < settings.num_ctx * 0.9 else max(settings.num_ctx * 2, 16384)
        out, meta = provider.chat_json(model=model, system=SYSTEM, prompt=_prompt(doc_type, fields, table, text, bool(imgs)),
                                       schema=schema, images=imgs, num_ctx=ctx)
        meta.update({"pages": grp, "prompt_version": PROMPT_VERSION})
        raws.append(out)
        metas.append(meta)
    return raws, metas


def _check_field(name: str, cand: dict, doc: DocContent, lmap, ordered) -> dict:
    value = str(cand.get("value") or "").strip()
    cited = [str(x) for x in cand.get("lines") or []]
    kind = g.kind_of(name)
    if name in NARRATIVE:
        ok = [i for i in cited if i in lmap]
        m = g.fuzzy_contains(value[:200], " ".join(lmap[i].text for i in ok)) if ok and value else 0.0
        if m >= 0.85:  # copied wording: verified like any other field
            chk = {"status": "verified", "match": round(m, 3), "lines": ok, "refs": g._union([lmap[i] for i in ok]), "ocr_conf": None}
            conf = g.confidence(chk, cand.get("confidence"))
        else:  # paraphrase: cited, not string-verified
            chk = {"status": "cited" if ok else ("missing" if not value else "unverified"), "match": round(m, 3), "lines": ok,
                   "refs": g._union([lmap[i] for i in ok]), "ocr_conf": None}
            conf = None if not value else (0.8 if ok else 0.3)
    else:
        chk = g.verify(value, kind, cited, lmap, ordered)
        conf = g.confidence(chk, cand.get("confidence"))
    canon = g.canonical(value or None, kind, chk)
    return {"value": canon, "raw_value": value if canon != (value or None) else None, "kind": kind, "model_lines": cited,
            "model_confidence": cand.get("confidence"), "check": chk, "confidence": conf,
            "review": chk["status"] in ("unverified", "relocated") or (conf is not None and conf < 0.8)}


RANK = {"verified": 0, "cited": 1, "relocated": 2, "unverified": 3, "conflict": 3, "missing": 4}


def ground(raws: list[dict], doc: DocContent, doc_type: str, only_fields: list[str] | None = None) -> dict:
    lmap, ordered = doc.line_map(), doc.lines
    names = [n for n, _ in FIELDS.get(doc_type, FIELDS["other"]) if not only_fields or n in only_fields]
    fields = {}
    for n in names:
        cands = [_check_field(n, r[n], doc, lmap, ordered) for r in raws if isinstance(r.get(n), dict)]
        cands.sort(key=lambda c: (RANK[c["check"]["status"]], -(c["confidence"] or 0)))
        fields[n] = cands[0] if cands else _check_field(n, {}, doc, lmap, ordered)
    _cross_checks(fields)
    tables = {}
    if doc_type in TABLES and not only_fields:
        tname, _, cols = TABLES[doc_type]
        rows = []
        for r in raws:
            for row in r.get(tname) or []:
                cited = [str(x) for x in row.get("lines") or []]
                cells, statuses = {}, []
                for c, _ in cols:
                    v = str(row.get(c) or "").strip()
                    kind = "text" if c in TEXT_COLS else g.kind_of(c)
                    if c == "summary":
                        cells[c] = {"value": v or None, "check": {"status": "cited"}}
                        continue
                    chk = g.verify(v, kind, cited, lmap, ordered)
                    cells[c] = {"value": v or None, "check": {k: chk[k] for k in ("status", "match", "lines")}}
                    if v:
                        statuses.append(chk["status"])
                ev = [lmap[i] for i in cited if i in lmap]
                arith = _arith(row)
                ok = all(s == "verified" for s in statuses) and arith.get("ok", True)
                rows.append({"row": len(rows) + 1, "lines": cited, "refs": g._union(ev), "cells": cells, "arith": arith,
                             "confidence": round(sum(s == "verified" for s in statuses) / max(len(statuses), 1), 3),
                             "review": not ok, "method": "model"})
        if doc_type in layout.KINDS:  # a clean text-layer table beats a transcription of it (see vision/tables.py)
            rows = layout.grounded_rows(doc, [c for c, _ in cols]) or rows
        tables[tname] = rows
    return {"fields": fields, "tables": tables}


def _cross_checks(fields: dict) -> None:
    """Consistency rules between fields of one document. They never change a value (machine values stay as read);
    they mark it so a person looks. Seen on the demo FNOL: no claim number printed, so the model took the policy
    number from the page footer, and string verification passed because that text really is on the cited line."""
    def norm(f: dict | None) -> str:
        return re.sub(r"[^0-9a-z]", "", str((f or {}).get("value") or "").lower())

    cn, pn = fields.get("claim_number"), fields.get("policy_number")
    if cn and pn and norm(cn) and norm(cn) == norm(pn):
        cn["check"] = {**cn["check"], "status": "conflict",
                       "note": "Same value as the policy number; the claim number is probably not printed here"}
        cn["confidence"] = min(cn["confidence"] if cn["confidence"] is not None else 0.3, 0.3)
        cn["review"] = True


def _arith(row: dict) -> dict:
    q, p, t = (g.to_decimal(row.get(k)) for k in ("qty", "unit_price", "total"))
    if q is None or p is None or t is None:
        return {}
    calc = money_q(q * p)
    return {"calc": str(calc), "ok": abs(calc - t) <= max(Decimal("0.01"), abs(t) * Decimal("0.001"))}


def extract(doc: DocContent, doc_type: str, model: str | None = None, images: str = "auto") -> dict:
    model = model or settings.model_extract
    raws, metas = run_model(doc, doc_type, model, images)
    res = ground(raws, doc, doc_type)
    res.update({"doc_type": doc_type, "model": model, "prompt_version": PROMPT_VERSION, "calls": metas,
                "latency_s": round(sum(m["latency_s"] for m in metas), 1), "ocr_used": doc.ocr_used})
    res["summary"] = _stats(res)
    return res


def second_opinion(doc: DocContent, doc_type: str, result: dict, model: str | None = None, images: str = "auto") -> dict:
    """Re-extract critical fields with a different model; agreement raises trust, disagreement forces review."""
    model = model or settings.model_second
    crit = [f for f in CRITICAL.get(doc_type, []) if f in result["fields"]]
    if not crit:
        return {}
    raws, metas = run_model(doc, doc_type, model, images, only_fields=crit)
    other = ground(raws, doc, doc_type, only_fields=crit)["fields"]
    out = {}
    for f in crit:
        a, b = result["fields"][f], other[f]
        agree = g.same_value(a["value"], b["value"], a["kind"])
        out[f] = {"model": model, "value": b["value"], "agree": agree}
        a["second_opinion"] = out[f]
        if not agree:
            a["review"] = True
        elif a["confidence"] is not None and a["check"]["status"] == "verified":
            a["confidence"] = round(min(0.99, a["confidence"] + 0.05), 3)
    result.setdefault("calls", []).extend(metas)
    result["summary"] = _stats(result)
    return out


def _stats(res: dict) -> dict:
    f = res["fields"].values()
    rows = [r for t in res["tables"].values() for r in t]
    return {"fields": len(res["fields"]), "found": sum(1 for x in f if x["value"]),
            "verified": sum(1 for x in f if x["check"]["status"] in ("verified", "cited")),
            "needs_review": sum(1 for x in f if x["value"] and x["review"]),
            "rows": len(rows), "rows_needing_review": sum(1 for r in rows if r["review"])}
