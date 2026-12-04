"""React files changed after their Angular twin was written: the list to re-sync (the React app keeps moving while the
port is under way). Compares modification times only; read the React diff for each one listed.

Run from frontend-ng/:  ../backend/.venv/Scripts/python -I scripts/check_drift.py
"""

import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
R = HERE.parent / "frontend" / "src"
A = HERE / "src" / "app"
SHARED = ("api.ts", "format.ts", "stages.ts", "docTypes.ts", "types.ts", "main.tsx", "vite-env.d.ts")  # sync-shared.mjs


def main() -> int:
    rows = []
    for f in sorted(R.rglob("*.ts*")):
        rel = f.relative_to(R).as_posix()
        if rel.startswith(("types/", "test/")) or ".test." in rel or rel in SHARED:
            continue
        stem = re.sub(r"\.tsx?$", "", rel)
        for c in (A / (stem + ".ts"), A / "core" / (Path(stem).name + ".ts")):
            if c.exists():
                if "STUB:" not in c.read_text(encoding="utf-8") and f.stat().st_mtime > c.stat().st_mtime:
                    fmt = lambda t: time.strftime("%d %b %H:%M", time.localtime(t))
                    rows.append(f"{rel}: React changed {fmt(f.stat().st_mtime)}, Angular written {fmt(c.stat().st_mtime)}")
                break
    print("\n".join(rows))
    print(f"{len(rows)} React files newer than their Angular twin (shared copies: npm run check:shared)")
    return 1 if rows else 0


if __name__ == "__main__":
    sys.exit(main())
