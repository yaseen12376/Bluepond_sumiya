"""Photo-to-log pairing eval (context-v1 part D; H4 in data/eval/context_v1/prereg.json, frozen 6 Dec 10:36).

A claim file's photo log describes its photos ("P-01: Water stain on the living room ceiling"), but uploaded photos are
often named by content, so nothing says which photo is P-01. The app asks the photo model one multiple-choice question
per unnumbered photo: which log entry is about this photo's scene, or none (provider.probe: the answer is read from the
option probabilities, code sets the bar). It only suggests; a reviewer confirms (the user's choice, 6 Dec).

The logs here are made from the hand-labelled photo texts (photo_texts.py = dev, photo_texts_test.py = held-out):
6-9 entries from the photos' true captions or report sentences (photo numbers stripped), 1-2 of them for photos that
are not uploaded, and about one entry in four written with the photo's false text (same subject, wrong condition: the
right entry is still that one). Each log is asked about its uploaded photos and 1-2 photos it has no entry for.

    python -m app.eval.photo_pairing --split dev --model qwen3-vl:4b-instruct          # collect (GPU, takes its turn)
    python -m app.eval.photo_pairing --split dev --model ... --fit                      # fit P_MIN, MARGIN on dev
    python -m app.eval.photo_pairing --split test --model ... --th <fit.json>           # score the held-out split once
"""
from __future__ import annotations

import argparse
import json
import math
import random
import re
import string
import sys
import time
from pathlib import Path

SEED_DIR = Path(__file__).resolve().parents[2] / "seed"
OUT = Path(__file__).resolve().parents[2] / "data" / "eval" / "context_v1"
LETTERS = string.ascii_uppercase[:12]  # A..L, never N (the "none" option begins with n)

_PREFIX = re.compile(r"^\s*(?:photo|picture|image|p)[\s-]*\d+\s*[:.\-]\s*", re.I)
_PAREN = re.compile(r"\s*\((?:see\s+)?(?:photos?|pictures?|p)[\s-]*\d+(?:\s*(?:,|and|&|-)\s*\d+)*\)", re.I)
_INLINE = re.compile(r"\b(?:photos?|pictures?)\s+\d+(?:\s*(?:,|and|&)\s*\d+)*", re.I)


def entry_text(t: str) -> str:
    """A text as a photo-log entry: its photo number taken out ("Photo 1: Elevator doors ..." -> "Elevator doors ...")."""
    t = _PREFIX.sub("", t)
    t = _PAREN.sub("", t)
    t = _INLINE.sub("the photo", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:1].upper() + t[1:]


def texts_of(mod) -> dict[str, dict[str, list[str]]]:
    """photo -> {"true": [...], "false": [...]}: captions first, then report sentences and damage rows."""
    order = {"caption": 0, "damage_item": 1, "report": 2}
    out: dict[str, dict[str, list[str]]] = {}
    for photo, kind, text, label in sorted(mod.TEXTS, key=lambda x: order.get(x[1], 3)):
        if label in ("true", "false"):
            out.setdefault(photo, {"true": [], "false": []})[label].append(entry_text(text))
    return out


def make_logs(mod, seed: int, rounds: int = 2) -> list[dict]:
    rng = random.Random(seed)
    tx = texts_of(mod)
    photos = sorted(p for p in mod.PHOTOS if tx.get(p, {}).get("true"))
    logs = []
    for r in range(rounds):
        order = photos[:]
        rng.shuffle(order)
        chunks, i = [], 0
        while i < len(order):
            n = rng.randint(6, 9)
            chunks.append(order[i:i + n])
            i += n
        if len(chunks) > 1 and len(chunks[-1]) < 4:  # a short tail joins the chunk before it
            chunks[-2] += chunks.pop()
        for ci, chunk in enumerate(chunks):
            k_absent = rng.randint(1, 2)
            absent = set(rng.sample(chunk, min(k_absent, len(chunk) - 3)))
            others = [p for p in photos if p not in chunk]
            extra = rng.sample(others, min(rng.randint(1, 2), len(others)))
            entries = []
            for p in chunk:
                false = bool(tx[p]["false"]) and rng.random() < 0.25
                entries.append({"photo": p, "text": rng.choice(tx[p]["false" if false else "true"][:2]), "false": false})
            rng.shuffle(entries)
            for j, e in enumerate(entries):
                e["id"] = LETTERS[j]
            queries = [{"photo": p, "expect": next(e["id"] for e in entries if e["photo"] == p)} for p in chunk
                       if p not in absent]
            queries += [{"photo": p, "expect": None} for p in extra]
            rng.shuffle(queries)
            logs.append({"log": f"r{r}c{ci}", "entries": entries, "queries": queries, "absent": sorted(absent)})
    return logs


