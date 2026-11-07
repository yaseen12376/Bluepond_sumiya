# Graph Report - infallible-nobel-411697  (2026-11-07)

## Corpus Check
- 129 files · ~144,228 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 2017 nodes · 5780 edges · 104 communities (85 shown, 19 thin omitted)
- Extraction: 89% EXTRACTED · 10% INFERRED · 0% AMBIGUOUS · INFERRED: 605 edges (avg confidence: 0.92)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Financials.tsx
- Claim
- api/settlement.py
- ui.tsx
- test_phase1.py
- Claim Workspace & Overview UI
- Financials.tsx · cx()
- test_segment.py
- Frontend Dependencies
- Extraction Grounding Checks
- extract.py
- Adjuster & Coverage Rules · AIOutput
- Dashboard.tsx
- estimate.py
- report.py
- Reports.tsx
- Review Actions & Documents UI
- PRD: Estimate & Invoice Validation
- PRD: Settlement, Approval & Closure
- sheets.py
- pipeline.py
- fit_probe.py
- Evidence & Initial Review UI
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)
- Property Claim Review & Settlement Application
- Estimate & Financials Screens
- PRD: Intake & Non-Functional
- PRD: Review Screens & Data Model
- DocContent
- PRD: Workflow & Status Model
- reports.py
- Photo Analysis
- Adjuster & Coverage Rules
- Document Loading & OCR
- db.py
- intake.py
- Documents API
- estimate.py · services/settlement.py
- reports.py · test_build2.py
- report.py · report.py
- PRD: Integrations & Roadmap
- Stage Views & Decisions API
- mail.py
- Document
- now()
- route.py
- Claim Intake UI
- TypeScript Config
- PRD: Monetary Calculations
- test_intake.py
- Writer
- Adjuster & Coverage Screens
- Coverage.tsx
- word.py
- Adjuster & Coverage Rules · coverage.py
- Page
- docs.py
- Core Models, DB & Auth
- Deterministic Table Parsing
- Seed Data & API Tests · test_api_contract.py
- PRD: Overview, Risks & Sample
- Adjuster & Coverage Screens · decisions.tsx
- Coverage.tsx · btnClass()
- Image Authenticity Checks
- Core Models, DB & Auth · services/auth.py
- now() · Runner
- api/settlement.py · financial.py
- generate_long.py
- report.py · demo_snapshot.py
- App.tsx · App.tsx
- Seed Data & API Tests · test_api_contract.py · test_pipeline.py
- sov_outputs()
- Core Models, DB & Auth · config.py
- models.py
- Brand Logo
- Sandbox Demo Prep
- Claim Workspace & Overview UI · ErrorBoundary
- Core Models, DB & Auth · spa()
- Sandbox Photo Upload
- api/settlement.py · Approval
- Documents API · patch
- api/settlement.py · Claim
- Stage Views & Decisions API · BaseModel
- Stage Views & Decisions API · post
- Stage Views & Decisions API · User
- Core Models, DB & Auth · User
- report.py · Claim
- api/settlement.py · Claim
- Seed Data & API Tests
- Demo Snapshot Script · Path
- api/settlement.py · Calculation
- api/settlement.py · Finding
- api/settlement.py · get
- api/settlement.py · Payment
- SPA Fallback Route
- api/settlement.py · User

## God Nodes (most connected - your core abstractions)
1. `cx()` - 101 edges
2. `User` - 81 edges
3. `Document` - 78 edges
4. `Claim` - 60 edges
5. `DocContent` - 56 edges
6. `AIOutput` - 45 edges
7. `vars()` - 41 edges
8. `record()` - 39 edges
9. `ts` - 38 edges
10. `money()` - 38 edges

## Surprising Connections (you probably didn't know these)
- `doc_counts()` --uses--> `Document`  [INFERRED]
  backend/app/services/workflow.py → backend/app/models.py
- `FindingSink` --uses--> `Finding`  [INFERRED]
  backend/app/services/rules/__init__.py → backend/app/models.py
- `NextAction()` --calls--> `cx()`  [EXTRACTED]
  frontend/src/pages/claim/Overview.tsx → frontend/src/components/ui.tsx
