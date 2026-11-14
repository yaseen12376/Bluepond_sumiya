# Graph Report - infallible-nobel-411697  (2026-11-14)

## Corpus Check
- 145 files · ~172,298 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 2450 nodes · 6176 edges · 119 communities (93 shown, 26 thin omitted)
- Extraction: 93% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 401 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- api/settlement.py
- cx()
- adjuster.py
- pipeline.py
- Financials.tsx
- Estimate & Financials Screens
- estimate.py
- app/gpu_lock.py
- ClaimLayout.tsx
- Coverage.tsx · Adjuster.tsx
- DocumentView.tsx
- review.tsx
- test_build2.py
- report.py · report.py
- test_phase1.py
- ui.tsx
- db.py
- Frontend Dependencies
- test_segment.py
- test_gpu_guard.py
- intake.py
- Claim
- PRD: Integrations & Roadmap
- sheets.py
- extract.py
- PRD: Settlement, Approval & Closure
- estimate.py · services/settlement.py
- PRD: Review Screens & Data Model
- PRD: Intake & Non-Functional
- Document Loading & OCR
- vision/figures.py
- Financials.tsx · cx()
- PRD: Estimate & Invoice Validation
- reports.py
- test_phase1.py · test_phase1.py
- Property Claim Review & Settlement Application
- route.py
- models.py
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)
- gpu.py
- Documents API
- reports.py · stages.py
- DocContent
- Extraction Grounding Checks
- PRD: Workflow & Status Model
- extract.py · image_for_model()
- models.py · test_segment.py
- test_figures.py
- Reports.tsx
- TypeScript Config
- PRD: Monetary Calculations
- mail.py
- mail.py · Writer
- autoclose_match()
- test_api_contract.py
- test_intake.py
- ClaimLayout.tsx · ClaimLayout.tsx
- mail.py · word.py
- vision/figures.py · build()
- Core Models, DB & Auth
- vision/figures.py · eval/figures.py
- Deterministic Table Parsing
- test_api_contract.py · test_api_contract.py
- Core Models, DB & Auth · main.py
- PRD: Settlement, Approval & Closure · Role-Based Access Control (RBAC)
- system.py
- gpu.py · status()
- models.py · rules/__init__.py
- vision/figures.py · _join()
- PRD: Overview, Risks & Sample
- config.py
- fit_probe.py
- Seed Data & API Tests · test_api_contract.py · test_pipeline.py
- fit_probe.py · compare_runs.py
- config.py · demo_snapshot.py
- manual_close()
- config.py · calibrate.py
- intake.py · ingest()
- Extraction Grounding Checks · id_match()
- Extraction Grounding Checks · verify()
- Brand Logo
- gpu.py · need_steps()
- holders()
- Sandbox Demo Prep
- vercel.json
- Sandbox Photo Upload
- api/settlement.py · Approval
- Core Models, DB & Auth · User
- Documents API · patch
- Documents API · User
- Adjuster & Coverage Rules · AIOutput · User
- api/settlement.py · User
- Stage Views & Decisions API · BaseModel
- Stage Views & Decisions API · post
- Stage Views & Decisions API · User
- Core Models, DB & Auth · User · User
- Adjuster & Coverage Rules · AIOutput · User · User
- intake.py · User
- api/settlement.py · Claim · Claim
- Document · User
- test_phase1.py · RuntimeError
- Demo Snapshot Script · Path
- Sandbox Demo Prep · Response
- test_intake.py · fixture
- intake.py · Claim
- api/settlement.py · get
- Document · Page
- test_phase1.py · test_phase1.py · parametrize
- intake.py · Parsed
- SPA Fallback Route
- api/settlement.py · User · User

## God Nodes (most connected - your core abstractions)
1. `cx()` - 75 edges
2. `DocContent` - 56 edges
3. `money()` - 42 edges
4. `ts` - 40 edges
5. `j()` - 32 edges
6. `get_claim()` - 29 edges
7. `titleCase()` - 28 edges
8. `Page` - 27 edges
9. `vars()` - 27 edges
10. `User` - 26 edges

## Surprising Connections (you probably didn't know these)
- `_chars()` --uses--> `Page`  [INFERRED]
  backend/app/vision/route.py → backend/app/vision/document.py
