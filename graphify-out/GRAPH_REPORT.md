# Graph Report - evidence-c  (2026-11-19)

## Corpus Check
- 164 files · ~203,123 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 2856 nodes · 7027 edges · 155 communities (118 shown, 37 thin omitted)
- Extraction: 94% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 405 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- api/settlement.py
- app/gpu_lock.py
- ui.tsx
- Review Actions & Documents UI
- PRD: Settlement, Approval & Closure
- intake.py
- test_segment.py
- Dashboard.tsx
- PRD: Intake & Non-Functional
- Claim Workspace & Overview UI
- Adjuster & Coverage Rules
- Documents API
- Frontend Dependencies
- Financials.tsx
- Extraction Grounding Checks
- Estimate & Financials Screens
- generate_scanned_figures.py
- Settlement Screen
- Core Models, DB & Auth
- Adjuster & Coverage Rules · AIOutput
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)
- Reports.tsx
- Adjuster & Coverage Screens
- estimate.py
- estimate.py · stages.py
- Property Claim Review & Settlement Application
- ui.tsx · Dashboard.tsx
- main.py
- api.ts
- models.py
- services/evidence.py
- Vision Tasks & CLI
- Photo Analysis
- Deterministic Table Parsing
- PRD: Workflow & Status Model
- models.py · models.py
- services/descriptions.py
- Coverage.tsx · Coverage.tsx
- photo.py
- now()
- test_photo_v4.py
- test_descriptions.py
- Ollama Provider
- Claims API & Stage Sign-off
- PRD: Estimate & Invoice Validation
- llamacpp.py
- scan_figures.py
- Coverage.tsx
- PRD: Security, RBAC & Audit
- pipeline.py
- Settlement API & Approvals
- Stage Views & Decisions API
- Core Models, DB & Auth · jobs.py
- PRD: Integrations & Roadmap
- settle()
- Brand Logo
- Coverage.tsx · Page
- Claim Workspace & Overview UI · claim_data.py
- Seed Data & API Tests · test_api_contract.py
- api/evidence.py
- Image Authenticity Checks
- ui.tsx · hold()
- ui.tsx · test_gpu_lock.py
- Document Loading & OCR
- vision/photo_claims.py
- ui.tsx · ClaimsList.tsx
- reports.py · word.py
- PRD: Monetary Calculations
- Settlement API & Approvals · get
- reports.py
- row_mentions()
- config.py
- Stage Views & Decisions API · BaseModel
- test_evidence.py
- Reports.tsx · facts.py
- Evidence & Initial Review UI · segments.py
- Evidence & Initial Review UI
- sentence_mentions()
- ui.tsx · app/gpu_lock.py
- photo_job()
- Reports.tsx · coverage.py
- Sandbox Photo Upload
- runner_probe.py
- Claim Intake UI
- pipeline.py · long.py
- _join()
- eval/descriptions.py
- eval/photo_claims.py
- ui.tsx · services/settlement.py
- Reports.tsx · generate_long.py
- Stage Views & Decisions API · services/auth.py
- rules/evidence.py
- ui.tsx · replay_claim.py
- test_scan_figures.py
- Coverage.tsx · Coverage.tsx · _Db
- Adjuster & Coverage Rules · AIOutput · Line
- scans.py
- Group
- page_mentions()
- reports.py · card()
- ui.tsx · main()
- sandbox_photos.py
- State
- placements()
- fetch_layout_model.py
- Deterministic Table Parsing · _Resp
- models.py · col_letter()
- Seed Data & API Tests
- Seed Data & API Tests · User
- Approval
- Seed Data & API Tests · claim_data.py
- patch
- Core Models, DB & Auth · AIOutput
- User
- api/__init__.py
- User · User
- Core Models, DB & Auth · User
- post
- User · User · User
- eval/__init__.py
- app/__init__.py
- Review Actions & Documents UI · User
- ui.tsx · RuntimeError
- User · User · User
- Evidence & Initial Review UI · User
- Seed Data & API Tests · claim_data.py · Claim
- providers/__init__.py
- Core Models, DB & Auth · Claim
- test_segment.py · date
- tasks/__init__.py
- Path
- tests/__init__.py
- Image Authenticity Checks · fixture
- vite.config.ts
- PRD: Security, RBAC & Audit · VPage
- App Package
- Response
- Coverage.tsx · Coverage.tsx · fixture
- User · User · get
- Core Models, DB & Auth · handler
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker) · Image
- Core Models, DB & Auth · Job
- Page
- parametrize
- Sandbox Demo Prep
- Request
- User · User

## God Nodes (most connected - your core abstractions)
1. `cx()` - 73 edges
2. `DocContent` - 56 edges
3. `money()` - 41 edges
4. `ts` - 40 edges
5. `Page` - 36 edges
6. `j()` - 32 edges
7. `get_claim()` - 29 edges
8. `ensure()` - 29 edges
9. `User` - 26 edges
10. `Claim` - 26 edges

## Surprising Connections (you probably didn't know these)
- `create_children()` --uses--> `Part`  [INFERRED]
  backend/app/services/segments.py → backend/app/vision/tasks/segment.py
