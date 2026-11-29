"""claims-v2, step 2 (28 Nov 2026): each statement a claim file's text makes about a photo (claim_reader.py), checked
against the photo by short questions code builds. The photo model never sees the file's words in a question that
decides a verdict, and never states a verdict: code reads the probability of each answer (provider.probe, from the
answer token's logprobs) and decides.

The questions, about one claim's visual subject (claim_reader.clean_subject: no damage word, negation, cause, name
or number) and one condition's fixed visual descriptor ("brown, yellow or dark stains, spots, rings or streaks",
never "water damage"):
- v1   is the subject visible? (the part gate, the "parent question" of the Davidsonian Scene Graph paper: a part
       out of frame is "Not in this photo", never a flag; the one-question baseline flagged 18 of 19 such texts);
- v1b  how much of the photo it takes up (none / a small part / a large part): a second, graded look at the gate;
- v2   what the subject shows: the stated condition hidden among two easily confused ones, "no damage (only normal
       wear, dirt or reflections)" and "cannot see it clearly" (TIFA's multiple-choice form), in two option orders;
- v3   does the subject show the descriptor? in two wordings (positive wording only: small models fall toward
       chance on negated questions; an absence statement is asked the same question with "no" expected);
- v4   how much of the subject shows it (none / a small patch / some / most / all), in two orders, only when the
       text states an amount or a severity: two levels or more apart is a "Partly" note, never a flag;
- loc  where the subject is (a box, its own call: boxing and answering in one generation hurt a 3B model), then
       v1c / v2c / v3c on the crop (a closer look for small parts and small damage);
- c0   the one-question baseline on the claim's quote (B0, 28 Nov): asked by the eval only (`baseline=True`) for the
       ablation ladder, never decisive and never asked in the app (it is the one prompt that carries the file's words).
A second model (qwen3.5:4b) asks v1 and v3 again on flag candidates (`ask_second`).

`settle_claim` turns the answers, photo-v5's stored boxes and the claim's flags into a verdict (pure: thresholds in
TH, refit from stored answers without a GPU call). A flag ("Photo differs") needs every signal to agree; anything
in between is "Can't tell". See docs/claims_v2.md.
"""
from __future__ import annotations

import hashlib
import re
import time

from app.vision import claim_reader as cr
from app.vision.document import image_for_model, open_image

# check-2 (29 Nov review): the domain lock by part and scene, hedged statements, the absence flag's guards, five v2
# options always (letters read as printed), sets by condition, plain "damage seen" readouts
VERSION = "check-2"
SIDE = 1024
CROP_SIDE = 512
LOC_PREDICT = 60

NOT_DAMAGE = ("Not damage: reflections, glare, shadows, normal dirt, dust or wear, scuffs, seams, joints, labels, "
              "stickers and printed text.")
# fixed visual descriptors (what each damage type looks like; no cause words)
DESCRIPTOR = {
    "water_staining": "brown, yellow or dark stains, spots, rings or streaks",
    "standing_water": "standing or pooled water",
    "wet_saturated_material": "material that looks wet, soaked or darkened by moisture",
    "swelling_warping": "swollen, bowed, warped or buckled boards or panels",
    "delamination_peeling": "peeling, flaking or blistering paint or surface layers",
    "possible_microbial_growth": "black, green or grey spotty or fuzzy growth that may be mould",
    "cracking": "cracks or fracture lines",
    "sagging_collapse": "a part that sags, hangs down or has fallen in",
    "rust_corrosion": "rust or corrosion: orange-brown, green or white crusty deposits",
    "burn_char": "burnt or charred black material",
    "soot_smoke_staining": "a dark film of soot or smoke",
    "broken_shattered": "broken or shattered pieces",
    "missing_material": "a missing section or a hole, or material cut away to show what is behind it",
    "debris": "debris or fallen pieces of material lying on it",
    "other": "visible damage",
}
ANY_TEXT = "any damage: stains, cracks, rust, burning, breakage, mould, peeling, missing pieces or debris"
# the conditions a stated one is most often confused with (v2 hides the stated one among two of these)
CONFUSERS = {
    "water_staining": ["possible_microbial_growth", "delamination_peeling", "soot_smoke_staining"],
    "standing_water": ["wet_saturated_material", "debris", "water_staining"],
    "wet_saturated_material": ["water_staining", "standing_water", "possible_microbial_growth"],
    "swelling_warping": ["cracking", "delamination_peeling", "water_staining"],
    "delamination_peeling": ["water_staining", "cracking", "possible_microbial_growth"],
    "possible_microbial_growth": ["water_staining", "soot_smoke_staining", "delamination_peeling"],
    "cracking": ["missing_material", "water_staining", "broken_shattered"],
    "sagging_collapse": ["missing_material", "cracking", "water_staining"],
    "rust_corrosion": ["water_staining", "soot_smoke_staining", "debris"],
    "burn_char": ["soot_smoke_staining", "water_staining", "debris"],
    "soot_smoke_staining": ["burn_char", "water_staining", "possible_microbial_growth"],
    "broken_shattered": ["cracking", "missing_material", "debris"],
    "missing_material": ["broken_shattered", "cracking", "debris"],
    "debris": ["missing_material", "broken_shattered", "standing_water"],
    "other": ["water_staining", "cracking", "debris"],
}
FAMILY = {"water_staining": "water", "standing_water": "water", "wet_saturated_material": "water",
          "swelling_warping": "water", "delamination_peeling": "water", "possible_microbial_growth": "mould",
          "burn_char": "fire", "soot_smoke_staining": "fire", "cracking": "structure", "sagging_collapse": "structure",
          "missing_material": "structure", "broken_shattered": "structure", "debris": "debris",
          "rust_corrosion": "rust", "other": "other"}
