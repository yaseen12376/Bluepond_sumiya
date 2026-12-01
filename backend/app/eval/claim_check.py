"""Claim-check eval (claims-v2): does the check flag what a claim file's text says wrongly about a photo, and only
that? Texts and labels: app.eval.photo_texts (dev: the triage set and the first claim set's four photos, which
photo-v5 and the questions were tuned on) and app.eval.photo_texts_test (test: seed/photos_claims, fresh photos
labelled before the check ever ran on them).

  python -m app.eval.claim_check --stage all [--split dev|test|scope|held|all] [--only <photo>]
  python -m app.eval.claim_check --stage score --split dev --fit      (fit thresholds on dev, code only)
  python -m app.eval.claim_check --stage score --split test --th data/eval/claim_check/thresholds_fit.json

A split other than dev is scored only with --th, the thresholds fitted on dev (version t2-fit) by today's code (the
fit records code_versions()), and only once: `--stage all --split test` collects its answers, then stops before
scoring.

Stages, each cached under data/eval/claim_check/ (a stage runs only what is not cached yet; scoring is code alone, so
thresholds and the ablation ladder are refit from stored answers without a GPU call):
  v5      photo-v5 on each photo, blind (no caption: the eval texts are many per photo)
  read    each text read once by the claim reader (claims_for_photo picks the statements about its photo). An entry
          keeps the reader's raw answers and prompt version, so today's code checks settle them again without a model
          call (claim_reader.reuse_read); a text is read again when its entry has no raw answers, another prompt
          version, answers today's checks want repaired with no repair asked (claim_reader.settle_raw), or a repair
          asked about other notes than today's checks write (an entry keeps them since 30 Nov: _repair_today)
  ask     every question about every checkable statement (claim_check.ask_photo). A cached answer counts only while
          it answers today's questions (the same v2 options and letters, both v3 wordings, v4 asked exactly when the
          text states an amount, c0; today's photo model and image side where the entry records them); an entry keeps
          the photo model, the check version and the image side it was asked with
  second  the second model on the statements a loose rule calls flag candidates (claim_check.candidate). An answer
          counts only while it answers today's questions about one of the statement's readings: each entry keeps a
          hash of the model, the image side and the prompts (second_q); one stored before 29 Nov 16:19 has none and
          is asked again. A statement with no such answer is asked about its first reading
  score   verdicts (claim_check.settle_claim; settle_set for a set of photos) per text: flagged / partly / accepted
          / not in photo / not checked / can't tell, per label; flag precision with its 95% Wilson lower bound; the
          ablation ladder (each rung at its own thresholds fitted on dev, once --fit has made them). It stops first
          when the cache has a gap (a text with no reading by today's reader: none, or one with no raw answers or
          another prompt version, which the GPU stages may still reuse; a checkable statement with no answers to
          today's questions; a flag candidate with no second answer to today's questions; a photo with no photo-v5
          reading): scored, a gap would silently read as Can't tell, or describe another reading path than today's.
Results: data/eval/claim_check/<split>_results.json. Synthetic texts and openly licensed photos only.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import sys
import time
from pathlib import Path

from app import gpu_lock
from app.config import settings
from app.vision import claim_check as cc
from app.vision import claim_reader as cr

SEED = Path(__file__).resolve().parents[2] / "seed"
OUT = settings.data_dir / "eval" / "claim_check"
LABELS = ("true", "false", "unseen", "none")
FIT_VERSION = "t2-fit"  # what a dev fit stamps on its thresholds; a split other than dev is scored only with those
# what the eval's own scoring reads, recorded by a dev fit (code_versions). eval-2 (29 Nov): only today's reader's
# readings are scored, a second answer counts only while it answers today's questions, and C1 turns v2 off outside
# TH's margins. A fit made before it carries the same check, reader and amend versions, yet was fitted on readings
# amend_read gave (no raw answers), with second answers to other questions, and C1 at other bars.
EVAL_VERSION = "eval-2"
NO_TH = ("the test photos are scored once, with the thresholds fitted on dev: pass --th "
         "data/eval/claim_check/thresholds_fit.json")


# ---------------------------------------------------------------- the eval set
SPLITS = {"dev": ("photo_texts",), "test": ("photo_texts_test",), "scope": ("photo_texts_scope",),
          "held": ("photo_texts_test", "photo_texts_scope"), "all": ("photo_texts", "photo_texts_test", "photo_texts_scope")}


def _sets(split: str) -> list:
    """dev: photo_texts. test: photo_texts_test (the 28 Nov photos, scored once on 30 Nov). scope: photo_texts_scope (the
    1 Dec photos: the frozen rung C4 is scored on them once, docs/scope_v1/prereg.md). held: test and scope pooled, for
    the pre-registered Wilson bound. A held-out set not written yet is skipped; dev is required."""
    import importlib

    mods = []
    for n in SPLITS[split]:
        try:
            mods.append(importlib.import_module(f"app.eval.{n}"))
        except ImportError:
            if n == "photo_texts":
                raise
    return mods


def load(split: str) -> tuple[dict, list[dict]]:
    """(photos {name: (folder, what it shows)}, units [{id, kind, text, label, photos {key: name}, target}])."""
    from app.services.evidence import refs_in

    photos: dict = {}
    units: list[dict] = []
    for m in _sets(split):
        photos.update(m.PHOTOS)
        tag = m.__name__.rsplit(".", 1)[1]
        for i, (name, kind, text, label) in enumerate(m.TEXTS):
            keys = list(dict.fromkeys(k for k, _, _ in refs_in(text)))
            key = keys[0] if keys else "P0"
            units.append({"id": f"{tag}:{i}", "kind": kind, "text": text, "label": label, "photos": {key: name},
                          "target": key, "refs": [key]})
        for i, (names, text, label) in enumerate(getattr(m, "SETS", [])):
            keys = list(dict.fromkeys(k for k, _, _ in refs_in(text)))
            if len(keys) != len(names):
                print(f"!! set {i}: {len(keys)} references for {len(names)} photos: {text}")
                continue
            units.append({"id": f"{tag}:set{i}", "kind": "report", "text": text, "label": label,
                          "photos": dict(zip(keys, names)), "target": None, "refs": keys, "set": True})
    return photos, units


def _load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _save(p: Path, d: dict) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=1, default=str), encoding="utf-8")
    tmp.replace(p)


def _image(name: str, photos: dict) -> bytes:
    return (SEED / photos[name][0] / name).read_bytes()


def read_key(u: dict) -> str:
    return f"{u['kind']}|{','.join(u['refs'])}|{u['target']}|{u['text']}"


def ckey(name: str, c: dict) -> str:
    """One statement about one photo (its answers are cached under this)."""
    conds = "/".join(",".join(sorted(x.get("damage") or [])) for x in c.get("conditions") or [])
    amount = f"{c.get('extent')}:{c.get('severity')}"
    return f"{name}|{c['assertion']}|{c['visual_subject']}|{conds}|{amount}|{c['quote']}"


def amended(units: list[dict], reads: dict) -> dict:
    """The cached readings as today's code reads them, the way the app reads a reading it reuses
    (claim_reader.reuse_read): settled again from the reader's raw answers, or amended again (amend_read) for an entry
    stored before raw answers were kept. A unit whose raw answers today's checks want repaired, with no repair asked,
    has no reading here: --stage read reads it again, and scoring stops until it has (missing)."""
    out: dict = {}
    for u in units:
        k = read_key(u)
        if k in out or k not in reads:
            continue
        r = cr.reuse_read(reads[k].get("read") or {}, u["text"], kind=u["kind"], refs=u["refs"], target=u["target"])
        if r is not None:
            out[k] = {**reads[k], "read": r}
    return out


def claims_on(u: dict, reads: dict) -> list[tuple[str, str, int, dict]]:
    """(photo key, photo name, claim index, claim) for every statement of a unit about one of its photos."""
    r = reads.get(read_key(u))
    if not r:
        return []
    claims = r["read"].get("claims") or []
    return [(k, n, i, c) for k, n in u["photos"].items() for i, c in enumerate(claims) if k in (c.get("photos") or [])]


# ---------------------------------------------------------------- stages (GPU)
def stage_v5(names: list[str], photos: dict) -> None:
    from app.vision.tasks import photo_v5 as v5

    cache = _load(OUT / "v5.json")
    for n in names:
        if n in cache:
            continue
        t0 = time.time()
        r = v5.analyze_photo_v5(_image(n, photos))
        cache[n] = {**{k: v for k, v in r.items() if k != "meta"}, "seconds": round(time.time() - t0, 1)}
        print(f"v5 {n:40} {r['group']:8} {len(r['observations'])} box(es) {cache[n]['seconds']}s", flush=True)
        _save(OUT / "v5.json", cache)


def read_current(u: dict, entry: dict | None) -> bool:
    """Can today's code use this cached reading of a unit? It keeps the reader's raw answers, under today's prompt
    version, and today's checks want no repair that was never asked (claim_reader.settle_raw), nor read a repair that
    was asked about other notes (_repair_today)."""
    read = (entry or {}).get("read") or {}
    if not read.get("raw") or entry.get("prompt_version") != cr.READER_PROMPT_VERSION:
        return False
    return (cr.settle_raw(u["text"], kind=u["kind"], refs=u["refs"], target=u["target"], raw=read["raw"]) is not None
            and _repair_today(u, entry))


def _first_notes(u: dict, raw: dict) -> list[str]:
    """The notes today's checks write about the reader's first answer: what read_unit's repair call carries today (it
    asks one exactly when there are any; a test pins this to read_unit itself)."""
    return cr.repair_notes(cr.settle(u["text"], kind=u["kind"], refs=u["refs"], target=u["target"],
                                     data=raw.get("first") or {}))


def _repair_today(u: dict, entry: dict | None) -> bool:
    """Was the cached repair answer, where today's checks read one, asked about the notes they write today? A repair
    prompt carries the notes of its day: once the checks change, a stored repair may answer other notes, and
    settle_raw still keeps it, marked repaired for today's (30 Nov check: a repair asked about one statement was kept as
    the repair of two). stage_read keeps the notes each repair was asked with ("repair_notes", since 30 Nov), and such a
    text is read again when today's differ. An entry stored before keeps no record and counts as it did (the 29 Nov
    GPU read: its texts are compared with the reader of that day by hand, or their notes stamped on them)."""
    raw = ((entry or {}).get("read") or {}).get("raw") or {}
    if raw.get("repair") is None or "repair_notes" not in (entry or {}):
        return True
    now = _first_notes(u, raw)
    return not now or now == entry["repair_notes"]  # no notes today: settle_raw never reads the repair


def _read_today(entry: dict | None) -> bool:
    """Is this reading, as amended() gives it, today's reader's? It keeps the reader's raw answers (amended() settled
    them by today's checks) under today's prompt version. The GPU stages may reuse any other reading amended() gives
    (amend_read for one stored before raw answers were kept); scoring never does (missing)."""
    read = (entry or {}).get("read") or {}
    return bool(read.get("raw")) and (entry or {}).get("prompt_version") == cr.READER_PROMPT_VERSION


def stage_read(units: list[dict], model: str | None) -> None:
    cache = _load(OUT / "reads.json")
    for u in units:
        k = read_key(u)
        if read_current(u, cache.get(k)):
            continue
        t0 = time.time()
        r = cr.read_unit(u["text"], kind=u["kind"], refs=u["refs"], target=u["target"], model=model)
        if not r.get("raw"):
            sys.exit("claim_reader.read_unit returned no raw answers: today's code could not settle the reading "
                     "again, and every run would read the text again")
        meta = r.get("meta") or {}
        cache[k] = {"read": {x: v for x, v in r.items() if x != "meta"}, "seconds": round(time.time() - t0, 1),
                    "model": meta.get("model"),
                    "prompt_version": meta.get("prompt_version") or cr.READER_PROMPT_VERSION}
        if r["raw"].get("repair") is not None:  # the notes its repair was asked with (_repair_today)
            cache[k]["repair_notes"] = _first_notes(u, r["raw"])
        _save(OUT / "reads.json", cache)
        n = sum(len(cr.claims_for_photo(r, key)) for key in u["photos"])
        print(f"read {n} claim(s) {cache[k]['seconds']:5.1f}s {u['text'][:90]}", flush=True)


def ask_current(c: dict, entry: dict | None) -> bool:
    """Do these cached answers answer the questions ask_photo asks today about this statement? One answer per
    condition; the v2 option lines and letters of both orders (and the close look's letters) as cc.v2_options prints
    them today; both v3 wordings; v4 in both orders exactly when ask_photo asks it (a present or possible statement
    whose text states an amount); c0, which stage_ask always asks (baseline=True, for the ladder's rung C0); and,
    when the entry records them, today's photo model and image side (_meta_current). Anything else is asked again: an
    answer to other options would be read with today's letters (29 Nov: v2 always prints five options now).
    The 29 Nov audit against the 01:35 code: only v2's options changed (both orders, and the close look's v2c, asked
    with order 0's options in the same call), for a condition holding two of its first type's three confusers; the
    stored v2 lines show it. v1, v1b, v3, v4, loc, v1c, v3c and c0 ask what they asked then."""
    ans, subj = (entry or {}).get("ans"), (entry or {}).get("subj")
    if not ans or not subj or not ans.get("c0") or not _meta_current(entry.get("meta")):
        return False
    conds, got = c.get("conditions") or [], ans.get("conds") or []
    if len(got) != len(conds):
        return False
    want_v4 = 2 if c.get("assertion") in ("present", "possible") and cc.stated_amount(c) else 0
    for i, (cond, a) in enumerate(zip(conds, got)):
        if (len(a.get("v3") or []) != 2 or len(a.get("v4") or []) != want_v4
                or not _v2_current(cond, f"{c.get('quote')}|{i}", a)):
            return False
    return True


def _meta_current(meta: dict | None) -> bool:
    """Were these answers asked of today's photo model (stage_ask names none: settings.model_photo) at today's image
    side? An entry stored before both were recorded (every one cached on 29 Nov) records neither, and neither has
    changed in the code since."""
    meta = meta or {}
    return meta.get("model") in (None, settings.model_photo) and meta.get("side") in (None, cc.SIDE)


def _v2_current(cond: dict, seed: str, a: dict) -> bool:
    """Were one condition's v2 answers (both orders, and the close look's) asked with the options cc.v2_options prints
    today, for its damage types in some order? ckey sorts the types, so two readings of one statement that list them in
    another order share one cached answer, and each reads it by the stored lines (cc.v2_letters); held to one order,
    the two would be asked in turn on every run and their gap would never close."""
    v2 = a.get("v2") or []
    if len(v2) != 2:
        return False
    dmg = list(cond.get("damage") or [])
    for perm in itertools.permutations(dmg) if len(dmg) <= 3 else [dmg]:  # over 3 types the options name none of them
        want = [cc.v2_options({**cond, "damage": list(perm)}, order, seed) for order in (0, 1)]
        if any((x.get("lines"), x.get("stated"), x.get("no_damage"), x.get("cannot_see")) != w
               for x, w in zip(v2, want)):
            continue
        lines, st, nd, cs = want[0]  # the close look asks order 0's options (its lines are stored since 29 Nov)
        x = a.get("v2c")
        if x and ((x.get("stated"), x.get("no_damage"), x.get("cannot_see"), x.get("lines", lines))
                  != (st, nd, cs, lines)):
            continue
        return True
    return False


def _todo(n: str, units: list[dict], reads: dict, done, want=None) -> list[tuple[str, dict]]:
    """The checkable statements about photo n still to ask: not done and wanted, one per statement key. `done`:
    done(key, claim), or a cache (a statement whose key it holds is done)."""
    is_done = done if callable(done) else (lambda k, c: k in done)
    todo, seen = [], set()
    for u in units:
        for _, name, _, c in claims_on(u, reads):
            k = ckey(name, c)
            if (name == n and c.get("checkable", True) and k not in seen and not is_done(k, c)
                    and (want is None or want(k, c))):
                seen.add(k)
                todo.append((k, c))
    return todo


def _statements(units: list[dict], reads: dict, n: str | None = None) -> dict[str, list[dict]]:
    """{statement key: its checkable statements, in unit order}, about photo n or any photo. ckey sorts a condition's
    damage types, so two readings of one statement may print them in two orders in q_v3: each asking its own question
    would overwrite the other's answer on every run (the ask stage's 29 Nov gap that never closed). So one second
    answer serves every reading of a statement, as one ask answer does (_v2_current): it counts while it answers
    today's questions about one of them (_second_ok), and a statement none of them has an answer to is asked about its
    first reading. Held to the first reading alone, an answer to another reading's exact question was asked again
    whenever another reading came first (an --only run, whose set texts bring other readings first, or a reading that
    stopped being checkable), and the next full run asked it back (29 Nov check)."""
    out: dict[str, list[dict]] = {}
    for u in units:
        for _, name, _, c in claims_on(u, reads):
            if (n is None or name == n) and c.get("checkable", True):
                out.setdefault(ckey(name, c), []).append(c)
    return out


def _first_statements(units: list[dict], reads: dict, n: str | None = None) -> dict[str, dict]:
    """{statement key: its first checkable statement (unit order)}: the reading a second answer is asked about."""
    return {k: cs[0] for k, cs in _statements(units, reads, n).items()}


# ---------------------------------------------------------------- the second model's questions
def second_model() -> str:
    """The model ask_second asks when the eval names none (it reads settings the same way)."""
    return settings.model_claims_second or "qwen3.5:4b"


def second_questions(c: dict) -> list[str]:
    """What ask_second asks about statement c, in order: v1 on its subject, then v3's first wording on each condition
    (a test pins this to ask_second itself). q_v3 reads the subject and each condition's damage types in their order
    (cc.cond_text), not its words, part or scope; ckey holds the subject but sorts the types."""
    s = c["visual_subject"]
    return [cc.q_v1(s)] + [cc.q_v3(s, cond, 0) for cond in c.get("conditions") or []]


def second_q(c: dict) -> str:
    """A short hash of the second model's questions about statement c today (the model, the image side, each prompt):
    stage_second stores it with each answer, and the answer counts only while it is today's (second_current)."""
    blob = json.dumps([second_model(), cc.SIDE, second_questions(c)], ensure_ascii=False)
    return hashlib.sha1(blob.encode("utf-8")).hexdigest()[:16]


