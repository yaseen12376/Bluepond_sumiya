"""A second never-seen photo set (5 Dec 2026) for photo round 2's two leads (app/eval/photo_round2.py, HANDOFF 62),
chosen by the user as "A and B together":

  A  strict-v1   today's two-model combination, and a damage flag only where both models are at least 90% sure the
                 surface is in the photo (photo_round2's D2s: a yes/no question read from the answer's probabilities)
  B  indicators  the grade from yes/no questions on the rubric's own lines, decided in code (photo_round2's B), for the
                 damage path and for the words check (look first, compare in code: no model reads the sentence)

The set is built by the 4 Dec fresh set's own code (rooms_fresh.py, unchanged), pointed at seed/photos_rooms_fresh2 and
data/eval/rooms_fresh2 for the call (`patched()`), with its own sources: the next files of Track A's condition sources
plus searches aimed at light damage (stains, discolouration, worn floors and carpets), declared in the plan because
light damage is the client's case and rare on Commons. None of its photos was in any earlier set (Track A's, the
fixed lists, the 4 Dec fresh set). Each photo is labelled blind twice, by two separate labellers with Track A's own
instructions; the score counts the surfaces where both labels put a flag on the same side (the plan says so first).

  python -m app.eval.prereg_fresh2 plan                         bars and rules, before anything is fetched
  python -m app.eval.fresh2 fetch | sheets | copies | manifest  (rooms_fresh's steps, pointed here)
  python -m app.eval.fresh2 prompts --role screener|labeller --parts N ; recheck --answers F
  python -m app.eval.fresh2 relabel-copies ; relabel-prompts --parts N     the second blind labels
  python -m app.eval.prereg_fresh2 freeze                       after both labels, before any read
  python -m app.eval.fresh2 read | read-rp3 | read-words | read-b --model M
  python -m app.eval.fresh2 score                               once: refused unless frozen and unchanged
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from app.config import settings
from app.eval import rooms_fresh as _rf

ROOT = Path(__file__).resolve().parents[2]  # backend/
SRC = ROOT / "seed" / "photos_rooms_fresh2"
OUT = settings.data_dir / "eval" / "rooms_fresh2"
SPLIT = "fresh2"
READER, SECOND = _rf.READER, _rf.SECOND
# photo_round2.B_MODES, chosen on round 2's 60 seen photos (score_b.json, 5 Dec 01:20) before the plan: for the damage
# path an indicator counts when either model says yes (with A's check it passed there: 36/38; "both" flagged 4 right
# replacements of 60); for the words check when both do (the client's case 9/15 against 2/15 today; "either" 4/15)
B_MODE_DAMAGE = "either"
B_MODE_WORDS = "both"
SEED = 20261205
# (set, subject, "cat" | "search", category or query, subcategory depth, most kept), as rooms_fresh.SOURCES
SOURCES_PLAN = [
    ("condition", "ceiling", "search", 'ceiling "water stain" OR "water stains" OR "stained ceiling" OR discoloured OR discolored', 0, 40),
    ("condition", "ceiling", "cat", "Dropped ceilings", 1, 25),
    ("condition", "ceiling", "cat", "Damaged ceilings", 1, 20),
    ("condition", "wall", "cat", "Peeling paint", 1, 35),
    ("condition", "wall", "search", 'wall interior stain OR stained OR mildew OR "damp patch" OR scuffed', 0, 40),
    ("condition", "carpet", "search", '"carpet stain" OR "stained carpet" OR "worn carpet" OR "carpeted room"', 0, 40),
    ("condition", "hard_floor", "search", '"wooden floor" OR parquet OR laminate interior worn OR stained OR scratched OR "water damage"', 0, 40),
    ("condition", "mixed", "cat", "Abandoned interiors", 1, 30),
    ("condition", "mixed", "cat", "Water damage", 1, 25),
    ("condition", "mixed", "search", 'room interior "water stain" OR "water damage" OR stain OR damp', 0, 30),
]
# Added at 02:50, after the plan (01:22) and before any label or read: the plan's sources gave 53 usable photos of 215
# (the light-damage searches return mostly exteriors and documents; screened twice), short of the ~100 the user chose.
# Picked by how many usable interiors a source gives, not by any model's answer: the next files of the two
# best-yielding categories, and three more interior categories (living rooms as undamaged controls). The freeze lists
# this change (protocol.sources).
TOP_UP = [
    ("condition", "mixed", "cat", "Abandoned interiors", 1, 40),
    ("condition", "ceiling", "cat", "Dropped ceilings", 1, 30),
    ("condition", "wall", "cat", "Damaged walls", 1, 30),
    ("condition", "mixed", "cat", "Damp", 1, 25),
    ("condition", "mixed", "cat", "Living rooms", 1, 25),
]
SOURCES = SOURCES_PLAN + TOP_UP
_used_before_4dec = _rf.used_before
_SRC_4DEC = _rf.SRC  # read before any patch: inside patched(), _rf.SRC is this set's folder


def used_before() -> tuple[set[str], set[str]]:
    """Every photo an earlier set took: rooms_fresh's list (Track A and the fixed lists) and the 4 Dec fresh set's
    candidates, kept or not."""
    titles, sha1s = _used_before_4dec()
    for r in json.loads((_SRC_4DEC / "candidates.json").read_text(encoding="utf-8")):
        titles.add(_rf._norm(r["title"]))
        sha1s.add(r["sha1"])
    return titles, sha1s


def top_up() -> None:
    """Harvest TOP_UP only (files already taken by this set left out too), add them to candidates.json, download them,
    and put them on new contact sheets (condition_t01 ...) added to the sheet index, so earlier answers keep their
    tiles."""
    import random as _random

    f = SRC / "candidates.json"
    old = json.loads(f.read_text(encoding="utf-8"))
    if any(r.get("top_up") for r in old):
        sys.exit("the top-up is in candidates.json already")
    mine_t, mine_s = {_rf._norm(r["title"]) for r in old}, {r["sha1"] for r in old}

    def before() -> tuple[set[str], set[str]]:
        t, s = used_before()
        return t | mine_t, s | mine_s

    with patched() as rf:
        rf.SOURCES, rf.used_before = TOP_UP, before
        new = rf.harvest()  # writes candidates.json with the new rows only
        for r in new:
            r["top_up"] = True
        f.write_text(json.dumps(old + new, indent=1, ensure_ascii=False), encoding="utf-8")
        rf.fetch()  # downloads what is missing; sources.json and ATTRIBUTION.md for all
        with rf.fresh() as rph:
            idx_f = rph.OUT / "keys" / "sheets_index.json"
            index = json.loads(idx_f.read_text())
            have = {x["file"] for x in index}
            files = [r["file"] for r in json.loads((SRC / "sources.json").read_text(encoding="utf-8"))
                     if r.get("top_up") and r.get("file") and r["file"] not in have]
            _random.Random(f"{rph.SEED}-condition-topup").shuffle(files)
            index += rph._draw_sheets(files, "condition_t")
            idx_f.write_text(json.dumps(index, indent=0), encoding="utf-8")
    print(f"top-up: {len(new)} candidates, {len(files)} on new sheets")


def top_up_recheck(answers: list[str]) -> None:
    """A second look at the top-up tiles the first screeners dropped (their answers files), on sheets condition_tr01 ...
    (rooms_photo.recheck would redraw condition_r01 ..., which the first second look already answered)."""
    import random as _random

    with patched() as rf, rf.fresh() as rph:
        f = rph.OUT / "keys" / "sheets_index.json"
        index = json.loads(f.read_text())
        if any(x["sheet"].startswith("condition_tr") for x in index):
            sys.exit("the top-up's second look is drawn already")
        at = {(x["sheet"], x["tile"]): x["file"] for x in index}
        dropped = sorted({at[(x["sheet"], int(x["tile"]))] for a in answers for x in rph._jsonl(rph.OUT / a)
                          if x.get("usable") is not True and x["sheet"].startswith("condition_t")})
        _random.Random(f"{rph.SEED}-condition-topup-recheck").shuffle(dropped)
        index += rph._draw_sheets(dropped, "condition_tr")
        f.write_text(json.dumps(index, indent=0), encoding="utf-8")
    print(f"{len(dropped)} dropped top-up tiles on new sheets for a second screener")


@contextmanager
def patched():
    """rooms_fresh's functions pointed at this set's folders, split and sources for the call."""
    saved = _rf.SRC, _rf.OUT, _rf.SPLIT, _rf.SOURCES, _rf.used_before
    _rf.SRC, _rf.OUT, _rf.SPLIT, _rf.SOURCES, _rf.used_before = SRC, OUT, SPLIT, SOURCES, used_before
    try:
        yield _rf
    finally:
        _rf.SRC, _rf.OUT, _rf.SPLIT, _rf.SOURCES, _rf.used_before = saved


def members() -> list[dict]:
    """The usable condition photos, shaped as photo_round2's set entries (origin fresh2, the words surface)."""
    from app.eval import photo_round2 as r2

    with patched() as rf, rf.fresh() as rph:
        ms = rph.members(SPLIT, "condition")
    out = []
    for m in ms:
        s, g = r2._subject(m)
        out.append({"sha256": m["sha256"], "file": m["file"], "origin": "fresh2", "subject": m["subject"],
                    "words_surface": s, "words_grade": g, "label": m["label"]})
    return out


