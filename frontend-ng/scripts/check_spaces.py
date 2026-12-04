"""Spaces React keeps and Angular drops. JSX keeps a space between two elements on one line (`</b> <i>`, `</b> {x && …}`);
Angular's compiler (preserveWhitespaces: false, the default) removes every text node that is only whitespace, so
"$627.97 under review" showed as "$627.97under review". This lists each same-line space between a closing tag (or `/>`,
or a block's closing `}`) and the next tag or block in the inline templates. With --fix it writes `&ngsp;` there instead:
Angular's entity for a space it always keeps (a plain space in the page). In a flex or grid container such a space is not
drawn, as in React, so the fix is safe wherever React had the space.

Run from frontend-ng/:  ../backend/.venv/Scripts/python -I scripts/check_spaces.py [--fix]
"""

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
APP = HERE / "src" / "app"
TEMPLATE = re.compile(r"(template:\s*`)(.*?)(`)", re.S)
# a closing tag, a self-closing tag's end, or a block's `}` (not the end of an interpolation `}}`), then spaces on the same
# line, then a tag or a block
GAP = re.compile(r"(</[\w.-]+>|/>|(?<![{}])\}(?!\}))([ \t]+)(?=<[a-zA-Z]|@(?:if|for|switch|let|defer)\b)")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    fix = "--fix" in sys.argv
    found = 0
    for f in sorted(APP.rglob("*.ts")):
        if f.name.endswith(".spec.ts"):
            continue
        src = f.read_text(encoding="utf-8")
        hits: list[int] = []

        def scan(m: re.Match) -> str:
            body = m.group(2)
            start = m.start(2)
            for g in GAP.finditer(body):
                hits.append(start + g.start(2))
            return m.group(1) + (GAP.sub(lambda g: g.group(1) + "&ngsp;", body) if fix else body) + m.group(3)

        out = TEMPLATE.sub(scan, src)
        for at in hits:
            line = src.count("\n", 0, at) + 1
            text = src.splitlines()[line - 1].strip()
            print(f"{f.relative_to(HERE).as_posix()}:{line}: {text[:140]}")
        found += len(hits)
        if fix and hits:
            f.write_text(out, encoding="utf-8")
    verb = "fixed" if fix else "found"
    print(f"{found} same-line spaces between tags {verb} (Angular drops them; React keeps them)")
    return 1 if found and not fix else 0


if __name__ == "__main__":
    sys.exit(main())
