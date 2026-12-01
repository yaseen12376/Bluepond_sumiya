"""Field + table extraction with cited line ids, then deterministic grounding of every value.

extract-v3 (7 Nov 2026):
- pages are chosen and grouped by vision/route.py (text-layer pages together up to a character budget, scans at most
  two per call with their images, a table only from table-like or clause pages);
- an estimate's or invoice's table is read by rules first (vision/rows.py: columns from word positions, every row
  checked by its arithmetic, room subtotals and the grand total). Pages whose rows all check out are not given to the
  model for the table, and their row lines are not sent for fields; the model reads only the pages left over, as
  column-aligned text under the table's header, at most route.MAX_TABLE_ROWS rows per call. Rows the rules checked
  stay; the model's rows fill the rest (vision/tables.py, the older text-layer parser, is the fallback);
- a cut-off table keeps its complete rows and is continued after the last line they cite (never re-read whole);
- text-only calls go to MODEL_TEXT and image calls to MODEL_VISION, text first;
- a cut-off answer keeps its complete fields and the rest is re-asked on smaller page groups (never resent unchanged);
- two verified values that disagree are settled by the field's home page, otherwise the field is a `conflict` with its
  alternatives and goes to review;
- critical fields still missing, unverified or partial are re-asked once, only on the pages that print their label.
"""
from __future__ import annotations

import re

from app.config import settings
from app.vision import grounding as g
from app.vision import kv as kvmod
from app.vision import route
from app.vision import rows as tablerows
from app.vision import tables as layout
from app.vision.document import DocContent, image_for_model
from app.vision.providers.ollama import provider
from app.vision.route import Call
from app.vision.schemas import CRITICAL, FIELDS, TABLES, TYPE_LABELS, extraction_schema, sparse_schema

PROMPT_VERSION = "extract-v4"  # v4: experts as "name, firm, discipline, fee" (PRD v2.1 §12.3)
MAX_GROUP_CHARS = route.MAX_GROUP_CHARS
MAX_SPLITS = 3
MAX_CONTINUE = 8  # follow-up calls for one cut-off table, each starting after the last complete row
ALIGNED_NOTE = ("Table pages are printed with each word at its column position, under a header line that names the "
                "columns. Rows already read are left out: list only the table rows shown here.")
NARRATIVE = {"summary", "loss_description", "notes", "findings"}  # paraphrase allowed; cited, not string-verified
TEXT_COLS = {"description", "unit", "room", "component", "location", "severity", "photo_refs", "title", "summary", "ref"}

SYSTEM = """You extract data from insurance claim documents for a claims examiner.
Rules:
- Use only what is printed in the document. Never guess or invent values. If a field is not in the document, return value "" and lines [].
- Every value must cite the ids of the document lines that contain it, e.g. ["p1:L12"]. Lines are given as [id] text; " | " separates columns.
- Copy names, identifiers and wording exactly as printed. Copy a reference number whole, with its prefix (e.g. PAY-77105, not 77105).
- Money and quantities: plain digits with an optional decimal point, no currency symbols or thousands separators (e.g. 185000.00, 2400). An amount printed in parentheses or with a minus sign keeps the minus sign.
- Dates: YYYY-MM-DD.
- Wording given as an example or illustration in the document is not a value for this claim.
- confidence: high = clearly printed; medium = partly legible or read from layout; low = uncertain."""


def _prompt(doc_type: str, fields: list[tuple[str, str]], table, text: str, has_images: bool, sparse: bool = False,
            note: str = "") -> str:
    parts = [f"Document type: {TYPE_LABELS.get(doc_type, doc_type)}.", ""]
    if fields:
        parts += ["Fields to extract" + (" (list only the fields printed in these lines):" if sparse else ":")]
        parts += [f"- {n}: {d}" for n, d in fields]
    if table:
        tname, tdesc, cols = table
        parts += ["", f"Table '{tname}': list {tdesc}. One entry per row; skip header, subtotal and total rows. "
                  f"For each row give lines (the row's line ids) and: " + ", ".join(f"{c} ({d})" for c, d in cols) + "."]
    if note:
        parts += ["", note]
    if has_images:
        parts += ["", "The page image is attached. Use it to read checkboxes, handwriting and unclear text, "
                  "but always cite the line ids from the text below."]
    parts += ["", "Document lines:", text]
    return "\n".join(parts)