def cache_file(model: str, kind: str = "reads") -> Path:
    """The two models' merged reads (kind 'reads': rooms_photo's and photo_probe's caches) or the round-2 questions'
    cache (kind 'b')."""
    from app.eval import photo_probe as pp
    from app.eval import rooms_photo as rph

    if kind == "b":
        return OUT / "reads" / f"b_{pp._slug(model)}.json"
    return OUT / "reads" / (f"{rph._slug(READER, False)}.json" if model == READER else f"{rph._slug(SECOND, False)}+rp3.json")


# ---------------------------------------------------------------- the second blind labels
RELABEL = OUT / "relabel"


def relabel_copies() -> None:
    """The labelled usable photos again, under new ids in a new order and folder (photo_round2.relabel_copies)."""
    from PIL import Image, ImageOps

    from app.eval import rooms_photo as rph

    if (RELABEL / "blind_photos.json").exists():
        sys.exit("the relabel copies exist: made once")
    d = RELABEL / "label_copies"
    d.mkdir(parents=True, exist_ok=True)
    (RELABEL / "keys").mkdir(parents=True, exist_ok=True)
    ms = members()
    random.Random(f"{SEED}-fresh2-relabel").shuffle(ms)
    key, blind = {}, []
    for i, m in enumerate(ms):
        pid = f"r{i + 1:04d}"
        im = ImageOps.exif_transpose(Image.open(SRC / m["file"])).convert("RGB")
        im.thumbnail((rph.COPY_SIDE, rph.COPY_SIDE))
        im.save(d / f"{pid}.jpg", quality=90)
        key[pid] = m["sha256"]
        blind.append({"id": pid, "path": (d / f"{pid}.jpg").as_posix()})
    (RELABEL / "keys" / "key.json").write_text(json.dumps(key, indent=0), encoding="utf-8")
    (RELABEL / "blind_photos.json").write_text(json.dumps(blind, indent=0), encoding="utf-8")
    print(f"{len(blind)} relabel copies -> {d}")


