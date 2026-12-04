// Slotted content Angular cannot place. A component picks its slots with <ng-content select="[slot=x]">, and Angular
// sorts the parent's content into them when it compiles the parent: by each root node's own attributes. A control-flow
// block counts only when it holds exactly one element, which then stands for the block. So
//   <div uiFigure>@if (a) {@if (b) {<span slot="value">…</span>}}</div>
// projects nothing into "value": the outer block's root is another block, not an element, so the content goes to the
// default slot (and a component without one drops it). The compiler warns (NG8011) only when one block has several roots;
// the nested case is silent. Here the Overview's key figures lost their amounts this way.
//
// Lists each element with a `slot` attribute that is (a) inside two or more nested blocks before its host element, (b)
// in a block with more than one root, or (c) whose nearest element is not a component host (a ui-*/app-* tag, or one with
// a uiX attribute), so it is not projected on its own.
//
// Also, on the receiving side: (d) a component template with the same <ng-content select> twice (say one per @if branch).
// The compiler keeps both as separate slots and the runtime gives each node to the FIRST slot whose selector matches
// (matchingProjectionSlotIndex), so the second placeholder never receives anything; with two default <ng-content />
// the last one wins instead. The stage bar's hint vanished this way on the Statement of Loss. Fix: one
// <ng-template #x><ng-content select="…" /></ng-template> rendered with ngTemplateOutlet in each branch.
//
// Run from frontend-ng/ with the portable Node:  node scripts/check_slots.mjs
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

const BLOCKS = [
  ng.TmplAstIfBlockBranch,
  ng.TmplAstForLoopBlock,
  ng.TmplAstForLoopBlockEmpty,
  ng.TmplAstSwitchBlockCase,
  ng.TmplAstDeferredBlock,
  ng.TmplAstDeferredBlockError,
  ng.TmplAstDeferredBlockLoading,
  ng.TmplAstDeferredBlockPlaceholder,
  ...(ng.TmplAstSwitchBlockCaseGroup ? [ng.TmplAstSwitchBlockCaseGroup] : []),
].filter(Boolean);
const isBlock = (n) => BLOCKS.some((B) => n instanceof B);
const isEl = (n) => n instanceof ng.TmplAstElement || (n instanceof ng.TmplAstTemplate && n.tagName);
const attrs = (n) => [...(n.attributes ?? []), ...(n.inputs ?? [])].map((a) => a.name);
const isHost = (n) => {
  const tag = n.name ?? n.tagName ?? "";
  return /^(ui|app)-/.test(tag) || attrs(n).some((a) => /^ui[A-Z]/.test(a));
};
// the nodes a block or element puts on the page (whitespace-only text is gone with preserveWhitespaces: false)
const roots = (n) => (n.children ?? []).filter((c) => !(c instanceof ng.TmplAstText && !c.value.trim()) && !(c instanceof ng.TmplAstLetDeclaration));
const kids = (n) => [
  ...(n.branches ?? []),
  ...(n.cases ?? []),
  ...(n.groups ?? []),
  ...(n.children ?? []),
  ...(n.empty ? [n.empty] : []),
  ...(n.placeholder ? [n.placeholder] : []),
  ...(n.loading ? [n.loading] : []),
  ...(n.error ? [n.error] : []),
];

let found = 0;
for (const f of files(APP)) {
  const src = readFileSync(f, "utf8");
  for (const m of src.matchAll(/template:\s*`([\s\S]*?)`/g)) {
    const tpl = m[1];
    const lineOf = (span) => src.slice(0, m.index + m[0].indexOf("`") + 1).split("\n").length + span.start.line;
    const { nodes, errors } = ng.parseTemplate(tpl, f, { preserveWhitespaces: false });
    if (errors?.length) continue; // the compiler reports these itself
    const say = (n, why) => {
      found++;
      console.log(`${relative(ROOT, f).replaceAll("\\", "/")}:${lineOf(n.sourceSpan)}: <${n.name ?? n.tagName} slot=…> ${why}`);
    };
    const walk = (list, host, chain) => {
      for (const n of list) {
        if (isEl(n)) {
          if (attrs(n).includes("slot") && host) {
            if (!isHost(host)) say(n, `sits in a plain <${host.name ?? host.tagName}>, so it is not projected on its own`);
            else if (chain.length >= 2) say(n, `is inside ${chain.length} nested blocks: Angular projects it into the default slot, not its own`);
            else if (chain.length === 1 && roots(chain[0]).length > 1) say(n, "shares its block with other nodes: the block goes to the default slot (NG8011)");
          }
          walk(kids(n), n, []);
        } else if (isBlock(n)) walk(kids(n), host, [...chain, n]);
        else walk(kids(n), host, chain);
      }
    };
    walk(nodes, null, []);
    // (d) the same <ng-content select> twice in one template
    const seen = new Map();
    const scan = (list) => {
      for (const n of list) {
        if (n instanceof ng.TmplAstContent) seen.set(n.selector, [...(seen.get(n.selector) ?? []), n]);
        scan(kids(n));
      }
    };
    scan(nodes);
    for (const [sel, list] of seen) {
      if (list.length < 2) continue;
      const keep = sel === "*" ? "the last" : "the first";
      for (const n of sel === "*" ? list.slice(0, -1) : list.slice(1)) {
        found++;
        console.log(
          `${relative(ROOT, f).replaceAll("\\", "/")}:${lineOf(n.sourceSpan)}: <ng-content select="${sel}"> appears ${list.length} times: Angular fills only ${keep}, so this one stays empty`,
        );
      }
    }
  }
}
console.log(`${found} slotted elements Angular cannot place`);
process.exitCode = found ? 1 : 0;