LETTERS = "ABCDE"

# starting thresholds (fitted on dev photos: app.eval.claim_check --fit); versioned and stored with every verdict
TH = {"version": "t1", "vis": 0.85, "notvis": 0.30, "sup_v3": 0.80, "sup_v2": 0.50, "flag_v2": 0.10, "flag_v3": 0.10,
      "crop_v1": 0.50, "crop_flag_v3": 0.20, "abs_ok_v3": 0.20, "abs_ok_v2": 0.50, "abs_flag_v3": 0.90,
      "abs_flag_v2": 0.85, "abs_crop_v3": 0.90, "second_v1": 0.50, "second_flag_v3": 0.20, "second_abs_v3": 0.80,
      "margin": 0.05, "amount": 0.80, "crop_sup_v3": 0.50, "require_second": True, "require_crop": True,
      "use_v5": True, "domain_flags": False,
      # a flag on a "no X" statement always needs the second model to agree (critique must-fix: it never rests on one
      # model's answers); the eval's layer choice (LAYERS) never turns this off
      "abs_require_second": True,
      # the app asks the second model on every flag candidate even when no flag needs it, so the reviewer sees an
      # independent answer and the real-claim review (D6) can show whether requiring it would hold back wrong flags
      "collect_second": True}


# ---------------------------------------------------------------- questions
def cond_text(cond: dict) -> str:
    types = [t for t in cond.get("damage") or [] if t in DESCRIPTOR]
    if len(types) > 3:
        return ANY_TEXT
    return "; or ".join(dict.fromkeys(DESCRIPTOR[t] for t in types)) or DESCRIPTOR["other"]


NO_DAMAGE_TEXT = "no damage (only normal wear, dirt or reflections)"
CANNOT_SEE_TEXT = "cannot see it clearly"
# confusers when a condition's own types leave fewer than two of its first type's (v2 always prints five options)
_FILL = ("debris", "cracking", "missing_material")


def _confusers(types: list[str]) -> list[str]:
    """The two conditions v2 hides the stated one among: the first type's CONFUSERS, then the other types', then a
    fixed list, never one of the condition's own types and never twice. (29 Nov review: a condition holding two of its
    first type's three confusers printed four options while the returned letters said five.)"""
    first = types[0] if types else "other"
    pool = (list(CONFUSERS.get(first, CONFUSERS["other"])) + [c for t in types[1:] for c in CONFUSERS.get(t, [])]
            + list(_FILL) + [t for t in DESCRIPTOR if t != "other"])
    out: list[str] = []
    for c in pool:
        if c not in types and c not in out:
            out.append(c)
    return out[:2]


def v2_options(cond: dict, order: int, seed: str) -> tuple[list[str], str, str, str]:
    """The five v2 options in this order: the stated condition, two confusers, no damage, cannot see. Returns
    (options text lines, the stated letter, the no-damage letter, the cannot-see letter), the letters as printed. The
    stated option's place is seeded from the claim (no fixed first place to lean on) and moved by `order`, so the two
    orders always differ."""
    types = [t for t in cond.get("damage") or [] if t in DESCRIPTOR]
    if len(types) > 3:
        texts = [ANY_TEXT, "something else that is not damage", "a different part than the one asked about"]
    else:
        texts = [cond_text(cond)] + [DESCRIPTOR[c] for c in _confusers(types)]
    k = (int(hashlib.sha1(seed.encode()).hexdigest(), 16) + order) % len(texts)
    damage_opts = texts[k:] + texts[:k]  # rotate: the stated one moves through the damage places
    stated = LETTERS[damage_opts.index(texts[0])]
    opts = damage_opts + [NO_DAMAGE_TEXT, CANNOT_SEE_TEXT]
    return ([f"{LETTERS[i]}) {t}" for i, t in enumerate(opts)], stated, LETTERS[len(damage_opts)],
            LETTERS[len(damage_opts) + 1])


def _same_option(a: str, b: str) -> bool:
    """Two option texts name the same option (a condition's descriptors may be joined in another order)."""
    return a == b or set(a.split("; or ")) == set(b.split("; or "))


def v2_letters(x: dict, stated_text: str | None = None,
               lines: list[str] | None = None) -> tuple[str | None, str | None, str | None]:
    """(stated, no-damage, cannot-see) letters of one stored v2 answer, read from the option lines it was asked with
    when they are stored (`lines`: those of another answer asked the same way), else from its stored letter fields.
    29 Nov review: answers asked with four options stored D and E for no damage and cannot see, where the question
    printed C and D, so "cannot see it clearly" was read as "no damage"."""
    st = nd = cs = None
    for line in lines if lines is not None else (x.get("lines") or []):
        letter, sep, text = str(line).partition(") ")
        if not sep or letter not in LETTERS:
            continue
        if text == NO_DAMAGE_TEXT:
            nd = nd or letter
        elif text == CANNOT_SEE_TEXT:
            cs = cs or letter
        elif stated_text and _same_option(text, stated_text):
            st = st or letter
    return st or x.get("stated"), nd or x.get("no_damage"), cs or x.get("cannot_see")


