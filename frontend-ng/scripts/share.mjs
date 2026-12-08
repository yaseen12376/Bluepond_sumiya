// Serve the built Angular UI (dist/) and pass /api and /files to the live backend, so the new UI can sit on its own
// link (a second cloudflared quick tunnel) next to the live React app on :8000. No dependencies: Node's http module.
//   .node/node-v24.23.0-win-x64/node.exe scripts/share.mjs [--port 4300] [--api http://127.0.0.1:8000] [--dir dist]
// Build first: npx ng build. Requests are streamed both ways (uploads, file downloads), with the Host header kept, as
// the dev proxy does (changeOrigin false).
import { createReadStream, statSync } from "node:fs";
import { createServer, request } from "node:http";
import { dirname, extname, join, normalize, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";

const arg = (name, fallback) => {
  const i = process.argv.indexOf(`--${name}`);
  return i > 0 && process.argv[i + 1] ? process.argv[i + 1] : fallback;
};
const root = join(dirname(fileURLToPath(import.meta.url)), "..");
const port = Number(arg("port", "4300"));
const api = new URL(arg("api", "http://127.0.0.1:8000"));
const dir = resolve(root, arg("dir", "dist"));
const TYPES = {
  ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
  ".json": "application/json", ".svg": "image/svg+xml", ".png": "image/png", ".jpg": "image/jpeg", ".ico": "image/x-icon",
  ".woff2": "font/woff2", ".woff": "font/woff", ".txt": "text/plain; charset=utf-8", ".map": "application/json",
};

function proxied(url) {
  return url === "/api" || url.startsWith("/api/") || url.startsWith("/api?") || url.startsWith("/files/");
}

function proxy(req, res) {
  const up = request(
    { hostname: api.hostname, port: api.port || 80, method: req.method, path: req.url, headers: req.headers },
    (r) => {
      res.writeHead(r.statusCode ?? 502, r.headers);
      r.pipe(res);
    },
  );
  up.on("error", (e) => {
    if (!res.headersSent) res.writeHead(502, { "content-type": "text/plain" });
    res.end(`backend not reachable: ${e.code ?? e.message}`);
  });
  req.pipe(up);
}

function file(path) {
  try {
    const s = statSync(path);
    return s.isFile() ? s : null;
  } catch {
    return null;
  }
}

function serve(req, res) {
  if (req.method !== "GET" && req.method !== "HEAD") {
    res.writeHead(405, { allow: "GET, HEAD" }).end();
    return;
  }
  let rel;
  try {
    rel = decodeURIComponent(new URL(req.url, "http://x").pathname);
  } catch {
    res.writeHead(400).end();
    return;
  }
  let path = normalize(join(dir, rel));
  if (path !== dir && !path.startsWith(dir + sep)) {
    res.writeHead(404).end();
    return;
  }
  let st = file(path);
  if (!st) {
    // an app route (/claims/CLM-1/review): the single-page app answers it
    path = join(dir, "index.html");
    st = file(path);
    if (!st) {
      res.writeHead(503, { "content-type": "text/plain" }).end("not built: run npx ng build");
      return;
    }
  }
  const html = path.endsWith(".html");
  res.writeHead(200, {
    "content-type": TYPES[extname(path)] ?? "application/octet-stream",
    "content-length": st.size,
    // file names carry a content hash, so they never change; index.html must always be fresh
    "cache-control": html ? "no-cache" : "public, max-age=31536000, immutable",
  });
  if (req.method === "HEAD") res.end();
  else createReadStream(path).pipe(res);
}

createServer((req, res) => (proxied(req.url ?? "/") ? proxy(req, res) : serve(req, res))).listen(port, "127.0.0.1", () =>
  console.log(`new UI on http://127.0.0.1:${port} (files ${dir}, /api and /files -> ${api.origin})`),
);
