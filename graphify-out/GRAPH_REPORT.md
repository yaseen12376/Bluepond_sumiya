# Graph Report - infallible-nobel-411697  (2026-11-07)

## Corpus Check
- 130 files · ~147,098 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 2057 nodes · 5664 edges · 115 communities (87 shown, 28 thin omitted)
- Extraction: 90% EXTRACTED · 10% INFERRED · 0% AMBIGUOUS · INFERRED: 545 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Financials.tsx
- test_api_contract.py
- Reports.tsx
- reports.py
- api/settlement.py
- mail.py
- Financials.tsx · cx()
- Coverage.tsx
- ClaimLayout.tsx
- report.py · report.py
- Frontend Dependencies
- Document Loading & OCR
- Claim
- Extraction Grounding Checks
- extract.py
- Estimate & Financials Screens
- estimate.py
- PRD: Review Screens & Data Model
- Review Actions & Documents UI
- ui.tsx
- PRD: Integrations & Roadmap
- Job
- DocContent
- PRD: Estimate & Invoice Validation
- pipeline.py
- Adjuster & Coverage Rules
- PRD: Settlement, Approval & Closure
- PRD: Intake & Non-Functional
- Document
- Property Claim Review & Settlement Application
- db.py
- intake.py
- test_phase1.py
- fit_probe.py
- sheets.py
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)
- Documents API
- Photo Analysis
- estimate.py · services/settlement.py
- PRD: Monetary Calculations
- Claim Workspace & Overview UI
- PRD: Workflow & Status Model
- test_phase1.py · test_phase1.py
- test_segment.py
- test_segment.py · test_segment.py
- route.py
- test_intake.py
- TypeScript Config
- Adjuster & Coverage Rules · AIOutput
- report.py
- Core Models, DB & Auth
- generate_long.py
- ui.tsx · api.ts
- now()
- Page
- intake.tsx
- Adjuster & Coverage Rules · AIOutput · facts.py
- Deterministic Table Parsing
- Evidence & Initial Review UI
- report.py · demo_snapshot.py
- Adjuster & Coverage Rules · coverage.py
- App.tsx · App.tsx
- PRD: Overview, Risks & Sample
- Dashboard.tsx
- ui.tsx · Layout.tsx
- PRD: Settlement, Approval & Closure · Role-Based Access Control (RBAC)
- api/settlement.py · financial.py
- Claim Workspace & Overview UI · StageTracker.tsx
- sheets.py · Sov
- now() · initial.py
- Dashboard.tsx · ClaimsList.tsx
- intake.py · ingest()
- Seed Data & API Tests · test_api_contract.py · test_pipeline.py
- ui.tsx · Placeholder.tsx
- ui.tsx · Login.tsx
- Core Models, DB & Auth · config.py
- models.py
- Brand Logo
- Sandbox Demo Prep
- test_intake.py · intake/__init__.py
- Sandbox Photo Upload
- Estimate & Financials Screens · RowT
- api/settlement.py · Approval
- Documents API · patch
- Documents API · User
- Adjuster & Coverage Rules · AIOutput · User
- api/settlement.py · Claim
- Stage Views & Decisions API · BaseModel
- Stage Views & Decisions API · post
- Stage Views & Decisions API · User
- Core Models, DB & Auth · User
- Adjuster & Coverage Rules · AIOutput · User
- sov_outputs()
- intake.py · Path
- intake.py · User
- report.py · Claim
- api/settlement.py · Claim · Claim
- Seed Data & API Tests
- Demo Snapshot Script · Path
- Sandbox Demo Prep · Response
- test_intake.py · fixture
- api/settlement.py · Calculation
- api/settlement.py · Finding
- api/settlement.py · get
- api/settlement.py · Payment
- SPA Fallback Route
- api/settlement.py · User

## God Nodes (most connected - your core abstractions)
1. `cx()` - 88 edges
2. `User` - 58 edges
3. `Claim` - 57 edges
4. `DocContent` - 56 edges
5. `Document` - 54 edges
6. `money()` - 42 edges
7. `ts` - 40 edges
8. `Job` - 38 edges
9. `vars()` - 35 edges
10. `Finding` - 32 edges

## Surprising Connections (you probably didn't know these)
- `first_page()` --uses--> `Document`  [INFERRED]
  backend/app/services/docs.py → backend/app/models.py
