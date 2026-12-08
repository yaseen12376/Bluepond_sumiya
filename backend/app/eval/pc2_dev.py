"""photo-checks-v2 dev set (7 Dec 2026): the (photo, statement) pairs a wide search offers on the existing claims, for
a blind label and for choosing the rule. Nothing here touches the fresh set (app/eval/pc2_fresh.py), which is scored
once with the rule chosen here.

Each source database is copied first (sqlite backup) into data/eval/pc2_dev/dbs/, so meaning vectors computed for the
search land in the copy, never in the live database or another session's sandbox. Photos are read from the source
sandbox's storage folder.

The wide search: for every damaged spot of a photo (photo_context.spots_of), every statement a document makes whose
words or work fit the spot (photo_context._fits "words"/"work", any tier: the photo's own texts, its room, the rest of
the claim), or whose meaning is close (bge-m3 cosine >= WIDE_MEANING), plus every text that cites the photo. Each pair
keeps all its signals (tier, how it fits, cosine, kind, place) so the rule can be chosen from labels.

    python -m app.eval.pc2_dev export     -> data/eval/pc2_dev/pairs.json + photos/<photo>.jpg (boxes lettered)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import sys
from pathlib import Path

from app.config import settings

ROOT = Path(__file__).resolve().parents[2]  # backend/
OUT = settings.data_dir / "eval" / "pc2_dev"
# (source sandbox, claim): the newest copy of each claim that has photos (auditux = the live database of 7 Dec)
DEV = [("auditux", "CLM-90017"), ("auditux", "CLM-78500"), ("auditux", "CLM-78452"), ("rooms", "CLM-78600"),
       ("rooms", "CLM-90009"), ("disc", "CLM-90011")]
PER_CLAIM = 12  # photos with at least one spot, picked by SHA-1 of the document id (a rerun picks the same ones)
PER_PHOTO = 14  # pairs offered per photo at most (by the v1 order: tier, then fit)
WIDE_MEANING = 0.70


def _copy(src: str) -> Path:
    dst = OUT / "dbs" / f"{src}.db"
    if not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        a = sqlite3.connect(f"file:{settings.data_dir / src / 'app.db'}?mode=ro", uri=True)
        b = sqlite3.connect(dst)
        a.backup(b)
        b.close()
        a.close()
    return dst


def _session(path: Path):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    from app import models  # noqa: F401  (register tables)
    from app.db import Base, _add_missing_columns

    eng = create_engine(f"sqlite:///{path.as_posix()}")
    Base.metadata.create_all(eng)  # an older copy gets today's tables and columns, as start-up gives the live one
    with eng.begin() as c:
        _add_missing_columns(c)
    return sessionmaker(bind=eng)()


def draw(image: Path, spots: list[dict], dst: Path) -> None:
    """The photo at 1024 px on the long side with each spot's boxes drawn and lettered."""
    from PIL import Image, ImageDraw, ImageOps

    im = ImageOps.exif_transpose(Image.open(image)).convert("RGB")
    im.thumbnail((1024, 1024))
    raw = dst.parent.parent / "raw" / dst.name  # the labeller's copy: no model output on it
    raw.parent.mkdir(parents=True, exist_ok=True)
    im.save(raw, quality=88)
    d = ImageDraw.Draw(im)
    w, h = im.size
    for s in spots:
        for b in s["boxes"]:
            x0, y0, x1, y1 = b[0] * w, b[1] * h, b[2] * w, b[3] * h
            d.rectangle([x0, y0, x1, y1], outline=(255, 210, 0), width=3)
            d.rectangle([x0, y0, x0 + 22, y0 + 22], fill=(255, 210, 0))
            d.text((x0 + 6, y0 + 4), s["letter"], fill=(0, 0, 0))
    dst.parent.mkdir(parents=True, exist_ok=True)
    im.save(dst, quality=88)


