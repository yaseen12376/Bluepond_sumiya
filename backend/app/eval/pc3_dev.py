"""photo-context v3 dev rounds (8 Dec 2026): the scoring of the two spent sets, re-run on copies of their databases
with today's code, as often as needed, never marking anything scored. Practice data only: rules are picked here, and
the never-seen real set (pc3) decides.

Sets (both spent, both with gold from two independent labels):
- pcr: 3 real public claims (7 Dec, pcr_real.py): Brookings, Andersen, Helene.
- pc2: 8 made-up claims with 40 Commons photos (7 Dec, pc2_fresh.py).

    # once per set (a copy, so the scored databases stay as they were):
    python -m app.eval.pc3_dev copy --set pcr|pc2
    # then, with DATABASE_URL=sqlite:///<backend>/data/eval/pc3_dev/<set>.db and STORAGE_DIR=<the set's storage>:
    python -m app.eval.pc3_dev score --set pcr|pc2 --tag v2
    python -m app.eval.pc3_dev compare --set pcr|pc2 v2 v3a
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from collections import Counter
from pathlib import Path

from app.config import settings

OUT = settings.data_dir / "eval" / "pc3_dev"
SRC = {"pcr": settings.data_dir / "eval" / "pcr", "pc2": settings.data_dir / "eval" / "pc2_fresh"}


def copy(name: str) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    dst = OUT / f"{name}.db"
    shutil.copyfile(SRC[name] / "app.db", dst)
    return dst


def _guard(name: str) -> None:
    import os

    want = (OUT / f"{name}.db").resolve()
    db = settings.db_url
    ok = (db.startswith("sqlite:///") and Path(db.split("sqlite:///", 1)[1]).resolve() == want
          and Path(os.environ.get("STORAGE_DIR", "")).resolve() == (SRC[name] / "storage").resolve()
          and os.environ.get("DB_MIRROR", "").lower() == "off")
    if not ok:
        raise SystemExit(f"refused: DATABASE_URL=sqlite:///{want.as_posix()}, STORAGE_DIR={(SRC[name] / 'storage').as_posix()}, "
                         "DB_MIRROR=off, STORAGE_BACKEND=local")


MIN_FREE_MB = 5000  # the re-read stops (resumable) when C: has less free than this: Windows grows its page file


def reread(name: str, limit: int | None = None) -> dict:
    """With PHOTO_EXTERIOR=on: read again, on the set's copy only, each photo whose stored quick look saw it outside
    (photo_v5.outdoor_scene), the way the photo job does (its context, printed text, panels and checks; never a copy's
    reused answer), superseding the old reading. The copy is backed up first (<set>_before_outdoor.db, once, SQLite's own
    backup: the WAL's pages too). Holds the machine's GPU lock; resumable (a photo read with today's outdoor prompt is skipped)."""
    import sqlite3
    import time

    from sqlalchemy import select

    from app import gpu_lock
    from app.db import SessionLocal, new_id
    from app.models import AIOutput, Document
    from app.services import photos, storage
    from app.services.pipeline import _meta, _supersede, photo_context, photo_refs
    from app.vision.tasks import photo_v5

    _guard(name)
    if not photo_v5.exterior_on():
        raise SystemExit("refused: set PHOTO_EXTERIOR=on (the switch under test)")
    backup = OUT / f"{name}_before_outdoor.db"
    if not backup.exists():
        src, dst = sqlite3.connect(OUT / f"{name}.db"), sqlite3.connect(backup)
        src.backup(dst)
        src.close()
        dst.close()
    out = {"read": 0, "left": 0, "stopped": None}
    with gpu_lock.hold(f"pc3 dev: outdoor re-read ({name})"):
        with SessionLocal() as db:
            rows = db.execute(select(AIOutput, Document).join(Document, Document.id == AIOutput.document_id).where(
                AIOutput.output_type == "image_observation",
                AIOutput.review_status.notin_(("superseded", "rejected")))).all()
            todo = [(o.id, d.id) for o, d in sorted(rows, key=lambda r: r[1].id)
                    if photo_v5.outdoor_scene((o.content or {}).get("quick_look"))
                    and (o.content or {}).get("outdoor_prompt") != photo_v5.OUT_VERSION]
        out["left"] = len(todo)
        for oid, did in todo[:limit]:
            free = shutil.disk_usage("C:/").free // 2**20
            if free < MIN_FREE_MB:
                out["stopped"] = f"C: has {free} MB free"
                print("stopped:", out["stopped"], flush=True)
                break
            t0 = time.time()
            with SessionLocal() as db:
                doc = db.get(Document, did)
                data = storage.abs_path(doc.storage_path).read_bytes()
                ctx = photos.strip_headings(db, doc, photo_context(db, doc))
                printed = photos.printed_lines(db, doc)
                model = (db.get(AIOutput, oid).model_metadata or {}).get("model") or settings.model_photo
                db.commit()
                r = photo_v5.analyze_photo_v5(data, context=ctx, printed=printed, read_model=model)
                doc = db.get(Document, did)
                _supersede(db, did, ("image_observation",))
                shown = r["observations"]
                conf = round(sum(o["confidence"] for o in shown) / len(shown), 3) if shown else None
                db.add(AIOutput(id=new_id("AIO"), claim_id=doc.claim_id, stage_key="adjuster", document_id=did,
                                output_type="image_observation", key="photo",
                                content={k: v for k, v in r.items() if k != "meta"}, source_refs=photo_refs(doc, shown),
                                confidence=conf, model_metadata=_meta(r["meta"]), needs_review=r["review"]))
                db.commit()
            out["read"] += 1
            out["left"] -= 1
            print(f"{out['read']}/{len(todo)} {doc.filename[:50]} | {r['group']} | "
                  f"{[(o.get('part_detail'), o['damage_type'], o.get('severity'), o.get('check')) for o in shown]} "
                  f"| {time.time() - t0:.0f}s", flush=True)
    return out


def _prec(rs: list[dict]) -> dict:
    from app.eval.pc2_dev import wilson_low

    k = [x for x in rs if x["gold"] is not None]
    right = sum(1 for x in k if x["gold"])
    return {"rows": len(k), "right": right, "precision": round(right / len(k), 3) if k else None,
            "wilson_low": wilson_low(right, len(k)), "not_scored": len(rs) - len(k)}


def _arm(rows: list[dict], yes: set, cids: set[str]) -> dict:
    from app.eval import pc2_prereg as pr

    rs = [x for x in rows if x["claim"] in cids]
    y = {k for k in yes if k[0] in cids}
    shown = {(x["claim"], x["photo"], s) for x in rs if x["sid"] for s in str(x["sid"]).split("|")}
    match = _prec([x for x in rs if x["label"] == "matches"])
    decide = _prec([x for x in rs if x["label"] in ("fits_unconfirmed", "maybe")])
    cov = round(len(y & shown) / len(y), 3) if y else None
    mb, sb = pr.MATCH_BARS, pr.SHOW_BARS
    ok = bool(match["rows"] >= mb["min_rows"] and (match["precision"] or 0) >= mb["precision"]
              and match["wilson_low"] >= mb["wilson_low"] and (cov or 0) >= sb["coverage"]
              and (decide["precision"] or 0) >= sb["decide_precision"])
    return {"pass": ok, "matches": match, "decide": decide, "coverage": cov, "gold_yes": len(y),
            "gold_yes_shown": len(y & shown), "quotes": len(rs),
            "why": dict(Counter(x["why"] for x in rs if x.get("why")))}


def _statement_stats(db, cid: str) -> dict:
    from app.modules.photos import photo_context as pcx

    r = pcx.read(db, cid)
    by = Counter(s.kind for s in r.statements)
    placed = Counter(s.kind for s in r.statements if s.place)
    how = Counter(s.place_how for s in r.statements if s.place)
    return {"statements": dict(by), "placed": dict(placed), "place_how": dict(how)}


def score_pcr(db) -> dict:
    """pcr_real.score_once's scoring, unguarded and unmarked."""
    from app.eval import pcr_real as pr
    from app.modules.photos import photo_context as pcx

    g = pr.gold()
    st = pr._load("statements.json")
    rows, stats = [], {}
    for key, c in pr.CLAIMS.items():
        cid, sts = c["claim_id"], st[key]
        room_of = {x["sid"]: x["room"] for x in sts}
        pm = pr.photo_map(db, key, cid)
        r = pcx.read(db, cid)
        by_key = {x.key: x for x in r.statements}
        res = pcx.build(db, cid)
        stats[cid] = {**_statement_stats(db, cid), "photo_status": dict(Counter(p["status"] for p in
                                                                               (res.get("photos") or {}).values()))}
        for did, ph in (res.get("photos") or {}).items():
            pid = pm.get(did)
            for row in ph.get("rows") or []:
                for qi, q in enumerate(row.get("quotes") or []):
                    s = by_key.get(q.get("key"))
                    text, place = (s.text if s else q.get("text") or ""), (s.place if s else None)
                    hit = pr._hits(text, sts)
                    if len(hit) > 1 and place:
                        near = [h for h in hit if room_of.get(h) and pcx.same_place(place, room_of[h])]
                        hit = near or hit
                    sid, gl, why = None, None, None
                    if not hit:
                        why = "unjoined"
                    elif pid is None:
                        why = "photo not labelled"
                    else:
                        gs = {g["pairs"].get((cid, pid, h)) for h in hit}
                        if len(hit) == 1:
                            sid, gl = hit[0], gs.pop()
                            why = None if gl is not None else "pair not in gold"
                        elif len(gs) == 1 and None not in gs:
                            sid, gl = "|".join(hit), gs.pop()
                        else:
                            why = "ambiguous"
                    rows.append({"claim": cid, "photo": pid, "sid": sid, "label": row.get("label"), "gold": gl,
                                 "why": why, "place": place, "text": text[:200]})
    yes = {k for k, v in g["pairs"].items() if v}
    ids = {c["claim_id"] for c in pr.CLAIMS.values()}
    return {"all": _arm(rows, yes, ids), "per_claim": {c: _arm(rows, yes, {c}) for c in sorted(ids)},
            "statements": stats, "rows": rows}


def score_pc2(db) -> dict:
    """pc2_fresh.score_once's arm A, unguarded and unmarked."""
    from app.eval import pc2_fresh as f
    from app.modules.photos import photo_context as pcx

    g = f.gold()
    rows, stats = [], {}
    for c in f.spec():
        cid, sts = c["claim_id"], f.statements_of(c)
        pm = f.photo_map(db, cid, c)
        r = pcx.read(db, cid)
        by_key = {x.key: x for x in r.statements}
        res = pcx.build(db, cid)
        stats[cid] = {**_statement_stats(db, cid), "photo_status": dict(Counter(p["status"] for p in
                                                                               (res.get("photos") or {}).values()))}
        for did, ph in (res.get("photos") or {}).items():
            pid = pm.get(did)
            for row in ph.get("rows") or []:
                for q in row.get("quotes") or []:
                    s = by_key.get(q.get("key"))
                    text = s.text if s else q.get("text") or ""
                    sid = f.join_statement(text, sts)
                    gl = g["pairs"].get((cid, pid, sid)) if pid and sid else None
                    if sid is None and pid:
                        tw = f.twins(text, sts)
                        gs = {g["pairs"].get((cid, pid, x)) for x in tw}
                        if len(tw) > 1 and len(gs) == 1 and None not in gs:
                            sid, gl = "|".join(tw), gs.pop()
                    why = None if gl is not None else ("unjoined" if sid is None else "pair not in gold")
                    rows.append({"claim": cid, "photo": pid, "sid": sid, "label": row.get("label"), "gold": gl,
                                 "why": why, "text": text[:200]})
    yes = {k for k, v in g["pairs"].items() if v}
    ids = {c["claim_id"] for c in f.spec()}
    return {"all": _arm(rows, yes, ids), "per_claim": {c: _arm(rows, yes, {c}) for c in sorted(ids)},
            "statements": stats, "rows": rows}


def score(name: str, tag: str) -> dict:
    import os

    _guard(name)
    os.environ["PHOTO_CONTEXT"] = "on"
    from app.db import SessionLocal

    with SessionLocal() as db:
        out = score_pcr(db) if name == "pcr" else score_pc2(db)
    out["tag"] = tag
    (OUT / f"{name}_{tag}.json").write_text(json.dumps(out, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    return out


def _line(x: dict) -> str:
    m, d = x["matches"], x["decide"]
    return (f"matches {m['right']}/{m['rows']}  decide {d['right']}/{d['rows']}  coverage {x['gold_yes_shown']}/"
            f"{x['gold_yes']}  quotes {x['quotes']}  {'PASS' if x['pass'] else 'fail'}")


def compare(name: str, tags: list[str]) -> None:
    runs = [json.loads((OUT / f"{name}_{t}.json").read_text(encoding="utf-8")) for t in tags]
    for t, r in zip(tags, runs):
        print(f"{name} {t:>8} all: {_line(r['all'])}")
    for cid in runs[0]["per_claim"]:
        for t, r in zip(tags, runs):
            s = r["statements"].get(cid, {})
            print(f"  {cid} {t:>8}: {_line(r['per_claim'][cid])}  | placed {s.get('placed')} of {s.get('statements')}")


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["copy", "score", "compare", "reread"])
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--set", dest="name", choices=["pcr", "pc2"], required=True)
    ap.add_argument("--tag", default="dev")
    ap.add_argument("tags", nargs="*")
    a = ap.parse_args(argv)
    getattr(sys.stdout, "reconfigure", lambda **_: None)(encoding="utf-8")
    if a.what == "copy":
        print("copied ->", copy(a.name))
    elif a.what == "score":
        r = score(a.name, a.tag)
        print(f"{a.name} {a.tag} all: {_line(r['all'])}")
        for cid, x in r["per_claim"].items():
            print(f"  {cid}: {_line(x)}  | placed {r['statements'][cid]['placed']} of {r['statements'][cid]['statements']}")
    elif a.what == "reread":
        print(reread(a.name, a.limit))
    else:
        compare(a.name, a.tags)


if __name__ == "__main__":
    main()