- `photo_observations()` --uses--> `AIOutput`  [INFERRED]
  backend/app/services/rules/adjuster.py → backend/app/models.py
- `demo_users()` --uses--> `User`  [INFERRED]
  backend/app/api/auth.py → backend/app/models.py
- `me()` --uses--> `User`  [INFERRED]
  backend/app/api/auth.py → backend/app/models.py
- `approvers()` --uses--> `User`  [INFERRED]
  backend/app/services/settlement.py → backend/app/models.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Decision Architecture: AI Proposes, Rules Validate, People Decide** — prd_principle_ai_proposes_rules_validate_people_decide, prd_ai_services, prd_business_rule_catalogue, prd_hitl_review [EXTRACTED 1.00]
- **Nine-Screen End-to-End Claim Workflow (Dashboard Through Settlement and Closure)** — prd_screen_claims_dashboard, prd_screen_claim_intake, prd_screen_claim_workspace, prd_screen_initial_claim_review, prd_screen_policy_coverage_review, prd_screen_adjuster_findings_review, prd_screen_estimate_analysis, prd_screen_invoices_financial_validation, prd_screen_settlement_approval_closure [EXTRACTED 1.00]
- **Settlement Calculation Components (RCV/ACV, Depreciation, Deductible, Prior Payments, Adjustments to Net Settlement)** — prd_rcv, prd_depreciation, prd_acv, prd_deductible, prd_prior_payments, prd_financial_adjustments, prd_net_settlement_consideration, prd_entity_settlement_recommendation [EXTRACTED 1.00]

## Communities (155 total, 37 thin omitted)

### Community 0 - "api/settlement.py"
Cohesion: 0.05
Nodes (103): AuditEvent, get_claim(), j(), JSON-safe conversion (Decimal as exact string)., initial_review(), insights(), _label(), photos() (+95 more)

### Community 1 - "app/gpu_lock.py"
Cohesion: 0.04
Nodes (64): api, ApiError, Adjuster, ClaimLayout, ClaimsList, Coverage, Dashboard, Documents (+56 more)

### Community 2 - "ui.tsx"
Cohesion: 0.05
Nodes (66): Placeholder, Amt(), CategoryBreakdown(), FlagChip(), ReadMethod(), Signed(), BarList(), CountUp() (+58 more)

### Community 3 - "Review Actions & Documents UI"
Cohesion: 0.07
Nodes (68): children(), file_doc(), first_page(), is_active(), ordered(), page_of(), pages_of(), Document (+60 more)

### Community 4 - "PRD: Settlement, Approval & Closure"
Cohesion: 0.04
Nodes (65): FindingActions(), FindingList(), isOpenFinding(), Changes(), changeText(), COLORS, Discrepancies(), Duplicates() (+57 more)

### Community 5 - "intake.py"
Cohesion: 0.06
Nodes (64): correct_type(), doc_view(), _file(), get_doc(), _latest_cls(), list_docs(), original(), page_image() (+56 more)

### Community 6 - "test_segment.py"
Cohesion: 0.06
Nodes (62): version_view(), applicable(), data(), _demo_for(), item_for(), months_apart(), policy(), public_for() (+54 more)

### Community 7 - "Dashboard.tsx"
Cohesion: 0.06
Nodes (60): FLAG, date(), dateTime(), money(), todayIso(), Financials(), FinFlagCard(), flagKey() (+52 more)

### Community 8 - "PRD: Intake & Non-Functional"
Cohesion: 0.05
Nodes (36): _ctx(), App settings, loaded from backend/.env (no extra dependency)., NUM_CTX_MODEL="qwen3-vl:4b-instruct=4096" -> {model: context size}. Models not…, Settings, calibrate(), image(), interpret(), iou() (+28 more)

### Community 9 - "Claim Workspace & Overview UI"
Cohesion: 0.05
Nodes (50): DecisionControl(), DecisionOption, OUTCOME, OutcomeIcon(), outcomeTone(), StageTitle(), TONE_ON, VarianceGauge() (+42 more)

### Community 10 - "Adjuster & Coverage Rules"
Cohesion: 0.07
Nodes (48): Photos, vars(), COMPARE_LABEL, CompareTable(), DISP_LABEL, DispMode, FieldTable(), LEAKAGE (+40 more)

### Community 11 - "Documents API"
Cohesion: 0.06
Nodes (47): Overview, foldRulePasses(), isActive(), JOB_LABEL, JobsBanner(), JobsList(), progressOf(), useJobs() (+39 more)

### Community 12 - "Frontend Dependencies"
Cohesion: 0.07
Nodes (46): boxStyle(), cellLabel(), Ctx, docOf(), EvidenceDrawer(), EvidenceProvider(), EvidenceReq, SourceButton() (+38 more)

### Community 13 - "Financials.tsx"
Cohesion: 0.07
Nodes (34): _gps(), hamming(), _km(), metadata(), date, Photo metadata and quality signals (no model). Authenticity signals are review…, signals(), estimate_totals() (+26 more)

