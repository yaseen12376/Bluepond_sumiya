# Graph Report - evidence-c  (2026-11-19)

## Corpus Check
- 168 files · ~207,817 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 2902 nodes · 7056 edges · 164 communities (124 shown, 40 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 403 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- app/gpu_lock.py
- Dashboard.tsx
- Review Actions & Documents UI
- PRD: Settlement, Approval & Closure
- api/settlement.py
- ui.tsx
- Claim Workspace & Overview UI
- Financials.tsx
- ClaimLayout.tsx
- Documents API
- test_segment.py
- services/evidence.py
- Core Models, DB & Auth
- Extraction Grounding Checks
- Estimate & Financials Screens
- PRD: Intake & Non-Functional
- Frontend Dependencies
- PRD: Workflow & Status Model
- settle()
- main.py
- ui.tsx · Reports.tsx
- Coverage.tsx · Coverage.tsx
- Deterministic Table Parsing
- test_segment.py · estimate.py
- Stage Views & Decisions API
- Reports.tsx
- photo.py
- estimate.py · stages.py
- Property Claim Review & Settlement Application
- Settlement Screen
- Vision Tasks & CLI
- estimate.py
- api/settlement.py · review.py
- vision/figures.py
- PRD: Integrations & Roadmap
- Adjuster & Coverage Rules · AIOutput
- Photo Analysis
- Adjuster & Coverage Rules
- Seed Data & API Tests · test_api_contract.py
- services/descriptions.py
- Claims API & Stage Sign-off
- generate_scanned_figures.py
- Adjuster & Coverage Screens
- intake.py
- runner_probe.py
- api.ts
- Image Authenticity Checks
- models.py
- test_descriptions.py
- now()
- backfill.py
- api/evidence.py
- config.py
- Coverage.tsx
- PRD: Security, RBAC & Audit
- pipeline.py
- llamacpp.py
- ui.tsx · test_gpu_lock.py
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)
- test_photo_v4.py
- Brand Logo
- PRD: Estimate & Invoice Validation
- test_evidence.py
- ui.tsx · Dashboard.tsx
- scan_figures.py
- Claim Workspace & Overview UI · claim_data.py
- Ollama Provider
- Document Loading & OCR
- intake.py · intake.py
- Coverage.tsx · Page
- ui.tsx · ClaimsList.tsx
- PRD: Monetary Calculations
- ui.tsx · hold()
- row_mentions()
- Evidence & Initial Review UI
- Reports.tsx · facts.py
- ui.tsx · Dashboard.tsx · autoclose_match()
- reports.py
- Core Models, DB & Auth · jobs.py
- sentence_mentions()
- Settlement API & Approvals · get
- Settlement API & Approvals
- PRD: Intake & Non-Functional · config.py
- ui.tsx · app/gpu_lock.py
- intake.py · register()
- Reports.tsx · coverage.py
- Sandbox Photo Upload
- main.py · main.py
- models.py · models.py
- pipeline.py · long.py
- scans.py
- api/settlement.py · workflow.py
- generate_scanned_figures.py · generate_figures.py
- Claim Intake UI
- Stage Views & Decisions API · BaseModel
- eval/descriptions.py
- eval/photo_claims.py
- ui.tsx · services/settlement.py
- rules/evidence.py
- ui.tsx · replay_claim.py
- Coverage.tsx · Coverage.tsx · _Db
- Adjuster & Coverage Rules · AIOutput · Line
- PRD: Intake & Non-Functional · demo_snapshot.py
- Evidence & Initial Review UI · segments.py
- Settlement Screen · schemas.py
- models.py · col_letter()
- page_mentions()
- question_text()
- intake.py · storage.py
- ui.tsx · main()
- sandbox_photos.py
- Approval
- Deterministic Table Parsing · _Resp
- models.py · clip()
- Seed Data & API Tests
- Seed Data & API Tests · User
- batch_evidence_gpu.sh
- Seed Data & API Tests · claim_data.py
- patch
- Core Models, DB & Auth · AIOutput
- api/__init__.py
- User · User
- Core Models, DB & Auth · User
- post
- api/settlement.py · Approval
- api/settlement.py · BaseModel
- api/settlement.py · get
- api/settlement.py · post
- User · User · User
- eval/__init__.py
- app/__init__.py
- Review Actions & Documents UI · User
- ui.tsx · RuntimeError
- User · User · User · User
- Evidence & Initial Review UI · User
- Seed Data & API Tests · claim_data.py · Claim
- providers/__init__.py
- Core Models, DB & Auth · Claim
- tasks/__init__.py
- Path
- tests/__init__.py
- Image Authenticity Checks · fixture
- vite.config.ts
- test_segment.py · parametrize
- PRD: Security, RBAC & Audit · VPage
- App Package
- Response
- test_segment.py · date
- Coverage.tsx · Coverage.tsx · fixture
- Core Models, DB & Auth · handler
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker) · Image
- Core Models, DB & Auth · Job
- Page
- Sandbox Demo Prep
- Request
- User · User · User

## God Nodes (most connected - your core abstractions)
1. `cx()` - 73 edges
2. `DocContent` - 56 edges
3. `money()` - 41 edges
4. `ts` - 40 edges
5. `Page` - 36 edges
6. `ensure()` - 29 edges
7. `User` - 26 edges
8. `Claim` - 26 edges
9. `load_pdf()` - 26 edges
10. `api` - 26 edges

## Surprising Connections (you probably didn't know these)
- `complete_stage()` --uses--> `AIOutput`  [INFERRED]
  backend/app/api/claims.py → backend/app/models.py