- `_hits()` --uses--> `Page`  [INFERRED]
  backend/app/vision/route.py → backend/app/vision/document.py
- `is_table_page()` --uses--> `Page`  [INFERRED]
  backend/app/vision/route.py → backend/app/vision/document.py
- `plan_calls()` --uses--> `Page`  [INFERRED]
  backend/app/vision/route.py → backend/app/vision/document.py
- `table_rows_on()` --uses--> `Page`  [INFERRED]
  backend/app/vision/route.py → backend/app/vision/document.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Decision Architecture: AI Proposes, Rules Validate, People Decide** — prd_principle_ai_proposes_rules_validate_people_decide, prd_ai_services, prd_business_rule_catalogue, prd_hitl_review [EXTRACTED 1.00]
- **Nine-Screen End-to-End Claim Workflow (Dashboard Through Settlement and Closure)** — prd_screen_claims_dashboard, prd_screen_claim_intake, prd_screen_claim_workspace, prd_screen_initial_claim_review, prd_screen_policy_coverage_review, prd_screen_adjuster_findings_review, prd_screen_estimate_analysis, prd_screen_invoices_financial_validation, prd_screen_settlement_approval_closure [EXTRACTED 1.00]
- **Settlement Calculation Components (RCV/ACV, Depreciation, Deductible, Prior Payments, Adjustments to Net Settlement)** — prd_rcv, prd_depreciation, prd_acv, prd_deductible, prd_prior_payments, prd_financial_adjustments, prd_net_settlement_consideration, prd_entity_settlement_recommendation [EXTRACTED 1.00]

## Communities (119 total, 26 thin omitted)

### Community 0 - "api/settlement.py"
Cohesion: 0.06
Nodes (97): AuditEvent, exposure(), get_claim(), j(), Claim, Session, JSON-safe conversion (Decimal as exact string)., initial_review() (+89 more)

### Community 1 - "cx()"
Cohesion: 0.04
Nodes (73): api, ApiError, Adjuster, ClaimLayout, ClaimsList, Coverage, Dashboard, Documents (+65 more)

### Community 2 - "adjuster.py"
Cohesion: 0.05
Nodes (75): Document, A page range of its parent's file: no bytes or pages of its own., corrections_for(), doc_fields(), docs_of(), fields(), output_view(), AIOutput (+67 more)

### Community 3 - "pipeline.py"
Cohesion: 0.06
Nodes (74): AIOutput, children(), file_doc(), first_page(), is_active(), page_of(), pages_of(), Document (+66 more)

### Community 4 - "Financials.tsx"
Cohesion: 0.06
Nodes (63): FLAG, FindingActions(), FindingList(), isOpenFinding(), date(), dateTime(), money(), todayIso() (+55 more)

### Community 5 - "Estimate & Financials Screens"
Cohesion: 0.04
Nodes (61): Changes(), changeText(), COLORS, Discrepancies(), Duplicates(), Estimate(), FlagCard(), flagId() (+53 more)

### Community 6 - "estimate.py"
Cohesion: 0.06
Nodes (62): version_view(), applicable(), data(), _demo_for(), item_for(), months_apart(), policy(), public_for() (+54 more)

### Community 7 - "app/gpu_lock.py"
Cohesion: 0.06
Nodes (55): alive(), Busy, enabled(), hold(), lock_path(), main_alive(), main_busy(), _mine() (+47 more)

### Community 8 - "ClaimLayout.tsx"
Cohesion: 0.06
Nodes (48): Overview, foldRulePasses(), isActive(), JOB_LABEL, JobsBanner(), JobsList(), progressOf(), useJobs() (+40 more)

### Community 9 - "Coverage.tsx · Adjuster.tsx"
Cohesion: 0.05
Nodes (52): DecisionControl(), DecisionOption, OUTCOME, OutcomeIcon(), outcomeTone(), StageTitle(), TONE_ON, VarianceGauge() (+44 more)

### Community 10 - "DocumentView.tsx"
Cohesion: 0.07
Nodes (50): boxStyle(), cellLabel(), Ctx, docOf(), EvidenceDrawer(), EvidenceProvider(), EvidenceReq, SourceButton() (+42 more)

