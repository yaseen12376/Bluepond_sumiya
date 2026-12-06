"""Quick photo round 2 (5 Dec 2026): the two-model combination kept (today's reader qwen3-vl:4b-instruct rp-1 and
gemma4:e4b rp3, a damage flag only when both say light at most), with tweaks from published work on small vision
models tried on 60 photos that were already seen (HANDOFF 61). Exploratory: a winner here is a lead; switching anything
on needs another never-seen photo set and its own plan.

The set: Track A's dev condition photos and the 4 Dec fresh set (both seen), stratified by the labelled grade of each
photo's subject surface (picked as rooms_fresh.words_items picks it): 15 none, 15 light (all there are), 15 moderate,
15 heavy; seeded. Every surface of every photo is scored on the damage path; one surface a photo on the words check.

Damage path (the estimate replaces a surface; flagged when the photo shows light damage at most):
  D0  today's combination (photo_probe.combine_reads of both models' cached reads)
  D1  D0, and a surface either model calls not in the photo is not graded (code only)
  D2  D1, then "check it's there": each model is asked whether the surface is in the photo at all (yes/no, read from
      the answer's probabilities) for each surface D1 would flag; flagged only when both say yes. Existence checked
      before trusting a description, and only where a flag is at stake (self-validation; selective verification).
  D3  D2, then "zoom in": the reader boxes the surface, the box is cut from the photo and enlarged, each model grades
      the crop alone (look-first, one surface); flagged only when both still say light at most (crop-and-re-ask:
      ViCrop, Zoom-Refine; HiDe finds the crop, not the resolution, does the work).
  D2s D2 with a stricter bar: both models' p(yes) >= 0.9 (added after a 3-photo smoke test showed p(yes) near 1.0
      almost everywhere)
  Dz  D1 and the zoom only (no "check it's there"), to show what each step adds.
Words check (an adjuster's sentence about one surface against the photo):
  W0  today's words-v1: gemma4:e4b sees the sentence and answers agree / disagree / cannot_tell
  W1  look first, compare in code: no model sees the sentence; D1's photo grade and the sentence's grade are compared,
      a disagreement when they fall on opposite sides of the light-at-most line (a leading text cannot pull a model
      that never reads it: VLM sycophancy, MM-SY; the query-neutralising idea of LQCD taken to its end)
  W2  W0's question answered from the probabilities: disagree when p(disagree) >= a bar; 0.5, 0.3, 0.2, 0.1 reported
      (yes-bias calibration: code sets the bar, not the model's word)

  python -m app.eval.photo_round2 pick
  python -m app.eval.photo_round2 run --model qwen3-vl:4b-instruct      check-it's-there, boxes, zoom grades
  python -m app.eval.photo_round2 run --model gemma4:e4b                check-it's-there, zoom grades, W0, W2
  python -m app.eval.photo_round2 score
"""
from __future__ import annotations

import argparse
import io
import json
import random
import sys
import time
from collections import Counter
from pathlib import Path

from app.config import settings

OUT = settings.data_dir / "eval" / "photo_round2"
SEED = 20261205
PER = 15
READER = "qwen3-vl:4b-instruct"
SECOND = "gemma4:e4b"
MODELS = (READER, SECOND)
GRADES = ("none", "light", "moderate", "heavy")
LIGHT_AT_MOST = ("none", "light")
W2_BARS = (0.5, 0.3, 0.2, 0.1)
PAD = 0.08  # share of the frame added round a box before the crop
MIN_SIDE = 0.25  # a crop is at least this share of the frame each way
ZOOM_SIDE = 1024  # long side of the crop as sent (enlarged when smaller)
RUG = " A loose rug or mat lying on a wood, tile or vinyl floor is not carpet fixed to the floor."
WORDS = {"carpet": "carpet", "hard_floor": "floor", "wall": "walls", "ceiling": "ceiling"}


# ---------------------------------------------------------------- the set
def _subject(m: dict) -> tuple[str | None, str | None]:
    seen = {s: v["condition"] for s, v in (m["label"].get("surfaces") or {}).items()
            if v.get("visible") in ("yes", "partly") and v.get("condition") in GRADES}
    s = m["subject"] if m["subject"] in seen else next(iter(sorted(seen)), None)
    return s, seen.get(s)


def _pool() -> list[dict]:
    from app.eval import rooms_fresh as rf
    from app.eval import rooms_photo as rph

    out = [{**m, "origin": "dev"} for m in rph.members("dev", "condition")]
    with rf.fresh() as r2:
        out += [{**m, "origin": "fresh"} for m in r2.members(rf.SPLIT, "condition")]
    return out


def pick() -> list[dict]:
    f = OUT / "set.json"
    if f.exists():
        sys.exit(f"{f} exists: the set is picked once")
    rng = random.Random(SEED)
    by: dict[str, list[dict]] = {g: [] for g in GRADES}
    for m in sorted(_pool(), key=lambda m: m["sha256"]):
        s, g = _subject(m)
        if g:
            by[g].append({"sha256": m["sha256"], "file": m["file"], "origin": m["origin"], "subject": m["subject"],
                          "words_surface": s, "words_grade": g, "label": m["label"]})
    chosen = [x for g in GRADES for x in (rng.sample(by[g], PER) if len(by[g]) > PER else by[g])]
    OUT.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(chosen, indent=1), encoding="utf-8")
    print(f"{len(chosen)} photos -> {f}:", dict(Counter(x["words_grade"] for x in chosen)),
          dict(Counter(x["origin"] for x in chosen)))
    return chosen