def _orders_differ(v2: list[dict]) -> bool:
    """Were the two v2 orders really two orders? (False for answers stored before 29 Nov whose two damage options
    rotated into the same order twice: a flag never rests on that.)"""
    lines = [tuple(x.get("lines") or ()) for x in v2]
    return len(v2) >= 2 and not (all(lines) and len(set(lines)) == 1)


def q_v1(subject: str) -> str:
    return f"Is {subject} visible in this photo? Answer yes or no."


def q_v1b(subject: str) -> str:
    return (f"How much of this photo does {subject} take up?\nA) none: it is not in this photo\nB) a small part\n"
            "C) a large part\nAnswer with the letter.")


def q_v2(subject: str, lines: list[str]) -> str:
    return f"What does {subject} in this photo show? {NOT_DAMAGE}\n" + "\n".join(lines) + "\nAnswer with the letter."


def q_v3(subject: str, cond: dict, wording: int) -> str:
    d = cond_text(cond)
    if wording == 0:
        return f"Does {subject} in this photo show {d}? {NOT_DAMAGE} Answer yes or no."
    return f"Look closely at {subject} in this photo. Can you see {d} on it? {NOT_DAMAGE} Answer yes or no."


# v4: how much of the subject shows the condition (asked only when the text states an amount or a severity)
AMOUNTS = ["none of it", "a small spot or patch of it (under a tenth)", "some of it (a tenth to a half)",
           "most of it (more than half)", "all or nearly all of it"]


def q_v4(subject: str, cond: dict, reverse: bool) -> tuple[str, list[int]]:
    """The amount question in one of two orders (an ordinal scale read both ways: small models lean on a place).
    Returns the question and the amount level (0-4) of each letter."""
    order = list(range(5))[::-1] if reverse else list(range(5))
    lines = [f"{LETTERS[i]}) {AMOUNTS[k]}" for i, k in enumerate(order)]
    return (f"How much of {subject} in this photo shows {cond_text(cond)}? {NOT_DAMAGE}\n" + "\n".join(lines)
            + "\nAnswer with the letter."), order


def stated_amount(claim: dict) -> tuple[int, int] | None:
    """The amount levels (AMOUNTS) a text's words allow: an extent ("about 20%", "the entire ceiling") or a severity
    ("minor", "heavy"); a moderate severity or none: None (nothing to compare)."""
    ext = {"lt10": (1, 1), "10_50": (2, 2), "50_90": (3, 3), "most": (3, 4), "all": (4, 4)}.get(claim.get("extent") or "")
    if ext:
        return ext
    return {1: (1, 2), 3: (3, 4)}.get(claim.get("severity"))


def amount_levels(v4: list[dict] | None) -> list[float] | None:
    """P(amount level) for levels 0-4, averaged over the question's two orders."""
    if not v4:
        return None
    lv = [0.0] * 5
    for a in v4:
        for i, k in enumerate(a["order"]):
            lv[k] += (a.get("p") or {}).get(LETTERS[i], 0.0) / len(v4)
    return [round(x, 4) for x in lv]


def amount_differs(claim: dict, levels: list[float] | None, th: dict) -> str | None:
    """'less' or 'more' when the photo shows at least two amount levels less (or more) of the damage than the text
    says ("the entire ceiling is badly stained" over a corner stain), at the TH 'amount' probability; else None.
    Only ever a "Partly" note: an amount is never a flag (28 Nov choice)."""
    want = stated_amount(claim)
    if not want or not levels:
        return None
    low, high = want
    less = sum(levels[k] for k in range(1, low - 1))  # never level 0: "none" is the damage check's business
    more = sum(levels[k] for k in range(high + 2, 5))
    if less >= th.get("amount", 0.8):
        return "less"
    if more >= th.get("amount", 0.8):
        return "more"
    return None


def q_c0(quote: str) -> str:
    return (f"A claim file says this about the photo:\n\"{quote}\"\n\nLook only at the photo. Does the photo show what "
            "these words say? Answer yes or no.")


def q_loc(subject: str) -> str:
    return (f"Find {subject} in this photo. Give the box around it as box_2d [x1, y1, x2, y2] on a 0-1000 scale. "
            "If it is not in the photo, give [0, 0, 0, 0].")


LOC_SCHEMA = {"type": "object", "properties": {"box_2d": {"type": "array", "minItems": 4, "maxItems": 4,
                                                          "items": {"type": "integer"}}}, "required": ["box_2d"]}


def _crop(img, box) -> bytes | None:
    """The located box (0-1000) cut out with a margin, or None for an empty or implausible box (critique 11: a box
    over more than 80% or under 1% of the photo says nothing about where the part is)."""
    from app.vision.tasks import photo_v5 as v5

    if not box or len(box) != 4:
        return None
    x0, y0, x1, y1 = (max(0, min(1000, int(v))) / 1000 for v in box)
    if x1 <= x0 or y1 <= y0:
        return None
    area = (x1 - x0) * (y1 - y0)
    if area > 0.8 or area < 0.01:
        return None
    return v5.crop_box(img, [x0, y0, x1, y1], side=CROP_SIDE)


