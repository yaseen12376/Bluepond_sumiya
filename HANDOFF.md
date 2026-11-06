# Handoff: Property Claim Review & Settlement (local-vision MVP)

Written Fri 6 Nov 2026, evening, at the end of a Claude Code session that was near its usage limit.
Release is **Tue 10 Nov 2026**. Build #1 is due **Sat 7 Nov**.

## Kick-off prompt for the next session

> Read `HANDOFF.md` and `CLAUDE.md` in the repo root, then continue from "Next steps". Keep the rules in section 2. Build first, report briefly.

---

## 1. What this is

- A claims workbench that runs entirely on this laptop. It is built from a **confidential** PRD (BluePond.ai PRD v1.0, 35 pages).
  - Page-tagged text: `docs/prd/prd.md` (`[pN]` tags).
  - PDF: `docs/source/PRD_v1.0.pdf` (original in `C:\Users\asus\Downloads\Property_Claim_Review_and_Settlement_PRD.pdf`).
- **UI target:** `docs/reference/reference_board.jpeg` (all 9 screens), plus `docs/reference/screen_*.jpeg`.
- **Approved build plan:** `C:\Users\asus\.claude\plans\c-users-asus-downloads-property-claim-r-calm-neumann.md`. It covers the model research, architecture, vision pipeline and the day-by-day schedule.
- **Project rules:** `CLAUDE.md`. Design tokens and motion rules: `frontend/DESIGN_NOTES.md`.
- **Full transcript of the previous session**, for exact details: `C:\Users\asus\.claude\projects\C--Users-asus-Desktop-repos-projects-freelance-type--sumaiya-proj\cd36d4d0-6b24-4267-a0ae-4f82cdf627a7.jsonl`
- **Graphify:** the graph is in `graphify-out/`. Query it first for PRD and code questions (`graphify query "<question>"`). Run `/graphify . --update` after each build; it has not been run for today's code yet.

### Schedule

| Build | Date | Contents | State |
|---|---|---|---|
| #1 | Sat 7 Nov | Dashboard, Intake, Claim workspace, Initial Review, document viewer, **photo analysis view** | Built; visual check about 40% done |
| #2 | Sun 8 Nov | Adjuster Findings and Policy & Coverage, tailored screens | Generic stage pages exist |
| #3 | Mon 9 Nov | Estimate analysis, Invoices & financial validation, settlement calculation service | Generic stage pages exist |
| Release | Tue 10 Nov | Settlement review, approvals, payment, closure, claim pack, README, tunnel | Preview only |

## 2. The user's wishes and hard rules (keep all of them)

**What the user asked for:**
- Fast, showable builds every day, then add features.
- Computer vision first, at the highest quality available from free local models.
- Python + React, local hosting plus a tunnel.
- Test with synthetic data and real samples.
- "Focus more on the build, not reporting."
- "Don't make the UI too simple": research professional, high-quality animation, and match the 9-screen reference board.

**Process rules:**
- **Commit or push only when the user asks.** Today's work is committed on branch **`build-1-workbench`**. It is not merged into `main`, which is still at `c85b303`.
  - Merge it only when the user says so.
  - `.claude/launch.json` (browser-pane preview configs, machine paths) is local and deliberately not committed. When committing, end the message with the attribution line your own environment specifies.
- **Ask before any download** that is not pre-approved. Pre-approved:
  - pip: sqlalchemy, python-multipart, pyjwt, httpx, reportlab, rapidocr + onnxruntime, imagehash, filetype, tenacity
  - npm: vite, react, react-router, @tanstack/react-query, tailwindcss, shadcn/ui, lucide-react
  - PaddleOCR-VL-1.6 (45-minute timebox), and cloudflared via winget
- **Privacy:** claim files never leave the machine. Real samples go in `samples/real/` (git-ignored). The PRD is confidential: never upload or publish it. Never send the user's email address to any service.
- **Passwords:** the demo password lives only in `backend/.env` as `DEMO_PASSWORD`. Never read, print, hardcode or prefill it. The quick-tunnel URL is public, so login is always required.
- **Two actions were denied by the permission system last session. Do not work around them:**
  1. Stopping PIDs 28936 and 23728 (the old uvicorn on :8000).
  2. Reading `DEMO_PASSWORD` from `backend/.env`.

  For signed-in checks, use the sandbox in section 4, or ask the user to sign in or stop the server themselves.

