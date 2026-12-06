"""The room checks as they went live (5 Dec 2026, the user's go-live with photo check A; HANDOFF 65).

checks.evaluate stays what held-out scored (rooms_text). This layer runs once on its result, inside checks.for_claim,
before any rule reads it (the estimate rules' EST.L10 step-back, the photo prompts' and the evidence rules' "covered"
lines, the rooms rule module and the Rooms tab):

- Notes only (ROOMS_NOTES_ONLY, default scope and overlap: both failed held-out, HANDOFF 58): their findings leave the
  review list and show on the room card as a note. Their lines are no longer "covered", so the checks that stepped back
  for them (EST.L10, the PHO.scope prompts, EVD's repair-or-replace) raise as they did before rooms-v1.
- Photo check A (ROOM_PHOTO=on with MODEL_ROOM_PHOTO_SECOND; passed its never-seen test, HANDOFF 63): ROOM.photo, where
  a room's photos show little or no damage on a surface the estimate replaces (carpet, flooring, walls, a ceiling) or
  paints with 3 or more finish coats. The grade is photo_room.sure_grade: the heaviest any usable photo of the room
  gives, a light-at-most grade counting only when both models are sure the surface is in the photo. The same
  exceptions as the word paths hold it back (Category 3 water, a pad or antimicrobial with Category 2, odour or microbial
  wording, wetness, the report calling for replacement, a separate cleaning, a colour change, new drywall, matching,
  smoke or bleed-through), and so does a report that describes damage beyond light (the photos may miss the damaged
  part). A paint line the word path already flags is not flagged twice. The lines A flags are "covered", so the photo
  prompts that ask the same question of any photo in any room step back for them, and EST.L10 steps back for its carpet.

A photo flag describes what the photos show, never cause, coverage or safety; its amount is at stake, never savings.
"""
from __future__ import annotations

from decimal import Decimal

from sqlalchemy.orm import Session

from app.config import settings
from app.models import Claim
from app.services import billing, disc
from app.services.rooms import VERSION as ROOMS_VERSION, adj_side
from app.services.rooms import checks as ck
from app.services.rooms import photo_room as pr

VERSION = "rooms-live-1"
PHOTO = "ROOM.photo"
LABEL = "Replacement or extra paint against the room's photos (two photo readers)"
VERDICT_LABEL = "Photos show little damage"
NOTE = "Shown as a note, not a flag: this check has not passed its accuracy test yet."
LIGHT = ("none", "light")
GRADE_WORDS = {"none": "no visible damage", "light": "light marks at most"}
MAX_PHOTOS = 3


def surface_of(item: str) -> str:
    """The surface the photo readers grade for a replaced item (checks.SCOPE_ITEMS)."""
    if item == "carpet":
        return "carpet"
    if item in ck.FLOOR:
        return "hard_floor"
    return "ceiling" if item in ck.CEILING else "wall"


def apply(db: Session, claim: Claim, res: dict) -> dict:
    """Once per result (res["live"] marks it): the notes-only codes, then photo check A."""
    if res.get("live"):
        return res
    res["live"] = {"version": VERSION, "notes_only": [], "photo": {"on": pr.paired(), "evaluated": 0, "unsure": []}}
    _notes_only(res)
    if pr.paired():
        _photo(db, claim, res)
    res["stats"]["findings"] = len(res["findings"])
    res["stats"]["by_code"] = {code: sum(1 for f in res["findings"] if f["code"] == code)
                               for code in (*ck.FLAG_CODES, PHOTO)}
    return res


# ---------------------------------------------------------------- notes only
def _notes_only(res: dict) -> None:
    codes = settings.rooms_notes_only
    if not codes:
        return
    cards = {c["id"]: c for c in res["rooms"]}
    keep = []
    for f in res["findings"]:
        if f["code"] not in codes:
            keep.append(f)
            continue
        res["live"]["notes_only"].append({"code": f["code"], "key": f["key"], "room": f["room"], "title": f["title"]})
        c = cards.get(f["room"])
        if c is None:
            continue
        if f["key"] in c["flags"]:
            c["flags"].remove(f["key"])
        c["notes"] = sorted({*c["notes"], f"{f['title']}. {NOTE}"})
        for cell in c["cells"]:
            for ch in cell["checks"]:
                if ch.get("key") == f["key"]:
                    ch["key"], ch["note_only"] = None, True
    res["findings"] = keep
    if ck.SCOPE in codes:
        res["covered"]["scope"] = set()


