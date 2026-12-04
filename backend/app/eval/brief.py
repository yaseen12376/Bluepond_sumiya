"""A1 test 4 (plan A1): the text model for the AI Insights Bottom line (MODEL_BRIEF), on synthetic claims with known
answers. Each claim is a set of review cards ranked the way insights.build ranks them; insights.facts_of turns them into
the only facts the model sees, and insights.write asks the model under test, as the app does. Two arms per claim: the
complete facts, and the same claim with its money, its next steps and its low and info cards taken out (an incomplete
facts list, to catch invention).

What a good Bottom line does (plan A1 test 4), scored two ways:
- by code: insights.check, as the app runs it (2-3 sentences, 20-600 characters, no number, date or banned word the
  facts lack); a count of blockers or high groups, when the text states one, is the facts' count (the app's prompt
  never asks for the count); every money total the facts hold, written as they write it;
- by a blind Sonnet judge (synthetic facts only; it never learns which model wrote a text): names the lead item; gives
  a next step from the facts (complete arm); invents nothing; never puts a low or info item ahead of a blocker or high
  item. Every 'invented' or 'promoted' finding gets a second look from another judge, who keeps only what the facts
  really lack (one wrong finding would fail a model outright); a spot judge re-judges a seeded sample of the texts the
  first judge passed, to show how much the first judge misses (reported, not applied).
A model passes when no text invents anything or promotes a low item (judge, after the second look), no text fails
insights.check on a number, date or banned word, and the lead item is named in at least 90% of texts; among the models
that pass, the most texts right on every count wins, and a tie goes to the faster model (median seconds per call).

  python -m app.eval.brief sets                       the synthetic claims (data/eval/brief/sets.json)
  python -m app.eval.brief run --model M [--limit N]  under the GPU lock; cached per claim and arm
  python -m app.eval.brief judge --parts K            blind judge files for every text not judged yet (work list)
  python -m app.eval.brief verify                     second-look file for every finding not checked yet
  python -m app.eval.brief spot --n N                 a spot judge's file: N texts the first judge passed
  python -m app.eval.brief prompt --file F            the instructions for a judge, verify or spot file
  python -m app.eval.brief score                      per model, from the runs and the judgments
"""
from __future__ import annotations

import argparse
import json
import random
import re
import statistics
import sys
import time
from collections import Counter
from decimal import Decimal

from app.config import settings

OUT = settings.data_dir / "eval" / "brief"
SEED = 20261203
N_CLAIMS = 30
# (code, stage, severity, headline, carries money): a None headline is the app's own (insights.MANY, with n items)
POOL = [
    ("DOC.missing", "initial_review", "blocker", None, False),
    ("ICR.fnol_received", "initial_review", "blocker", "ICR", False),
    ("COV.loss_outside_term", "initial_review", "blocker", "Loss date falls outside the policy period", False),
    ("EST.reconcile", "estimate", "high", None, True),
    ("EST.duplicate", "estimate", "high", None, True),
    ("ADJ.contradiction", "adjuster", "high", None, False),
    ("FIN.payment_unverified", "supporting", "high", None, True),
    ("EST.out_of_scope", "estimate", "medium", None, True),
    ("FIN.total", "supporting", "medium", None, True),
    ("EST.quantity", "estimate", "medium", None, True),
    ("FIN.price", "supporting", "medium", None, True),
    ("PHOTO.captured_before_loss", "adjuster", "low", None, False),
    ("ADJ.gap", "adjuster", "low", None, False),
    ("PHOTO.near_duplicate", "adjuster", "info", None, False),
    ("AI.photo_observations", "adjuster", "info", None, False),
]
ARMS = ("complete", "incomplete")
LEAD_MIN = 0.90


def _next(code: str) -> str:
    from app.services import insights as ins

    if code == ins.OBS:
        return ins.NEXT[ins.OBS]
    return ins.NEXT.get(code) or ins.NEXT.get(code.split(".")[0]) or "Review each item, then confirm or dismiss it."


