"""Photo-to-log pairing v2 eval (dev design 6 Dec; plan frozen in data/eval/context_v1/prereg_pairing_v2.json).

v1 (photo_pairing.py) shows the photo model the whole log and asks which entry is about the photo's scene. Its errors
are confident ones: an entry written with the wrong condition loses to another entry whose condition words fit the
picture, and a photo with no entry goes to a similar scene. v2 splits the question in two:

1. describe: the photo model says where the photo was taken and what is in view, without seeing the log (the file's
   words stay out of the photo prompt, gate G14's spirit), and without judging condition;
2. match: that description is matched to the entries by text only, on the place and the things an entry names:
   V2-emb   bge-m3 cosine, entries and description reduced to scene words (condition words taken out);
   V2-txt   the text model answers one multiple-choice probe (entries as written, told to ignore condition);
   V2-txt-scene  the same probe on scene words only.
Also scored: V1-assign (v1's probabilities, one global one-to-one assignment per log) and V2-agree (product of v1's and
the better text variant's probabilities). Same logs, seeds, bars and one-entry-one-photo rule as v1, so runs compare.

    python -m app.eval.photo_pairing_v2 collect --split dev                 # describe + match (GPU, takes its turn)
    python -m app.eval.photo_pairing_v2 table --split dev                   # fit every variant on dev, compare
    python -m app.eval.photo_pairing_v2 freeze --variant V1-assign          # write its dev fit
    python -m app.eval.photo_pairing_v2 test --variant ... --th <fit.json>  # score the held-out split once

Result (6 Dec): V1-assign and V2-agree passed on dev; V1-assign was chosen (the plan's tie-break) and passed the
held-out split once at 13:28 (pairing2_heldout_V1-assign.json). That split is spent: the commands refuse --split test.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
from pathlib import Path

from app.eval import photo_pairing as v1

OUT = v1.OUT
VLM = "qwen3-vl:4b-instruct"  # v1's better model (top answer right 72/98 vs 64/98)
TEXT = "qwen3.5:9b"
NONE = "none"

DESCRIBE_SYSTEM = "You describe photos for a property claim file. You answer in JSON."
DESCRIBE_PROMPT = (
    "Describe where this photo was taken and what is in it, so it can be matched to a written list later.\n"
    "place: the kind of place, room or part of a building (for example: office lobby, bedroom, kitchen, roof, "
    "street front, elevator car, stairwell, a close-up of a label or a page).\n"
    "things: the main objects and building parts in view, most prominent first, 3 to 8 short names (for example: "
    "ceiling tiles, window frame, brick wall, sofa, breaker panel, elevator doors).\n"
    "Name things only. Do not say whether anything is damaged, wet, stained, burnt, broken or intact.")
DESCRIBE_SCHEMA = {"type": "object", "properties": {"place": {"type": "string"},
                                                     "things": {"type": "array", "items": {"type": "string"}}},
                   "required": ["place", "things"]}

# words about damage or condition, never about the place or the thing (a fixed list of claim vocabulary; "light",
# "sign" and "fire" are left in: they name things too, a light panel, a lobby sign, a fire door)
_COND = r"""water|wet|damp|moist(?:ure)?|flood(?:ed|ing)?|standing|pool(?:ed|ing)?|leak(?:s|ed|ing|age)?|
damage[ds]?|damaging|stain(?:s|ed|ing)?|mou?ld(?:y|ing)?|mildew|growth|rot(?:s|ted|ten|ting)?|decay(?:ed)?|soot(?:y)?|
smoke[d]?|smoky|burn(?:t|ed|s|ing)?|charr(?:ed|ing)|scorch(?:ed|ing)?|melt(?:ed|ing)?|heat|blister(?:ed|ing|s)?|
peel(?:ed|ing)?|crack(?:s|ed|ing)?|broken|break(?:s|age)?|shatter(?:ed|ing)?|smashed|missing|collaps(?:e|ed|ing)|
fallen|sag(?:s|ged|ging)?|holes?|dent(?:s|ed)?|rust(?:y|ed)?|corro(?:sion|ded)|intact|undamaged|unaffected|
sound|clean|dry|dried|condition|visible|visibly|apparent|obvious|evident|evidence|no|not|none|without|any|
severe|severely|moderate|moderately|minor|slight|slightly|heavy|heavily|extensive|significant|large|small|
cover(?:s|ed|ing)?|spread(?:s|ing)?|most|part|area|discolou?r(?:ed|ation)|warp(?:ed|ing)?|swell(?:ing)?|swollen|
debris|bulg(?:e|ed|ing)|torn|tear|loose|lifted|exposed|affected|impact|hail|wind|storm|ash|spot(?:s|ted|ting)?"""
_COND_RE = re.compile(r"\b(?:" + re.sub(r"\s+", "", _COND) + r")\b", re.I)
_FILL_RE = re.compile(r"\b(?:is|are|was|were|be|been|has|have|had|shows?|showing|appears?|seen|there|signs of|"
                      r"by|from|of|to|on|at|in|along|around|over|with|and|the|a|an)\b", re.I)


def scene_words(t: str) -> str:
    """A text reduced to the place and the things it names ("No visible water damage to the office ceiling." ->
    "office ceiling")."""
    s = re.sub(r"\b(?:image|photo|picture|p)[\s-]*\d+\b", " ", t, flags=re.I)  # "(Image 7)": a number v1 left in
    s = re.sub(r"\b(?:fire|storm|wind|hail)[\s-]+damage[ds]?\b", " ", s, flags=re.I)  # "Fire damage to the roof"
    s = _COND_RE.sub(" ", s)
    s = _FILL_RE.sub(" ", s)
    s = re.sub(r"[^\w\s/]|(?<!\w)-|-(?!\w)", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s or t


def desc_text(d: dict, scene: bool = False) -> str:
    if d.get("hand"):
        return scene_words(d["hand"]) if scene else d["hand"]
    place, things = (d.get("place") or "").strip(), [x.strip() for x in d.get("things") or [] if x.strip()]
    if scene:
        place, things = scene_words(place), [scene_words(x) for x in things]
    return f"{place}; in view: {', '.join(things)}" if things else place


def match_question(desc: str, entries: list[str]) -> tuple[str, list[str]]:
    """The text model's question: which entry is about the described place and things (never about condition)."""
    letters = list(v1.LETTERS[:len(entries)])
    listed = "\n".join(f"{k}. {t}" for k, t in zip(letters, entries))
    prompt = ("A photo from a property claim file was described by someone who did not see the file's photo log:\n"
              f"{desc}\n\n"
              "These are the entries of the claim file's photo log. Each entry is about one photo, but the log does "
              "not say which, and an entry can be wrong about the damage or condition it describes: judge only the "
              "place and the things an entry is about, never the damage or condition.\n\n"
              f"{listed}\n\n"
              "Which entry is about this photo's place and things? Answer with its letter. If no entry is about this "
              "place and these things, answer none.")
    return prompt, letters + [NONE]


