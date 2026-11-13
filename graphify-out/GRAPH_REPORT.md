# Graph Report - infallible-nobel-411697  (2026-11-14)

## Corpus Check
- 140 files · ~164,286 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 2304 nodes · 5911 edges · 113 communities (88 shown, 25 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 407 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- api/settlement.py
- app/gpu_lock.py
- Estimate & Financials Screens
- estimate.py
- ClaimLayout.tsx
- Financials.tsx
- test_phase1.py
- DocumentView.tsx
- App.tsx
- Overview.tsx
- Coverage.tsx
- cx()
- report.py · report.py
- estimate.py · services/settlement.py
- Frontend Dependencies
- Claim
- Reports.tsx
- pipeline.py
- sheets.py
- reports.py
- intake.py
- PRD: Settlement, Approval & Closure
- db.py
- test_segment.py
- extract.py
- PRD: Review Screens & Data Model
- Coverage.tsx · Adjuster.tsx
- Extraction Grounding Checks
- PRD: Integrations & Roadmap
- Document Loading & OCR
- PRD: Estimate & Invoice Validation
- Document
- route.py
- PRD: Intake & Non-Functional
- photo.py
- Job
- Property Claim Review & Settlement Application
- Adjuster & Coverage Rules
- DocContent
- Documents API
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)
- vision/figures.py
- PRD: Workflow & Status Model
- reports.py · stages.py
- config.py
- api/settlement.py · financial.py
- test_segment.py · test_segment.py
- test_intake.py
- TypeScript Config
- PRD: Monetary Calculations
- mail.py
- fit_probe.py
- mail.py · Writer
- test_figures.py
- test_api_contract.py
- Adjuster & Coverage Rules · AIOutput · facts.py
- test_api_contract.py · claim_data.py
- Financials.tsx · cx()
- Core Models, DB & Auth
- mail.py · word.py
- Adjuster & Coverage Rules · coverage.py
- photo_page()
- generate_long.py
- Deterministic Table Parsing
- build()
- PRD: Overview, Risks & Sample
- test_api_contract.py · test_build2.py
- PRD: Settlement, Approval & Closure · Role-Based Access Control (RBAC)
- now() · initial.py
- test_api_contract.py · test_build3.py
- find()
- test_api_contract.py · imagecheck.py
- Seed Data & API Tests · test_api_contract.py · test_pipeline.py
- report.py · demo_snapshot.py
- eval/figures.py
- intake.py · ingest()
- Brand Logo
- Job · spa()
- Sandbox Demo Prep
- test_phase1.py · fetch_photos.py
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
- Core Models, DB & Auth · User
- Adjuster & Coverage Rules · AIOutput · User · User
- intake.py · User
- api/settlement.py · Claim · Claim
- Document · User
- Demo Snapshot Script · Path
- Sandbox Demo Prep · Response
- test_intake.py · fixture
- intake.py · Claim
- api/settlement.py · get
- Document · Page
- test_phase1.py · test_phase1.py
- intake.py · Parsed
- SPA Fallback Route
- api/settlement.py · User

## God Nodes (most connected - your core abstractions)
1. `cx()` - 80 edges
2. `DocContent` - 56 edges
3. `money()` - 42 edges
4. `ts` - 40 edges
5. `j()` - 32 edges
6. `get_claim()` - 29 edges
7. `Claim` - 28 edges
8. `titleCase()` - 28 edges
9. `vars()` - 28 edges
10. `Page` - 27 edges

## Surprising Connections (you probably didn't know these)
- `test_packet_split_repeat_and_undo()` --uses--> `AuditEvent`  [INFERRED]
  backend/tests/test_segment.py → backend/app/models.py
- `claim_jobs()` --uses--> `Job`  [INFERRED]
  backend/app/api/claims.py → backend/app/models.py
- `complete_stage()` --uses--> `Job`  [INFERRED]
  backend/app/api/claims.py → backend/app/models.py
- `process()` --uses--> `Job`  [INFERRED]
  backend/seed/seed.py → backend/app/models.py
- `test_packet_split_repeat_and_undo()` --uses--> `Job`  [INFERRED]
  backend/tests/test_segment.py → backend/app/models.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Decision Architecture: AI Proposes, Rules Validate, People Decide** — prd_principle_ai_proposes_rules_validate_people_decide, prd_ai_services, prd_business_rule_catalogue, prd_hitl_review [EXTRACTED 1.00]