### Community 11 - "review.tsx"
Cohesion: 0.07
Nodes (46): Photos, vars(), COMPARE_LABEL, CompareTable(), DISP_LABEL, DispMode, LEAKAGE, OriginChip() (+38 more)

### Community 12 - "test_build2.py"
Cohesion: 0.07
Nodes (34): _gps(), hamming(), _km(), metadata(), date, Photo metadata and quality signals (no model). Authenticity signals are review…, signals(), estimate_totals() (+26 more)

### Community 13 - "report.py · report.py"
Cohesion: 0.12
Nodes (41): ordered(), Upload order, with each file's children right after it (segments by page,…, build_pack(), build_report(), cell(), _dump(), _h(), money() (+33 more)

### Community 14 - "test_phase1.py"
Cohesion: 0.07
Nodes (29): call_stats(), _nvidia_smi(), OllamaProvider, _partial_array(), ProviderError, Local model provider (Ollama). One GPU lane: calls are serialised process-wide…, After an unload: read nvidia-smi afresh (not the 10 s cache) until the used…, From /api/show, cached. Ollama answers 400 when `think` is sent to a model… (+21 more)

### Community 15 - "ui.tsx"
Cohesion: 0.08
Nodes (37): Layout(), NAV, Sidebar(), title(), useActiveRect(), BarList(), CountUp(), Donut() (+29 more)

### Community 16 - "db.py"
Cohesion: 0.07
Nodes (31): _add_missing_columns(), Base, get_db(), init_db(), _json_default(), Money, new_id(), _pragma() (+23 more)

### Community 17 - "Frontend Dependencies"
Cohesion: 0.05
Nodes (41): @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, dependencies, @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, lucide-react (+33 more)