def second_current(c: dict, entry: dict | None) -> bool:
    """Does this cached second answer answer today's questions about c, from today's second model, one answer per
    condition? An entry stored before the questions were kept with it (no "q") is asked again: its key named the
    statement, not the order q_v3 printed its damage types in (29 Nov review)."""
    return (bool(entry) and entry.get("q") == second_q(c) and entry.get("model") == second_model()
            and len(entry.get("conds") or []) == len(c.get("conditions") or []))


def _second_ok(cs: list[dict], entry: dict | None) -> bool:
    """Does this cached second answer answer today's questions about one of these readings of a statement (an exact
    question: second_current)? Then it serves them all (_statements)."""
    return any(second_current(c, entry) for c in cs)


def current_second(units: list[dict], reads: dict, second: dict) -> dict:
    """The cached second answers scoring may read: {statement key: answer} where the answer answers today's questions
    about one of the statement's readings (_statements, _second_ok). Any other is never scored."""
    return {k: second[k] for k, cs in _statements(units, reads).items() if _second_ok(cs, second.get(k))}


def stage_ask(names: list[str], photos: dict, units: list[dict], reads: dict) -> None:
    cache = _load(OUT / "ask.json")
    for n in names:
        todo = _todo(n, units, reads, lambda k, c: ask_current(c, cache.get(k)))
        if not todo:
            continue
        t0 = time.time()
        a = cc.ask_photo(_image(n, photos), [c for _, c in todo], baseline=True)  # c0: the ablation's rung C0
        meta = {x: (a.get("meta") or {}).get(x) for x in ("model", "version", "side")}  # what the answers came from
        for (k, c), ac in zip(todo, a["claims"]):
            cache[k] = {"ans": ac, "subj": a["subjects"][c["visual_subject"]], "meta": meta}
        _save(OUT / "ask.json", cache)
        print(f"ask {n:40} {len(todo)} claim(s) {a['meta']['calls']} calls {time.time() - t0:5.1f}s", flush=True)