### Community 14 - "Extraction Grounding Checks"
Cohesion: 0.15
Nodes (40): activity(), audit_view(), c_locked(), claim_jobs(), ClaimIn, ClaimPatch, complete_stage(), create_claim() (+32 more)

### Community 15 - "Estimate & Financials Screens"
Cohesion: 0.05
Nodes (41): @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, dependencies, @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, lucide-react (+33 more)

### Community 16 - "generate_scanned_figures.py"
Cohesion: 0.09
Nodes (33): _background(), build(), _invoice_scan(), _logo(), main(), _photo(), Path, Rect (+25 more)

### Community 17 - "Settlement Screen"
Cohesion: 0.09
Nodes (37): Call, extraction_schema(), field_schema(), Document classes (PRD 6) and the fields/tables extracted from each. Field kinds…, One object per call: the requested fields (all of the type's fields when…, EXTRACT_SPARSE: only the fields a page group prints, as a list, so a group that…, sparse_schema(), _table_schema() (+29 more)

### Community 18 - "Core Models, DB & Auth"
Cohesion: 0.15
Nodes (37): handler(), classify_job(), _cls_output(), content_for(), crosscheck_job(), enqueue_classify(), extract_job(), _failed() (+29 more)

### Community 19 - "Adjuster & Coverage Rules · AIOutput"
Cohesion: 0.08
Nodes (38): API Design Principles, Asynchronous Jobs and Webhooks, Correlation IDs and Trace Context, Date of Loss, Open Decision: Intake Channels in Release 1, Desktop-First Responsive Enterprise Web Application, Data Entity: Audit Event, Data Entity: Document (+30 more)

### Community 20 - "Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)"
Cohesion: 0.11
Nodes (33): _figure_ocr(), _figures(), group_rows(), _image_ocr(), Line, load(), load_image(), load_pdf() (+25 more)

### Community 21 - "Reports.tsx"
Cohesion: 0.12
Nodes (28): Document, A page range of its parent's file: no bytes or pages of its own., docs_of(), build(), _cats(), compare_cause(), compare_circumstances(), compare_location() (+20 more)

### Community 22 - "Adjuster & Coverage Screens"
Cohesion: 0.07
Nodes (34): AC-064: Final Claim Pack Holds Documents, Calculations, Exceptions, Approvals and Payment History, AI Capability: Document Classification, AI Capability: Exception Detection, AI Capability: Image Analysis, Business Rule Catalogue (Configurable Rule Groups), Cause of Loss, Final Claim Pack, AI Guardrail: No Invented Facts (Explicit Not Found / Needs Review States) (+26 more)

### Community 23 - "estimate.py"
Cohesion: 0.11
Nodes (26): _layers(), GPU_LAYERS="qwen3.5:4b=33:3900/32:2800,qwen3:4b-instruct-2507-q4_K_M=37:3250"…, doc(), _estimate(), _fake_cls(), _filler(), _lm(), page() (+18 more)

### Community 24 - "estimate.py · stages.py"
Cohesion: 0.13
Nodes (30): canonical(), dates_in(), fuzzy_contains(), id_match(), _id_tokens(), _idn(), is_deduction(), _mk() (+22 more)

### Community 25 - "Property Claim Review & Settlement Application"
Cohesion: 0.14
Nodes (29): fmt(), Decimal, q(), RS-DEMO-1 money rule: Decimal only, two places, rounded half up. The rounding…, Display text for notes and reports, e.g. $172,052.00 or -$1,500.00. Never…, usd(), adjustments(), approvers() (+21 more)

### Community 26 - "ui.tsx · Dashboard.tsx"
Cohesion: 0.12
Nodes (30): _audit(), _auto_running(), autoclose_match(), autoclose_names(), base(), cached_holders(), close_app(), _env_list() (+22 more)

### Community 27 - "main.py"
Cohesion: 0.09
Nodes (31): AC-063: Payment and Closure Statuses Based on Confirmed Evidence, Claim Status: Payment Processing, Claim Status: Settled, Open Decision: Required Document Formats, Open Decision: Payment Initiation vs External Payment Recording, Open Decision: Approved Pricing Source and Regions, Open Decision: Retention and Compliance Obligations, Open Decision: Service Levels (SLAs) (+23 more)

### Community 28 - "api.ts"
Cohesion: 0.15
Nodes (24): main(), Long-file eval (--set long): are the documents inside long files found, and…, _score_fields(), _sets(), _sub(), main(), match_rows(), Extraction / classification eval against the synthetic ground truth (PRD 2.3… (+16 more)

### Community 29 - "models.py"
Cohesion: 0.14
Nodes (27): amount(), _cell(), _cents(), _column(), detect_sov(), find_sov(), _is_sov(), _map() (+19 more)

### Community 30 - "services/evidence.py"
Cohesion: 0.13
Nodes (27): _crop_hash(), _expand(), _family(), _holder(), Index, _page_text(), photo_key(), photo_keys() (+19 more)

### Community 31 - "Vision Tasks & CLI"
Cohesion: 0.13
Nodes (29): AI Capability: OCR and Extraction, Claim Data Model and Traceability, Policy Deductible, Data Entity: Adjuster Report, Data Entity: Claim (Canonical Claim Record), Data Entity: Coverage Assessment, Data Entity: Damage Item, Data Entity: Extraction Result (+21 more)

### Community 32 - "Photo Analysis"
Cohesion: 0.10
Nodes (25): ACCEPT, BY_EXT, BY_TYPE, Dropzone(), extOf(), OLD_OFFICE, take(), UploadKind (+17 more)

### Community 33 - "Deterministic Table Parsing"
Cohesion: 0.13
Nodes (28): AC-061: Exceptions Can Be Assigned, Dispositioned, Waived and Audited, AC-062: Settlement Approval Follows Authority and Segregation-of-Duties Controls, Configurable Approval Authority Limits and Delegation, Authorised Override or Waiver With Recorded Reason, Claim Status: Closed, Open Decision: Approval Authority Bands, Delegation and Segregation, Data Entity: Approval, Data Entity: Exception (+20 more)

### Community 34 - "PRD: Workflow & Status Model"
Cohesion: 0.15
Nodes (26): _ai(), audit_csv(), _dec(), _evals(), _event_view(), _exceptions(), _files(), _hours() (+18 more)

### Community 35 - "models.py · models.py"
Cohesion: 0.15
Nodes (23): new_id(), Queue a rule pass for every open claim the rules have already run on, so its…, recheck_open_claims(), Approval, Calculation, Claim, Correction, Decision (+15 more)

### Community 36 - "services/descriptions.py"
Cohesion: 0.17
Nodes (23): build(), collect(), _comparable(), differences(), _ext_gap(), _ext_text(), group(), _label() (+15 more)

### Community 37 - "Coverage.tsx · Coverage.tsx"
Cohesion: 0.12
Nodes (18): end_batch(), Let the current batch run without waiting (Ollama places the model itself,…, The GPU queue ran dry: an override lasts for one batch only., recent_closes(), run_anyway(), Machine, GPU guard (services/gpu.py), its place in the GPU lane (jobs.py) and its API…, A fake 4 GB card, Ollama and the apps on it. `apps`: name -> (pid, MB). (+10 more)

### Community 38 - "photo.py"
Cohesion: 0.12
Nodes (25): question_key(), photo_verify_schema(), One answer per question q1..qn, shaped by the question's kind…, _ask_round(), box_format(), _box_words(), _count(), _desc_from() (+17 more)

### Community 39 - "now()"
Cohesion: 0.11
Nodes (25): AC-056: Documents Uploaded, Validated, Classified and Linked to the Correct Claim, AC-057: Extracted Data Editable While Machine Output and Evidence Are Retained, AC-059: Coverage, Estimate, Invoice and Financial Findings Are Evidence-Linked and Reviewable, AC-060: Financial Amounts Reproducible From Stored Inputs and Rule Versions, AI Governance, AI Capability: AI Insights Assistant, AI Output Contract, AI Capability: Policy Clause Retrieval (+17 more)

### Community 40 - "test_photo_v4.py"
Cohesion: 0.12
Nodes (23): The quick tag in photo-v3's result shape: no boxes yet, not sent to review., tag_result(), answer_for(), The model's raw answer to one question, as settle() reads it. `to_box` turns a…, summary(), analyze_photo_v4(), caption_match_of(), check_claims() (+15 more)

### Community 41 - "test_descriptions.py"
Cohesion: 0.12
Nodes (18): finding_id(), FindingSink, Session, Deterministic rule catalogue (ruleset RS-DEMO-1). Rules turn facts into…, Stable id of the finding a rule raises for (claim, code, key); screens use it…, run_all(), claim(), _inventory() (+10 more)

### Community 42 - "Ollama Provider"
Cohesion: 0.12
Nodes (24): Actual Cash Value (ACV), AI Capability: Estimate/Invoice Comparison, Claim Exposure (Current Exposure), Decimal Arithmetic for Financial Values (No Binary Floating-Point), Open Decision: Geography, Currency, Language and Date Conventions, Open Decision: Settlement Methodology and Calculation Order, Depreciation (Recoverable and Non-Recoverable), Deterministic Calculation Service for Money Arithmetic (+16 more)

### Community 43 - "Claims API & Stage Sign-off"
Cohesion: 0.15
Nodes (22): photo_page(), A page that is (nearly) all photos: its content is analysed as photos, not read…, _budget(), _chars(), clause_pages(), field_pages(), _hits(), home_pages() (+14 more)

### Community 44 - "PRD: Estimate & Invoice Validation"
Cohesion: 0.22
Nodes (21): accept_proposals(), AcceptIn, adjuster_review(), coverage_review(), decision_view(), DecisionIn, decisions_for(), _fields() (+13 more)

### Community 45 - "llamacpp.py"
Cohesion: 0.11
Nodes (14): Busy, hold(wait=False) found the lock taken, or the main app working through jobs., blobs(), chat_json(), LlamaServer, llama.cpp's llama-server run directly (plan step 1c, 19 Nov 2026): the A/B…, One structured call, as providers.ollama.OllamaProvider.chat_json (same answer…, The GGUF files behind an Ollama model name: {"model": path, "projector": path |… (+6 more)

### Community 46 - "scan_figures.py"
Cohesion: 0.14
Nodes (21): _area(), _confident_words(), available(), caption_items(), _caption_like(), _center_in(), detect(), _layout() (+13 more)

### Community 47 - "Coverage.tsx"
Cohesion: 0.16
Nodes (18): PageProfile, boundaries(), _family_label(), join(), label(), _new_id(), _opens(), Part (+10 more)

### Community 48 - "PRD: Security, RBAC & Audit"
Cohesion: 0.16
Nodes (20): body(), client(), drain(), fake_chat_json(), packet_pdf(), page(), _pp(), fixture (+12 more)

### Community 49 - "pipeline.py"
Cohesion: 0.13
Nodes (22): AC-055: Create a Claim and Locate It by Claim ID, AC-058: Parallel Stage Processing With Configured Dependencies, Claim ID (Shared Claim Identifier), Assignment-Based Claim-Level Access Scopes, Claim-Level Status Model, Claim Status: Pending Approval, End-to-End Claim Workflow (Nine Steps), Success Measure: Workflow Reliability (+14 more)

### Community 50 - "Settlement API & Approvals"
Cohesion: 0.14
Nodes (18): api_route, demo_users(), Login, logout(), me(), BaseModel, get, post (+10 more)

### Community 51 - "Stage Views & Decisions API"
Cohesion: 0.10
Nodes (14): _add_missing_columns(), Base, get_db(), init_db(), _json_default(), Money, _pragma(), Last line of defence for JSON columns: numpy values from OpenCV checks,… (+6 more)

### Community 52 - "Core Models, DB & Auth · jobs.py"
Cohesion: 0.16
Nodes (13): queue_evidence(), enqueue(), pick(), priority_for(), Job, Session, In-process job queue on the `jobs` table. Two lanes: cpu (ingest/OCR, rules)…, Before a gpu job: the GPU guard makes room for the job's model at its planned… (+5 more)

### Community 53 - "PRD: Integrations & Roadmap"
Cohesion: 0.20
Nodes (19): attach_captions(), _band_runs(), _bottom(), Figure, _line_ids(), Figures on PDF pages: the pictures a page carries, and what each one is. A…, The words of a row that the seed words belong to: the seed, grown left and…, Each row of the band that has words over the figure's width: (its run of words,… (+11 more)

### Community 54 - "settle()"
Cohesion: 0.17
Nodes (18): _component(), _conditions(), _dist(), The verdict on one claim: {verdict, observed, why, box, ask}. `desc` is the…, settle(), _by(), _claim(), Photo claims (app/vision/photo_claims.py): text split into claims, and the… (+10 more)

### Community 55 - "Brand Logo"
Cohesion: 0.18
Nodes (19): client(), drain(), fake_chat_json(), make_docx(), make_eml(), png(), fixture, Intake of emails (.eml), spreadsheets (.xlsx, .csv) and Word files (.docx):… (+11 more)

### Community 56 - "Coverage.tsx · Page"
Cohesion: 0.16
Nodes (18): Page, Page images are read lazily: a 600-page document's text work never touches its…, doc_ids(), _family(), image_cover(), _markers(), _norm_head(), profile() (+10 more)

### Community 57 - "Claim Workspace & Overview UI · claim_data.py"
Cohesion: 0.10
Nodes (19): compilerOptions, isolatedModules, jsx, lib, module, moduleResolution, noEmit, resolveJsonModule (+11 more)

### Community 58 - "Seed Data & API Tests · test_api_contract.py"
Cohesion: 0.17
Nodes (20): AI Capability: Entity Resolution, Duplicate Detection (Flag With Evidence, Never Silently Delete), Data Entity: Estimate / Estimate Line, Data Entity: Invoice / Invoice Line, MVP 3 - Cost Review, Potential Leakage, EST-01: Estimate Extraction, EST-02: Version Management (+12 more)

### Community 59 - "api/evidence.py"
Cohesion: 0.20
Nodes (18): check_all(), check_photo(), claim_view(), damage_descriptions(), _name(), photo_evidence(), AIOutput, Document (+10 more)

### Community 60 - "Image Authenticity Checks"
Cohesion: 0.18
Nodes (16): main(), Photo bake-off: run damage analysis on a folder of photos, save box overlays +…, draw_boxes(), main(), Path, Vision CLI for fast prompt/model iteration. python -m app.vision.cli <file>…, image_for_model(), Downscale an image for a VLM call. Returns JPEG bytes and the size sent. (+8 more)

### Community 61 - "ui.tsx · hold()"
Cohesion: 0.17
Nodes (19): enabled(), hold(), lock_path(), _mine(), norm(), Path, The live holder, or None. A stale lock is removed on the way., Hold the lock for one measurement. Re-entrant within a process and for children… (+11 more)

### Community 62 - "ui.tsx · test_gpu_lock.py"
Cohesion: 0.18
Nodes (18): _started(), _answers(), _blocks(), _dead_pid(), lk(), fixture, The machine-wide GPU lock (app/gpu_lock.py): hold and release, stale locks, who…, `fn` must still be waiting after a short while, and finish once `release()`… (+10 more)

### Community 63 - "Document Loading & OCR"
Cohesion: 0.16
Nodes (14): _addr(), Attachment, _content(), html_to_text(), _leaves(), parse(), Parsed, Outlook / RFC 822 emails (.eml): headers, body text, attachments, and a reading… (+6 more)

### Community 64 - "vision/photo_claims.py"
Cohesion: 0.15
Nodes (15): Claim, claims_from_text(), extent_bin(), _labels(), _nearest(), _opposite_disagrees(), _opposite_needed(), _q() (+7 more)

### Community 65 - "ui.tsx · ClaimsList.tsx"
Cohesion: 0.17
Nodes (17): _arg(), load(), main(), Path, Compare a claim processed by the main app (old pipeline) with its replay in…, _ro(), _secs(), _arg() (+9 more)

### Community 66 - "reports.py · word.py"
Cohesion: 0.15
Nodes (17): BUSY_STATES, CHIP, chipOf(), clock(), DOT, GpuChip(), GpuPanel(), HolderRow() (+9 more)

### Community 67 - "PRD: Monetary Calculations"
Cohesion: 0.24
Nodes (8): clean(), font(), Reading copies: emails, sheets and Word files rendered to a plain PDF with a…, Running text, wrapped at word boundaries to the measured page width., (font file, or None for base-14 Helvetica; the Font used to measure text)., Lines onto pages, with a running header and a page footer., Characters of `text` that fit in `room` points, cut at a column bar or a space…, Writer

### Community 68 - "Settlement API & Approvals · get"
Cohesion: 0.14
Nodes (14): _dedupe(), _iou(), Merge what small VLMs repeat, deterministically and without losing anything: 1.…, client(), _jpeg(), login(), fixture, Contract tests for the endpoints the React screens read: response shapes match… (+6 more)

### Community 69 - "reports.py"
Cohesion: 0.15
Nodes (17): health(), get, enabled(), ensure(), _override_on(), planned_layers(), How long a GPU job waits for memory before it runs anyway with Ollama's own…, Every other Ollama model out, with its VRAM released (the provider waits for… (+9 more)

### Community 70 - "row_mentions()"
Cohesion: 0.15
Nodes (17): action_of(), area_key(), area_of_location(), areas_in(), _claims_by_damage(), heading_area(), line_mention(), An inventory row's location column: the area it names, else the location itself… (+9 more)

### Community 71 - "config.py"
Cohesion: 0.16
Nodes (14): client(), _drain(), _found(), _jpeg(), made(), fixture, Photos printed inside PDFs (vision/figures.py, fig-v1): found with their kind…, Qwen3-VL repeated one limitation until the output cap, so the summary after it… (+6 more)

### Community 72 - "Stage Views & Decisions API · BaseModel"
Cohesion: 0.18
Nodes (15): close_app(), CloseApp, gpu_status(), _loopback(), get, post, Request, Session (+7 more)

### Community 73 - "test_evidence.py"
Cohesion: 0.21
Nodes (14): latest(), claim(), fake_model(), _page(), _photo(), _png(), fixture, Photos as evidence (services/evidence.py): photo references in the file's text,… (+6 more)

### Community 74 - "Reports.tsx · facts.py"
Cohesion: 0.24
Nodes (15): corrections_for(), doc_fields(), fields(), output_view(), AIOutput, Document, Session, Read model: effective claim facts = machine value unless a human correction… (+7 more)

### Community 75 - "Evidence & Initial Review UI · segments.py"
Cohesion: 0.20
Nodes (14): analyse(), detect(), main(), Path, Figure eval: photos printed inside PDFs (seed/generate_figures.py) found,…, Rules only: the scores and the (truth, found) pairs., One photo call per matched photo, with the context the pipeline would send…, analyze_photo() (+6 more)

### Community 76 - "Evidence & Initial Review UI"
Cohesion: 0.22
Nodes (12): clip(), _automation_words(), _end(), has_macros(), _pdf_ok(), plain_pdf(), Path, Word files (.docx): the reading copy is made by Microsoft Word when it is… (+4 more)

### Community 77 - "sentence_mentions()"
Cohesion: 0.18
Nodes (15): _component_of(), _listed(), _mask(), _negated(), quantity(), _quantity_of(), The text with the areas blanked out, so "sales floor" is no floor and "first…, The quantity a text gives (the one nearest `near` within `limit` characters,… (+7 more)

### Community 78 - "ui.tsx · app/gpu_lock.py"
Cohesion: 0.19
Nodes (13): alive(), _health(), _lanes_idle(), main_alive(), main_busy(), main_idle(), Machine-wide GPU lock: one measurement at a time on the 4 GB card (11 Nov…, Whether the main app answers on :8000. A slow answer counts as alive; a refused… (+5 more)

### Community 79 - "photo_job()"
Cohesion: 0.23
Nodes (14): _claim_refs(), evidence_job(), _observation(), photo_job(), AIOutput, Job, Session, queue_check() (+6 more)

### Community 80 - "Reports.tsx · coverage.py"
Cohesion: 0.24
Nodes (13): First sentence, cut at a word boundary., short(), build(), category_of(), cause_profile(), clause_groups(), clause_type(), money() (+5 more)

### Community 81 - "Sandbox Photo Upload"
Cohesion: 0.22
Nodes (13): arith_ok(), _d(), grounded_rows(), parse(), parse_cells(), Deterministic table rows from a document's own text lines (estimate and invoice…, One table row, or None. Layout: code | description | qty | unit | price | total…, A wrapped cell sits directly under the line above (within ~1.3 line heights),… (+5 more)

### Community 82 - "runner_probe.py"
Cohesion: 0.21
Nodes (13): gpu_proc_mb(), gpu_used_mb(), main(), med(), page_text(), Runner memory probe (19 Nov 2026, plan step 1a): does Ollama's model runner…, (dedicated, shared) GPU memory of one process, from Windows' GPU Process Memory…, The runner's prompt-cache lines in Ollama's server log written since `since`:… (+5 more)

### Community 83 - "Claim Intake UI"
Cohesion: 0.20
Nodes (14): Bluepond.ai, Internally Consistent End-to-End Sample Claim Before UAT, David Carter (Sample Adjuster), Property Claim Review & Settlement PRD v1.0, Prototype Issue: Estimate Line Items Do Not Sum to the Displayed RCV, Prototype Issue: Leakage Category Exclusivity and Amount Basis, Prototype Issue: Sample UI Dates Must Not Be Used as Real Dates, Nine-Screen Reference UI Board (Figure A1) (+6 more)

### Community 84 - "pipeline.py · long.py"
Cohesion: 0.23
Nodes (13): Append-Only Audit Trail, Role-Based Access Control (RBAC), Report: Audit/Export, SET-03: Decision Capture, WRK-06: Activity Timeline, Risk: Sensitive Claim Data Exposure, Auditor / Read-only Reviewer, Claims Handler (+5 more)

### Community 85 - "_join()"
Cohesion: 0.18
Nodes (12): _match(), _aligned(), crop(), _inter(), _iou(), _join(), Tiles of one picture (strips a scanner or PDF writer cut it into) and stacked…, The figure as the page shows it (JPEG): at the picture's own resolution when… (+4 more)

### Community 86 - "eval/descriptions.py"
Cohesion: 0.27
Nodes (10): found_differences(), _lines(), main(), _matches(), mentions_of(), Cross-document description eval (plan step 3d): one claim file written out as…, What services/descriptions.collect reads from the database, read from the…, As descriptions.build shows them: each difference once, on its area's card or… (+2 more)

### Community 87 - "eval/photo_claims.py"
Cohesion: 0.31
Nodes (10): claims_of(), _damage_true(), label(), main(), Photo-claim eval (photo-v4): does the photo check confirm what the text truly…, True or false for the photo's truth; None when the truth says nothing about it…, A photo's claims from all its texts, each once: (claim, label, index of the…, run() (+2 more)

### Community 88 - "ui.tsx · services/settlement.py"
Cohesion: 0.36
Nodes (10): Payment, best_match(), build(), fval(), invoices(), payment_evidence(), Session, Invoices & financial validation (PRD 5.8, FIN-01..08, AC-042..047). Invoice… (+2 more)

### Community 89 - "Reports.tsx · generate_long.py"
Cohesion: 0.42
Nodes (10): build(), email_page(), main(), _page(), photo_pages(), policy_forms(), Document, Long synthetic files for the splitting eval (seed/out/LONG), and the documents… (+2 more)

### Community 90 - "Stage Views & Decisions API · services/auth.py"
Cohesion: 0.22
Nodes (7): check_password(), current_user(), hash_password(), Request, Session, Demo auth: PBKDF2 passwords, JWT in an httpOnly cookie (so page images load…, require()

### Community 91 - "rules/evidence.py"
Cohesion: 0.31
Nodes (9): cross_doc(), _photo_name(), Document, Session, Evidence rules (plan step 3, 19 Nov 2026): review signals from the photo checks…, run(), text_photo(), asserted_text() (+1 more)

### Community 92 - "ui.tsx · replay_claim.py"
Cohesion: 0.33
Nodes (6): Api, _arg(), main(), _password(), Replay a claim's files through THIS worktree's server, as a new claim, and time…, _replay()

### Community 93 - "test_scan_figures.py"
Cohesion: 0.36
Nodes (9): _items(), _lines(), _photo(), Photos printed on scanned sheets (vision/scan_figures.py, scan-v1): the pixel…, test_a_grid_takes_the_row_below_and_body_text_beside_a_photo_is_no_caption(), test_a_sheet_photo_is_filed_with_how_it_was_found(), test_picture_share_counts_pictures_not_paper_or_text(), test_the_photo_sheet_captions_come_from_the_block_right_of_each_photo() (+1 more)

### Community 94 - "Coverage.tsx · Coverage.tsx · _Db"
Cohesion: 0.36
Nodes (7): Verdict, _Db, _lane(), test_a_failing_guard_never_fails_the_job(), test_a_gpu_job_waits_with_its_reason_then_runs_with_a_fresh_start(), test_a_stopping_server_leaves_the_waiting_job_for_the_next_start(), test_jobs_without_a_model_or_with_the_guard_off_go_straight_on()

### Community 95 - "Adjuster & Coverage Rules · AIOutput · Line"
Cohesion: 0.31
Nodes (8): kind_of(), client(), drain(), fake_chat_json(), login(), fixture, End-to-end API + pipeline test with a fake model (no GPU): upload -> ingest ->…, test_flow()

### Community 96 - "scans.py"
Cohesion: 0.39
Nodes (7): main(), _norm(), Path, Scan-figure eval: photos printed on scanned sheets…, run(), similarity(), test_photos_on_scanned_sheets_are_found_and_captioned()

### Community 97 - "Group"
Cohesion: 0.32
Nodes (3): Group, One picture: its first copy (checked), the other copies, the numbers it carries…, The claims to check on `doc_id` (the first copy: every copy's texts; a crop:…

### Community 98 - "page_mentions()"
Cohesion: 0.33
Nodes (7): Context, page_mentions(), What a sentence leaves for the next one in its paragraph: the area it named,…, Mentions of a text (a caption, or a page's text): a sentence passes its area,…, The mentions of one page's lines (a report page): sentence by sentence, each…, sentences(), text_mentions()

### Community 99 - "reports.py · card()"
Cohesion: 0.29
Nodes (7): card(), free_for_model(), ollama_ps(), Total, used and free MB from nvidia-smi, or None (no NVIDIA driver, or the card…, What the card would have free with every Ollama model unloaded: total minus…, Free MB once a closed app's memory is released (polled briefly)., _settle()

### Community 100 - "ui.tsx · main()"
Cohesion: 0.47
Nodes (5): main(), _opt(), The machine-wide GPU lock from the command line (the lock itself is…, The program to start. On Windows a relative path like .venv/Scripts/python…, _resolve()

### Community 101 - "sandbox_photos.py"
Cohesion: 0.50
Nodes (5): need_mb(), need_steps(), (MB for the planned placement, MB for the lowest forced step), margins…, VRAM the model's planned placement needs (GPU_LAYERS first step plus the…, test_need_steps()

### Community 102 - "State"
Cohesion: 0.40
Nodes (5): _set(), State, fresh_guard(), fixture, Guard on, a clean state, the test ladder, and nothing slow or real underneath.

### Community 103 - "placements()"
Cohesion: 0.50
Nodes (5): placements(), Box, Top to bottom by rows (boxes that overlap vertically by half share a row), left…, The page's picture boxes (0-1), joined, without logos and icons, in reading…, _reading_order()

### Community 104 - "fetch_layout_model.py"
Cohesion: 0.50
Nodes (4): main(), Path, Fetch the layout model that finds photos on scanned sheets…, sha256()

### Community 105 - "Deterministic Table Parsing · _Resp"
Cohesion: 0.60
Nodes (4): BRAND, join(), Logo(), PondMark()

### Community 106 - "models.py · col_letter()"
Cohesion: 0.50
Nodes (3): col_letter(), The cells read on one sheet row in A1 notation, e.g. SOV!A5:K5 (the name quoted…, A 0-based column index as its letters: 0 -> A, 25 -> Z, 26 -> AA.

### Community 107 - "Seed Data & API Tests"
Cohesion: 0.50
Nodes (3): ok(), Sandbox only: make the reviewer decisions that come before settlement on the…, Response

### Community 108 - "Seed Data & API Tests · User"
Cohesion: 0.50
Nodes (3): git, deploymentEnabled, $schema

### Community 109 - "Approval"
Cohesion: 0.67
Nodes (3): parse_counters(), `pid_N_luid_X_phys_0=bytes` lines -> {pid: MB} on one adapter. A laptop lists…, test_counters_are_read_on_the_nvidia_adapter()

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
- **172 isolated node(s):** `Item`, `Sec`, `ToastT`, `Variant`, `Form` (+167 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **37 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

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
- **Why does `Writer` connect `PRD: Monetary Calculations` to `Evidence & Initial Review UI`, `models.py`, `Document Loading & OCR`?**
  _High betweenness centrality (0.009) - this node is a cross-community bridge._
- **Why does `Machine` connect `Coverage.tsx · Coverage.tsx` to `reports.py`?**
  _High betweenness centrality (0.008) - this node is a cross-community bridge._
- **Are the 30 inferred relationships involving `DocContent` (e.g. with `_sets()` and `enqueue_classify()`) actually correct?**
  _`DocContent` has 30 INFERRED edges - model-reasoned connections that need verification._