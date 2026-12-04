"""One row per page for one or more parity runs: the "solid" difference (after erosion, so anti-aliasing and one-pixel
shifts drop out) at 1440/390, light/dark, and whether the visible text matched.

Run from frontend-ng/:  ../backend/.venv/Scripts/python -I scripts/parity_summary.py <run> [<run>...] [--ok 0.5]
A cell is "match" when the solid difference is under --ok percent (default 0.5), else the percentage.
"""

import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = sys.executable


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    ok = float(sys.argv[sys.argv.index("--ok") + 1]) if "--ok" in sys.argv else 0.5
    if "--ok" in sys.argv:
        args.remove(sys.argv[sys.argv.index("--ok") + 1])
    print("| Run | Page or action | 1440 light | 1440 dark | 390 light | 390 dark | Text |")
    print("|---|---|---|---|---|---|---|")
    for run in args:
        out = subprocess.run([PY, "-I", str(HERE / "parity.py"), "diff", run], capture_output=True, text=True, encoding="utf-8").stdout
        cells: dict[str, dict[str, str]] = {}
        for line in out.splitlines():
            m = re.match(r"\| (\S+?)_(1440|390)_(light|dark) \| (.*?) \| ([\d.]+)% \| ([\d.]+)% \|", line)
            if not m:
                continue
            shot, w, sch, height, _raw, solid = m.groups()
            v = "match" if float(solid) < ok else f"{float(solid):.1f}%"
            if "**" in height:
                v += " (height)"
            cells.setdefault(shot, {})[f"{w} {sch}"] = v
        res = HERE.parent / ".parity" / run / "result.json"
        slug = lambda r: (re.sub(r"^-|-$", "", re.sub(r"[^a-z0-9]+", "-", r, flags=re.I)) or "root")[:60]
        differs: set[str] = set()
        if res.exists():
            for r in json.loads(res.read_text(encoding="utf-8")).get("pages", []):
                if r.get("onlyReact") or r.get("onlyNg") or r.get("order"):
                    differs.add(slug(r["page"].rsplit(" ", 2)[0]))
        for shot, c in cells.items():
            name = shot
            txt = ("differs" if shot in differs else "same") if res.exists() else "? (run incomplete)"
            row = [c.get(k, "—") for k in ("1440 light", "1440 dark", "390 light", "390 dark")]
            print(f"| {run} | {name} | " + " | ".join(row) + f" | {txt} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