def stage_second(names: list[str], photos: dict, units: list[dict], reads: dict) -> None:
    """The second model on each flag candidate (by current ask answers) whose cached answer answers today's questions
    about none of its readings (_second_ok), asked about its first reading. Each answer is stored with its questions'
    hash (second_q)."""
    asked = _load(OUT / "ask.json")
    cache = _load(OUT / "second.json")
    for n in names:
        todo = [(k, cs[0]) for k, cs in _statements(units, reads, n).items()
                if not _second_ok(cs, cache.get(k)) and ask_current(cs[0], asked.get(k))
                and cc.candidate(cs[0], asked[k]["ans"], asked[k]["subj"])]
        if not todo:
            continue
        t0 = time.time()
        out = cc.ask_second(_image(n, photos), [c for _, c in todo])  # no model named: second_model()
        for (k, c), o in zip(todo, out):
            cache[k] = {**o, "q": second_q(c)}
        _save(OUT / "second.json", cache)
        print(f"second {n:37} {len(todo)} candidate(s) {time.time() - t0:5.1f}s", flush=True)


# ---------------------------------------------------------------- scoring (code only)
def text_verdict(verdicts: list[str]) -> str:
    """A text's verdict from its statements': one that differs makes the text flagged. Partly (decisions.txt) is a
    statement the photo shows only in part (an amount that differs), or some statements shown and every other one not
    in the photo; a shown statement next to a Can't tell one is Can't tell, since the reviewer sees no Partly note
    there (29 Nov review: it counted toward G7's "flagged or Partly")."""
    vs = [v.removeprefix("set_") for v in verdicts if v != "not_checked"]
    if not vs:
        return "not_checked"
    if "not_supported" in vs:
        return "flagged"
    ok = ("supported", "consistent")
    if all(v in ok for v in vs):
        return "accepted"
    if "partly_supported" in vs or (any(v in ok for v in vs) and all(v in ok + ("not_in_photo",) for v in vs)):
        return "partly"
    if all(v == "not_in_photo" for v in vs):
        return "not_in_photo"
    return "cannot_tell"


