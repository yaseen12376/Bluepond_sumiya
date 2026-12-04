// List gaps Angular loses or adds. Tailwind v4's `space-y-5` gives every child of a list but the last a bottom margin
// (`:where(& > :not(:last-child))`; divide-y does the same with a border). React's components put their own root element
// in the list, so the root gets it. An Angular component with a `display: contents` host puts the host there instead:
// the host takes the margin but has no box to show it (the Overview's "Needs your decision" sat 20 px too high under the
// Bottom line this way).
//
// src/styles.css hands that margin on: `:where([class*="space-y-"] > .contents:not(:last-child) > *)` inherits the
// host's margin-block-end. That covers a host with one root, and a host with several roots that is not the list's last
// child. It cannot cover what this script lists:
//   (a) a contents host that can render two or more roots at once and can be the last child of a space-y list: React
//       still gives its roots but the last a gap; the host, being last, has none to hand on. Unless the use passes a
//       `gap` input (the list's margin class) that the component puts on every root but the last it shows;
//   (b) a contents host in a space-x / divide-x / divide-y list (the CSS rule covers space-y only);
//   (c) a hidden host (a dialog whose body lives in an overlay) as the last child of such a list: it makes the visible
//       child before it "not last", so that one gets an extra gap or line. Move the hidden host to the top of the list.
// Control-flow blocks and ng-container are see-through; the branches of an @if or @switch are alternatives.
//
// Run from frontend-ng/ with the portable Node:  node scripts/check_gaps.mjs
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

const visible = (list) => list.filter((c) => !(c instanceof ng.TmplAstText && !c.value.trim()) && !(c instanceof ng.TmplAstLetDeclaration));
const isContainer = (n) => n instanceof ng.TmplAstElement && n.name === "ng-container";
const cases = (n) => [...(n.cases ?? []), ...(n.groups ?? [])];

/** How many nodes a template can put side by side at once (an <ng-template> puts none; an @for counts as many). */
function roots(list) {
  let n = 0;
  for (const c of visible(list)) {
    if (c instanceof ng.TmplAstIfBlock) n += Math.max(0, ...c.branches.map((b) => roots(b.children)));
    else if (c instanceof ng.TmplAstSwitchBlock) n += Math.max(0, ...cases(c).map((b) => roots(b.children)));
    else if (c instanceof ng.TmplAstForLoopBlock) n += 2;
    else if (c instanceof ng.TmplAstDeferredBlock) n += roots(c.children);
    else if (isContainer(c)) n += roots(c.children);
    else if (c instanceof ng.TmplAstTemplate && !c.tagName) n += 0;
    else if (c instanceof ng.TmplAstElement || c instanceof ng.TmplAstTemplate || c instanceof ng.TmplAstContent || c instanceof ng.TmplAstBoundText || c instanceof ng.TmplAstText) n += 1;
  }
  return n;
}