def _models(model: str | None, text_model: str | None, vision_model: str | None) -> tuple[str, str]:
    """An explicit `model` (eval, CLI, second opinion) is used for both kinds of call unless a kind is named."""
    return text_model or model or settings.model_text, vision_model or model or settings.model_vision


def _from_sparse(out: dict, names: list[str], tname: str | None) -> dict:
    """{"found": [{field, value, lines, confidence}]} -> the per-field shape `ground` reads."""
    res: dict = {}
    for item in out.get("found") or []:
        n = item.get("field") if isinstance(item, dict) else None
        if n in names and n not in res:
            res[n] = {k: item.get(k) for k in ("value", "lines", "confidence")}
    for n in names:
        res.setdefault(n, {"value": "", "lines": [], "confidence": "high"})
    if tname and tname in out:
        res[tname] = out[tname]
    return res


def _call(doc: DocContent, doc_type: str, c: Call, text_model: str, vision_model: str, sparse: bool) -> tuple[dict, dict]:
    spec = dict(FIELDS.get(doc_type, FIELDS["other"]))
    fields = [(n, spec[n]) for n in c.fields if n in spec]
    table = TABLES.get(doc_type) if c.table else None
    pages = [p for p in doc.pages if p.number in c.pages]
    imgs = [image_for_model(p.image, 1280)[0] for p in pages] if c.images else []
    names = [n for n, _ in fields]
    use_sparse = sparse and len(names) > 1 and not c.extra.get("refine")
    schema = (sparse_schema(doc_type, names, with_table=bool(table)) if use_sparse
              else extraction_schema(doc_type, names, with_table=bool(table)))
    model = vision_model if imgs else text_model
    out, meta = provider.chat_json(model=model, system=SYSTEM, schema=schema, images=imgs or None, task="extract",
                                   prompt=_prompt(doc_type, fields, table, doc.text(pages=c.pages, skip=c.skip or None,
                                                                                    aligned=c.aligned or None),
                                                  bool(imgs), use_sparse, c.note),
                                   num_predict=c.num_predict)
    if use_sparse and meta.get("salvaged") is None:
        out = _from_sparse(out, names, table[0] if table else None)
    meta.update({"pages": c.pages, "prompt_version": PROMPT_VERSION, "fields_asked": len(names), "table": bool(table),
                 "split": c.split or None, "refine": bool(c.extra.get("refine")) or None})
    return out, meta


def _after_cutoff(doc: DocContent, doc_type: str, c: Call, out: dict, meta: dict) -> list[Call]:
    """A cut-off answer keeps its complete fields and rows. A cut table is continued after the last line its
    complete rows cite; other missing fields are asked again on smaller page groups."""
    tname = TABLES[doc_type][0] if c.table and doc_type in TABLES else None
    missing = [f for f in c.fields if not isinstance(out.get(f), dict)]
    table_cut = bool(tname) and (tname in (meta.get("salvaged") or []) or tname not in out)
    if not missing and not table_cut:
        return []
    if table_cut and c.extra.get("cont", 0) < MAX_CONTINUE:
        nxt = _continue_table(doc, doc_type, c, out.get(tname) or [], missing)
        if nxt is not None:
            return [nxt]
    if c.split >= MAX_SPLITS:
        return []
    by_no = {p.number: p for p in doc.pages}

    def mk(pgs: list[int], fields: list[str], tbl: bool) -> Call:
        ps = [by_no[x] for x in pgs]
        rows = sum(route.expected_rows(p, doc_type, c.skip) for p in ps) if tbl else 0
        al = {n: v for n, v in c.aligned.items() if n in pgs}
        return Call(pages=pgs, images=c.images, fields=fields, table=tbl, split=c.split + 1, note=c.note, extra=c.extra,
                    skip=c.skip, aligned=al,
                    num_predict=route._budget(len(fields), tbl, rows, len(ps) if c.images else 0,
                                              sum(route._chars(p, c.skip, al) for p in ps)))

    if len(c.pages) > 1:
        if table_cut:
            out.pop(tname, None)  # the halves re-read every row; keeping the cut rows would double them
        mid = len(c.pages) // 2
        return [mk(c.pages[:mid], missing, table_cut), mk(c.pages[mid:], missing, table_cut)]
    if missing and (set(missing) != set(c.fields) or c.table):  # one page: a smaller request, never the same one
        return [mk(c.pages, missing, False)]
    return []