- `get_claim_detail()` --uses--> `AIOutput`  [INFERRED]
  backend/app/api/claims.py → backend/app/models.py
- `photo_observations()` --uses--> `AIOutput`  [INFERRED]
  backend/app/services/rules/adjuster.py → backend/app/models.py
- `activity()` --uses--> `AuditEvent`  [INFERRED]
  backend/app/api/claims.py → backend/app/models.py
- `audit_view()` --uses--> `AuditEvent`  [INFERRED]
  backend/app/api/claims.py → backend/app/models.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Decision Architecture: AI Proposes, Rules Validate, People Decide** — prd_principle_ai_proposes_rules_validate_people_decide, prd_ai_services, prd_business_rule_catalogue, prd_hitl_review [EXTRACTED 1.00]
- **Nine-Screen End-to-End Claim Workflow (Dashboard Through Settlement and Closure)** — prd_screen_claims_dashboard, prd_screen_claim_intake, prd_screen_claim_workspace, prd_screen_initial_claim_review, prd_screen_policy_coverage_review, prd_screen_adjuster_findings_review, prd_screen_estimate_analysis, prd_screen_invoices_financial_validation, prd_screen_settlement_approval_closure [EXTRACTED 1.00]
- **Settlement Calculation Components (RCV/ACV, Depreciation, Deductible, Prior Payments, Adjustments to Net Settlement)** — prd_rcv, prd_depreciation, prd_acv, prd_deductible, prd_prior_payments, prd_financial_adjustments, prd_net_settlement_consideration, prd_entity_settlement_recommendation [EXTRACTED 1.00]

## Communities (164 total, 40 thin omitted)

### Community 0 - "app/gpu_lock.py"
Cohesion: 0.05
Nodes (58): api, ApiError, Adjuster, ClaimLayout, ClaimsList, Coverage, Dashboard, Documents (+50 more)

### Community 1 - "Dashboard.tsx"
Cohesion: 0.05
Nodes (70): FLAG, FindingActions(), FindingList(), isOpenFinding(), date(), dateTime(), money(), todayIso() (+62 more)

### Community 2 - "Review Actions & Documents UI"
Cohesion: 0.07
Nodes (68): children(), file_doc(), first_page(), is_active(), ordered(), page_of(), pages_of(), Document (+60 more)

### Community 3 - "PRD: Settlement, Approval & Closure"
Cohesion: 0.04
Nodes (63): Changes(), changeText(), COLORS, Discrepancies(), Duplicates(), Estimate(), FlagCard(), flagId() (+55 more)

### Community 4 - "api/settlement.py"
Cohesion: 0.09
Nodes (62): Approval, AuditEvent, _amount(), approval_view(), ApprovalIn, by_status(), calc_view(), calculate() (+54 more)

### Community 5 - "ui.tsx"
Cohesion: 0.07
Nodes (53): InitialReview, Photos, Placeholder, Amt(), CategoryBreakdown(), FlagChip(), ReadMethod(), Signed() (+45 more)

### Community 6 - "Claim Workspace & Overview UI"
Cohesion: 0.05
Nodes (48): DecisionControl(), DecisionOption, OUTCOME, OutcomeIcon(), outcomeTone(), StageTitle(), TONE_ON, VarianceGauge() (+40 more)

### Community 7 - "Financials.tsx"
Cohesion: 0.06
Nodes (37): _gps(), hamming(), _km(), metadata(), date, Photo metadata and quality signals (no model). Authenticity signals are review…, signals(), estimate_totals() (+29 more)

### Community 8 - "ClaimLayout.tsx"
Cohesion: 0.06
Nodes (39): boxStyle(), cellLabel(), Ctx, docOf(), EvidenceDrawer(), EvidenceProvider(), EvidenceReq, SourceButton() (+31 more)

### Community 9 - "Documents API"
Cohesion: 0.06
Nodes (44): BUSY_STATES, CHIP, chipOf(), clock(), DOT, GpuChip(), GpuPanel(), HolderRow() (+36 more)

### Community 10 - "test_segment.py"
Cohesion: 0.08
Nodes (44): applicable(), coverage(), data(), _demo_for(), demo_list_for(), item_for(), line_unit(), months_apart() (+36 more)

### Community 11 - "services/evidence.py"
Cohesion: 0.09
Nodes (39): _claim_refs(), _crop_hash(), _expand(), _family(), Group, _holder(), Index, _observation() (+31 more)

### Community 12 - "Core Models, DB & Auth"
Cohesion: 0.13
Nodes (42): queue_evidence(), enqueue(), handler(), priority_for(), In-process job queue on the `jobs` table. Two lanes: cpu (ingest/OCR, rules)…, classify_job(), _cls_output(), content_for() (+34 more)

### Community 13 - "Extraction Grounding Checks"
Cohesion: 0.16
Nodes (40): activity(), audit_view(), c_locked(), claim_jobs(), ClaimIn, ClaimPatch, complete_stage(), create_claim() (+32 more)

### Community 14 - "Estimate & Financials Screens"
Cohesion: 0.05
Nodes (41): @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, dependencies, @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, lucide-react (+33 more)

### Community 15 - "PRD: Intake & Non-Functional"
Cohesion: 0.08
Nodes (25): calibrate(), image(), interpret(), iou(), main(), Bounding-box convention calibration. Draws shapes at known positions, asks the…, call_stats(), _nvidia_smi() (+17 more)

### Community 16 - "Frontend Dependencies"
Cohesion: 0.09
Nodes (31): compactUsd, copyText(), EmailCard(), INACTIVE, KindIcon(), PARTS, short(), SovCard() (+23 more)