def ask_photo(image: bytes, claims: list[dict], model: str | None = None, locate: bool = True,
              prov=None, baseline: bool = False) -> dict:
    """Every question for every claim about one photo (the image goes first, so each follow-up reuses Ollama's cached
    image). Returns {"subjects": {subject: {...}}, "claims": [{"conds": [...], "c0": ...}], "meta": {...}}.
    `baseline`: also ask c0, the one question that carries the file's words (the eval's ablation rung only; the app
    never asks it, gate G14: no photo prompt carries the file's words)."""
    from app.config import settings
    from app.vision.providers.ollama import OllamaProvider

    prov = prov or OllamaProvider()
    model = model or settings.model_photo
    data, w, h = image_for_model(image, SIDE)
    calls: list[dict] = []
    t0 = time.time()

    def probe(prompt: str, options: list[str], img: bytes = data) -> dict:
        d, m = prov.probe(model=model, prompt=prompt, options=options, images=[img], task="claims_check")
        calls.append(m)
        return {"answer": d["answer"], "p": d["p"], "top": d["top"][:6]}

    subjects: dict[str, dict] = {}
    for c in claims:
        s = c["visual_subject"]
        if s not in subjects:
            subjects[s] = {"v1": probe(q_v1(s), ["yes", "no"]), "v1b": probe(q_v1b(s), ["A", "B", "C"])}
    out_claims = []
    for c in claims:
        s = c["visual_subject"]
        conds = []
        for i, cond in enumerate(c.get("conditions") or []):
            seed = f"{c.get('quote')}|{i}"
            v2 = []
            for order in (0, 1):
                lines, st, nd, cs = v2_options(cond, order, seed)
                a = probe(q_v2(s, lines), list(LETTERS))
                v2.append({**a, "stated": st, "no_damage": nd, "cannot_see": cs, "lines": lines})
            v3 = [probe(q_v3(s, cond, k), ["yes", "no"]) for k in (0, 1)]
            one = {"v2": v2, "v3": v3}
            if c["assertion"] in ("present", "possible") and stated_amount(c):
                one["v4"] = []
                for rev in (False, True):
                    q, order = q_v4(s, cond, rev)
                    one["v4"].append({**probe(q, list(LETTERS)), "order": order})
            conds.append(one)
        out_claims.append({"conds": conds,
                           "c0": probe(q_c0(c.get("quote") or ""), ["yes", "no"]) if baseline else None})
    if locate:
        img = open_image(image)
        for s, a in subjects.items():
            d, m = prov.chat_json(model=model, system="", prompt=q_loc(s), schema=LOC_SCHEMA, images=[data],
                                  task="claims_locate", num_predict=LOC_PREDICT)
            calls.append(m)
            a["box"] = d.get("box_2d")
        for s, a in subjects.items():
            crop = _crop(img, a.get("box"))
            if crop is None:
                continue
            a["v1c"] = probe(f"Is this {s.removeprefix('the ')}? Answer yes or no.", ["yes", "no"], crop)
            for c, oc in zip(claims, out_claims):
                if c["visual_subject"] != s:
                    continue
                for i, cond in enumerate(c.get("conditions") or []):
                    lines, st, nd, cs = v2_options(cond, 0, f"{c.get('quote')}|{i}")
                    a2 = probe(q_v2(s, lines).replace("in this photo", "in this close-up"), list(LETTERS), crop)
                    oc["conds"][i]["v2c"] = {**a2, "stated": st, "no_damage": nd, "cannot_see": cs, "lines": lines}
                    oc["conds"][i]["v3c"] = probe(q_v3(s, cond, 0).replace("in this photo", "in this close-up"),
                                                  ["yes", "no"], crop)
    meta = {"model": model, "version": VERSION, "calls": len(calls), "side": SIDE,
            "latency_s": round(time.time() - t0, 2), "prompt_tokens_max": max((m.get("prompt_tokens") or 0)
                                                                            for m in calls) if calls else 0}
    return {"subjects": subjects, "claims": out_claims, "meta": meta}


def ask_second(image: bytes, claims: list[dict], model: str | None = None, prov=None) -> list[dict]:
    """A second model's v1 and v3 for each claim (flag candidates only, in the app)."""
    from app.config import settings
    from app.vision.providers.ollama import OllamaProvider

    prov = prov or OllamaProvider()
    model = model or settings.model_claims_second or "qwen3.5:4b"
    data, _, _ = image_for_model(image, SIDE)
    out = []
    for c in claims:
        s = c["visual_subject"]
        d, _ = prov.probe(model=model, prompt=q_v1(s), options=["yes", "no"], images=[data], task="claims_second")
        conds = []
        for cond in c.get("conditions") or []:
            d3, _ = prov.probe(model=model, prompt=q_v3(s, cond, 0), options=["yes", "no"], images=[data],
                               task="claims_second")
            conds.append({"v3": {"answer": d3["answer"], "p": d3["p"]}})
        out.append({"model": model, "v1": {"answer": d["answer"], "p": d["p"]}, "conds": conds})
    return out