def _line_id(s: str) -> str:
    return s[1:s.index("]")] if s.startswith("[") and "]" in s else ""


def _continue_table(doc: DocContent, doc_type: str, c: Call, done_rows: list, missing: list[str]) -> Call | None:
    """The rest of a cut-off table: the same pages from the last line the complete rows cite, without the lines up to
    it, under the table's header. None when no complete row cites a line (nothing to continue from)."""
    order = {l.id: i for i, l in enumerate(doc.lines)}
    cited = [str(x) for r in done_rows if isinstance(r, dict) for x in (r.get("lines") or []) if str(x) in order]
    if not cited:
        return None
    last = max(cited, key=order.__getitem__)
    lp = doc.line_map()[last].page
    pages = [n for n in c.pages if n >= lp]
    before = frozenset(l.id for l in doc.lines if l.page in pages and order[l.id] <= order[last])
    if not any(l.id not in before and l.id not in c.skip for l in doc.lines if l.page in pages):
        return None  # the cut came after the last line: nothing is left to read
    skip = c.skip | before
    headers = c.extra.get("headers") or {}
    aligned = {}
    for n in pages:
        lines = c.aligned.get(n)
        if lines is None:
            continue
        head = [x for x in lines if x.startswith("[header")][:1] or ([headers[n]] if n in headers else [])
        aligned[n] = head + [x for x in lines if not x.startswith("[header") and _line_id(x) not in before]
    by_no = {p.number: p for p in doc.pages}
    ps = [by_no[n] for n in pages]
    if doc_type == "policy":
        left = sum(route.clause_rows_on(p, skip) for p in ps)
    else:
        left = sum(1 for l in doc.lines if l.page in pages and l.id not in skip and route.ROW_START.search(l.text))
    note = f"The table rows up to line {last} were already read: list only the rows after it."
    return Call(pages=pages, images=c.images, fields=missing, table=True, split=c.split + 1,
                note=f"{c.note} {note}".strip() if c.note and note not in c.note else note,
                extra={**c.extra, "cont": c.extra.get("cont", 0) + 1, "after": last}, skip=skip, aligned=aligned,
                num_predict=route._budget(len(missing), True, left, len(ps) if c.images else 0,
                                          sum(route._chars(p, skip, aligned) for p in ps)))


def run_calls(doc: DocContent, doc_type: str, calls: list[Call], *, text_model: str, vision_model: str,
              progress=None, sparse: bool | None = None) -> tuple[list[dict], list[dict]]:
    """Run planned calls in order (text before image). Returns (raw outputs, metas)."""
    sparse = settings.extract_sparse if sparse is None else sparse
    raws, metas = [], []
    queue, done, total = list(calls), 0, len(calls)
    while queue:
        c = queue.pop(0)
        done += 1
        if progress:
            span = f"p. {c.pages[0]}" + (f"-{c.pages[-1]}" if len(c.pages) > 1 else "")
            progress(f"Reading {span} ({done}/{total} model calls)")
        out, meta = _call(doc, doc_type, c, text_model, vision_model, sparse)
        if meta.get("salvaged") is not None:
            more = _after_cutoff(doc, doc_type, c, out, meta)
            meta["split_into"] = len(more)
            queue[0:0] = more
            total += len(more)
        raws.append(out)
        metas.append(meta)
    return raws, metas