def export() -> dict:
    os.environ["SCOPE_EMBED"] = "on"
    from sqlalchemy import select

    from app.models import AIOutput, Document
    from app.modules.photos import photo_context as pcx
    from app.services import photos as photo_svc
    from app.services.rules import semantic

    pairs, photos = [], []
    for src, cid in DEV:
        db = _session(_copy(src))
        store = settings.data_dir / src / "storage"
        r = pcx.read(db, cid)
        docs = {d.id: d for d in db.scalars(select(Document).where(Document.claim_id == cid, Document.kind == "image"))}
        outs = {o.document_id: o for o in db.scalars(select(AIOutput).where(
            AIOutput.claim_id == cid, AIOutput.output_type == "image_observation", AIOutput.review_status != "superseded"))}
        gone = photo_svc.dismissed(db, [o.id for o in outs.values()])
        vec = semantic.Vectors(db, pcx._texts(r, outs), compute=True)
        db.commit()
        pool = [s for s in r.statements if s.describes or any(s.key in v for v in r.links.values())]
        vpool = vec.pool([s.text for s in pool]) if vec else None
        cand_photos = []
        for did, o in outs.items():
            d = docs.get(did)
            if d is None or d.effective_type != "photo":
                continue
            sp = pcx.spots_of(o.content or {}, o.review_status, gone.get(o.id, set()))
            if sp:
                cand_photos.append((hashlib.sha1(did.encode()).hexdigest(), did, o, sp))
        cand_photos.sort()
        for _, did, o, sps in cand_photos[:PER_CLAIM]:
            d = docs[did]
            cited = r.links.get(did, set())
            place, how = pcx._room_of(db, d)
            if place is None:
                for s in r.statements:
                    if s.key in cited and s.place:
                        place, how = s.place, "cited"
                        break
            obs = (o.content or {}).get("observations") or []
            spots = []
            for i, s in enumerate(sps):
                spots.append({"letter": pcx.LETTERS[i], "component": s.component, "damage": s.damage,
                              "severity": s.severity, "check": s.check, "words": s.words,
                              "boxes": [obs[j]["bbox"] for j in s.idx if obs[j].get("bbox")]})
            found: dict[str, dict] = {}
            for i, sp in enumerate(sps):
                for s in pool:
                    tier = pcx._tier(s, cited, place, how, did)
                    fit = pcx._fits(sp, s, tier == "cited") if tier else None
                    if s.key in cited:
                        tier = "cited"
                    if fit in (None, "not") and s.key not in cited:
                        continue
                    e = found.setdefault(s.key, {"s": s, "tier": tier, "fits": set(), "spots": set(), "sim": None})
                    if fit:
                        e["fits"].add(fit)
                    e["spots"].add(pcx.LETTERS[i])
                if vpool is not None and vpool.m is not None and vec.has(sp.text):
                    sims = vpool.m @ vec.vec[pcx.ds_clean(sp.text)]
                    for j, sim in zip(vpool.idx, sims):
                        if float(sim) < WIDE_MEANING:
                            continue
                        s = pool[j]
                        tier = "cited" if s.key in cited else pcx._tier(s, cited, place, how, did) or "other room"
                        e = found.setdefault(s.key, {"s": s, "tier": tier, "fits": set(), "spots": set(), "sim": None})
                        e["fits"].add("meaning")
                        e["spots"].add(pcx.LETTERS[i])
                        e["sim"] = max(e["sim"] or 0, round(float(sim), 3))
            rank = {"cited": 0, "same room": 1, "best fit": 1, "claim": 2, "other room": 3, None: 4}
            got = sorted(found.values(), key=lambda e: (rank.get(e["tier"], 4), "words" not in e["fits"],
                                                        -(e["sim"] or 0), e["s"].order))[:PER_PHOTO]
            pid = f"{cid}:{did}"
            src_img = store / d.storage_path
            img = OUT / "photos" / f"{did}.jpg"
            if src_img.exists():
                draw(src_img, spots, img)
            photos.append({"photo": pid, "claim": cid, "source": src, "document_id": did, "filename": d.filename,
                           "image": str(img.relative_to(OUT)), "place": place, "place_how": how, "spots": spots,
                           "named": [s.text[:300] for s in r.statements if s.key in cited][:4]})
            for e in got:
                s = e["s"]
                pairs.append({"pair": f"{pid}:{s.key}", "photo": pid, "claim": cid, "key": s.key, "text": s.text[:400],
                              "kind": s.kind, "doc_type": s.doc_type, "page": s.page, "place": s.place,
                              "place_how": s.place_how, "tier": e["tier"], "fits": sorted(e["fits"]),
                              "spots": sorted(e["spots"]), "sim": e["sim"], "names_photo": did in s.names_photos,
                              "pre_existing": bool(pcx.PRE_EXISTING.search(s.text))})
        db.close()
        print(f"{cid}: {len([p for p in photos if p['claim'] == cid])} photos, "
              f"{len([p for p in pairs if p['claim'] == cid])} pairs", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    res = {"photos": photos, "pairs": pairs, "wide_meaning": WIDE_MEANING, "per_photo": PER_PHOTO}
    (OUT / "pairs.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    return res


READER_KIND = {"caption": "caption", "inventory": "damage_item", "estimate_line": "damage_item", "report": "report"}
VERDICT_ORDER = ["supported", "partly_supported", "cannot_tell", "consistent", "not_in_photo", "not_supported",
                 "not_checked", "no_claim"]


def _load(f: Path) -> dict:
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def _save(f: Path, d: dict) -> None:
    tmp = f.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    tmp.replace(f)


def verify(limit: int | None = None) -> dict:
    """The live claims-v2 reader and checker on every dev pair, as if the statement described the photo: the reader
    reads the statement (a caption, a damage-list row, or a report sentence citing one photo), its checkable claims
    are asked of the photo, and settle_claim gives the verdict with the photo's own reading as evidence. Cached:
    reads by text (reads.json), answers by photo and claims (answers.json)."""
    from sqlalchemy import select

    from app.models import AIOutput, Document
    from app.vision import claim_check as cc
    from app.vision import claim_reader as cr

    d = json.loads((OUT / "pairs.json").read_text(encoding="utf-8"))
    reads, answers = _load(OUT / "reads.json"), _load(OUT / "answers.json")
    photos = {p["photo"]: p for p in d["photos"]}
    sess, content, image = {}, {}, {}
    out = {}
    for n, p in enumerate(d["pairs"][:limit]):
        ph = photos[p["photo"]]
        kind = READER_KIND.get(p["kind"], "report")
        rk = hashlib.sha1(f"{kind}|{p['text']}".encode()).hexdigest()
        if rk not in reads:
            r = cr.read_unit(p["text"], kind=kind, refs=["P1"], target="P1" if kind != "report" else None)
            reads[rk] = {"claims": r.get("claims") or [], "model": (r.get("meta") or {}).get("model")}
            _save(OUT / "reads.json", reads)
        claims = [c for c in reads[rk]["claims"] if "P1" in (c.get("photos") or [])]
        todo = [c for c in claims if c.get("checkable")]
        if ph["source"] not in sess:
            sess[ph["source"]] = _session(_copy(ph["source"]))
        db = sess[ph["source"]]
        if ph["photo"] not in content:
            o = db.scalars(select(AIOutput).where(AIOutput.document_id == ph["document_id"],
                                                  AIOutput.output_type == "image_observation",
                                                  AIOutput.review_status != "superseded")).first()
            content[ph["photo"]] = (o.content or {}) if o is not None else {}
            doc = db.get(Document, ph["document_id"])
            image[ph["photo"]] = settings.data_dir / ph["source"] / "storage" / doc.storage_path
        ak = hashlib.sha1(f"{ph['photo']}|{json.dumps(todo, sort_keys=True, default=str)}".encode()).hexdigest()
        if todo and ak not in answers:
            a = cc.ask_photo(image[ph["photo"]].read_bytes(), todo)
            answers[ak] = a
            _save(OUT / "answers.json", answers)
        a = answers.get(ak) if todo else None
        ev5 = cc.v5_evidence(content[ph["photo"]])
        verdicts = []
        for i, c in enumerate(todo):
            ans = (a or {}).get("claims", [None] * len(todo))[i] if a else None
            subj = ((a or {}).get("subjects") or {}).get(c.get("visual_subject"))
            s = cc.settle_claim(c, ans, subj, ev5)
            verdicts.append({"verdict": s["verdict"], "part": c.get("part"),
                             "conds": [x.get("type") for x in c.get("conditions") or []],
                             "assertion": c.get("assertion"), "p_vis": cc._p((subj or {}).get("v1"))})
        why_not = [c.get("why_not") for c in claims if not c.get("checkable")]
        best = min((v["verdict"] for v in verdicts), key=VERDICT_ORDER.index, default="not_checked" if claims else "no_claim")
        out[p["pair"]] = {"best": best, "verdicts": verdicts, "n_claims": len(claims), "why_not": why_not}
        if n % 20 == 19:
            print(f"  {n + 1}/{len(d['pairs'])}", flush=True)
    for db in sess.values():
        db.close()
    (OUT / "verify.json").write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding="utf-8")
    return out


ROOM_Q = ("Which room or area of the building was this photo most likely taken in? Judge from what the photo shows "
          "(fixtures, furniture, use of the space).\n{lines}\nAnswer with the letter.")
CANT = "cannot tell from this photo"


def room_options(names: list[str]) -> list[str]:
    from app.modules.photos import photo_context as pcx

    out, seen = [], set()
    for n in names:
        k = " ".join(sorted(pcx.place_tokens(n)))
        if n and k and k not in seen:
            seen.add(k)
            out.append(n.strip()[:60])
    return out[:9]


def item_subject(text: str) -> str | None:
    """The thing an estimate line works on, in the words the line uses ("Ceiling tile - replace 2x4 acoustic" ->
    "the ceiling tile 2x4 acoustic"; "Seal/prime then paint the walls and ceiling" -> "the walls and ceiling"), for a
    "is it visible?" question. None when nothing is left."""
    import re

    from app.modules.photos import photo_context as pcx

    t = text.lower()
    for rx, _ in pcx._WORK:
        t = rx.sub(" ", t)
    t = re.sub(r"\b(?:then|w/|with|per|incl\.?|including|one|two|three|\d+(?:\.\d+)?|coats?|coat|sf|lf|sy|ea|hr|"
               r"light|heavy|medium|-|/|&|and reset|detach|reset|r&r|remove|replace|seal|prime|paint|clean|apply|"
               r"pva|primer|stain|blocking|sealer|the|a|an|of|to|for|on|in)\b", " ", t)
    t = re.sub(r"[^a-z ]+", " ", t)
    words = [w for w in t.split() if len(w) > 1]
    if not words:
        return None
    return "the " + " ".join(words[:6])


def probe() -> dict:
    """Two questions the photo model answers about each dev photo and pair, read from the answers' probabilities:
    which of the claim's rooms the photo is in (two option orders, averaged), and whether the thing a statement is
    about is visible ("Is {subject} visible in this photo?", claims-v2's v1)."""
    from sqlalchemy import select

    from app.config import settings as st
    from app.models import Document
    from app.vision import claim_check as cc
    from app.vision.document import image_for_model
    from app.vision.providers.ollama import OllamaProvider

    d = json.loads((OUT / "pairs.json").read_text(encoding="utf-8"))
    reads = _load(OUT / "reads.json")
    res = _load(OUT / "probes.json")
    prov = OllamaProvider()
    model = st.model_photo
    by_claim: dict[str, list[str]] = {}
    for p in d["pairs"]:
        if p.get("place"):
            by_claim.setdefault(p["claim"], []).append(p["place"])
    for ph in d["photos"]:
        if ph.get("place"):
            by_claim.setdefault(ph["claim"], []).append(ph["place"])
    sess = {}
    for ph in d["photos"]:
        key = ph["photo"]
        if ph["source"] not in sess:
            sess[ph["source"]] = _session(_copy(ph["source"]))
        doc = sess[ph["source"]].get(Document, ph["document_id"])
        data, _, _ = image_for_model((settings.data_dir / ph["source"] / "storage" / doc.storage_path).read_bytes(),
                                     cc.SIDE)
        rec = res.setdefault(key, {"rooms": None, "items": {}})
        opts = room_options(by_claim.get(ph["claim"], []))
        if rec["rooms"] is None and len(opts) >= 2:
            acc = {o: 0.0 for o in opts + [CANT]}
            for order in (opts + [CANT], list(reversed(opts)) + [CANT]):
                lines = "\n".join(f"{chr(65 + i)}) {o}" for i, o in enumerate(order))
                a, _ = prov.probe(model=model, prompt=ROOM_Q.format(lines=lines),
                                  options=[chr(65 + i) for i in range(len(order))], images=[data], task="pc2_room")
                for i, o in enumerate(order):
                    acc[o] += float((a.get("p") or {}).get(chr(65 + i), 0.0)) / 2
            rec["rooms"] = {k: round(v, 4) for k, v in acc.items()}
        for p in [x for x in d["pairs"] if x["photo"] == key]:
            rk = hashlib.sha1(f"{READER_KIND.get(p['kind'], 'report')}|{p['text']}".encode()).hexdigest()
            subs = {c.get("visual_subject") for c in (reads.get(rk) or {}).get("claims") or [] if c.get("visual_subject")}
            if p["kind"] == "estimate_line" or not subs:
                s = item_subject(p["text"])
                if s:
                    subs.add(s)
            for s in subs:
                if s not in rec["items"]:
                    a, _ = prov.probe(model=model, prompt=cc.q_v1(s), options=["yes", "no"], images=[data],
                                      task="pc2_item")
                    rec["items"][s] = round(float((a.get("p") or {}).get("yes", 0.0)), 4)
        _save(OUT / "probes.json", res)
        print(f"  {key}: rooms {len(opts)}, items {len(rec['items'])}", flush=True)
    for db in sess.values():
        db.close()
    return res


def wilson_low(k: int, n: int, z: float = 1.96) -> float:
    if not n:
        return 0.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    r = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5)
    return round((c - r) / d, 3)


