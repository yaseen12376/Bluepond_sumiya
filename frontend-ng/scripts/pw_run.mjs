// Runs a parity run.js (written by parity.py gen) in a private headless Chrome, so the parity checks never wait on, or
// take over, the shared Playwright MCP browser (one profile, C:\Users\asus\.claude\playwright-profile, that every
// session's MCP server locks). Usage, from frontend-ng/ with the portable Node:
//   .node/node-v24.23.0-win-x64/node.exe scripts/pw_run.mjs .parity/<run>/run.js
// It prints run.js's result (text differences and console errors) and saves it as .parity/<run>/result.json.
// playwright-core comes from the npx cache of @playwright/mcp (already on this machine; nothing is downloaded). Set
// PW_CORE to a playwright-core folder to use another copy.
import { existsSync, readdirSync, readFileSync, writeFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join, resolve } from "node:path";

function findCore() {
  if (process.env.PW_CORE) return process.env.PW_CORE;
  const npx = join(process.env.LOCALAPPDATA ?? "", "npm-cache", "_npx");
  for (const d of existsSync(npx) ? readdirSync(npx) : []) {
    const p = join(npx, d, "node_modules", "playwright-core");
    if (existsSync(join(p, "package.json"))) return p;
  }
  throw new Error("playwright-core not found in the npx cache; set PW_CORE");
}

const file = resolve(process.argv[2] ?? "");
if (!existsSync(file)) throw new Error(`no run file: ${file}`);
const require = createRequire(import.meta.url);
const { chromium } = require(findCore());
// run.js is one expression, `async (page) => {...}`, the shape the MCP tool browser_run_code_unsafe takes
const run = (0, eval)(`(${readFileSync(file, "utf8")})`);
const browser = await chromium.launch({ channel: "chrome", headless: true });
try {
  const ctx = await browser.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  const res = await run(page);
  const out = join(dirname(file), "result.json");
  writeFileSync(out, JSON.stringify(res, null, 1), "utf8");
  const pages = res.pages ?? [];
  const differ = pages.filter((p) => p.text !== "same");
  console.log(`${pages.length} shots, ${pages.length - differ.length} with the same text, ${differ.length} differing`);
  for (const p of differ) console.log(JSON.stringify(p));
  if (res.errors?.length) console.log("console errors:\n" + res.errors.join("\n"));
  console.log(out.replaceAll("\\", "/"));
} finally {
  await browser.close();
}