def the_set() -> list[dict]:
    return json.loads((OUT / "set.json").read_text(encoding="utf-8"))


def src(m: dict) -> Path:
    from app.eval import rooms_fresh as rf
    from app.eval import rooms_photo as rph

    if m["origin"] == "fresh2":
        from app.eval import fresh2

        return fresh2.SRC / m["file"]
    return (rf.SRC if m["origin"] == "fresh" else rph.SRC) / m["file"]


# ---------------------------------------------------------------- today's reads (cached, no model call)
def _cache_file(origin: str, model: str) -> Path:
    from app.eval import photo_probe as pp
    from app.eval import rooms_fresh as rf
    from app.eval import rooms_photo as rph

    if origin == "fresh2":
        from app.eval import fresh2

        return fresh2.cache_file(model)
    if model == READER:
        return (rf.OUT if origin == "fresh" else rph.OUT) / "reads" / f"{rph._slug(READER, False)}.json"
    return rf.OUT / "reads" / f"{rph._slug(SECOND, False)}+rp3.json" if origin == "fresh" else pp.dev_cache(SECOND)


_READS: dict = {}


def today(m: dict) -> dict:
    """Both models' merged reads of the photo, combined across models (photo_probe.combine_reads)."""
    from app.eval import photo_probe as pp

    def cache(origin, model):
        k = (origin, model)
        if k not in _READS:
            _READS[k] = json.loads(_cache_file(origin, model).read_text(encoding="utf-8"))
        return _READS[k]

    a, b = cache(m["origin"], READER)[m["sha256"]], cache(m["origin"], SECOND)[m["sha256"]]
    return pp.combine_reads(a["content"], b["content"])


def seen_only(content: dict) -> dict:
    """D1: a surface either model calls not in the photo is not graded."""
    return {**content, "surfaces": [{**s, "condition": "cannot_tell"} if s["visible"] == "no" else s
                                    for s in content["surfaces"]]}


def grade_of(content: dict, surface: str) -> str | None:
    from app.eval import rooms_photo as rph
    from app.services.rooms import photo_room as pr

    g, _ = pr.condition_of([rph._as_room(content)], surface)
    return g


def d1_flags(m: dict) -> list[str]:
    c = seen_only(today(m))
    return [s for s in WORDS if grade_of(c, s) in LIGHT_AT_MOST]


# ---------------------------------------------------------------- the new questions
def exists_prompt(surface: str) -> str:
    from app.vision.tasks import room_photo as rp

    return (f"Is any {rp.SURFACES[surface]} inside this photo, even a small part of it? Answer yes or no."
            + (RUG if surface == "carpet" else ""))


def box_schema() -> dict:
    from app.vision.tasks import room_photo as rp

    return {"type": "object", "properties": {"in_photo": {"type": "string", "enum": rp.VISIBLE},
                                             "box": {"type": "array", "items": {"type": "number"},
                                                     "minItems": 4, "maxItems": 4}},
            "required": ["in_photo", "box"]}


def box_prompt(surface: str, fmt: dict) -> str:
    from app.vision.tasks import room_photo as rp
    from app.vision.tasks.photo import FORMAT_TEXT

    scale = "in pixels" if fmt["scale"] == "pixels" else "normalised to 0-1000"
    return (f"Find the {rp.SURFACES[surface]} in this photo. in_photo: is any of it in the photo (yes, partly, or no)? "
            f"box: one box around all of it that you can see, as {FORMAT_TEXT[fmt['order']]} {scale}; [0, 0, 0, 0] "
            "when in_photo is no." + (RUG if surface == "carpet" else ""))


def zoom_schema() -> dict:
    from app.vision.tasks import room_photo as rp

    return {"type": "object", "properties": {"in_crop": {"type": "string", "enum": rp.VISIBLE},
                                             "any_mark": {"type": "string", "enum": ["yes", "no"]},
                                             "condition": {"type": "string", "enum": rp.CONDITIONS}},
            "required": ["in_crop", "any_mark", "condition"]}


def zoom_prompt(surface: str) -> str:
    from app.vision.tasks import room_photo as rp

    w = WORDS[surface]
    return (f"This picture is an enlarged part of a photo of a building interior, cut around the {rp.SURFACES[surface]}. "
            f"Answer about the {w} only, from what is visible. in_crop: is any of the {w} in this picture (yes, partly, "
            "or no)? any_mark: is there a stain, discolouration, water mark, mould, bubbling or peeling paint, warping, "
            "swelling, sagging, a hole or missing material on it? yes = you can see at least one; no = you see none. "
            f"condition: {rp.RUBRIC}; none when any_mark is no; cannot_tell when in_crop is no."
            + (RUG if surface == "carpet" else ""))