def signals() -> list[dict]:
    """One row per labelled dev pair: the blind label beside every signal a rule may use (the v1 tier and fit, the
    claims-v2 verdict, the photo model's room and item probabilities)."""
    from app.modules.photos import photo_context as pcx

    d = json.loads((OUT / "pairs.json").read_text(encoding="utf-8"))
    labels = _load(OUT / "labels_blind.json")
    ver, probes, reads = _load(OUT / "verify.json"), _load(OUT / "probes.json"), _load(OUT / "reads.json")
    photos = {p["photo"]: p for p in d["photos"]}
    rows = []
    for p in d["pairs"]:
        lab = (labels.get(p["pair"]) or {}).get("label")
        if lab is None:
            continue
        v = ver.get(p["pair"]) or {}
        pr = probes.get(p["photo"]) or {}
        rooms = pr.get("rooms") or {}
        p_room = top = None
        if rooms and p.get("place"):
            want = " ".join(sorted(pcx.place_tokens(p["place"])))
            for o, pv in rooms.items():
                if o != CANT and " ".join(sorted(pcx.place_tokens(o))) == want:
                    p_room = pv
                    top = max(rooms, key=rooms.get) == o
        rk = hashlib.sha1(f"{READER_KIND.get(p['kind'], 'report')}|{p['text']}".encode()).hexdigest()
        subs = {c.get("visual_subject") for c in (reads.get(rk) or {}).get("claims") or [] if c.get("visual_subject")}
        if p["kind"] == "estimate_line" or not subs:
            s = item_subject(p["text"])
            if s:
                subs.add(s)
        items = pr.get("items") or {}
        p_item = max((items[s] for s in subs if s in items), default=None)
        ph = photos[p["photo"]]
        checks = {s["check"] for s in ph["spots"] if s["letter"] in p["spots"]}
        rows.append({**p, "label": lab, "best": v.get("best"), "p_vis": max((x.get("p_vis") or 0 for x in
                     v.get("verdicts") or []), default=None), "p_room": p_room, "room_top": top,
                     "p_cant": rooms.get(CANT), "p_item": p_item, "photo_place": ph.get("place"),
                     "confirmed": not checks or bool(checks & {None, "kept"})})
    return rows