// element selectors of components whose static host class has "contents" (with their root count) or "hidden"
const contents = new Map();
const hidden = new Set();
const tpl = new Map(); // a contents host's parsed template
for (const { f, src } of all) {
  for (const m of src.matchAll(/@Component\(\{([\s\S]*?)\btemplate:\s*`([\s\S]*?)`/g)) {
    const head = m[1];
    const sel = head.match(/selector:\s*"([a-z][\w-]*)"/)?.[1];
    const cls = head.match(/host:\s*\{[^}]*?\bclass:\s*"([^"]*)"/)?.[1];
    if (!sel || cls == null) continue;
    const words = cls.split(/\s+/);
    if (words.includes("hidden")) hidden.add(sel);
    if (words.includes("contents")) {
      const { nodes, errors } = ng.parseTemplate(m[2], f, { preserveWhitespaces: false });
      contents.set(sel, errors?.length ? 1 : roots(nodes));
      if (!errors?.length) tpl.set(sel, nodes);
    }
  }
}
// a contents host that renders only hidden hosts (a dialog wrapper) is as invisible as they are
const elementsOf = (list, out = []) => {
  for (const n of visible(list)) {
    if (n instanceof ng.TmplAstIfBlock) n.branches.forEach((b) => elementsOf(b.children, out));
    else if (n instanceof ng.TmplAstSwitchBlock) cases(n).forEach((c) => elementsOf(c.children, out));
    else if (n instanceof ng.TmplAstForLoopBlock || n instanceof ng.TmplAstDeferredBlock || isContainer(n)) elementsOf(n.children, out);
    else if (n instanceof ng.TmplAstTemplate && !n.tagName) continue;
    else out.push(n);
  }
  return out;
};
for (let grew = true; grew; ) {
  grew = false;
  for (const [sel, nodes] of tpl) {
    if (hidden.has(sel)) continue;
    const els = elementsOf(nodes);
    if (els.length && els.every((e) => e instanceof ng.TmplAstElement && hidden.has(e.name))) {
      hidden.add(sel);
      grew = true;
    }
  }
}

// a node that may put nothing on the page: an @if without @else, an @for (an empty list), an @switch without @default
const canVanish = (n) =>
  (n instanceof ng.TmplAstIfBlock && n.branches.every((b) => b.expression != null)) ||
  (n instanceof ng.TmplAstForLoopBlock && !n.empty) ||
  (n instanceof ng.TmplAstSwitchBlock && cases(n).every((c) => c.expression != null && !(c.cases ?? []).some((x) => x.expression == null))) ||
  (isContainer(n) && visible(n.children).every(canVanish));

// the elements a list puts in its own child slots, in order, and whether each can be the list's last child (everything
// after it may vanish)
function children(list, last = true, out = []) {
  const vis = visible(list);
  vis.forEach((n, i) => {
    const isLast = last && vis.slice(i + 1).every(canVanish);
    if (n instanceof ng.TmplAstForLoopBlock) {
      children(n.children, false, out);
      if (n.empty) children(n.empty.children, isLast, out);
    } else if (n instanceof ng.TmplAstIfBlock) for (const b of n.branches) children(b.children, isLast, out);
    else if (n instanceof ng.TmplAstSwitchBlock) for (const c of cases(n)) children(c.children, isLast, out);
    else if (n instanceof ng.TmplAstDeferredBlock || isContainer(n)) children(n.children ?? [], isLast, out);
    else if (n instanceof ng.TmplAstElement) out.push({ n, last: isLast });
  });
  return out;
}
const kids = (n) => [...(n.branches ?? []), ...cases(n), ...(n.children ?? []), ...(n.empty ? [n.empty] : [])];
// an element's classes: the static class attribute, plus the string literals of a [class] binding, read inline
// (`[class]="cx('space-y-3', x)"`) or from the component's computed (`[class]="boxCls()"` with
// `boxCls = computed(() => cx("@container space-y-6", …))`)
const classOf = (n, src) => {
  const own = (n.attributes ?? []).find((a) => a.name === "class")?.value ?? "";
  const bound = (n.inputs ?? []).find((a) => a.name === "class");
  const expr = bound?.value?.source ?? "";
  const lits = [...expr.matchAll(/["']([^"']*)["']/g)].map((x) => x[1]);
  const fn = expr.trim().match(/^(\w+)\(\)$/)?.[1];
  if (fn) {
    const def = src.match(new RegExp(`\\b${fn}\\s*=\\s*computed\\(\\s*\\(\\)\\s*=>\\s*cx\\(([^;]*?)\\)\\s*\\)`));
    if (def) lits.push(...[...def[1].matchAll(/["']([^"']*)["']/g)].map((x) => x[1]));
  }
  return [own, ...lits].join(" ");
};

let found = 0;
const LIST = /(?:^|\s)((?:space|divide)-[xy])(?=-|\s|$)/;
for (const { f, src } of all) {
  for (const m of src.matchAll(/@Component\(\{([\s\S]*?)\btemplate:\s*`([\s\S]*?)`/g)) {
    const tplStart = m.index + m[0].length - m[2].length - 2; // the template's opening backtick
    const lineOf = (span) => src.slice(0, tplStart + 1).split("\n").length + span.start.line;
    const { nodes, errors } = ng.parseTemplate(m[2], f, { preserveWhitespaces: false });
    if (errors?.length) continue; // the compiler reports these itself
    const say = (n, why) => {
      found++;
      console.log(`${relative(ROOT, f).replaceAll("\\", "/")}:${lineOf(n.sourceSpan)}: <${n.name}> ${why}`);
    };
    // the host's own static class makes the template's top level a list too (`host: { class: "block space-y-4" }`)
    const hostCls = m[1].match(/host:\s*\{[^}]*?\bclass:\s*"([^"]*)"/)?.[1] ?? "";
    const check = (util, list) => {
      const kidsOf = children(list);
      kidsOf.forEach((c, i) => {
        const r = contents.get(c.n.name);
        if (r != null && util !== "space-y" && !c.last) say(c.n, `has a display: contents host in a ${util} list: what ${util} puts after it is lost`);
        // a `gap` input (the list's margin class, spaced by the component itself) settles it
        const gapped = [...(c.n.attributes ?? []), ...(c.n.inputs ?? [])].some((a) => a.name === "gap");
        if (r != null && r > 1 && util === "space-y" && c.last && !gapped) say(c.n, `can render ${r} roots and end a space-y list: React gaps all but its last root, Angular none (give it a gap input)`);
        // a hidden host that can end the list matters only after something visible
        const afterVisible = kidsOf.slice(0, i).some((p) => !hidden.has(p.n.name));
        if (hidden.has(c.n.name) && c.last && afterVisible) say(c.n, `is a hidden host at the end of a ${util} list: the visible child before it gets an extra ${util.startsWith("space") ? "gap" : "line"}`);
      });
    };
    const walk = (list) => {
      for (const n of list) {
        // space-x/y put a margin, divide-x/y a border, on every child but the last
        const util = n instanceof ng.TmplAstElement && classOf(n, src).match(LIST)?.[1];
        if (util) check(util, n.children);
        walk(kids(n));
      }
    };
    const hostUtil = hostCls.match(LIST)?.[1];
    if (hostUtil) check(hostUtil, nodes);
    walk(nodes);
  }
}
console.log(`${found} list gaps Angular loses or adds (${contents.size} contents hosts, ${hidden.size} hidden hosts)`);
process.exitCode = found ? 1 : 0;