def words_items(m: dict) -> list[dict]:
    from app.eval import rooms_fresh as rf

    return rf.words_items([m])


def w2_prompt(say: str, surface: str) -> str:
    w = WORDS[surface]
    return (f'An adjuster\'s report says about this photo: "{say}"\nCheck it against the photo only. Does what you see '
            f"of the {w} agree with the report? Answer agree, disagree, or cannot_tell.")


def crop(image: bytes, box: list[float]) -> bytes:
    """The box (normalised) padded, at least MIN_SIDE of the frame each way, cut from the photo, enlarged to
    ZOOM_SIDE on its long side, as JPEG."""
    from PIL import Image

    from app.vision.document import open_image

    img = open_image(image)
    W, H = img.size
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    hw, hh = max((x1 - x0) / 2 + PAD, MIN_SIDE / 2), max((y1 - y0) / 2 + PAD, MIN_SIDE / 2)
    x0, x1 = max(0.0, cx - hw), min(1.0, cx + hw)
    y0, y1 = max(0.0, cy - hh), min(1.0, cy + hh)
    c = img.crop((round(x0 * W), round(y0 * H), round(x1 * W), round(y1 * H)))
    k = ZOOM_SIDE / max(c.size)
    if k > 1:
        c = c.resize((round(c.width * k), round(c.height * k)), Image.LANCZOS)
    else:
        c.thumbnail((ZOOM_SIDE, ZOOM_SIDE))
    b = io.BytesIO()
    c.convert("RGB").save(b, "JPEG", quality=90)
    return b.getvalue()


def cache_path(model: str) -> Path:
    from app.eval import photo_probe as pp

    return OUT / f"reads_{pp._slug(model)}.json"


def _load_file(f: Path) -> dict:
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def _load(model: str) -> dict:
    return _load_file(cache_path(model))


def _seed_w0(cache: dict) -> int:
    """W0 is words-v1 itself: the fresh set's stored answers are taken as they are (same prompt, same key)."""
    from app.eval import photo_probe as pp
    from app.eval import rooms_fresh as rf

    f = rf.OUT / "reads" / f"{pp._slug(SECOND)}_words.json"
    old = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    n = 0
    for k, v in old.items():
        if f"{k}|w0" not in cache and isinstance(v.get("raw"), dict):
            cache[f"{k}|w0"] = v
            n += 1
    return n


def run(model: str, limit: int | None = None) -> dict:
    """Every new question for one model, under the GPU lock, cached per question (a cut-off run resumes)."""
    from app import gpu_lock
    from app.eval import photo_probe as pp
    from app.vision import providers
    from app.vision.providers.ollama import provider as ollama
    from app.vision.tasks import room_photo as rp
    from app.vision.tasks.photo import box_format

    cache = _load(model)
    boxes = _load(READER) if model != READER else cache
    if model == SECOND:
        print(f"W0: {_seed_w0(cache)} answers taken from the fresh set's words-v1 run", flush=True)
    f = cache_path(model)
    fmt = box_format(READER)
    n, t0 = 0, time.time()

    def save():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(cache), encoding="utf-8")

    def ask(key, fn):
        nonlocal n
        if key in cache:
            return cache[key]
        try:
            out, meta = fn()
            cache[key] = {"raw": out, "sec": round(float(meta.get("latency_s") or 0), 2)}
        except Exception as e:  # noqa: BLE001
            cache[key] = {"error": repr(e)[:300]}
        n += 1
        if n % 10 == 0:
            save()
            print(f"  {n} calls  {time.time() - t0:.0f} s", flush=True)
        return cache[key]

    members = the_set()[:limit]
    with gpu_lock.hold(f"photo-round2 {model}"):
        try:
            for i, m in enumerate(members):
                raw = src(m).read_bytes()
                img, _, w, h = rp.images(raw)
                flags = d1_flags(m)
                for s in flags:  # D2: same image, one after another (Ollama keeps the image cached)
                    ask(f"{m['sha256']}|{s}|exists", lambda s=s, img=img: ollama.probe(
                        model=model, prompt=exists_prompt(s), options=["yes", "no"], images=[img], system=rp.SYSTEM,
                        task="room_photo"))
                if model == SECOND:
                    for d in words_items(m):
                        k = f"{d['sha256']}|{d['surface']}|{d['kind']}"
                        ask(f"{k}|w0", lambda d=d, img=img: providers.chat_json(
                            model=model, system=rp.SYSTEM, prompt=pp.prompt_doc(d["say"], d["surface"]),
                            schema=pp.schema_doc(), images=[img], task="room_photo", num_predict=200))
                        ask(f"{k}|w2", lambda d=d, img=img: ollama.probe(
                            model=model, prompt=w2_prompt(d["say"], d["surface"]), options=["agree", "disagree",
                                                                                            "cannot_tell"],
                            images=[img], system=rp.SYSTEM, task="room_photo"))
                for s in flags:  # D3: the reader boxes the surface; each model grades the crop
                    if model == READER:
                        ask(f"{m['sha256']}|{s}|box", lambda s=s, img=img: providers.chat_json(
                            model=model, system=rp.SYSTEM, prompt=box_prompt(s, fmt), schema=box_schema(),
                            images=[img], task="room_photo", num_predict=120))
                    bx = (boxes.get(f"{m['sha256']}|{s}|box") or {}).get("raw") or {}
                    nb = rp._box(bx.get("box"), fmt, w, h, mirrored=False) if bx.get("in_photo") != "no" else None
                    if nb is None:
                        continue
                    data = crop(raw, nb)
                    ask(f"{m['sha256']}|{s}|zoom", lambda s=s, data=data: providers.chat_json(
                        model=model, system=rp.SYSTEM, prompt=zoom_prompt(s), schema=zoom_schema(), images=[data],
                        task="room_photo", num_predict=120))
                if i % 10 == 9:
                    print(f"photo {i + 1}/{len(members)}  {n} calls  {time.time() - t0:.0f} s", flush=True)
        finally:
            save()
    print(f"done: {n} calls in {time.time() - t0:.0f} s", flush=True)
    return cache