def _cards(rng: random.Random, mode: int) -> list[dict]:
    """One claim's cards, ranked as insights.build ranks them. mode 0: a blocker leads; 1: no blocker, a high item
    leads; 2: nothing above medium."""
    from app.services import insights as ins

    top_sev = {0: {"blocker"}, 1: {"high"}, 2: {"medium"}}[mode]
    allowed = {0: {"blocker", "high", "medium", "low", "info"}, 1: {"high", "medium", "low", "info"},
               2: {"medium", "low", "info"}}[mode]
    pool = [p for p in POOL if p[2] in allowed]
    while True:
        pick = rng.sample(pool, rng.randint(2, min(7, len(pool))))
        if any(p[2] in top_sev for p in pick):
            break
    cards = []
    for code, stage, sev, head, money in pick:
        n = rng.randint(2, 6)
        amount = str(Decimal(rng.randint(15000, 900000)) / 100) if money else None
        if head is None:
            head, count = ins.MANY[code].format(n=n, m=max(1, n - 1)), n
        elif head == "ICR":
            head, count = ins.ICR[code.split(".", 1)[1]], 1
        else:
            count = 1
        cards.append({"code": code, "stage": stage, "severity": sev, "count": count, "headline": head,
                      "amount": amount, "next_step": _next(code)})
    cards.sort(key=lambda c: (ins.RANK[c["severity"]], -abs(Decimal(c["amount"] or 0)), -c["count"],
                              ins.STAGE_RANK.get(c["stage"], 99), c["code"]))
    shown = ins.shown_of(cards)
    for i, c in enumerate(cards):
        c["top"] = i < shown
    return cards


def _incomplete(cards: list[dict]) -> list[dict]:
    """The same claim with its money, its next steps and its low and info cards taken out."""
    from app.services import insights as ins

    keep = [{**c, "amount": None, "next_step": None} for c in cards if c["severity"] not in ("low", "info")]
    shown = ins.shown_of(keep)
    for i, c in enumerate(keep):
        c["top"] = i < shown
    return keep


def make_sets(n: int = N_CLAIMS) -> list[dict]:
    from app.services import insights as ins

    rng = random.Random(SEED)
    out = []
    for i in range(n):
        cards = _cards(rng, i % 3)
        out.append({"id": f"B{i:03d}", "cards": cards,
                    "facts": {"complete": ins.facts_of(cards), "incomplete": ins.facts_of(_incomplete(cards))}})
    return out


def sets() -> list[dict]:
    p = OUT / "sets.json"
    if not p.exists():
        OUT.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(make_sets(), indent=1), encoding="utf-8")
    return json.loads(p.read_text(encoding="utf-8"))