- `build()` --uses--> `Claim`  [INFERRED]
  backend/app/services/rules/adjuster.py → backend/app/models.py
- `build()` --uses--> `Document`  [INFERRED]
  backend/app/services/rules/adjuster.py → backend/app/models.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Decision Architecture: AI Proposes, Rules Validate, People Decide** — prd_principle_ai_proposes_rules_validate_people_decide, prd_ai_services, prd_business_rule_catalogue, prd_hitl_review [EXTRACTED 1.00]
- **Nine-Screen End-to-End Claim Workflow (Dashboard Through Settlement and Closure)** — prd_screen_claims_dashboard, prd_screen_claim_intake, prd_screen_claim_workspace, prd_screen_initial_claim_review, prd_screen_policy_coverage_review, prd_screen_adjuster_findings_review, prd_screen_estimate_analysis, prd_screen_invoices_financial_validation, prd_screen_settlement_approval_closure [EXTRACTED 1.00]
- **Settlement Calculation Components (RCV/ACV, Depreciation, Deductible, Prior Payments, Adjustments to Net Settlement)** — prd_rcv, prd_depreciation, prd_acv, prd_deductible, prd_prior_payments, prd_financial_adjustments, prd_net_settlement_consideration, prd_entity_settlement_recommendation [EXTRACTED 1.00]

## Communities (104 total, 19 thin omitted)

### Community 0 - "Financials.tsx"
Cohesion: 0.05
Nodes (70): Financials, Settlement, ts, ACTION_VERB, date(), dateTime(), fmtValue(), isMoneyKey() (+62 more)

### Community 1 - "Claim"
Cohesion: 0.09
Nodes (60): activity(), audit_view(), c_locked(), claim_jobs(), ClaimIn, ClaimPatch, complete_stage(), create_claim() (+52 more)

### Community 2 - "api/settlement.py"
Cohesion: 0.11
Nodes (64): get_claim(), j(), JSON-safe conversion (Decimal as exact string)., _amount(), approval_view(), ApprovalIn, by_status(), calc_view() (+56 more)

### Community 3 - "ui.tsx"
Cohesion: 0.06
Nodes (50): api, ApiError, Placeholder, AuthProvider(), AuthState, Ctx, fetchMe(), useAuth() (+42 more)

### Community 4 - "test_phase1.py"
Cohesion: 0.07
Nodes (41): _layers(), GPU_LAYERS="qwen3.5:4b=33:3900/32:2800,qwen3:4b-instruct-2507-q4_K_M=37:3250"…, call_stats(), _nvidia_smi(), OllamaProvider, _partial_array(), ProviderError, Local model provider (Ollama). One GPU lane: calls are serialised process-wide… (+33 more)

### Community 5 - "Claim Workspace & Overview UI"
Cohesion: 0.06
Nodes (47): ClaimLayout, Overview, LossType(), foldRulePasses(), isActive(), JOB_LABEL, JobsBanner(), JobsList() (+39 more)

### Community 6 - "Financials.tsx · cx()"
Cohesion: 0.09
Nodes (44): Estimate, Amt(), CategoryBreakdown(), FLAG, FlagChip(), ReadMethod(), Signed(), vars() (+36 more)

### Community 7 - "test_segment.py"
Cohesion: 0.09
Nodes (38): _shingles(), PageProfile, boundaries(), _family_label(), join(), label(), _new_id(), _opens() (+30 more)

### Community 8 - "Frontend Dependencies"
Cohesion: 0.05
Nodes (41): @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, dependencies, @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, lucide-react (+33 more)

### Community 9 - "Extraction Grounding Checks"
Cohesion: 0.11
Nodes (39): _score_fields(), match_rows(), canonical(), confidence(), dates_in(), fuzzy_contains(), id_match(), _id_tokens() (+31 more)