- `doc_counts()` --uses--> `Document`  [INFERRED]
  backend/app/services/workflow.py → backend/app/models.py
- `approval_view()` --uses--> `Approval`  [INFERRED]
  backend/app/api/settlement.py → backend/app/models.py
- `candidates()` --uses--> `Approval`  [INFERRED]
  backend/app/services/settlement.py → backend/app/models.py
- `approvals_for()` --uses--> `Approval`  [INFERRED]
  backend/app/services/workflow.py → backend/app/models.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Decision Architecture: AI Proposes, Rules Validate, People Decide** — prd_principle_ai_proposes_rules_validate_people_decide, prd_ai_services, prd_business_rule_catalogue, prd_hitl_review [EXTRACTED 1.00]
- **Nine-Screen End-to-End Claim Workflow (Dashboard Through Settlement and Closure)** — prd_screen_claims_dashboard, prd_screen_claim_intake, prd_screen_claim_workspace, prd_screen_initial_claim_review, prd_screen_policy_coverage_review, prd_screen_adjuster_findings_review, prd_screen_estimate_analysis, prd_screen_invoices_financial_validation, prd_screen_settlement_approval_closure [EXTRACTED 1.00]
- **Settlement Calculation Components (RCV/ACV, Depreciation, Deductible, Prior Payments, Adjustments to Net Settlement)** — prd_rcv, prd_depreciation, prd_acv, prd_deductible, prd_prior_payments, prd_financial_adjustments, prd_net_settlement_consideration, prd_entity_settlement_recommendation [EXTRACTED 1.00]

## Communities (115 total, 28 thin omitted)

### Community 0 - "Financials.tsx"
Cohesion: 0.05
Nodes (62): FLAG, date(), money(), todayIso(), CauseTerm(), PolicySummary(), Proposal(), shown() (+54 more)

### Community 1 - "test_api_contract.py"
Cohesion: 0.05
Nodes (45): _gps(), hamming(), _km(), metadata(), date, Photo metadata and quality signals (no model). Authenticity signals are review…, signals(), estimate_totals() (+37 more)

### Community 2 - "Reports.tsx"
Cohesion: 0.06
Nodes (55): Overview, copyText(), FindingList(), DOC_STAGE, DOC_TYPES, OUTPUT_LABEL, PACKET, ts (+47 more)

### Community 3 - "reports.py"
Cohesion: 0.07
Nodes (54): AuditEvent, _ai(), audit_csv(), _dec(), _evals(), _event_view(), _exceptions(), _files() (+46 more)

### Community 4 - "api/settlement.py"
Cohesion: 0.13
Nodes (57): get_claim(), j(), JSON-safe conversion (Decimal as exact string)., approval_view(), ApprovalIn, calc_view(), calculate(), CloseIn (+49 more)

### Community 5 - "mail.py"
Cohesion: 0.07
Nodes (36): _addr(), Attachment, _content(), html_to_text(), _leaves(), parse(), Parsed, Outlook / RFC 822 emails (.eml): headers, body text, attachments, and a reading… (+28 more)

### Community 6 - "Financials.tsx · cx()"
Cohesion: 0.08
Nodes (48): Intake, StageMini(), ACCEPT, Dropzone(), Amt(), CategoryBreakdown(), FlagChip(), ReadMethod() (+40 more)

### Community 7 - "Coverage.tsx"
Cohesion: 0.05
Nodes (42): DecisionControl(), DecisionOption, OUTCOME, OutcomeIcon(), outcomeTone(), StageTitle(), TONE_ON, VarianceGauge() (+34 more)

### Community 8 - "ClaimLayout.tsx"
Cohesion: 0.09
Nodes (33): LOSS_ICONS, LossType(), STAGE_LABEL, STAGE_ORDER, ValidationList(), STAGE_PERM, useCanStage(), btnClass() (+25 more)

### Community 9 - "report.py · report.py"
Cohesion: 0.10
Nodes (40): close_claim(), SET-07 / AC-052/053: closure gate, final claim pack, then the claim is locked., _state_key(), Approval, Calculation, Correction, Decision, Payment (+32 more)

### Community 10 - "Frontend Dependencies"
Cohesion: 0.05
Nodes (41): @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, dependencies, @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, lucide-react (+33 more)

