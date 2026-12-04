// List wrappers Angular adds around projected content in a flex or grid component. React often put `children` straight
// into its flex row: an icon and its words, or a count span and its label, became separate flex items with the row's
// `gap` between them. An Angular component that wraps `<ng-content />` in an element of its own puts all of it in one
// box instead: a 3 px space where React had a 6 px gap, and (the box being a block-level flex item) a line break in
// copied text. The pill did this until `pill-own` became `display: contents`.
//
// A wrapper is fine when React has the same element: the script looks for its class list (as a set, without the
// Angular-only `empty:hidden`, which stands in for React's `{children && …}`) among React's className strings. What it
// prints has no React counterpart: give the wrapper `class="contents"`, or check the React file and say why it differs.
//
// Run from frontend-ng/ with the portable Node:  node scripts/check_wrappers.mjs
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import * as ng from "@angular/compiler";

const ROOT = join(fileURLToPath(new URL(".", import.meta.url)), "..");
const APP = join(ROOT, "src", "app");
const REACT = join(ROOT, "..", "frontend", "src");

function* files(dir, ext) {
  for (const name of readdirSync(dir)) {
    const p = join(dir, name);
    if (statSync(p).isDirectory()) yield* files(p, ext);
    else if (ext.some((e) => p.endsWith(e)) && !/\.(spec|test)\.tsx?$/.test(p)) yield p;
  }
}
const ANGULAR_ONLY = new Set(["empty:hidden"]);
const key = (cls) => [...new Set(cls.split(/\s+/).filter((c) => c && !ANGULAR_ONLY.has(c)))].sort().join(" ");

// every static className React writes, as a class set
const reactClasses = new Set();
for (const f of files(REACT, [".tsx"])) {
  for (const m of readFileSync(f, "utf8").matchAll(/className="([^"]*)"/g)) reactClasses.add(key(m[1]));
}

const FLEX = /(?:^|\s)(?:inline-)?(?:flex|grid)(?=\s|$)/;
let found = 0;
for (const f of files(APP, [".ts"])) {
  const src = readFileSync(f, "utf8");
  for (const m of src.matchAll(/@Component\(\{([\s\S]*?)\btemplate:\s*`([\s\S]*?)`/g)) {
    const head = m[1];
    // the host's classes: static, or the string literals of the computed its [class] binds (in the class that follows)
    let cls = head.match(/host:\s*\{[^}]*?\bclass:\s*"([^"]*)"/)?.[1] ?? "";
    const bound = head.match(/"\[class\]":\s*"(\w+)\(\)"/)?.[1];
    if (bound) {
      const rest = src.slice(m.index + m[0].length);
      const def = rest.match(new RegExp(`\\b${bound}\\s*=\\s*computed\\(([\\s\\S]*?)\\n\\s*\\);`));
      if (def) cls += " " + [...def[1].matchAll(/["']([^"']*)["']/g)].map((x) => x[1]).join(" ");
    }
    if (!FLEX.test(cls)) continue;
    const { nodes, errors } = ng.parseTemplate(m[2], f, { preserveWhitespaces: false });
    if (errors?.length) continue; // the compiler reports these itself
    const tplStart = m.index + m[0].length - m[2].length - 1;
    const lineOf = (span) => src.slice(0, tplStart).split("\n").length + span.start.line;
    // only the template's top level sits in the host's row; blocks and ng-container are see-through
    const walk = (list) => {
      for (const x of list) {
        if (x instanceof ng.TmplAstElement && x.name !== "ng-container") {
          const wraps = (x.children ?? []).some((c) => c instanceof ng.TmplAstContent && c.selector === "*");
          const own = (x.attributes ?? []).find((a) => a.name === "class")?.value ?? "";
          if (wraps && !/(?:^|\s)contents(?:\s|$)/.test(own) && !reactClasses.has(key(own))) {
            found++;
            console.log(`${relative(ROOT, f).replaceAll("\\", "/")}:${lineOf(x.sourceSpan)}: <${x.name} class="${own}"> wraps the content of a ${cls.match(FLEX)[0].trim()} host, and React has no such element`);
          }
          continue;
        }
        walk([...(x.children ?? []), ...(x.branches ?? []), ...(x.cases ?? []), ...(x.groups ?? [])]);
      }
    };
    walk(nodes);
  }
}
console.log(`${found} wrappers Angular adds inside a flex or grid component (${reactClasses.size} React class lists)`);
process.exitCode = found ? 1 : 0;
