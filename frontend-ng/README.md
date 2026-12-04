# frontend-ng — the Angular screens

The client asked (meeting, 2 Dec 2026) for Angular instead of React. Only the screens are rewritten: the FastAPI server,
its API, the AI pipeline and the database stay exactly as they are. Every React file in `frontend/src` has a twin here
with the same path and name, the same Tailwind classes, texts and API calls, so the two can be compared screenshot by
screenshot. React (`frontend/`) stays the live UI until the switch is approved.

| | React (`frontend/`) | Angular (`frontend-ng/`) |
|---|---|---|
| Framework | React 19, React Router, TanStack Query | Angular 22.3 (standalone, signals, zoneless), Angular Router, TanStack Angular Query |
| Styling | Tailwind v4, `src/index.css` | the same `index.css` (a verbatim copy), Tailwind v4 via PostCSS |
| Icons | lucide-react | @lucide/angular |
| Overlays | portals | Angular CDK overlay |
| Tests | Vitest | Vitest (node, pure functions and services) |
| Build output | `backend/static` (served on :8000) | `frontend-ng/dist` (not served anywhere yet) |

## Running it

Angular 22 needs Node ≥ 24.15; a portable Node lives in `.node/` (git-ignored) so the system Node that builds React stays
untouched. From `frontend-ng/` in Git Bash:

```bash
export PATH="$PWD/.node/node-v24.23.0-win-x64:$PATH"
npm run -s typecheck        # TypeScript (does not read templates)
npm run -s typecheck:ng     # the Angular compiler: templates, bindings, inputs (~10 s)
npm run -s check:imports    # directives a template uses but does not import (slot=, uiButton, lucideX…)
npm run -s check:calls      # API endpoints, cache keys and toasts that differ from the React file
npm run -s check:spaces     # spaces between tags that Angular drops (--fix writes &ngsp;)
npm run -s check:slots      # slot content Angular cannot place, and <ng-content> placeholders that stay empty
npm run -s check:gaps       # list gaps a display: contents or hidden host loses or adds
npm run -s check:wrappers   # boxes Angular adds around projected content in a flex row (React had none there)
npm run -s check:breaks     # line breaks Angular shows as a space where React's JSX drops them
npm test                    # Vitest
npm run -s check:shared     # the verbatim copies in src/app/lib still match frontend/src
npx ng build                # writes dist/ (never backend/static)
```

The dev server is `node scripts/serve.mjs` (with the portable Node): `ng serve` on 127.0.0.1:4206, proxying `/api` and
`/files` to the parity sandbox on 127.0.0.1:8006 (`proxy.conf.json`). The sandbox is a copy of the database with
test-suite passwords and no model access: `backend/.venv/Scripts/python frontend-ng/scripts/ng_sandbox.py`.

## How it is organised

- `src/app/lib/` — verbatim copies of React's framework-free files (types, formatters, the API client, stage names, the
  stylesheet), kept in step by `scripts/sync-shared.mjs`. Never edited by hand.