**Product rules** (PRD §6–§8, also in `CLAUDE.md`):
- AI proposes, rules validate, people decide.
- Every AI result goes into `ai_outputs` with `source_refs` (document, page, bbox, line ids), model metadata and review status.
- Money is `Decimal` only, with a versioned rule set (`RS-DEMO-1`). There is **no money arithmetic in the browser**: the API sends exact strings, and the UI's count-up animation is decorative only.
- Never overwrite machine-extracted values. Corrections are stored separately, and every change writes an `audit_events` row.
- Photo analysis describes visible damage only: never cause, coverage or safety. Authenticity checks are review signals, never fraud accusations.
- Potential leakage is not savings until a reviewer confirms it.

## 3. Stack, machine and commands

- **Backend** `backend/`:
  - FastAPI + SQLAlchemy 2 + SQLite (WAL) at `backend/data/app.db`.
  - Python 3.11 venv `backend/.venv`, created with `--system-site-packages` so it reuses torch cu126, OpenCV, PyMuPDF and transformers.
  - Jobs run in-process with a cpu lane and a gpu lane (`app/services/jobs.py`).
- **Frontend** `frontend/`:
  - Vite 7, React 19, React Router 7 (import from `"react-router"`), TanStack Query 5, Tailwind v4, lucide-react 1.70, TypeScript strict.
  - `npm run build` runs `tsc --noEmit && vite build` and writes to `backend/static`. FastAPI serves it, so there is one URL.
- **Machine:** RTX 3050 Ti with 4 GB VRAM, so only one GPU job runs at a time.
- **Ollama** 0.40.14 at `http://127.0.0.1:11434`. Installed models: `qwen3.5:4b`, `qwen3.5:9b`, `gemma4:12b`, `bge-m3`, plus `*-tuned` variants.
- **Model settings** in `.env` (and `.env.example`): `MODEL_EXTRACT`, `MODEL_PHOTO` and `MODEL_FAST` are `qwen3.5:4b`; `MODEL_SECOND=gemma4:12b`; `MODEL_EMBED=bge-m3`; `SECOND_OPINION` is off.

**Why qwen3.5:4b** (measured last session):

| Model | Photo time | Box IoU | Extraction eval |
|---|---|---|---|
| qwen3.5:4b | ~53 s per photo | 0.91 | field 0.960, table cell 0.995, document class 1.0, verified precision 0.986 (945 s) |
| qwen3.5:9b | ~121 s per photo | 0.82 | Not finished. Worth running in the background when the GPU is free. |

Run from `backend/` unless noted:
```
.venv/Scripts/python -m uvicorn app.main:app --port 8000          # API + built UI (add --reload while developing)
.venv/Scripts/python -m pytest -q                                  # 5 tests, all pass
.venv/Scripts/python -m seed.generate_docs                          # synthetic claim documents
.venv/Scripts/python -m seed.seed [--reset] [--process] [--photos seed/photos]   # users + portfolio + demo claim
.venv/Scripts/python -m app.vision.cli <file> --task classify|extract|photo [--model qwen3.5:4b]
.venv/Scripts/python -m app.eval --model qwen3.5:4b
.venv/Scripts/python scripts/sandbox.py [--port 8002] [--fresh]    # isolated copy, see section 4
.venv/Scripts/python scripts/sandbox_photos.py [--retry]           # send the 6 demo photos to the sandbox
cd ../frontend && npm run dev     # dev UI, proxies /api and /files to :8000
cd ../frontend && npm run build   # into backend/static
```

**Seeding behaviour:**
- `seed_users` re-hashes every demo user with the current `DEMO_PASSWORD`.
- `seed_demo` returns early if CLM-78452 already exists, so it will not add photos to an existing claim. Upload them through the UI or the API instead.

**Demo users:**

| Username | Name | Role |
|---|---|---|
| hannah | Hannah Lee | claims_handler |
| alex | Alex Rivera | claims_adjuster |
| sam | Sam Taylor | claims_examiner |
| priya | Priya Nair | finance_reviewer |
| michael | Michael Chen | claims_manager |
| rachel | Rachel Adams | claims_manager |
| admin | Avery Admin | administrator |
| olivia | Olivia Grant | auditor |

## 4. Runtime state at handoff, and the sandbox