### Community 18 - "test_segment.py"
Cohesion: 0.10
Nodes (34): _plan_split(), Find the documents inside a long file (model calls run here, outside any open…, Page, Page images are read lazily: a 600-page document's text work never touches its…, doc_ids(), _family(), _markers(), _norm_head() (+26 more)

### Community 19 - "test_gpu_guard.py"
Cohesion: 0.08
Nodes (24): _Db, fresh_guard(), _lane(), Machine, GPU guard (services/gpu.py), its place in the GPU lane (jobs.py) and its API…, Guard on, a clean state, the test ladder, and nothing slow or real underneath., A fake 4 GB card, Ollama and the apps on it. `apps`: name -> (pid, MB)., test_a_copy_at_a_lower_step_runs_through_the_batch_and_is_measured_again_at_the_next() (+16 more)

### Community 20 - "intake.py"
Cohesion: 0.10
Nodes (36): post, upload(), Readers for files that are not PDFs or images: emails (.eml), spreadsheets…, _cell_refs(), dedupe_pool(), file_attachments(), file_figures(), looks_like_email() (+28 more)

### Community 21 - "Claim"
Cohesion: 0.17
Nodes (35): activity(), audit_view(), c_locked(), claim_jobs(), ClaimIn, ClaimPatch, complete_stage(), create_claim() (+27 more)

### Community 22 - "PRD: Integrations & Roadmap"
Cohesion: 0.07
Nodes (37): AC-063: Payment and Closure Statuses Based on Confirmed Evidence, Claim Status: Payment Processing, Claim Status: Settled, Open Decision: Required Document Formats, Open Decision: Payment Initiation vs External Payment Recording, Open Decision: Approved Pricing Source and Regions, Open Decision: Retention and Compliance Obligations, Open Decision: Service Levels (SLAs) (+29 more)

### Community 23 - "sheets.py"
Cohesion: 0.12
Nodes (32): clip(), amount(), _cell(), _cents(), col_letter(), _column(), detect_sov(), find_sov() (+24 more)

### Community 24 - "extract.py"
Cohesion: 0.10
Nodes (33): Call, extraction_schema(), field_schema(), Document classes (PRD 6) and the fields/tables extracted from each. Field kinds…, One object per call: the requested fields (all of the type's fields when…, EXTRACT_SPARSE: only the fields a page group prints, as a list, so a group that…, sparse_schema(), _table_schema() (+25 more)

### Community 25 - "PRD: Settlement, Approval & Closure"
Cohesion: 0.10
Nodes (35): AC-056: Documents Uploaded, Validated, Classified and Linked to the Correct Claim, AC-059: Coverage, Estimate, Invoice and Financial Findings Are Evidence-Linked and Reviewable, AC-060: Financial Amounts Reproducible From Stored Inputs and Rule Versions, AC-061: Exceptions Can Be Assigned, Dispositioned, Waived and Audited, AC-062: Settlement Approval Follows Authority and Segregation-of-Duties Controls, AC-064: Final Claim Pack Holds Documents, Calculations, Exceptions, Approvals and Payment History, Configurable Approval Authority Limits and Delegation, Authorised Override or Waiver With Recorded Reason (+27 more)

### Community 26 - "estimate.py · services/settlement.py"
Cohesion: 0.14
Nodes (29): fmt(), Decimal, q(), RS-DEMO-1 money rule: Decimal only, two places, rounded half up. The rounding…, Display text for notes and reports, e.g. $172,052.00 or -$1,500.00. Never…, usd(), adjustments(), approvers() (+21 more)

### Community 27 - "PRD: Review Screens & Data Model"
Cohesion: 0.12
Nodes (31): AI Capability: Policy Clause Retrieval, Claim Data Model and Traceability, Date of Loss, Policy Deductible, Data Entity: Adjuster Report, Data Entity: Claim (Canonical Claim Record), Data Entity: Coverage Assessment, Data Entity: Damage Item (+23 more)

### Community 28 - "PRD: Intake & Non-Functional"
Cohesion: 0.10
Nodes (29): API Design Principles, Asynchronous Jobs and Webhooks, Correlation IDs and Trace Context, Open Decision: Intake Channels in Release 1, Desktop-First Responsive Enterprise Web Application, Data Entity: Audit Event, Data Entity: Document, Idempotency Keys (Claim Creation, Document Upload, Payment Initiation) (+21 more)

### Community 29 - "Document Loading & OCR"
Cohesion: 0.14
Nodes (26): _figure_ocr(), _figures(), group_rows(), _image_ocr(), Line, load(), load_image(), load_pdf() (+18 more)

### Community 30 - "vision/figures.py"
Cohesion: 0.14
Nodes (26): _area(), attach_captions(), _band_runs(), _bottom(), _confident_words(), Figure, find(), inside() (+18 more)

### Community 31 - "Financials.tsx · cx()"
Cohesion: 0.10
Nodes (25): Intake, ACCEPT, BY_EXT, BY_TYPE, Dropzone(), extOf(), OLD_OFFICE, take() (+17 more)

### Community 32 - "PRD: Estimate & Invoice Validation"
Cohesion: 0.12
Nodes (28): AI Capability: Entity Resolution, AI Capability: Exception Detection, Business Rule Catalogue (Configurable Rule Groups), Duplicate Detection (Flag With Evidence, Never Silently Delete), Data Entity: Estimate / Estimate Line, Data Entity: Invoice / Invoice Line, MVP 3 - Cost Review, Non-Goal: Automatic Fraud Accusation From Anomaly Scores (+20 more)

### Community 33 - "reports.py"
Cohesion: 0.15
Nodes (26): _ai(), audit_csv(), _dec(), _evals(), _event_view(), _exceptions(), _files(), _hours() (+18 more)

### Community 34 - "test_phase1.py · test_phase1.py"
Cohesion: 0.15
Nodes (23): _layers(), GPU_LAYERS="qwen3.5:4b=33:3900/32:2800,qwen3:4b-instruct-2507-q4_K_M=37:3250"…, _check_field(), doc(), _estimate(), _fake_cls(), _filler(), _lm() (+15 more)

### Community 35 - "Property Claim Review & Settlement Application"
Cohesion: 0.10
Nodes (27): AI Capability: Document Classification, AI Capability: Image Analysis, AI Capability: OCR and Extraction, Cause of Loss, Data Entity: Extraction Result, AI Guardrail: Mandatory Review for Low Confidence, Conflicts, Ambiguity and High Impact, AI Guardrail: No Invented Facts (Explicit Not Found / Needs Review States), AI Guardrail: Segmented Performance Evaluation and Drift Monitoring (+19 more)

### Community 36 - "route.py"
Cohesion: 0.14
Nodes (21): DocContent, _budget(), _chars(), clause_pages(), field_pages(), _hits(), home_pages(), is_table_page() (+13 more)

### Community 37 - "models.py"
Cohesion: 0.18
Nodes (21): Approval, Calculation, Claim, Correction, Decision, Job, Page, Payment (+13 more)

### Community 38 - "Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)"
Cohesion: 0.12
Nodes (24): AC-057: Extracted Data Editable While Machine Output and Evidence Are Retained, AI Capability: Estimate/Invoice Comparison, AI Governance, AI Capability: AI Insights Assistant, AI Output Contract, AI Services (Shared Capabilities, Not an Autonomous Decision-Maker), AI Capability: Summarisation, Evidence Traceability (Source-Linked Findings) (+16 more)

### Community 39 - "gpu.py"
Cohesion: 0.14
Nodes (22): card(), end_batch(), ensure(), free_for_model(), ollama_ps(), _override_on(), GPU guard: keep each model wholly where it was planned on the 4 GB card…, How long a GPU job waits for memory before it runs anyway with Ollama's own… (+14 more)

### Community 40 - "Documents API"
Cohesion: 0.20
Nodes (21): correct_type(), doc_view(), _file(), get_doc(), _latest_cls(), list_docs(), original(), page_image() (+13 more)

### Community 41 - "reports.py · stages.py"
Cohesion: 0.22
Nodes (21): accept_proposals(), AcceptIn, adjuster_review(), coverage_review(), decision_view(), DecisionIn, decisions_for(), _fields() (+13 more)

### Community 42 - "DocContent"
Cohesion: 0.18
Nodes (19): main(), Long-file eval (--set long): are the documents inside long files found, and…, _score_fields(), _sets(), _sub(), main(), match_rows(), Extraction / classification eval against the synthetic ground truth (PRD 2.3… (+11 more)

### Community 43 - "Extraction Grounding Checks"
Cohesion: 0.19
Nodes (20): canonical(), dates_in(), fuzzy_contains(), is_deduction(), _mk(), norm(), numbers_in(), parse_date() (+12 more)

### Community 44 - "PRD: Workflow & Status Model"
Cohesion: 0.13
Nodes (22): AC-055: Create a Claim and Locate It by Claim ID, AC-058: Parallel Stage Processing With Configured Dependencies, Claim ID (Shared Claim Identifier), Assignment-Based Claim-Level Access Scopes, Claim-Level Status Model, Claim Status: Pending Approval, End-to-End Claim Workflow (Nine Steps), Success Measure: Workflow Reliability (+14 more)

### Community 45 - "extract.py · image_for_model()"
Cohesion: 0.16
Nodes (18): main(), Photo bake-off: run damage analysis on a folder of photos, save box overlays +…, draw_boxes(), main(), Path, Vision CLI for fast prompt/model iteration. python -m app.vision.cli <file>…, image_for_model(), Downscale an image for a VLM call. Returns JPEG bytes and the size sent. (+10 more)

### Community 46 - "models.py · test_segment.py"
Cohesion: 0.17
Nodes (20): title_prior(), body(), client(), drain(), fake_chat_json(), packet_pdf(), page(), _pp() (+12 more)

### Community 47 - "test_figures.py"
Cohesion: 0.13
Nodes (17): _progress(), Write a running job's progress line from its own short session (the job's…, client(), _drain(), _found(), _jpeg(), made(), fixture (+9 more)

### Community 48 - "Reports.tsx"
Cohesion: 0.14
Nodes (18): TabDef, ago(), pct(), AiTab(), AuditTab(), dur(), EvalCard(), ExceptionsTab() (+10 more)

### Community 49 - "TypeScript Config"
Cohesion: 0.10
Nodes (19): compilerOptions, isolatedModules, jsx, lib, module, moduleResolution, noEmit, resolveJsonModule (+11 more)

### Community 50 - "PRD: Monetary Calculations"
Cohesion: 0.14
Nodes (20): Actual Cash Value (ACV), Claim Exposure (Current Exposure), Decimal Arithmetic for Financial Values (No Binary Floating-Point), Open Decision: Geography, Currency, Language and Date Conventions, Open Decision: Settlement Methodology and Calculation Order, Depreciation (Recoverable and Non-Recoverable), Deterministic Calculation Service for Money Arithmetic, Financial Adjustments (+12 more)

### Community 51 - "mail.py"
Cohesion: 0.16
Nodes (14): _addr(), Attachment, _content(), html_to_text(), _leaves(), parse(), Parsed, Outlook / RFC 822 emails (.eml): headers, body text, attachments, and a reading… (+6 more)

### Community 52 - "mail.py · Writer"
Cohesion: 0.24
Nodes (8): clean(), font(), Reading copies: emails, sheets and Word files rendered to a plain PDF with a…, Running text, wrapped at word boundaries to the measured page width., (font file, or None for base-14 Helvetica; the Font used to measure text)., Lines onto pages, with a running header and a page footer., Characters of `text` that fit in `room` points, cut at a column bar or a space…, Writer

### Community 53 - "autoclose_match()"
Cohesion: 0.15
Nodes (18): _auto_running(), autoclose_match(), autoclose_names(), base(), close_app(), _env_list(), holders(), _names() (+10 more)

### Community 54 - "test_api_contract.py"
Cohesion: 0.19
Nodes (17): analyze_photo(), box_format(), _clean(), context_text(), _dedupe(), has_caption(), _iou(), _once() (+9 more)

### Community 55 - "test_intake.py"
Cohesion: 0.22
Nodes (15): drain(), fake_chat_json(), make_docx(), make_eml(), png(), Intake of emails (.eml), spreadsheets (.xlsx, .csv) and Word files (.docx):…, sov_csv(), sov_rows() (+7 more)

### Community 56 - "ClaimLayout.tsx · ClaimLayout.tsx"
Cohesion: 0.16
Nodes (16): BUSY_STATES, CHIP, chipOf(), clock(), DOT, GpuChip(), GpuPanel(), HolderRow() (+8 more)

### Community 57 - "mail.py · word.py"
Cohesion: 0.20
Nodes (13): _automation_words(), blocks(), _end(), has_macros(), _pdf_ok(), plain_pdf(), Path, Word files (.docx): the reading copy is made by Microsoft Word when it is… (+5 more)

### Community 58 - "vision/figures.py · build()"
Cohesion: 0.21
Nodes (14): _background(), build(), _invoice_scan(), _logo(), main(), _photo(), Path, Synthetic PDFs with photos printed on their pages, for the figure tests and the… (+6 more)

### Community 59 - "Core Models, DB & Auth"
Cohesion: 0.21
Nodes (13): demo_users(), Login, logout(), me(), BaseModel, get, post, Request (+5 more)

### Community 60 - "vision/figures.py · eval/figures.py"
Cohesion: 0.20
Nodes (13): analyse(), detect(), main(), Path, Figure eval: photos printed inside PDFs (seed/generate_figures.py) found,…, Rules only: the scores and the (truth, found) pairs., One photo call per matched photo, with the context the pipeline would send…, crop() (+5 more)

### Community 61 - "Deterministic Table Parsing"
Cohesion: 0.22
Nodes (13): arith_ok(), _d(), grounded_rows(), parse(), parse_cells(), Deterministic table rows from a document's own text lines (estimate and invoice…, One table row, or None. Layout: code | description | qty | unit | price | total…, A wrapped cell sits directly under the line above (within ~1.3 line heights),… (+5 more)

### Community 62 - "test_api_contract.py · test_api_contract.py"
Cohesion: 0.18
Nodes (10): client(), _jpeg(), login(), fixture, Contract tests for the endpoints the React screens read: response shapes match…, Regression: numpy booleans in the photo quality check made every photo ingest…, Real qwen3.5:4b output on the flooded storage-room photo: four damage types on…, test_claim_screens_contract() (+2 more)

### Community 63 - "Core Models, DB & Auth · main.py"
Cohesion: 0.21
Nodes (9): api_route, lifespan(), Request, Queue a rule pass for every open claim the rules have already run on, so its…, recheck_open_claims(), spa(), enqueue(), In-process job queue on the `jobs` table. Two lanes: cpu (ingest/OCR, rules)… (+1 more)

### Community 64 - "PRD: Settlement, Approval & Closure · Role-Based Access Control (RBAC)"
Cohesion: 0.23
Nodes (13): Append-Only Audit Trail, Role-Based Access Control (RBAC), Report: Audit/Export, SET-03: Decision Capture, WRK-06: Activity Timeline, Risk: Sensitive Claim Data Exposure, Auditor / Read-only Reviewer, Claims Handler (+5 more)

### Community 65 - "system.py"
Cohesion: 0.26
Nodes (11): close_app(), CloseApp, _loopback(), Request, Session, This machine's local AI: the GPU guard's state for the header's GPU panel, Run…, These actions touch this machine, so they are accepted only from the app's own…, Let the waiting GPU jobs of this batch run now, with Ollama's own placement… (+3 more)

### Community 66 - "gpu.py · status()"
Cohesion: 0.17
Nodes (12): gpu_status(), get, The guard's state plus the apps holding GPU memory (read from the performance…, health(), get, enabled(), planned_layers(), Let the current batch run without waiting (Ollama places the model itself,… (+4 more)

### Community 67 - "models.py · rules/__init__.py"
Cohesion: 0.26
Nodes (8): Finding, Rule- or AI-generated exception candidate; a person dispositions it., finding_id(), FindingSink, Session, Deterministic rule catalogue (ruleset RS-DEMO-1). Rules turn facts into…, Stable id of the finding a rule raises for (claim, code, key); screens use it…, run_all()

### Community 68 - "vision/figures.py · _join()"
Cohesion: 0.18
Nodes (12): _aligned(), _join(), _ocr_clip(), placements(), Tiles of one picture (strips a scanner or PDF writer cut it into) and stacked…, Top to bottom by rows (boxes that overlap vertically by half share a row), left…, The page's picture boxes (0-1), joined, without logos and icons, in reading…, OCR items inside a figure, in page pixels at OCR_DPI (the coordinates load_pdf… (+4 more)

### Community 69 - "PRD: Overview, Risks & Sample"
Cohesion: 0.23
Nodes (12): Bluepond.ai, Internally Consistent End-to-End Sample Claim Before UAT, David Carter (Sample Adjuster), Property Claim Review & Settlement PRD v1.0, Prototype Issue: Estimate Line Items Do Not Sum to the Displayed RCV, Prototype Issue: Leakage Category Exclusivity and Amount Basis, Prototype Issue: Sample UI Dates Must Not Be Used as Real Dates, Nine-Screen Reference UI Board (Figure A1) (+4 more)

### Community 70 - "config.py"
Cohesion: 0.20
Nodes (4): _ctx(), App settings, loaded from backend/.env (no extra dependency)., NUM_CTX_MODEL="qwen3-vl:4b-instruct=4096" -> {model: context size}. Models not…, Settings

### Community 71 - "fit_probe.py"
Cohesion: 0.33
Nodes (9): _arg(), gpu_mem(), main(), main_alive(), ollama_ps(), Path, queue_state(), Exit 0 only when the main app is not working through jobs, so a GPU step here… (+1 more)

### Community 72 - "Seed Data & API Tests · test_api_contract.py · test_pipeline.py"
Cohesion: 0.31
Nodes (8): kind_of(), client(), drain(), fake_chat_json(), login(), fixture, End-to-end API + pipeline test with a fake model (no GPU): upload -> ingest ->…, test_flow()

### Community 73 - "fit_probe.py · compare_runs.py"
Cohesion: 0.36
Nodes (8): _arg(), load(), main(), Path, Compare a claim processed by the main app (old pipeline) with its replay in…, _ro(), _secs(), Connection

### Community 74 - "config.py · demo_snapshot.py"
Cohesion: 0.39
Nodes (8): active_jobs(), copy(), main(), Keep a copy of the processed demo database and put it back after a rehearsal.…, SQLite online backup: a consistent copy that includes pages still in the WAL…, server_up(), summary(), Path

### Community 75 - "manual_close()"
Cohesion: 0.33
Nodes (7): _audit(), cached_holders(), _make_room(), manual_close(), _note_close(), Close listed apps, biggest first, until `target` MB are free. Only when closing…, An administrator's click on Close for one listed app (api/system.py checks the…

### Community 76 - "config.py · calibrate.py"
Cohesion: 0.48
Nodes (6): calibrate(), image(), interpret(), iou(), main(), Bounding-box convention calibration. Draws shapes at known positions, asks the…

### Community 77 - "intake.py · ingest()"
Cohesion: 0.47
Nodes (5): abs_path(), derived_path(), Path, Originals are immutable and content-addressed (sha256); derived page images…, save_original()

### Community 78 - "Extraction Grounding Checks · id_match()"
Cohesion: 0.50
Nodes (5): id_match(), _id_tokens(), _idn(), Printed tokens for identifier matching. Hyphens, slashes and dots stay inside a…, (score, partial) for an identifier. A match must cover whole printed tokens…

### Community 79 - "Extraction Grounding Checks · verify()"
Cohesion: 0.70
Nodes (5): Return {status, match, lines, refs, ocr_conf}. status:…, _result(), _union(), verify(), Line

### Community 80 - "Brand Logo"
Cohesion: 0.60
Nodes (4): BRAND, join(), Logo(), PondMark()

### Community 81 - "gpu.py · need_steps()"
Cohesion: 0.50
Nodes (4): need_mb(), need_steps(), (MB for the planned placement, MB for the lowest forced step), margins…, VRAM the model's planned placement needs (GPU_LAYERS first step plus the…

### Community 82 - "holders()"
Cohesion: 0.50
Nodes (4): parse_counters(), process_vram(), `pid_N_luid_X_phys_0=bytes` lines -> {pid: MB} on one adapter. A laptop lists…, {pid: MB of dedicated GPU memory}, or None when the counters could not be read.

### Community 83 - "Sandbox Demo Prep"
Cohesion: 0.50
Nodes (3): ok(), Sandbox only: make the reviewer decisions that come before settlement on the…, Response

### Community 84 - "vercel.json"
Cohesion: 0.50
Nodes (3): git, deploymentEnabled, $schema

## Ambiguous Edges - Review These
- `WRK-02: Stage Tracker` → `End-to-End Claim Workflow (Nine Steps)`  [AMBIGUOUS]
  docs/prd/prd.md · relation: references
- `DASH-01: Metric Cards` → `Claim-Level Status Model`  [AMBIGUOUS]
  docs/prd/prd.md · relation: references
- `Data Entity: Coverage Assessment` → `Stage Status: Needs Review`  [AMBIGUOUS]
  docs/prd/prd.md · relation: conceptually_related_to
- `Reserve Amount (Adjuster-Recommended Reserve)` → `Claim Exposure (Current Exposure)`  [AMBIGUOUS]
  docs/prd/prd.md · relation: conceptually_related_to

## Knowledge Gaps
- **172 isolated node(s):** `Tab`, `AdjustmentT`, `BenchmarkT`, `CalcInputsT`, `CalcResultT` (+167 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **26 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **What is the exact relationship between `WRK-02: Stage Tracker` and `End-to-End Claim Workflow (Nine Steps)`?**
  _Edge tagged AMBIGUOUS (relation: references) - confidence is low._
- **What is the exact relationship between `DASH-01: Metric Cards` and `Claim-Level Status Model`?**
  _Edge tagged AMBIGUOUS (relation: references) - confidence is low._
- **What is the exact relationship between `Data Entity: Coverage Assessment` and `Stage Status: Needs Review`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._
- **What is the exact relationship between `Reserve Amount (Adjuster-Recommended Reserve)` and `Claim Exposure (Current Exposure)`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._
- **Why does `DocContent` connect `route.py` to `test_phase1.py · test_phase1.py`, `pipeline.py`, `DocContent`, `extract.py · image_for_model()`, `models.py · test_segment.py`, `db.py`, `test_segment.py`, `Deterministic Table Parsing`, `extract.py`, `Document Loading & OCR`?**
  _High betweenness centrality (0.011) - this node is a cross-community bridge._
- **Why does `cx()` connect `cx()` to `Financials.tsx`, `Estimate & Financials Screens`, `ClaimLayout.tsx`, `Coverage.tsx · Adjuster.tsx`, `DocumentView.tsx`, `review.tsx`, `ui.tsx`, `Reports.tsx`, `ClaimLayout.tsx · ClaimLayout.tsx`, `Financials.tsx · cx()`?**
  _High betweenness centrality (0.010) - this node is a cross-community bridge._
- **Are the 30 inferred relationships involving `DocContent` (e.g. with `_sets()` and `enqueue_classify()`) actually correct?**
  _`DocContent` has 30 INFERRED edges - model-reasoned connections that need verification._