### Community 10 - "extract.py"
Cohesion: 0.09
Nodes (36): Call, extraction_schema(), field_schema(), Document classes (PRD 6) and the fields/tables extracted from each. Field kinds…, One object per call: the requested fields (all of the type's fields when…, EXTRACT_SPARSE: only the fields a page group prints, as a list, so a group that…, sparse_schema(), _table_schema() (+28 more)

### Community 11 - "Adjuster & Coverage Rules · AIOutput"
Cohesion: 0.15
Nodes (35): initial_review(), insights(), _label(), photos(), BaseModel, get, post, Session (+27 more)

### Community 12 - "Dashboard.tsx"
Cohesion: 0.08
Nodes (31): ClaimsList, Dashboard, AttentionChips(), ClaimTable(), LOSS_ICONS, STAGE_LABEL, STAGE_ORDER, StageMini() (+23 more)

### Community 13 - "estimate.py"
Cohesion: 0.12
Nodes (33): fmt(), Decimal, q(), RS-DEMO-1 money rule: Decimal only, two places, rounded half up. The rounding…, Display text for notes and reports, e.g. $172,052.00 or -$1,500.00. Never…, usd(), Unit-price reference for estimate rate checks (PRD 5.7 EST-04, AC-040). DEMO…, reference_for() (+25 more)

### Community 14 - "report.py"
Cohesion: 0.16
Nodes (30): estimate_totals(), _estimate_v1_lines(), _estimate_v2_lines(), _inv(), InvLine, invoice_total(), leakage(), Line (+22 more)

### Community 15 - "Reports.tsx"
Cohesion: 0.10
Nodes (32): Reports, BarList(), CountUp(), Donut(), join(), played, prefersReducedMotion(), Ring() (+24 more)

### Community 16 - "Review Actions & Documents UI"
Cohesion: 0.11
Nodes (33): COMPARE_LABEL, CompareTable(), DISP_LABEL, DispMode, FieldTable(), LEAKAGE, OUTCOME, RowsTable() (+25 more)

### Community 17 - "PRD: Estimate & Invoice Validation"
Cohesion: 0.09
Nodes (36): AC-060: Financial Amounts Reproducible From Stored Inputs and Rule Versions, AC-061: Exceptions Can Be Assigned, Dispositioned, Waived and Audited, AI Capability: Exception Detection, Business Rule Catalogue (Configurable Rule Groups), Calculation Traceability (Reproducible Settlement Amounts), Duplicate Detection (Flag With Evidence, Never Silently Delete), Data Entity: Estimate / Estimate Line, Data Entity: Exception (+28 more)

### Community 18 - "PRD: Settlement, Approval & Closure"
Cohesion: 0.10
Nodes (36): AC-062: Settlement Approval Follows Authority and Segregation-of-Duties Controls, Configurable Approval Authority Limits and Delegation, Append-Only Audit Trail, Claim Status: Closed, Open Decision: Approval Authority Bands, Delegation and Segregation, Data Entity: Approval, Data Entity: Settlement Recommendation, Success Measure: Settlement Quality (+28 more)

### Community 19 - "sheets.py"
Cohesion: 0.13
Nodes (31): clip(), amount(), _cell(), _cents(), _column(), detect_sov(), find_sov(), _is_sov() (+23 more)

### Community 20 - "pipeline.py"
Cohesion: 0.17
Nodes (32): Job, enqueue(), handler(), pick(), priority_for(), In-process job queue on the `jobs` table. Two lanes: cpu (ingest/OCR, rules)…, `jobs` are queued and sorted by (priority, id). The most urgent runs first,…, classify_job() (+24 more)

### Community 21 - "fit_probe.py"
Cohesion: 0.10
Nodes (27): _arg(), load(), main(), Path, Compare a claim processed by the main app (old pipeline) with its replay in…, _ro(), _secs(), call() (+19 more)

### Community 22 - "Evidence & Initial Review UI"
Cohesion: 0.12
Nodes (28): boxStyle(), Ctx, docOf(), EvidenceDrawer(), EvidenceProvider(), EvidenceReq, SourceButton(), uniq() (+20 more)

### Community 23 - "Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)"
Cohesion: 0.08
Nodes (33): AC-055: Create a Claim and Locate It by Claim ID, AC-056: Documents Uploaded, Validated, Classified and Linked to the Correct Claim, AC-057: Extracted Data Editable While Machine Output and Evidence Are Retained, AC-059: Coverage, Estimate, Invoice and Financial Findings Are Evidence-Linked and Reviewable, AC-064: Final Claim Pack Holds Documents, Calculations, Exceptions, Approvals and Payment History, AI Capability: Entity Resolution, AI Capability: Estimate/Invoice Comparison, AI Governance (+25 more)

### Community 24 - "Property Claim Review & Settlement Application"
Cohesion: 0.08
Nodes (32): AI Capability: Document Classification, AI Capability: Image Analysis, AI Capability: OCR and Extraction, Cause of Loss, Final Claim Pack, Open Decision: Approved Pricing Source and Regions, Data Entity: Extraction Result, AI Guardrail: Mandatory Review for Low Confidence, Conflicts, Ambiguity and High Impact (+24 more)

### Community 25 - "Estimate & Financials Screens"
Cohesion: 0.07
Nodes (28): AdjustmentT, AmountsByStatusT, BenchmarkT, CalcInputsT, CalcResultT, CalculationT, CategoryAmountsT, ChecklistItemT (+20 more)

### Community 26 - "PRD: Intake & Non-Functional"
Cohesion: 0.10
Nodes (29): API Design Principles, Asynchronous Jobs and Webhooks, Correlation IDs and Trace Context, Open Decision: Intake Channels in Release 1, Desktop-First Responsive Enterprise Web Application, Data Entity: Audit Event, Data Entity: Document, Idempotency Keys (Claim Creation, Document Upload, Payment Initiation) (+21 more)

### Community 27 - "PRD: Review Screens & Data Model"
Cohesion: 0.13
Nodes (28): Claim Data Model and Traceability, Date of Loss, Policy Deductible, Data Entity: Adjuster Report, Data Entity: Claim (Canonical Claim Record), Data Entity: Coverage Assessment, Data Entity: Damage Item, Data Entity: FNOL Record (First Notice of Loss) (+20 more)

### Community 28 - "DocContent"
Cohesion: 0.18
Nodes (23): main(), Long-file eval (--set long): are the documents inside long files found, and…, _sets(), _sub(), main(), Extraction / classification eval against the synthetic ground truth (PRD 2.3…, _plan_split(), Find the documents inside a long file (model calls run here, outside any open… (+15 more)

### Community 29 - "PRD: Workflow & Status Model"
Cohesion: 0.10
Nodes (27): AC-058: Parallel Stage Processing With Configured Dependencies, Authorised Override or Waiver With Recorded Reason, Assignment-Based Claim-Level Access Scopes, Claim-Level Status Model, Claim Status: Payment Processing, Claim Status: Pending Approval, Claim Status: Settled, End-to-End Claim Workflow (Nine Steps) (+19 more)

### Community 30 - "reports.py"
Cohesion: 0.15
Nodes (25): AuditEvent, _ai(), audit_csv(), _dec(), _evals(), _event_view(), _exceptions(), _files() (+17 more)

### Community 31 - "Photo Analysis"
Cohesion: 0.12
Nodes (18): App settings, loaded from backend/.env (no extra dependency)., Settings, main(), Photo bake-off: run damage analysis on a folder of photos, save box overlays +…, draw_boxes(), main(), Path, Vision CLI for fast prompt/model iteration. python -m app.vision.cli <file>… (+10 more)

### Community 32 - "Adjuster & Coverage Rules"
Cohesion: 0.17
Nodes (25): build(), _cats(), compare_cause(), compare_circumstances(), compare_location(), compare_scope(), _gradual_only(), is_pre_existing() (+17 more)

### Community 33 - "Document Loading & OCR"
Cohesion: 0.14
Nodes (22): group_rows(), _image_ocr(), Line, load(), load_image(), load_pdf(), _ocr_engine(), ocr_fix() (+14 more)

### Community 34 - "db.py"
Cohesion: 0.11
Nodes (18): _add_missing_columns(), Base, get_db(), init_db(), _json_default(), new_id(), _pragma(), Last line of defence for JSON columns: numpy values from OpenCV checks,… (+10 more)

### Community 35 - "intake.py"
Cohesion: 0.13
Nodes (22): dedupe_pool(), file_attachments(), looks_like_email(), Path, Session, User, Files into a claim: what a file is (sniff), how it becomes a Document…, A new Document for the file (a repeat of an identical file is kept and marked),… (+14 more)

### Community 36 - "Documents API"
Cohesion: 0.21
Nodes (23): correct_type(), doc_view(), _file(), get_doc(), _latest_cls(), list_docs(), original(), page_image() (+15 more)

### Community 37 - "estimate.py · services/settlement.py"
Cohesion: 0.17
Nodes (23): adjustments(), approvers(), authority_rule(), candidates(), chain_for(), compute(), exceptions(), fingerprint() (+15 more)

### Community 38 - "reports.py · test_build2.py"
Cohesion: 0.15
Nodes (15): _doc(), _field(), Build #2: FNOL vs adjuster comparison, coverage proposals and reviewer…, One photo can carry several review signals, so each finding's title names its…, _row(), test_adjuster_and_coverage_screens_and_decisions(), test_every_photo_review_signal_has_its_own_title(), build_claim() (+7 more)

### Community 39 - "report.py · report.py"
Cohesion: 0.16
Nodes (22): Decision, build_pack(), build_report(), cell(), _dump(), _h(), money(), Path (+14 more)

### Community 40 - "PRD: Integrations & Roadmap"
Cohesion: 0.11
Nodes (23): AC-063: Payment and Closure Statuses Based on Confirmed Evidence, Open Decision: Required Document Formats, Open Decision: Payment Initiation vs External Payment Recording, Open Decision: Retention and Compliance Obligations, Open Decision: Service Levels (SLAs), Open Decision: System of Record, Data Entity: Financial Transaction, Claims Management System Integration (+15 more)

### Community 41 - "Stage Views & Decisions API"
Cohesion: 0.22
Nodes (21): accept_proposals(), AcceptIn, adjuster_review(), coverage_review(), decision_view(), DecisionIn, decisions_for(), _fields() (+13 more)

### Community 42 - "mail.py"
Cohesion: 0.15
Nodes (16): _addr(), Attachment, _content(), html_to_text(), _leaves(), parse(), Parsed, Outlook / RFC 822 emails (.eml): headers, body text, attachments, and a reading… (+8 more)

### Community 43 - "Document"
Cohesion: 0.18
Nodes (17): Document, A page range of its parent's file: no bytes or pages of its own., children(), The file becomes a packet; each part a child document that is classified,…, _split(), create_children(), duplicate_of(), _jac() (+9 more)

### Community 44 - "now()"
Cohesion: 0.16
Nodes (15): finding_id(), FindingSink, Session, Deterministic rule catalogue (ruleset RS-DEMO-1). Rules turn facts into…, Stable id of the finding a rule raises for (claim, code, key); screens use it…, run_all(), completeness(), _days() (+7 more)

### Community 45 - "route.py"
Cohesion: 0.16
Nodes (19): _budget(), _chars(), clause_pages(), field_pages(), _hits(), home_pages(), is_table_page(), label_pages() (+11 more)

### Community 46 - "Claim Intake UI"
Cohesion: 0.13
Nodes (17): Intake, ACCEPT, Dropzone(), ActionBar(), Tabs(), cleanAmount(), EMPTY, Form (+9 more)

### Community 47 - "TypeScript Config"
Cohesion: 0.10
Nodes (19): compilerOptions, isolatedModules, jsx, lib, module, moduleResolution, noEmit, resolveJsonModule (+11 more)

### Community 48 - "PRD: Monetary Calculations"
Cohesion: 0.14
Nodes (20): Actual Cash Value (ACV), Claim Exposure (Current Exposure), Decimal Arithmetic for Financial Values (No Binary Floating-Point), Open Decision: Geography, Currency, Language and Date Conventions, Open Decision: Settlement Methodology and Calculation Order, Depreciation (Recoverable and Non-Recoverable), Deterministic Calculation Service for Money Arithmetic, Financial Adjustments (+12 more)

### Community 49 - "test_intake.py"
Cohesion: 0.19
Nodes (16): Readers for files that are not PDFs or images: emails (.eml), spreadsheets…, client(), drain(), fake_chat_json(), make_docx(), make_eml(), png(), fixture (+8 more)

### Community 50 - "Writer"
Cohesion: 0.22
Nodes (9): clean(), font(), Reading copies: emails, sheets and Word files rendered to a plain PDF with a…, Running text, wrapped at word boundaries to the measured page width., (font file, or None for base-14 Helvetica; the Font used to measure text)., Lines onto pages, with a running header and a page footer., Characters of `text` that fit in `room` points, cut at a column bar or a space…, Writer (+1 more)

### Community 51 - "Adjuster & Coverage Screens"
Cohesion: 0.14
Nodes (13): sevColor(), GROUPS, OPTIONS, PhotoEvidence(), ReportSummary(), ReserveCard(), Severity(), show() (+5 more)

### Community 52 - "Coverage.tsx"
Cohesion: 0.12
Nodes (16): ClauseCard(), clauseTitle(), OPTIONS, POLICY, PolicySummary(), RELEVANCE, SETTLED, SHORT_CATEGORY (+8 more)

### Community 53 - "word.py"
Cohesion: 0.19
Nodes (14): _automation_words(), blocks(), _end(), has_macros(), _pdf_ok(), plain_pdf(), Path, Word files (.docx): the reading copy is made by Microsoft Word when it is… (+6 more)

### Community 54 - "Adjuster & Coverage Rules · coverage.py"
Cohesion: 0.20
Nodes (13): First sentence, cut at a word boundary., short(), build(), category_of(), cause_profile(), clause_groups(), clause_type(), money() (+5 more)

### Community 55 - "Page"
Cohesion: 0.23
Nodes (14): Page, Page images are read lazily: a 600-page document's text work never touches its…, doc_ids(), _family(), _markers(), _norm_head(), profile(), profile_page() (+6 more)

### Community 56 - "docs.py"
Cohesion: 0.20
Nodes (14): Page, file_doc(), is_active(), ordered(), page_of(), pages_of(), Session, Documents and their pages, including child documents. A long file can be split… (+6 more)

### Community 57 - "Core Models, DB & Auth"
Cohesion: 0.16
Nodes (14): demo_users(), Login, logout(), me(), BaseModel, get, post, Request (+6 more)

### Community 58 - "Deterministic Table Parsing"
Cohesion: 0.22
Nodes (13): arith_ok(), _d(), grounded_rows(), parse(), parse_cells(), Deterministic table rows from a document's own text lines (estimate and invoice…, One table row, or None. Layout: code | description | qty | unit | price | total…, A wrapped cell sits directly under the line above (within ~1.3 line heights),… (+5 more)

### Community 59 - "Seed Data & API Tests · test_api_contract.py"
Cohesion: 0.19
Nodes (11): client(), _jpeg(), login(), fixture, Contract tests for the endpoints the React screens read: response shapes match…, Regression: numpy booleans in the photo quality check made every photo ingest…, Real qwen3.5:4b output on the flooded storage-room photo: four damage types on…, test_claim_screens_contract() (+3 more)

### Community 60 - "PRD: Overview, Risks & Sample"
Cohesion: 0.20
Nodes (14): Bluepond.ai, Internally Consistent End-to-End Sample Claim Before UAT, David Carter (Sample Adjuster), Property Claim Review & Settlement PRD v1.0, Prototype Issue: Estimate Line Items Do Not Sum to the Displayed RCV, Prototype Issue: Leakage Category Exclusivity and Amount Basis, Prototype Issue: Sample UI Dates Must Not Be Used as Real Dates, Nine-Screen Reference UI Board (Figure A1) (+6 more)

### Community 61 - "Adjuster & Coverage Screens · decisions.tsx"
Cohesion: 0.17
Nodes (12): DecisionControl(), DecisionOption, OUTCOME, OutcomeIcon(), outcomeTone(), StageTitle(), TONE_ON, VarianceGauge() (+4 more)

### Community 62 - "Coverage.tsx · btnClass()"
Cohesion: 0.23
Nodes (12): useCanStage(), btnClass(), SectionHeader(), Stat(), Adjuster(), useClaim(), Coverage(), ValidationPreview() (+4 more)

### Community 63 - "Image Authenticity Checks"
Cohesion: 0.24
Nodes (8): _gps(), hamming(), _km(), metadata(), date, Photo metadata and quality signals (no model). Authenticity signals are review…, signals(), datetime

### Community 64 - "Core Models, DB & Auth · services/auth.py"
Cohesion: 0.22
Nodes (7): check_password(), current_user(), hash_password(), Request, Session, Demo auth: PBKDF2 passwords, JWT in an httpOnly cookie (so page images load…, require()

### Community 65 - "now() · Runner"
Cohesion: 0.22
Nodes (4): Session, What the GPU must hold for this job: the model and whether its calls carry…, Runner, setup_of()

### Community 66 - "api/settlement.py · financial.py"
Cohesion: 0.40
Nodes (9): best_match(), build(), fval(), invoices(), payment_evidence(), Session, Invoices & financial validation (PRD 5.8, FIN-01..08, AC-042..047). Invoice…, Payment records read from correspondence (e.g. a payment advice); each is… (+1 more)

### Community 67 - "generate_long.py"
Cohesion: 0.42
Nodes (9): build(), email_page(), main(), _page(), photo_pages(), policy_forms(), Long synthetic files for the splitting eval (seed/out/LONG), and the documents…, _wrap() (+1 more)

### Community 68 - "report.py · demo_snapshot.py"
Cohesion: 0.39
Nodes (8): active_jobs(), copy(), main(), Keep a copy of the processed demo database and put it back after a rehearsal.…, SQLite online backup: a consistent copy that includes pages still in the WAL…, server_up(), summary(), Path

### Community 69 - "App.tsx · App.tsx"
Cohesion: 0.22
Nodes (6): Adjuster, Coverage, Documents, DocumentView, InitialReview, Photos

### Community 70 - "Seed Data & API Tests · test_api_contract.py · test_pipeline.py"
Cohesion: 0.36
Nodes (7): client(), drain(), fake_chat_json(), login(), fixture, End-to-end API + pipeline test with a fake model (no GPU): upload -> ingest ->…, test_flow()

### Community 71 - "sov_outputs()"
Cohesion: 0.29
Nodes (7): _parts_sum(), Decimal, Sheet row -> [(page, Line)] of its reading-copy row (a row too wide for the…, Classification, totals and one location row per SOV row, each citing its…, _refs(), _row_lines(), sov_outputs()

### Community 72 - "Core Models, DB & Auth · config.py"
Cohesion: 0.48
Nodes (6): calibrate(), image(), interpret(), iou(), main(), Bounding-box convention calibration. Draws shapes at known positions, asks the…

### Community 73 - "models.py"
Cohesion: 0.40
Nodes (3): Money, Decimal stored as exact text (SQLite has no decimal type). Never float., TypeDecorator

### Community 74 - "Brand Logo"
Cohesion: 0.60
Nodes (4): BRAND, join(), Logo(), PondMark()

### Community 75 - "Sandbox Demo Prep"
Cohesion: 0.50
Nodes (3): ok(), Response, Sandbox only: make the reviewer decisions that come before settlement on the…

### Community 77 - "Core Models, DB & Auth · spa()"
Cohesion: 0.67
Nodes (3): api_route, Request, spa()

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
- **148 isolated node(s):** `ReconFilter`, `Tab`, `Decision`, `PayStatus`, `TabKey` (+143 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **19 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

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
- **Why does `Document` connect `Document` to `Adjuster & Coverage Rules`, `Claim`, `db.py`, `intake.py`, `Documents API`, `generate_long.py`, `sov_outputs()`, `test_segment.py`, `Adjuster & Coverage Rules · AIOutput`, `now()`, `test_intake.py`, `sheets.py`, `pipeline.py`, `docs.py`?**
  _High betweenness centrality (0.021) - this node is a cross-community bridge._
- **Why does `Claim` connect `Claim` to `Adjuster & Coverage Rules`, `api/settlement.py`, `intake.py`, `api/settlement.py · financial.py`, `estimate.py · services/settlement.py`, `db.py`, `report.py · report.py`, `now()`, `estimate.py`, `pipeline.py`, `Adjuster & Coverage Rules · coverage.py`?**
  _High betweenness centrality (0.017) - this node is a cross-community bridge._
- **Why does `User` connect `Adjuster & Coverage Rules · AIOutput` to `Claim`, `api/settlement.py`, `intake.py`, `Documents API`, `estimate.py · services/settlement.py`, `db.py`, `report.py · report.py`, `Document`, `Core Models, DB & Auth`?**
  _High betweenness centrality (0.015) - this node is a cross-community bridge._