- `src/app/ui/` — the design-system primitives (React's `components/ui.tsx`): buttons, cards, pills, tabs, menus,
  dialogs, drawers, tables, skeletons.
- `src/app/core/` — the shell's services: sign-in and permissions, theme, toasts, overlays, motion, router helpers.
- `src/app/components/`, `src/app/pages/`, `src/app/queries/`, `src/app/hooks.ts` — the twins of React's files.
- `PORTING.md` — the conventions every port follows. `API_INDEX.md` — every selector, input, output and slot
  (regenerate with `scripts/api_index.py`).

## Checking it against React

`scripts/parity.py` signs in to the sandbox, opens each page in React (:8006) and in Angular (:4206) at 1440 and 390 px,
light and dark, runs the plan's steps (open a menu, a drawer, a dialog — never confirming anything that changes data),
and compares the screenshots and the visible text:

```bash
# from frontend-ng/, the portable Node first on PATH
../backend/.venv/Scripts/python -I scripts/parity.py gen lists --plan scripts/plans/lists.json
node scripts/pw_run.mjs .parity/lists/run.js                   # a private headless Chrome
../backend/.venv/Scripts/python -I scripts/parity.py diff lists  # the table
../backend/.venv/Scripts/python -I scripts/parity.py crop lists <shot> x,y,w,h   # React above, Angular below
```

## Status (4 Dec 2026)

Every screen React shows has an Angular twin, checked against React page by page. React stays the live UI.

| React source (`frontend/src`) | Angular |
|---|---|
| 82 files: pages, components, hooks, queries | a twin each, same path and name (`pages/Reports.ts` holds only the Leadership tabs: React no longer routes `/reports`) |
| 18 framework-free files (types, formatters, API client, stage names) and `index.css` | verbatim copies in `src/app/lib`, kept in step by `check:shared` |
| `components/ui.tsx` | `src/app/ui/*` |
| `auth.tsx`, `theme.tsx`, `navstate.ts`, `components/motion.tsx` | services of the same name in `src/app/core/` |
| `Landing.tsx`, `main.tsx` | the `toLanding` guard, `src/main.ts` |
| `pages/Dashboard.tsx` | not ported: React imports it nowhere |

On 4 Dec at 01:18 no React file had been saved after its Angular twin (the newest React change,
`components/estimate/EstimateHeader.tsx` at 3 Dec 08:06, is ported).

Parity, final pass (4 Dec, 00:12 to 01:12): React's build and Angular side by side on the sandbox data, at 1440 and
390 px, light and dark. "Same text" compares the visible text line by line; "picture" means no difference left once
text anti-aliasing is filtered out, and the same page height.

| Plan | What it covers | Scenarios | Shots | Same text | Picture |
|---|---|---|---|---|---|
| `shell` | sign-in, 404, account menu, palette, shortcuts, AI chip, rail, More drawer, theme | 15 | 54 | 54 | 54 |
| `claim-header`, `claim-header2` | claim header, stage tracker, claim menu, remove dialog, insights drawer, claim 404 | 6 | 22 | 22 | 22 |
| `claim-pages` | every claim tab on the demo claim, the source viewer, document list layouts and search | 11 | 42 | 42 | 42 |
| `claim2` | CLM-78500: every tab, a second photo, every Adjuster section, Rooms | 16 | 64 | 64 | 64 |
| `estimate-tabs` | the nine Estimate tabs by address, Rooms included | 9 | 36 | 36 | 36 |
| `tabs-a` | Adjuster › Reports (both claims, an earlier report), Supporting's five tabs (both claims) | 13 | 52 | 52 | **50** |
| `tabs-b` | Initial Review's seven sections (both claims), Leadership's other three tabs | 17 | 68 | 68 | 68 |
| `rest-pages`, `actions` | Leadership, Intake, a review row opened, a settlement fold, a Leadership tab | 8 | 32 | 32 | 32 |
| `lists`, `admin` | Workbench (search, queues, View all), Audit Trail, Admin's four tabs, delete dialog | 13 | 50 | 50 | 50 |
| **All** | | **108** | **420** | **420** | **418** |

The two pictures that differ, and what else is not identical, none of it a port defect:
- CLM-78500 › Supporting › Invoices at 390 px: one invoice's subtitle measures 318.03 px in React (four text nodes,
  shaped one by one) and 318.00 px in Angular (one text node) in a 318 px box, so React wraps it and Angular does not
  (20 px of page height). Any other width or vendor name lands the same on both.
- Leadership shows the time of the request, so a run that crosses a minute shows 11:28 on one side and 11:29 on the other.
- The sandbox's job list moves while a run takes its shots, so a "Writing the Bottom line" banner can show on one side
  only; the full-page source viewer can catch one side's page image still sharpening (both pass on a re-shoot).
- `ng serve` logs `AbortError: Transition was skipped` (dev mode only; see PORTING.md).

Checks, all clean: `typecheck`, `typecheck:ng`, `typecheck:spec`, `check:imports` (387 templates), `check:calls`,
`check:spaces`, `check:breaks`, `check:slots`, `check:gaps`, `check:wrappers`, `check:shared` (19 files); Vitest 24 files,
118 tests. `npx ng build`: 26 s; the first load is 193 KB gzipped (React's is 157 KB), over the 900 kB raw warning
budget and under the 2 MB error budget.

## Switching the live app to Angular

Not done, and it needs the owner's OK: it means building into `backend/static` (what :8000 serves) instead of `dist/`.
React stays live until then.
