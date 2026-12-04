"""Compare what each Angular twin calls with its React file: API endpoints, query-key words and toast texts.

Screenshots can't show that a decision button posts to the same endpoint, refreshes the same cache keys or says the
same thing afterwards, and the parity runs never click anything that changes data. This lists, per file pair, every
endpoint, query-key literal and toast text found in one file and not the other.

Run from frontend-ng/:  ../backend/.venv/Scripts/python -I scripts/check_calls.py [name-filter]
"""

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
REACT = HERE.parent / "frontend" / "src"
NG = HERE / "src" / "app"


def norm_path(p: str) -> str:
    p = re.sub(r"\$\{[^}]*\}", "{}", p)
    return p.split("?")[0]


def extract(src: str) -> dict[str, set[str]]:
    src = re.sub(r"//[^\n]*", "", src)
    api = {f"{m.group(1).upper()} {norm_path(m.group(3))}" for m in re.finditer(r"api\.(get|post|put|patch|del|delete)\s*(?:<[^()]*?>)?\(\s*([`\"'])(.*?)\2", src, re.S)}
    files = {norm_path(m.group(2)) for m in re.finditer(r"([`\"'])(/(?:api|files)/[^`\"']*)\1", src)}
    keys = set()
    for m in re.finditer(r"queryKey:\s*(\[[^\]]*\])", src):
        keys |= set(re.findall(r"\"([\w.-]+)\"", m.group(1)))
    toasts = {re.sub(r"\$\{[^}]*\}", "{}", m.group(2)) for m in re.finditer(r"toast\(\s*([`\"'])(.*?)\1", src, re.S)}
    return {"api": api, "url": files - {a.split(" ", 1)[1] for a in api}, "key": keys, "toast": toasts}


def twin(rel: str) -> Path | None:
    stem = re.sub(r"\.tsx?$", "", rel)
    for c in (NG / (stem + ".ts"), NG / "core" / (Path(stem).name + ".ts")):
        if c.exists():
            return c
    return None


def main() -> int:
    flt = sys.argv[1] if len(sys.argv) > 1 else ""
    issues = 0
    for f in sorted(REACT.rglob("*.ts*")):
        rel = f.relative_to(REACT).as_posix()
        if flt not in rel or rel.startswith(("types/", "test/")) or ".test." in rel or rel in ("api.ts", "format.ts", "stages.ts", "docTypes.ts", "types.ts"):
            continue
        ng = twin(rel)
        if not ng or "STUB:" in ng.read_text(encoding="utf-8"):
            continue
        a, b = extract(f.read_text(encoding="utf-8")), extract(ng.read_text(encoding="utf-8"))
        lines = []
        for kind in ("api", "url", "key", "toast"):
            only_r, only_a = sorted(a[kind] - b[kind]), sorted(b[kind] - a[kind])
            if kind in ("api", "url"):
                # a URL built by concatenation in a template ('/x/' + id + '/y') is cut at its first variable part:
                # compare what comes before it, so only real differences remain
                cut = lambda u: re.split(r"\{\}|\$\{", u)[0]
                ra, aa = {cut(u) for u in only_r}, {cut(u) for u in only_a}
                only_r, only_a = [u for u in only_r if cut(u) not in aa], [u for u in only_a if cut(u) not in ra]
            if only_r:
                lines.append(f"  {kind} only in React: {only_r}")
            if only_a:
                lines.append(f"  {kind} only in Angular: {only_a}")
        if lines:
            issues += 1
            print(rel)
            print("\n".join(lines))
    print(f"{issues} file pairs differ")
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