def run_model(doc: DocContent, doc_type: str, model: str, images: str = "auto",
              only_fields: list[str] | None = None) -> tuple[list[dict], list[dict]]:
    """One model for every call (second opinion, CLI): routed pages, fields only (no table) when `only_fields` is set.
    Rows the rules read are not sent again (their pages only when they print a field's label)."""
    plan = table_plan(doc, doc_type)
    pages = route.select_pages(doc, doc_type, done=plan["done"], skip=plan["skip"])
    calls = plan_model_calls(doc, doc_type, pages, plan, images=images, fields=only_fields)
    return run_calls(doc, doc_type, calls, text_model=model, vision_model=model)


def _keep_cols(row: dict, cols: list[str]) -> dict:
    return {**row, "cells": {c: v for c, v in row["cells"].items() if c in cols}}


def table_plan(doc: DocContent, doc_type: str) -> dict:
    """What the rules read of the document's line-item table and what is left to the model: rows (cells kept to the
    table's columns), pages done, line ids not to send (checked rows and the headers of done pages), and for the
    model's table pages their column-aligned text, expected rows and header line."""
    plan: dict = {"rows": None, "done": set(), "skip": frozenset(), "table_pages": None, "aligned": {}, "expected": {},
                  "headers": {}, "method": None, "summary": None, "result": None}
    if doc_type not in TABLES or doc_type not in tablerows.KINDS:
        return plan
    cols = [c for c, _ in TABLES[doc_type][2]]
    rr = tablerows.read(doc, doc_type)
    plan["result"] = rr  # the confidence engine's rows signal reads the same result (no second pass)
    if rr.rows:
        lmap = doc.line_map()
        done = set(rr.pages_done)
        heads = {x for m in rr.models.values() for x in m.header_lines if x in lmap and lmap[x].page in done}
        skip = frozenset(rr.row_lines | heads)
        unseen = {p.number for p in doc.pages
                  if not rr.found.get(p.number) and p.number not in done and route.is_table_page(p)}
        tpages = set(rr.pages_open) | unseen
        by_no = {p.number: p for p in doc.pages}
        aligned, expected, headers = {}, {}, {}
        for n in sorted(tpages):
            m = rr.models.get(n)
            if m is not None:
                aligned[n] = tablerows.aligned_lines(by_no[n], m, skip=skip)
                headers[n] = tablerows.header_line(m)
            expected[n] = sum(1 for r in rr.rows if r["page"] == n and r["review"]) + len(rr.strays.get(n, ()))
        plan.update(rows=[_keep_cols(r, [*cols, "dep_kind"]) for r in rr.rows], done=done, skip=skip, table_pages=tpages, aligned=aligned,
                    expected=expected, headers=headers, method="rows+model" if tpages else "rows", summary=rr.summary())
        return plan
    old = layout.grounded_rows(doc, cols)
    if old:
        plan.update(rows=old, table_pages=set(), method="layout")
    return plan


