"""Find directives a template uses but its component does not import.

Angular accepts unknown plain attributes, so `<button uiButton>` without `Button` in `imports`, `slot="footer"` without
`Slot`, or `<svg lucideCpu>` without `LucideCpu` compile fine and render wrong (an unstyled button, a missing footer, an
empty icon). `ng build` only catches unknown elements and bindings. This reads every inline template, matches its tags
against every selector declared under src/app (plus Lucide's per-icon attributes) and lists what is missing.

Run from frontend-ng/:  ../backend/.venv/Scripts/python -I scripts/check_imports.py   (exit 1 when something is missing)
"""

import re
import sys
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "src" / "app"


def bracket(text: str, start: int, open_ch: str, close_ch: str) -> str:
    depth = 0
    for i in range(start, len(text)):
        c = text[i]
        if c == open_ch:
            depth += 1
        elif c == close_ch:
            depth -= 1
            if depth == 0:
                return text[start + 1 : i]
    return text[start + 1 :]


def decorators(src: str):
    for m in re.finditer(r"@(Component|Directive)\(", src):
        body = bracket(src, m.end() - 1, "(", ")")
        cls = re.search(r"export class (\w+)", src[m.end() :])
        yield m.group(1), body, cls.group(1) if cls else "?"


def parse_selector(sel: str):
    out = []
    for part in sel.split(","):
        part = part.strip()
        m = re.fullmatch(r"([\w-]*)((?:\[[^\]]+\])*)", part)
        if not m:
            continue
        attrs = [a.split("=")[0] for a in re.findall(r"\[([^\]]+)\]", m.group(2))]
        out.append((m.group(1), attrs))
    return out


def tags(template: str):
    t = re.sub(r"\"[^\"]*\"|'[^']*'", '""', template)
    for m in re.finditer(r"<([a-zA-Z][\w-]*)([^<>]*)>", t):
        names = set()
        for tok in re.findall(r"(?:^|\s)[\[(]*([a-zA-Z][\w:-]*)", m.group(2)):
            names.add(tok)
        yield m.group(1), names


def main() -> int:
    files = [p for p in ROOT.rglob("*.ts") if not p.name.endswith(".spec.ts")]
    registry = []  # (element, attrs, class)
    bundles: dict[str, set[str]] = {}
    comps = []
    for p in files:
        src = p.read_text(encoding="utf-8")
        for name, items in re.findall(r"export const (\w+)\s*=\s*\[([^\]]*)\]", src):
            ids = set(re.findall(r"\b[A-Z]\w*\b", items))
            if ids:
                bundles[name] = ids
        for kind, body, cls in decorators(src):
            sel = re.search(r"selector:\s*[\"'`]([^\"'`]+)[\"'`]", body)
            if sel:
                for el, attrs in parse_selector(sel.group(1)):
                    registry.append((el, attrs, cls))
            tpl = re.search(r"template:\s*`([\s\S]*?)`", body)
            imp = re.search(r"imports:\s*\[", body)
            imports = set(re.findall(r"\b[A-Z]\w*\b", bracket(body, imp.end() - 1, "[", "]"))) if imp else set()
            if kind == "Component" and tpl:
                comps.append((p, cls, tpl.group(1), imports))

    missing = []
    for p, cls, tpl, imports in comps:
        have = set(imports)
        for b in list(imports):
            have |= bundles.get(b, set())
        need: dict[str, str] = {}
        for tag, names in tags(tpl):
            for n in names:
                if re.fullmatch(r"lucide[A-Z]\w*", n):
                    need.setdefault("LucideDynamicIcon" if n == "lucideIcon" else "L" + n[1:], f"<{tag} {n}>")
            for el, attrs, dcls in registry:
                if dcls == cls:
                    continue
                if attrs:
                    if all(a in names for a in attrs) and (not el or el == tag):
                        need.setdefault(dcls, f"<{tag} {' '.join(attrs)}>")
                elif el == tag:
                    need.setdefault(dcls, f"<{tag}>")
        for dcls, where in sorted(need.items()):
            if dcls not in have:
                missing.append(f"{p.relative_to(ROOT).as_posix()}  {cls}: uses {where} but does not import {dcls}")
    for line in missing:
        print(line)
    print(f"{len(comps)} templates checked, {len(missing)} missing imports")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
