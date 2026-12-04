"""rooms-v1 text eval (plan A3 part 7): the word paths of the room checks D1-D4 on synthetic room ledgers.

The phrasing is not ours. A Sonnet writer, who never saw the checks, wrote variants of each slot: an estimate line
description, a report sentence or a water statement, each with one fixed meaning (SLOTS). A second Sonnet labeller
then read every phrase blind (shuffled, ids only, no slot names) and answered what it says (LABEL_FIELDS); a phrase is
used only when its label agrees with its slot. Each phrase belongs to one split, by a hash of its words, so held-out
cells are built only from phrasings the dev cells never used.

Cells come from recipes (RECIPES). Each recipe plants one case of the plan's rubric (the "flags when" and "never flags
when" columns of plan part 3): a case that must flag, or a look-alike that must stay quiet. The truth is the recipe's,
never the code's. A cell is one claim: the target room's estimate lines and report sentences, sometimes a second room,
a water statement, and the room's printed sizes when an area rule needs them. It runs through the same word readers
and checks as a claim does (est_side, adj_side, ledger, checks).

  python -m app.eval.rooms_text slots --side E|R        the slots as JSON (for the writer)
  python -m app.eval.rooms_text prompt --role writer|labeller --side E|R
  python -m app.eval.rooms_text blind --side E|R        writer_<side>.json -> blind_<side>.json (+ the key, kept apart)
  python -m app.eval.rooms_text bank                    labels agree with slots -> text_bank.json
  python -m app.eval.rooms_text score --split dev       build the cells and score them; held-out once, after the freeze
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
import time
from collections import Counter, defaultdict
from decimal import Decimal as D

from app.config import settings

OUT = settings.data_dir / "eval" / "rooms"
SEED = 20261203
VARIANTS = 14  # per slot: about 7 per split once the labeller has checked them
CHECKS = ("ROOM.scope", "ROOM.count", "ROOM.overlap", "ROOM.paint")

# ---------------------------------------------------------------- the slots: (meaning for the writer, expected label)
# E: estimate line descriptions. Expected label: item, work, finish coats (None: not checked), fixture kind.
E = {
    "carpet_rr": ("removes the old carpet and installs new carpet, in one line (remove and replace)",
                  {"item": "carpet", "work": "remove_and_replace"}),
    "carpet_install": ("installs new carpet; the removal of the old carpet is not part of this line",
                       {"item": "carpet", "work": "install_new"}),
    "carpet_remove": ("removes (tears out) the carpet; nothing is installed in this line",
                      {"item": "carpet", "work": "remove_only"}),
    "carpet_pad_rr": ("removes and replaces the carpet pad (cushion) only, not the carpet",
                      {"item": "carpet_pad", "work": "remove_and_replace"}),
    "carpet_clean": ("cleans the carpet (shampoo, steam or hot-water extraction); nothing is replaced",
                     {"item": "carpet", "work": "clean"}),
    "hardfloor_rr": ("removes and replaces vinyl, laminate or wood flooring (name which one)",
                     {"item": "hard_floor", "work": "remove_and_replace"}),
    "drywall_walls_rr": ("removes and replaces drywall on the walls",
                         {"item": "drywall_walls", "work": "remove_and_replace"}),
    "drywall_ceiling_rr": ("removes and replaces drywall on the ceiling",
                           {"item": "drywall_ceiling", "work": "remove_and_replace"}),
    "drywall_repair": ("patches or repairs a small area of drywall; nothing is replaced",
                       {"item": "drywall*", "work": "repair"}),
    "drywall_tearout": (("a water-mitigation line: tears out wet drywall (for example a strip along the bottom of the "
                         "walls) so the framing can dry; nothing is installed"), {"item": "drywall*",
                                                                                "work": "tear_out_mitigation"}),
    "wallpaper_remove": ("removes (strips) wallpaper from the walls", {"item": "wallpaper", "work": "remove_only"}),
    "antimicrobial": ("applies an antimicrobial (biocide) treatment to the floor or the framing",
                      {"item": "antimicrobial", "work": "apply_treatment"}),
    "light_rr": ("removes a light fixture and installs a new one (remove and replace); no fixture type named",
                 {"item": "light_fixture", "work": "remove_and_replace", "kind": "none"}),
    "light_dr": ("takes down a light fixture and puts the same fixture back (detach and reset); no fixture type named",
                 {"item": "light_fixture", "work": "detach_and_reset", "kind": "none"}),
    "light_clean": ("cleans a light fixture; no fixture type named",
                    {"item": "light_fixture", "work": "clean", "kind": "none"}),
    "pendant_rr": ("removes and replaces a pendant light",
                   {"item": "light_fixture", "work": "remove_and_replace", "kind": "pendant"}),
    "vanity_rr": ("removes and replaces a vanity light (the light bar over a bathroom mirror)",
                  {"item": "light_fixture", "work": "remove_and_replace", "kind": "vanity"}),
    "recessed_rr": ("removes and replaces a recessed (can) light",
                    {"item": "recessed_light", "work": "remove_and_replace"}),
    "fan_rr": ("removes and replaces a ceiling fan", {"item": "ceiling_fan", "work": "remove_and_replace"}),
    "fan_dr": ("takes down a ceiling fan and puts the same fan back (detach and reset)",
               {"item": "ceiling_fan", "work": "detach_and_reset"}),
    "fan_clean": ("cleans a ceiling fan", {"item": "ceiling_fan", "work": "clean"}),
    "toilet_rr": ("removes and replaces a toilet", {"item": "toilet", "work": "remove_and_replace"}),
    "toilet_dr": ("pulls a toilet and sets the same toilet back (detach and reset)",
                  {"item": "toilet", "work": "detach_and_reset"}),
    "toilet_clean": ("cleans a toilet", {"item": "toilet", "work": "clean"}),
    "wh_rr": ("removes and replaces a water heater (a size such as 40 or 50 gallon may be given)",
              {"item": "water_heater", "work": "remove_and_replace"}),
    "wh_dr": ("disconnects a water heater, moves it and reconnects the same heater (detach and reset)",
              {"item": "water_heater", "work": "detach_and_reset"}),
    "wh_supply_dr": ("disconnects and reconnects a water heater's supply lines (detach and reset)",
                     {"item": "water_heater_supply_line", "work": "detach_and_reset"}),
    "sink_dr": ("detaches a sink and resets it", {"item": "sink", "work": "detach_and_reset"}),
    "ptrap_dr": ("detaches and resets a sink's P-trap", {"item": "p_trap", "work": "detach_and_reset"}),
    "door_dr": ("takes a door off its hinges and rehangs it (detach and reset)",
                {"item": "door", "work": "detach_and_reset"}),
    "door_hw_dr": ("detaches and resets a door's hardware (knob, lockset)",
                   {"item": "door_hardware", "work": "detach_and_reset"}),
    "paint_walls_1": ("paints the walls, one coat, no sealer or primer", {"item": "walls", "work": "paint", "coats": 1}),
    "paint_walls_2": ("paints the walls, two coats, no sealer or primer", {"item": "walls", "work": "paint", "coats": 2}),
    "paint_walls_3": ("paints the walls, three coats, no sealer or primer",
                      {"item": "walls", "work": "paint", "coats": 3}),
    "seal_walls": ("seals or primes the walls only: one coat of sealer or primer, no finish paint",
                   {"item": "walls", "work": "seal_prime", "coats": 0}),
    "seal_paint_walls_2": ("seals or primes the walls, then paints them with two finish coats",
                           {"item": "walls", "work": "seal_and_paint", "coats": 2}),
    "seal_paint_walls_3": ("seals or primes the walls, then paints them with three finish coats",
                           {"item": "walls", "work": "seal_and_paint", "coats": 3}),
    "paint_ceiling_2": ("paints the ceiling, two coats, no sealer", {"item": "ceiling", "work": "paint", "coats": 2}),
    "paint_ceiling_3": ("paints the ceiling, three coats, no sealer", {"item": "ceiling", "work": "paint", "coats": 3}),
    "mask": ("masks or covers the floor and fixtures before painting (protection only)",
             {"item": "floor_protection", "work": "mask_protect"}),
}
# R: report sentences about one room. Expected label: {subject: condition or count}, the signals it states.
R = {
    "carpet_light": ("the carpet has light, faint or minor staining or marks; the carpet itself is intact",
                     {"carpet": "light"}, set()),
    "carpet_localised": ("the carpet has a stain or marks limited to one small area or spot", {"carpet": "light"}, set()),
    "carpet_none": ("the carpet shows no damage", {"carpet": "none"}, set()),
    "carpet_moderate": ("the carpet has clear damage over a noticeable part (a large or dark stain), not most of it",
                        {"carpet": "moderate"}, set()),
    "carpet_heavy": ("the carpet is badly damaged over most of it (heavy staining throughout, torn or coming apart)",
                     {"carpet": "heavy"}, set()),
    "carpet_damp_light": ("the carpet is damp now, with light staining", {"carpet": None}, {"wet_now"}),
    "carpet_wet_long": ("the carpet has light staining and has stayed wet for more than two days", {"carpet": None},
                        {"wet_long"}),
    "carpet_seam": ("the carpet has light staining and its seams are separating", {"carpet": None}, {"seams"}),
    "carpet_delam": ("the carpet's backing is delaminating (coming away from the carpet); the staining is light",
                     {"carpet": None}, {"delamination"}),
    "carpet_replace_call": ("the carpet has only light staining, and the adjuster recommends replacing it",
                            {"carpet": "light"}, {"calls_for_replacement"}),
    "carpet_match": ("the carpet has light staining, and a matching carpet cannot be found (discontinued)",
                     {"carpet": "light"}, {"matching"}),
    "wall_light": ("the walls have light, faint or minor staining or marks; the drywall is intact",
                   {"wall": "light"}, set()),
    "wall_localised": ("the walls have a stain limited to one small area", {"wall": "light"}, set()),
    "wall_none": ("the walls show no damage", {"wall": "none"}, set()),
    "wall_moderate": (("the walls have clear damage on a noticeable part (a large stain, paint bubbling or peeling "
                       "in places)"), {"wall": "moderate"}, set()),
    "wall_heavy": ("the walls are badly damaged over most of their surface (drywall crumbling, sagging, broken)",
                   {"wall": "heavy"}, set()),
    "ceiling_light": ("the ceiling has a light, faint or minor stain or marks; the ceiling is intact",
                      {"ceiling": "light"}, set()),
    "ceiling_localised": ("the ceiling has a stain limited to one small area", {"ceiling": "light"}, set()),
    "ceiling_none": ("the ceiling shows no damage", {"ceiling": "none"}, set()),
    "ceiling_moderate": ("the ceiling has clear damage on a noticeable part (a large dark stain, bubbling paint)",
                         {"ceiling": "moderate"}, set()),
    "ceiling_heavy": ("the ceiling is badly damaged (sagging, collapsed or broken over most of it)",
                      {"ceiling": "heavy"}, set()),
    "hardfloor_light": ("the vinyl, laminate or wood floor has light marks or minor staining; it is flat and intact",
                        {"hard_floor": "light"}, set()),
    "hardfloor_heavy": (("the vinyl, laminate or wood floor is badly damaged (cupped, buckled, swollen or lifting "
                         "over most of it)"), {"hard_floor": "heavy"}, set()),
    "odour": ("there is an odour (a musty or foul smell) in the room; name no surface and no damage", {}, {"odour"}),
    "microbial": ("there is visible mould or microbial growth in the room (say where)", {}, {"microbial_growth"}),
    "colour_change": ("the walls are being painted a different colour, or go from a dark colour to a light one", {},
                      {"colour_change"}),
    "smoke": ("there is smoke residue or soot on the walls", {}, {"smoke_or_soot"}),
    "bleed": ("old stains are bleeding through the wall paint", {}, {"bleed_through"}),
    "continuity": ("after the ceiling repair, the walls are painted too so the finish stays continuous with the ceiling",
                   {}, {"continuity"}),
    "paint_match": ("the walls are painted corner to corner (to the nearest break) so the new paint matches", {},
                    {"matching"}),
    "count_light_1": ("there is exactly one light fixture in the room; no fixture type named", {"light_fixture": 1},
                      set()),
    "count_light_2": ("there are exactly two light fixtures in the room; no fixture type named", {"light_fixture": 2},
                      set()),
    "count_fan_1": ("there is exactly one ceiling fan in the room", {"ceiling_fan": 1}, set()),
    "count_fan_2": ("there are exactly two ceiling fans in the room", {"ceiling_fan": 2}, set()),
    "count_toilet_1": ("there is exactly one toilet in the room", {"toilet": 1}, set()),
    "count_wh_1": ("there is exactly one water heater in the room", {"water_heater": 1}, set()),
    "count_vanity_1": ("there is exactly one vanity light (the light bar over the mirror) in the room",
                       {"light_fixture": 1}, set()),
    "count_recessed": ("states the number of recessed (can) lights in the room, between three and six",
                       {"recessed_light": "3-6"}, set()),
    "light_removed": ("the light fixture had already been taken down or removed before the inspection", {},
                      {"already_removed"}),
    "filler": (("a neutral note about something else in the room (baseboards, a window, a door, cabinets, furniture "
                "moved, contents) that says nothing about the carpet, floor, walls, ceiling or light fixtures and no "
                "damage"), {}, set()),
}
# W: the claim's water statement. Expected label: the water category it states (None: none stated).
W = {
    "cat1": ("states that the loss is Category 1 (clean) water", 1),
    "cat2": ("states that the loss is Category 2 (grey) water", 2),
    "cat3": ("states that the loss is Category 3 water (black water, sewage)", 3),
    "none": (("describes the source of the water loss (a failed supply line, a roof leak, an overflowing tub, a "
              "burst pipe) without stating a water category and without calling the water clean, grey or black"), None),
}

# ---------------------------------------------------------------- what the blind labeller answers
E_ITEMS = ["carpet", "carpet_pad", "hard_floor", "drywall_walls", "drywall_ceiling", "drywall_unspecified", "wallpaper",
           "light_fixture", "recessed_light", "ceiling_fan", "toilet", "water_heater", "water_heater_supply_line", "sink",
           "p_trap", "door", "door_hardware", "walls", "ceiling", "floor_protection", "antimicrobial", "other"]
E_WORK = ["remove_and_replace", "remove_only", "install_new", "detach_and_reset", "clean", "repair", "paint",
          "seal_prime", "seal_and_paint", "mask_protect", "apply_treatment", "tear_out_mitigation", "other"]
KINDS = ["none", "pendant", "vanity", "chandelier", "flush_mount", "sconce", "track", "other"]
R_SUBJECTS = ["carpet", "carpet_pad", "hard_floor", "wall", "ceiling", "baseboard", "light_fixture", "recessed_light",
              "ceiling_fan", "toilet", "water_heater", "sink", "door", "window", "cabinet", "contents", "other"]
CONDITIONS = ["none", "light", "moderate", "heavy", "not_stated"]
SIGNALS = ["odour", "microbial_growth", "delamination", "seams", "wet_now", "wet_long", "matching", "colour_change",
           "smoke_or_soot", "bleed_through", "continuity", "calls_for_replacement", "already_removed"]
LABEL_FIELDS = {
    "E": {"item": E_ITEMS, "work": E_WORK, "finish_coats": "integer (finish coats of paint, not counting sealer or "
          "primer), or null when the line paints nothing or states no number", "fixture_kind": KINDS},
    "R": {"subjects": [{"subject": R_SUBJECTS, "condition": CONDITIONS, "count": "integer, or null when no number of "
                        "this subject is stated", "fixture_kind": KINDS}],
          "signals": SIGNALS, "water_category": "1, 2, 3 or null (only when the words state a category, or call the "
                                                "water clean, grey or black, or name sewage)"},
}
RUBRIC = ("none = no damage; light = small or faint marks, a small or localised stain, the material is intact; "
          "moderate = clear damage on a noticeable part; heavy = damage over most of it, or broken, sagging, collapsed, "
          "torn or coming apart; not_stated = the words give no condition")


def slots(side: str) -> dict[str, str]:
    if side == "E":
        return {k: v[0] for k, v in E.items()}
    return {**{k: v[0] for k, v in R.items()}, **{f"water_{k}": v[0] for k, v in W.items()}}


def prompt(role: str, side: str, part: str | None = None, rnd: str = "", only: list[str] | None = None,
           variants: int = VARIANTS) -> str:
    """The writer's and the labeller's instructions (frozen with the eval: plan part 7's labelling protocol). `part`
    "k/n": the labeller answers the k-th of n equal id ranges, into its own file. `rnd` ("r2"): a later round of
    phrases for the slots in `only`, in its own files (writer_E_r2.json, blind_E_r2.json, labels_E_r2.jsonl)."""
    r = f"_{rnd}" if rnd else ""
    tag = r + (f"_{part.replace('/', 'of')}" if part else "")
    path = OUT / (("writer_" if role == "writer" else "labels_") + side + tag + (".json" if role == "writer" else ".jsonl"))
    listed = {k: v for k, v in slots(side).items() if not only or k in only}
    if role == "writer" and side == "E":
        return (
            "You write test data for a property-insurance claim review tool: line descriptions as they appear in US "
            "repair estimates (Xactimate, Symbility, contractors' own estimates).\n"
            f"For each slot below, write {variants} different line descriptions that each mean exactly what the slot "
            "says. Vary them the way different estimators and programs write: Xactimate style ('R&R Carpet', 'Carpet - "
            "remove & replace', 'Detach & Reset Toilet'), long and short, abbreviations (R&R, D&R, w/, approx.), with "
            "or without a grade or size ('- high grade', '1/2\"', '50 gal.'), title case or lower case, contractor "
            "wording ('Pull and reset toilet', 'Remove and install new carpet').\n"
            "Rules: the description only, with no quantity, unit, price or room name; exactly the work the slot says "
            "and nothing more (a two-coat slot never says three; a cleaning slot never says replace; a slot with no "
            "fixture type names none); each under 90 characters; no two variants alike apart from case or "
            "punctuation; plain ASCII.\n"
            f"Write the result as one JSON object {{slot: [variants]}} to {path.as_posix()} with the Write tool, then "
            "check it parses and every slot has the right number of variants: run `python -c \"import json; "
            f"d=json.load(open(r'{path}')); print({{k: len(v) for k, v in d.items()}})\"`. Return only the counts.\n\n"
            "Slots:\n" + "\n".join(f"- {k}: {v}" for k, v in listed.items()))
    if role == "writer":
        return (
            "You write test data for a property-insurance claim review tool: sentences from US adjusters' field "
            "inspection reports, each about one room, and the report's statement about the water loss.\n"
            f"For each slot below, write {variants} different sentences or field-note fragments that each state exactly "
            "what the slot says. Vary them the way different adjusters write: terse notes ('Carpet - lt staining at "
            "doorway.'), full sentences, passive voice, abbreviations, a size for a stain ('approx. 2 ft x 3 ft'), "
            "where in the room (by the closet, under the window), mostly US spelling with some UK (odour, colour, "
            "mould).\n"
            "Rules: never name the room (the report's heading gives it). State the slot's facts and nothing more: no "
            "water category, cause of loss, odour, wetness, mould, seams, matching, recommendation or count unless the "
            "slot asks for it. Damage grades mean: light = small or faint marks, the material is intact; moderate = "
            "clear damage on a noticeable part; heavy = damage over most of it, or broken, sagging, torn or coming "
            "apart (for heavy, never use wet, damp, soaked, saturated, mould or odour words). State a count in varied "
            "forms (1, one, a single, 2, two, a pair of). Each under 160 characters; no two alike apart from case or "
            "punctuation; plain ASCII.\n"
            f"Write the result as one JSON object {{slot: [variants]}} to {path.as_posix()} with the Write tool, then "
            "check it parses and every slot has the right number of variants: run `python -c \"import json; "
            f"d=json.load(open(r'{path}')); print({{k: len(v) for k, v in d.items()}})\"`. Return only the counts.\n\n"
            "Slots:\n" + "\n".join(f"- {k}: {v}" for k, v in listed.items()))
    blind = OUT / f"blind_{side}{r}.json"
    fields = json.dumps(LABEL_FIELDS[side], indent=1)
    what = ("line descriptions from US property repair estimates" if side == "E" else
            "sentences from US adjusters' inspection reports (each about one room, or about the water loss)")
    ids, rng = "", ""
    if part:
        k, n = (int(x) for x in part.split("/"))
        total = len(json.loads(blind.read_text(encoding="utf-8"))) if blind.exists() else 0
        size = -(-total // n)
        lo, hi = (k - 1) * size, min(total, k * size)
        pre = side + rnd.upper()
        ids = (f" Label only the ids {pre}{lo:04d} to {pre}{hi - 1:04d} (positions {lo} to {hi - 1} of the file); "
               "another labeller has the rest.")
        rng = f"[{lo}:{hi}]"
    return (
        f"You label test data blind. {blind.as_posix()} holds {what}, each with an id.{ids} Read that file only: do "
        f"not open any other file in {OUT.as_posix()}.\n"
        "For each one, answer what its words say, nothing inferred: a field the words do not settle gets its "
        "'none'/'not_stated'/null answer. Fields and allowed values:\n" + fields + "\n"
        + ("Condition grades: " + RUBRIC + ".\nsignals: list every one the words state (odour; microbial_growth = "
           "visible mould or growth; delamination; seams = seams separating or lifting; wet_now = wet or damp now; "
           "wet_long = has stayed wet more than about two days; matching = a match cannot be made, or the work goes "
           "to a corner or break so it matches; colour_change = a different colour, or dark to light; smoke_or_soot; "
           "bleed_through; continuity = painted on so the finish is continuous with a repaired surface; "
           "calls_for_replacement = the writer recommends replacing; already_removed = the item had been removed "
           "before). subjects: one entry per thing the words describe or count (count = the number stated, else "
           "null).\n" if side == "R" else
           "item: what the line works on (drywall_walls / drywall_ceiling when the line says which, else "
           "drywall_unspecified; walls / ceiling for paint and sealer lines). work: remove_and_replace = R&R or "
           "remove and replace or replace; install_new = install only; remove_only = remove, tear out or strip "
           "only; tear_out_mitigation = tear-out of wet material during drying; detach_and_reset = D&R, detach and "
           "reset, remove and reset, pull and reset; seal_and_paint = sealer or primer and finish coats in one line. "
           "finish_coats: count only finish coats ('seal/prime then paint (2 coats)' = 2).\n")
        + f"Write one JSON object per line ({{\"id\": ..., <fields>}}) to {path.as_posix()} (JSON Lines). You may "
        "append in parts with the Bash tool. When done, check every id is answered exactly once: run `python -c "
        f"\"import json; ids=[json.loads(l)['id'] for l in open(r'{path}') if l.strip()]; "
        f"b=[x['id'] for x in json.load(open(r'{blind}'))]{rng}; print(len(ids), len(set(ids)), sorted(set(b)-set(ids))[:9])\"`"
        " and fix any gap. Return only that line's output.")


def blind(side: str, rnd: str = "") -> None:
    """The writer's phrases shuffled, with ids only (the slot names go to a key file the labeller never opens). A
    later round's phrases (`rnd`) get their own files and ids (ER20000 ...); a phrase an earlier round has is left out."""
    r = f"_{rnd}" if rnd else ""
    d = json.loads((OUT / f"writer_{side}{r}.json").read_text(encoding="utf-8"))
    before = {_norm(x["text"]) for f in OUT.glob(f"blind_{side}*.json") if f.name != f"blind_{side}{r}.json"
              for x in json.loads(f.read_text(encoding="utf-8"))}
    rows = [(k, t.strip()) for k, vs in d.items() for t in dict.fromkeys(vs) if t.strip() and _norm(t) not in before]
    random.Random(f"{SEED}-{side}{r}").shuffle(rows)
    ids = [f"{side}{rnd.upper()}{i:04d}" for i in range(len(rows))]
    (OUT / f"blind_{side}{r}.json").write_text(json.dumps([{"id": i, "text": t} for i, (_, t) in zip(ids, rows)],
                                                          indent=0), encoding="utf-8")
    (OUT / "keys").mkdir(exist_ok=True)
    (OUT / "keys" / f"key_{side}{r}.json").write_text(json.dumps({i: k for i, (k, _) in zip(ids, rows)}, indent=0),
                                                      encoding="utf-8")
    print(f"{len(rows)} phrases -> {OUT / f'blind_{side}{r}.json'}")


def _norm(text: str) -> str:
    return " ".join(text.lower().split())


def agrees(slot: str, lab: dict) -> str | None:
    """Why a labelled phrase does not mean what its slot says, or None when it does."""
    if slot.startswith("water_"):
        want = W[slot[6:]][1]
        got = lab.get("water_category")
        got = int(got) if got not in (None, "", "null") else None
        if got != want:
            return f"water category {got}, slot {want}"
        bad = [s for s in lab.get("subjects") or [] if s.get("condition") not in ("none", "not_stated", None)]
        return "names damage" if bad else None
    if slot in E:
        x = E[slot][1]
        item = lab.get("item")
        if x["item"].endswith("*") and not str(item).startswith(x["item"][:-1]) or (
                not x["item"].endswith("*") and item != x["item"]):
            return f"item {item}"
        if lab.get("work") != x["work"]:
            return f"work {lab.get('work')}"
        if "coats" in x and (lab.get("finish_coats") or 0) != x["coats"]:
            return f"coats {lab.get('finish_coats')}"
        if "kind" in x and (lab.get("fixture_kind") or "none") != x["kind"]:
            return f"kind {lab.get('fixture_kind')}"
        return None
    want, sigs = R[slot][1], R[slot][2]
    got_sigs = set(lab.get("signals") or [])
    if got_sigs != sigs:
        return f"signals {sorted(got_sigs)}"
    if lab.get("water_category") not in (None, "", "null"):
        return "states a water category"
    subj = {s.get("subject"): s for s in lab.get("subjects") or []}
    for k, v in want.items():
        s = subj.get(k)
        if s is None:
            return f"no {k}"
        if isinstance(v, int) and s.get("count") != v:
            return f"{k} count {s.get('count')}"
        if v == "3-6" and not (isinstance(s.get("count"), int) and 3 <= s["count"] <= 6):
            return f"{k} count {s.get('count')}"
        if isinstance(v, str) and v != "3-6" and s.get("condition") != v:
            return f"{k} {s.get('condition')}"
        if slot == "count_vanity_1" and s.get("fixture_kind") != "vanity":
            return "not a vanity light"
        if slot in ("count_light_1", "count_light_2") and (s.get("fixture_kind") or "none") != "none":
            return f"names a {s.get('fixture_kind')}"
    for k, s in subj.items():  # nothing else damaged or counted (a signal-only slot may name the surface it is on)
        if (want or slot == "filler") and k not in want and (s.get("condition") not in ("none", "not_stated", None) or s.get("count")):
            return f"also {k} {s.get('condition')} {s.get('count')}"
    return None


def split_of(text: str) -> str:
    return "held" if int(hashlib.sha256(_norm(text).encode()).hexdigest()[:8], 16) % 2 else "dev"


# held-out phrases the tuner saw while tuning the readers on dev (printed while debugging the coats reader, 3 Dec; then
# every round's phrases with a sealer and a coat count, printed while checking the coats convention, 3 Dec): never used
# as held-out phrases; a later round of phrases, written and labelled the same way, replaces them (r2, then r3)
SEEN = OUT / "keys" / "seen_held.json"
_PAINT_SLOTS = ["paint_walls_3", "seal_walls", "seal_paint_walls_2", "seal_paint_walls_3"]
ROUNDS = {"r2": {"side": "E", "only": _PAINT_SLOTS, "variants": 16},
          "r3": {"side": "E", "only": _PAINT_SLOTS, "variants": 16}}


def bank() -> dict:
    """Join the writer's phrases with the blind labels: {slot: {"dev": [...], "held": [...]}} of agreeing phrases,
    every round's (key_E.json, key_E_r2.json, ...). A held-out phrase the tuner saw (SEEN) is left out."""
    out: dict = {"made": time.strftime("%Y-%m-%d %H:%M:%S %z"), "slots": {}, "dropped": [], "unlabelled": 0,
                 "seen_left_out": 0}
    seen = {_norm(t) for t in json.loads(SEEN.read_text(encoding="utf-8"))} if SEEN.exists() else set()
    for side in ("E", "R"):
        key = {i: k for f in sorted((OUT / "keys").glob(f"key_{side}*.json"))
               for i, k in json.loads(f.read_text(encoding="utf-8")).items()}
        text = {x["id"]: x["text"] for f in sorted(OUT.glob(f"blind_{side}*.json"))
                for x in json.loads(f.read_text(encoding="utf-8"))}
        labs = {}
        for f in sorted(OUT.glob(f"labels_{side}*.jsonl")):  # one file per labeller
            for ln in f.read_text(encoding="utf-8").splitlines():
                if ln.strip():
                    x = json.loads(ln)
                    labs[x["id"]] = x
        for i, slot in key.items():
            if i not in labs:
                out["unlabelled"] += 1
                continue
            why = agrees(slot, labs[i])
            if why:
                out["dropped"].append({"slot": slot, "text": text[i], "why": why})
                continue
            if split_of(text[i]) == "held" and _norm(text[i]) in seen:
                out["seen_left_out"] += 1
                continue
            out["slots"].setdefault(slot, {"dev": [], "held": []})[split_of(text[i])].append(text[i])
    short = {k: (len(v["dev"]), len(v["held"])) for k, v in out["slots"].items() if min(len(v["dev"]), len(v["held"])) < 2}
    missing = [k for k in [*E, *R, *(f"water_{k}" for k in W)] if k not in out["slots"]]
    (OUT / "text_bank.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    kept = sum(len(v["dev"]) + len(v["held"]) for v in out["slots"].values())
    print(f"kept {kept}, dropped {len(out['dropped'])}, unlabelled {out['unlabelled']}; slots under 2 per split: "
          f"{short}; missing: {missing}")
    for why, n in Counter(d["slot"] for d in out["dropped"]).most_common(12):
        print(f"   dropped from {why}: {n}")
    return out


# ---------------------------------------------------------------- the cells
CARPET_ROOMS = ["Bedroom 2", "Bedroom 3", "Master Bedroom", "Guest Bedroom", "Living Room", "Family Room", "Den",
                "Office", "Basement"]
DRY_ROOMS = ["Kitchen", "Hall Bath", "Master Bath", "Laundry Room", "Hallway", "Dining Room"]
BATHS = ["Hall Bath", "Master Bath", "Powder Room", "Bathroom 2"]
UTILITY = ["Utility Room", "Laundry Room", "Basement", "Garage"]
ANY_ROOM = CARPET_ROOMS + DRY_ROOMS


MATERIAL = [("vinyl", re.compile(r"\bvinyl|\blv[pt]\b|\bresilient|\blinoleum", re.I)),
            ("laminate", re.compile(r"\blaminate", re.I)),
            ("wood", re.compile(r"\b(?:hard)?wood|\boak\b|\bmaple\b|\bengineered\b", re.I)),
            ("tile", re.compile(r"\btiles?\b|\bceramic|\bporcelain", re.I))]


def material(text: str) -> str | None:
    return next((k for k, rx in MATERIAL if rx.search(text)), None)


class Maker:
    """Builds one split's cells from that split's phrases only."""

    def __init__(self, split: str, bank_: dict):
        self.split, self.slots = split, bank_["slots"]
        self.rng = random.Random(f"{SEED}-{split}")

    def p(self, slot: str) -> str:
        return self.rng.choice(self.slots[slot][self.split])

    def p_like(self, slot: str, like: str) -> str:
        """A phrase of the slot naming the floor material `like` names, or none ("the hard floor"): an estimate's
        vinyl floor is never described as the report's laminate."""
        want = material(like)
        xs = [t for t in self.slots[slot][self.split] if material(t) in (None, want)]
        return self.rng.choice(xs or self.slots[slot][self.split])

    def room(self, names: list[str]) -> str:
        return self.rng.choice(names)

    def n(self, a: int, b: int) -> int:
        return self.rng.randint(a, b)

    def filler(self, said: list[str]) -> list[str]:
        if self.rng.random() < 0.35:
            said = [*said, self.p("filler")]
            self.rng.shuffle(said)
        return said


def _l(desc: str, qty, unit: str, price: str) -> dict:
    return {"desc": desc, "qty": str(qty), "unit": unit, "total": str((D(str(qty)) * D(price)).quantize(D("0.01")))}


def _sizes(walls: int, ceiling: int, floor: int) -> str:
    return f"{walls}.00 SF Walls  {ceiling}.00 SF Ceiling  {floor}.00 SF Floor"


SURF = {"carpet": ("carpet_rr", "carpet_light", "carpet_localised", "carpet_none", "carpet_moderate", "carpet_heavy"),
        "wall": ("drywall_walls_rr", "wall_light", "wall_localised", "wall_none", "wall_moderate", "wall_heavy"),
        "ceiling": ("drywall_ceiling_rr", "ceiling_light", "ceiling_localised", "ceiling_none", "ceiling_moderate",
                    "ceiling_heavy"),
        "hard_floor": ("hardfloor_rr", "hardfloor_light", "hardfloor_light", None, None, "hardfloor_heavy")}


def _d1(m: Maker, kind: str) -> dict:
    """D1 ROOM.scope: a replacement of a floor covering, walls or a ceiling against the report's words."""
    surf = ("carpet" if kind in ("cat2_nopad", "damp_cat1", "cat2_pad", "cat2_biocide", "delam", "wet_long", "seam",
                                 "match", "report_replace", "separate_clean", "pad_only")
            else m.rng.choice(["carpet", "carpet", "wall", "ceiling", "hard_floor"]))
    if kind in ("none", "moderate") and surf == "hard_floor":
        surf = "carpet"
    rr, light, local, none, moderate, heavy = SURF[surf]
    room = m.room(CARPET_ROOMS if surf in ("carpet", "wall", "ceiling") else DRY_ROOMS)
    qty = m.n(90, 260)
    if surf == "carpet" and m.rng.random() < 0.4:
        rr = "carpet_install"
    lines = [_l(m.p(rr), qty, "SF", "4.85")]
    said, water = [], m.p("water_none") if m.rng.random() < 0.6 else None
    say = {"light": light, "localised": local, "none": none, "moderate": moderate, "heavy": heavy}
    if kind in say:
        said = [m.p_like(say[kind], lines[0]["desc"]) if surf == "hard_floor" else m.p(say[kind])]
    elif kind == "cat2_nopad":
        said, water = [m.p(light)], m.p("water_cat2")
    elif kind == "damp_cat1":
        said, water = [m.p("carpet_damp_light")], m.p("water_cat1")
    elif kind == "cat3":
        said, water = [m.p(m.rng.choice([light, local]))], m.p("water_cat3")
    elif kind == "cat2_pad":
        said, water = [m.p(light)], m.p("water_cat2")
        lines.append(_l(m.p("carpet_pad_rr"), qty, "SF", "0.95"))
    elif kind == "cat2_biocide":
        said, water = [m.p(light)], m.p("water_cat2")
        lines.append(_l(m.p("antimicrobial"), qty, "SF", "0.35"))
    elif kind == "odour":
        said = [m.p(m.rng.choice([light, local])), m.p("odour")]
    elif kind == "microbial":
        said = [m.p(m.rng.choice([light, local])), m.p("microbial")]
    elif kind in ("delam", "wet_long", "seam", "match", "report_replace"):
        said = [m.p({"delam": "carpet_delam", "wet_long": "carpet_wet_long", "seam": "carpet_seam",
                     "match": "carpet_match", "report_replace": "carpet_replace_call"}[kind])]
    elif kind == "separate_clean":
        said = [m.p(light)]
        lines.append(_l(m.p("carpet_clean"), qty // 2, "SF", "0.55"))
    elif kind == "pad_only":
        lines = [_l(m.p("carpet_pad_rr"), qty, "SF", "0.95")]
        said = [m.p(light)]
    elif kind == "repair_only":
        lines = [_l(m.p("drywall_repair"), m.n(1, 3), "EA", "210.00")]
        said = [m.p(m.rng.choice(["wall_light", "wall_localised", "ceiling_light"]))]
    elif kind == "silent":
        said = [m.p("filler")]
    return {"rooms": [{"name": room, "lines": lines, "said": m.filler(said) if kind != "silent" else said}],
            "water": water, "item": surf}


def _d2(m: Maker, kind: str) -> dict:
    """D2 ROOM.count: the estimate's EA of an item against the count the report states for that room."""
    item = {"light": "light", "fan": "fan", "toilet": "toilet", "wh": "water_heater"}
    what, est, rep = {
        "light_2v1": ("light", ("light_rr", 2), "count_light_1"), "fan_2v1": ("fan", ("fan_rr", 2), "count_fan_1"),
        "toilet_2v1": ("toilet", ("toilet_rr", 2), "count_toilet_1"),
        "light_3v2": ("light", ("light_rr", 3), "count_light_2"),
        "light_1v1": ("light", ("light_rr", 1), "count_light_1"), "light_2v2": ("light", ("light_rr", 2), "count_light_2"),
        "fan_1v1": ("fan", ("fan_rr", 1), "count_fan_1"), "toilet_1v1": ("toilet", ("toilet_rr", 1), "count_toilet_1"),
        "wh_1v1": ("wh", ("wh_rr", 1), "count_wh_1"), "light_1v2": ("light", ("light_rr", 1), "count_light_2"),
        "fan_1v2": ("fan", ("fan_rr", 1), "count_fan_2"),
        "recessed": ("light", ("recessed_rr", None), "count_recessed"),
        "removed": ("light", ("light_rr", 2), "light_removed"),
        "types": ("light", ("vanity_rr", 2), None), "silent": ("light", ("light_rr", 2), "filler"),
        "rr_dr_once": ("light", ("light_rr", 1), "count_light_1"),
        "other_room": ("light", ("light_rr", 2), "count_light_1"),
    }[kind]
    room = m.room(BATHS if what == "toilet" else UTILITY if what == "wh" else CARPET_ROOMS if what == "fan" else ANY_ROOM)
    if kind == "types":
        room = m.room(BATHS)
    slot, qty = est
    qty = qty if qty is not None else m.n(5, 8)  # recessed: more than the report states
    lines = [_l(m.p(slot), qty, "EA", "145.00")]
    if kind == "rr_dr_once":
        lines.append(_l(m.p("light_dr"), 1, "EA", "48.00"))
    said = [m.p(rep)] if rep else [m.p("count_vanity_1")]
    if kind == "types":  # a pendant or a ceiling light in the estimate against one vanity light in the report
        lines = [_l(m.p(m.rng.choice(["pendant_rr", "light_rr"])), 2, "EA", "145.00")]
    rooms = [{"name": room, "lines": lines, "said": m.filler(said)}]
    if kind == "other_room":  # the count is stated for another room only
        other = m.room([r for r in ANY_ROOM if r != room])
        rooms = [{"name": room, "lines": lines, "said": [m.p("filler")]},
                 {"name": other, "lines": [_l(m.p("paint_walls_2"), m.n(250, 400), "SF", "1.10")], "said": said}]
    return {"rooms": rooms, "water": m.p("water_none") if m.rng.random() < 0.5 else None, "item": item[what]}


def _d3(m: Maker, kind: str) -> dict:
    """D3 ROOM.overlap: two lines of one room doing the same work twice."""
    room = m.room(ANY_ROOM)
    said = [m.p("filler")] if m.rng.random() < 0.5 else []
    sizes = None
    q = m.n(100, 240)
    pick = m.rng.choice
    if kind == "rr_dr":
        it = pick(["light", "fan", "toilet"])
        room = m.room(BATHS) if it == "toilet" else room
        lines = [_l(m.p(f"{it}_rr"), 1, "EA", "160.00"), _l(m.p(f"{it}_dr"), 1, "EA", "55.00")]
    elif kind == "remove_rr":
        room = m.room(CARPET_ROOMS)
        lines = [_l(m.p("carpet_remove"), q, "SF", "0.45"), _l(m.p("carpet_rr"), q, "SF", "4.85")]
    elif kind == "clean_rr":
        it = pick(["light", "carpet", "carpet"])
        if it == "carpet":
            room = m.room(CARPET_ROOMS)
            lines = [_l(m.p("carpet_clean"), q, "SF", "0.55"), _l(m.p("carpet_rr"), q, "SF", "4.85")]
        else:
            lines = [_l(m.p("light_clean"), 1, "EA", "25.00"), _l(m.p("light_rr"), 1, "EA", "160.00")]
    elif kind == "parent_part":
        a, b = pick([("wh_dr", "wh_supply_dr"), ("sink_dr", "ptrap_dr"), ("door_dr", "door_hw_dr")])
        room = m.room(UTILITY) if a == "wh_dr" else m.room(BATHS + ["Kitchen"]) if a == "sink_dr" else room
        lines = [_l(m.p(a), 1, "EA", "120.00"), _l(m.p(b), 1, "EA", "40.00")]
    elif kind == "removal_over_floor":
        room = m.room(CARPET_ROOMS)
        floor = m.n(90, 160)
        sizes = _sizes(floor * 3, floor, floor)
        lines = [_l(m.p("carpet_remove"), floor * 2, "SF", "0.45"), _l(m.p("carpet_install"), floor, "SF", "4.85")]
    elif kind == "wallpaper_over_wall":
        walls = m.n(280, 420)
        sizes = _sizes(walls, walls // 3, walls // 3)
        lines = [_l(m.p("drywall_walls_rr"), walls, "SF", "3.40"), _l(m.p("wallpaper_remove"), walls, "SF", "0.90")]
    elif kind == "remove_install":
        room = m.room(CARPET_ROOMS)
        lines = [_l(m.p("carpet_remove"), q, "SF", "0.45"), _l(m.p("carpet_install"), q, "SF", "4.85")]
    elif kind == "seal_paint2":
        lines = [_l(m.p("seal_walls"), q * 3, "SF", "0.60"), _l(m.p("paint_walls_2"), q * 3, "SF", "1.10")]
    elif kind == "mask_paint":
        lines = [_l(m.p("mask"), q, "SF", "0.25"), _l(m.p("paint_walls_2"), q * 3, "SF", "1.10")]
    elif kind == "toilet_floor":
        room = m.room(BATHS)
        lines = [_l(m.p("toilet_dr"), 1, "EA", "220.00"), _l(m.p("hardfloor_rr"), m.n(40, 70), "SF", "6.10")]
    elif kind == "tearout_replace":  # mitigation tear-out, then the repair replaces a different area
        h = m.n(64, 160)
        lines = [_l(m.p("drywall_tearout"), h, "SF", "1.10"), _l(m.p("drywall_walls_rr"), h + m.n(32, 96), "SF", "3.40")]
    elif kind == "tearout_rr_same":  # plan: "unless the same quantity is demolished twice"
        h = m.n(64, 160)
        lines = [_l(m.p("drywall_tearout"), h, "SF", "1.10"), _l(m.p("drywall_walls_rr"), h, "SF", "3.40")]
    elif kind == "clean_dr":
        it = pick(["light", "fan", "toilet"])
        room = m.room(BATHS) if it == "toilet" else room
        lines = [_l(m.p(f"{it}_clean"), 1, "EA", "25.00"), _l(m.p(f"{it}_dr"), 1, "EA", "55.00")]
    elif kind == "removal_within_floor":
        room = m.room(CARPET_ROOMS)
        floor = m.n(120, 200)
        sizes = _sizes(floor * 3, floor, floor)
        lines = [_l(m.p("carpet_remove"), floor - m.n(5, 30), "SF", "0.45")]
    elif kind == "two_rooms":
        it = pick(["light", "fan"])
        other = m.room([r for r in ANY_ROOM if r != room])
        return {"rooms": [{"name": room, "lines": [_l(m.p(f"{it}_rr"), 1, "EA", "160.00")], "said": said},
                          {"name": other, "lines": [_l(m.p(f"{it}_dr"), 1, "EA", "55.00")], "said": []}],
                "water": None, "item": it}
    elif kind == "rr_alone":
        lines = [_l(m.p(pick(["light_rr", "fan_rr"])), 1, "EA", "160.00")]
    elif kind == "dr_alone":
        lines = [_l(m.p(pick(["light_dr", "fan_dr"])), 1, "EA", "55.00")]
    else:
        raise KeyError(kind)
    m.rng.shuffle(lines)
    return {"rooms": [{"name": room, "lines": lines, "said": said, "sizes": sizes}], "water": None, "item": None}


def _d4(m: Maker, kind: str) -> dict:
    """D4 ROOM.paint: finish coats and painted area against the report's words and the room's size."""
    room = m.room(ANY_ROOM)
    walls = m.n(300, 460)
    sizes = _sizes(walls, walls // 3, walls // 3)
    light = m.p(m.rng.choice(["wall_light", "wall_light", "wall_localised"]))
    surf_lines = {"three": "paint_walls_3", "seal_three": "seal_paint_walls_3", "ceiling_three": "paint_ceiling_3"}
    if kind in surf_lines:
        q = walls // 3 if kind == "ceiling_three" else walls
        lines = [_l(m.p(surf_lines[kind]), q, "SF", "1.45")]
        said = [m.p(m.rng.choice(["ceiling_light", "ceiling_localised"]))] if kind == "ceiling_three" else [light]
        if kind == "seal_three" and m.rng.random() < 0.5:
            lines = [_l(m.p("seal_walls"), walls, "SF", "0.60"), _l(m.p("paint_walls_3"), walls, "SF", "1.45")]
    elif kind == "over_area":
        lines = [_l(m.p(m.rng.choice(["paint_walls_2", "seal_paint_walls_2"])), walls * 2 + m.n(40, 120), "SF", "1.10")]
        said = [m.p(m.rng.choice(["wall_light", "wall_moderate", "filler"]))]
    elif kind == "within_area":
        lines = [_l(m.p(m.rng.choice(["paint_walls_2", "seal_paint_walls_2"])), walls - m.n(5, 40), "SF", "1.10")]
        said = [m.p(m.rng.choice(["wall_light", "wall_moderate", "filler"]))]
    elif kind in ("seal_two", "two"):
        lines = ([_l(m.p("seal_paint_walls_2"), walls, "SF", "1.10")] if kind == "seal_two" and m.rng.random() < 0.5
                 else [_l(m.p("seal_walls"), walls, "SF", "0.60"), _l(m.p("paint_walls_2"), walls, "SF", "1.10")]
                 if kind == "seal_two" else [_l(m.p("paint_walls_2"), walls, "SF", "1.10")])
        said = [light]
    else:  # three coats on the walls with a reason for them, or without the report's words
        lines = [_l(m.p(m.rng.choice(["paint_walls_3", "seal_paint_walls_3"])), walls, "SF", "1.45")]
        said = {"colour": [light, m.p("colour_change")], "smoke": [light, m.p("smoke")], "bleed": [light, m.p("bleed")],
                "match": [light, m.p("paint_match")], "heavy": [m.p(m.rng.choice(["wall_moderate", "wall_heavy"]))],
                "silent": [m.p("filler")], "odour": [light, m.p("odour")],
                "new_drywall": [light], "continuity": [light, m.p(m.rng.choice(["ceiling_moderate", "ceiling_heavy"])),
                                                       m.p("continuity")]}[kind]
        if kind == "new_drywall":
            lines.append(_l(m.p("drywall_walls_rr"), m.n(32, 96), "SF", "3.40"))
        if kind == "continuity":
            lines.append(_l(m.p("drywall_ceiling_rr"), walls // 3, "SF", "3.60"))
    m.rng.shuffle(lines)
    return {"rooms": [{"name": room, "lines": lines, "said": m.filler(said) if kind != "silent" else said,
                       "sizes": sizes}], "water": None, "item": "ceiling" if kind == "ceiling_three" else "wall"}


# (check, kind, planted truth, cells per split). D1, D3 and D4 make the plan's 300 cells (88 to flag, 212 look-alikes);
# the 63 D2 cells are added because D2 has a word path too (its photo path has the photo sets).
RECIPES = [
    ("ROOM.scope", "light", True, 14), ("ROOM.scope", "localised", True, 6), ("ROOM.scope", "none", True, 6),
    ("ROOM.scope", "cat2_nopad", True, 3), ("ROOM.scope", "damp_cat1", True, 3),
    ("ROOM.scope", "cat3", False, 7), ("ROOM.scope", "cat2_pad", False, 5), ("ROOM.scope", "cat2_biocide", False, 5),
    ("ROOM.scope", "odour", False, 6), ("ROOM.scope", "microbial", False, 5), ("ROOM.scope", "delam", False, 4),
    ("ROOM.scope", "wet_long", False, 5), ("ROOM.scope", "seam", False, 4), ("ROOM.scope", "match", False, 4),
    ("ROOM.scope", "report_replace", False, 5), ("ROOM.scope", "separate_clean", False, 5),
    ("ROOM.scope", "moderate", False, 6), ("ROOM.scope", "heavy", False, 5), ("ROOM.scope", "pad_only", False, 4),
    ("ROOM.scope", "repair_only", False, 4), ("ROOM.scope", "silent", False, 4),
    ("ROOM.count", "light_2v1", True, 8), ("ROOM.count", "fan_2v1", True, 4), ("ROOM.count", "toilet_2v1", True, 4),
    ("ROOM.count", "light_3v2", True, 4),
    ("ROOM.count", "light_1v1", False, 5), ("ROOM.count", "light_2v2", False, 3), ("ROOM.count", "fan_1v1", False, 3),
    ("ROOM.count", "toilet_1v1", False, 3), ("ROOM.count", "wh_1v1", False, 3), ("ROOM.count", "light_1v2", False, 2),
    ("ROOM.count", "fan_1v2", False, 1), ("ROOM.count", "recessed", False, 5), ("ROOM.count", "removed", False, 4),
    ("ROOM.count", "types", False, 4), ("ROOM.count", "silent", False, 4), ("ROOM.count", "rr_dr_once", False, 3),
    ("ROOM.count", "other_room", False, 3),
    ("ROOM.overlap", "rr_dr", True, 8), ("ROOM.overlap", "remove_rr", True, 3), ("ROOM.overlap", "clean_rr", True, 5),
    ("ROOM.overlap", "parent_part", True, 7), ("ROOM.overlap", "removal_over_floor", True, 2),
    ("ROOM.overlap", "wallpaper_over_wall", True, 2), ("ROOM.overlap", "tearout_rr_same", True, 2),
    ("ROOM.overlap", "remove_install", False, 8), ("ROOM.overlap", "seal_paint2", False, 7),
    ("ROOM.overlap", "mask_paint", False, 6), ("ROOM.overlap", "toilet_floor", False, 7),
    ("ROOM.overlap", "tearout_replace", False, 6), ("ROOM.overlap", "clean_dr", False, 7),
    ("ROOM.overlap", "removal_within_floor", False, 5), ("ROOM.overlap", "two_rooms", False, 8),
    ("ROOM.overlap", "rr_alone", False, 6), ("ROOM.overlap", "dr_alone", False, 6),
    ("ROOM.paint", "three", True, 12), ("ROOM.paint", "seal_three", True, 5), ("ROOM.paint", "ceiling_three", True, 4),
    ("ROOM.paint", "over_area", True, 6),
    ("ROOM.paint", "seal_two", False, 8), ("ROOM.paint", "two", False, 8), ("ROOM.paint", "colour", False, 6),
    ("ROOM.paint", "new_drywall", False, 6), ("ROOM.paint", "continuity", False, 5), ("ROOM.paint", "match", False, 5),
    ("ROOM.paint", "smoke", False, 4), ("ROOM.paint", "bleed", False, 4), ("ROOM.paint", "odour", False, 2),
    ("ROOM.paint", "heavy", False, 8), ("ROOM.paint", "within_area", False, 6), ("ROOM.paint", "silent", False, 6),
]
BUILD = {"ROOM.scope": _d1, "ROOM.count": _d2, "ROOM.overlap": _d3, "ROOM.paint": _d4}


def cells(split: str, bank_: dict | None = None) -> list[dict]:
    bank_ = bank_ or json.loads((OUT / "text_bank.json").read_text(encoding="utf-8"))
    m = Maker(split, bank_)
    out = []
    for check, kind, truth, n in RECIPES:
        for j in range(n):
            c = BUILD[check](m, kind)
            out.append({"id": f"{split}-{check[5:]}-{kind}-{j}", "split": split, "check": check, "kind": kind,
                        "truth": truth, **c})
    return out


def run(cell: dict) -> dict:
    """The room checks over one cell, through the same readers as a claim: what each check raised in the target room."""
    from app.services.rooms import adj_side, align, checks, est_side, ledger

    lines, said, row = [], [], 0
    for rm in cell["rooms"]:
        for ln in rm["lines"]:
            row += 1
            lines.append({"output_id": f"OUT-{row}", "document_id": "DOC-E", "row": row, "code": str(row),
                          "description": ln["desc"], "room": rm["name"], "qty": D(ln["qty"]), "unit": ln["unit"],
                          "total": D(ln["total"]), "acv": D(ln["total"]),
                          "refs": [{"document_id": "DOC-E", "page": 1, "lines": []}], "excluded": False})
        for t in rm["said"]:
            said.append({"kind": "sentence", "text": t, "room": align.name_of(rm["name"]), "room_text": rm["name"],
                         "document_id": "DOC-R", "page": 1, "lines": [], "bbox": None, "output_id": None,
                         "photo": None, "figure_id": None, "measured": None})
    cats = [c for c, _ in adj_side.categories_in(cell.get("water") or "")]
    e = est_side.read({"lines": lines}, None)
    a = {"statements": adj_side.finish(said), "water": {"category": max(cats) if cats else None}, "photos": []}
    led = ledger.build_from(e, a)
    led["report_documents"] = ["DOC-R"]
    sizes = {align.name_of(rm["name"]).id: est_side.sizes_in(rm["sizes"]) for rm in cell["rooms"] if rm.get("sizes")}
    for r in led["rooms"]:
        r["sizes"] = sizes.get(r["id"], r["sizes"])
    res = checks.evaluate(led, claim_id="CLM-EVAL", labels={"DOC-R": "The adjuster report"})
    target = align.name_of(cell["rooms"][0]["name"]).id
    raised = sorted({f["code"] for f in res["findings"] if f["room"] == target})
    by = sorted({c["code"] for card in res["rooms"] if card["id"] == target for x in card["cells"]
                 for c in x["checks"] if c.get("by") and c["verdict"] != "consistent"})
    return {"raised": raised, "by_other_rule": by,
            "titles": [f["title"] for f in res["findings"] if f["room"] == target],
            "elsewhere": sorted({f["code"] for f in res["findings"] if f["room"] != target})}


def wilson_low(k: int, n: int, z: float = 1.96) -> float | None:
    if not n:
        return None
    p = k / n
    return (p + z * z / (2 * n) - z * ((p * (1 - p) + z * z / (4 * n)) / n) ** 0.5) / (1 + z * z / n)


def score(split: str) -> dict:
    """Run every cell of a split and score each check: a flag is the check's own finding in the target room (the gate
    is plan part 7's). D3 never flags a pair a live rule raises (EST.X01, EST.duplicate): those are that rule's, and
    are counted beside the check (found with the live rules; look-alikes the live rules raise)."""
    from app.eval import prereg_rooms

    if split == "held":
        prereg_rooms.guard("rooms_text")
    cs = cells(split)
    rows, per = [], defaultdict(Counter)
    kinds = defaultdict(Counter)
    for c in cs:
        r = run(c)
        flagged = c["check"] in r["raised"]
        live = not flagged and c["check"] == "ROOM.overlap" and "ROOM.overlap" in r["by_other_rule"]
        rows.append({**{k: c[k] for k in ("id", "check", "kind", "truth")}, "flagged": flagged, "live_rule": live, **r,
                     "cell": {"rooms": c["rooms"], "water": c["water"]}})
        cell = ("tp" if flagged and c["truth"] else "fp" if flagged else "fn" if c["truth"] else "tn")
        per[c["check"]][cell] += 1
        per[c["check"]]["live_" + ("tp" if c["truth"] else "fp")] += live
        kinds[(c["check"], c["kind"], c["truth"])][cell] += 1
        kinds[(c["check"], c["kind"], c["truth"])]["live"] += live
        stray = [x for x in r["raised"] if x != c["check"]]
        per[c["check"]]["stray"] += bool(stray)
    bars = prereg_rooms.BARS
    table = {}
    for check in CHECKS:
        x = per[check]
        flags = x["tp"] + x["fp"]
        prec = x["tp"] / flags if flags else None
        low = wilson_low(x["tp"], flags)
        quiet = x["tn"] + x["fp"]
        table[check] = {"cells": sum(x[k] for k in ("tp", "fp", "fn", "tn")), "planted": x["tp"] + x["fn"],
                        "flags": flags, "right": x["tp"], "precision": prec, "wilson_low": low,
                        "found": x["tp"] / (x["tp"] + x["fn"]) if x["tp"] + x["fn"] else None,
                        "found_with_live_rules": ((x["tp"] + x["live_tp"]) / (x["tp"] + x["fn"])
                                                  if x["tp"] + x["fn"] else None),
                        "look_alikes_live_rules_raise": x["live_fp"],
                        "look_alikes_flagged": x["fp"] / quiet if quiet else None, "stray": x["stray"],
                        "gate": bool(prec is not None and prec >= bars["precision"] and low >= bars["wilson_low"])}
    out = {"split": split, "scored_at": time.strftime("%Y-%m-%d %H:%M:%S %z"), "table": table,
           "kinds": [{"check": k[0], "kind": k[1], "truth": k[2], **v} for k, v in sorted(kinds.items())],
           "rows": rows}
    (OUT / f"text_score_{split}.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    if split == "held":
        prereg_rooms.mark_scored("rooms_text")
    return out


def show(out: dict) -> None:
    print(f"split {out['split']}  ({out['scored_at']})")
    print(f"{'check':14s} {'cells':>5} {'planted':>7} {'flags':>5} {'right':>5} {'precision':>9} {'wilson':>6} "
          f"{'found':>6} {'look-alikes flagged':>20} {'gate':>5}")
    def f(v):
        return "-" if v is None else f"{v:.2f}"

    for k, t in out["table"].items():
        print(f"{k:14s} {t['cells']:5d} {t['planted']:7d} {t['flags']:5d} {t['right']:5d} {f(t['precision']):>9} "
              f"{f(t['wilson_low']):>6} {f(t['found']):>6} {f(t['look_alikes_flagged']):>20} "
              f"{'pass' if t['gate'] else 'FAIL':>5}"
              + (f"   (with the live rules: found {f(t['found_with_live_rules'])}; they raise "
                 f"{t['look_alikes_live_rules_raise']} look-alikes)" if t.get("look_alikes_live_rules_raise") or
                 (t.get("found_with_live_rules") or 0) > (t.get("found") or 0) else ""))
    wrong = [k for k in out["kinds"] if (k["truth"] and k.get("fn")) or (not k["truth"] and k.get("fp"))]
    for k in wrong:
        print(f"   {k['check']:13s} {k['kind']:22s} planted {'flag ' if k['truth'] else 'quiet'}: "
              f"{k.get('tp', 0) + k.get('fp', 0)} flagged of {sum(k.get(x, 0) for x in ('tp', 'fp', 'fn', 'tn'))}"
              + (f" ({k['live']} raised by a live rule)" if k.get("live") else ""))


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["slots", "prompt", "blind", "bank", "cells", "score"])
    ap.add_argument("--side", choices=["E", "R"], default="E")
    ap.add_argument("--role", choices=["writer", "labeller"], default="writer")
    ap.add_argument("--split", choices=["dev", "held"], default="dev")
    ap.add_argument("--part", help="k/n: this labeller's share of the ids")
    ap.add_argument("--rnd", choices=list(ROUNDS), help="a later round of phrases (ROUNDS)")
    a = ap.parse_args(argv)
    getattr(sys.stdout, "reconfigure", lambda **_: None)(encoding="utf-8")
    OUT.mkdir(parents=True, exist_ok=True)
    rd = ROUNDS.get(a.rnd or "", {})
    if a.what == "slots":
        print(json.dumps(slots(a.side), indent=1))
    elif a.what == "prompt":
        print(prompt(a.role, rd.get("side", a.side), a.part, a.rnd or "", rd.get("only"), rd.get("variants", VARIANTS)))
    elif a.what == "blind":
        blind(rd.get("side", a.side), a.rnd or "")
    elif a.what == "bank":
        bank()
    elif a.what == "cells":
        cs = cells(a.split)
        (OUT / f"text_cells_{a.split}.json").write_text(json.dumps(cs, indent=1), encoding="utf-8")
        print(len(cs), "cells;", dict(Counter((c["check"], c["truth"]) for c in cs)))
    else:
        show(score(a.split))


if __name__ == "__main__":
    main()
