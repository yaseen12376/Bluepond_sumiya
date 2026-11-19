"""FNOL fixtures (seed/generate_docs.fnol_fixtures): is each of the four forms a first notice takes typed FNOL, and none
of the four documents that only look like one? With the model, a look-alike must also get its answer key's type, or
at least go to review (classify-v4 fixed a cover letter typed estimate at 0.95 with no review).

Run from backend/:
    .venv/Scripts/python -m scripts.fnol_fixtures              # classify as the pipeline does (local model, GPU lock)
    .venv/Scripts/python -m scripts.fnol_fixtures --rules-only # the FNOL scorer alone, no model calls

The fixtures are made up (no claim data). With the model, each file is classified as classify_job does (an email on
its own body) and the packet is split as _plan_split does; the FNOL part must cover the answer key's pages."""
from __future__ import annotations

import argparse
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import gpu_lock  # noqa: E402
from app.intake import mail  # noqa: E402
from app.vision import document as vdoc  # noqa: E402
from app.vision import fnol  # noqa: E402
from seed.generate_docs import FNOL_OUT, fnol_fixtures  # noqa: E402


def load(f: dict):
    p = FNOL_OUT / f["file"]
    if p.suffix == ".eml":
        copy = Path(tempfile.mkdtemp(prefix="fnol_fx_")) / "email.pdf"
        copy.write_bytes(mail.reading_copy(mail.parse(p.read_bytes())))
        p = copy
    return vdoc.load_pdf(p)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rules-only", action="store_true")
    a = ap.parse_args(argv)
    key = fnol_fixtures()
    found = missed = false_fnol = silent = 0
    rows = []

    def run() -> None:
        nonlocal found, missed, false_fnol, silent
        from app.services.pipeline import _plan_split
        from app.vision.tasks.classify import classify

        for f in key["fixtures"]:
            t0 = time.perf_counter()
            content = load(f)
            email = f["file"].endswith(".eml")
            s = fnol.score(content, email=email)
            typed = True
            if a.rules_only:
                got = "fnol" if s.level else "-"
                ok = bool(s.level) == f["fnol"]
            elif f["doc_type"] == "packet":
                plan = _plan_split(content)
                parts = [((p.start, p.end), p.doc_type) for p in (plan or {}).get("parts", [])]
                got = ", ".join(f"p{x[0]}-{x[1]} {t}" for x, t in parts) or "not split"
                ok = (tuple(f["fnol_pages"]), "fnol") in parts
            else:
                r = classify(content, email=email)
                got = r["doc_type"] + (f" (model: {r['overruled']})" if r.get("overruled") else "")
                ok = (r["doc_type"] == "fnol") == f["fnol"]
                if not f["fnol"]:  # a look-alike keeps its own type, or a person decides
                    got += f" {r['confidence']:.2f}" + (" review" if r.get("review") else "")
                    typed = r["doc_type"] == f["doc_type"] or bool(r.get("review"))
                    silent += not typed
            if f["fnol"]:
                found += ok
                missed += not ok
            else:
                false_fnol += not ok
            rows.append((f["file"], "FNOL" if f["fnol"] else "not FNOL", s.level or "-", got,
                         "WRONG" if not ok else "ok" if typed else "TYPE", time.perf_counter() - t0))

    if a.rules_only:
        run()
    else:
        with gpu_lock.hold("fnol fixtures"):
            run()
    for r in rows:
        print(f"{r[0]:28s} {r[1]:9s} scorer={r[2]:7s} got={r[3]:52s} {r[4]:5s} {r[5]:5.1f} s")
    n_pos = sum(1 for f in key["fixtures"] if f["fnol"])
    n_neg = len(key["fixtures"]) - n_pos
    print(f"FNOL fixtures found {found}/{n_pos}; false FNOL on look-alikes {false_fnol}/{n_neg}"
          + ("" if a.rules_only else f"; look-alikes typed otherwise with no review {silent}/{n_neg}"))
    return 0 if found == n_pos and not false_fnol and not silent else 1


if __name__ == "__main__":
    sys.exit(main())