def table(rows: list[dict], rules: dict) -> list[dict]:
    yes_all = sum(r["label"] == "yes" for r in rows)
    out = []
    for name, f in rules.items():
        got = [r for r in rows if f(r)]
        k = sum(r["label"] == "yes" for r in got)
        ct = sum(r["label"] == "cannot_tell" for r in got)
        out.append({"rule": name, "shown": len(got), "yes": k, "no": len(got) - k - ct, "cannot_tell": ct,
                    "precision": round(k / len(got), 3) if got else None, "wilson_low": wilson_low(k, len(got)),
                    "recall": round(k / yes_all, 3) if yes_all else None})
    return out


def analyse() -> list[dict]:
    rows = signals()
    SUP = {"supported", "partly_supported"}
    tied = lambda r: r["tier"] in ("cited", "same room")
    fit = lambda r: bool(set(r["fits"]) & {"words", "work"})
    room_ok = lambda t: (lambda r: r["tier"] == "cited" or (r["p_room"] is not None and r["p_room"] >= t)
                         or (r["place"] is None and (r["p_cant"] or 0) < 0.5))
    item_ok = lambda t: (lambda r: r["p_item"] is not None and r["p_item"] >= t)
    rules = {
        "all offered": lambda r: True,
        "v1 matches (tied, fits, confirmed)": lambda r: tied(r) and fit(r) and r["confirmed"],
        "claims-v2 supported": lambda r: r["best"] in SUP,
        "claims-v2 supported + tied": lambda r: r["best"] in SUP and tied(r),
    }
    for t in (0.3, 0.5, 0.7):
        rules[f"room>={t}"] = room_ok(t)
        rules[f"fit + room>={t}"] = lambda r, t=t: fit(r) and room_ok(t)(r)
    for t in (0.5, 0.7, 0.85, 0.95):
        rules[f"item>={t}"] = item_ok(t)
        rules[f"fit + item>={t}"] = lambda r, t=t: fit(r) and item_ok(t)(r)
        for u in (0.3, 0.5):
            rules[f"fit + item>={t} + room>={u}"] = lambda r, t=t, u=u: fit(r) and item_ok(t)(r) and room_ok(u)(r)
            rules[f"(sup or fit) + item>={t} + room>={u}"] = (
                lambda r, t=t, u=u: (r["best"] in SUP or fit(r)) and item_ok(t)(r) and room_ok(u)(r))
            rules[f"sup + item>={t} + room>={u}"] = (
                lambda r, t=t, u=u: r["best"] in SUP and item_ok(t)(r) and room_ok(u)(r))
    res = table(rows, rules)
    (OUT / "analyse.json").write_text(json.dumps({"rows": rows, "rules": res}, indent=1, ensure_ascii=False),
                                      encoding="utf-8")
    return res


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("what", choices=["export", "verify", "probe", "analyse"])
    ap.add_argument("--limit", type=int)
    a = ap.parse_args(argv)
    getattr(sys.stdout, "reconfigure", lambda **_: None)(encoding="utf-8")
    if a.what == "export":
        r = export()
        print(f"{len(r['photos'])} photos, {len(r['pairs'])} pairs -> {OUT / 'pairs.json'}")
    elif a.what == "probe":
        r = probe()
        print(f"{len(r)} photos probed")
    elif a.what == "analyse":
        for x in analyse():
            print(f"{x['rule']:<44} shown {x['shown']:>3}  yes {x['yes']:>3}  no {x['no']:>3}  ct {x['cannot_tell']:>2}"
                  f"  prec {x['precision']}  low {x['wilson_low']}  recall {x['recall']}")
    else:
        r = verify(a.limit)
        from collections import Counter
        print(dict(Counter(v["best"] for v in r.values())))


if __name__ == "__main__":
    main()
