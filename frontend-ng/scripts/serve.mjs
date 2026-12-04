// `ng serve` from any folder (the preview launcher starts in the repo root, and the CLI looks for angular.json in the
// current folder). Run it with the portable Node: .node/node-v24.23.0-win-x64/node.exe scripts/serve.mjs [ng serve args].
// In-process, so stopping this process stops the dev server too (no orphaned child on Windows).
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const ng = join(root, "node_modules", "@angular", "cli", "bin", "ng.js");
process.chdir(root);
// the CLI and its workers look up `node` on PATH: put this Node first, never the system one
process.env.PATH = `${dirname(process.execPath)};${process.env.PATH ?? ""}`;
process.argv = [process.execPath, ng, "serve", ...process.argv.slice(2)];
await import(pathToFileURL(ng).href);