# ---------------------------------------------------------------- photo check A
def _add_check(card: dict, item: str, verdict: str, why: str, *, key: str | None = None, lines=(), label: str | None = None) -> None:
    """checks._cell on a finished card: one check's verdict on one item, the cell's verdict the strongest."""
    cell = next((c for c in card["cells"] if c["item"] == item), None)
    if cell is None:
        cell = {"item": item, "name": label or ck._bare(item), "verdict": "cannot_tell", "why": None, "checks": [],
                "lines": [], "statements": []}
        card["cells"].append(cell)
    cell["checks"].append({"code": PHOTO, "verdict": verdict, "why": why, "key": key, "by": None})
    if cell["why"] is None or ck._RANK[verdict] > ck._RANK[cell["verdict"]]:
        cell["verdict"], cell["why"] = verdict, why
    for i in lines:
        if i not in cell["lines"]:
            cell["lines"].append(i)
    card["cells"].sort(key=lambda c: (-ck._RANK[c["verdict"]], c["name"]))
    card["counts"] = {v: sum(1 for c in card["cells"] if c["verdict"] == v) for v in ck._RANK}


def _photo(db: Session, claim: Claim, res: dict) -> None:
    led = res["ledger"]
    raw = {r["id"]: r for r in led.get("rooms") or []}
    cards = {c["id"]: c for c in res["rooms"]}
    by_card: dict[str, list[dict]] = {}
    for x in pr.placed(db, claim, res):
        if x["card"]:
            by_card.setdefault(x["card"], []).append(
                {**x["r"], "document_id": x["p"]["document_id"], "output_id": x["o"].id,
                 "filename": x["p"]["doc"].filename, "photo_source": x["p"]["source"]})
    ctx = {"claim_id": claim.id, "water": res.get("water") or {},
           "labels": ck.report_labels(db, led.get("report_documents") or []), "res": res}
    for cid, reads in by_card.items():
        c, room = cards.get(cid), raw.get(cid)
        if c is None or room is None or not any(pr.usable(r) for r in reads):
            continue
        r = ck._ctx(led, room)
        _scope(r, c, reads, ctx)
        _paint(r, c, reads, ctx)
    res["rooms"].sort(key=lambda c: (-len(c["flags"]), -sum(1 for x in c["cells"] if ck._RANK[x["verdict"]] == 2),
                                     -c["counts"]["consistent"], c["id"]))


def _photo_side(reads: list[dict], surface: str, grade: str, note: str) -> dict:
    r = reads[0]
    s = next((s for s in r.get("surfaces") or [] if s["surface"] == surface), {})
    box = (s.get("boxes") or [None])[0]
    words = f"{pr.SURFACE_WORDS[surface]}: {pr.CONDITION_WORDS[grade]}"
    side = disc.photo_side({"document_id": r["document_id"], "filename": r.get("filename")},
                           {"bbox": box.get("bbox") if isinstance(box, dict) else None, "description": words}, note=note,
                           role="Photos of this room")
    side["refs"] = _photo_refs(reads)
    return side


def _photo_refs(reads: list[dict]) -> list[dict]:
    out = []
    for r in reads[:MAX_PHOTOS]:
        out.append({"document_id": r["document_id"], "page": 1})
        src = r.get("photo_source") or {}
        if src.get("parent_id") and src.get("page"):
            out.append({"document_id": src["parent_id"], "page": src["page"], "bbox": src.get("bbox")})
    return out


def _photos_say(reads: list[dict], where: str, grade: str) -> str:
    n = len(reads)
    return (f"{'One photo' if n == 1 else f'{n} photos'} of this room show{'s' if n == 1 else ''} the {where} with "
            f"{GRADE_WORDS[grade]}. Two photo readers agree on that, and both are sure the {where} is in the photo")