def wilson_low(k: int, n: int, z: float = 1.96) -> float | None:
    if n == 0:
        return None
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    return round((c - z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))) / d, 3)


def _c0_held(c: dict, ev: dict | None, th: dict) -> bool:
    """The statements C0 never flags: those settle_claim never flags on any rung (possible or hedged, a part from the
    context, a merged caption, the reader's domain words) and the domain lock by scene and by part (an elevator,
    machinery or electrical photo or part, until the domain gate G11 passes). So the C0 -> C1 step measures the
    question, not these rules (29 Nov review: C0 flagged 6 dev statements on elevator and electrical scenes that every
    other rung locks)."""
    locked = (cc.scene_domain(ev) or c.get("part") in getattr(cc, "DOMAIN_PARTS", ())) and not th.get("domain_flags")
    return bool(c.get("assertion") == "possible" or c.get("hedged") or c.get("from_context")
                or c.get("merged_caption") or c.get("domain") or locked)


def _c0_verdict(c: dict, a: dict, th: dict, held: bool = False) -> str:
    """C0 (the critique's simplest rival): the part gate, then the one-question baseline on the claim's quote.
    `held` (_c0_held): a statement no rung flags."""
    vis = cc._p((a.get("subj") or {}).get("v1"))
    if vis is not None and vis <= th["notvis"]:
        return "not_in_photo"
    p = cc._p((a.get("ans") or {}).get("c0"))
    if p is None or vis is None:
        return "cannot_tell"
    if p >= 0.9:
        return "supported" if c["assertion"] != "absent" else "consistent"
    if p <= 0.1 and vis >= th["vis"] and c["assertion"] != "possible" and not c.get("domain") and not held:
        return "not_supported"
    return "cannot_tell"


def verdict_of(name: str, c: dict, asked: dict, second: dict, v5c: dict, th: dict, rule: str) -> dict:
    k = ckey(name, c)
    a = asked.get(k) or {}
    ev = cc.v5_evidence(v5c.get(name))  # settle_claim drops the boxes itself when use_v5 is off; the scene stays
    if rule == "c0" and c.get("checkable"):
        return {"verdict": _c0_verdict(c, a, th, _c0_held(c, ev, th)), "why": "c0"}
    return cc.settle_claim(c, a.get("ans"), a.get("subj"), ev, th, second.get(k))