# ---------------------------------------------------------------- B: the grade from yes/no indicators
# The rubric's own lines (room_photo.RUBRIC) as yes/no questions; code turns the answers into the grade, as the
# wildfire study's second pipeline does (VLM answers damage indicators, a classifier decides). "If you are not sure,
# answer no" is against the yes-bias of small models on binary questions. Asked of every surface both models see.
INDICATORS = {
    "mark": "Is there any stain, discolouration, water mark, spot or other mark of damage on it?",
    "broken": "Is any of it broken, torn, holed, fallen, missing or coming apart?",
    "sag": "Is it sagging, warped, buckled or soaked?",
    "most": "Does the damage cover most of what you can see of it?",
    "peel": "Is paint or covering on it bubbling or peeling, or is it lifting or swelling?",
    "big": "Is there a large or dark stain on it, or does the damage cover a noticeable part of it?",
}
HEAVY_IF = ("broken", "sag", "most")
MODERATE_IF = ("peel", "big")
B_MODES = ("reader", "gemma", "both", "either")


def ind_prompt(surface: str, key: str) -> str:
    from app.vision.tasks import room_photo as rp

    return (f"Look only at the {rp.SURFACES[surface]} in this photo. {INDICATORS[key]} Answer from what is visible "
            "only; if you are not sure, answer no. Answer yes or no." + (RUG if surface == "carpet" else ""))


def in_view(m: dict) -> list[str]:
    """The surfaces both models see (the combined read's visible is yes or partly)."""
    return [s["surface"] for s in today(m)["surfaces"] if s["visible"] in ("yes", "partly")]


def grade_from(p: dict[str, float], bar: float = 0.5) -> str:
    """The rubric from the indicators' p(yes): heavy if broken, sagging or most; moderate if peeling or a large or
    dark stain; light if any mark; else none. A model that sees no mark is not asked the rest (all no)."""
    yes = {k for k, v in p.items() if v >= bar}
    if "mark" not in yes:
        return "none"
    if yes & set(HEAVY_IF):
        return "heavy"
    if yes & set(MODERATE_IF):
        return "moderate"
    return "light"


def p_yes(cache: dict, key: str) -> float | None:
    raw = (cache.get(key) or {}).get("raw")
    return (raw.get("p") or {}).get("yes", 0.0) if isinstance(raw, dict) and raw.get("p") else None


def indicators(cache: dict, sha: str, surface: str) -> dict[str, float] | None:
    """One model's p(yes) for each indicator; the rest 0 when it saw no mark; None when not asked."""
    mark = p_yes(cache, f"{sha}|{surface}|ind_mark")
    if mark is None:
        return None
    out = {"mark": mark}
    for k in INDICATORS:
        if k != "mark":
            v = p_yes(cache, f"{sha}|{surface}|ind_{k}")
            out[k] = 0.0 if v is None and mark < 0.5 else v
    return None if any(v is None for v in out.values()) else out


def b_grade(m: dict, surface: str, caches: list[dict], mode: str, bar: float = 0.5) -> str | None:
    """B's grade of a surface both models see: one model's indicators, or both models' (an indicator counts when both
    say yes: min p; or when either does: max p). None when not in view or not asked."""
    if surface not in in_view(m):
        return None
    a, b = (indicators(c, m["sha256"], surface) for c in caches)
    if mode == "reader":
        p = a
    elif mode == "gemma":
        p = b
    elif a is None or b is None:
        return None
    else:
        f = min if mode == "both" else max
        p = {k: f(a[k], b[k]) for k in INDICATORS}
    return grade_from(p, bar) if p else None