def _mod(split: str):
    return __import__(f"app.eval.{'photo_texts' if split == 'dev' else 'photo_texts_test'}", fromlist=["PHOTOS"])


def _seed(split: str) -> int:
    return 7 if split == "dev" else 20261206


def _slug(m: str) -> str:
    return m.replace(":", "_").replace("/", "_")


def _path(kind: str, split: str, model: str) -> Path:
    return OUT / f"pairing2_{kind}_{split}_{_slug(model)}.json"


def _row(lg: dict, q: dict, **kw) -> dict:
    return {"log": lg["log"], "photo": q["photo"], "expect": q["expect"],
            "false_entry": next((e["false"] for e in lg["entries"] if e["id"] == q["expect"]), None),
            "n": len(lg["entries"]), **kw}


# ---------------------------------------------------------------- collect (GPU)
def describe(split: str, vlm: str = VLM) -> dict:
    """photo -> {"place", "things", "seconds"}: one call per photo, cached (a photo is described once, whatever log)."""
    from app.services.photolog import SIDE
    from app.vision.document import image_for_model
    from app.vision.providers.ollama import OllamaProvider

    path = _path("desc", split, vlm)
    have = json.loads(path.read_text(encoding="utf-8"))["photos"] if path.exists() else {}
    mod, prov = _mod(split), OllamaProvider()
    photos = sorted({q["photo"] for lg in v1.make_logs(mod, _seed(split)) for q in lg["queries"]})
    for i, p in enumerate(photos):
        if p in have:
            continue
        data, _, _ = image_for_model((v1.SEED_DIR / mod.PHOTOS[p][0] / p).read_bytes(), SIDE)
        d, m = prov.chat_json(model=vlm, system=DESCRIBE_SYSTEM, prompt=DESCRIBE_PROMPT, schema=DESCRIBE_SCHEMA,
                              images=[data], task="photo_describe", num_predict=200)
        have[p] = {"place": d.get("place"), "things": d.get("things"), "seconds": m.get("seconds") or m.get("total_s")}
        print(f"{i + 1:3d}/{len(photos)} {p[:34]:34} {desc_text(have[p])[:90]}", flush=True)
        path.write_text(json.dumps({"split": split, "model": vlm, "prompt": DESCRIBE_PROMPT, "photos": have}, indent=1),
                        encoding="utf-8")
    return have