# ---------------------------------------------------------------- evidence from photo-v5's stored result
def v5_evidence(content: dict | None, kept_boxes: list[dict] | None = None) -> dict | None:
    """What photo-v5 stored, as the checker uses it: boxes kept close up, unsure, dropped; its group. `kept_boxes`:
    the boxes the rules may use (services/photos.kept: never a dismissed box), when the caller looked them up."""
    if not content:
        return None
    obs = content.get("observations") or []
    kept = kept_boxes if kept_boxes is not None else [o for o in obs if o.get("check") in (None, "kept")]
    return {"group": content.get("group"), "quick": (content.get("quick_look") or {}).get("damage_visible"),
            "kept": [{"part": o.get("component"), "type": o.get("damage_type"), "box": o.get("bbox")} for o in kept],
            # an unsure box a reviewer accepted (it is then among the kept ones) no longer holds a flag back
            "unsure": [{"part": o.get("component"), "type": o.get("damage_type")} for o in obs
                       if o.get("check") == "unsure" and not any(o is k for k in kept)],
            "dropped": [{"part": o.get("component"), "type": o.get("damage_type")}
                        for o in content.get("withheld") or []],
            "subject": content.get("subject"), "scene": content.get("scene"),
            "quick_subject": (content.get("quick_look") or {}).get("subject")}


# elevator, machinery and electrical scenes (critique item 4: the domain lock follows the scene, not the part label,
# so "the floor" of an elevator car or a door sill is locked too). Until the domain gate G11 passes on held-out
# photos, statements about such a photo may show "Photo shows it" or "Nothing seen" but never flag. (No bare "panel":
# ceiling and wall panels are everyday parts.)
_SCENE_DOMAIN = re.compile(
    r"\b(?:elevators?|lifts?|escalators?|hoistways?|shafts?|machine rooms?|machinery|machines?|motors?|controllers?|"
    r"governors?|sheaves?|hoist ropes?|car tops?|cabs?|electrical|breakers?|switchgear|switchboards?|disconnects?|"
    r"junction box(?:es)?|conduits?|transformers?|contactors?|relays?|fuses?|circuit boards?|control boards?|"
    r"control panels?|control cabinets?|wiring|cables?|panelboards?|electrical panels?|breaker panels?|outlets?|"
    r"receptacles?|switch(?:es)?|bus ?bars?|furnaces?|boilers?|pumps?|compressors?)\b", re.I)
# parts whose statements are locked the same way, whatever the photo (G11: elevator, equipment and electrical parts)
DOMAIN_PARTS = ("elevator", "equipment", "electrical")


def scene_domain(ev: dict | None) -> bool:
    """Is the photo an elevator, machinery or electrical scene? From photo-v5's scene ("equipment") and its subjects
    (the blind quick look's and the full read's): any one of them naming such a scene is enough, so the lock errs on
    the side of no flag."""
    if not ev:
        return False
    return ev.get("scene") == "equipment" or bool(
        _SCENE_DOMAIN.search(f"{ev.get('quick_subject') or ''} | {ev.get('subject') or ''}"))


def _compatible(claim_part: str, box_part: str | None) -> bool:
    if not box_part:
        return False
    if claim_part == box_part:
        return True
    return box_part in cr.COMPAT.get(claim_part, set()) or claim_part in cr.COMPAT.get(box_part, set())


# ---------------------------------------------------------------- the verdict (code)
def _p(a: dict | None, key: str = "yes") -> float | None:
    if not a or not a.get("p"):
        return None
    return a["p"].get(key)


def _near(v: float | None, t: float, margin: float) -> bool:
    return v is not None and abs(v - t) < margin