- **Nine-Screen End-to-End Claim Workflow (Dashboard Through Settlement and Closure)** — prd_screen_claims_dashboard, prd_screen_claim_intake, prd_screen_claim_workspace, prd_screen_initial_claim_review, prd_screen_policy_coverage_review, prd_screen_adjuster_findings_review, prd_screen_estimate_analysis, prd_screen_invoices_financial_validation, prd_screen_settlement_approval_closure [EXTRACTED 1.00]
- **Settlement Calculation Components (RCV/ACV, Depreciation, Deductible, Prior Payments, Adjustments to Net Settlement)** — prd_rcv, prd_depreciation, prd_acv, prd_deductible, prd_prior_payments, prd_financial_adjustments, prd_net_settlement_consideration, prd_entity_settlement_recommendation [EXTRACTED 1.00]

## Communities (113 total, 25 thin omitted)

### Community 0 - "api/settlement.py"
Cohesion: 0.06
Nodes (93): AuditEvent, get_claim(), j(), JSON-safe conversion (Decimal as exact string)., initial_review(), insights(), _label(), photos() (+85 more)

### Community 1 - "app/gpu_lock.py"
Cohesion: 0.06
Nodes (63): alive(), Busy, enabled(), hold(), lock_path(), main_alive(), main_busy(), _mine() (+55 more)

### Community 2 - "Estimate & Financials Screens"
Cohesion: 0.04
Nodes (61): Changes(), changeText(), COLORS, Discrepancies(), Duplicates(), Estimate(), FlagCard(), flagId() (+53 more)

### Community 3 - "estimate.py"
Cohesion: 0.06
Nodes (62): version_view(), applicable(), data(), _demo_for(), item_for(), months_apart(), policy(), public_for() (+54 more)

### Community 4 - "ClaimLayout.tsx"
Cohesion: 0.07
Nodes (52): InitialReview, usePresence(), vars(), ValidationList(), isDone(), STAGE_PERM, StageBar(), useCanStage() (+44 more)

### Community 5 - "Financials.tsx"
Cohesion: 0.06
Nodes (57): FLAG, date(), money(), todayIso(), CauseTerm(), Proposal(), Financials(), FinFlagCard() (+49 more)

### Community 6 - "test_phase1.py"
Cohesion: 0.06
Nodes (44): call_stats(), _nvidia_smi(), OllamaProvider, _partial_array(), ProviderError, RuntimeError, Local model provider (Ollama). One GPU lane: calls are serialised process-wide…, After an unload: read nvidia-smi afresh (not the 10 s cache) until the used… (+36 more)

### Community 7 - "DocumentView.tsx"
Cohesion: 0.06
Nodes (48): Documents, ACCEPT, Dropzone(), boxStyle(), cellLabel(), Ctx, docOf(), EvidenceDrawer() (+40 more)

### Community 8 - "App.tsx"
Cohesion: 0.06
Nodes (43): api, ApiError, Adjuster, ClaimLayout, Coverage, Dashboard, DocumentView, Estimate (+35 more)

### Community 9 - "Overview.tsx"
Cohesion: 0.06
Nodes (48): Overview, foldRulePasses(), isActive(), JOB_LABEL, JobsBanner(), JobsList(), progressOf(), useJobs() (+40 more)

### Community 10 - "Coverage.tsx"
Cohesion: 0.06
Nodes (43): COMPARE_LABEL, CompareTable(), DISP_LABEL, DispMode, FieldTable(), FindingActions(), FindingList(), isOpenFinding() (+35 more)

### Community 11 - "cx()"
Cohesion: 0.08
Nodes (38): ClaimsList, Placeholder, AttentionChips(), ClaimTable(), LOSS_ICONS, LossType(), STAGE_LABEL, STAGE_ORDER (+30 more)

### Community 12 - "report.py · report.py"
Cohesion: 0.12
Nodes (42): ordered(), Upload order, with each file's children right after it (segments by page,…, build_pack(), build_report(), cell(), _dump(), _h(), money() (+34 more)