def question(entries: list[dict]) -> tuple[str, list[str]]:
    """The one question the app asks (services/photolog.py uses this same text)."""
    from app.services.photolog import pairing_question

    return pairing_question([e["text"] for e in entries])


def collect(split: str, model: str, seed: int, rounds: int) -> Path:
    from app.vision.document import image_for_model
    from app.vision.providers.ollama import OllamaProvider
    from app.services.photolog import SIDE

    mod = __import__(f"app.eval.{'photo_texts' if split == 'dev' else 'photo_texts_test'}", fromlist=["PHOTOS"])
    prov = OllamaProvider()
    logs = make_logs(mod, seed, rounds)
    rows, t0 = [], time.time()
    for lg in logs:
        prompt, options = question(lg["entries"])
        for q in lg["queries"]:
            folder = mod.PHOTOS[q["photo"]][0]
            data, _, _ = image_for_model((SEED_DIR / folder / q["photo"]).read_bytes(), SIDE)
            d, m = prov.probe(model=model, prompt=prompt, options=options, images=[data], task="photo_pairing")
            rows.append({"log": lg["log"], "photo": q["photo"], "expect": q["expect"], "answer": d["answer"], "p": d["p"],
                         "false_entry": next((e["false"] for e in lg["entries"] if e["id"] == q["expect"]), None),
                         "n": len(lg["entries"]), "seconds": m.get("seconds") or m.get("total_s")})
            print(f"{len(rows):3d} {lg['log']} {q['photo'][:34]:34} expect {q['expect']} got {d['answer']} "
                  f"p={max(d['p'].values()) if d['p'] else 0:.2f}", flush=True)
    out = OUT / f"pairing_{split}_{model.replace(':', '_').replace('/', '_')}.json"
    out.write_text(json.dumps({"split": split, "model": model, "seed": seed, "rounds": rounds, "logs": logs, "rows": rows,
                               "minutes": round((time.time() - t0) / 60, 1)}, indent=1), encoding="utf-8")
    return out


def decide(rows: list[dict], p_min: float, margin: float) -> list[str | None]:
    """The suggestion per row: the top entry when it clears the bars; one entry goes to one photo per log (the more
    probable keeps it)."""
    pick: list[str | None] = []
    for r in rows:
        p = r["p"] or {}
        ranked = sorted(p.items(), key=lambda x: -x[1])
        if not ranked or ranked[0][0] == "none":
            pick.append(None)
            continue
        top, pt = ranked[0]
        second = ranked[1][1] if len(ranked) > 1 else 0.0
        pick.append(top if pt >= p_min and pt - second >= margin else None)
    best: dict[tuple[str, str], int] = {}
    for i, (r, s) in enumerate(zip(rows, pick)):
        if s is None:
            continue
        k = (r["log"], s)
        if k in best and (rows[best[k]]["p"] or {}).get(s, 0) >= (r["p"] or {}).get(s, 0):
            pick[i] = None
        else:
            if k in best:
                pick[best[k]] = None
            best[k] = i
    return pick


def wilson_lb(k: int, n: int, z: float = 1.96) -> float:
    if not n:
        return 0.0
    ph = k / n
    return (ph + z * z / (2 * n) - z * math.sqrt(ph * (1 - ph) / n + z * z / (4 * n * n))) / (1 + z * z / n)