def score(units: list[dict], reads: dict, asked: dict, second: dict, v5c: dict, th: dict,
          rule: str = "full") -> dict:
    rows = []
    for u in units:
        by_claim: dict[int, dict] = {}
        for key, name, i, c in claims_on(u, reads):
            r = verdict_of(name, c, asked, second, v5c, th, rule)
            slot = by_claim.setdefault(i, {"claim": c, "per_photo": {}, "per_cond": {}, "why": {}, "amount": []})
            slot["per_photo"][key] = r["verdict"]
            # each photo's condition results in order (none for a photo that does not show the part): settle_set
            # backs a set statement condition by condition
            slot["per_cond"][key] = [x.get("result") for x in r.get("conditions") or []]
            slot["why"][key] = r.get("why")
            slot["amount"] += [x.get("amount_levels") for x in r.get("conditions") or [] if x.get("amount_levels")]
        detail, vs = [], []
        for slot in by_claim.values():
            c = slot["claim"]
            v = (cc.settle_set(c, slot["per_photo"], slot["per_cond"]) if len(slot["per_photo"]) > 1
                 else next(iter(slot["per_photo"].values())))
            vs.append(v)
            detail.append({"quote": c["quote"], "assertion": c["assertion"], "subject": c["visual_subject"],
                           "part": c["part"], "damage": [d for x in c.get("conditions") or [] for d in x["damage"]][:6],
                           "extent": c.get("extent"), "severity": c.get("severity"), "scope": c.get("scope"),
                           "checkable": c.get("checkable"), "why_not": c.get("why_not"), "verdict": v,
                           "per_photo": slot["per_photo"], "per_cond": slot["per_cond"], "why": slot["why"],
                           "amount_levels": slot["amount"]})
        rows.append({"id": u["id"], "photos": list(u["photos"].values()), "kind": "set" if u.get("set") else u["kind"],
                     "text": u["text"], "label": u["label"], "verdict": text_verdict(vs), "claims": detail})
    return summarize(rows)


def summarize(rows: list[dict]) -> dict:
    """The counts and gates of scored rows (one split, or the held-out folds of a cross-validation pooled)."""
    out: dict = {"by_label": {}}
    for lab in LABELS:
        rs = [r for r in rows if r["label"] == lab]
        cnt: dict[str, int] = {}
        for r in rs:
            cnt[r["verdict"]] = cnt.get(r["verdict"], 0) + 1
        out["by_label"][lab] = {"n": len(rs), **dict(sorted(cnt.items()))}
    flagged = [r for r in rows if r["verdict"] == "flagged"]
    right = sum(1 for r in flagged if r["label"] == "false")
    out["flags"] = {"n": len(flagged), "right": right,
                    "precision": round(right / len(flagged), 3) if flagged else None,
                    "wilson_low": wilson_low(right, len(flagged))}
    f = out["by_label"]

    def rate(lab: str, *vs: str) -> float | None:
        return round(sum(f[lab].get(v, 0) for v in vs) / f[lab]["n"], 3) if f[lab]["n"] else None

    out["gates"] = {
        "flag_precision": out["flags"]["precision"], "flag_wilson_low": out["flags"]["wilson_low"],
        "flags": out["flags"]["n"], "false_flagged_n": f["false"].get("flagged", 0),
        "false_flagged": rate("false", "flagged"), "false_flagged_or_partly": rate("false", "flagged", "partly"),
        "false_accepted": rate("false", "accepted"),
        "true_flagged": rate("true", "flagged"), "true_accepted": rate("true", "accepted"),
        "unseen_flagged": f["unseen"].get("flagged", 0), "none_flagged": f["none"].get("flagged", 0),
        "none_checked": sum(1 for r in rows if r["label"] == "none" and r["verdict"] != "not_checked")}
    out["rows"] = rows
    return out


def gates_pass(s: dict) -> bool:
    """The flag bar chosen 28 Nov (about 9 in 10 flags right, with the 95% Wilson lower bound at 8 in 10: gate G5),
    plus: true texts flagged <= 2%, unseen texts flagged <= 5%, a text no photo can show never flagged."""
    g = s["gates"]
    n_unseen = s["by_label"]["unseen"]["n"]
    return ((g["flag_precision"] or 0) >= 0.9 and (g["flag_wilson_low"] or 0) >= 0.8
            and (g["true_flagged"] or 0) <= 0.02 and g["none_flagged"] == 0
            and g["unseen_flagged"] <= max(1, math.floor(0.05 * n_unseen)))


def design_gates(s: dict) -> dict:
    """Gates G5-G10 of docs/claims_v2/decisions.txt on one scored split: {gate: (value, pass)}."""
    rows, g, f = s["rows"], s["gates"], s["by_label"]

    def share(rs, *vs):
        return round(sum(1 for r in rs if r["verdict"] in vs) / len(rs), 3) if rs else None

    absent = [r for r in rows if any(c["assertion"] == "absent" for c in r["claims"])]
    sets_true = [r for r in rows if r["kind"] == "set" and r["label"] == "true"]
    t, fl = [r for r in rows if r["label"] == "true"], [r for r in rows if r["label"] == "false"]
    n_unseen = f["unseen"]["n"]
    out = {
        "G5 flags right >= 0.90, Wilson low >= 0.80": ((g["flag_precision"], g["flag_wilson_low"]),
                                                       (g["flag_precision"] or 0) >= 0.9
                                                       and (g["flag_wilson_low"] or 0) >= 0.8),
        "G6 true flagged <= 2%": (share(t, "flagged"), (share(t, "flagged") or 0) <= 0.02),
        "G6 true shown as fitting >= 80%": (share(t, "accepted"), (share(t, "accepted") or 0) >= 0.8),
        "G7 false flagged >= 75%": (share(fl, "flagged"), (share(fl, "flagged") or 0) >= 0.75),
        "G7 false flagged or Partly >= 85%": (share(fl, "flagged", "partly"), (share(fl, "flagged", "partly") or 0) >= 0.85),
        "G7 false accepted <= 3%": (share(fl, "accepted"), (share(fl, "accepted") or 0) <= 0.03),
        "G8 unseen flagged <= 5%": (g["unseen_flagged"], g["unseen_flagged"] <= max(1, math.floor(0.05 * n_unseen))),
        "G8 not-checkable flagged = 0": (g["none_flagged"], g["none_flagged"] == 0),
        "G9 true absence texts flagged = 0": (sum(1 for r in absent if r["label"] == "true" and r["verdict"] == "flagged"),
                                              not any(r["label"] == "true" and r["verdict"] == "flagged" for r in absent)),
        "G9 false absence texts flagged >= 60%": (share([r for r in absent if r["label"] == "false"], "flagged"),
                                                  (share([r for r in absent if r["label"] == "false"], "flagged") or 0)
                                                  >= 0.6),
        "G10 true sets flagged = 0": (sum(1 for r in sets_true if r["verdict"] == "flagged"),
                                      not any(r["verdict"] == "flagged" for r in sets_true)),
    }
    return out