### Community 11 - "Document Loading & OCR"
Cohesion: 0.10
Nodes (36): main(), Photo bake-off: run damage analysis on a folder of photos, save box overlays +…, draw_boxes(), main(), Path, Vision CLI for fast prompt/model iteration. python -m app.vision.cli <file>…, group_rows(), image_for_model() (+28 more)

### Community 12 - "Claim"
Cohesion: 0.15
Nodes (36): activity(), audit_view(), c_locked(), claim_jobs(), ClaimIn, ClaimPatch, complete_stage(), create_claim() (+28 more)

### Community 13 - "Extraction Grounding Checks"
Cohesion: 0.11
Nodes (34): Line, canonical(), confidence(), dates_in(), fuzzy_contains(), id_match(), _id_tokens(), _idn() (+26 more)

### Community 14 - "extract.py"
Cohesion: 0.09
Nodes (36): Call, extraction_schema(), field_schema(), Document classes (PRD 6) and the fields/tables extracted from each. Field kinds…, One object per call: the requested fields (all of the type's fields when…, EXTRACT_SPARSE: only the fields a page group prints, as a list, so a group that…, sparse_schema(), _table_schema() (+28 more)

### Community 15 - "Estimate & Financials Screens"
Cohesion: 0.06
Nodes (37): AdjustmentT, AmountsByStatusT, BenchmarkT, CalcInputsT, CalcResultT, CalculationT, CategoryAmountsT, ChecklistItemT (+29 more)

### Community 16 - "estimate.py"
Cohesion: 0.12
Nodes (33): fmt(), Decimal, q(), RS-DEMO-1 money rule: Decimal only, two places, rounded half up. The rounding…, Display text for notes and reports, e.g. $172,052.00 or -$1,500.00. Never…, usd(), Unit-price reference for estimate rate checks (PRD 5.7 EST-04, AC-040). DEMO…, reference_for() (+25 more)

### Community 17 - "PRD: Review Screens & Data Model"
Cohesion: 0.11
Nodes (33): AI Capability: OCR and Extraction, Claim Data Model and Traceability, Date of Loss, Policy Deductible, Data Entity: Adjuster Report, Data Entity: Claim (Canonical Claim Record), Data Entity: Coverage Assessment, Data Entity: Damage Item (+25 more)

### Community 18 - "Review Actions & Documents UI"
Cohesion: 0.12
Nodes (30): COMPARE_LABEL, CompareTable(), DISP_LABEL, DispMode, FieldTable(), LEAKAGE, OriginChip(), OUTCOME (+22 more)

### Community 19 - "ui.tsx"
Cohesion: 0.11
Nodes (28): BarList(), CountUp(), Donut(), join(), played, prefersReducedMotion(), Ring(), Skeleton() (+20 more)

### Community 20 - "PRD: Integrations & Roadmap"
Cohesion: 0.09
Nodes (31): AC-063: Payment and Closure Statuses Based on Confirmed Evidence, Claim Status: Payment Processing, Claim Status: Settled, Open Decision: Required Document Formats, Open Decision: Payment Initiation vs External Payment Recording, Open Decision: Approved Pricing Source and Regions, Open Decision: Retention and Compliance Obligations, Open Decision: Service Levels (SLAs) (+23 more)

### Community 21 - "Job"
Cohesion: 0.11
Nodes (21): api_route, health(), lifespan(), get, Request, Queue a rule pass for every open claim the rules have already run on, so its…, recheck_open_claims(), spa() (+13 more)

### Community 22 - "DocContent"
Cohesion: 0.16
Nodes (26): main(), Long-file eval (--set long): are the documents inside long files found, and…, _score_fields(), _sets(), _sub(), main(), match_rows(), Extraction / classification eval against the synthetic ground truth (PRD 2.3… (+18 more)

### Community 23 - "PRD: Estimate & Invoice Validation"
Cohesion: 0.11
Nodes (30): AI Capability: Entity Resolution, AI Capability: Exception Detection, Business Rule Catalogue (Configurable Rule Groups), Duplicate Detection (Flag With Evidence, Never Silently Delete), Data Entity: Estimate / Estimate Line, Data Entity: Invoice / Invoice Line, Success Measure: Exception Usefulness, MVP 3 - Cost Review (+22 more)

### Community 24 - "pipeline.py"
Cohesion: 0.18
Nodes (28): AIOutput, PRD 6.1 AI output contract., handler(), classify_job(), _cls_output(), content_for(), crosscheck_job(), enqueue_classify() (+20 more)

### Community 25 - "Adjuster & Coverage Rules"
Cohesion: 0.15
Nodes (26): docs_of(), build(), _cats(), compare_cause(), compare_circumstances(), compare_location(), compare_scope(), _gradual_only() (+18 more)

### Community 26 - "PRD: Settlement, Approval & Closure"
Cohesion: 0.12
Nodes (29): AC-061: Exceptions Can Be Assigned, Dispositioned, Waived and Audited, AC-062: Settlement Approval Follows Authority and Segregation-of-Duties Controls, Configurable Approval Authority Limits and Delegation, Authorised Override or Waiver With Recorded Reason, Claim Status: Closed, Open Decision: Approval Authority Bands, Delegation and Segregation, Data Entity: Approval, Data Entity: Exception (+21 more)

### Community 27 - "PRD: Intake & Non-Functional"
Cohesion: 0.10
Nodes (29): API Design Principles, Asynchronous Jobs and Webhooks, Correlation IDs and Trace Context, Open Decision: Intake Channels in Release 1, Desktop-First Responsive Enterprise Web Application, Data Entity: Audit Event, Data Entity: Document, Idempotency Keys (Claim Creation, Document Upload, Payment Initiation) (+21 more)

### Community 28 - "Document"
Cohesion: 0.14
Nodes (25): Page, children(), file_doc(), first_page(), page_of(), pages_of(), Session, Documents and their pages, including child documents. A long file can be split… (+17 more)

### Community 29 - "Property Claim Review & Settlement Application"
Cohesion: 0.09
Nodes (27): AC-064: Final Claim Pack Holds Documents, Calculations, Exceptions, Approvals and Payment History, AI Capability: Document Classification, AI Capability: Image Analysis, Cause of Loss, Final Claim Pack, AI Guardrail: Mandatory Review for Low Confidence, Conflicts, Ambiguity and High Impact, AI Guardrail: Segmented Performance Evaluation and Drift Monitoring, Human-in-the-Loop (HITL) Review (+19 more)

### Community 30 - "db.py"
Cohesion: 0.12
Nodes (19): _add_missing_columns(), Base, init_db(), _json_default(), new_id(), _pragma(), Last line of defence for JSON columns: numpy values from OpenCV checks,…, create_all only makes new tables: add new nullable columns to existing SQLite… (+11 more)

### Community 31 - "intake.py"
Cohesion: 0.14
Nodes (25): _cell_refs(), dedupe_pool(), file_attachments(), looks_like_email(), _parts_sum(), Document, Session, Files into a claim: what a file is (sniff), how it becomes a Document… (+17 more)

### Community 32 - "test_phase1.py"
Cohesion: 0.10
Nodes (15): call_stats(), _nvidia_smi(), OllamaProvider, ProviderError, From /api/show, cached. Ollama answers 400 when `think` is sent to a model…, What is loaded and how much of it sits in VRAM. `degraded` means layers that…, Will `model` with forced layers fit? Free = card total minus what other apps…, 4 GB GPU: unload every other model so the requested one gets all of the VRAM. (+7 more)

### Community 33 - "fit_probe.py"
Cohesion: 0.12
Nodes (20): _arg(), load(), main(), Path, Compare a claim processed by the main app (old pipeline) with its replay in…, _ro(), _secs(), _arg() (+12 more)

### Community 34 - "sheets.py"
Cohesion: 0.16
Nodes (24): amount(), _cell(), _cents(), _column(), detect_sov(), _is_sov(), _map(), _match() (+16 more)

### Community 35 - "Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)"
Cohesion: 0.11
Nodes (25): AC-056: Documents Uploaded, Validated, Classified and Linked to the Correct Claim, AC-057: Extracted Data Editable While Machine Output and Evidence Are Retained, AC-059: Coverage, Estimate, Invoice and Financial Findings Are Evidence-Linked and Reviewable, AC-060: Financial Amounts Reproducible From Stored Inputs and Rule Versions, AI Governance, AI Capability: AI Insights Assistant, AI Output Contract, AI Capability: Policy Clause Retrieval (+17 more)

### Community 36 - "Documents API"
Cohesion: 0.18
Nodes (23): correct_type(), doc_view(), _file(), get_doc(), _latest_cls(), list_docs(), original(), page_image() (+15 more)

### Community 37 - "Photo Analysis"
Cohesion: 0.12
Nodes (17): App settings, loaded from backend/.env (no extra dependency)., Settings, _partial_array(), Local model provider (Ollama). One GPU lane: calls are serialised process-wide…, Complete elements of a JSON array that may be cut off. Returns (elements,…, Keep every complete top-level field of a cut-off or broken JSON object. Returns…, salvage_json(), _ws() (+9 more)

### Community 38 - "estimate.py · services/settlement.py"
Cohesion: 0.17
Nodes (23): adjustments(), approvers(), authority_rule(), candidates(), chain_for(), compute(), exceptions(), fingerprint() (+15 more)

### Community 39 - "PRD: Monetary Calculations"
Cohesion: 0.12
Nodes (24): Actual Cash Value (ACV), AI Capability: Estimate/Invoice Comparison, Claim Exposure (Current Exposure), Decimal Arithmetic for Financial Values (No Binary Floating-Point), Open Decision: Geography, Currency, Language and Date Conventions, Open Decision: Settlement Methodology and Calculation Order, Depreciation (Recoverable and Non-Recoverable), Deterministic Calculation Service for Money Arithmetic (+16 more)

### Community 40 - "Claim Workspace & Overview UI"
Cohesion: 0.14
Nodes (21): foldRulePasses(), isActive(), JOB_LABEL, JobsBanner(), JobsList(), progressOf(), useJobs(), exifTime() (+13 more)

### Community 41 - "PRD: Workflow & Status Model"
Cohesion: 0.12
Nodes (23): AC-055: Create a Claim and Locate It by Claim ID, AC-058: Parallel Stage Processing With Configured Dependencies, Claim ID (Shared Claim Identifier), Assignment-Based Claim-Level Access Scopes, Claim-Level Status Model, Claim Status: Pending Approval, End-to-End Claim Workflow (Nine Steps), AI Guardrail: No Invented Facts (Explicit Not Found / Needs Review States) (+15 more)

### Community 42 - "test_phase1.py · test_phase1.py"
Cohesion: 0.19
Nodes (19): _layers(), GPU_LAYERS="qwen3.5:4b=33:3900/32:2800,qwen3:4b-instruct-2507-q4_K_M=37:3250"…, doc(), _estimate(), _fake_cls(), _filler(), page(), _policy() (+11 more)

### Community 43 - "test_segment.py"
Cohesion: 0.16
Nodes (18): PageProfile, boundaries(), _family_label(), join(), label(), _new_id(), _opens(), Part (+10 more)

### Community 44 - "test_segment.py · test_segment.py"
Cohesion: 0.17
Nodes (20): body(), client(), drain(), fake_chat_json(), packet_pdf(), page(), _pp(), fixture (+12 more)

### Community 45 - "route.py"
Cohesion: 0.16
Nodes (19): _budget(), _chars(), clause_pages(), field_pages(), _hits(), home_pages(), is_table_page(), label_pages() (+11 more)

### Community 46 - "test_intake.py"
Cohesion: 0.19
Nodes (17): client(), drain(), fake_chat_json(), make_docx(), make_eml(), png(), Intake of emails (.eml), spreadsheets (.xlsx, .csv) and Word files (.docx):…, sov_csv() (+9 more)

### Community 47 - "TypeScript Config"
Cohesion: 0.10
Nodes (19): compilerOptions, isolatedModules, jsx, lib, module, moduleResolution, noEmit, resolveJsonModule (+11 more)

### Community 48 - "Adjuster & Coverage Rules · AIOutput"
Cohesion: 0.19
Nodes (18): initial_review(), insights(), _label(), photos(), BaseModel, get, post, Session (+10 more)

### Community 49 - "report.py"
Cohesion: 0.37
Nodes (18): adjuster(), build(), estimate(), fnol(), ground_truth(), invoice(), kv_table(), long_date() (+10 more)

### Community 50 - "Core Models, DB & Auth"
Cohesion: 0.18
Nodes (15): demo_users(), Login, logout(), me(), BaseModel, get, post, Request (+7 more)

### Community 51 - "generate_long.py"
Cohesion: 0.21
Nodes (13): Document, A page range of its parent's file: no bytes or pages of its own., is_active(), Takes part in the claim: not a duplicate, failed or retired document, and not a…, build(), email_page(), main(), _page() (+5 more)

### Community 52 - "ui.tsx · api.ts"
Cohesion: 0.17
Nodes (10): api, ApiError, AuthProvider(), AuthState, Ctx, fetchMe(), CommandPalette(), Item (+2 more)

### Community 53 - "now()"
Cohesion: 0.18
Nodes (12): _amount(), by_status(), Decimal, AC-046: potential (open), evidence requested, confirmed and dismissed amounts…, Finding, Rule- or AI-generated exception candidate; a person dispositions it., finding_id(), FindingSink (+4 more)

### Community 54 - "Page"
Cohesion: 0.23
Nodes (14): Page, Page images are read lazily: a 600-page document's text work never touches its…, doc_ids(), _family(), _markers(), _norm_head(), profile(), profile_page() (+6 more)

### Community 55 - "intake.tsx"
Cohesion: 0.16
Nodes (14): compactUsd, EmailCard(), INACTIVE, PARTS, short(), SovCard(), SovLinks(), Tone (+6 more)

### Community 56 - "Adjuster & Coverage Rules · AIOutput · facts.py"
Cohesion: 0.26
Nodes (14): corrections_for(), doc_fields(), fields(), output_view(), AIOutput, Document, Session, Read model: effective claim facts = machine value unless a human correction… (+6 more)

### Community 57 - "Deterministic Table Parsing"
Cohesion: 0.22
Nodes (14): to_decimal(), arith_ok(), _d(), grounded_rows(), parse(), parse_cells(), Deterministic table rows from a document's own text lines (estimate and invoice…, One table row, or None. Layout: code | description | qty | unit | price | total… (+6 more)

### Community 58 - "Evidence & Initial Review UI"
Cohesion: 0.21
Nodes (14): boxStyle(), cellLabel(), Ctx, docOf(), EvidenceDrawer(), EvidenceProvider(), EvidenceReq, SourceButton() (+6 more)

### Community 59 - "report.py · demo_snapshot.py"
Cohesion: 0.21
Nodes (13): (copy path, its storage path, facts for doc.meta, objects for the next step)…, A file intake cannot read; the message says what it is and what to do instead., reading_copy(), Unsupported, active_jobs(), copy(), main(), Keep a copy of the processed demo database and put it back after a rehearsal.… (+5 more)

### Community 60 - "Adjuster & Coverage Rules · coverage.py"
Cohesion: 0.24
Nodes (13): First sentence, cut at a word boundary., short(), build(), category_of(), cause_profile(), clause_groups(), clause_type(), money() (+5 more)

### Community 61 - "App.tsx · App.tsx"
Cohesion: 0.14
Nodes (11): Adjuster, ClaimLayout, Coverage, Documents, DocumentView, Estimate, Financials, InitialReview (+3 more)

### Community 62 - "PRD: Overview, Risks & Sample"
Cohesion: 0.20
Nodes (14): Bluepond.ai, Internally Consistent End-to-End Sample Claim Before UAT, David Carter (Sample Adjuster), Property Claim Review & Settlement PRD v1.0, Prototype Issue: Estimate Line Items Do Not Sum to the Displayed RCV, Prototype Issue: Leakage Category Exclusivity and Amount Basis, Prototype Issue: Sample UI Dates Must Not Be Used as Real Dates, Nine-Screen Reference UI Board (Figure A1) (+6 more)

### Community 63 - "Dashboard.tsx"
Cohesion: 0.18
Nodes (11): Dashboard, AttentionChips(), Seg, Kpi(), KpiTone, Attention(), CLOSED, isOpen() (+3 more)

### Community 64 - "ui.tsx · Layout.tsx"
Cohesion: 0.27
Nodes (12): useAuth(), useUser(), Layout(), NAV, Sidebar(), title(), useActiveRect(), isTyping() (+4 more)

### Community 65 - "PRD: Settlement, Approval & Closure · Role-Based Access Control (RBAC)"
Cohesion: 0.23
Nodes (13): Append-Only Audit Trail, Role-Based Access Control (RBAC), Report: Audit/Export, SET-03: Decision Capture, WRK-06: Activity Timeline, Risk: Sensitive Claim Data Exposure, Auditor / Read-only Reviewer, Claims Handler (+5 more)

### Community 66 - "api/settlement.py · financial.py"
Cohesion: 0.42
Nodes (10): Claim, best_match(), build(), fval(), invoices(), payment_evidence(), Session, Invoices & financial validation (PRD 5.8, FIN-01..08, AC-042..047). Invoice… (+2 more)

### Community 67 - "Claim Workspace & Overview UI · StageTracker.tsx"
Cohesion: 0.31
Nodes (10): circle(), DONE, isWaiting(), SHORT, StageTracker(), stageWord(), statusColor(), ClaimCard (+2 more)

### Community 68 - "sheets.py · Sov"
Cohesion: 0.24
Nodes (7): col_letter(), find_sov(), The cells read on one sheet row in A1 notation, e.g. SOV!A5:K5 (the name quoted…, A 0-based column index as its letters: 0 -> A, 25 -> Z, 26 -> AA., The SOV of a workbook: the sheet with the most location rows (visible sheets…, Sov, test_sov_detected_by_rules()

### Community 69 - "now() · initial.py"
Cohesion: 0.36
Nodes (9): completeness(), _days(), duplicate_candidates(), date, Session, Initial claim review rules (PRD 5.4): FNOL validations, document completeness,…, _refs(), run() (+1 more)

### Community 70 - "Dashboard.tsx · ClaimsList.tsx"
Cohesion: 0.20
Nodes (9): ClaimsList, ClaimTable(), STATUS_TONE, TONE_HEX, ClaimsList(), PRIORITY, SORTS, STATUS_ORDER (+1 more)

### Community 71 - "intake.py · ingest()"
Cohesion: 0.36
Nodes (7): ingest(), _thumb(), abs_path(), derived_path(), Path, Originals are immutable and content-addressed (sha256); derived page images…, save_original()

### Community 72 - "Seed Data & API Tests · test_api_contract.py · test_pipeline.py"
Cohesion: 0.36
Nodes (7): client(), drain(), fake_chat_json(), login(), fixture, End-to-end API + pipeline test with a fake model (no GPU): upload -> ingest ->…, test_flow()

### Community 73 - "ui.tsx · Placeholder.tsx"
Cohesion: 0.25
Nodes (6): Placeholder, Card(), KV(), PageHeader(), Admin(), HealthT

### Community 74 - "ui.tsx · Login.tsx"
Cohesion: 0.32
Nodes (6): Field(), AVATAR_TONES, initials(), Login(), safeNext(), DemoUser

### Community 75 - "Core Models, DB & Auth · config.py"
Cohesion: 0.48
Nodes (6): calibrate(), image(), interpret(), iou(), main(), Bounding-box convention calibration. Draws shapes at known positions, asks the…

### Community 76 - "models.py"
Cohesion: 0.40
Nodes (3): Money, Decimal stored as exact text (SQLite has no decimal type). Never float., TypeDecorator

### Community 77 - "Brand Logo"
Cohesion: 0.60
Nodes (4): BRAND, join(), Logo(), PondMark()

### Community 78 - "Sandbox Demo Prep"
Cohesion: 0.50
Nodes (3): ok(), Sandbox only: make the reviewer decisions that come before settlement on the…, Response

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
- **156 isolated node(s):** `ReconFilter`, `Tab`, `Decision`, `PayStatus`, `Sec` (+151 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **28 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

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
- **Why does `Document` connect `generate_long.py` to `now() · initial.py`, `intake.py · ingest()`, `report.py · report.py`, `Claim`, `test_segment.py · test_segment.py`, `Core Models, DB & Auth`, `pipeline.py`, `Adjuster & Coverage Rules`, `Document`, `db.py`?**
  _High betweenness centrality (0.015) - this node is a cross-community bridge._
- **Why does `Claim` connect `api/settlement.py · financial.py` to `api/settlement.py`, `now() · initial.py`, `estimate.py · services/settlement.py`, `intake.py · ingest()`, `report.py · report.py`, `Claim`, `estimate.py`, `Core Models, DB & Auth`, `Job`, `pipeline.py`, `Adjuster & Coverage Rules`, `Adjuster & Coverage Rules · coverage.py`, `db.py`?**
  _High betweenness centrality (0.015) - this node is a cross-community bridge._
- **Are the 46 inferred relationships involving `User` (e.g. with `demo_users()` and `me()`) actually correct?**
  _`User` has 46 INFERRED edges - model-reasoned connections that need verification._