def run_b(model: str, limit: int | None = None, *, members: list[dict] | None = None, cache: Path | None = None,
          image_root: Path | None = None) -> dict:
    """B's questions and the existence question for every surface both models see, under the GPU lock, cached.
    `members` and `cache`: another set (fresh2) and its own cache file; `image_root` is not used (src() knows the
    origin) and kept for the caller's clarity."""
    from app import gpu_lock
    from app.vision.providers.ollama import provider as ollama
    from app.vision.tasks import room_photo as rp

    f = cache or cache_path(model)
    cache = _load_file(f)
    n, t0 = 0, time.time()

    def save():
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(cache), encoding="utf-8")

    def ask(key, prompt, img):
        nonlocal n
        if key not in cache:
            try:
                out, meta = ollama.probe(model=model, prompt=prompt, options=["yes", "no"], images=[img],
                                         system=rp.SYSTEM, task="room_photo")
                cache[key] = {"raw": out, "sec": round(float(meta.get("latency_s") or 0), 2)}
            except Exception as e:  # noqa: BLE001
                cache[key] = {"error": repr(e)[:300]}
            n += 1
            if n % 25 == 0:
                save()
                print(f"  {n} calls  {time.time() - t0:.0f} s", flush=True)
        return p_yes(cache, key)

    members = (members if members is not None else the_set())[:limit]
    with gpu_lock.hold(f"photo-round2-b {model}"):
        try:
            for i, m in enumerate(members):
                img = rp.images(src(m).read_bytes())[0]
                for s in in_view(m):
                    ask(f"{m['sha256']}|{s}|exists", exists_prompt(s), img)
                    if (ask(f"{m['sha256']}|{s}|ind_mark", ind_prompt(s, "mark"), img) or 0) < 0.5:
                        continue
                    for k in INDICATORS:
                        if k != "mark":
                            ask(f"{m['sha256']}|{s}|ind_{k}", ind_prompt(s, k), img)
                if i % 10 == 9:
                    print(f"photo {i + 1}/{len(members)}  {n} calls  {time.time() - t0:.0f} s", flush=True)
        finally:
            save()
    print(f"done: {n} calls in {time.time() - t0:.0f} s", flush=True)
    return cache


# ---------------------------------------------------------------- the second blind label pass
RELABEL = OUT / "relabel"


def relabel_copies() -> list[dict]:
    """The set as new label copies under new opaque ids in a new shuffled order and another folder, so the second
    labeller cannot match a photo to its first label. Track A's labeller instructions, word for word."""
    from PIL import Image, ImageOps

    from app.eval import rooms_photo as rph

    d = RELABEL / "label_copies"
    if (RELABEL / "blind_photos.json").exists():
        sys.exit("the relabel copies exist: made once")
    d.mkdir(parents=True, exist_ok=True)
    (RELABEL / "keys").mkdir(parents=True, exist_ok=True)
    ms = the_set()
    random.Random(f"{SEED}-relabel").shuffle(ms)
    key, blind = {}, []
    for i, m in enumerate(ms):
        pid = f"q{i + 1:04d}"
        im = ImageOps.exif_transpose(Image.open(src(m))).convert("RGB")
        im.thumbnail((rph.COPY_SIDE, rph.COPY_SIDE))
        im.save(d / f"{pid}.jpg", quality=90)
        key[pid] = m["sha256"]
        blind.append({"id": pid, "path": (d / f"{pid}.jpg").as_posix()})
    (RELABEL / "keys" / "key.json").write_text(json.dumps(key, indent=0), encoding="utf-8")
    (RELABEL / "blind_photos.json").write_text(json.dumps(blind, indent=0), encoding="utf-8")
    print(f"{len(blind)} relabel copies -> {d}")
    return blind


def relabel_prompts(n: int = 2) -> list[dict]:
    """Track A's labeller prompt (rooms_photo.label_prompt) pointed at the relabel folder, one batch an agent."""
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
    return out