def settle_claim(claim: dict, ans: dict | None, subj: dict | None, ev: dict | None, th: dict = TH,
                 second: dict | None = None) -> dict:
    """The verdict on one claim about one photo, from the answers (ask_photo), photo-v5's evidence (v5_evidence) and
    the claim's own flags. Pure. Returns {verdict, conditions, signals, why, flag_blocked}."""
    if not claim.get("checkable", True):
        return {"verdict": "not_checked", "why": claim.get("why_not") or "not something a photo shows", "conditions": [],
                "signals": {}}
    # the domain lock: the reader's domain words, the claim's own part, or the scene (the scene counts even on rungs that
    # skip photo-v5's boxes); 29 Nov review: an outlet, a panel or a pump on a room photo was not locked
    domain = bool(claim.get("domain")) or claim.get("part") in DOMAIN_PARTS or scene_domain(ev)
    ev = ev if th.get("use_v5", True) else None
    vis = _p((subj or {}).get("v1"))
    vis_b_none = _p((subj or {}).get("v1b"), "A")
    crop_is = _p((subj or {}).get("v1c"))
    part = claim["part"]
    boxes_here = [b for b in (ev or {}).get("kept", []) if _compatible(part, b["part"])]
    unsure_here = [b for b in (ev or {}).get("unsure", []) + (ev or {}).get("dropped", []) if _compatible(part, b["part"])]
    # a person looks first when photo-v5's steps disagree (group "look"), when an unconfirmed box sits on the part, or
    # when the quick look saw damage that no kept box marks (critique item 5; group "look" covers it at read time,
    # this also holds after a reviewer dismisses the boxes)
    blocked_photo = bool(ev) and (ev.get("group") == "look" or bool(unsure_here)
                                  or (ev.get("quick") == "yes" and not ev.get("kept")))
    # a hedged statement ("appears to be dry", "likely intact") may fit, never be flagged, whatever its assertion
    support_only = (claim["assertion"] == "possible" or claim.get("hedged") or claim.get("from_context")
                    or claim.get("merged_caption") or (domain and not th.get("domain_flags")) or claim.get("doubtful"))
    signals = {"vis": vis, "vis_none": vis_b_none, "crop_is": crop_is, "boxes": len(boxes_here),
               "blocked": blocked_photo, "domain": domain}
    m = th["margin"]
    sec_vis = _p((second or {}).get("v1"))

    if vis is not None and vis <= th["notvis"] and not boxes_here:
        return {"verdict": "not_in_photo", "why": "the part is not in view", "conditions": [], "signals": signals}
    conds_out = []
    conds = claim.get("conditions") or []
    if not conds:  # a part-only statement ("Image 15: pull-rope switch at the bottom of the pit")
        if vis is not None and vis >= th["vis"]:
            return {"verdict": "supported", "why": "the part is in view", "conditions": [], "signals": signals}
        return {"verdict": "cannot_tell", "why": "not sure the part is in view", "conditions": [], "signals": signals}
    for i, cond in enumerate(conds):
        a = (ans or {}).get("conds", [{}] * len(conds))[i] if ans else {}
        v2 = a.get("v2") or []
        d_text = cond_text(cond)
        # each answer's letters as its question printed them (v2_letters: never the stored D/E of a four-option one)
        letters = [v2_letters(x, d_text) for x in v2]
        st = [_p(x, s) for x, (s, _, _) in zip(v2, letters)]
        nd = [_p(x, n) for x, (_, n, _) in zip(v2, letters)]
        v3 = [_p(x) for x in a.get("v3") or []]
        v2c = a.get("v2c")
        v3c = _p(a.get("v3c"))
        # the close look was asked with order 0's options (v2[0]'s lines, when it stored none of its own)
        st_c = (_p(v2c, v2_letters(v2c, d_text, v2c.get("lines") or (v2[0].get("lines") if v2 else None))[0])
                if v2c else None)
        sec3 = _p(((second or {}).get("conds") or [{}] * (i + 1))[i].get("v3")) if second else None
        fams = {FAMILY.get(t) for t in cond["damage"]}
        same_box = [b for b in boxes_here if b["type"] in cond["damage"]]
        fam_box = [b for b in boxes_here if FAMILY.get(b["type"]) in fams]
        sig = {"v2_stated": st, "v2_none": nd, "v3": v3, "v2c_stated": st_c, "v3c": v3c, "second_v3": sec3,
               "same_box": len(same_box), "family_box": len(fam_box)}
        if claim["assertion"] in ("present", "possible"):
            fresh_yes = (vis is not None and vis >= th["vis"] and v3 and max(v3) >= th["sup_v3"]
                         and st and sum(st) / len(st) >= th["sup_v2"])
            # the close look may confirm what the whole photo says yes to in both wordings; it never overrides a whole-
            # photo "no" (28 Nov dev: the crop alone "saw" heavy rust on clean stainless doors that v3 and v2 denied)
            crop_yes = (v3c is not None and v3c >= th["sup_v3"] and (crop_is or 0) >= th["crop_v1"]
                        and bool(v3) and min(v3) >= th.get("crop_sup_v3", 0.5))
            if same_box or fresh_yes or crop_yes:
                levels = amount_levels(a.get("v4"))
                amount = amount_differs(claim, levels, th)
                why = "a confirmed box of this damage on the part" if same_box else "the questions see it"
                if amount:
                    why += ("; the photo shows much less of it than the text says" if amount == "less" else
                            "; the photo shows much more of it than the text says")
                conds_out.append({"result": "shown", "amount": amount, "amount_levels": levels, "why": why, **sig})
                continue
            flag = (vis is not None and vis >= th["vis"] and st and max(st) <= th["flag_v2"] and v3
                    and max(v3) <= th["flag_v3"] and not fam_box and not blocked_photo and _orders_differ(v2)
                    and not any(_near(x, t, m) for x, t in [(vis, th["vis"])] + [(x, th["flag_v2"]) for x in st]
                                + [(x, th["flag_v3"]) for x in v3]))
            if flag and th.get("require_crop"):
                flag = v3c is not None and (crop_is or 0) >= th["crop_v1"] and v3c <= th["crop_flag_v3"]
            if flag and th.get("require_second"):
                flag = sec3 is not None and sec3 <= th["second_flag_v3"] and (sec_vis or 0) >= th["second_v1"]
            if flag and support_only:
                conds_out.append({"result": "unclear", "why": "would differ, but this statement may only be shown to "
                                  "fit", **sig})
                continue
            conds_out.append({"result": "differs" if flag else "unclear", "why": "the part is in clear view and the "
                              "questions do not see it" if flag else "the answers are not clear enough", **sig})
        else:  # absent: "no evidence of", "appears dry"
            # the present flag's guards too (29 Nov review): nothing within the margin of a threshold, two real orders
            seen_strong = (vis is not None and vis >= th["vis"] and v3 and min(v3) >= th["abs_flag_v3"] and st
                           and min(st) >= th["abs_flag_v2"] and _orders_differ(v2)
                           and not any(_near(x, t, m) for x, t in [(vis, th["vis"])]
                                       + [(x, th["abs_flag_v2"]) for x in st] + [(x, th["abs_flag_v3"]) for x in v3]))
            if seen_strong and th.get("require_crop"):  # the close look must also be of the part
                seen_strong = v3c is not None and v3c >= th["abs_crop_v3"] and (crop_is or 0) >= th["crop_v1"]
            # critique item 2: a flag on a "no damage" statement never rests on photo-v5's damage type or on one model's
            # answers, so the second model must agree (and see the part) even when photo-v5 boxed this kind of damage
            # on the part; the eval's layer choice (require_second off) never turns this off
            if seen_strong and (th.get("abs_require_second", True) or th.get("require_second")):
                seen_strong = sec3 is not None and sec3 >= th["second_abs_v3"] and (sec_vis or 0) >= th["second_v1"]
            if seen_strong and not support_only and not claim.get("not_documented"):
                conds_out.append({"result": "differs", "why": "the part is in clear view and the damage the text says "
                                  "is not there is plainly seen", **sig})
                continue
            clear = (vis is not None and vis >= th["vis"] and not fam_box and v3 and max(v3) <= th["abs_ok_v3"]
                     and nd and sum(nd) / len(nd) >= th["abs_ok_v2"] and not blocked_photo)
            conds_out.append({"result": "nothing_seen" if clear else "unclear",
                              "why": "the part is in view and none of it is seen" if clear else
                              "the answers are not clear enough", **sig})
    res = [c["result"] for c in conds_out]
    if claim["assertion"] in ("present", "possible"):
        if all(r == "shown" for r in res):
            v = "partly_supported" if any(c.get("amount") for c in conds_out) else "supported"
        elif "differs" in res:
            v = "not_supported"
        elif "shown" in res:
            v = "partly_supported"
        else:
            v = "cannot_tell"
    else:
        v = "not_supported" if "differs" in res else "consistent" if all(r == "nothing_seen" for r in res) else "cannot_tell"
    why = "; ".join(dict.fromkeys(c["why"] for c in conds_out))
    return {"verdict": v, "why": why, "conditions": conds_out, "signals": signals}