def _finding(r: dict, c: dict, ctx: dict, key: str, item: str, verdict: str, title: str, detail: str, check: str, *,
             amount: Decimal, lines: list[dict], reads: list[dict], surface: str, grade: str, checked: list, notes,
             values: dict, topic: str, est_note: str, supersedes: list | None = None) -> None:
    stmts = list(dict((s["i"], s) for s, _ in notes).values())
    refs = [x for l in lines for x in (l.get("refs") or [])] + _photo_refs(reads) + [ck._sref(s) for s in stmts[:3]]
    photo_note = f"{pr.SURFACE_WORDS[surface]}: {GRADE_WORDS[grade]}"
    data = {"version": VERSION, "checks_version": ck.VERSION, "rooms_version": ROOMS_VERSION, "verdict": verdict,
            "verdict_label": VERDICT_LABEL, "room": r["room"]["name"], "room_id": r["id"], "item": item,
            "lines": [ck._line_view(l) for l in lines], "statements": [ck._stmt_view(s) for s in stmts],
            "photos": [{"document_id": x["document_id"], "output_id": x.get("output_id")} for x in reads[:MAX_PHOTOS]],
            "values": {**values, "photo_grade": grade, "photos": len(reads), "surface": surface,
                       "there_bar": settings.room_photo_there,
                       "models": [settings.model_room_photo, settings.model_room_photo_second]},
            "exceptions_checked": checked, "supersedes": supersedes or [], "water": {"category": ctx["water"].get("category")},
            "not_savings": True, "amount_label": "at stake, not savings", "check": " ".join(check.split()),
            **disc.payload("photo_text", topic, ck._estimate_side(lines, est_note),
                           _photo_side(reads, surface, grade, f"Shows {GRADE_WORDS[grade]}"),
                           f"{est_note}; the photos show {GRADE_WORDS[grade]}")}
    f = {"code": PHOTO, "key": key, "title": title, "detail": " ".join(detail.split()), "severity": "medium",
         "category": ck.CATEGORY, "amount": ck.q(amount), "refs": refs, "data": ck.jsonable(data), "room": r["id"],
         "item": item}
    ctx["res"]["findings"].append(f)
    c["flags"].append(key)


