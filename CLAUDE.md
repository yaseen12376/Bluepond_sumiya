# Property Claim Review & Settlement — local-vision MVP

- **Resuming work? Read `HANDOFF.md` first** (current state, rules from past sessions, prioritized next steps).

- PRD text (page-tagged `[pN]`): `docs/prd/prd.md` · source PDF: `docs/source/PRD_v1.0.pdf`
- UI target: `docs/reference/reference_board.jpeg` (all 9 screens) and `docs/reference/screen_*.jpeg`
- Build plan: daily tunnel builds, release Tue 10 Nov 2026. CV first, free local models only.

## Token rules
- For PRD or code-structure questions, query the graph first: `graphify query "<question>"` (graph in `graphify-out/`). Open files only to edit them.
- After each build: `/graphify . --update` (code is AST-extracted, no LLM cost). For code-only changes, run `.claude/graphify_code_update.py` (command in its docstring). Never run the CLI `graphify update .`: it drops the PRD's nodes.

## Stack
- `backend/`: FastAPI + SQLAlchemy 2 + SQLite (`backend/data/app.db`). Python 3.11 venv `backend/.venv`, created with `--system-site-packages` (reuses torch cu126, OpenCV, PyMuPDF, transformers).
- `frontend/`: Vite + React 19 + TS + Tailwind v4 + TanStack Query + React Router. `npm run build` writes to `backend/static`, served by FastAPI (one URL).
- Local models via Ollama (`http://localhost:11434`): `qwen3.5:9b` (extraction, photos), `qwen3.5:4b` (classification), `gemma4:12b` (second opinion), `bge-m3` (embeddings). GPU is 4 GB → one GPU job at a time (single job lane).

## Commands (run from `backend/` unless noted)
- API: `.venv/Scripts/python -m uvicorn app.main:app --port 8000` (add `--reload` while developing)
- UI dev: `cd frontend && npm run dev` (proxies `/api` and `/files` to :8000) · UI build: `cd frontend && npm run build`
- Synthetic claim docs: `.venv/Scripts/python -m seed.generate_docs`
- Seed DB (users + demo claim): `.venv/Scripts/python -m seed.seed`
- Vision CLI: `.venv/Scripts/python -m app.vision.cli <file> [--task classify|extract|photo] [--model qwen3.5:9b]`
- Eval: `.venv/Scripts/python -m app.eval --model qwen3.5:9b`
- Tests: `.venv/Scripts/python -m pytest -q`

## Product rules (PRD §6–§8, non-negotiable)
- AI proposes, rules validate, people decide. Every AI result is stored in `ai_outputs` with `source_refs` (document, page, bbox, line ids), model metadata and review status.
- Money is `Decimal` only; every calculation stores its rule-set version, input snapshot and ordered steps.
- Never overwrite machine-extracted values: corrections are stored separately, and every change writes an `audit_events` row.
- Photo analysis describes visible damage only. It never concludes cause, coverage or safety. Authenticity checks are review signals, never fraud accusations.
- Potential leakage is not savings until a reviewer confirms it.
