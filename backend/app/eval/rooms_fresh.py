"""A fresh, never-seen photo set (4 Dec 2026) for two checks chosen on the rooms-v1 dev photos (HANDOFF 60):

  combo-v1  the damage (condition) path with two photo models that must agree: today's reader (qwen3-vl:4b-instruct,
            rp-1) and gemma4:e4b with the look-first prompt plus the rug line (photo_probe rp3), each read twice and
            merged as the reader merges, then merged across models (photo_probe.combine_reads). It passed the bar on
            dev, but the rule was picked after seeing dev, and Track A's held-out photos are spent.
  words-v1  the photo checked against an adjuster's sentence (gemma4:e4b, photo_probe's doc prompt): a true sentence,
            a clear false one, and a subtler false one across the flag line (light-at-most against moderate-or-worse).

The set is built by Track A's own code (rooms_photo.py, frozen): its functions read the module's SRC and OUT when
called, so `fresh()` points them at seed/photos_rooms_fresh and data/eval/rooms_fresh for the call. The screener's and
labeller's instructions are word for word Track A's (only the folders differ). Condition photos only; every photo is
in split "fresh"; none was in any earlier test set. Bars are written before any photo is fetched
(app/eval/prereg_fresh.py), the set is frozen after labelling, and it is scored once.

  python -m app.eval.prereg_fresh plan                     the bars and the rules, before anything else
  python -m app.eval.rooms_fresh fetch                     candidates (licence, size, type checked) and 1280 px copies
  python -m app.eval.rooms_fresh sheets | copies | manifest
  python -m app.eval.rooms_fresh prompts --role screener|labeller --parts N
  python -m app.eval.prereg_fresh freeze                   after the labels, before any score
  python -m app.eval.rooms_fresh read --model qwen3-vl:4b-instruct      today's reader (rp-1), under the GPU lock
  python -m app.eval.rooms_fresh read-rp3 --model gemma4:e4b            the second model (rp3)
  python -m app.eval.rooms_fresh read-words --model gemma4:e4b          the words check
  python -m app.eval.rooms_fresh score                     once: refused unless frozen and unchanged
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from contextlib import contextmanager
from pathlib import Path

from app.config import settings

ROOT = Path(__file__).resolve().parents[2]  # backend/
SRC = ROOT / "seed" / "photos_rooms_fresh"
OUT = settings.data_dir / "eval" / "rooms_fresh"
SPLIT = "fresh"
READER = "qwen3-vl:4b-instruct"
SECOND = "gemma4:e4b"
WORDS_MODEL = "gemma4:e4b"
COMBO = f"combo:{READER}+{SECOND}"
# Track A's condition sources (seed/fetch_photos.py EVAL_SOURCES), its photos left out, plus wider searches, so the
# next files of each source are taken. (set, subject, "cat" | "search", category or query, subcategory depth, most kept)
SOURCES = [
    ("condition", "ceiling", "cat", "Damaged ceilings", 1, 40),
    ("condition", "ceiling", "cat", "Dropped ceilings", 1, 25),
    ("condition", "ceiling", "search", 'ceiling stain OR stained OR "water damage" OR mould OR mold OR sagging', 0, 40),
    ("condition", "wall", "cat", "Peeling paint", 1, 40),
    ("condition", "wall", "search", 'wall interior room "water damage" OR mould OR mold OR damp OR "peeling paint"', 0, 40),
    ("condition", "carpet", "cat", "Fitted carpets", 1, 30),
    ("condition", "carpet", "search", "carpet room interior OR stain OR stained OR wet OR flooded", 0, 40),
    ("condition", "mixed", "cat", "Abandoned interiors", 1, 40),
    ("condition", "mixed", "cat", "Water damage", 1, 30),
    ("condition", "mixed", "search", '"water damage" interior OR room OR flood OR leak', 0, 30),
]
SEARCH_N = 500


@contextmanager
def fresh():
    """Track A's rooms_photo functions, pointed at the fresh set's folders for the call."""
    from app.eval import rooms_photo as rph

    old = rph.SRC, rph.OUT
    rph.SRC, rph.OUT = SRC, OUT
    try:
        yield rph
    finally:
        rph.SRC, rph.OUT = old


# ---------------------------------------------------------------- the photos
def _norm(title: str) -> str:
    t = title.split("/")[-1]
    t = t[5:] if t.lower().startswith("file:") else t
    return re.sub(r"[\s_]+", " ", t).strip().lower()


def used_before() -> tuple[set[str], set[str]]:
    """(titles, Commons SHA-1s) of every photo an earlier set took: Track A's candidates (every one harvested, kept
    or not) and the fixed photo lists of seed/fetch_photos.py."""
    from seed import fetch_photos as fp

    titles, sha1s = set(), set()
    for r in json.loads((fp.EVAL_DEST / "candidates.json").read_text(encoding="utf-8")):
        titles.add(_norm(r["title"]))
        sha1s.add(r["sha1"])
    for lst in (fp.PHOTOS, fp.TRIAGE, fp.CLAIMS, fp.SCOPE, fp.ROOMS):  # row[1]: the Commons file name or path
        for row in lst:
            titles.add(_norm(row[1]))
    return titles, sha1s


def harvest() -> list[dict]:
    """The candidates of SOURCES, each source's files ordered by SHA-1 (a rerun picks the same ones), cut to its cap;
    a file an earlier set or an earlier source took is skipped. -> seed/photos_rooms_fresh/candidates.json"""
    from seed import fetch_photos as fp

    old_titles, old_sha1 = used_before()
    taken, rows, why = set(), [], Counter()
    for set_, subject, kind, name, depth, cap in SOURCES:
        titles = fp._files_in(name, depth) if kind == "cat" else fp._search(name, SEARCH_N)
        titles = [t for t in dict.fromkeys(titles) if t not in taken and not fp.SKIP_TITLE.search(t)]
        before = len(titles)
        titles = [t for t in titles if _norm(t) not in old_titles]
        why["in an earlier set (title)"] += before - len(titles)
        info = fp._info(titles)
        keep = []
        for t in sorted(info, key=lambda t: info[t]["sha1"]):
            ii = info[t]
            r = fp._fit(ii)
            if not r and ii["sha1"] in old_sha1:
                r = "in an earlier set (same file)"
            if not r and ii["sha1"] in {x["sha1"] for x in rows}:
                r = "a copy"
            if r:
                why[r] += 1
                continue
            keep.append(t)
            if len(keep) >= cap:
                break
        for t in keep:
            ii, md = info[t], info[t].get("extmetadata") or {}
            taken.add(t)
            rows.append({"set": set_, "subject": subject, "from": f"{kind}:{name}", "title": t[5:], "sha1": ii["sha1"],
                         "split": SPLIT, "width": ii["width"], "height": ii["height"],
                         "url": ii.get("thumburl") or ii["url"], "source": ii["descriptionurl"],
                         "license": fp.TAG.sub("", (md.get("LicenseShortName") or {}).get("value", "")).strip(),
                         "author": fp.TAG.sub("", (md.get("Artist") or {}).get("value", "")).strip()[:120]})
        print(f"{subject:8s} {kind}:{name[:60]:60s} {len(titles):5d} new, {len(keep):3d} kept", flush=True)
    print("left out:", json.dumps(dict(why)))
    SRC.mkdir(parents=True, exist_ok=True)
    (SRC / "candidates.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    return rows


def fetch() -> None:
    """Harvest once (candidates.json pins the candidates), then download each 1280 px thumbnail, with sources.json and
    ATTRIBUTION.md."""
    from seed import fetch_photos as fp

    f = SRC / "candidates.json"
    rows = json.loads(f.read_text(encoding="utf-8")) if f.exists() else harvest()
    lines = ["# Fresh rooms photo attribution", "",
             ("Openly licensed photos from Wikimedia Commons (thumbnails made by Wikimedia's own resizer, otherwise "
              "unmodified), used only as test inputs (app/eval/rooms_fresh.py). Not photos of any claim property."), "",
             "| File | Title | License | Author | Source |", "|---|---|---|---|---|"]
    for i, r in enumerate(rows):
        r["file"] = f"{r['set']}/fr_{r['sha1'][:12]}.jpg"
        p = SRC / r["file"]
        p.parent.mkdir(parents=True, exist_ok=True)
        if not p.exists():
            try:
                fp._curl(r["url"], p)
            except Exception as e:  # noqa: BLE001  (one download failing leaves that photo out)
                print("skipped", r["title"], repr(e)[:200], flush=True)
                r["file"] = None
                continue
        if i % 25 == 24:
            print(f"  {i + 1}/{len(rows)}", flush=True)
        lines.append(f"| {r['file']} | {r['title']} | {r['license']} | {r['author'].replace('|', '/')} | {r['source']} |")
    got = [r for r in rows if r.get("file")]
    (SRC / "sources.json").write_text(json.dumps(got, indent=1, ensure_ascii=False), encoding="utf-8")
    (SRC / "ATTRIBUTION.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(got)} of {len(rows)} candidates -> {SRC}")


# ---------------------------------------------------------------- the words check
def words_items(members: list[dict]) -> list[dict]:
    """One visible, graded surface per usable photo (its subject when graded, else the first in name order), said
    three ways: true, clearly false, and subtly false (one step across the flag line: moderate damage said of a surface
    with light damage at most, light staining said of a moderately or heavily damaged one)."""
    from app.eval import photo_probe as pp

    out = []
    for m in members:
        seen = {s: v["condition"] for s, v in (m["label"].get("surfaces") or {}).items()
                if v.get("visible") in ("yes", "partly") and v.get("condition") in pp.GRADES}
        s = m["subject"] if m["subject"] in seen else next(iter(sorted(seen)), None)
        if s is None:
            continue
        g = seen[s]
        subtle = pp.SAY_TRUE["moderate"] if g in ("none", "light") else pp.SAY_TRUE["light"]
        for kind, say in (("true", pp.SAY_TRUE[g]), ("clear_false", pp.SAY_FALSE[g]), ("subtle_false", subtle)):
            out.append({"sha256": m["sha256"], "file": m["file"], "surface": s, "label": g, "kind": kind,
                        "say": say.format(s=pp.WORDS[s])})
    return out


def read_words(model: str = WORDS_MODEL, limit: int | None = None) -> dict:
    from app import gpu_lock
    from app.eval import photo_probe as pp
    from app.vision import providers
    from app.vision.tasks import room_photo as rp

    with fresh() as rph:
        f = OUT / "reads" / f"{pp._slug(model)}_words.json"
        cache = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
        items = words_items(rph.members(SPLIT, "condition"))
        todo = [d for d in items if f"{d['sha256']}|{d['surface']}|{d['kind']}" not in cache][:limit]
        print(f"{len(todo)} words checks to make with {model}", flush=True)
        t0 = time.time()
        with gpu_lock.hold(f"rooms-fresh words {model}"):
            try:
                for i, d in enumerate(todo):
                    img = rp.images((SRC / d["file"]).read_bytes())[0]
                    try:
                        out, meta = providers.chat_json(model=model, system=rp.SYSTEM, prompt=pp.prompt_doc(d["say"], d["surface"]),
                                                        schema=pp.schema_doc(), images=[img], task="room_photo",
                                                        num_predict=200)
                        row = {"raw": out, "sec": round(float(meta.get("latency_s") or 0), 2)}
                    except Exception as e:  # noqa: BLE001
                        row = {"error": repr(e)[:300]}
                    cache[f"{d['sha256']}|{d['surface']}|{d['kind']}"] = row
                    if i % 10 == 9 or i == len(todo) - 1:
                        f.parent.mkdir(parents=True, exist_ok=True)
                        f.write_text(json.dumps(cache), encoding="utf-8")
                        print(f"  {i + 1}/{len(todo)}  {time.time() - t0:.0f} s", flush=True)
            finally:
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(json.dumps(cache), encoding="utf-8")
                providers.release(model)
    return cache


def score_words(items: list[dict], cache: dict) -> dict:
    """Per kind: how often the model disagreed (caught a false sentence, or a false alarm on a true one), agreed, or
    could not tell; the gate is the plan's (prereg_fresh.WORDS_BARS)."""
    from app.eval import prereg_fresh as pf
    from app.eval import rooms_photo as rph

    c, secs = Counter(), []
    for d in items:
        row = cache.get(f"{d['sha256']}|{d['surface']}|{d['kind']}")
        if not row or not isinstance(row.get("raw"), dict):
            c[f"{d['kind']}_missing"] += 1
            continue
        secs.append(row["sec"])
        a = row["raw"].get("agrees")
        c[f"{d['kind']}_n"] += 1
        c[f"{d['kind']}_{a if a in ('agree', 'disagree') else 'cannot_tell'}"] += 1
    b = pf.WORDS_BARS
    tn, fn, sn = c["true_n"], c["clear_false_n"], c["subtle_false_n"]
    true_dis = c["true_disagree"] / tn if tn else None
    caught = c["clear_false_disagree"] / fn if fn else None
    low = rph.wilson_low(c["clear_false_disagree"], fn)
    return {"photos": tn, "median_s": sorted(secs)[len(secs) // 2] if secs else None,
            "missing": sum(v for k, v in c.items() if k.endswith("_missing")),
            "true": {"n": tn, "agreed": c["true_agree"], "disagreed": c["true_disagree"], "cannot_tell": c["true_cannot_tell"]},
            "clear_false": {"n": fn, "caught": c["clear_false_disagree"], "agreed": c["clear_false_agree"],
                            "cannot_tell": c["clear_false_cannot_tell"]},
            "subtle_false": {"n": sn, "caught": c["subtle_false_disagree"], "agreed": c["subtle_false_agree"],
                             "cannot_tell": c["subtle_false_cannot_tell"]},
            "true_disagreed_share": true_dis, "clear_false_caught_share": caught, "clear_false_caught_wilson_low": low,
            "gate": bool(true_dis is not None and caught is not None and true_dis <= b["true_disagreed_max"]
                         and caught >= b["clear_false_caught_min"] and low >= b["clear_false_caught_wilson_low_min"])}


# ---------------------------------------------------------------- reads and the one score
def read_reader(model: str = READER, limit: int | None = None) -> None:
    with fresh() as rph:
        rph.read(SPLIT, model, limit=limit, sets=("condition",))


def read_second(model: str = SECOND, limit: int | None = None) -> None:
    from app.eval import photo_probe as pp

    with fresh() as rph:
        pp.run_dev(model, limit, split=SPLIT, cache_file=rph.cache_path(f"{model}+rp3"), sets=("condition",))


def combine() -> dict:
    """The two models' reads merged photo by photo (photo_probe.combine_reads) into the combo's own cache."""
    from app.eval import photo_probe as pp

    with fresh() as rph:
        a = json.loads(rph.cache_path(READER).read_text(encoding="utf-8"))
        b = json.loads(rph.cache_path(f"{SECOND}+rp3").read_text(encoding="utf-8"))
        combo = {}
        for m in rph.members(SPLIT, "condition"):
            x, y = a.get(m["sha256"]), b.get(m["sha256"])
            if x and y and "content" in x and "content" in y:
                combo[m["sha256"]] = {"content": pp.combine_reads(x["content"], y["content"]), "file": m["file"],
                                      "meta": {"latency_s": float(x["meta"]["latency_s"]) + float(y["meta"]["latency_s"])}}
        rph.cache_path(COMBO).write_text(json.dumps(combo), encoding="utf-8")
        return combo


def score() -> dict:
    """The one score: refused unless the set is frozen and nothing frozen changed, and only once. The gate decides on
    the combo's condition path; each model alone and the words check are reported beside it."""
    from app.eval import prereg_fresh as pf

    pf.guard()
    combine()
    with fresh() as rph:
        res = {"scored_at": time.strftime("%Y-%m-%d %H:%M:%S %z"),
               "combo": rph.score(SPLIT, COMBO), "reader": rph.score(SPLIT, READER),
               "second": rph.score(SPLIT, f"{SECOND}+rp3")}
        from app.eval import photo_probe as pp

        wf = OUT / "reads" / f"{pp._slug(WORDS_MODEL)}_words.json"
        res["words"] = score_words(words_items(rph.members(SPLIT, "condition")),
                                   json.loads(wf.read_text(encoding="utf-8")) if wf.exists() else {})
    slim = {k: v for k, v in res.items() if k != "scored_at"}
    for k in ("combo", "reader", "second"):
        slim[k] = {x: slim[k][x] for x in ("photos", "missing_reads", "median_s", "condition_path")}
    (OUT / "score_fresh.json").write_text(json.dumps({"scored_at": res["scored_at"], **slim}, indent=1, default=str),
                                          encoding="utf-8")
    pf.mark_scored()
    return res


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["fetch", "sheets", "prompts", "recheck", "copies", "manifest", "read", "read-rp3",
                                     "read-words", "score"])
    ap.add_argument("--role", choices=["screener", "labeller"])
    ap.add_argument("--parts", type=int, default=2)
    ap.add_argument("--answers")
    ap.add_argument("--model")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args(argv)
    getattr(sys.stdout, "reconfigure", lambda **_: None)(encoding="utf-8")
    if a.what == "fetch":
        fetch()
    elif a.what in ("sheets", "copies", "manifest"):
        with fresh() as rph:
            getattr(rph, a.what)()
    elif a.what == "recheck":
        with fresh() as rph:
            rph.recheck(a.answers)
    elif a.what == "prompts":
        with fresh() as rph:
            rph.prompts(a.role, a.parts)
    elif a.what == "read":
        read_reader(a.model or READER, a.limit)
    elif a.what == "read-rp3":
        read_second(a.model or SECOND, a.limit)
    elif a.what == "read-words":
        read_words(a.model or WORDS_MODEL, a.limit)
    else:
        r = score()
        for k in ("combo", "reader", "second"):
            g = r[k]["condition_path"] or {}
            print(k, json.dumps({x: g.get(x) for x in ("pairs", "flags", "right", "precision", "wilson_low",
                                                        "fits_flagged", "unseen_flagged", "gate")}))
        print("words", json.dumps({x: r["words"][x] for x in ("true", "clear_false", "subtle_false",
                                                              "clear_false_caught_wilson_low", "gate")}))


if __name__ == "__main__":
    main()