def match_text(split: str, desc: dict, *, scene: bool, model: str = TEXT, tag: str = "") -> Path:
    from app.vision.providers.ollama import OllamaProvider

    kind = ("txtscene" if scene else "txt") + tag
    path = _path(kind, split, model)
    if path.exists():
        return path
    prov, logs, rows, t0 = OllamaProvider(), v1.make_logs(_mod(split), _seed(split)), [], time.time()
    for lg in logs:
        entries = [scene_words(e["text"]) if scene else e["text"] for e in lg["entries"]]
        for q in lg["queries"]:
            prompt, options = match_question(desc_text(desc[q["photo"]], scene), entries)
            d, m = prov.probe(model=model, prompt=prompt, options=options, task="photo_pairing_match")
            rows.append(_row(lg, q, answer=d["answer"], p=d["p"], seconds=m.get("seconds") or m.get("total_s")))
            print(f"{len(rows):3d} {kind} {lg['log']} {q['photo'][:30]:30} expect {q['expect']} got {d['answer']} "
                  f"p={max(d['p'].values()) if d['p'] else 0:.2f}", flush=True)
    path.write_text(json.dumps({"split": split, "model": model, "scene": scene, "logs": logs, "rows": rows,
                                "minutes": round((time.time() - t0) / 60, 1)}, indent=1), encoding="utf-8")
    return path


def match_emb(split: str, desc: dict, tag: str = "") -> Path:
    """bge-m3 cosine between the description and each entry, both in scene words (CPU, no GPU turn)."""
    from app.vision.providers.ollama import OllamaProvider

    path = _path("emb" + tag, split, "bge-m3")
    prov, logs = OllamaProvider(), v1.make_logs(_mod(split), _seed(split))
    texts = sorted({scene_words(e["text"]) for lg in logs for e in lg["entries"]}
                   | {desc_text(desc[q["photo"]], True) for lg in logs for q in lg["queries"]})
    vec = dict(zip(texts, prov.embed(texts)))

    def cos(a, b):
        return sum(x * y for x, y in zip(a, b)) / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))

    rows = []
    for lg in logs:
        for q in lg["queries"]:
            dv = vec[desc_text(desc[q["photo"]], True)]
            p = {e["id"]: round(cos(dv, vec[scene_words(e["text"])]), 4) for e in lg["entries"]}
            rows.append(_row(lg, q, answer=max(p, key=p.get), p=p))
    path.write_text(json.dumps({"split": split, "model": "bge-m3", "logs": logs, "rows": rows}, indent=1), encoding="utf-8")
    return path


# ---------------------------------------------------------------- variants built from stored rows (CPU)
def assign_rows(rows: list[dict]) -> list[dict]:
    """V1-assign: per log one global one-to-one assignment (max total log p; each photo may take 'none'). Each row's
    p keeps only its assigned option, so score()'s bars read it: p_min on its probability, margin on the assignment's
    own margin (how much worse, in probability of the pair, the best assignment without that pair is: exp(-delta))."""
    import numpy as np
    from scipy.optimize import linear_sum_assignment

    out = [dict(r) for r in rows]
    by_log: dict[str, list[int]] = {}
    for i, r in enumerate(rows):
        by_log.setdefault(r["log"], []).append(i)
    for idx in by_log.values():
        letters = sorted({k for i in idx for k in (rows[i]["p"] or {}) if k != NONE})
        n, m = len(idx), len(letters)
        cost = np.full((n, m + n), 50.0)
        for a, i in enumerate(idx):
            p = rows[i]["p"] or {}
            for b, k in enumerate(letters):
                cost[a, b] = -math.log(max(p.get(k, 0.0), 1e-9))
            cost[a, m:] = -math.log(max(p.get(NONE, 0.0), 1e-9))

        def solve(c):
            ri, ci = linear_sum_assignment(c)
            return dict(zip(ri, ci)), c[ri, ci].sum()

        best, total = solve(cost)
        for a, i in enumerate(idx):
            b = best[a]
            if b >= m:
                out[i]["p"] = {NONE: 1.0}
                continue
            c2 = cost.copy()
            c2[a, b] = 1e6
            _, t2 = solve(c2)
            k = letters[b]
            pk = (rows[i]["p"] or {}).get(k, 0.0)
            # the second option score() compares against: the pair's probability scaled by how much the best
            # assignment without it loses (delta in nats): margin = pk - pk*exp(-delta)
            out[i]["p"] = {k: pk, "_alt": pk * math.exp(-(t2 - total))}
    return out