def score(rows: list[dict], p_min: float, margin: float) -> dict:
    pick = decide(rows, p_min, margin)
    with_entry = [(r, s) for r, s in zip(rows, pick) if r["expect"] is not None]
    no_entry = [(r, s) for r, s in zip(rows, pick) if r["expect"] is None]
    sugg = [(r, s) for r, s in zip(rows, pick) if s is not None]
    right = sum(s == r["expect"] for r, s in sugg)
    false_rows = [(r, s) for r, s in with_entry if r.get("false_entry")]
    return {"suggestions": len(sugg), "right": right, "precision": round(right / len(sugg), 3) if sugg else None,
            "wilson_lb": round(wilson_lb(right, len(sugg)), 3),
            "S2_coverage": round(sum(s is not None for _, s in with_entry) / len(with_entry), 3) if with_entry else None,
            "S3_no_entry_suggested": round(sum(s is not None for _, s in no_entry) / len(no_entry), 3) if no_entry else None,
            "false_caption_right": f"{sum(s == r['expect'] for r, s in false_rows)}/{len(false_rows)}",
            "top1_right_unthresholded": f"{sum(max((r['p'] or {'none': 1}).items(), key=lambda x: x[1])[0] == (r['expect'] or 'none') for r in rows)}/{len(rows)}",
            "n_rows": len(rows), "n_with_entry": len(with_entry), "n_no_entry": len(no_entry)}


def bars(s: dict) -> dict:
    return {"S1": bool(s["precision"] is not None and s["precision"] >= 0.9 and s["wilson_lb"] >= 0.80),
            "S2": bool(s["S2_coverage"] is not None and s["S2_coverage"] >= 0.60),
            "S3": bool(s["S3_no_entry_suggested"] is not None and s["S3_no_entry_suggested"] <= 0.10)}


def fit(rows: list[dict]) -> dict:
    """The bars that pass S1 and S3 on dev with the most coverage; ties go to the stricter bar."""
    best = None
    for p_min in [x / 100 for x in range(30, 100, 5)]:
        for margin in [x / 100 for x in range(0, 60, 5)]:
            s = score(rows, p_min, margin)
            b = bars(s)
            if not (b["S1"] and b["S3"]):
                continue
            key = (s["S2_coverage"] or 0, p_min, margin)
            if best is None or key > best[0]:
                best = (key, {"P_MIN": p_min, "MARGIN": margin, "dev": s})
    return best[1] if best else {}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "test"], required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--rounds", type=int, default=2)
    ap.add_argument("--fit", action="store_true")
    ap.add_argument("--th", default=None)
    a = ap.parse_args(argv)
    path = OUT / f"pairing_{a.split}_{a.model.replace(':', '_').replace('/', '_')}.json"
    if a.split == "test" and not a.th:
        sys.exit("the held-out split is scored once, with thresholds fitted on dev: pass --th")
    if a.fit:
        rows = json.loads(path.read_text(encoding="utf-8"))["rows"]
        f = fit(rows)
        f.update(model=a.model, fitted_on=str(path.name), frozen_at=time.strftime("%Y-%m-%d %H:%M"))
        (OUT / f"pairing_fit_{a.model.replace(':', '_').replace('/', '_')}.json").write_text(json.dumps(f, indent=1))
        print(json.dumps(f, indent=1))
        return
    if not path.exists():
        collect(a.split, a.model, a.seed if a.seed is not None else (7 if a.split == "dev" else 20261206), a.rounds)
    rows = json.loads(path.read_text(encoding="utf-8"))["rows"]
    if a.th:
        th = json.loads(Path(a.th).read_text())
        s = score(rows, th["P_MIN"], th["MARGIN"])
        print(json.dumps({**s, "bars": bars(s), "th": {"P_MIN": th["P_MIN"], "MARGIN": th["MARGIN"]}}, indent=1))
    else:
        for p_min in (0.5, 0.7, 0.9):
            s = score(rows, p_min, 0.0)
            print(p_min, json.dumps(s), bars(s))


if __name__ == "__main__":
    main()