def relabel_prompts(n: int) -> list[dict]:
    from app.eval import rooms_photo as rph

    blind = json.loads((RELABEL / "blind_photos.json").read_text(encoding="utf-8"))
    work = RELABEL / "work"
    work.mkdir(parents=True, exist_ok=True)
    old, rph.OUT = rph.OUT, RELABEL
    try:
        out = []
        for k, part in enumerate(rph._parts(blind, n), 1):
            f = work / f"batch_{k}of{n}.json"
            f.write_text(json.dumps(part, indent=0), encoding="utf-8")
            out.append({"label": f"relabel-{k}of{n}", "n": len(part),
                        "prompt": rph.label_prompt(f.as_posix(), f"labels_{k}of{n}.jsonl")})
    finally:
        rph.OUT = old
    (work / "prompts.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    print(f"{sum(x['n'] for x in out)} photos to {n} labellers -> {work / 'prompts.json'}")
    return out


def second_labels() -> dict[str, dict]:
    key = json.loads((RELABEL / "keys" / "key.json").read_text(encoding="utf-8"))
    out = {}
    for f in sorted(RELABEL.glob("labels_*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                x = json.loads(line)
                out[key[x["id"]]] = x
    (OUT / "photo_labels_second.json").write_text(json.dumps(out, indent=0, sort_keys=True), encoding="utf-8")
    return out


def disputed(ms: list[dict]) -> set[tuple[str, str]]:
    """(sha256, surface) where the two blind labels put a flag on different sides (photo_round2.label_pair differs),
    or the second labeller left the photo out."""
    from app.eval import photo_round2 as r2

    two = json.loads((OUT / "photo_labels_second.json").read_text(encoding="utf-8"))
    out = set()
    for m in ms:
        b = two.get(m["sha256"])
        for s in r2.WORDS:
            if not b or not b.get("usable") or r2.label_pair(m, s) != r2.label_pair({"label": b}, s):
                out.add((m["sha256"], s))
    return out


# ---------------------------------------------------------------- reads and the one score
def read_b(model: str, limit: int | None = None) -> None:
    from app.eval import photo_round2 as r2

    r2.run_b(model, limit, members=members(), cache=cache_file(model, "b"), image_root=SRC)


def score() -> dict:
    """The one score: refused unless frozen and unchanged, and only once. Each arm on the surfaces where both blind
    labels agree (the plan's primary view); on the first labels alone beside it."""
    from app.eval import photo_round2 as r2
    from app.eval import prereg_fresh2 as pf

    pf.guard()
    ms = members()
    caches = [r2._load_file(cache_file(m, "b")) for m in r2.MODELS]
    with patched():
        wf = OUT / "reads" / "gemma4_e4b_words.json"
        words_cache = json.loads(wf.read_text(encoding="utf-8")) if wf.exists() else {}

    def w0(m, d):
        raw = (words_cache.get(f"{d['sha256']}|{d['surface']}|{d['kind']}") or {}).get("raw")
        a = raw.get("agrees") if isinstance(raw, dict) else None
        return a if a in ("agree", "disagree") else "cannot_tell" if a else None

    def b_flags(m, strict):
        fl = {s for s in r2.WORDS if r2.b_grade(m, s, caches, B_MODE_DAMAGE) in r2.LIGHT_AT_MOST}
        return fl & r2.strict_there(m, caches) if strict else fl

    def today_flags(m, strict):
        fl = {s for s in r2.WORDS if r2.grade_of(r2.today(m), s) in r2.LIGHT_AT_MOST}
        return fl & r2.strict_there(m, caches) if strict else fl

    flaggers = {"today (combo-v1)": lambda m: today_flags(m, False), "A strict-v1": lambda m: today_flags(m, True),
                f"B indicators-{B_MODE_DAMAGE}": lambda m: b_flags(m, False),
                f"A+B indicators-{B_MODE_DAMAGE}+strict": lambda m: b_flags(m, True)}
    words = {"today (words-v1)": w0,
             f"B look first, indicators-{B_MODE_WORDS}": lambda m, d: r2.w1_answer(
                 r2.b_grade(m, d["surface"], caches, B_MODE_WORDS), r2.said_grade(d["kind"], d["label"]))}
    views = {"both labels agree (primary)": frozenset(disputed(ms)), "first labels": frozenset()}
    res = {"scored_at": time.strftime("%Y-%m-%d %H:%M:%S %z"), "photos": len(ms), "b_modes": [B_MODE_DAMAGE, B_MODE_WORDS], "views": {}}
    for v, skip in views.items():
        dmg = {k: r2.damage_metrics(ms, f, skip) for k, f in flaggers.items()}
        wds = {k: r2.words_metrics(ms, f, skip) for k, f in words.items()}
        for x in wds.values():
            x["gate"] = pf.words_gate(x)
        res["views"][v] = {"skipped": len(skip), "damage": dmg, "words": wds}
    (OUT / "score_fresh2.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    pf.mark_scored()
    return res


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["fetch", "sheets", "prompts", "recheck", "copies", "manifest", "relabel-copies",
                                     "relabel-prompts", "second-labels", "top-up", "top-up-recheck", "read", "read-rp3", "read-words", "read-b",
                                     "score"])
    ap.add_argument("--role", choices=["screener", "labeller"])
    ap.add_argument("--parts", type=int, default=2)
    ap.add_argument("--answers")
    ap.add_argument("--model")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args(argv)
    getattr(sys.stdout, "reconfigure", lambda **_: None)(encoding="utf-8")
    if a.what == "sheets" and (OUT / "keys" / "sheets_index.json").exists():
        sys.exit("the sheets are drawn and answered already: redrawing would move the tiles under the answers")
    if a.what == "recheck" and list((OUT / "sheets").glob("condition_r*.jpg")):
        sys.exit("a second look is drawn already: rooms_photo.recheck would redraw its sheets (use top-up-recheck)")
    if a.what in ("fetch", "sheets", "prompts", "recheck", "copies", "manifest", "read", "read-rp3", "read-words"):
        args = [a.what] + (["--role", a.role] if a.role else []) + ["--parts", str(a.parts)]
        args += (["--answers", a.answers] if a.answers else []) + (["--model", a.model] if a.model else [])
        args += ["--limit", str(a.limit)] if a.limit else []
        with patched() as rf:
            rf.main(args)
    elif a.what == "top-up":
        top_up()
    elif a.what == "top-up-recheck":
        top_up_recheck(a.answers.split(","))
    elif a.what == "relabel-copies":
        relabel_copies()
    elif a.what == "relabel-prompts":
        relabel_prompts(a.parts)
    elif a.what == "second-labels":
        print(f"{len(second_labels())} second labels -> {OUT / 'photo_labels_second.json'}")
    elif a.what == "read-b":
        read_b(a.model, a.limit)
    else:
        r = score()
        for v, d in r["views"].items():
            print(f"== {v} (left out {d['skipped']} surfaces)")
            for k, x in d["damage"].items():
                print(f"  {k:34} right {x['right']}/{x['flags']}  Wilson {x['wilson_low']}  found {x['right']}/{x['real']}  "
                      f"fits {x['fits_flagged']}/{x['fits_n']}  unseen {x['unseen_flagged']}/{x['unseen_n']}  gate {x['gate']}")
            for k, x in d["words"].items():
                print(f"  {k:34} true->false {x['true_disagreed']}/{x['true_n']}  clear {x['clear_caught']}/{x['clear_n']} "
                      f"(Wilson {x['clear_wilson_low']})  over-light {x['overstated_light_caught']}/{x['overstated_light_n']}  "
                      f"gate {x['gate']}")


if __name__ == "__main__":
    main()