def second_labels() -> dict[str, dict]:
    """sha256 -> the second labeller's label (a later answer for an id replaces an earlier one)."""
    key = json.loads((RELABEL / "keys" / "key.json").read_text(encoding="utf-8"))
    out = {}
    for f in sorted(RELABEL.glob("labels_*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                x = json.loads(line)
                out[key[x["id"]]] = x
    return out


def disputed() -> set[tuple[str, str]]:
    """(sha256, surface) where the two blind labels put the surface in a different scoring pair (extra / fits /
    unseen): for the damage path, the two labellers disagree on whether a flag there would be right."""
    two = second_labels()
    out = set()
    for m in the_set():
        b = two.get(m["sha256"])
        if not b or not b.get("usable"):
            out |= {(m["sha256"], s) for s in WORDS}
            continue
        for s in WORDS:
            if label_pair(m, s) != label_pair({"label": b}, s):
                out.add((m["sha256"], s))
    return out


# ---------------------------------------------------------------- scoring
def label_pair(m: dict, surface: str) -> str:
    """As rooms_photo.score: 'extra' (labelled light at most: a flag is right), 'fits' (moderate or worse: a flag is
    wrong), 'unseen' (the labeller could not judge it, or it is not in the photo: a flag is wrong)."""
    ls = (m["label"].get("surfaces") or {}).get(surface) or {}
    lc = ls.get("condition") if ls.get("visible") in ("yes", "partly") else "cannot_tell"
    return "unseen" if lc in (None, "cannot_tell") else "extra" if lc in LIGHT_AT_MOST else "fits"


def _both(caches: list[dict], key: str, ok) -> bool:
    return all(ok((c.get(key) or {}).get("raw")) for c in caches)


def exists_yes(raw, bar: float = 0.5) -> bool:
    return isinstance(raw, dict) and (raw.get("p") or {}).get("yes", 0.0) >= bar


def zoom_light(raw) -> bool:
    return isinstance(raw, dict) and raw.get("in_crop") != "no" and raw.get("condition") in LIGHT_AT_MOST


def damage_flags(m: dict, caches: list[dict]) -> dict[str, set[str]]:
    d0 = {s for s in WORDS if grade_of(today(m), s) in LIGHT_AT_MOST}
    d1 = set(d1_flags(m))
    d2 = {s for s in d1 if _both(caches, f"{m['sha256']}|{s}|exists", exists_yes)}
    d2s = {s for s in d1 if _both(caches, f"{m['sha256']}|{s}|exists", lambda r: exists_yes(r, 0.9))}
    zoomed = {s for s in d1 if _both(caches, f"{m['sha256']}|{s}|zoom", zoom_light)}
    return {"D0": d0, "D1": d1, "D2": d2, "D2s": d2s, "D3": d2 & zoomed, "Dz": zoomed}


def damage_metrics(members: list[dict], flagger, skip: set | frozenset = frozenset()) -> dict:
    """Track A's condition-path numbers for one arm; `flagger(m)` gives the photo's flagged surfaces; `skip`: the
    (sha256, surface) pairs left out (e.g. where the two blind labels disagree)."""
    from app.eval import rooms_photo as rph
    from app.eval.prereg_rooms import BARS

    by = {p: [0, 0] for p in ("extra", "fits", "unseen")}
    for m in members:
        fl = flagger(m)
        for s in WORDS:
            if (m["sha256"], s) in skip:
                continue
            p = label_pair(m, s)
            by[p][0] += s in fl
            by[p][1] += 1
    flags = sum(v[0] for v in by.values())
    right = by["extra"][0]
    prec = right / flags if flags else None
    low = rph.wilson_low(right, flags)
    fits = by["fits"][0] / by["fits"][1] if by["fits"][1] else None
    unseen_ok = by["unseen"][0] <= max(BARS["unseen_flagged_max_n"], BARS["unseen_flagged_max_share"] * by["unseen"][1])
    return {"flags": flags, "right": right, "precision": prec, "wilson_low": low,
            "found": right / by["extra"][1] if by["extra"][1] else None, "real": by["extra"][1],
            "fits_flagged": by["fits"][0], "fits_n": by["fits"][1], "unseen_flagged": by["unseen"][0],
            "unseen_n": by["unseen"][1],
            "gate": bool(prec is not None and low is not None and prec >= BARS["precision"] and low >= BARS["wilson_low"]
                         and (fits or 0) <= BARS["fits_flagged_max"] and unseen_ok)}


def score_damage(members: list[dict], caches: list[dict]) -> dict:
    return {arm: damage_metrics(members, lambda m, arm=arm: damage_flags(m, caches)[arm])
            for arm in ("D0", "D1", "D2", "D2s", "D3", "Dz")}


def said_grade(kind: str, label: str) -> str:
    """The grade a sentence says (photo_probe.SAY_TRUE / SAY_FALSE and rooms_fresh's subtle one)."""
    if kind == "true":
        return label
    if kind == "clear_false":
        return "heavy" if label in LIGHT_AT_MOST else "none"
    return "moderate" if label in LIGHT_AT_MOST else "light"


def w1_answer(photo: str | None, said: str) -> str:
    if photo not in GRADES:
        return "cannot_tell"
    return "agree" if (photo in LIGHT_AT_MOST) == (said in LIGHT_AT_MOST) else "disagree"


def w2_answer(raw, bar: float) -> str | None:
    if not isinstance(raw, dict) or not raw.get("p"):
        return None
    p = raw["p"]
    if p.get("disagree", 0.0) >= bar:
        return "disagree"
    return "agree" if p.get("agree", 0.0) >= p.get("cannot_tell", 0.0) else "cannot_tell"


def score_words(members: list[dict], gem: dict) -> dict:
    from app.eval import rooms_photo as rph

    answers: dict[str, list[tuple[dict, str | None]]] = {"W0": [], "W1": []}
    answers.update({f"W2@{b}": [] for b in W2_BARS})
    for m in members:
        photo = grade_of(seen_only(today(m)), m["words_surface"])
        for d in words_items(m):
            k = f"{d['sha256']}|{d['surface']}|{d['kind']}"
            raw0 = (gem.get(f"{k}|w0") or {}).get("raw")
            a0 = raw0.get("agrees") if isinstance(raw0, dict) else None
            answers["W0"].append((d, a0 if a0 in ("agree", "disagree") else "cannot_tell" if a0 else None))
            answers["W1"].append((d, w1_answer(photo, said_grade(d["kind"], d["label"]))))
            for b in W2_BARS:
                answers[f"W2@{b}"].append((d, w2_answer((gem.get(f"{k}|w2") or {}).get("raw"), b)))
    out = {}
    for arm, rows in answers.items():
        c = Counter()
        for d, a in rows:
            if a is None:
                c["missing"] += 1
                continue
            c[(d["kind"], a)] += 1
            c[(d["kind"], "n")] += 1
            c[(d["kind"], d["label"], a)] += 1
            c[(d["kind"], d["label"], "n")] += 1
        tn, fn, sn = c[("true", "n")], c[("clear_false", "n")], c[("subtle_false", "n")]
        r = {"missing": c["missing"],
             "true_disagreed": c[("true", "disagree")], "true_n": tn,
             "clear_caught": c[("clear_false", "disagree")], "clear_n": fn,
             "clear_wilson_low": rph.wilson_low(c[("clear_false", "disagree")], fn),
             "subtle_caught": c[("subtle_false", "disagree")], "subtle_n": sn,
             "overstated_light_caught": c[("clear_false", "light", "disagree")],
             "overstated_light_n": c[("clear_false", "light", "n")],
             "overstated_none_caught": c[("clear_false", "none", "disagree")],
             "overstated_none_n": c[("clear_false", "none", "n")],
             "understated_caught": c[("clear_false", "moderate", "disagree")] + c[("clear_false", "heavy", "disagree")],
             "understated_n": c[("clear_false", "moderate", "n")] + c[("clear_false", "heavy", "n")],
             "cannot_tell": sum(v for k, v in c.items() if isinstance(k, tuple) and len(k) == 2 and k[1] == "cannot_tell")}
        r["gate_words_v1"] = bool(tn and fn and r["true_disagreed"] / tn <= 0.05 and r["clear_caught"] / fn >= 0.90
                                  and (r["clear_wilson_low"] or 0) >= 0.80)
        out[arm] = r
    return out


def score() -> dict:
    members = the_set()
    caches = [_load(m) for m in MODELS]
    secs = {m: sorted(v["sec"] for v in _load(m).values() if isinstance(v, dict) and "sec" in v) for m in MODELS}
    calls = {m: {kind: sum(1 for k, v in _load(m).items() if k.endswith(f"|{kind}") and "raw" in v)
                 for kind in ("exists", "box", "zoom", "w0", "w2")} for m in MODELS}
    errors = {m: sum(1 for v in _load(m).values() if "error" in v) for m in MODELS}
    res = {"scored_at": time.strftime("%Y-%m-%d %H:%M:%S %z"), "photos": len(members),
           "by_grade": dict(Counter(m["words_grade"] for m in members)),
           "by_origin": dict(Counter(m["origin"] for m in members)),
           "calls": calls, "errors": errors,
           "median_s": {m: (s[len(s) // 2] if s else None) for m, s in secs.items()},
           "damage": score_damage(members, caches), "words": score_words(members, caches[1])}
    (OUT / "score.json").write_text(json.dumps(res, indent=1, default=str), encoding="utf-8")
    return res


def strict_there(m: dict, caches: list[dict]) -> set[str]:
    return {s for s in WORDS if _both(caches, f"{m['sha256']}|{s}|exists", lambda r: exists_yes(r, 0.9))}


def words_metrics(members: list[dict], answer, skip: set | frozenset = frozenset()) -> dict:
    """The words check for one arm; `answer(m, d)` gives agree / disagree / cannot_tell (None: missing)."""
    from app.eval import rooms_photo as rph

    c = Counter()
    for m in members:
        if (m["sha256"], m["words_surface"]) in skip:
            continue
        for d in words_items(m):
            a = answer(m, d)
            if a is None:
                c["missing"] += 1
                continue
            for k in ((d["kind"],), (d["kind"], d["label"])):
                c[(*k, a)] += 1
                c[(*k, "n")] += 1
    n = {k: c[(k, "n")] for k in ("true", "clear_false", "subtle_false")}
    over_l, over_n = ("clear_false", "light"), ("clear_false", "none")
    return {"missing": c["missing"], "true_disagreed": c[("true", "disagree")], "true_n": n["true"],
            "clear_caught": c[("clear_false", "disagree")], "clear_n": n["clear_false"],
            "clear_wilson_low": rph.wilson_low(c[("clear_false", "disagree")], n["clear_false"]),
            "subtle_caught": c[("subtle_false", "disagree")], "subtle_n": n["subtle_false"],
            "overstated_light_caught": c[(*over_l, "disagree")], "overstated_light_n": c[(*over_l, "n")],
            "overstated_none_caught": c[(*over_n, "disagree")], "overstated_none_n": c[(*over_n, "n")],
            "understated_caught": c[("clear_false", "moderate", "disagree")] + c[("clear_false", "heavy", "disagree")],
            "understated_n": c[("clear_false", "moderate", "n")] + c[("clear_false", "heavy", "n")]}


def score_b() -> dict:
    """B beside today's combination and the strict existence check, on the first labels and, once the second blind
    labels exist, on the surfaces where both labellers agree."""
    members = the_set()
    caches = [_load(m) for m in MODELS]
    gem = caches[1]

    def w0(m, d):
        raw = (gem.get(f"{d['sha256']}|{d['surface']}|{d['kind']}|w0") or {}).get("raw")
        a = raw.get("agrees") if isinstance(raw, dict) else None
        return a if a in ("agree", "disagree") else "cannot_tell" if a else None

    flaggers = {"today": lambda m: damage_flags(m, caches)["D0"], "today+strict": lambda m: damage_flags(m, caches)["D2s"]}
    words = {"today (W0)": w0,
             "look first, today's grade (W1)": lambda m, d: w1_answer(
                 grade_of(seen_only(today(m)), d["surface"]), said_grade(d["kind"], d["label"]))}
    for mode in B_MODES:
        flaggers[f"B-{mode}"] = lambda m, mode=mode: {s for s in WORDS if b_grade(m, s, caches, mode) in LIGHT_AT_MOST}
        flaggers[f"B-{mode}+strict"] = lambda m, mode=mode: ({s for s in WORDS if b_grade(m, s, caches, mode)
                                                             in LIGHT_AT_MOST} & strict_there(m, caches))
        words[f"look first, B-{mode}"] = lambda m, d, mode=mode: w1_answer(
            b_grade(m, d["surface"], caches, mode), said_grade(d["kind"], d["label"]))
    views = {"first labels": frozenset()}
    if list(RELABEL.glob("labels_*.jsonl")):
        views["both labellers agree"] = frozenset(disputed())
    out: dict = {"scored_at": time.strftime("%Y-%m-%d %H:%M:%S %z"), "views": {}}
    for v, skip in views.items():
        out["views"][v] = {"skipped": len(skip),
                           "damage": {k: damage_metrics(members, f, skip) for k, f in flaggers.items()},
                           "words": {k: words_metrics(members, f, skip) for k, f in words.items()}}
    conf = {}
    for mode in ("today",) + B_MODES:
        cm = Counter()
        for m in members:
            for s in WORDS:
                ls = (m["label"].get("surfaces") or {}).get(s) or {}
                if ls.get("visible") in ("yes", "partly") and ls.get("condition") in GRADES:
                    g = (grade_of(seen_only(today(m)), s) if mode == "today" else b_grade(m, s, caches, mode)) or "-"
                    cm[f"{ls['condition']}->{g}"] += 1
        conf[mode] = dict(sorted(cm.items()))
    out["grades_vs_first_labels"] = conf
    (OUT / "score_b.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")
    return out


def show_b(r: dict) -> None:
    for v, d in r["views"].items():
        print(f"== {v} (left out {d['skipped']} surfaces)")
        for k, x in d["damage"].items():
            print(f"  {k:22} right {_pct(x['right'], x['flags']):14} Wilson {x['wilson_low'] or 0:.2f}  found "
                  f"{_pct(x['right'], x['real']):13} fits {x['fits_flagged']}/{x['fits_n']}  unseen "
                  f"{x['unseen_flagged']}/{x['unseen_n']}  gate {x['gate']}")
        for k, x in d["words"].items():
            print(f"  {k:32} true->false {_pct(x['true_disagreed'], x['true_n']):12} clear {_pct(x['clear_caught'], x['clear_n']):12} "
                  f"over-light {_pct(x['overstated_light_caught'], x['overstated_light_n']):11} over-none "
                  f"{_pct(x['overstated_none_caught'], x['overstated_none_n']):11} under {_pct(x['understated_caught'], x['understated_n']):11} "
                  f"subtle {_pct(x['subtle_caught'], x['subtle_n'])}  missing {x['missing']}")
    for mode, cm in r["grades_vs_first_labels"].items():
        print(f"  grades {mode}: {cm}")


def _pct(k, n):
    return f"{k}/{n} ({k / n:.0%})" if n else "-"


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["pick", "run", "run-b", "score", "score-b"])
    ap.add_argument("--model", choices=list(MODELS))
    ap.add_argument("--limit", type=int)
    a = ap.parse_args(argv)
    getattr(sys.stdout, "reconfigure", lambda **_: None)(encoding="utf-8")
    if a.what == "pick":
        pick()
    elif a.what == "run":
        if not a.model:
            sys.exit("--model is needed")
        run(a.model, a.limit)
    elif a.what == "run-b":
        if not a.model:
            sys.exit("--model is needed")
        run_b(a.model, a.limit)
    elif a.what == "score-b":
        show_b(score_b())
    else:
        r = score()
        print(f"{r['photos']} photos {r['by_grade']} {r['by_origin']}; calls {r['calls']}; errors {r['errors']}")
        for arm, d in r["damage"].items():
            print(f"{arm}: right {_pct(d['right'], d['flags'])}, Wilson {d['wilson_low']}, found {_pct(d['right'], d['real'])}, "
                  f"fits {d['fits_flagged']}/{d['fits_n']}, unseen {d['unseen_flagged']}/{d['unseen_n']}, gate {d['gate']}")
        for arm, d in r["words"].items():
            print(f"{arm}: true called false {_pct(d['true_disagreed'], d['true_n'])}, clear caught "
                  f"{_pct(d['clear_caught'], d['clear_n'])} (Wilson {d['clear_wilson_low']}), subtle "
                  f"{_pct(d['subtle_caught'], d['subtle_n'])}, overstated-light {_pct(d['overstated_light_caught'], d['overstated_light_n'])}, "
                  f"overstated-none {_pct(d['overstated_none_caught'], d['overstated_none_n'])}, understated "
                  f"{_pct(d['understated_caught'], d['understated_n'])}, missing {d['missing']}")


if __name__ == "__main__":
    main()