def _scope(r: dict, c: dict, reads: list[dict], ctx: dict) -> None:
    """A replacement of carpet, flooring, walls or a ceiling where the room's photos show little or no damage."""
    live = ctx["res"]["live"]["photo"]
    cat = ctx["water"].get("category")
    by_item: dict[str, list[dict]] = {}
    for l in r["lines"]:
        if l["op"] in ck.REPLACING:
            k = ck._scope_item(l)
            if k is not None:
                by_item.setdefault(k, []).append(l)
    for k, ls in by_item.items():
        surface = surface_of(k)
        name = pr.SURFACE_WORDS[surface].lower()
        idx = [l["i"] for l in ls]
        grade, shown = pr.sure_grade(reads, surface)
        if grade is None:
            _add_check(c, k, "cannot_tell", f"No photo of this room shows the {name} clearly enough to judge", lines=idx)
            live["unsure"].append(f"{r['label']}, {ck._bare(k)}")
            continue
        live["evaluated"] += len(ls)
        if grade not in LIGHT:
            _add_check(c, k, "consistent", f"The photos show {pr.CONDITION_WORDS[grade]}", lines=idx)
            continue
        notes = ck._notes(r["words"], k)
        cond = ck._condition(notes)
        checked, held, exc = ck._exceptions()
        exc("category_3", cat == 3, "Category 3 water is stated in the claim documents")
        pad = bool(r["signals"] & {"pad", "biocide"}) or any(
            "carpet_pad" in x["items"] or "treat" in (x.get("bills") or {}).get("work", ())
            or "biocide" in adj_side.signals_of(x.get("description") or "") for x in r["lines"])
        exc("category_2_pad_biocide", cat == 2 and pad, "Category 2 water, with the pad or an antimicrobial treatment noted")
        sig = sorted((r["signals"] | ck._signals_of_lines(ls)) & ck.SCOPE_SIGNALS)
        exc("signals", bool(sig), "The documents mention " + ", ".join(ck.SIGNAL_WORDS[x] for x in sig) if sig else
            "No odour, microbial growth, delamination, long wetness, seam or matching wording")
        exc("wet", any(n.get("wet") for _, n in notes) and cat != 1,
            "The adjuster report says it is wet, and no Category 1 water is stated")
        exc("report_replaces", any(n.get("action") == "replace" for _, n in notes),
            "The adjuster report itself calls for replacement")
        groups = {l["group"] for l in ls}
        cleans = [x for x in r["lines"] if x["op"] == "clean" and k in x["items"] and x["group"] in groups]
        exc("separate_clean", any(ck._unit(x) != ck._unit(ls[0]) or x["qty"] != ls[0]["qty"] for x in cleans),
            "The estimate also cleans part of it, over a different area")
        exc("report_damage", cond == "damaged",
            "The adjuster report describes damage beyond light: the photos may not show the damaged part")
        if held:
            _add_check(c, k, "consistent", held[0], lines=idx)
            continue
        fam = "floor" if k in ck.FLOOR else "walls" if k in ck.WALL else "ceiling"
        advice = {"floor": "Light marks on a floor covering usually call for cleaning and deodorising, not replacement.",
                  "walls": "Light marks on walls usually call for a stain-blocking primer and paint, not new drywall.",
                  "ceiling": "Light marks on a ceiling usually call for a stain-blocking primer and paint, not "
                             "replacement."}[fam]
        replaces = ls[0]["op"] == "replace" or bool(ck.REPLACE_WORD.search(ls[0].get("description") or ""))
        verb, what = ("replaces", ck._name(k)) if replaces else ("installs", f"new {ck._bare(k)}")
        acv = sum((ck._acv(l) for l in ls), ck.D0)
        sup = [ck.finding_id(ctx["claim_id"], "EST.L10", l["key"]) for l in ls
               if ck.est.CARPET_RE.search(l.get("description") or "") and ck.est.REPLACE_RE.search(l.get("description") or "")
               and not ck.est.NOT_CARPET_REPLACE.search((l.get("description") or "").split(",")[0])]
        said = ""
        if notes and cond in LIGHT:
            s0, n0 = ck._lead(notes, cond)
            said = f" {ck._where(s0, ctx['labels'])} says \"{n0.get('quote') or s0['text']}\"."
        check = (f"{advice} Check whether the replacement is supported: damage can be hidden from the camera or sit in a "
                 "part of the room the photos do not show.")
        key = f"{r['id']}|{k}|photo|{ls[0]['key']}"
        _finding(r, c, ctx, key, k, "additional_scope",
                 f"{r['label']}: {ck._bare(k)} {'replaced' if replaces else 'installed new'}; the room's photos show "
                 f"{GRADE_WORDS[grade]}",
                 f"The estimate {verb} {what} in {r['label']} ({ck._lnames(ls)}: {ls[0].get('description')}; "
                 f"{' + '.join(ck._qty(l) for l in ls)}; {ck.usd(acv)} ACV). {_photos_say(shown, name, grade)}.{said} "
                 f"{check} The ACV is what these lines put at stake, not a saving: the lighter work still costs something.",
                 check, amount=acv, lines=ls, reads=shown, surface=surface, grade=grade, checked=checked, notes=notes,
                 values={"work": ls[0]["op"], "report_grade": cond, "water_category": cat},
                 topic=f"{ck._cap(ck._bare(k))} in {r['label']}", est_note=f"{ck._cap(verb)} {what}", supersedes=sup)
        _add_check(c, k, "additional_scope", f"Replaced, while the photos show {GRADE_WORDS[grade]}", key=key, lines=idx)
        ctx["res"]["covered"]["scope"].update(l["output_id"] for l in ls)