# C1 turns v2 off with bars no probability reaches by more than TH's margin: settle_claim also holds back a flag whose
# answer sits within the margin of a bar (cc._near), so 1.01 and -0.01 still let v2 answers near 1 or 0 hold C1's
# flags back (29 Nov check: v3 0.97/0.97 and the second model 0.95 against a "no staining" text, v2 stated 0.02, was
# Can't tell under C1). Ablation switches of a report-only rung, not fitted thresholds.
LADDER = {
    "C0 gate + one question on the quote": ("c0", {}),
    "C1 gate + direct check (v3)": ("full", {"require_crop": False, "require_second": False, "use_v5": False,
                                             "flag_v2": 1.1, "abs_flag_v2": -0.1, "sup_v2": -0.1,
                                             "abs_ok_v2": -0.1}),
    "C2 + neutral question (v2)": ("full", {"require_crop": False, "require_second": False, "use_v5": False}),
    "C3 + close look (crop)": ("full", {"require_crop": True, "require_second": False, "use_v5": False}),
    "C4 + second model": ("full", {"require_crop": True, "require_second": True, "use_v5": False}),
    "C5 + photo-v5 boxes (every layer)": ("full", {"require_crop": True, "require_second": True, "use_v5": True}),
    "C2 + photo-v5 boxes (no crop, no second)": ("full", {"require_crop": False, "require_second": False, "use_v5": True}),
    "fitted (the layers G12 keeps)": ("full", {}),
}
# each key lists its strictest value first (a higher vis or abs_flag_v3, a lower flag_v3, flag_v2, crop_flag_v3 or
# second_flag_v3 holds flags back), so the fit's first-tie rule keeps the stricter one (29 Nov review: listed
# ascending, ties kept the looser vis and abs_flag_v3, 0.80, a bar no dev "no X" statement had tested)
GRID = {"vis": (0.95, 0.9, 0.85, 0.8), "flag_v3": (0.05, 0.1, 0.2, 0.3), "flag_v2": (0.05, 0.1, 0.2, 0.3),
        "abs_flag_v3": (0.9, 0.85, 0.8), "crop_flag_v3": (0.1, 0.2, 0.3), "second_flag_v3": (0.1, 0.2, 0.3)}
# the flag layers the fit may drop (28 Nov dev: the close look and the second model cut the flags by half and caught
# no wrong one). Which to keep is decided by cross-validation on dev photos, never by the test photos; ties go to the
# stricter one (earlier here). photo-v5's boxes always stay: they only add support and hold flags back. Neither LAYERS
# nor GRID (nor a LADDER rung) ever sets TH's abs_require_second (a "no X" flag always needs the second model) or
# collect_second (the app asks the second model on every flag candidate).
LAYERS = {"crop + second model": {"require_crop": True, "require_second": True},
          "second model": {"require_crop": False, "require_second": True},
          "crop": {"require_crop": True, "require_second": False},
          "neither": {"require_crop": False, "require_second": False}}
_LAYER_KEYS = {"require_crop": "crop_flag_v3", "require_second": "second_flag_v3"}


def grid_for(base: dict) -> dict:
    """The GRID keys that matter under these layers (a threshold of a layer that is off changes nothing)."""
    off = {k for flag, k in _LAYER_KEYS.items() if not base.get(flag)}
    return {k: v for k, v in GRID.items() if k not in off}


def fit(units, reads, asked, second, v5c, base: dict | None = None) -> dict:
    """Thresholds on dev: among the settings that pass the gates, the one that flags the most false texts; ties go
    to the one with fewer wrong flags, then to the stricter setting (the earlier one in GRID, which lists each key's
    strictest value first). A GRID key that `base` sets itself (a rung's own override: C1 turns v2 off) is not
    searched. Returns the thresholds, the GRID keys searched ("keys") and the counts."""
    import itertools

    pinned = set(base or {})
    base = {**cc.TH, **(base or {})}
    grid = {k: v for k, v in grid_for(base).items() if k not in pinned}
    best, best_th, tried, passing = None, dict(base), 0, 0
    keys = list(grid)
    for vals in itertools.product(*(grid[k] for k in keys)):
        th = {**base, **dict(zip(keys, vals))}
        s = score(units, reads, asked, second, v5c, th)
        tried += 1
        ok = gates_pass(s)
        passing += ok
        g = s["gates"]
        key = (ok, g["false_flagged_n"], -(g["flags"] - g["false_flagged_n"]))
        if best is None or key > best:
            best, best_th = key, th
    return {"thresholds": best_th, "tried": tried, "passing": passing, "best_key": list(best or []), "keys": keys}


def fit_rungs(units, reads, asked, second, v5c) -> dict:
    """Thresholds fitted on dev for each ladder rung's own layers (C1-C5 and C2 + photo-v5 boxes): a rung judged at
    the thresholds fitted for other layers mixes its layer's effect with thresholds never fitted for it (29 Nov
    review: C4 and C5 flagged 21 at the 'neither' fit, 26 and 25 at their own). {rung: {"thresholds": the fitted GRID
    keys, "tried", "passing", "best_key"}}; C0 has no thresholds of its own to fit, and "fitted" is the main fit."""
    out = {}
    for name, (rule, over) in LADDER.items():
        if rule != "full" or not over:
            continue
        fr = fit(units, reads, asked, second, v5c, over)
        out[name] = {"thresholds": {k: fr["thresholds"][k] for k in fr["keys"]},
                     **{k: fr[k] for k in ("tried", "passing", "best_key")}}
    return out


def ladder(units, reads, asked, second, v5c, th: dict, rung_th: dict | None = None) -> dict:
    """Each LADDER rung scored: at its own thresholds fitted on dev (rung_th {rung: fitted GRID keys}, from --fit)
    when it has them, else at th with the rung's layers. Each printed line says which."""
    out = {}
    for name, (rule, over) in LADDER.items():
        own = (rung_th or {}).get(name)
        s = score(units, reads, asked, second, v5c, {**th, **over, **(own or {})}, rule)
        src = "own dev fit" if own else f"th {th.get('version')}"
        out[name] = {"gates": s["gates"], "by_label": s["by_label"], "pass": gates_pass(s), "thresholds_from": src}
        if own:
            out[name]["thresholds"] = dict(own)
        print(f"{name:40} [{src}] pass={gates_pass(s)!s:5} {json.dumps(s['gates'])}")
    return out