def agree_rows(a: list[dict], b: list[dict]) -> list[dict]:
    """V2-agree: per option the geometric mean of the two probabilities, renormalised (product of experts)."""
    out = []
    for ra, rb in zip(a, b):
        assert (ra["log"], ra["photo"]) == (rb["log"], rb["photo"])
        pa, pb = ra["p"] or {}, rb["p"] or {}
        g = {k: math.sqrt(pa.get(k, 0.0) * pb.get(k, 0.0)) for k in set(pa) | set(pb)}
        z = sum(g.values()) or 1.0
        out.append({**ra, "p": {k: v / z for k, v in g.items()}})
    return out


# ---------------------------------------------------------------- fit and compare
EMB_GRID = ([x / 100 for x in range(30, 92, 2)], [x / 100 for x in range(0, 21)])


def fit(rows: list[dict], grid=None) -> dict:
    """photo_pairing.fit's rule (most S2 coverage among the bars passing S1 and S3; ties to the stricter bar), on any
    grid; also the best near miss (the most precise bar meeting S3 with coverage >= 0.6), to say how far it fell."""
    if grid is None:
        return v1.fit(rows) or {}
    best = None
    for p_min in grid[0]:
        for margin in grid[1]:
            s = v1.score(rows, p_min, margin)
            b = v1.bars(s)
            if b["S1"] and b["S3"]:
                key = (s["S2_coverage"] or 0, p_min, margin)
                if best is None or key > best[0]:
                    best = (key, {"P_MIN": p_min, "MARGIN": margin, "dev": s})
    return best[1] if best else {}


def near_miss(rows: list[dict], grid=None) -> dict:
    g = grid or ([x / 100 for x in range(30, 100, 5)], [x / 100 for x in range(0, 60, 5)])
    best = None
    for p_min in g[0]:
        for margin in g[1]:
            s = v1.score(rows, p_min, margin)
            if (s["S2_coverage"] or 0) < 0.6 or not s["suggestions"]:
                continue
            key = (s["wilson_lb"], -(s["S3_no_entry_suggested"] or 0), s["S2_coverage"])
            if best is None or key > best[0]:
                best = (key, {"P_MIN": p_min, "MARGIN": margin, **s, "bars": v1.bars(s)})
    return best[1] if best else {}


def variants(split: str) -> dict[str, tuple[list[dict], object]]:
    """name -> (rows, grid) for every variant whose rows exist."""
    def rows_of(p: Path):
        return json.loads(p.read_text(encoding="utf-8"))["rows"] if p.exists() else None

    out: dict[str, tuple[list[dict], object]] = {}
    base = rows_of(OUT / f"pairing_{split}_{_slug(VLM)}.json")
    if base:
        out["V1"] = (base, None)
        out["V1-assign"] = (assign_rows(base), None)
    emb = rows_of(_path("emb", split, "bge-m3"))
    if emb:
        out["V2-emb"] = (emb, EMB_GRID)
    txt, txs = rows_of(_path("txt", split, TEXT)), rows_of(_path("txtscene", split, TEXT))
    if txt:
        out["V2-txt"] = (txt, None)
    if txs:
        out["V2-txt-scene"] = (txs, None)
    better = None
    if txt or txs:
        better = max([("V2-txt", txt), ("V2-txt-scene", txs)], key=lambda x: _top1(x[1]) if x[1] else -1)
        if base and better[1]:
            out[f"V2-agree ({better[0]})"] = (agree_rows(base, better[1]), None)
    for kind, label, grid in (("emb-hand", "V2-emb [hand desc, diagnostic]", EMB_GRID),
                              ("txtscene-hand", "V2-txt-scene [hand desc, diagnostic]", None)):
        r = rows_of(_path(kind, split, "bge-m3" if kind.startswith("emb") else TEXT))
        if r:
            out[label] = (r, grid)
    return out


def _top1(rows: list[dict]) -> int:
    return sum(max((r["p"] or {NONE: 1}).items(), key=lambda x: x[1])[0] == (r["expect"] or NONE) for r in rows)