def _paint(r: dict, c: dict, reads: list[dict], ctx: dict) -> None:
    """3 or more finish coats (or 2 seal and 2 paint) on walls or a ceiling the room's photos show with little or no
    damage, where the word path raised no flag on those lines."""
    live = ctx["res"]["live"]["photo"]
    word_flagged = {i for f in ctx["res"]["findings"] if f["code"] == ck.PAINT and f["room"] == r["id"]
                    for i in (x["i"] for x in f["data"].get("lines") or [])}
    groups: dict[str, list[dict]] = {}
    for l in r["lines"]:
        groups.setdefault(l["group"], []).append(l)
    texts = [s["text"] for s in r["words"]] + [l.get("description") or "" for l in r["lines"]]
    colour = "colour_change" in r["signals"] or any(ck.COLOUR.search(t) for t in texts)
    continuity = "matching" in r["signals"] or any(ck.CONTINUITY.search(t) for t in texts)
    sig = sorted((r["signals"] | ck._signals_of_lines(r["lines"])) & {"smoke", "odour", "bleed"})
    for ls in groups.values():
        done: set[frozenset] = set()
        for surf, tag in (("walls", "wall"), ("ceiling", "ceiling")):
            keep: list[dict] = []
            for l in sorted(ls, key=lambda x: x["i"]):  # checks._paint's own line choice
                if not ({"paint", "seal"} & set(l.get("ops") or ())) or tag not in (l.get("surfaces") or ()):
                    continue
                if any(billing.compare(x, x["bills"], l, l["bills"])["kind"] for x in keep):
                    continue
                keep.append(l)
            known = [l for l in keep if (l.get("coats") or {}).get("finish") is not None]
            if not known:
                continue
            finish = sum(l["coats"]["finish"] for l in known)
            seal = sum(ck._seal(l) for l in keep)
            idx = [l["i"] for l in keep]
            if not (finish >= 3 or (seal >= 2 and finish >= 2)) or frozenset(idx) in done or set(idx) <= word_flagged:
                continue
            done.add(frozenset(idx))
            both = any({"wall", "ceiling"} <= set(l.get("surfaces") or ()) for l in keep)
            where = "walls and ceiling" if both else surf
            graded = [pr.sure_grade(reads, s) for s in (("wall", "ceiling") if both else (tag,))]
            if any(g is None for g, _ in graded):
                _add_check(c, tag, "cannot_tell", f"No photo of this room shows the {where} clearly enough to judge",
                           lines=idx, label=surf)
                live["unsure"].append(f"{r['label']}, paint on the {where}")
                continue
            live["evaluated"] += len(keep)
            grade = max((g for g, _ in graded), key=lambda g: pr.rp.HEAVIER[g])
            shown = list({id(x): x for _, xs in graded for x in xs}.values())
            if grade not in LIGHT:
                _add_check(c, tag, "consistent", f"The photos show {pr.CONDITION_WORDS[grade]}", lines=idx, label=surf)
                continue
            notes = [(s, n) for s in r["words"] for n in s["notes"]
                     if ck._note_surface(n) in ({"walls", "ceiling"} if both else {surf})]
            cond = ck._condition(notes)
            checked, held, exc = ck._exceptions()
            exc("colour_change", colour, "A colour change is mentioned")
            new = [x for x in r["lines"] if x["op"] in ("replace", "install", "repair")
                   and set(x["items"]) & (ck.WALL | ck.CEILING if both else ck.WALL if surf == "walls" else ck.CEILING)]
            exc("new_surface", bool(new), f"New or repaired {'drywall' if surf == 'walls' else 'ceiling'} in the room "
                f"({ck._lnames(new)})" if new else "No new or repaired surface in the room")
            exc("matching", continuity, "Matching or paint-to-the-corner wording")
            exc("signals", bool(sig), "The documents mention " + ", ".join(ck.SIGNAL_WORDS[x] for x in sig) if sig else
                "No smoke, odour or bleed-through")
            exc("report_damage", cond == "damaged",
                "The adjuster report describes damage beyond light: the photos may not show the damaged part")
            if held:
                _add_check(c, tag, "consistent", held[0], lines=idx, label=surf)
                continue
            total = finish + seal
            extra = max(total - (3 if seal else 2), 1)
            coats = f"{finish} finish coats" + (f" and {seal} seal coat{'s' if seal != 1 else ''}" if seal else "")
            acv = sum((ck._acv(l) for l in keep), ck.D0)
            amount = acv * extra / total if total else ck.D0
            check = ("A primer and 2 coats is usual for light marks. Check whether the extra coat is needed: a colour "
                     "change, new drywall, smoke or bleed-through would justify it, and damage can sit out of the photos' "
                     "view.")
            key = f"{r['id']}|{tag}|photo|{keep[0]['key']}"
            surface = "ceiling" if tag == "ceiling" and not both else "wall"
            _finding(r, c, ctx, key, tag, "paint_vs_damage",
                     f"{r['label']}: {coats} on the {where}; the room's photos show {GRADE_WORDS[grade]}",
                     f"The estimate puts {coats} on the {where} of {r['label']} ({ck._lnames(keep)}: "
                     f"{keep[0].get('description')}). {_photos_say(shown, where, grade)}. {check} The amount is the share "
                     f"of these lines' ACV ({ck.usd(acv)}) for the coat{'s' if extra != 1 else ''} above the usual: at "
                     "stake, not a saving.",
                     check, amount=amount, lines=keep, reads=shown, surface=surface, grade=grade, checked=checked,
                     notes=notes, values={"finish_coats": finish, "seal_coats": seal, "report_grade": cond},
                     topic=f"Paint on the {where} of {r['label']}", est_note=ck._cap(coats))
            _add_check(c, tag, "paint_vs_damage", f"{ck._cap(coats)}, while the photos show {GRADE_WORDS[grade]}",
                       key=key, lines=idx, label=surf)
            ctx["res"]["covered"]["paint"].update(l["output_id"] for l in keep)