### Community 17 - "PRD: Workflow & Status Model"
Cohesion: 0.10
Nodes (33): _ai(), audit_csv(), _dec(), _evals(), _event_view(), _exceptions(), _files(), _hours() (+25 more)

### Community 18 - "settle()"
Cohesion: 0.11
Nodes (30): Claim, claims_from_text(), _component(), _conditions(), _dist(), extent_bin(), _nearest(), _opposite_disagrees() (+22 more)

### Community 19 - "main.py"
Cohesion: 0.07
Nodes (37): AC-063: Payment and Closure Statuses Based on Confirmed Evidence, Claim Status: Payment Processing, Claim Status: Settled, Open Decision: Required Document Formats, Open Decision: Payment Initiation vs External Payment Recording, Open Decision: Approved Pricing Source and Regions, Open Decision: Retention and Compliance Obligations, Open Decision: Service Levels (SLAs) (+29 more)

### Community 20 - "ui.tsx · Reports.tsx"
Cohesion: 0.09
Nodes (32): BarList(), CountUp(), Donut(), isTyping(), join(), played, prefersReducedMotion(), Ring() (+24 more)

### Community 21 - "Coverage.tsx · Coverage.tsx"
Cohesion: 0.09
Nodes (27): gpu_status(), get, The guard's state plus the apps holding GPU memory (read from the performance…, health(), get, end_batch(), Let the current batch run without waiting (Ollama places the model itself,…, The GPU queue ran dry: an override lasts for one batch only. (+19 more)

### Community 22 - "Deterministic Table Parsing"
Cohesion: 0.10
Nodes (35): AC-056: Documents Uploaded, Validated, Classified and Linked to the Correct Claim, AC-059: Coverage, Estimate, Invoice and Financial Findings Are Evidence-Linked and Reviewable, AC-060: Financial Amounts Reproducible From Stored Inputs and Rule Versions, AC-061: Exceptions Can Be Assigned, Dispositioned, Waived and Audited, AC-062: Settlement Approval Follows Authority and Segregation-of-Duties Controls, AC-064: Final Claim Pack Holds Documents, Calculations, Exceptions, Approvals and Payment History, Configurable Approval Authority Limits and Delegation, Authorised Override or Waiver With Recorded Reason (+27 more)