### Community 13 - "estimate.py · services/settlement.py"
Cohesion: 0.09
Nodes (37): Finding, Rule- or AI-generated exception candidate; a person dispositions it., fmt(), Decimal, q(), RS-DEMO-1 money rule: Decimal only, two places, rounded half up. The rounding…, Display text for notes and reports, e.g. $172,052.00 or -$1,500.00. Never…, usd() (+29 more)

### Community 14 - "Frontend Dependencies"
Cohesion: 0.05
Nodes (41): @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, dependencies, @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, lucide-react (+33 more)

### Community 15 - "Claim"
Cohesion: 0.15
Nodes (39): activity(), audit_view(), c_locked(), claim_jobs(), ClaimIn, ClaimPatch, complete_stage(), create_claim() (+31 more)

### Community 16 - "Reports.tsx"
Cohesion: 0.09
Nodes (36): BarList(), CountUp(), Donut(), join(), played, prefersReducedMotion(), Ring(), Seg (+28 more)

### Community 17 - "pipeline.py"
Cohesion: 0.15
Nodes (38): AIOutput, classify_job(), _cls_output(), content_for(), crosscheck_job(), enqueue_classify(), extract_job(), _failed() (+30 more)

### Community 18 - "sheets.py"
Cohesion: 0.12
Nodes (32): clip(), amount(), _cell(), _cents(), col_letter(), _column(), detect_sov(), find_sov() (+24 more)

### Community 19 - "reports.py"
Cohesion: 0.10
Nodes (31): _ai(), audit_csv(), _dec(), _evals(), _event_view(), _exceptions(), _files(), _hours() (+23 more)

### Community 20 - "intake.py"
Cohesion: 0.10
Nodes (33): Readers for files that are not PDFs or images: emails (.eml), spreadsheets…, _cell_refs(), dedupe_pool(), file_attachments(), file_figures(), looks_like_email(), _parts_sum(), Claim (+25 more)

### Community 21 - "PRD: Settlement, Approval & Closure"
Cohesion: 0.10
Nodes (35): AC-056: Documents Uploaded, Validated, Classified and Linked to the Correct Claim, AC-059: Coverage, Estimate, Invoice and Financial Findings Are Evidence-Linked and Reviewable, AC-060: Financial Amounts Reproducible From Stored Inputs and Rule Versions, AC-061: Exceptions Can Be Assigned, Dispositioned, Waived and Audited, AC-062: Settlement Approval Follows Authority and Segregation-of-Duties Controls, AC-064: Final Claim Pack Holds Documents, Calculations, Exceptions, Approvals and Payment History, Configurable Approval Authority Limits and Delegation, Authorised Override or Waiver With Recorded Reason (+27 more)

### Community 22 - "db.py"
Cohesion: 0.08
Nodes (25): _add_missing_columns(), Base, get_db(), init_db(), _json_default(), Money, new_id(), _pragma() (+17 more)

### Community 23 - "test_segment.py"
Cohesion: 0.11
Nodes (29): doc_ids(), _family(), _markers(), _norm_head(), PageProfile, profile(), profile_page(), VPage (+21 more)

