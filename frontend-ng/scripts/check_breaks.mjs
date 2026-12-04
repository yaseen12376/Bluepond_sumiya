// List line breaks Angular turns into a space where React's JSX drops them. JSX removes whitespace that contains a line
// break between text and an element, so React wrote `{n}⏎<span className="ml-1.5">…` and relied on the margin alone;
// Angular collapses the same line break to one space, so the gap grows by a space ("7 min n=5" where React shows
// "7 minn=5", the settlement letter's date a space further right). The check looks for text (or an interpolation), a
// line break, then an element with a left margin (directly, or first inside an @if/@for), and the mirror: an element
// with a right margin, a line break, then text. Write the pair on one line: `{{ n }}@if (…) {<span class="ml-1.5">…`.
//
// In a flex or grid row the space is dropped anyway (text there is its own flex item, and its edge spaces collapse), so
// a parent whose classes, or whose component's host classes, include flex or grid is skipped.
//
// Run from frontend-ng/ with the portable Node:  node scripts/check_breaks.mjs
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import * as ng from "@angular/compiler";

const ROOT = join(fileURLToPath(new URL(".", import.meta.url)), "..");
const APP = join(ROOT, "src", "app");
function* files(dir) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) yield* files(p);
    else if (p.endsWith(".ts") && !p.endsWith(".spec.ts")) yield p;
  }
}
const all = [...files(APP)].map((f) => ({ f, src: readFileSync(f, "utf8") }));
const COMPONENT = /@Component\(\{([\s\S]*?)\btemplate:\s*`([\s\S]*?)`/g;

// a component's host classes: static, or the string literals of the computed its [class] binds (in the class that follows)
const hostClasses = (src, m) => {
  let cls = m[1].match(/host:\s*\{[^}]*?\bclass:\s*"([^"]*)"/)?.[1] ?? "";
  const bound = m[1].match(/"\[class\]":\s*"(\w+)\(\)"/)?.[1];
  if (bound) {
    const def = src.slice(m.index + m[0].length).match(new RegExp(`\\b${bound}\\s*=\\s*computed\\(([\\s\\S]*?)\\n\\s*\\);`));
    if (def) cls += " " + [...def[1].matchAll(/["']([^"']*)["']/g)].map((x) => x[1]).join(" ");
  }
  return cls;
};
// selectors `tag`, `tag[attr]` or `[attr]`, with their host classes
const comps = [];
for (const { src } of all) {
  for (const m of src.matchAll(COMPONENT)) {
    const sel = m[1].match(/selector:\s*"([^"]+)"/)?.[1] ?? "";
    for (const one of sel.split(",")) {
      const s = one.trim().match(/^([a-z][\w-]*)?(?:\[([\w-]+)\])?$/i);
      if (s && (s[1] || s[2])) comps.push({ tag: s[1] ?? null, attr: s[2] ?? null, cls: hostClasses(src, m) });
    }
  }
}
const FLEX = /(?:^|[\s'"])(?:[\w-]+:)?(?:inline-)?(?:flex|grid)(?=[\s'"]|$)/;
const LEFT = /(?:^|[\s'"])(?:[\w-]+:)?(?:ml|ms)-/;
const RIGHT = /(?:^|[\s'"])(?:[\w-]+:)?(?:mr|me)-/;
const ownClasses = (el) => {
  const own = (el.attributes ?? []).find((a) => a.name === "class")?.value ?? "";
  const bound = (el.inputs ?? []).find((a) => a.name === "class")?.value?.source ?? "";
  return own + " " + bound;
};
// everything that styles an element: its own classes and those of a component it is the host of
const classesOf = (el) => {
  const names = new Set([...(el.attributes ?? []), ...(el.inputs ?? [])].map((a) => a.name));
  const host = comps.filter((c) => (!c.tag || c.tag === el.name) && (!c.attr || names.has(c.attr))).map((c) => c.cls);
  return [ownClasses(el), ...host].join(" ");
};
const isText = (n) => n instanceof ng.TmplAstText || n instanceof ng.TmplAstBoundText;
const isEl = (n) => n instanceof ng.TmplAstElement && n.name !== "ng-container";
const blank = (n) => n instanceof ng.TmplAstText && !n.value.trim();
const kidsOf = (n) => (n instanceof ng.TmplAstIfBlock ? n.branches[0]?.children : n.children) ?? [];
const edgeEl = (n, end) => {
  if (isEl(n)) return n;
  const k = kidsOf(n).filter((x) => !blank(x));
  const x = end ? k.at(-1) : k[0];
  return x ? edgeEl(x, end) : null;
};

let found = 0;
for (const { f, src } of all) {
  for (const m of src.matchAll(COMPONENT)) {
    const tpl = m[2];
    const tplStart = m.index + m[0].length - m[2].length - 1;
    const { nodes, errors } = ng.parseTemplate(tpl, f, { preserveWhitespaces: true });
    if (errors?.length) continue; // the compiler reports these itself
    // a text node's own span leaves out its leading whitespace; fullStart keeps it
    const raw = (n) => tpl.slice((n.sourceSpan.fullStart ?? n.sourceSpan.start).offset, n.sourceSpan.end.offset);
    const say = (n, why) => {
      found++;
      // the line of the text itself, not of the line break it starts with
      const at = n.sourceSpan.start.offset + (raw(n).length - raw(n).trimStart().length);
      const line = src.slice(0, tplStart).split("\n").length + tpl.slice(0, at).split("\n").length - 1;
      console.log(`${relative(ROOT, f).replaceAll("\\", "/")}:${line}: ${why}`);
    };
    const hostCls = hostClasses(src, m);
    const walk = (list, parentCls) => {
      if (FLEX.test(parentCls)) return walkInto(list, parentCls); // a flex or grid row drops the space itself
      for (let i = 0; i < list.length; i++) {
        const a = list[i];
        if (isText(a) && raw(a).trim()) {
          const next = list[i + 1] && edgeEl(list[i + 1], false);
          if (/\n\s*$/.test(raw(a)) && next && LEFT.test(ownClasses(next)))
            say(a, `"${raw(a).trim().slice(-30)}", a line break, then <${next.name}> with a left margin: Angular shows a space React does not (join the lines)`);
          const prev = i > 0 && edgeEl(list[i - 1], true);
          if (/^\s*\n/.test(raw(a)) && prev && RIGHT.test(ownClasses(prev)))
            say(a, `<${prev.name}> with a right margin, a line break, then "${raw(a).trim().slice(0, 30)}": Angular shows a space React does not (join the lines)`);
        }
      }
      walkInto(list, parentCls);
    };
    function walkInto(list, parentCls = "") {
      for (const n of list) {
        if (isEl(n)) walk(n.children, classesOf(n));
        else if (n instanceof ng.TmplAstIfBlock) n.branches.forEach((b) => walk(b.children, parentCls));
        else if (n instanceof ng.TmplAstSwitchBlock) [...(n.cases ?? []), ...(n.groups ?? [])].forEach((c) => walk(c.children, parentCls));
        else if (n.children) {
          walk(n.children, parentCls);
          if (n.empty) walk(n.empty.children, parentCls);
        }
      }
    }
    walk(nodes, hostCls);
  }
}
console.log(`${found} line breaks Angular shows as a space where React shows none`);
process.exitCode = found ? 1 : 0;