| Address | What | State |
|---|---|---|
| :8000 | Old uvicorn (PID 28936, child 23728), real DB | **Stale.** Serves the new UI files but runs the OLD API code, which has the photo-ingest bug and no atomic job claim. The agent may not stop it: **ask the user to stop it**, then start a fresh server with the command above. |
| :8001 | Preview server "claims-app", real DB | Stopped at handoff (its code also predates today's fixes) |
| 127.0.0.1:8002 | Sandbox "claims-sandbox" | Was processing the 6 demo photos. It probably stops with the old session; restart with `scripts/sandbox.py`. |

**Real database contents:**
- 7 claims; the demo claim CLM-78452 is "In Review".
- 10 documents, processed earlier with qwen3.5:9b; 172 `ai_outputs`; 0 findings; 40 jobs, all done; 8 users.
- **No photos on the demo claim yet.**

**How the sandbox works** (`backend/scripts/sandbox.py`):
- It copies `data/app.db` and `storage/` into `data/sandbox/`, which is git-ignored.
- It re-hashes the demo users in the copy only, using the test-suite password from `backend/tests/conftest.py`. That value is fine to type into the sandbox login. Never use the real one.
- It signs sessions with its own random key and is served on `127.0.0.1`, so its cookies are worthless on the real app.
- `.claude/launch.json` has a `claims-sandbox` entry for the browser pane's `preview_start`.

**Signed-in check routine:**
1. `preview_start claims-sandbox`.
2. Sign in as `sam`, the examiner, who can see every stage.
3. Run `scripts/sandbox_photos.py`. About a minute per photo with qwen3.5:4b.
4. Check each screen at 1440×900 and at 390 wide (`resize_window`), then reset the viewport to "desktop".

When the browser pane is hidden, animations pause. To finish them, run:
```js
document.getAnimations().forEach(a => { try { if (a.effect.getComputedTiming().endTime !== Infinity) a.finish(); } catch {} })
```
Infinite animations throw if you call `finish()` on them, which is why the check is there.

## 5. What is built (branch `build-1-workbench`)

### Vision and backend
- **Pipeline** (`app/services/pipeline.py`):
  - ingest (sniff the type, sha256, duplicate check, page PNGs, text layer or RapidOCR, image EXIF, quality and pHash)
  - then classify (4b), extract (per-type JSON schemas, every value cites line ids and is checked against the cited text)
  - then photo analysis, then cross-checks
  - `workflow.refresh` recomputes the 8 stage statuses and `next_action` after every job.
- **Photo prompt v2** (`app/vision/tasks/photo.py`, `PROMPT_VERSION="photo-v2"`):
  - `TYPE_GUIDE` defines each damage type. Ceilings stain; they do not hold standing water. Microbial growth can never be confirmed from a photo.
  - The prompt asks for each distinct damage area once (at most 6).
  - Deterministic `_dedupe` merges same component and type when IoU ≥ 0.6. The merged count is stored as `merged_duplicates` and shown in the UI.
  - **First sandbox results** (4 of 6 photos done at handoff):
    - The ceiling photo is now labelled `water_staining@ceiling`, not standing water.
    - No repeated observations, so 0 merges were needed.
    - The peeling ceiling photo gave `delamination_peeling`, `missing_material` and `possible_microbial_growth`.
    - **Not yet checked:** whether the boxes sit on the damage. Look at them on the Photos page.
- **Fixed today:**
  - **`app/vision/imagecheck.py`:** `quality()` returned numpy booleans, so **every photo upload failed at ingest** ("Object of type bool is not JSON serializable"). Found by uploading photos on the sandbox. The values are now cast to `bool`.
  - **`app/db.py`:** the engine now has a `json_serializer` fallback. numpy values become lists or scalars, `Decimal` becomes an exact string, and dates become ISO strings.
  - **`app/services/jobs.py`:** a job is now claimed with a conditional `UPDATE … WHERE status='queued'`, so two servers on one database cannot run the same job twice.
  - **`app/config.py`:** new `STORAGE_DIR` override. Tests and the sandbox keep their files out of `backend/storage`.
  - **`app/main.py`:** `/api/health` reports `jobs.running` as a number plus `jobs.lanes`.
- **Tests:** `tests/test_pipeline.py` (1) and `tests/test_api_contract.py` (4): UI contract shapes, permission gates, photo dedupe, and photo upload ingest. 5 of 5 pass.
- **`backend/seed/photos/`:** 6 resized, openly licensed water-damage photos with `ATTRIBUTION.md` (CC BY, CC BY-SA, CC0, PD). Full-size originals go in `seed/photos_src/`, which is git-ignored.

### Frontend screens

Under `frontend/src/pages/`, plus `claim/`:
- **`Login.tsx`:** split layout with a headline marker underline, an evidence preview and 8 demo-user chips. The password is never prefilled.
- **`Dashboard.tsx`:**
  - 8 KPI tiles; Recent Claims (compact table, now fits at 1440 without scrolling); Needs attention.
  - "Open claims by stage" as horizontal bars (changed today); Status mix donut; Local AI card.
- **`ClaimsList.tsx`:** the workbench, with filters, stage mini-tracker and attention chips. `Intake.tsx`: a new claim plus documents, a sticky action bar, and submit only when files are attached.
- **`claim/ClaimLayout.tsx`:**
  - header with status, priority and meta line; the 8-stage `StageTracker`; a live jobs banner; tabs (Overview / Documents / Photos).
  - an AI Insights drawer and an Upload modal; every source link opens the evidence viewer.
- **`claim/Overview.tsx`:** photo hero (worst-severity photo), claim summary with cited exposure, stage progress table, activity timeline, Next action card, review queue, contact card and job list.
- **`claim/Documents.tsx`:** dropzone, grid and list views, type chips, retyping (`TypeModal`, needs a reason) and reprocess.
- **`claim/DocumentView.tsx`:** page viewer with a thumbnail rail, find-in-document (Enter, Shift+Enter, Esc), line overlay, zoom, ← → keys, a field list that highlights the cited box, and download of the original.
- **`claim/Photos.tsx`:** photo analysis using `components/PhotoViewer.tsx` (bbox overlays, severity colours, guardrail note, review actions).
- **`claim/InitialReview.tsx`:** FNOL fields (original, corrected, source, confidence), validations, completeness ring and the AI summary with sources, plus `StageBar` sign-off.
- **`claim/StagePage.tsx`:**
  - generic Coverage, Adjuster, Estimate and Financials pages: findings, per-document fields and tables, photos on the adjuster stage.
  - estimate totals tiles; a settlement preview with the approval chain.
- **`Placeholder.tsx`:** Reports (planned report cards), Administration (users, roles, local models, rule set) and the 404 page.

**Shared code:**
- `components/ui.tsx`: Button and `btnClass` (use it for links: never put a `<button>` inside a `<Link>`), `ActionBar` (sticky), `SectionHeader`, Kpi, Stat, Modal, Drawer, ReasonModal, Notice, Pill, Tabs, toast.
- `components/StageControls.tsx`: sign-off, override with a reason of at least 5 characters, and reopen.
- `components/StageTracker.tsx`: gate stages now show a grey lock and "Waiting" instead of a red "Blocked" (`isWaiting`, `stageWord`).
- Also: `review.tsx`, `Evidence.tsx`, `CommandPalette.tsx` (Ctrl+K), `motion.tsx`, `ClaimTable.tsx`, `docTypes.ts`.

**Design:**
- Bricolage Grotesque for display text; navy 950–600; paper `#f4f6fb`; ink `#0f1a3d`; marker `#fcd34d`.
- Carbon motion tokens `--d-1..6` (70, 110, 150, 240, 400, 700 ms) with ease tokens. `prefers-reduced-motion` is respected.
- The signature element is "evidence markup": a highlighter sweep (`.hl-box`, `.hl-box.find`), an SVG box draw and a scan beam.
- Details are in `frontend/DESIGN_NOTES.md`.

## 6. Verification status

**Checked at 1440 on the sandbox, fixed where needed:**
- Login.
- Dashboard: table overflow fixed; stage chart switched to horizontal bars.
- Claim header, stage tracker and Overview: the "Blocked" wording fixed; review-queue labels now read "Table rows" (they were "Line Item").
- The top of the Documents tab and its grid.

**Not checked yet:**
- `DocumentView`.
- Photos with real boxes and merging.
- Initial Review.
- The Coverage, Adjuster, Estimate, Financials and Settlement pages.
- The sign-off, override and reopen modals.
- Intake, Claims list, Reports, Admin, 404 and the command palette.
- Everything signed-in at 390px. The 390px login page was fine.

## 7. Next steps, in priority order

### Finish Build #1 (Sat 7 Nov)
1. Ask the user to stop the stale :8000 server, then start a fresh one on the new code. Rebuild the UI first if any frontend files changed.
2. Sandbox: send the demo photos, then check photo-v2 boxes and merging on the Photos page. Look for ceiling stains labelled `water_staining` rather than `standing_water`, and for no repeated boxes. Tune `TYPE_GUIDE` or the prompt if needed, and bump `PROMPT_VERSION`.
3. Walk every unchecked screen at 1440 and 390 and fix what breaks. Already queued:
   - **Documents grid:** use `xl:grid-cols-4` (it is `lg:grid-cols-3 2xl:grid-cols-4` today).
   - **Login demo chips:** give them accessible names (`aria-label`); `read_page` shows them as unnamed buttons.
   - **SPA route:** answer `HEAD` (`@app.api_route(..., methods=["GET","HEAD"])`), and return a real favicon or a 404 for `/favicon.ico` (today it gets `index.html`).
   - **JS bundle:** 524 kB, over Vite's 500 kB warning. Code-split routes with `React.lazy`.
4. Once the user has restarted :8000, put the 6 demo photos on CLM-78452 in the real DB. Upload as hannah, or use the Upload button on the claim page. Let them process (about 6 minutes).
5. `cloudflared` quick tunnel (pre-approved, `winget install Cloudflare.cloudflared`), then `cloudflared tunnel --url http://localhost:8000`. Give the user the URL; login protects it.
6. Run `/graphify . --update`. Commit only when the user says so.

### Build #2 (Sun 8 Nov): Adjuster Findings, then Policy & Coverage (PRD screens 4–5; see the reference board)
- **Adjuster:**
  - report extraction; damage inventory; photo↔damage linking; FNOL-vs-adjuster comparison; evidence gaps.
  - authenticity signals as review prompts: EXIF date vs loss date, GPS, editing software, near-duplicate pHash.
- **Coverage:**
  - page-cited policy terms; loss date within the policy term; damage→coverage recommendation (AI proposes only).
  - the reviewer's decision with a rationale; a policy page viewer.

### Build #3 (Mon 9 Nov): Estimate, Invoices & financials
- **Estimate:**
  - line items; header reconciliation (RCV 182,400 / depreciation 18,240 / ACV 164,160); duplicates; scope check.
  - v1↔v2 delta, computed **on the server**; a disposition per flag.
- **Invoices:**
  - invoice↔estimate matching; the duplicate invoice.
  - leakage by category (5,000 + 3,500 + 2,000 + 2,000 = 12,500 flagged), kept separate from confirmed adjustments.
- **Settlement calculation service:** `Decimal`, rule set `RS-DEMO-1`; store the input snapshot and the ordered steps.

### Release (Tue 10 Nov): Settlement, approvals, closure
- **Calculation:** ACV 164,160 − deductible 25,000 − prior payments 10,000 − approved adjustments 6,200 = **122,960**.
  - Recoverable depreciation is held back.
  - Label the method "demo methodology, pending carrier approval".
- **Approvals:** the chain runs Examiner → Manager → Final, with authority bands. Segregation of duties: nobody approves their own change.
- **Payment and closure:**
  - Payment is recorded from manual evidence. "Payment Processing" is not "Settled".
  - Closure has a checklist, a lock and a reopen (`claim.reopen` is managers only). Add a claim pack ZIP.
- **Wrap-up:**
  - Tests for finance (122,960, rounding, the rule-set version is recorded), rules and workflow gates.
  - A README demo script.
  - Pre-process the demo claim and run the tunnel.

## 8. Contracts cheat-sheet (backend ↔ UI)

- **Stages**, in order: intake, initial_review, coverage, adjuster, estimate, financials, settlement, closure.
  - Statuses: not_started, queued, in_progress, needs_review, blocked, completed, failed, waived.
  - The gate stages (settlement, closure) report `blocked` with a note starting "Waiting for: …". The UI shows that as "Waiting".
  - `next_action.kind` is one of wait, act, blocked or done.
- **Permission per stage** (`STAGE_PERM`):

  | Stage | Permission |
  |---|---|
  | intake, initial_review | intake.review |
  | coverage | coverage.review |
  | adjuster | adjuster.review |
  | estimate | estimate.review |
  | financials | financial.review |
  | settlement | settlement.recommend |
  | closure | claim.close |

- **Who holds which permission:**

  | Permission | Roles |
  |---|---|
  | claim.view | all roles |
  | claim.create | handler, examiner, admin |
  | document.upload | handler, adjuster, examiner |
  | intake.review | handler, examiner |
  | adjuster.review | adjuster, examiner |
  | coverage.review | examiner |
  | estimate.review | examiner, adjuster |
  | financial.review | finance, examiner |
  | settlement.recommend | examiner |
  | settlement.approve | manager |
  | payment.record | finance |
  | claim.close | examiner, manager |
  | claim.reopen | manager |
  | claim.hold | examiner, manager |
  | job.retry | handler, examiner, admin |
  | admin.manage | admin |

- **Endpoints the UI uses:**
  - `GET /api/claims/{id}` returns `stages`, `next_action`, `exposure{amount,basis,refs}`, `activity` and `locked`.
  - Also: `/stage/{key}`, `/initial-review`, `/insights`, `/review-queue`, `/photos`, `/documents`, `/jobs`, `/api/dashboard`, `/api/health`, `/api/auth/demo-users`.
- **Stage sign-off:**
  - `POST /api/claims/{id}/stages/{key}/complete` takes `{}` or `{override:true, reason}`.
  - It returns 403 without the permission, and 409 `{message, problems}` when problems are open.
  - An override needs a reason of at least 5 characters (400 otherwise).
  - `POST …/reopen` takes `{reason}`.
- **Documents:**
  - `POST /api/claims/{id}/submit` returns 400 when there are no documents.
  - `POST /api/claims/{id}/documents` is a multipart upload with field `files`. It queues ingest and returns 413 above 60 MB and 415 for unsupported types.
  - `PATCH /api/documents/{id}/type {doc_type, reason}`; `POST /api/documents/{id}/reprocess`.
  - Files: `/files/documents/{id}/pages/{n}`, `/thumb/{n}`, `/original` (the download is audited).
- **Stage → document types:**

  | Stage | Document types |
  |---|---|
  | initial_review | fnol |
  | coverage | policy |
  | adjuster | adjuster_report, engineering_report |
  | estimate | estimate |
  | financials | invoice, correspondence |

- **`ai_outputs.output_type`:** classification, extraction, line_item, comparison, summary, image_observation, suggestion.
- **TanStack Query keys:**
  - `["claim", id]` (refreshes every 15 s) and its sub-keys `…,"docs"|"photos"|"insights"|"review-queue"|"initial-review"|"stage",key`.
  - Also `["doc", id]`, `["jobs", claimId]`, `["dashboard"]`, `["claims","list"]`, `["health"]`.

## 9. Gotchas that cost time last session

- **lucide-react 1.70 renamed icons:**

  | Use | Not |
  |---|---|
  | `TriangleExclamationPoint` | TriangleAlert |
  | `CircleExclamationPoint` | CircleAlert |
  | `FileQuestionMark` | FileQuestion |
  | `CircleQuestionMark` | CircleHelp |
  | `Funnel` | Filter |
  | `Image` | ImageIcon |
  | `FileCheck` | FileCheck2 |
  | `ShieldExclamationPoint` | ShieldAlert |
  | `Building` | Building2 |
  | `LockOpen` | Unlock |
  | `FilePlus` | FilePlus2 |

  These do not exist at all: BadgeAlert, ArchiveRestore, FileSignature, History, FileWarning.
- **React 19** has no global `JSX` namespace. Use `ReactNode`.
- **`.page-enter` uses a transform**, so a `position: fixed` child breaks. Use `sticky` (see `ActionBar`).
- **Table cells ignore `max-width`.** Put `max-w-*` + `truncate` on an inner `div`.
- **In the desktop app, Bash `cd` persists between calls.** Use absolute paths.
- **`preview_start` changes the port** when it is taken. `launch.json` entries pass `--port`.
- **On the login page, clicking a demo chip fills the username field.** If the user also clicks while you type, the field ends up with combined text. Check the value before submitting.
- **Two servers on one database** were racing for jobs. New code claims jobs atomically, but the old :8000 process does not.

## 10. Design research sources (cite them when reporting UI work)

- https://carbondesignsystem.com/elements/motion/overview/
- https://emilkowal.ski/ui/7-practical-animation-tips
- https://emilkowal.ski/ui/agents-with-taste
- https://docs.guidewire.com/jutro/documentation/10.11/jutro-app-anatomy
- https://digitalscientists.com/case-studies/oneshield-software/
- https://insuranceaitools.pages.dev/tools/tractable/
- https://www.repairerdrivennews.com/2019/05/28/tractable-shares-lessons-from-photo-estimate-a-i-use/
- https://www.nachi.org/hail-damage-part12-39.htm
- https://reactrouter.com/api/declarative-routers/BrowserRouter.md

## 11. Log of work after this handoff was written (uncommitted, on top of `90bdd8c`)

Newest entries are at the bottom. If the session ended mid-step, the last entry says where it stopped.

**1. Photo-v2 checked on all 6 demo photos** (sandbox, qwen3.5:4b, about 30–55 s per photo):
- Boxes land on the damage in all 6. The ceiling stain is now `water_staining`; there were no same-type repeats.
- **Problem found:** the model sometimes puts several damage types on one identical box. The flooded storage-room photo had 4 types on one box: standing water 0.9, staining 0.7, missing material 0.7, microbial 0.4.
- **Fix in `app/vision/tasks/photo.py` (`POSTPROCESS_VERSION="merge-v2"`, stored in meta as `postprocess`):** observations with the same component on a near-identical box (IoU ≥ 0.85) fold into the most confident label. The other labels go into `also: [{damage_type, severity, description, confidence}]`.
- **UI:** `PhotoViewer` shows "Also consistent with: …", and the guardrail note now says "N overlapping observations were merged into the ones shown".
- **Test:** `test_photo_labels_on_one_spot_are_folded`. 6 of 6 tests pass. The UI build is clean.
- **Tip:** to review boxes quickly, draw them onto one contact sheet from the sandbox DB (`ai_outputs` rows with `output_type='image_observation'`, bbox as 0–1 fractions). That beats clicking through the viewer.

**2. Sandbox moved into the repo.**
- The sandbox the previous session built lived in its scratchpad. It now lives at `backend/data/sandbox/`, which is git-ignored, and contains the 6 processed photos.
- Start it with `preview_start claims-sandbox`.
- `scripts/sandbox_photos.py --rerun` re-runs every photo after a prompt or merge change. All 6 were re-run with merge-v2.

**3. Screens checked at 1440:**
- `DocumentView`: page viewer, field click → highlight, find (11 hits for "Water", jumps pages, rail markers). All good.
- Photos page: good.
- Initial Review: renders, with a sticky sign-off bar.

**4. Extraction bug found and guarded.**
- **The bug:** the demo FNOL prints no claim number. The model took the policy number from the page footer ("Property Loss Notice - PN-456721 | Page 1"), and verification passed because that text really is on the cited line.
- **The guard:** `app/vision/tasks/extract.py::_cross_checks`. When the claim number equals the policy number, the field gets check status `conflict` with a note, confidence capped at 0.3, and `review=True`. The value is never changed.
- **UI:** `CHECK_TEXT.conflict` added in `components/ui.tsx`.
- **Test:** `test_claim_number_equal_to_policy_number_is_flagged`. 7 of 7 tests pass.
- **Not done yet:** already-stored outputs only change after re-extraction. Reprocess the FNOL on the sandbox or the real DB to see it.

**5. Queued polish done:**
- **Code splitting:** every page is `React.lazy`, with `Suspense` at the two outlets (`Layout`, `ClaimLayout`). The main JS went from 524 kB to 358 kB (113 kB gzipped), and Vite no longer warns.
- **Documents grid:** `xl:grid-cols-4`.
- **Login chips:** `aria-label` ("Sign in as …") and `aria-pressed`.
- **SPA route:** answers `HEAD`, and a missing file with an extension (`/favicon.ico`) now returns 404 instead of `index.html`. Test: `test_spa_fallback`. 8 of 8 tests pass.

**6. Reproducible model calls.**
- Every Ollama call now sends `seed` (`MODEL_SEED`, default 42) with temperature 0.1. Both values are recorded in the call meta.
- Before this, re-running a photo gave different labels each time: ceiling_water_damage came back once as staining plus saturated, once as staining plus microbial.
- **merge-v2 on the re-run:** ceiling_water_damage gave 1 box (staining, also microbial); mammoth gave delamination with saturated folded in. The sandbox server was started before the seed change; restart it to pick the seed up.

**7. Garbled money values are cleaned, and the raw text is kept.**
- **The bug:** qwen3.5:9b extracted the policy limits as "She3500000.00" and "She25000.00" (a misread currency sign). Verification still passed, because `to_decimal` strips non-digits, so the bad text reached the UI as a verified value.
- **The fix:**
  - `grounding.canonical(value, kind, check)`: a verified or relocated money value is stored as plain `"3500000.00"`.
  - `extract._check_field` stores that canonical `value` and keeps the model's text in `raw_value` (only when the two differ).
  - `facts.output_view` canonicalises on read too, so outputs stored before the fix display clean values without re-extraction. It exposes `raw_value`.
- The machine value is not overwritten: the raw text stays on the output, and only the display form is normalised.
- **Test:** `test_garbled_money_symbol_is_canonicalised`. 9 of 9 tests pass.

**8. Build #2 backend: Adjuster and Coverage rules, endpoints, decisions.**
- **Schema** (`app/vision/schemas.py`): new adjuster fields `inspection_method`, `loss_location`, `date_of_loss`, `damage_scope`, `pre_existing`, `further_investigation`, `recommended_scope` and `assumptions`. `notes` was replaced by `further_investigation`. The `damage_items` table gained `damage_type` and `measured`.
  - Don't name a field `limitations`: `kind_of` would read the word "limit" in it as money.
  - The adjuster report must be re-extracted before these fields exist in a DB (reprocess the document).
  - `seed/out/CLM-78452/ground_truth.json` was regenerated with the new adjuster fields; the PDFs were not rebuilt.
- **`app/services/rules/adjuster.py`** (ADJ-01..07):
  - `compare_cause`, `compare_scope`, `compare_location`, `compare_circumstances`. Outcomes: match, expanded, missing, contradiction, unclear, unavailable (AC-032). Every outcome carries both the FNOL refs and the adjuster refs.
  - Scope uses a shared component vocabulary (`VOCAB`). On the demo it reports Expanded: baseboards (DMG-04) and POS terminals (DMG-06).
  - `reserve_review` uses Decimal: variance against the FNOL reported amount and against the latest estimate RCV, with a ±10 % band (RS-DEMO-1).
  - Pre-existing flag: the item's own text, or the `pre_existing` field plus matching component and location (AC-034, not excluded).
  - Suggested photo matches by component.
  - Evidence gaps: adjuster photo ids P-xx not in the file, items without photos, further investigation, areas not inspected.
  - Findings: `ADJ.*`.
- **`app/services/rules/coverage.py`** (COV-01..07):
  - Category per damage item: building, contents, split or none.
  - Proposed status: covered, not_covered, needs_review or not_applicable, with a rationale and refs to the cause, the policy limit field and the clause rows.
  - Extra rows: possible microbial growth from photos (FM-02 sub-limit, needs review), emergency mitigation (WD-01), and business income (not purchased, not applicable).
  - Clause review groups clause rows by ref and assigns a type and a relevance (supports, applies, potential or not_indicated).
  - Findings: `COV.mold_sublimit` and `COV.unmapped_items`.
- **`app/api/stages.py`**:
  - `GET /api/claims/{id}/adjuster` and `GET /api/claims/{id}/coverage`.
  - `POST /api/claims/{id}/decisions` with `{stage, subject, decision, rationale}`. Subjects are `item:DMG-01`, `photo:microbial`, `expense:mitigation` and `policy:business_income`.
  - Coverage decisions require a rationale. The previous decision is superseded, never edited. Each decision writes an audit event `decision.recorded`, whose `after.proposal` holds the rule proposal at that time. `decision: "clear"` withdraws a decision.
- **`rules.run_all`** now re-raises import errors raised inside a rule module. It still skips modules that don't exist yet (estimate, financial).
- **Dry run on the sandbox data:**
  - Cause: Matches. Scope: Expanded.
  - Location and date show "Not available" until the adjuster report is re-extracted.
  - Reserve: 170,000 vs reported 185,000 (−8.1 %) and vs estimate v2 RCV 182,400 (−6.8 %), both within the band.
  - Coverage: 8 items covered (WD-01), photo microbial needs review, business income not applicable.
  - DMG-08 shows as pre-existing only after re-extraction.
- **Tests:** `tests/test_build2.py`. 15 of 15 tests pass.