def plan_model_calls(doc: DocContent, doc_type: str, pages: list[int], plan: dict, *, images: str = "auto",
                     fields: list[str] | None = None) -> list[Call]:
    """route.plan_calls with what the rules left over (table_plan)."""
    want_table = not fields and plan["table_pages"] != set()
    calls = route.plan_calls(doc, doc_type, pages, fields=fields, want_table=want_table, images=images,
                             table_pages=plan["table_pages"], skip=plan["skip"], aligned=plan["aligned"] if want_table else None,
                             expected=plan["expected"], headers=plan["headers"])
    for c in calls:
        hs = {n: plan["headers"][n] for n in c.pages if n in plan["headers"]}
        if hs:
            c.extra = {**c.extra, "headers": hs}
        if c.aligned:
            c.note = f"{c.note} {ALIGNED_NOTE}".strip()
    return calls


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
        chk = g.verify(value, kind, cited, lmap, ordered, signed=not g.is_deduction(name))
        conf = g.confidence(chk, cand.get("confidence"))
    canon = g.canonical(value or None, kind, chk, name)
    return {"value": canon, "raw_value": value if canon != (value or None) else None, "kind": kind, "model_lines": cited,
            "model_confidence": cand.get("confidence"), "check": chk, "confidence": conf,
            "review": chk["status"] in ("unverified", "relocated", "partial", "conflict") or (conf is not None and conf < 0.8)}


RANK = {"verified": 0, "cited": 1, "relocated": 2, "partial": 3, "unverified": 3, "conflict": 3, "missing": 4}


def _pages_of(c: dict) -> set[int]:
    return {r.get("page") for r in c["check"].get("refs") or []}


def _pick(name: str, cands: list[dict], home: dict[str, int], kv=None) -> dict:
    """Best candidate for one field across page groups. Two verified values that differ are not settled by order:
    the one printed after the field's own label wins when the label confirms it and none of the others (27 Nov: a real
    FNOL prints "Contact Information: ..." on p. 3 and a reporting adjuster's block on p. 6; `kv` is the second
    reader's result for the field), then the one on the field's home page (a declarations page against an endorsement's
    example); otherwise the field becomes a `conflict` that lists the alternatives and goes to review."""
    cands = sorted(cands, key=lambda c: (RANK.get(c["check"]["status"], 5), -(c["confidence"] or 0)))
    best = cands[0]
    if name in NARRATIVE:
        return best
    distinct: list[dict] = []
    for c in cands:
        if c["check"]["status"] == "verified" and c["value"] not in (None, "") \
                and not any(g.same_value(c["value"], d["value"], c["kind"]) for d in distinct):
            distinct.append(c)
    if len(distinct) <= 1:
        return best

    def alt(c: dict) -> dict:
        return {"value": c["value"], "lines": c["check"].get("lines"), "refs": c["check"].get("refs")}

    if kv is not None:
        labelled = [c for c in distinct
                    if kvmod.label_settles(name, c["value"], [d["value"] for d in distinct if d is not c], kv)]
        if len(labelled) == 1:
            win = labelled[0]
            pages = sorted({p for c in distinct if c is not win for p in _pages_of(c) if p is not None})
            where = f"p. {', '.join(map(str, pages))}" if pages else "another page"
            return {**win, "check": {**win["check"], "alternatives": [alt(c) for c in distinct if c is not win],
                                     "note": f"Also printed on {where}, not after the field's label"}}
    hp = home.get(name)
    on_home = [c for c in distinct if hp is not None and hp in _pages_of(c)]
    if len(on_home) == 1:
        win = on_home[0]
        return {**win, "check": {**win["check"], "alternatives": [alt(c) for c in distinct if c is not win],
                                 "note": f"Other printed values found; p. {hp} is where this field is printed"}}
    win = distinct[0]
    return {**win, "confidence": min(win["confidence"] if win["confidence"] is not None else 0.5, 0.5), "review": True,
            "check": {**win["check"], "status": "conflict", "alternatives": [alt(c) for c in distinct if c is not win],
                      "note": "Different values are printed for this field; a person should choose"}}


def _cell(name: str, v: str, cited: list[str], lmap, ordered) -> dict:
    kind = "text" if name in TEXT_COLS else g.kind_of(name)
    chk = g.verify(v, kind, cited, lmap, ordered, signed=not g.is_deduction(name))
    value = v or None
    if value and g.is_deduction(name) and chk["status"] == "verified":
        d = g.to_decimal(value)
        value = f"{abs(d):.2f}" if d is not None else value
    return {"value": value, "check": {k: chk[k] for k in ("status", "match", "lines")}}


