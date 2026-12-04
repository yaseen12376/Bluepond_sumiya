"""Parity checks for the Angular port: React (ng sandbox, :8006) and Angular (ng serve, :4206) side by side.

    backend/.venv/Scripts/python frontend-ng/scripts/parity.py gen <run> --routes /nope,/claims/{claim}/nope
        [--user rachel] [--out-routes /login] [--widths 1440,390] [--schemes light,dark] [--settle 1200]
    -> run the printed run.js with the Playwright MCP tool browser_run_code_unsafe (filename = that path)
    backend/.venv/Scripts/python frontend-ng/scripts/parity.py gen <run> --plan <plan.json>
    backend/.venv/Scripts/python frontend-ng/scripts/parity.py diff <run>

A plan file: {"user": "rachel", "out": [<route>...], "in": [<route>...]}, where a route is a path or
{"route": "/nope", "name": "account-menu", "widths": [1440], "steps": [{"click": "<css>"}, {"press": "Control+k"},
{"hover": "<css>"}, {"fill": "<css>", "text": "..."}, {"wait": 300}]}: the steps run after the page settles, and the
screenshot is taken once the requests they started have finished (+600 ms), or after "after": <ms> for UI that leaves
on a timer.

- `gen` writes frontend-ng/.parity/<run>/run.js, a Playwright function that screenshots every route on both sides at
  each width and colour scheme (reduced motion on, so reveals and count-ups land at once), signed out for --out-routes
  and signed in as --user for --routes. `{claim}` in a route is the first claim on the dashboard. It returns the
  visible-text differences (#root innerText, line by line) and console errors. gen signs in to the sandbox API itself
  with the test-suite password (read from backend/tests/conftest.py, never printed) and hands run.js only the sandbox
  session cookie, which the MCP tool echoes back harmlessly (the sandbox signs sessions with its own random key).
- `diff` compares the screenshot pairs and prints a markdown table: page heights, the share of pixels that differ (raw,
  and "solid": what is left after a 3x3 erosion, so text anti-aliasing noise drops out), and where the solid
  differences are (boxes, CSS px). For each pair that differs it writes <name>_diff.png: Angular, with differing pixels
  in magenta. `crop` puts React above Angular for given boxes, zoomed (see crop()).
"""
import importlib.util
import json
import os
import sys
from pathlib import Path

NG = Path(__file__).resolve().parents[1]
BACKEND = NG.parent / "backend"
OUT = NG / ".parity"
ORIGINS = {"react": "http://127.0.0.1:8006", "ng": "http://127.0.0.1:4206"}


def _arg(flag: str, default: str | None = None) -> str | None:
    return sys.argv[sys.argv.index(flag) + 1] if flag in sys.argv else default


