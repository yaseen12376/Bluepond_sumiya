#!/usr/bin/env node
/* The React app's framework-free modules, reused as they are: the API types, the API client, the formatters, the stage
 * table, the document types and the design tokens (index.css). This copies them byte for byte from frontend/src into
 * src/app/lib/ (same relative paths, so their own imports keep working).
 *
 *   node scripts/sync-shared.mjs           copy (run after the React side changes one of them)
 *   node scripts/sync-shared.mjs --check   exit 1 and list the files that differ, change nothing
 *
 * Nothing in src/app/lib/ is edited by hand: Angular-only code lives next to it (core/, ui/, shell/, pages/). */
import { existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const ng = join(here, "..");
const react = join(ng, "..", "frontend", "src");
const lib = join(ng, "src", "app", "lib");

const FILES = ["api.ts", "format.ts", "stages.ts", "docTypes.ts", "types.ts", "index.css", "components/estimate/names.ts"];
const DIRS = ["types"];

const check = process.argv.includes("--check");

function listed() {
  const out = [...FILES];
  for (const d of DIRS) for (const f of readdirSync(join(react, d))) if (f.endsWith(".ts")) out.push(`${d}/${f}`);
  return out.sort();
}

const wanted = listed();
const stale = [];
for (const d of DIRS) {
  const dir = join(lib, d);
  if (!existsSync(dir)) continue;
  for (const f of readdirSync(dir)) if (!wanted.includes(`${d}/${f}`)) stale.push(`${d}/${f}`);
}

const differ = [];
for (const rel of wanted) {
  const src = readFileSync(join(react, rel));
  const dst = join(lib, rel);
  const same = existsSync(dst) && Buffer.compare(src, readFileSync(dst)) === 0;
  if (same) continue;
  differ.push(rel);
  if (!check) {
    mkdirSync(dirname(dst), { recursive: true });
    writeFileSync(dst, src);
  }
}
if (!check) for (const rel of stale) rmSync(join(lib, rel));

if (check) {
  if (differ.length || stale.length) {
    for (const f of differ) console.log(`differs: ${f}`);
    for (const f of stale) console.log(`removed in React: ${f}`);
    process.exit(1);
  }
  console.log(`${wanted.length} shared files match frontend/src`);
} else {
  console.log(differ.length || stale.length ? `copied ${differ.length}, removed ${stale.length}` : `${wanted.length} shared files already match`);
}