def ground(raws: list[dict], doc: DocContent, doc_type: str, only_fields: list[str] | None = None,
           home: dict[str, int] | None = None, layout_rows: list[dict] | None = None, pages: list[int] | None = None) -> dict:
    lmap = doc.line_map()
    keep = set(pages or [])
    ordered = [l for l in doc.lines if not keep or l.page in keep]  # relocation stays on the pages the model read
    names = [n for n, _ in FIELDS.get(doc_type, FIELDS["other"]) if not only_fields or n in only_fields]
    home = home if home is not None else route.home_pages(doc, doc_type)
    fields = {}
    kvs: dict | None = None
    for n in names:
        cands = [_check_field(n, r[n], doc, lmap, ordered) for r in raws if isinstance(r.get(n), dict)]
        if len(cands) > 1 and kvs is None:  # the second reader settles two printed values; only read when needed
            try:
                kvs = kvmod.read(doc, doc_type)
            except Exception:  # noqa: BLE001  (a rules reader must never stop an extraction)
                kvs = {}
        fields[n] = _pick(n, cands, home, (kvs or {}).get(n)) if cands else _check_field(n, {}, doc, lmap, ordered)
    _cross_checks(fields)
    tables = {}
    if doc_type in TABLES and not only_fields:
        tname, _, cols = TABLES[doc_type]
        if layout_rows is None and doc_type in layout.KINDS:  # rows read by rules beat a transcription of them
            layout_rows = table_plan(doc, doc_type)["rows"]
        model_rows = []
        for r in raws:
            for row in r.get(tname) or []:
                if not isinstance(row, dict):
                    continue
                cited = [str(x) for x in row.get("lines") or []]
                cells, statuses = {}, []
                for c, _ in cols:
                    v = str(row.get(c) or "").strip()
                    if c == "summary":
                        cells[c] = {"value": v or None, "check": {"status": "cited"}}
                        continue
                    cells[c] = _cell(c, v, cited, lmap, ordered)
                    if v:
                        statuses.append(cells[c]["check"]["status"])
                ev = [lmap[i] for i in cited if i in lmap]
                arith = _arith(row)
                ok = all(s == "verified" for s in statuses) and arith.get("ok", True)
                model_rows.append({"row": len(model_rows) + 1, "lines": cited, "refs": g._union(ev), "cells": cells,
                                   "arith": arith, "confidence": round(sum(s == "verified" for s in statuses) / max(len(statuses), 1), 3),
                                   "review": not ok, "method": "model"})
        tables[tname] = _merge_rows(layout_rows, model_rows, doc) if layout_rows else model_rows
    return {"fields": fields, "tables": tables}


def _merge_rows(rule: list[dict], model: list[dict], doc: DocContent) -> list[dict]:
    """Rows read by rules that check out stay. The model's rows fill the rest: one that cites a line of a checked rule
    row re-read it and is dropped; a rule row that does not check out gives way to the model rows citing its lines.
    In document order, numbered again."""
    order = {l.id: i for i, l in enumerate(doc.lines)}
    good = [r for r in rule if not r["review"]]
    taken = {x for r in good for x in r["lines"]}
    kept = [m for m in model if not set(m["lines"]) & taken]
    used = {x for m in kept for x in m["lines"]}
    weak = [r for r in rule if r["review"] and not set(r["lines"]) & used]
    out = sorted(good + kept + weak, key=lambda r: min((order.get(x, 1 << 30) for x in r["lines"]), default=1 << 30))
    return [{**r, "row": i} for i, r in enumerate(out, 1)]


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
    """A model row's own arithmetic, as the rules check theirs: qty x price (+ tax + O&P) = total, RCV - depreciation
    = ACV."""
    vals = {k: str(v).strip() for k, v in row.items() if isinstance(v, (str, int, float)) and str(v).strip()}
    out = tablerows.check(vals)
    return {k: v for k, v in out.items() if k in ("calc", "acv_calc", "ok")}