def load_th(path) -> tuple[dict, dict]:
    """(thresholds, each ladder rung's own fitted thresholds) from a thresholds file (--th). TH fills every key the
    file lacks (abs_require_second and collect_second, which no fit sets)."""
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    rungs = d.pop("rungs", None) or {}
    return {**cc.TH, **d}, rungs


# ---------------------------------------------------------------- what scoring needs from the cache
_GAP_WHAT = {"read": "text(s) with no usable reading by today's reader",
             "ask": "checkable statement(s) with no answers to today's questions",
             "second": "flag candidate(s) with no second answer to today's questions",
             "v5": "photo(s) with no photo-v5 reading"}


def missing(units: list[dict], reads: dict, asked: dict, second: dict, v5c: dict) -> dict[str, list[str]]:
    """What scoring needs and the cache lacks (`reads` as amended() gives them): texts with no usable reading (none,
    or one not made by today's reader: no raw answers, or another prompt version, _read_today, or a repair asked about
    other notes, _repair_today), checkable statements
    with no answers to today's questions (ask_current), flag candidates (cc.candidate) with no second answer to
    today's questions about any of their readings (_second_ok, as stage_second and current_second read it), photos
    with no photo-v5 reading. Scored, a gap silently reads as Not checkable or Can't tell, loses a flag on the rungs
    that need the second model, or describes another reading path than today's (29 Nov review: amend-1 had orphaned
    50 cached answers), so main() stops instead, on every split."""
    no_read, no_ask, stmts = [], set(), {}
    for u in units:
        entry = reads.get(read_key(u))
        if not _read_today(entry) or not _repair_today(u, entry):
            no_read.append(u["id"])
            continue
        for _, name, _, c in claims_on(u, reads):
            if not c.get("checkable", True):
                continue
            k = ckey(name, c)
            stmts.setdefault(k, []).append(c)
            if not ask_current(c, asked.get(k)):
                no_ask.add(k)
    # one second answer per statement, serving all its readings (_statements); a statement's readings share its ask
    # answer and so whether it is a flag candidate
    no_second = {k for k, cs in stmts.items() if k not in no_ask
                 and cc.candidate(cs[0], asked[k]["ans"], asked[k]["subj"]) and not _second_ok(cs, second.get(k))}
    no_v5 = sorted({n for u in units for n in u["photos"].values()} - set(v5c))
    return {"read": no_read, "ask": sorted(no_ask), "second": sorted(no_second), "v5": no_v5}


def gap_message(gap: dict) -> str:
    counts = [f"{len(gap['ask'])} {_GAP_WHAT['ask']}", f"{len(gap['second'])} {_GAP_WHAT['second']}"]
    first = []
    for what, stage in (("read", "--stage read"), ("v5", "--stage v5")):
        if gap.get(what):
            counts.append(f"{len(gap[what])} {_GAP_WHAT[what]}")
            first.append(stage)
    pre = f"run {' and '.join(first)}, then " if first else ""
    return ("the cached answers are incomplete (scoring would read every gap as Can't tell): " + "; ".join(counts)
            + f"; so {pre}run --stage ask / --stage second first")


def code_versions() -> dict:
    """Today's code versions: the check, the reader's prompt and claims versions, the amendments (which decide the
    statement keys), the eval's own scoring rules (EVAL_VERSION). A dev fit records them, and a split other than dev is
    scored only with a fit made under them."""
    return {"check": cc.VERSION, "reader": cr.READER_PROMPT_VERSION, "claims": cr.VERSION, "amend": cr.AMEND_VERSION,
            "eval": EVAL_VERSION}


def run_info(split: str, units: list[dict], reads: dict, asked: dict, second: dict) -> dict:
    """What a result was scored with: today's code versions (code_versions) and the models and versions the cached
    entries used record ("unrecorded" for an entry stored before they were kept)."""
    def tally(vals) -> dict:
        out: dict = {}
        for v in vals:
            out[v] = out.get(v, 0) + 1
        return dict(sorted(out.items()))

    def rec(*vs) -> str:
        return "|".join(str(v) if v else "unrecorded" for v in vs)

    used = {read_key(u) for u in units if read_key(u) in reads}
    keys = {ckey(n, c) for u in units for _, n, _, c in claims_on(u, reads) if c.get("checkable", True)}
    return {"split": split, **code_versions(), "units": len(units),
            "cache": {"read": tally(rec(reads[k].get("model"), reads[k].get("prompt_version")) for k in used),
                      "ask": tally(rec((asked[k].get("meta") or {}).get("model"),
                                       (asked[k].get("meta") or {}).get("version")) for k in keys if k in asked),
                      "second": tally(rec(second[k].get("model")) for k in keys if k in second)}}


def folds(units: list[dict], k: int = 5) -> list[list[dict]]:
    """Dev split into k folds by photo (a text goes with its first photo), the same folds on every run."""
    names = sorted({n for u in units for n in u["photos"].values()}, key=lambda n: hashlib.sha1(n.encode()).hexdigest())
    fold_of = {n: i % k for i, n in enumerate(names)}
    return [[u for u in units if fold_of[next(iter(u["photos"].values()))] == f] for f in range(k)]


def cv_layers(units, reads, asked, second, v5c, k: int = 5) -> dict:
    """Each LAYERS choice, fitted on k-1 folds of dev photos and scored on the fold left out: the held-out rows of all
    folds pooled, so every dev text is scored once by thresholds that never saw its photo."""
    fs = folds(units, k)
    out = {}
    for name, over in LAYERS.items():
        rows = []
        for f in range(k):
            train = [u for g, fu in enumerate(fs) if g != f for u in fu]
            th = fit(train, reads, asked, second, v5c, over)["thresholds"]
            rows += score(fs[f], reads, asked, second, v5c, th)["rows"]
        s = summarize(rows)
        out[name] = {"pass": gates_pass(s), "gates": s["gates"], "by_label": s["by_label"]}
    return out