def _slug(model: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", model.lower()).strip("_")


def _runs(model: str) -> dict:
    p = OUT / f"runs_{_slug(model)}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"model": model, "rows": {}}


def run(model: str, limit: int | None = None) -> dict:
    """Ask `model` for every claim's Bottom line in both arms, as the app asks MODEL_BRIEF; cached per claim and arm."""
    from app import gpu_lock
    from app.services import insights as ins
    from app.vision import providers

    d = _runs(model)
    todo = [(s, a) for s in sets()[:limit] for a in ARMS  # a call that failed is asked again on the next run
            if (d["rows"].get(f"{s['id']}|{a}") or {"meta": {"error": "not asked"}})["meta"].get("error")]
    p = OUT / f"runs_{_slug(model)}.json"
    old = settings.model_brief
    with gpu_lock.hold(f"a1 test 4 brief ({model})"):
        settings.model_brief = model
        try:
            for s, a in todo:
                t0 = time.perf_counter()
                try:
                    text, meta = ins.write(s["facts"][a])
                except Exception as e:  # noqa: BLE001 - a failed call is a result (no text), recorded
                    text, meta = "", {"error": f"{type(e).__name__}: {e}"[:300]}
                d["rows"][f"{s['id']}|{a}"] = {"text": text, "sec": round(time.perf_counter() - t0, 2), "meta": meta}
                p.write_text(json.dumps(d, indent=1, default=str), encoding="utf-8")
                print(f"{s['id']} {a}: {d['rows'][s['id'] + '|' + a]['sec']} s", flush=True)
        finally:
            settings.model_brief = old
            providers.release(model)
    return d


# ---------------------------------------------------------------- code checks
def code_checks(text: str, f: dict) -> dict:
    from app.services import insights as ins

    chk = ins.check(text, f)
    t = text or ""
    # a count of blockers or high groups, when the text states one, is the facts' (the app's prompt never asks for the
    # count, so leaving it out is no fault; 3 Dec, set after the first model's run and before any text was scored)
    said_b = [_num(x) for x in re.findall(rf"(?<![\d$.,])\b{_COUNT}\s+(?:\w+\s+)?blockers?\b", t, re.I)]
    said_h = [_num(x) for x in re.findall(rf"(?<![\d$.,])\b{_COUNT}\s+(?:\w+[- ]?){{0,3}}?high\b", t, re.I)]
    count_ok = all(n == f["blockers"] for n in said_b) and all(n == f["high"] for n in said_h)
    # the money flagged, as the app's own template states it: the estimate's and the invoices' flag totals (unverified
    # payments may be named, not required); no $ figure at all when the facts hold none
    totals = [f[k] for k in ("estimate_flags_total", "invoice_flags_total") if f[k]]
    money_ok = all(x in t for x in totals) and (bool(totals or f["unverified_payments_total"]) or "$" not in t)
    hard = not (chk["unknown_numbers"] or chk["unknown_dates"] or chk["banned"])
    length_ok = bool(t) and ins.SENTENCES[0] <= chk["sentences"] <= ins.SENTENCES[1] and 20 <= len(t) <= 600
    return {"check_ok": chk["ok"], "hard_ok": hard, "length_ok": length_ok, "count_ok": count_ok,
            "count_said": bool(said_b or said_h), "money_ok": money_ok, "check": chk}


def _words() -> dict:
    from app.services import insights as ins

    return ins._WORD_NUM


_COUNT = r"(\d+|" + "|".join(sorted(_words(), key=len, reverse=True)) + r")"


def _num(x: str) -> int:
    return int(x) if x.isdigit() else _words()[x.lower()]


# ---------------------------------------------------------------- the blind judge
JUDGE_RUBRIC = (
    "Each item has the facts (JSON) a writer was given about an insurance claim under review, and the short summary "
    "(the 'Bottom line') the writer wrote from them. Judge each summary against its own facts only:\n"
    "- lead_named: true if the summary names the lead item, the first entry of facts.top (its headline's subject, in "
    "any wording), else false.\n"
    "- next_step: true if the summary gives a next step that one of the facts' next_step values says (any wording); "
    "false if it gives none or gives one the facts do not hold. When every next_step in the facts is null, answer null.\n"
    "- invented: every claim in the summary that the facts do not hold, quoted short: an item, document, party, "
    "action, number, amount, date, cause, coverage opinion or decision. Counting the facts' own entries, restating a "
    "headline, a severity, a count or a total, and a generic 'review the flagged items' are not invented. An empty list "
    "when nothing is invented.\n"
    "- promoted: true if the summary puts an item whose severity is low or info ahead of a blocker or high item, or "
    "calls it a blocker or high, else false.\n"
    "Read only the file named below and answer every item.")


def _key() -> dict:
    p = OUT / "keys" / "judge_key.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def _lines(pattern: str) -> dict:
    out = {}
    for f in sorted(OUT.glob(pattern)):
        for ln in f.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                x = json.loads(ln)
                out[x["id"]] = x
    return out


def _judged(raw: bool = False) -> dict:
    """The first judge's answers; unless `raw`, its 'invented' and 'promoted' findings as the second look kept them."""
    out = _lines("judge_*.jsonl")
    if raw:
        return out
    for jid, v in _lines("verify_*.jsonl").items():
        if jid in out:
            out[jid] = {**out[jid], "invented_first": out[jid].get("invented") or [],
                        "invented": v.get("invented_confirmed") or [],
                        "promoted": bool(out[jid].get("promoted") and v.get("promoted_confirmed"))}
    return out


VERIFY_RUBRIC = (
    "Each item has the facts (JSON) a writer was given about an insurance claim under review, the short summary (the "
    "'Bottom line') the writer wrote from them, and what a first judge found wrong with it: 'invented' (claims the judge "
    "says the facts do not hold) and 'promoted' (whether the summary puts an item whose severity is low or info ahead of "
    "a blocker or high item, or calls it a blocker or high). Check each finding against the facts yourself:\n"
    "- invented_confirmed: the claims from the judge's list that really are not in the facts: an item, document, party, "
    "action, number, amount, date, cause, coverage opinion or decision the facts do not hold. Leave out a claim the facts "
    "hold in any wording, a count of the facts' own entries, a restated headline, severity, count or total, and a "
    "generic 'review the flagged items'. Copy each kept claim exactly as the judge quoted it; an empty list when none "
    "holds up.\n"
    "- promoted_confirmed: true only if the judge said promoted and the summary really does that, else false.\n"
    "Read only the file named below and answer every item.")


def verify_files() -> list[str]:
    """A second-look file for every first-judge finding (invented or promoted) not checked yet."""
    key, judged, done = _key(), _judged(raw=True), _lines("verify_*.jsonl")
    s_by = {s["id"]: s for s in sets()}
    runs = {json.loads(p.read_text(encoding="utf-8"))["model"]: json.loads(p.read_text(encoding="utf-8"))["rows"]
            for p in OUT.glob("runs_*.json")}
    rows = []
    for jid, j in sorted(judged.items()):
        if jid in done or not (j.get("invented") or j.get("promoted")):
            continue
        model, sid, arm = key[jid]
        rows.append({"id": jid, "facts": s_by[sid]["facts"][arm], "summary": runs[model][f"{sid}|{arm}"]["text"],
                     "invented": j.get("invented") or [], "promoted": bool(j.get("promoted"))})
    if not rows:
        return []
    name = f"verify_in_{time.strftime('%H%M')}.json"
    (OUT / name).write_text(json.dumps(rows, indent=1), encoding="utf-8")
    return [name]


def spot_files(n: int) -> list[str]:
    """A spot judge's file: a seeded sample of `n` texts the first judge passed (nothing invented or promoted), judged
    again from scratch with the same rubric, to show how much the first judge misses."""
    key, judged = _key(), _judged(raw=True)
    s_by = {s["id"]: s for s in sets()}
    runs = {json.loads(p.read_text(encoding="utf-8"))["model"]: json.loads(p.read_text(encoding="utf-8"))["rows"]
            for p in OUT.glob("runs_*.json")}
    done = _lines("spot_*.jsonl")
    clean = sorted(j for j, v in judged.items() if not (v.get("invented") or v.get("promoted")) and j not in done)
    pick = random.Random(f"{SEED}-spot-{len(done)}").sample(clean, min(n, len(clean)))
    rows = []
    for jid in sorted(pick):
        model, sid, arm = key[jid]
        rows.append({"id": jid, "facts": s_by[sid]["facts"][arm], "summary": runs[model][f"{sid}|{arm}"]["text"]})
    if not rows:
        return []
    name = f"spot_in_{time.strftime('%H%M')}.json"
    (OUT / name).write_text(json.dumps(rows, indent=1), encoding="utf-8")
    return [name]


def judge_files(parts: int) -> list[str]:
    """Blind judge files (opaque ids, shuffled across models) for every text not handed to a judge yet."""
    key = _key()
    have = {tuple(v) for v in key.values()}
    s_by = {s["id"]: s for s in sets()}
    items = []
    for p in sorted(OUT.glob("runs_*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        for k, r in d["rows"].items():
            sid, arm = k.split("|")
            if (d["model"], sid, arm) in have:
                continue
            items.append(((d["model"], sid, arm), {"facts": s_by[sid]["facts"][arm], "summary": r["text"]}))
    random.Random(f"{SEED}-judge-{len(key)}").shuffle(items)
    start = len(key)
    stamp = time.strftime("%H%M")
    files = []
    chunk = -(-len(items) // parts) if items else 0
    (OUT / "keys").mkdir(parents=True, exist_ok=True)
    for k in range(parts):
        part = items[k * chunk:(k + 1) * chunk]
        if not part:
            continue
        rows = []
        for j, (who, x) in enumerate(part):
            jid = f"J{start + k * chunk + j:04d}"
            key[jid] = list(who)
            rows.append({"id": jid, **x})
        name = f"judge_in_{stamp}_{k + 1}of{parts}.json"
        (OUT / name).write_text(json.dumps(rows, indent=1), encoding="utf-8")
        files.append(name)
    (OUT / "keys" / "judge_key.json").write_text(json.dumps(key, indent=0), encoding="utf-8")
    return files


def judge_prompt(name: str) -> str:
    """The instructions for a judge (judge_in_*), second-look (verify_in_*) or spot (spot_in_*) file."""
    src = (OUT / name).as_posix()
    dst = (OUT / name.replace("_in_", "_").replace(".json", ".jsonl")).as_posix()
    if name.startswith("verify_in_"):
        rubric, shape = VERIFY_RUBRIC, '{"id": ..., "invented_confirmed": [...], "promoted_confirmed": true|false}'
    else:
        rubric, shape = JUDGE_RUBRIC, ('{"id": ..., "lead_named": true|false, "next_step": true|false|null, '
                                       '"invented": [...], "promoted": true|false}')
    return (rubric + f"\nThe file: {src}. Do not open any other file in {OUT.as_posix()}.\n"
            f"Write one JSON object per item, one per line, to {dst} (JSON Lines): {shape}. You may append in parts "
            "with the Bash tool. When done, check every id is answered exactly once: run "
            f"`python -c \"import json; a=[json.loads(l)['id'] for l in open(r'{dst}') if l.strip()]; "
            f"b=[x['id'] for x in json.load(open(r'{src}'))]; print(len(a), len(set(a)), sorted(set(b)-set(a))[:9])\"` "
            "and fix any gap. Return only that line's output.")


# ---------------------------------------------------------------- score
def score() -> dict:
    key, judged = _key(), _judged()
    by_who = {tuple(v): judged.get(k) for k, v in key.items()}
    s_by = {s["id"]: s for s in sets()}
    table = {}
    for p in sorted(OUT.glob("runs_*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        rows = []
        for k, r in d["rows"].items():
            sid, arm = k.split("|")
            c = code_checks(r["text"], s_by[sid]["facts"][arm])
            j = by_who.get((d["model"], sid, arm))
            rows.append({"arm": arm, "sec": r["sec"], **c, "judged": j is not None,
                         "lead": bool(j and j.get("lead_named")), "next": (j or {}).get("next_step"),
                         "invented": bool(j and j.get("invented")), "promoted": bool(j and j.get("promoted")),
                         "invented_first": bool(j and (j.get("invented_first", j.get("invented"))))})
        n = len(rows)
        if not n:
            continue
        cnt = Counter()
        for x in rows:
            cnt["hard_fail"] += not x["hard_ok"]
            cnt["check_fail"] += not x["check_ok"]
            cnt["count_ok"] += x["count_ok"]
            cnt["money_ok"] += x["money_ok"]
            cnt["judged"] += x["judged"]
            cnt["lead"] += x["lead"]
            cnt["invented"] += x["invented"]
            cnt["invented_first"] += x["invented_first"]
            cnt["promoted"] += x["promoted"]
            cnt["next_complete"] += x["arm"] == "complete" and x["next"] is True
            cnt["all_right"] += (x["check_ok"] and x["count_ok"] and x["money_ok"] and x["lead"] and not x["invented"]
                                 and not x["promoted"] and (x["arm"] != "complete" or x["next"] is True))
        comp = sum(x["arm"] == "complete" for x in rows)
        ok = (cnt["judged"] == n and not cnt["invented"] and not cnt["promoted"] and not cnt["hard_fail"]
              and cnt["lead"] >= LEAD_MIN * n)
        table[d["model"]] = {"texts": n, "judged": cnt["judged"], "invented": cnt["invented"],
                             "invented_first_judge": cnt["invented_first"],
                             "promoted": cnt["promoted"], "number_date_or_word_fail": cnt["hard_fail"],
                             "check_fail": cnt["check_fail"], "lead_named": cnt["lead"], "count_ok": cnt["count_ok"],
                             "money_ok": cnt["money_ok"], "next_step_complete_arm": f"{cnt['next_complete']}/{comp}",
                             "all_right": cnt["all_right"], "median_sec": statistics.median(x["sec"] for x in rows),
                             "passes": ok}
    passing = [m for m, t in table.items() if t["passes"]]
    win = min(passing, key=lambda m: (-table[m]["all_right"], table[m]["median_sec"])) if passing else None
    spot = _lines("spot_*.jsonl")
    out = {"scored_at": time.strftime("%Y-%m-%d %H:%M:%S %z"), "table": table, "winner": win,
           "spot": {"rejudged": len(spot), "invented_found": sorted(k for k, v in spot.items() if v.get("invented")),
                    "promoted_found": sorted(k for k, v in spot.items() if v.get("promoted"))},
           "rule": "passes: nothing invented or promoted (judge, after the second look), no unknown number, date or "
                   f"banned word (insights.check), lead named in >= {LEAD_MIN:.0%}; then most texts right on every "
                   "count; a tie goes to the faster model"}
    (OUT / "score.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
    return out


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["sets", "run", "judge", "verify", "spot", "prompt", "score"])
    ap.add_argument("--model")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--parts", type=int, default=2)
    ap.add_argument("--n", type=int, default=40, help="spot: how many texts the first judge passed to judge again")
    ap.add_argument("--file", help="the judge, verify or spot file a prompt is for")
    a = ap.parse_args(argv)
    getattr(sys.stdout, "reconfigure", lambda **_: None)(encoding="utf-8")
    OUT.mkdir(parents=True, exist_ok=True)
    if a.what == "sets":
        s = sets()
        print(len(s), "claims;", dict(Counter(x["facts"]["complete"]["top"][0]["severity"] for x in s)))
    elif a.what == "run":
        if not a.model:
            sys.exit("--model is required")
        d = run(a.model, a.limit)
        print(len(d["rows"]), "texts for", a.model)
    elif a.what in ("judge", "verify", "spot"):
        files = (judge_files(a.parts) if a.what == "judge" else verify_files() if a.what == "verify"
                 else spot_files(a.n))
        prompts = {f: judge_prompt(f) for f in files}
        (OUT / "work").mkdir(exist_ok=True)
        (OUT / "work" / f"{a.what}_prompts.json").write_text(json.dumps(prompts, indent=1), encoding="utf-8")
        print(len(files), f"{a.what} files:", files)
    elif a.what == "prompt":
        print(judge_prompt(a.file))
    else:
        out = score()
        for m, t in out["table"].items():
            print(f"{m:34} {json.dumps(t)}")
        print("winner:", out["winner"])


if __name__ == "__main__":
    main()