def refine_calls(doc: DocContent, doc_type: str, res: dict, skip: frozenset[str] = frozenset()) -> list[Call]:
    """One more look for critical fields that are missing, unverified or only partly matched, on the pages that print
    their label (if no page prints the label, "missing" is the right answer and nothing is asked)."""
    weak = [n for n in CRITICAL.get(doc_type, [])
            if n in res["fields"] and res["fields"][n]["check"]["status"] in ("missing", "unverified", "partial")]
    by_pages: dict[tuple[int, ...], list[str]] = {}
    for n in weak:
        lp = route.label_pages(doc, doc_type, n, top=2, skip=skip)
        if lp:
            by_pages.setdefault(tuple(sorted(lp)), []).append(n)
    by_no = {p.number: p for p in doc.pages}
    calls = []
    for pgs, names in by_pages.items():
        ps = [by_no[x] for x in pgs]
        img = any(p.source in ("ocr", "none") for p in ps)
        calls.append(Call(pages=list(pgs), images=img, fields=names, table=False, extra={"refine": True}, skip=skip,
                          note="These fields were not found or not confirmed in an earlier read. Read these lines carefully; "
                               "return \"\" if a field is really not printed.",
                          num_predict=route._budget(len(names), False, 0, len(ps) if img else 0,
                                                    sum(route._chars(p, skip) for p in ps))))
    return calls


def extract(doc: DocContent, doc_type: str, model: str | None = None, images: str = "auto", *, text_model: str | None = None,
            vision_model: str | None = None, progress=None, refine: bool = True) -> dict:
    tm, vm = _models(model, text_model, vision_model)
    plan = table_plan(doc, doc_type)
    skip = plan["skip"]
    pages = route.select_pages(doc, doc_type, done=plan["done"], skip=skip)
    calls = plan_model_calls(doc, doc_type, pages, plan, images=images)
    raws, metas = run_calls(doc, doc_type, calls, text_model=tm, vision_model=vm, progress=progress)
    home = route.home_pages(doc, doc_type, skip)
    rule_rows = plan["rows"] or []
    res = ground(raws, doc, doc_type, home=home, layout_rows=rule_rows, pages=pages)
    if refine:
        rc = refine_calls(doc, doc_type, res, skip)
        if rc:
            r2, m2 = run_calls(doc, doc_type, rc, text_model=tm, vision_model=vm, progress=progress)
            raws, metas = raws + r2, metas + m2
            pages = sorted(set(pages) | {p for c in rc for p in c.pages})
            res = ground(raws, doc, doc_type, home=home, layout_rows=rule_rows, pages=pages)
    method = plan["method"] or ("model" if any(c.table for c in calls) else None)
    res.update({"doc_type": doc_type, "model": tm if tm == vm or not any(m.get("images") for m in metas) else f"{tm} + {vm}",
                "models": sorted({m["model"] for m in metas if m.get("model")}), "prompt_version": PROMPT_VERSION,
                "calls": metas, "latency_s": round(sum(m.get("latency_s") or 0 for m in metas), 1), "ocr_used": doc.ocr_used,
                "pages_read": pages, "table_method": method, "rows_read": plan["summary"], "rows_result": plan["result"]})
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
            "verified": sum(1 for x in f if x["check"]["status"] == "verified"),
            "cited": sum(1 for x in f if x["check"]["status"] == "cited"),
            "conflicts": sum(1 for x in f if x["check"]["status"] == "conflict"),
            "needs_review": sum(1 for x in f if x["value"] and x["review"]),
            "rows": len(rows), "rows_needing_review": sum(1 for r in rows if r["review"]),
            "calls": len(res.get("calls") or []), "cut_off": sum(1 for m in res.get("calls") or [] if m.get("salvaged") is not None)}