def table(split: str) -> dict:
    res = {}
    for name, (rows, grid) in variants(split).items():
        f = fit(rows, grid)
        res[name] = {"top1_right": f"{_top1(rows)}/{len(rows)}", "fit": f or None,
                     "passes": bool(f and v1.bars(f["dev"])["S2"]), "near_miss": None if f else near_miss(rows, grid)}
    return res


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["collect", "hand", "table", "freeze", "test"])
    ap.add_argument("--split", choices=["dev", "test"], default="dev")
    ap.add_argument("--variant", default=None)
    ap.add_argument("--th", default=None)
    a = ap.parse_args(argv)
    spent = sorted(OUT.glob("pairing2_heldout_*.json"))
    if (a.split == "test" or a.cmd == "test") and spent:  # `test` reads the held-out answers whatever --split says
        sys.exit(f"the held-out split was scored once for v2 ({spent[0].name}); another variant needs a fresh "
                 "never-seen set, not a second look at this one")
    if a.cmd == "collect":
        if a.split == "test" and not a.variant:
            sys.exit("the held-out split is collected for the chosen variant only: pass --variant")
        from app import gpu_lock

        with gpu_lock.hold(f"pairing v2 {a.split} ({a.variant or 'all variants'})"):
            if (a.variant or "").startswith("V2-agree") or a.variant == "V1-assign":
                base = OUT / f"pairing_{a.split}_{_slug(VLM)}.json"
                if not base.exists():  # v1's own questions on this split, collected only (photo_pairing.collect)
                    v1.collect(a.split, VLM, _seed(a.split), 2)
            desc = describe(a.split)
            if a.variant in (None, "V2-emb"):
                match_emb(a.split, desc)
            if a.variant in (None, "V2-txt", "V2-agree (V2-txt)"):
                match_text(a.split, desc, scene=False)
            if a.variant in (None, "V2-txt-scene", "V2-agree (V2-txt-scene)"):
                match_text(a.split, desc, scene=True)
        return
    if a.cmd == "hand":  # diagnostic, dev only: the matchers fed the hand-written photo descriptions
        if a.split != "dev":
            sys.exit("diagnostic runs on dev only")
        from app import gpu_lock

        hand = {p: {"hand": w} for p, (_, w) in _mod("dev").PHOTOS.items()}
        match_emb("dev", hand, tag="-hand")
        with gpu_lock.hold("pairing v2 dev (hand descriptions, diagnostic)"):
            match_text("dev", hand, scene=True, tag="-hand")
        return
    if a.cmd == "table":
        print(json.dumps(table(a.split), indent=1))
        return
    if a.cmd == "freeze":
        rows, grid = variants("dev")[a.variant]
        f = fit(rows, grid)
        if not f or not v1.bars(f["dev"])["S2"]:
            sys.exit(f"{a.variant} does not pass S1+S3+S2 on dev: nothing to freeze")
        f.update(variant=a.variant, fitted_on="dev (seed 7, 2 rounds)", frozen_at=time.strftime("%Y-%m-%d %H:%M"))
        p = OUT / f"pairing2_fit_{_slug(a.variant.split(' ')[0])}.json"
        p.write_text(json.dumps(f, indent=1), encoding="utf-8")
        print(p, json.dumps(f, indent=1))
        return
    if a.cmd == "test":
        if not a.th or not a.variant:
            sys.exit("the held-out split is scored once, with thresholds fitted on dev: pass --variant and --th")
        th = json.loads(Path(a.th).read_text(encoding="utf-8"))
        if th.get("variant") != a.variant:
            sys.exit(f"the fit file is for {th.get('variant')!r}, not {a.variant!r}")
        out = OUT / f"pairing2_heldout_{_slug(a.variant.split(' ')[0])}.json"

        def rows_of(p: Path):
            return json.loads(p.read_text(encoding="utf-8"))["rows"]

        # only the frozen variant's rows are built from the held-out answers (never variants(), which compares)
        if a.variant == "V2-agree (V2-txt-scene)":
            rows = agree_rows(rows_of(OUT / f"pairing_test_{_slug(VLM)}.json"), rows_of(_path("txtscene", "test", TEXT)))
        elif a.variant == "V1-assign":
            rows = assign_rows(rows_of(OUT / f"pairing_test_{_slug(VLM)}.json"))
        else:
            sys.exit(f"no held-out recipe for {a.variant!r}")
        s = v1.score(rows, th["P_MIN"], th["MARGIN"])
        res = {"variant": a.variant, **s, "bars": v1.bars(s), "th": {"P_MIN": th["P_MIN"], "MARGIN": th["MARGIN"]},
               "fit_file": Path(a.th).name, "scored_at": time.strftime("%Y-%m-%d %H:%M")}
        out.write_text(json.dumps(res, indent=1), encoding="utf-8")
        print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