SET_VERDICTS = ("set_supported", "set_not_supported", "set_cannot_tell")
VERDICTS = ("not_supported", "partly_supported", "cannot_tell", "not_in_photo", "supported", "consistent",
            "not_checked")  # most urgent first
# what a reviewer reads (28 Nov 2026 design): the answer first, in plain words
VERDICT_LABEL = {"supported": "Photo shows it", "consistent": "Nothing seen", "partly_supported": "Partly",
                 "not_supported": "Photo differs", "not_in_photo": "Not in this photo", "cannot_tell": "Can't tell",
                 "not_checked": "Not checkable", "set_supported": "The photos show it",
                 "set_not_supported": "The photos differ", "set_cannot_tell": "Can't tell"}


def counts(verdicts) -> dict[str, int]:
    out = {v: 0 for v in VERDICTS}
    for v in verdicts:
        if v in out:
            out[v] += 1
    return out


def settle_set(claim: dict, per_photo: dict[str, str], per_cond: dict[str, list[str]] | None = None) -> str:
    """One statement about several photos ("Photos 24-26 document cracking"), from its verdict on each of them.
    scope "each" (the text says each / all / every / both): every photo must show it, and one photo that differs is a
    flag. scope "together" (a range or a list): the photos are read as a set, so one photo that shows it is enough, and
    a flag needs no photo to show it, at least one to differ and every other photo to lack the part (an unclear photo
    might hold what the text says). An absence statement ("no water damage in Photos 1-3") is contradicted by one
    photo where the damage is plainly seen.
    `per_cond` {photo key: that photo's condition results ("shown" / "differs" / "nothing_seen" / "unclear"), one per
    condition in order}: a "together" statement of several conditions ("rust and peeling paint on the door") is shown
    by the set when each condition is shown by some listed photo (critique 9, decision D3), and the set differs only
    when, besides the rule above, some condition is shown by no listed photo."""
    vs = list(per_photo.values())
    if not vs or all(v == "not_checked" for v in vs):
        return "not_checked"
    ok = ("supported", "consistent")
    if claim.get("scope") == "each":
        if "not_supported" in vs:
            return "set_not_supported"
        return "set_supported" if all(v in ok for v in vs) else "set_cannot_tell"
    if claim["assertion"] == "absent":
        if "not_supported" in vs:
            return "set_not_supported"
        seen = [v for v in vs if v != "not_in_photo"]
        return "set_supported" if seen and all(v == "consistent" for v in seen) else "set_cannot_tell"
    unshown = None  # the conditions no listed photo shows (None: the caller gave no condition results)
    if per_cond is not None:
        listed = [per_cond.get(k) or [] for k in per_photo]
        n = len(claim.get("conditions") or []) or max((len(x) for x in listed), default=0)
        unshown = [i for i in range(n) if not any(i < len(x) and x[i] == "shown" for x in listed)]
        if n and not unshown:
            return "set_supported"
    if any(v in ok + ("partly_supported",) for v in vs):
        return "set_supported" if any(v in ok for v in vs) else "set_cannot_tell"
    if ("not_supported" in vs and all(v in ("not_supported", "not_in_photo") for v in vs)
            and (unshown is None or bool(unshown))):
        return "set_not_supported"
    return "set_cannot_tell"