def _session(user: str) -> dict:
    """Signs in to the sandbox (never the real server) and returns its session cookie, for Playwright's addCookies."""
    import urllib.request

    spec = importlib.util.spec_from_file_location("pcr_fixture", BACKEND / "tests" / "conftest.py")
    spec.loader.exec_module(importlib.util.module_from_spec(spec))  # sets the test-suite passwords in os.environ
    # the testing super admin has its own test-suite password (conftest); the sandbox runs with SUPERADMIN on
    pw = os.environ["SUPERADMIN_PASSWORD"] if user == "superadmin" else os.environ["DEMO_PASSWORD"]
    body = json.dumps({"username": user, "password": pw}).encode()
    req = urllib.request.Request(ORIGINS["react"] + "/api/auth/login", body, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        for h in r.headers.get_all("Set-Cookie") or []:
            name, _, rest = h.partition("=")
            if name.strip() == "pcr_session":
                return {"name": "pcr_session", "value": rest.split(";")[0], "domain": "127.0.0.1", "path": "/",
                        "httpOnly": True, "sameSite": "Lax"}
    raise SystemExit("sign-in gave no session cookie")


JS = r"""async (page) => {
  const CFG = __CFG__;
  const ctx = page.context();
  const res = { pages: [], errors: [] };
  let side = "", route = "";
  page.on("console", (m) => { if (m.type() === "error") res.errors.push(`${side} ${route}: ${m.text().slice(0, 300)}`); });
  page.on("pageerror", (e) => res.errors.push(`${side} ${route}: pageerror ${String(e).slice(0, 300)}`));
  // requests in flight, so a shot waits for what an action fetched (a palette's claim list, a drawer's detail)
  let inflight = 0;
  page.on("request", () => inflight++);
  page.on("requestfinished", () => inflight--);
  page.on("requestfailed", () => inflight--);
  const quiet = async (ms = 500, max = 8000) => {
    const t0 = Date.now();
    let since = Date.now();
    while (Date.now() - t0 < max) {
      if (inflight > 0) since = Date.now();
      else if (Date.now() - since >= ms) return;
      await page.waitForTimeout(50);
    }
  };
  const slug = (r) => (r.replace(/[^a-z0-9]+/gi, "-").replace(/^-|-$/g, "") || "root").slice(0, 60);
  const norm = (t) => t.replace(/ /g, " ").split("\n").map((l) => l.replace(/\s+/g, " ").trim()).filter(Boolean);
  const textOf = () => page.evaluate(() => document.getElementById("root")?.innerText ?? "");
  const diffLines = (a, b) => {
    const count = (xs) => xs.reduce((m, x) => m.set(x, (m.get(x) ?? 0) + 1), new Map());
    const ca = count(a), cb = count(b), onlyA = [], onlyB = [];
    for (const [l, n] of ca) for (let i = 0; i < n - (cb.get(l) ?? 0); i++) onlyA.push(l);
    for (const [l, n] of cb) for (let i = 0; i < n - (ca.get(l) ?? 0); i++) onlyB.push(l);
    const order = a.join("\n") === b.join("\n") ? "" : onlyA.length || onlyB.length ? "" : "same lines, other order";
    return { onlyReact: onlyA.slice(0, 12), onlyNg: onlyB.slice(0, 12), order };
  };
  // every shot starts with the default theme and an open sidebar (cleared at each document start, so no extra page load)
  await ctx.addInitScript(() => { try { localStorage.removeItem("pcr-theme"); localStorage.removeItem("pcr-rail"); } catch {} });
  for (const phase of CFG.phases) {
    await ctx.clearCookies();
    let claim = "";
    if (phase.cookie) {
      await ctx.addCookies([phase.cookie]);
      if (phase.routes.some((x) => (typeof x === "string" ? x : x.route).includes("{claim}"))) {
        const d = await (await page.request.get(CFG.api + "/api/dashboard")).json();
        claim = d.claims?.[0]?.id ?? "";
      }
    }
    // warm-up: the first load after a sign-in is slow on both sides (cold caches); measure from the second
    for (const origin of Object.values(CFG.origins)) {
      const first = phase.routes[0];
      await page.goto(origin + (typeof first === "string" ? first : first.route).replace("{claim}", encodeURIComponent(claim)), { waitUntil: "load" });
      await page.waitForLoadState("networkidle", { timeout: 15000 }).catch(() => {});
    }
    for (const vp of CFG.viewports) {
      await page.setViewportSize(vp);
      for (const scheme of CFG.schemes) {
        await page.emulateMedia({ colorScheme: scheme, reducedMotion: "reduce" });
        for (const spec of phase.routes) {
          const sc = typeof spec === "string" ? { route: spec } : spec;
          if (sc.widths && !sc.widths.includes(vp.width)) continue;
          const r0 = sc.name ?? sc.route;
          route = sc.route.replace("{claim}", encodeURIComponent(claim));
          const texts = {};
          for (const [s, origin] of Object.entries(CFG.origins)) {
            side = s;
            await page.goto(origin + route, { waitUntil: "load" });
            await page.waitForLoadState("networkidle", { timeout: 8000 }).catch(() => {});
            await page.evaluate(() => document.fonts.ready);
            await page.waitForTimeout(CFG.settle);
            const name = `${slug(r0)}_${vp.width}_${scheme}`;
            // a step that fails (a control that never shows up, say while the dev server rebuilds) is recorded and the
            // shot is still taken, so one missing button does not end the whole run
            try {
              for (const st of sc.steps ?? []) {
                if (st.click) await page.locator(st.click).first().click({ timeout: 5000 });
                if (st.hover) await page.locator(st.hover).first().hover({ timeout: 5000 });
                if (st.fill) await page.locator(st.fill).first().fill(st.text ?? "", { timeout: 5000 });
                if (st.press) await page.keyboard.press(st.press);
                if (st.select) await page.locator(st.select).first().selectOption(st.value ?? "", { timeout: 5000 });
                if (st.wait) await page.waitForTimeout(st.wait);
              }
            } catch (e) {
              res.errors.push(`${s} ${name}: step failed (${String(e).slice(0, 160)})`);
            }
            if (sc.steps?.length) {
              // `after`: a fixed wait instead, for UI that leaves on a timer (the "g" hint) and must be shot while shown
              if (sc.after !== undefined) await page.waitForTimeout(sc.after);
              else {
                await quiet();
                await page.waitForTimeout(600);
              }
            }
            // the dev server covers the page with its overlay while a file fails to compile (another porter mid-save):
            // such a shot measures the overlay, not the port, so it is named in the errors to re-run later
            if (s === "ng" && (await page.locator("vite-error-overlay").count())) res.errors.push(`ng ${name}: dev-server compile error overlay (re-run this shot)`);
            // one slow shot (a very tall page while the machine is busy) must not end the whole run: retry once with a
            // longer timeout, then record it and go on
            try {
              await page.screenshot({ path: `${CFG.dir}/${name}_${s}.png`, fullPage: true, timeout: 30000 }).catch(() =>
                page.screenshot({ path: `${CFG.dir}/${name}_${s}.png`, fullPage: true, timeout: 60000 }));
            } catch (e) {
              res.errors.push(`${s} ${name}: screenshot failed (${String(e).slice(0, 160)})`);
            }
            texts[s] = { url: page.url().replace(origin, ""), lines: norm(await textOf()) };
          }
          const d = diffLines(texts.react.lines, texts.ng.lines);
          const same = !d.onlyReact.length && !d.onlyNg.length && !d.order;
          const urls = texts.react.url === texts.ng.url ? texts.ng.url : `react ${texts.react.url} | ng ${texts.ng.url}`;
          res.pages.push(same ? { page: `${r0} ${vp.width} ${scheme}`, url: urls, text: "same" } : { page: `${r0} ${vp.width} ${scheme}`, url: urls, ...d });
        }
      }
    }
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.emulateMedia({ colorScheme: null, reducedMotion: null });
  res.errors = [...new Set(res.errors)].slice(0, 30);
  return res;
}"""


def gen(run: str) -> None:
    d = OUT / run
    d.mkdir(parents=True, exist_ok=True)
    for f in d.glob("*.png"):
        f.unlink()
    (d / "result.json").unlink(missing_ok=True)
    split = lambda s: [x for x in (s or "").split(",") if x]
    plan = json.loads(Path(_arg("--plan")).read_text(encoding="utf-8")) if _arg("--plan") else {}
    out_routes = plan.get("out") or split(_arg("--out-routes"))
    in_routes = plan.get("in") or split(_arg("--routes"))
    phases = []
    if out_routes:
        phases.append({"cookie": None, "routes": out_routes})
    if in_routes:
        phases.append({"cookie": _session(plan.get("user") or _arg("--user", "rachel")), "routes": in_routes})
    cfg = {
        "origins": ORIGINS,
        "api": ORIGINS["react"],
        "phases": phases,
        "viewports": [{"width": int(w), "height": 900 if int(w) >= 768 else 844} for w in split(_arg("--widths", "1440,390"))],
        "schemes": split(_arg("--schemes", "light,dark")),
        "settle": int(_arg("--settle", "1500")),
        "dir": d.as_posix(),
    }
    (d / "run.js").write_text(JS.replace("__CFG__", json.dumps(cfg)), encoding="utf-8")
    print((d / "run.js").as_posix())


def diff(run: str) -> None:
    import cv2
    import numpy as np

    d = OUT / run
    rows = []
    for a_path in sorted(d.glob("*_react.png")):
        name = a_path.name[: -len("_react.png")]
        b_path = d / f"{name}_ng.png"
        if not b_path.exists():
            rows.append(f"| {name} | | | no Angular shot | |")
            continue
        a, b = cv2.imread(str(a_path)), cv2.imread(str(b_path))
        h, w = min(a.shape[0], b.shape[0]), min(a.shape[1], b.shape[1])
        mask = cv2.absdiff(a[:h, :w], b[:h, :w]).max(axis=2) > 40
        solid = cv2.erode(mask.astype(np.uint8), np.ones((3, 3), np.uint8)).astype(bool)
        pct, pct_solid = 100 * mask.mean(), 100 * solid.mean()
        boxes = []
        if solid.any():
            grown = cv2.dilate(solid.astype(np.uint8), np.ones((9, 9), np.uint8))
            n, _, stats, _ = cv2.connectedComponentsWithStats(grown)
            big = sorted((s for s in stats[1:]), key=lambda s: -s[4])[:4]
            boxes = [f"{x},{y} {bw}x{bh}" for x, y, bw, bh, _ in big]
        if mask.any():
            out = b.copy()
            out[:h, :w][mask] = (255, 0, 255)
            cv2.imwrite(str(d / f"{name}_diff.png"), out)
        else:
            (d / f"{name}_diff.png").unlink(missing_ok=True)
        size = f"{a.shape[0]}" if a.shape[:2] == b.shape[:2] else f"**{a.shape[1]}x{a.shape[0]} vs {b.shape[1]}x{b.shape[0]}**"
        rows.append(f"| {name} | {size} | {pct:.2f}% | {pct_solid:.3f}% | {'; '.join(boxes) or 'none'} |")
    print("| Shot | Height (React vs Angular) | Pixels differing | Solid | Where, solid (x,y wxh) |")
    print("|---|---|---|---|---|")
    print("\n".join(rows))


def crop(run: str) -> None:
    """parity.py crop <run> <shot> x,y,w,h [x,y,w,h ...]: React above Angular for each box, 2x, padded by 24 px, in
    <shot>_crop.png (to look at a difference without opening the full pages)."""
    import cv2
    import numpy as np

    d, shot = OUT / run, sys.argv[3]
    a, b = cv2.imread(str(d / f"{shot}_react.png")), cv2.imread(str(d / f"{shot}_ng.png"))
    tiles = []
    for box in sys.argv[4:]:
        x, y, w, h = (int(v) for v in box.split(","))
        x0, y0 = max(0, x - 24), max(0, y - 24)
        x1, y1 = x + w + 24, y + h + 24
        pair = [im[y0:y1, x0:x1] for im in (a, b)]
        width = max(p.shape[1] for p in pair)
        pair = [cv2.copyMakeBorder(p, 0, 4, 0, width - p.shape[1], cv2.BORDER_CONSTANT, value=(0, 200, 0)) for p in pair]
        tiles.append(cv2.resize(np.vstack(pair), None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST))
    width = max(t.shape[1] for t in tiles)
    tiles = [cv2.copyMakeBorder(t, 0, 12, 0, width - t.shape[1], cv2.BORDER_CONSTANT, value=(255, 0, 255)) for t in tiles]
    cv2.imwrite(str(d / f"{shot}_crop.png"), np.vstack(tiles))
    print((d / f"{shot}_crop.png").as_posix())


if __name__ == "__main__":
    cmd, name = sys.argv[1], sys.argv[2]
    {"gen": gen, "diff": diff, "crop": crop}[cmd](name)