### Community 24 - "extract.py"
Cohesion: 0.10
Nodes (32): Call, extraction_schema(), field_schema(), Document classes (PRD 6) and the fields/tables extracted from each. Field kinds…, One object per call: the requested fields (all of the type's fields when…, EXTRACT_SPARSE: only the fields a page group prints, as a list, so a group that…, sparse_schema(), _table_schema() (+24 more)

### Community 25 - "PRD: Review Screens & Data Model"
Cohesion: 0.11
Nodes (33): AI Capability: OCR and Extraction, Claim Data Model and Traceability, Date of Loss, Policy Deductible, Data Entity: Adjuster Report, Data Entity: Claim (Canonical Claim Record), Data Entity: Coverage Assessment, Data Entity: Damage Item (+25 more)

### Community 26 - "Coverage.tsx · Adjuster.tsx"
Cohesion: 0.09
Nodes (26): DecisionControl(), DecisionOption, OUTCOME, OutcomeIcon(), outcomeTone(), StageTitle(), TONE_ON, VarianceGauge() (+18 more)

### Community 27 - "Extraction Grounding Checks"
Cohesion: 0.13
Nodes (29): canonical(), dates_in(), fuzzy_contains(), id_match(), _id_tokens(), _idn(), is_deduction(), _mk() (+21 more)

### Community 28 - "PRD: Integrations & Roadmap"
Cohesion: 0.09
Nodes (31): AC-063: Payment and Closure Statuses Based on Confirmed Evidence, Claim Status: Payment Processing, Claim Status: Settled, Open Decision: Required Document Formats, Open Decision: Payment Initiation vs External Payment Recording, Open Decision: Approved Pricing Source and Regions, Open Decision: Retention and Compliance Obligations, Open Decision: Service Levels (SLAs) (+23 more)

### Community 29 - "Document Loading & OCR"
Cohesion: 0.13
Nodes (26): _figure_ocr(), _figures(), group_rows(), _image_ocr(), Line, load(), load_image(), load_pdf() (+18 more)

### Community 30 - "PRD: Estimate & Invoice Validation"
Cohesion: 0.11
Nodes (30): AI Capability: Entity Resolution, AI Capability: Exception Detection, Business Rule Catalogue (Configurable Rule Groups), Duplicate Detection (Flag With Evidence, Never Silently Delete), Data Entity: Estimate / Estimate Line, Data Entity: Invoice / Invoice Line, Success Measure: Exception Usefulness, MVP 3 - Cost Review (+22 more)

### Community 31 - "Document"
Cohesion: 0.14
Nodes (27): children(), file_doc(), first_page(), is_active(), page_of(), pages_of(), Document, Session (+19 more)

### Community 32 - "route.py"
Cohesion: 0.13
Nodes (26): DocContent, Page, Page images are read lazily: a 600-page document's text work never touches its…, _budget(), _chars(), clause_pages(), field_pages(), _hits() (+18 more)

### Community 33 - "PRD: Intake & Non-Functional"
Cohesion: 0.10
Nodes (29): API Design Principles, Asynchronous Jobs and Webhooks, Correlation IDs and Trace Context, Open Decision: Intake Channels in Release 1, Desktop-First Responsive Enterprise Web Application, Data Entity: Audit Event, Data Entity: Document, Idempotency Keys (Claim Creation, Document Upload, Payment Initiation) (+21 more)

### Community 34 - "photo.py"
Cohesion: 0.12
Nodes (25): main(), Photo bake-off: run damage analysis on a folder of photos, save box overlays +…, draw_boxes(), main(), Path, Vision CLI for fast prompt/model iteration. python -m app.vision.cli <file>…, image_for_model(), Downscale an image for a VLM call. Returns JPEG bytes and the size sent. (+17 more)

### Community 35 - "Job"
Cohesion: 0.13
Nodes (16): health(), lifespan(), get, Queue a rule pass for every open claim the rules have already run on, so its…, recheck_open_claims(), Job, enqueue(), pick() (+8 more)

### Community 36 - "Property Claim Review & Settlement Application"
Cohesion: 0.09
Nodes (27): AI Capability: Document Classification, AI Capability: Image Analysis, Cause of Loss, AI Guardrail: Mandatory Review for Low Confidence, Conflicts, Ambiguity and High Impact, AI Guardrail: No Invented Facts (Explicit Not Found / Needs Review States), AI Guardrail: Segmented Performance Evaluation and Drift Monitoring, Human-in-the-Loop (HITL) Review, Document AI / OCR Service (+19 more)

### Community 37 - "Adjuster & Coverage Rules"
Cohesion: 0.17
Nodes (25): build(), _cats(), compare_cause(), compare_circumstances(), compare_location(), compare_scope(), _gradual_only(), is_pre_existing() (+17 more)

### Community 38 - "DocContent"
Cohesion: 0.17
Nodes (22): main(), Long-file eval (--set long): are the documents inside long files found, and…, _score_fields(), _sets(), _sub(), main(), match_rows(), Extraction / classification eval against the synthetic ground truth (PRD 2.3… (+14 more)

### Community 39 - "Documents API"
Cohesion: 0.18
Nodes (23): correct_type(), doc_view(), _file(), get_doc(), _latest_cls(), list_docs(), original(), page_image() (+15 more)

### Community 40 - "Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)"
Cohesion: 0.12
Nodes (24): AC-057: Extracted Data Editable While Machine Output and Evidence Are Retained, AI Capability: Estimate/Invoice Comparison, AI Governance, AI Capability: AI Insights Assistant, AI Output Contract, AI Capability: Policy Clause Retrieval, AI Services (Shared Capabilities, Not an Autonomous Decision-Maker), AI Capability: Summarisation (+16 more)

### Community 41 - "vision/figures.py"
Cohesion: 0.17
Nodes (20): attach_captions(), _band_runs(), _bottom(), Figure, inside(), _line_ids(), line_items(), Figures on PDF pages: the pictures a page carries, and what each one is. A… (+12 more)

### Community 42 - "PRD: Workflow & Status Model"
Cohesion: 0.13
Nodes (22): AC-055: Create a Claim and Locate It by Claim ID, AC-058: Parallel Stage Processing With Configured Dependencies, Claim ID (Shared Claim Identifier), Assignment-Based Claim-Level Access Scopes, Claim-Level Status Model, Claim Status: Pending Approval, End-to-End Claim Workflow (Nine Steps), Success Measure: Workflow Reliability (+14 more)

### Community 43 - "reports.py · stages.py"
Cohesion: 0.21
Nodes (20): accept_proposals(), AcceptIn, adjuster_review(), coverage_review(), decision_view(), DecisionIn, decisions_for(), _fields() (+12 more)

### Community 44 - "config.py"
Cohesion: 0.11
Nodes (14): _ctx(), _layers(), App settings, loaded from backend/.env (no extra dependency)., GPU_LAYERS="qwen3.5:4b=33:3900/32:2800,qwen3:4b-instruct-2507-q4_K_M=37:3250"…, NUM_CTX_MODEL="qwen3-vl:4b-instruct=4096" -> {model: context size}. Models not…, Settings, calibrate(), image() (+6 more)

### Community 45 - "api/settlement.py · financial.py"
Cohesion: 0.20
Nodes (19): Approval, Calculation, Claim, Correction, Decision, Page, Payment, Persistence model. Rules baked in: machine outputs are never overwritten… (+11 more)

### Community 46 - "test_segment.py · test_segment.py"
Cohesion: 0.17
Nodes (20): title_prior(), body(), client(), drain(), fake_chat_json(), packet_pdf(), page(), _pp() (+12 more)

### Community 47 - "test_intake.py"
Cohesion: 0.19
Nodes (17): client(), drain(), fake_chat_json(), make_docx(), make_eml(), png(), Intake of emails (.eml), spreadsheets (.xlsx, .csv) and Word files (.docx):…, sov_csv() (+9 more)

### Community 48 - "TypeScript Config"
Cohesion: 0.10
Nodes (19): compilerOptions, isolatedModules, jsx, lib, module, moduleResolution, noEmit, resolveJsonModule (+11 more)

### Community 49 - "PRD: Monetary Calculations"
Cohesion: 0.14
Nodes (20): Actual Cash Value (ACV), Claim Exposure (Current Exposure), Decimal Arithmetic for Financial Values (No Binary Floating-Point), Open Decision: Geography, Currency, Language and Date Conventions, Open Decision: Settlement Methodology and Calculation Order, Depreciation (Recoverable and Non-Recoverable), Deterministic Calculation Service for Money Arithmetic, Financial Adjustments (+12 more)

### Community 50 - "mail.py"
Cohesion: 0.16
Nodes (14): _addr(), Attachment, _content(), html_to_text(), _leaves(), parse(), Parsed, Outlook / RFC 822 emails (.eml): headers, body text, attachments, and a reading… (+6 more)

### Community 51 - "fit_probe.py"
Cohesion: 0.17
Nodes (17): _arg(), load(), main(), Path, Compare a claim processed by the main app (old pipeline) with its replay in…, _ro(), _secs(), _arg() (+9 more)

### Community 52 - "mail.py · Writer"
Cohesion: 0.24
Nodes (8): clean(), font(), Reading copies: emails, sheets and Word files rendered to a plain PDF with a…, Running text, wrapped at word boundaries to the measured page width., (font file, or None for base-14 Helvetica; the Font used to measure text)., Lines onto pages, with a running header and a page footer., Characters of `text` that fit in `room` points, cut at a column bar or a space…, Writer

### Community 53 - "test_figures.py"
Cohesion: 0.14
Nodes (15): _progress(), Write a running job's progress line from its own short session (the job's…, client(), _drain(), _jpeg(), made(), fixture, Photos printed inside PDFs (vision/figures.py, fig-v1): found with their kind… (+7 more)

### Community 54 - "test_api_contract.py"
Cohesion: 0.14
Nodes (14): _dedupe(), _iou(), Merge what small VLMs repeat, deterministically and without losing anything: 1.…, client(), _jpeg(), login(), fixture, Contract tests for the endpoints the React screens read: response shapes match… (+6 more)

### Community 55 - "Adjuster & Coverage Rules · AIOutput · facts.py"
Cohesion: 0.25
Nodes (16): corrections_for(), doc_fields(), docs_of(), fields(), output_view(), AIOutput, Document, Session (+8 more)

### Community 56 - "test_api_contract.py · claim_data.py"
Cohesion: 0.24
Nodes (12): estimate_totals(), _estimate_v1_lines(), _estimate_v2_lines(), _inv(), InvLine, invoice_total(), leakage(), Line (+4 more)

### Community 57 - "Financials.tsx · cx()"
Cohesion: 0.15
Nodes (15): Intake, ActionBar(), Tabs(), cleanAmount(), EMPTY, Form, Intake(), localToday() (+7 more)

### Community 58 - "Core Models, DB & Auth"
Cohesion: 0.19
Nodes (14): demo_users(), Login, logout(), me(), BaseModel, get, post, Request (+6 more)

### Community 59 - "mail.py · word.py"
Cohesion: 0.20
Nodes (13): _automation_words(), blocks(), _end(), has_macros(), _pdf_ok(), plain_pdf(), Path, Word files (.docx): the reading copy is made by Microsoft Word when it is… (+5 more)

### Community 60 - "Adjuster & Coverage Rules · coverage.py"
Cohesion: 0.20
Nodes (13): First sentence, cut at a word boundary., short(), build(), category_of(), cause_profile(), clause_groups(), clause_type(), money() (+5 more)

### Community 61 - "photo_page()"
Cohesion: 0.14
Nodes (16): _aligned(), _area(), crop(), _inter(), _iou(), _join(), photo_page(), Tiles of one picture (strips a scanner or PDF writer cut it into) and stacked… (+8 more)

### Community 62 - "generate_long.py"
Cohesion: 0.26
Nodes (11): Document, A page range of its parent's file: no bytes or pages of its own., build(), email_page(), main(), _page(), photo_pages(), policy_forms() (+3 more)

### Community 63 - "Deterministic Table Parsing"
Cohesion: 0.22
Nodes (14): to_decimal(), arith_ok(), _d(), grounded_rows(), parse(), parse_cells(), Deterministic table rows from a document's own text lines (estimate and invoice…, One table row, or None. Layout: code | description | qty | unit | price | total… (+6 more)

### Community 64 - "build()"
Cohesion: 0.21
Nodes (14): _background(), build(), _invoice_scan(), _logo(), main(), _photo(), Path, Synthetic PDFs with photos printed on their pages, for the figure tests and the… (+6 more)

### Community 65 - "PRD: Overview, Risks & Sample"
Cohesion: 0.20
Nodes (14): Bluepond.ai, Internally Consistent End-to-End Sample Claim Before UAT, David Carter (Sample Adjuster), Property Claim Review & Settlement PRD v1.0, Prototype Issue: Estimate Line Items Do Not Sum to the Displayed RCV, Prototype Issue: Leakage Category Exclusivity and Amount Basis, Prototype Issue: Sample UI Dates Must Not Be Used as Real Dates, Nine-Screen Reference UI Board (Figure A1) (+6 more)

### Community 66 - "test_api_contract.py · test_build2.py"
Cohesion: 0.18
Nodes (6): _doc(), Build #2: FNOL vs adjuster comparison, coverage proposals and reviewer…, One photo can carry several review signals, so each finding's title names its…, _row(), test_adjuster_and_coverage_screens_and_decisions(), test_every_photo_review_signal_has_its_own_title()

### Community 67 - "PRD: Settlement, Approval & Closure · Role-Based Access Control (RBAC)"
Cohesion: 0.23
Nodes (13): Append-Only Audit Trail, Role-Based Access Control (RBAC), Report: Audit/Export, SET-03: Decision Capture, WRK-06: Activity Timeline, Risk: Sensitive Claim Data Exposure, Auditor / Read-only Reviewer, Claims Handler (+5 more)

### Community 68 - "now() · initial.py"
Cohesion: 0.35
Nodes (10): completeness(), _days(), duplicate_candidates(), Claim, date, Session, Initial claim review rules (PRD 5.4): FNOL validations, document completeness,…, _refs() (+2 more)

### Community 69 - "test_api_contract.py · test_build3.py"
Cohesion: 0.38
Nodes (9): _field(), build_claim(), _estimate(), _flag(), _line(), Build #3 and release: estimate flags, invoice leakage, the 122,960.00…, test_estimate_and_invoice_checks(), test_evidence_requested_counts_as_open() (+1 more)

### Community 70 - "find()"
Cohesion: 0.24
Nodes (10): _confident_words(), find(), _ocr_clip(), placements(), Top to bottom by rows (boxes that overlap vertically by half share a row), left…, The page's picture boxes (0-1), joined, without logos and icons, in reading…, OCR items inside a figure, in page pixels at OCR_DPI (the coordinates load_pdf…, The figures of one page. words: the text layer (pg.get_text("words"));… (+2 more)

### Community 71 - "test_api_contract.py · imagecheck.py"
Cohesion: 0.27
Nodes (7): _gps(), hamming(), _km(), metadata(), date, Photo metadata and quality signals (no model). Authenticity signals are review…, signals()

### Community 72 - "Seed Data & API Tests · test_api_contract.py · test_pipeline.py"
Cohesion: 0.31
Nodes (8): kind_of(), client(), drain(), fake_chat_json(), login(), fixture, End-to-end API + pipeline test with a fake model (no GPU): upload -> ingest ->…, test_flow()

### Community 73 - "report.py · demo_snapshot.py"
Cohesion: 0.39
Nodes (8): active_jobs(), copy(), main(), Keep a copy of the processed demo database and put it back after a rehearsal.…, SQLite online backup: a consistent copy that includes pages still in the WAL…, server_up(), summary(), Path

### Community 74 - "eval/figures.py"
Cohesion: 0.39
Nodes (7): analyse(), detect(), main(), Path, Figure eval: photos printed inside PDFs (seed/generate_figures.py) found,…, Rules only: the scores and the (truth, found) pairs., One photo call per matched photo, with the context the pipeline would send…

### Community 75 - "intake.py · ingest()"
Cohesion: 0.47
Nodes (5): abs_path(), derived_path(), Path, Originals are immutable and content-addressed (sha256); derived page images…, save_original()

### Community 76 - "Brand Logo"
Cohesion: 0.60
Nodes (4): BRAND, join(), Logo(), PondMark()

### Community 77 - "Job · spa()"
Cohesion: 0.50
Nodes (4): api_route, Request, spa(), FileResponse

### Community 78 - "Sandbox Demo Prep"
Cohesion: 0.50
Nodes (3): ok(), Sandbox only: make the reviewer decisions that come before settlement on the…, Response

### Community 79 - "test_phase1.py · fetch_photos.py"
Cohesion: 0.50
Nodes (3): main(), Download the openly licensed damage photos used for the photo bake-off and the…, RuntimeError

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
- **161 isolated node(s):** `ReconFilter`, `Tab`, `Decision`, `PayStatus`, `DispMode` (+156 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **25 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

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
- **Why does `DocContent` connect `route.py` to `photo.py`, `DocContent`, `test_phase1.py`, `test_segment.py · test_segment.py`, `pipeline.py`, `db.py`, `test_segment.py`, `extract.py`, `Document Loading & OCR`, `Deterministic Table Parsing`?**
  _High betweenness centrality (0.009) - this node is a cross-community bridge._
- **Why does `Login` connect `Core Models, DB & Auth` to `Claim`?**
  _High betweenness centrality (0.007) - this node is a cross-community bridge._
- **Are the 30 inferred relationships involving `DocContent` (e.g. with `_sets()` and `enqueue_classify()`) actually correct?**
  _`DocContent` has 30 INFERRED edges - model-reasoned connections that need verification._