def candidate(claim: dict, ans: dict | None, subj: dict | None) -> bool:
    """Does this claim need the second model? (a loose pre-filter, wider than any flag rule)"""
    if not claim.get("checkable", True) or not claim.get("conditions"):
        return False
    vis = _p((subj or {}).get("v1"))
    if vis is None or vis < 0.5:
        return False
    for a in (ans or {}).get("conds") or []:
        v3 = [_p(x) for x in a.get("v3") or [] if x]
        if not v3:
            continue
        if claim["assertion"] in ("present", "possible") and max(v3) <= 0.4:
            return True
        if claim["assertion"] == "absent" and min(v3) >= 0.6:
            return True
    return False


def _yes(a: dict | None) -> tuple[str, float] | None:
    """A yes/no answer as (word, its probability)."""
    py = _p(a)
    if py is None:
        return None
    return ("Yes", py) if py >= 0.5 else ("No", 1 - py)


def proof(content: dict) -> list[dict]:
    """The answers a stored verdict rests on, in plain words, for the reviewer: [{q, a, p}], p being the probability of
    that answer. Every question was asked without the file's words, and the model never states a verdict."""
    ans = content.get("answers") or {}
    a, s, sec = ans.get("photo") or {}, ans.get("subject") or {}, ans.get("second") or {}
    subj = content.get("subject") or "the part"
    out: list[dict] = []

    def add(q: str, word_p: tuple[str, float] | None) -> None:
        if word_p:
            out.append({"q": q, "a": word_p[0], "p": round(word_p[1], 2)})

    add(f"Is {subj} in view?", _yes(s.get("v1")))
    conds = a.get("conds") or []
    sec_conds = sec.get("conds") or []
    for i, cond in enumerate(content.get("conditions") or []):
        c = conds[i] if i < len(conds) else {}
        d = cond_text(cond)
        v2 = c.get("v2") or []
        if v2:  # each option's probability, averaged over the two orders (the options are the same, moved round)
            probs: dict[str, float] = {}
            for x in v2:
                p = x.get("p") or {}
                lines = x.get("lines") or []
                if lines:  # the options as the question printed them
                    named = [line.partition(") ")[::2] for line in lines]
                else:  # no lines stored: the three options its letter fields name
                    l_st, l_nd, l_cs = v2_letters(x, d)
                    named = [(k, t) for k, t in ((l_st, d), (l_nd, NO_DAMAGE_TEXT), (l_cs, CANNOT_SEE_TEXT)) if k]
                for letter, text in named:
                    probs[text] = probs.get(text, 0.0) + (p.get(letter) or 0.0) / len(v2)
            if probs:
                best = max(probs, key=probs.get)
                out.append({"q": f"What does {subj} show? (options built by code)", "a": best,
                            "p": round(probs[best], 2)})
        # each wording with its own answer (29 Nov review: their mean showed "No" next to a "Photo shows it" that one
        # wording decided); the close look and the second model were asked the first wording
        w = c.get("v3") or []
        add(f"Does it show {d}?", _yes(w[0]) if w else None)
        add("Close up, the same question", _yes(c.get("v3c")))
        sc = sec_conds[i] if i < len(sec_conds) else {}
        add("A second model, the same question", _yes(sc.get("v3")))
        add(f"Asked another way: can you see {d} on it?", _yes(w[1]) if len(w) > 1 else None)
        levels = amount_levels(c.get("v4"))
        if levels:  # asked only when the text states an amount ("the entire ceiling", "a small spot", "..., Severe")
            best = max(range(5), key=lambda k: levels[k])
            out.append({"q": f"How much of {subj} shows it? (the text says: {content.get('amount_words') or 'an amount'})",
                        "a": AMOUNTS[best], "p": round(levels[best], 2)})
    rc = content.get("result_conditions") or []
    if any((x or {}).get("same_box") for x in rc):
        out.append({"q": "Photo reading (photo-v5)", "a": "this damage boxed here and confirmed close up", "p": None})
    elif rc and not any((x or {}).get("family_box") for x in rc):
        out.append({"q": "Photo reading (photo-v5)", "a": "no damage of this kind boxed on the part", "p": None})
    return out


def observed_text(claim: dict, res: dict) -> str:
    """What the photo shows, in plain visual words (never a cause, coverage, safety or blame word)."""
    subj = claim.get("visual_subject") or "the part"
    v = res["verdict"]
    if v == "not_in_photo":
        return f"{subj[0].upper() + subj[1:]} is not in view"
    parts = []
    for cond, r in zip(claim.get("conditions") or [], res.get("conditions") or []):
        d = cond_text(cond)
        # a "no damage" / "intact" condition asks about damage of any kind: its answers never say which kind was seen
        # (29 Nov review: the whole list, mould and burning included, was printed as seen)
        anyk = cond.get("kind") == "any" or d == ANY_TEXT
        if r["result"] == "shown":
            amt = {"less": ", on much less of it than the text says",
                   "more": ", on much more of it than the text says"}.get(r.get("amount") or "", "")
            parts.append(f"{'damage' if anyk else d} seen{amt}")
        elif r["result"] == "differs" and claim["assertion"] == "absent":
            parts.append("damage seen" if anyk else f"{d} seen")
        elif r["result"] in ("differs", "nothing_seen"):
            parts.append("no damage seen" if anyk else f"no {d} seen")
        else:
            parts.append("unclear whether there is damage" if anyk else f"unclear whether there are {d}")
    return f"On {subj}: " + "; ".join(parts) if parts else ""