### Community 23 - "test_segment.py · estimate.py"
Cohesion: 0.12
Nodes (33): version_view(), The comparison source named in a finding: each applicable record (issuer,…, source_text(), action(), acv_share(), build(), delta(), flags() (+25 more)

### Community 24 - "Stage Views & Decisions API"
Cohesion: 0.09
Nodes (25): _add_missing_columns(), Base, get_db(), init_db(), _json_default(), Money, new_id(), _pragma() (+17 more)

### Community 25 - "Reports.tsx"
Cohesion: 0.12
Nodes (28): Document, A page range of its parent's file: no bytes or pages of its own., docs_of(), build(), _cats(), compare_cause(), compare_circumstances(), compare_location() (+20 more)

### Community 26 - "photo.py"
Cohesion: 0.11
Nodes (32): photo_verify_schema(), One answer per question q1..qn, shaped by the question's kind…, analyze_photo(), box_format(), _box_words(), _clean(), context_text(), _count() (+24 more)

### Community 27 - "estimate.py · stages.py"
Cohesion: 0.13
Nodes (30): canonical(), dates_in(), fuzzy_contains(), id_match(), _id_tokens(), _idn(), is_deduction(), _mk() (+22 more)

### Community 28 - "Property Claim Review & Settlement Application"
Cohesion: 0.14
Nodes (29): fmt(), Decimal, q(), RS-DEMO-1 money rule: Decimal only, two places, rounded half up. The rounding…, Display text for notes and reports, e.g. $172,052.00 or -$1,500.00. Never…, usd(), adjustments(), approvers() (+21 more)

### Community 29 - "Settlement Screen"
Cohesion: 0.12
Nodes (30): Call, _after_cutoff(), _arith(), _call(), _cell(), _check_field(), _cross_checks(), extract() (+22 more)

### Community 30 - "Vision Tasks & CLI"
Cohesion: 0.12
Nodes (31): AI Capability: Policy Clause Retrieval, Claim Data Model and Traceability, Date of Loss, Policy Deductible, Data Entity: Adjuster Report, Data Entity: Claim (Canonical Claim Record), Data Entity: Coverage Assessment, Data Entity: Damage Item (+23 more)

### Community 31 - "estimate.py"
Cohesion: 0.12
Nodes (23): doc(), _estimate(), _fake_cls(), _filler(), _lm(), page(), _policy(), Phase 1 (speed + accuracy): provider options and cut-off salvage, page routing… (+15 more)

### Community 32 - "api/settlement.py · review.py"
Cohesion: 0.13
Nodes (27): initial_review(), insights(), _label(), photos(), BaseModel, get, post, Session (+19 more)

### Community 33 - "vision/figures.py"
Cohesion: 0.12
Nodes (28): _aligned(), _area(), _confident_words(), crop(), find(), inside(), _inter(), _iou() (+20 more)

### Community 34 - "PRD: Integrations & Roadmap"
Cohesion: 0.13
Nodes (27): attach_captions(), _band_runs(), _bottom(), Figure, _line_ids(), The words of a row that the seed words belong to: the seed, grown left and…, Each row of the band that has words over the figure's width: (its run of words,…, The caption rows on one side of a figure: the nearest row, plus the next one… (+19 more)

### Community 35 - "Adjuster & Coverage Rules · AIOutput"
Cohesion: 0.10
Nodes (29): API Design Principles, Asynchronous Jobs and Webhooks, Correlation IDs and Trace Context, Open Decision: Intake Channels in Release 1, Desktop-First Responsive Enterprise Web Application, Data Entity: Audit Event, Data Entity: Document, Idempotency Keys (Claim Creation, Document Upload, Payment Initiation) (+21 more)

### Community 36 - "Photo Analysis"
Cohesion: 0.10
Nodes (25): ACCEPT, BY_EXT, BY_TYPE, Dropzone(), extOf(), OLD_OFFICE, take(), UploadKind (+17 more)

### Community 37 - "Adjuster & Coverage Rules"
Cohesion: 0.13
Nodes (26): COMPARE_LABEL, CompareTable(), DISP_LABEL, DispMode, FieldTable(), LEAKAGE, OUTCOME, RowsTable() (+18 more)

### Community 38 - "Seed Data & API Tests · test_api_contract.py"
Cohesion: 0.12
Nodes (28): AI Capability: Entity Resolution, AI Capability: Exception Detection, Business Rule Catalogue (Configurable Rule Groups), Duplicate Detection (Flag With Evidence, Never Silently Delete), Data Entity: Estimate / Estimate Line, Data Entity: Invoice / Invoice Line, MVP 3 - Cost Review, Non-Goal: Automatic Fraud Accusation From Anomaly Scores (+20 more)

### Community 39 - "services/descriptions.py"
Cohesion: 0.17
Nodes (23): build(), collect(), _comparable(), differences(), _ext_gap(), _ext_text(), group(), _label() (+15 more)

### Community 40 - "Claims API & Stage Sign-off"
Cohesion: 0.13
Nodes (23): DocContent, photo_page(), A page that is (nearly) all photos: its content is analysed as photos, not read…, _budget(), _chars(), clause_pages(), field_pages(), _hits() (+15 more)

### Community 41 - "generate_scanned_figures.py"
Cohesion: 0.14
Nodes (21): _logo(), Wrapped text from (x, y) (baseline of the first line); returns the y after the…, _text(), _above(), _below(), _box(), build(), build_pages() (+13 more)

### Community 42 - "Adjuster & Coverage Screens"
Cohesion: 0.10
Nodes (27): AI Capability: Document Classification, AI Capability: Image Analysis, AI Capability: OCR and Extraction, Cause of Loss, Data Entity: Extraction Result, AI Guardrail: Mandatory Review for Low Confidence, Conflicts, Ambiguity and High Impact, AI Guardrail: No Invented Facts (Explicit Not Found / Needs Review States), AI Guardrail: Segmented Performance Evaluation and Drift Monitoring (+19 more)

### Community 43 - "intake.py"
Cohesion: 0.17
Nodes (24): correct_type(), doc_view(), _file(), get_doc(), _latest_cls(), list_docs(), original(), page_image() (+16 more)

### Community 44 - "runner_probe.py"
Cohesion: 0.14
Nodes (23): gpu_proc_mb(), gpu_used_mb(), main(), med(), page_text(), Runner memory probe (19 Nov 2026, plan step 1a): does Ollama's model runner…, (dedicated, shared) GPU memory of one process, from Windows' GPU Process Memory…, The runner's prompt-cache lines in Ollama's server log written since `since`:… (+15 more)

### Community 45 - "api.ts"
Cohesion: 0.17
Nodes (21): main(), Long-file eval (--set long): are the documents inside long files found, and…, _score_fields(), _sets(), _sub(), main(), match_rows(), Extraction / classification eval against the synthetic ground truth (PRD 2.3… (+13 more)

### Community 46 - "Image Authenticity Checks"
Cohesion: 0.14
Nodes (21): main(), Photo bake-off: run damage analysis on a folder of photos, save box overlays +…, draw_boxes(), main(), Path, Vision CLI for fast prompt/model iteration. python -m app.vision.cli <file>…, image_for_model(), load() (+13 more)

### Community 47 - "models.py"
Cohesion: 0.16
Nodes (23): _cell(), _cents(), _column(), detect_sov(), find_sov(), _is_sov(), _map(), _match() (+15 more)

### Community 48 - "test_descriptions.py"
Cohesion: 0.12
Nodes (18): finding_id(), FindingSink, Session, Deterministic rule catalogue (ruleset RS-DEMO-1). Rules turn facts into…, Stable id of the finding a rule raises for (claim, code, key); screens use it…, run_all(), claim(), _inventory() (+10 more)

### Community 49 - "now()"
Cohesion: 0.12
Nodes (24): AC-057: Extracted Data Editable While Machine Output and Evidence Are Retained, AI Capability: Estimate/Invoice Comparison, AI Governance, AI Capability: AI Insights Assistant, AI Output Contract, AI Services (Shared Capabilities, Not an Autonomous Decision-Maker), AI Capability: Summarisation, Evidence Traceability (Source-Linked Findings) (+16 more)

### Community 50 - "backfill.py"
Cohesion: 0.13
Nodes (20): backfill(), candidates(), pdf_of(), Path, Session, Photos in files that were read before photos were looked for (plan step 3f, 19…, The PDF a file's pages were read from: the file itself, or the reading copy of…, Files of the claim whose pages are stored and that can hold photos: read… (+12 more)

### Community 51 - "api/evidence.py"
Cohesion: 0.16
Nodes (21): check_all(), check_photo(), claim_view(), damage_descriptions(), _name(), photo_evidence(), AIOutput, Document (+13 more)

### Community 52 - "config.py"
Cohesion: 0.12
Nodes (19): _progress(), Write a running job's progress line from its own short session (the job's…, client(), _drain(), _found(), _jpeg(), made(), fixture (+11 more)

### Community 53 - "Coverage.tsx"
Cohesion: 0.16
Nodes (18): PageProfile, boundaries(), _family_label(), join(), label(), _new_id(), _opens(), Part (+10 more)

### Community 54 - "PRD: Security, RBAC & Audit"
Cohesion: 0.16
Nodes (20): body(), client(), drain(), fake_chat_json(), packet_pdf(), page(), _pp(), fixture (+12 more)

### Community 55 - "pipeline.py"
Cohesion: 0.13
Nodes (22): AC-055: Create a Claim and Locate It by Claim ID, AC-058: Parallel Stage Processing With Configured Dependencies, Claim ID (Shared Claim Identifier), Assignment-Based Claim-Level Access Scopes, Claim-Level Status Model, Claim Status: Pending Approval, End-to-End Claim Workflow (Nine Steps), Success Measure: Workflow Reliability (+14 more)

### Community 56 - "llamacpp.py"
Cohesion: 0.11
Nodes (13): Busy, hold(wait=False) found the lock taken, or the main app working through jobs., blobs(), chat_json(), LlamaServer, llama.cpp's llama-server run directly (plan step 1c, 19 Nov 2026): the A/B…, One structured call, as providers.ollama.OllamaProvider.chat_json (same answer…, The GGUF files behind an Ollama model name: {"model": path, "projector": path |… (+5 more)

### Community 57 - "ui.tsx · test_gpu_lock.py"
Cohesion: 0.16
Nodes (20): norm(), _started(), _answers(), _blocks(), _dead_pid(), lk(), fixture, The machine-wide GPU lock (app/gpu_lock.py): hold and release, stale locks, who… (+12 more)

### Community 58 - "Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)"
Cohesion: 0.18
Nodes (19): _figure_ocr(), _figures(), group_rows(), _image_ocr(), Line, load_pdf(), _norm(), _ocr_engine() (+11 more)

### Community 59 - "test_photo_v4.py"
Cohesion: 0.14
Nodes (20): answer_for(), The model's raw answer to one question, as settle() reads it. `to_box` turns a…, analyze_photo_v4(), caption_match_of(), check_claims(), photo-v4: the verdict on each claim (photo_claims.Claim) about one photo. Three…, photo-v3's caption chip from the caption's claims, so the viewer and the review…, photo-v4 in photo-v3's shape (observations with boxes, the caption chip,… (+12 more)

### Community 60 - "Brand Logo"
Cohesion: 0.18
Nodes (19): client(), drain(), fake_chat_json(), make_docx(), make_eml(), png(), fixture, Intake of emails (.eml), spreadsheets (.xlsx, .csv) and Word files (.docx):… (+11 more)

### Community 61 - "PRD: Estimate & Invoice Validation"
Cohesion: 0.24
Nodes (19): accept_proposals(), AcceptIn, adjuster_review(), coverage_review(), decision_view(), DecisionIn, decisions_for(), _fields() (+11 more)

### Community 62 - "test_evidence.py"
Cohesion: 0.16
Nodes (18): evidence_job(), latest(), Job, queue_check(), After a document is read: photos whose describing texts changed since their…, claim(), fake_model(), _page() (+10 more)

### Community 63 - "ui.tsx · Dashboard.tsx"
Cohesion: 0.16
Nodes (19): _audit(), cached_holders(), card(), close_app(), free_for_model(), _make_room(), manual_close(), _note_close() (+11 more)

### Community 64 - "scan_figures.py"
Cohesion: 0.15
Nodes (18): caption_items(), _caption_like(), _center_in(), detect(), _layout(), photos_in(), picture_share(), Box (+10 more)

### Community 65 - "Claim Workspace & Overview UI · claim_data.py"
Cohesion: 0.10
Nodes (19): compilerOptions, isolatedModules, jsx, lib, module, moduleResolution, noEmit, resolveJsonModule (+11 more)

### Community 66 - "Ollama Provider"
Cohesion: 0.14
Nodes (20): Actual Cash Value (ACV), Claim Exposure (Current Exposure), Decimal Arithmetic for Financial Values (No Binary Floating-Point), Open Decision: Geography, Currency, Language and Date Conventions, Open Decision: Settlement Methodology and Calculation Order, Depreciation (Recoverable and Non-Recoverable), Deterministic Calculation Service for Money Arithmetic, Financial Adjustments (+12 more)

### Community 67 - "Document Loading & OCR"
Cohesion: 0.16
Nodes (14): _addr(), Attachment, _content(), html_to_text(), _leaves(), parse(), Parsed, Outlook / RFC 822 emails (.eml): headers, body text, attachments, and a reading… (+6 more)

### Community 68 - "intake.py · intake.py"
Cohesion: 0.16
Nodes (18): _cell_refs(), looks_like_email(), _parts_sum(), Decimal, Files into a claim: what a file is (sniff), how it becomes a Document…, Sheet row -> [(page, Line)] of its reading-copy row (a row too wide for the…, Refs to one sheet row's reading-copy lines that also name the sheet cells they…, Classification, totals and one location row per SOV row, each citing its… (+10 more)

### Community 69 - "Coverage.tsx · Page"
Cohesion: 0.18
Nodes (17): Page, Page images are read lazily: a 600-page document's text work never touches its…, doc_ids(), _family(), image_cover(), _markers(), _norm_head(), profile() (+9 more)

### Community 70 - "ui.tsx · ClaimsList.tsx"
Cohesion: 0.17
Nodes (17): _arg(), load(), main(), Path, Compare a claim processed by the main app (old pipeline) with its replay in…, _ro(), _secs(), _arg() (+9 more)

### Community 71 - "PRD: Monetary Calculations"
Cohesion: 0.24
Nodes (8): clean(), font(), Reading copies: emails, sheets and Word files rendered to a plain PDF with a…, Running text, wrapped at word boundaries to the measured page width., (font file, or None for base-14 Helvetica; the Font used to measure text)., Lines onto pages, with a running header and a page footer., Characters of `text` that fit in `room` points, cut at a column bar or a space…, Writer

### Community 72 - "ui.tsx · hold()"
Cohesion: 0.19
Nodes (17): enabled(), hold(), lock_path(), _mine(), Path, The live holder, or None. A stale lock is removed on the way., Hold the lock for one measurement. Re-entrant within a process and for children…, Before a model call in a server. Returns at once in the main checkout, when no… (+9 more)

### Community 73 - "row_mentions()"
Cohesion: 0.15
Nodes (17): action_of(), area_key(), area_of_location(), areas_in(), _claims_by_damage(), heading_area(), line_mention(), An inventory row's location column: the area it names, else the location itself… (+9 more)

### Community 74 - "Evidence & Initial Review UI"
Cohesion: 0.20
Nodes (13): _automation_words(), blocks(), _end(), has_macros(), _pdf_ok(), plain_pdf(), Path, Word files (.docx): the reading copy is made by Microsoft Word when it is… (+5 more)

### Community 75 - "Reports.tsx · facts.py"
Cohesion: 0.24
Nodes (15): corrections_for(), doc_fields(), fields(), output_view(), AIOutput, Document, Session, Read model: effective claim facts = machine value unless a human correction… (+7 more)

### Community 76 - "ui.tsx · Dashboard.tsx · autoclose_match()"
Cohesion: 0.17
Nodes (16): _auto_running(), autoclose_match(), autoclose_names(), base(), _env_list(), holders(), _names(), protected() (+8 more)

### Community 77 - "reports.py"
Cohesion: 0.13
Nodes (16): enabled(), ensure(), _override_on(), planned_layers(), How long a GPU job waits for memory before it runs anyway with Ollama's own…, Every other Ollama model out, with its VRAM released (the provider waits for…, Before a GPU job: make room for `model` on the GPU, or say why not (the lane…, Unload `model` and wait until its VRAM reads as released; its next load picks… (+8 more)

### Community 78 - "Core Models, DB & Auth · jobs.py"
Cohesion: 0.18
Nodes (9): pick(), Job, Session, Before a gpu job: the GPU guard makes room for the job's model at its planned…, What the GPU must hold for this job: the model and whether its calls carry…, `jobs` are queued and sorted by (priority, id). The most urgent runs first,…, Runner, setup_of() (+1 more)

### Community 79 - "sentence_mentions()"
Cohesion: 0.18
Nodes (15): _component_of(), _listed(), _mask(), _negated(), quantity(), _quantity_of(), The text with the areas blanked out, so "sales floor" is no floor and "first…, The quantity a text gives (the one nearest `near` within `limit` characters,… (+7 more)

### Community 80 - "Settlement API & Approvals · get"
Cohesion: 0.17
Nodes (11): client(), _jpeg(), login(), fixture, Contract tests for the endpoints the React screens read: response shapes match…, Regression: numpy booleans in the photo quality check made every photo ingest…, Real qwen3.5:4b output on the flooded storage-room photo: four damage types on…, test_claim_screens_contract() (+3 more)

### Community 81 - "Settlement API & Approvals"
Cohesion: 0.21
Nodes (13): demo_users(), Login, logout(), me(), BaseModel, get, post, Request (+5 more)

### Community 82 - "PRD: Intake & Non-Functional · config.py"
Cohesion: 0.14
Nodes (8): _ctx(), _layers(), App settings, loaded from backend/.env (no extra dependency)., GPU_LAYERS="qwen3.5:4b=33:3900/32:2800,qwen3:4b-instruct-2507-q4_K_M=37:3250"…, NUM_CTX_MODEL="qwen3-vl:4b-instruct=4096" -> {model: context size}. Models not…, Settings, parametrize, test_gpu_layers_setting()

### Community 83 - "ui.tsx · app/gpu_lock.py"
Cohesion: 0.19
Nodes (13): alive(), _health(), _lanes_idle(), main_alive(), main_busy(), main_idle(), Machine-wide GPU lock: one measurement at a time on the 4 GB card (11 Nov…, Whether the main app answers on :8000. A slow answer counts as alive; a refused… (+5 more)

### Community 84 - "intake.py · register()"
Cohesion: 0.24
Nodes (14): dedupe_pool(), file_attachments(), file_figures(), Document, Path, Session, A new Document for the file (a repeat of an identical file is kept and marked),…, (copy path, its storage path, facts for doc.meta, objects for the next step)… (+6 more)

### Community 85 - "Reports.tsx · coverage.py"
Cohesion: 0.24
Nodes (13): First sentence, cut at a word boundary., short(), build(), category_of(), cause_profile(), clause_groups(), clause_type(), money() (+5 more)

### Community 86 - "Sandbox Photo Upload"
Cohesion: 0.22
Nodes (13): arith_ok(), _d(), grounded_rows(), parse(), parse_cells(), Deterministic table rows from a document's own text lines (estimate and invoice…, One table row, or None. Layout: code | description | qty | unit | price | total…, A wrapped cell sits directly under the line above (within ~1.3 line heights),… (+5 more)

### Community 87 - "main.py · main.py"
Cohesion: 0.22
Nodes (10): api_route, This machine's local AI: the GPU guard's state for the header's GPU panel, Run…, lifespan(), Request, Queue a rule pass for every open claim the rules have already run on, so its…, recheck_open_claims(), spa(), Startup re-check (app.main.recheck_open_claims): rules re-run only on claims… (+2 more)

### Community 88 - "models.py · models.py"
Cohesion: 0.26
Nodes (11): AIOutput, Approval, AuditEvent, Calculation, Correction, Decision, Page, Payment (+3 more)

### Community 89 - "pipeline.py · long.py"
Cohesion: 0.23
Nodes (13): Append-Only Audit Trail, Role-Based Access Control (RBAC), Report: Audit/Export, SET-03: Decision Capture, WRK-06: Activity Timeline, Risk: Sensitive Claim Data Exposure, Auditor / Read-only Reviewer, Claims Handler (+5 more)

### Community 90 - "scans.py"
Cohesion: 0.24
Nodes (11): main(), _match(), _norm(), Path, Scan-figure eval: photos printed on scanned sheets…, run(), similarity(), available() (+3 more)

### Community 91 - "api/settlement.py · workflow.py"
Cohesion: 0.30
Nodes (11): approvals_for(), derive_claim_status(), doc_counts(), ensure_stages(), next_action(), Approval, Claim, Document (+3 more)

### Community 92 - "generate_scanned_figures.py · generate_figures.py"
Cohesion: 0.24
Nodes (11): _background(), build(), _invoice_scan(), main(), _photo(), Path, Rect, Synthetic PDFs with photos printed on their pages, for the figure tests and the… (+3 more)

### Community 93 - "Claim Intake UI"
Cohesion: 0.23
Nodes (12): Bluepond.ai, Internally Consistent End-to-End Sample Claim Before UAT, David Carter (Sample Adjuster), Property Claim Review & Settlement PRD v1.0, Prototype Issue: Estimate Line Items Do Not Sum to the Displayed RCV, Prototype Issue: Leakage Category Exclusivity and Amount Basis, Prototype Issue: Sample UI Dates Must Not Be Used as Real Dates, Nine-Screen Reference UI Board (Figure A1) (+4 more)

### Community 94 - "Stage Views & Decisions API · BaseModel"
Cohesion: 0.24
Nodes (11): close_app(), CloseApp, _loopback(), post, Request, Session, These actions touch this machine, so they are accepted only from the app's own…, Let the waiting GPU jobs of this batch run now, with Ollama's own placement… (+3 more)

### Community 95 - "eval/descriptions.py"
Cohesion: 0.27
Nodes (10): found_differences(), _lines(), main(), _matches(), mentions_of(), Cross-document description eval (plan step 3d): one claim file written out as…, What services/descriptions.collect reads from the database, read from the…, As descriptions.build shows them: each difference once, on its area's card or… (+2 more)

### Community 96 - "eval/photo_claims.py"
Cohesion: 0.31
Nodes (10): claims_of(), _damage_true(), label(), main(), Photo-claim eval (photo-v4): does the photo check confirm what the text truly…, True or false for the photo's truth; None when the truth says nothing about it…, A photo's claims from all its texts, each once: (claim, label, index of the…, run() (+2 more)

### Community 97 - "ui.tsx · services/settlement.py"
Cohesion: 0.42
Nodes (10): Claim, best_match(), build(), fval(), invoices(), payment_evidence(), Session, Invoices & financial validation (PRD 5.8, FIN-01..08, AC-042..047). Invoice… (+2 more)

### Community 98 - "rules/evidence.py"
Cohesion: 0.31
Nodes (9): cross_doc(), _photo_name(), Document, Session, Evidence rules (plan step 3, 19 Nov 2026): review signals from the photo checks…, run(), text_photo(), asserted_text() (+1 more)

### Community 99 - "ui.tsx · replay_claim.py"
Cohesion: 0.33
Nodes (6): Api, _arg(), main(), _password(), Replay a claim's files through THIS worktree's server, as a new claim, and time…, _replay()

### Community 100 - "Coverage.tsx · Coverage.tsx · _Db"
Cohesion: 0.36
Nodes (7): Verdict, _Db, _lane(), test_a_failing_guard_never_fails_the_job(), test_a_gpu_job_waits_with_its_reason_then_runs_with_a_fresh_start(), test_a_stopping_server_leaves_the_waiting_job_for_the_next_start(), test_jobs_without_a_model_or_with_the_guard_off_go_straight_on()

### Community 101 - "Adjuster & Coverage Rules · AIOutput · Line"
Cohesion: 0.31
Nodes (8): kind_of(), client(), drain(), fake_chat_json(), login(), fixture, End-to-end API + pipeline test with a fake model (no GPU): upload -> ingest ->…, test_flow()

### Community 102 - "PRD: Intake & Non-Functional · demo_snapshot.py"
Cohesion: 0.39
Nodes (8): active_jobs(), copy(), main(), Keep a copy of the processed demo database and put it back after a rehearsal.…, SQLite online backup: a consistent copy that includes pages still in the WAL…, server_up(), summary(), Path

### Community 103 - "Evidence & Initial Review UI · segments.py"
Cohesion: 0.39
Nodes (7): analyse(), detect(), main(), Path, Figure eval: photos printed inside PDFs (seed/generate_figures.py) found,…, Rules only: the scores and the (truth, found) pairs., One photo call per matched photo, with the context the pipeline would send…

### Community 104 - "Settlement Screen · schemas.py"
Cohesion: 0.36
Nodes (7): extraction_schema(), field_schema(), Document classes (PRD 6) and the fields/tables extracted from each. Field kinds…, One object per call: the requested fields (all of the type's fields when…, EXTRACT_SPARSE: only the fields a page group prints, as a list, so a group that…, sparse_schema(), _table_schema()

### Community 105 - "models.py · col_letter()"
Cohesion: 0.33
Nodes (4): col_letter(), The cells read on one sheet row in A1 notation, e.g. SOV!A5:K5 (the name quoted…, A 0-based column index as its letters: 0 -> A, 25 -> Z, 26 -> AA., Sov

### Community 106 - "page_mentions()"
Cohesion: 0.33
Nodes (7): Context, page_mentions(), What a sentence leaves for the next one in its paragraph: the area it named,…, Mentions of a text (a caption, or a page's text): a sentence passes its area,…, The mentions of one page's lines (a report page): sentence by sentence, each…, sentences(), text_mentions()

### Community 107 - "question_text()"
Cohesion: 0.24
Nodes (7): _labels(), question_key(), question_text(), The words of one question. Neutral kinds never carry the text's asserted value;…, _ask_round(), The open questions of one round, each asked once however many claims need it:…, ValueError

### Community 108 - "intake.py · storage.py"
Cohesion: 0.47
Nodes (5): abs_path(), derived_path(), Path, Originals are immutable and content-addressed (sha256); derived page images…, save_original()

### Community 109 - "ui.tsx · main()"
Cohesion: 0.47
Nodes (5): main(), _opt(), The machine-wide GPU lock from the command line (the lock itself is…, The program to start. On Windows a relative path like .venv/Scripts/python…, _resolve()

### Community 110 - "sandbox_photos.py"
Cohesion: 0.50
Nodes (5): need_mb(), need_steps(), (MB for the planned placement, MB for the lowest forced step), margins…, VRAM the model's planned placement needs (GPU_LAYERS first step plus the…, test_need_steps()

### Community 111 - "Approval"
Cohesion: 0.40
Nodes (5): parse_counters(), process_vram(), `pid_N_luid_X_phys_0=bytes` lines -> {pid: MB} on one adapter. A laptop lists…, {pid: MB of dedicated GPU memory}, or None when the counters could not be read., test_counters_are_read_on_the_nvidia_adapter()

### Community 112 - "Deterministic Table Parsing · _Resp"
Cohesion: 0.60
Nodes (4): BRAND, join(), Logo(), PondMark()

### Community 113 - "models.py · clip()"
Cohesion: 0.83
Nodes (4): clip(), amount(), reading_copy(), row_line()

### Community 114 - "Seed Data & API Tests"
Cohesion: 0.50
Nodes (3): ok(), Sandbox only: make the reviewer decisions that come before settlement on the…, Response

### Community 115 - "Seed Data & API Tests · User"
Cohesion: 0.50
Nodes (3): git, deploymentEnabled, $schema

## Ambiguous Edges - Review These
- `WRK-02: Stage Tracker` → `End-to-End Claim Workflow (Nine Steps)`  [AMBIGUOUS]
  docs/prd/prd.md · relation: references
- `DASH-01: Metric Cards` → `Claim-Level Status Model`  [AMBIGUOUS]
  docs/prd/prd.md · relation: references
- `Stage Status: Needs Review` → `Data Entity: Coverage Assessment`  [AMBIGUOUS]
  docs/prd/prd.md · relation: conceptually_related_to
- `Reserve Amount (Adjuster-Recommended Reserve)` → `Claim Exposure (Current Exposure)`  [AMBIGUOUS]
  docs/prd/prd.md · relation: conceptually_related_to

## Knowledge Gaps
- **176 isolated node(s):** `Item`, `ClaimCtx`, `TabKey`, `DispMode`, `Sec` (+171 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **40 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **What is the exact relationship between `WRK-02: Stage Tracker` and `End-to-End Claim Workflow (Nine Steps)`?**
  _Edge tagged AMBIGUOUS (relation: references) - confidence is low._
- **What is the exact relationship between `DASH-01: Metric Cards` and `Claim-Level Status Model`?**
  _Edge tagged AMBIGUOUS (relation: references) - confidence is low._
- **What is the exact relationship between `Stage Status: Needs Review` and `Data Entity: Coverage Assessment`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._
- **What is the exact relationship between `Reserve Amount (Adjuster-Recommended Reserve)` and `Claim Exposure (Current Exposure)`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._
- **Why does `Page` connect `Coverage.tsx · Page` to `Review Actions & Documents UI`, `PRD: Integrations & Roadmap`, `Claims API & Stage Sign-off`, `generate_scanned_figures.py`, `Core Models, DB & Auth`, `Image Authenticity Checks`, `PRD: Security, RBAC & Audit`, `Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)`, `test_evidence.py`, `estimate.py`?**
  _High betweenness centrality (0.023) - this node is a cross-community bridge._
- **Why does `Runner` connect `Core Models, DB & Auth · jobs.py` to `Coverage.tsx · Coverage.tsx · _Db`, `Core Models, DB & Auth`, `Coverage.tsx · Coverage.tsx`?**
  _High betweenness centrality (0.011) - this node is a cross-community bridge._
- **Why does `_plan_split()` connect `Core Models, DB & Auth` to `Claims API & Stage Sign-off`, `settle()`, `api.ts`?**
  _High betweenness centrality (0.010) - this node is a cross-community bridge._