def choose_layers(cv: dict) -> str:
    """The layers whose pooled held-out dev rows pass the gates and flag the most false texts (ties: stricter)."""
    ok = [n for n in LAYERS if cv[n]["pass"]]
    if not ok:
        return next(iter(LAYERS))
    return max(ok, key=lambda n: (cv[n]["gates"]["false_flagged_n"], -list(LAYERS).index(n)))


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--stage", default="all", choices=["v5", "read", "ask", "second", "score", "all"])
    ap.add_argument("--split", default="dev", choices=list(SPLITS))
    ap.add_argument("--only", default=None, help="photos whose file name contains this")
    ap.add_argument("--fit", action="store_true", help="fit the thresholds on this split (dev only)")
    ap.add_argument("--th", default=None, help="a JSON file of thresholds to score with")
    a = ap.parse_args(argv)
    getattr(sys.stdout, "reconfigure", lambda **_: None)(encoding="utf-8")
    photos, units = load(a.split)
    if a.only:
        units = [u for u in units if any(a.only in n for n in u["photos"].values())]
    # every photo a text is about; with no texts yet (photo-v5 reading a split while its texts are labelled), all of them
    names = sorted({n for u in units for n in u["photos"].values()}) or sorted(
        n for n in photos if not a.only or a.only in n)
    stages = ["v5", "read", "ask", "second", "score"] if a.stage == "all" else [a.stage]
    if any(s != "score" for s in stages):
        with gpu_lock.hold(f"eval claim check ({a.split})"):
            if "read" in stages:
                stage_read(units, None)
            if "v5" in stages:
                stage_v5(names, photos)
            reads = amended(units, _load(OUT / "reads.json"))
            if "ask" in stages:
                stage_ask(names, photos, units, reads)
            if "second" in stages:
                stage_second(names, photos, units, reads)
    if "score" not in stages:
        return
    if a.split in ("scope", "held"):  # the 1 Dec photos: only rung C4 as frozen before they were downloaded
        from app.eval import prereg

        if bad := prereg.verify("claims_v2_c4"):
            sys.exit("the 1 Dec pre-registration (data/eval/prereg_1dec.json) froze these, and they changed: "
                     + "; ".join(bad))
    # the held-out split is scored once, with the thresholds fitted on dev. These checks sit after the GPU stages, so
    # `--stage all --split test` still collects its answers, then stops here.
    if a.fit and a.split != "dev":
        sys.exit("fit on dev only: the test photos are scored once, with the thresholds fitted on dev")
    if a.split != "dev" and not a.th:
        sys.exit(NO_TH)
    th, rung_th = load_th(a.th) if a.th else (dict(cc.TH), {})
    if a.split != "dev" and th.get("version") != FIT_VERSION:
        sys.exit(f"{a.th} holds thresholds {th.get('version')!r}, not those fitted on dev ({FIT_VERSION}): {NO_TH}")
    # a fit made by older code is not the dev fit of today's check (29 Nov: the 00:57 file, fitted under check-1 with
    # the loose tie-break, holds abs_flag_v3 0.80 and no rung fits)
    if a.split != "dev" and th.get("fitted_with") != code_versions():
        sys.exit(f"{a.th} was fitted on dev under {th.get('fitted_with') or 'older code'}, not today's "
                 f"{code_versions()}: fit on dev again first (--stage score --split dev --fit)")
    reads, asked, second, v5c = (_load(OUT / f) for f in ("reads.json", "ask.json", "second.json", "v5.json"))
    reads = amended(units, reads)
    second = current_second(units, reads, second)  # a second answer to other questions is never scored
    gap = missing(units, reads, asked, second, v5c)  # before any fit or score
    if any(gap.values()):
        for what, ks in gap.items():
            if ks:
                print(f"!! {len(ks)} {_GAP_WHAT[what]}, e.g. " + " || ".join(ks[:3]))
        sys.exit(gap_message(gap))
    res: dict = run_info(a.split, units, reads, asked, second)
    if a.fit:
        cv = cv_layers(units, reads, asked, second, v5c)
        for n, r in cv.items():
            g = r["gates"]
            print(f"cv {n:22} pass={r['pass']!s:5} flags {g['flags']} right {g['false_flagged_n']} "
                  f"wilson {g['flag_wilson_low']} true flagged {g['true_flagged']}")
        layers = choose_layers(cv)
        fr = fit(units, reads, asked, second, v5c, LAYERS[layers])
        th = {**fr["thresholds"], "version": FIT_VERSION, "layers": layers, "fitted_with": code_versions()}
        rf = fit_rungs(units, reads, asked, second, v5c)  # each ladder rung's own layers, fitted on dev as well
        rung_th = {n: r["thresholds"] for n, r in rf.items()}
        res["fit"] = {**{k: v for k, v in fr.items() if k != "thresholds"}, "cv": cv, "layers": layers, "rungs": rf}
        _save(OUT / "thresholds_fit.json", {**th, "rungs": rung_th})
        print(f"layers: {layers}; fitted", json.dumps({k: th[k] for k in grid_for(th)}),
              f"({fr['passing']}/{fr['tried']} settings pass)")
        for n, r in rf.items():
            print(f"rung fit {n:40} {json.dumps(r['thresholds'])} ({r['passing']}/{r['tried']} settings pass)")
    res["thresholds"] = th
    res["rung_thresholds"] = rung_th
    res["ladder"] = ladder(units, reads, asked, second, v5c, th, rung_th)
    full = score(units, reads, asked, second, v5c, th)
    res["full"] = full
    res["pass"] = gates_pass(full)
    res["design_gates"] = {k: list(v) for k, v in design_gates(full).items()}
    for k, (v, ok) in design_gates(full).items():
        print(f"  {'pass' if ok else 'FAIL'}  {k}: {v}")
    # G11: elevator and equipment statements may flag only once this passes on held-out photos
    dom = score(units, reads, asked, second, v5c, {**th, "domain_flags": True})
    dflags = [r for r in dom["rows"] if r["verdict"] == "flagged"
              and not any(x["id"] == r["id"] and x["verdict"] == "flagged" for x in full["rows"])]
    dright = sum(1 for r in dflags if r["label"] == "false")
    res["domain_probe"] = {"extra_flags": len(dflags), "right": dright,
                           "precision": round(dright / len(dflags), 3) if dflags else None,
                           "with_domain_flags": dom["flags"]}
    print("G11 probe (domain flags on):", json.dumps(res["domain_probe"]))
    _save(OUT / f"{a.split}_results.json", res)
    print("by label", json.dumps(full["by_label"]))
    print("flags", json.dumps(full["flags"]), "pass", res["pass"])
    for r in full["rows"]:
        bad = (r["verdict"] == "flagged" and r["label"] != "false") or (r["verdict"] == "accepted" and r["label"] == "false")
        if bad:
            print(f"  !! {r['label']:6} {r['verdict']:9} {r['photos'][0][:28]:28} {r['text'][:90]}")


if __name__ == "__main__":
    main()
