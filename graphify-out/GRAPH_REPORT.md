# Graph Report - sumaiya_proj  (2026-11-11)

## Corpus Check
- 136 files · ~150,668 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 2169 nodes · 5520 edges · 114 communities (88 shown, 26 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 387 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- api/settlement.py
- app/gpu_lock.py
- Reports.tsx
- Core Models, DB & Auth
- Dashboard.tsx
- PRD: Settlement, Approval & Closure
- test_segment.py
- ui.tsx
- Documents API
- Claim Workspace & Overview UI
- Frontend Dependencies
- Adjuster & Coverage Rules
- Financials.tsx
- Review Actions & Documents UI
- PRD: Intake & Non-Functional
- report.py
- Stage Views & Decisions API
- Estimate & Financials Screens
- Coverage.tsx
- Coverage.tsx · Coverage.tsx
- Seed Data & API Tests · claim_data.py
- Extraction Grounding Checks
- main.py
- models.py
- Settlement Screen
- Deterministic Table Parsing
- Property Claim Review & Settlement Application
- Vision Tasks & CLI
- Adjuster & Coverage Rules · AIOutput
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)
- PRD: Integrations & Roadmap
- Photo Analysis
- Seed Data & API Tests · test_api_contract.py
- PRD: Workflow & Status Model
- estimate.py
- Adjuster & Coverage Screens
- Claims API & Stage Sign-off
- ui.tsx · services/settlement.py
- now()
- reports.py
- ollama.py
- PRD: Estimate & Invoice Validation
- api.ts
- estimate.py · stages.py
- pipeline.py
- Image Authenticity Checks
- PRD: Security, RBAC & Audit
- config.py
- refresh()
- Claim Workspace & Overview UI · claim_data.py
- Ollama Provider
- Document Loading & OCR
- PRD: Monetary Calculations
- ui.tsx · Dashboard.tsx
- reports.py · Writer
- Brand Logo
- reports.py · word.py
- Evidence & Initial Review UI
- Sandbox Demo Prep
- Settlement API & Approvals
- Evidence & Initial Review UI · segments.py
- Sandbox Photo Upload
- Settlement API & Approvals · get
- frontend
- pipeline.py · long.py
- Stage Views & Decisions API · BaseModel
- Photo Analysis · money.py
- Stage Views & Decisions API · post
- App Package
- Claim Intake UI
- ui.tsx · Layout.tsx
- ui.tsx · ClaimsList.tsx
- Adjuster & Coverage Rules · AIOutput · Line
- Core Models, DB & Auth · api/__init__.py
- models.py · schemas.py
- run()
- Claim Report & Pack
- Logo.tsx
- sandbox_demo_prep.py
- TypeScript Config
- Deterministic Table Parsing · _Resp
- sandbox_photos.py
- Approval
- Seed Data & API Tests
- Seed Data & API Tests · User
- patch
- User
- User · User
- Core Models, DB & Auth · User
- BaseModel
- post
- User · User
- Review Actions & Documents UI · User
- User · User
- User · User
- User · User
- Evidence & Initial Review UI · User
- Path
- Vision Tasks & CLI · Claim
- Image Authenticity Checks · fixture
- get
- Vision Tasks & CLI · Parsed
- Request
- Response
- Image Authenticity Checks · skipif
- User · User

## God Nodes (most connected - your core abstractions)
1. `cx()` - 60 edges
2. `money()` - 41 edges
3. `ts` - 40 edges
4. `vars()` - 36 edges
5. `record()` - 32 edges
6. `j()` - 29 edges
7. `Document` - 26 edges
8. `Claim` - 25 edges
9. `api` - 25 edges
10. `get_claim()` - 24 edges

## Surprising Connections (you probably didn't know these)
- `claim_jobs()` --uses--> `Job`  [INFERRED]
  backend/app/api/claims.py → backend/app/models.py
- `complete_stage()` --uses--> `Job`  [INFERRED]
  backend/app/api/claims.py → backend/app/models.py
- `process()` --uses--> `Job`  [INFERRED]
  backend/seed/seed.py → backend/app/models.py
- `enqueue_classify()` --uses--> `DocContent`  [INFERRED]
  backend/app/services/pipeline.py → backend/app/vision/document.py
- `complete_stage()` --uses--> `AIOutput`  [INFERRED]
  backend/app/api/claims.py → backend/app/models.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Decision Architecture: AI Proposes, Rules Validate, People Decide** — prd_principle_ai_proposes_rules_validate_people_decide, prd_ai_services, prd_business_rule_catalogue, prd_hitl_review [EXTRACTED 1.00]
- **Nine-Screen End-to-End Claim Workflow (Dashboard Through Settlement and Closure)** — prd_screen_claims_dashboard, prd_screen_claim_intake, prd_screen_claim_workspace, prd_screen_initial_claim_review, prd_screen_policy_coverage_review, prd_screen_adjuster_findings_review, prd_screen_estimate_analysis, prd_screen_invoices_financial_validation, prd_screen_settlement_approval_closure [EXTRACTED 1.00]
- **Settlement Calculation Components (RCV/ACV, Depreciation, Deductible, Prior Payments, Adjustments to Net Settlement)** — prd_rcv, prd_depreciation, prd_acv, prd_deductible, prd_prior_payments, prd_financial_adjustments, prd_net_settlement_consideration, prd_entity_settlement_recommendation [EXTRACTED 1.00]

## Communities (114 total, 26 thin omitted)

### Community 0 - "api/settlement.py"
Cohesion: 0.05
Nodes (68): Financials, Settlement, date(), dateTime(), money(), todayIso(), usePhotos(), CauseTerm() (+60 more)

### Community 1 - "app/gpu_lock.py"
Cohesion: 0.06
Nodes (63): alive(), Busy, enabled(), hold(), lock_path(), main_alive(), main_busy(), _mine() (+55 more)

### Community 2 - "Reports.tsx"
Cohesion: 0.06
Nodes (48): ClaimLayout, Documents, DocumentView, Estimate, InitialReview, Photos, LOSS_ICONS, LossType() (+40 more)

### Community 3 - "Core Models, DB & Auth"
Cohesion: 0.09
Nodes (67): AuditEvent, get_claim(), _amount(), approval_view(), ApprovalIn, by_status(), calc_view(), calculate() (+59 more)

### Community 4 - "Dashboard.tsx"
Cohesion: 0.06
Nodes (44): api, ApiError, ClaimsList, Dashboard, AuthProvider(), AuthState, Ctx, fetchMe() (+36 more)

### Community 5 - "PRD: Settlement, Approval & Closure"
Cohesion: 0.04
Nodes (54): compactUsd, copyText(), EmailCard(), INACTIVE, PARTS, short(), SovCard(), SovLinks() (+46 more)

### Community 6 - "test_segment.py"
Cohesion: 0.07
Nodes (49): doc_ids(), _family(), _markers(), _norm_head(), PageProfile, profile(), profile_page(), DocContent (+41 more)

### Community 7 - "ui.tsx"
Cohesion: 0.07
Nodes (43): Intake, Placeholder, ACCEPT, Dropzone(), usePresence(), ActionBar(), Avatar(), Card() (+35 more)

### Community 8 - "Documents API"
Cohesion: 0.07
Nodes (38): _add_missing_columns(), Base, get_db(), init_db(), _json_default(), new_id(), _pragma(), Last line of defence for JSON columns: numpy values from OpenCV checks,… (+30 more)

### Community 9 - "Claim Workspace & Overview UI"
Cohesion: 0.06
Nodes (33): _gps(), hamming(), _km(), metadata(), date, Photo metadata and quality signals (no model). Authenticity signals are review…, signals(), client() (+25 more)

### Community 10 - "Frontend Dependencies"
Cohesion: 0.13
Nodes (40): build_pack(), build_report(), cell(), _dump(), _h(), money(), Claim, Path (+32 more)

### Community 11 - "Adjuster & Coverage Rules"
Cohesion: 0.05
Nodes (41): @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, dependencies, @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, lucide-react (+33 more)

### Community 12 - "Financials.tsx"
Cohesion: 0.09
Nodes (36): Reports, BarList(), CountUp(), Donut(), join(), played, prefersReducedMotion(), Ring() (+28 more)

### Community 13 - "Review Actions & Documents UI"
Cohesion: 0.18
Nodes (37): activity(), audit_view(), c_locked(), claim_jobs(), ClaimIn, ClaimPatch, complete_stage(), create_claim() (+29 more)

### Community 14 - "PRD: Intake & Non-Functional"
Cohesion: 0.15
Nodes (34): AIOutput, Document, Job, A page range of its parent's file: no bytes or pages of its own., PRD 6.1 AI output contract., handler(), classify_job(), _cls_output() (+26 more)

### Community 15 - "report.py"
Cohesion: 0.10
Nodes (34): Amt(), CategoryBreakdown(), FLAG, FlagChip(), ReadMethod(), Signed(), vars(), FindingActions() (+26 more)

### Community 16 - "Stage Views & Decisions API"
Cohesion: 0.12
Nodes (31): amount(), _cell(), _cents(), col_letter(), _column(), detect_sov(), find_sov(), _is_sov() (+23 more)

### Community 17 - "Estimate & Financials Screens"
Cohesion: 0.10
Nodes (35): AC-056: Documents Uploaded, Validated, Classified and Linked to the Correct Claim, AC-059: Coverage, Estimate, Invoice and Financial Findings Are Evidence-Linked and Reviewable, AC-060: Financial Amounts Reproducible From Stored Inputs and Rule Versions, AC-061: Exceptions Can Be Assigned, Dispositioned, Waived and Audited, AC-062: Settlement Approval Follows Authority and Segregation-of-Duties Controls, AC-064: Final Claim Pack Holds Documents, Calculations, Exceptions, Approvals and Payment History, Configurable Approval Authority Limits and Delegation, Authorised Override or Waiver With Recorded Reason (+27 more)

### Community 18 - "Coverage.tsx"
Cohesion: 0.08
Nodes (27): Adjuster, DecisionControl(), DecisionOption, OUTCOME, OutcomeIcon(), outcomeTone(), StageTitle(), TONE_ON (+19 more)

### Community 19 - "Coverage.tsx · Coverage.tsx"
Cohesion: 0.09
Nodes (30): Coverage, circle(), DONE, isWaiting(), SHORT, StageTracker(), stageWord(), statusColor() (+22 more)

### Community 20 - "Seed Data & API Tests · claim_data.py"
Cohesion: 0.10
Nodes (28): Overview, foldRulePasses(), isActive(), JOB_LABEL, JobsBanner(), JobsList(), progressOf(), useJobs() (+20 more)

### Community 21 - "Extraction Grounding Checks"
Cohesion: 0.11
Nodes (33): AI Capability: OCR and Extraction, Claim Data Model and Traceability, Date of Loss, Policy Deductible, Data Entity: Adjuster Report, Data Entity: Claim (Canonical Claim Record), Data Entity: Coverage Assessment, Data Entity: Damage Item (+25 more)

### Community 22 - "main.py"
Cohesion: 0.09
Nodes (28): api_route, demo_users(), Login, logout(), me(), BaseModel, get, post (+20 more)

### Community 23 - "models.py"
Cohesion: 0.13
Nodes (31): Call, _after_cutoff(), _arith(), _call(), _cell(), _check_field(), _cross_checks(), extract() (+23 more)

### Community 24 - "Settlement Screen"
Cohesion: 0.09
Nodes (31): AC-063: Payment and Closure Statuses Based on Confirmed Evidence, Claim Status: Payment Processing, Claim Status: Settled, Open Decision: Required Document Formats, Open Decision: Payment Initiation vs External Payment Recording, Open Decision: Approved Pricing Source and Regions, Open Decision: Retention and Compliance Obligations, Open Decision: Service Levels (SLAs) (+23 more)

### Community 25 - "Deterministic Table Parsing"
Cohesion: 0.14
Nodes (25): OllamaProvider, 4 GB GPU: unload every other model so the requested one gets all of the VRAM., doc(), _estimate(), _fake_cls(), _filler(), _lm(), page() (+17 more)

### Community 26 - "Property Claim Review & Settlement Application"
Cohesion: 0.11
Nodes (30): AI Capability: Entity Resolution, AI Capability: Exception Detection, Business Rule Catalogue (Configurable Rule Groups), Duplicate Detection (Flag With Evidence, Never Silently Delete), Data Entity: Estimate / Estimate Line, Data Entity: Invoice / Invoice Line, Success Measure: Exception Usefulness, MVP 3 - Cost Review (+22 more)

### Community 27 - "Vision Tasks & CLI"
Cohesion: 0.12
Nodes (27): _cell_refs(), dedupe_pool(), file_attachments(), looks_like_email(), _parts_sum(), Claim, Decimal, Document (+19 more)

### Community 28 - "Adjuster & Coverage Rules · AIOutput"
Cohesion: 0.14
Nodes (26): to_line(), canonical(), dates_in(), fuzzy_contains(), id_match(), _id_tokens(), _idn(), is_deduction() (+18 more)

### Community 29 - "Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)"
Cohesion: 0.10
Nodes (29): API Design Principles, Asynchronous Jobs and Webhooks, Correlation IDs and Trace Context, Open Decision: Intake Channels in Release 1, Desktop-First Responsive Enterprise Web Application, Data Entity: Audit Event, Data Entity: Document, Idempotency Keys (Claim Creation, Document Upload, Payment Initiation) (+21 more)

### Community 30 - "PRD: Integrations & Roadmap"
Cohesion: 0.13
Nodes (26): COMPARE_LABEL, CompareTable(), DISP_LABEL, DispMode, FieldTable(), LEAKAGE, OriginChip(), OUTCOME (+18 more)

### Community 31 - "Photo Analysis"
Cohesion: 0.15
Nodes (25): Unit-price reference for estimate rate checks (PRD 5.7 EST-04, AC-040). DEMO…, reference_for(), action(), acv_share(), build(), delta(), flags(), hrefs() (+17 more)

### Community 32 - "Seed Data & API Tests · test_api_contract.py"
Cohesion: 0.16
Nodes (25): build(), _cats(), compare_cause(), compare_circumstances(), compare_location(), compare_scope(), _gradual_only(), is_pre_existing() (+17 more)

### Community 33 - "PRD: Workflow & Status Model"
Cohesion: 0.09
Nodes (27): AI Capability: Document Classification, AI Capability: Image Analysis, Cause of Loss, AI Guardrail: Mandatory Review for Low Confidence, Conflicts, Ambiguity and High Impact, AI Guardrail: No Invented Facts (Explicit Not Found / Needs Review States), AI Guardrail: Segmented Performance Evaluation and Drift Monitoring, Human-in-the-Loop (HITL) Review, Document AI / OCR Service (+19 more)

### Community 34 - "estimate.py"
Cohesion: 0.15
Nodes (25): _ai(), audit_csv(), _dec(), _evals(), _event_view(), _exceptions(), _files(), _hours() (+17 more)

### Community 35 - "Adjuster & Coverage Screens"
Cohesion: 0.17
Nodes (24): correct_type(), doc_view(), _file(), get_doc(), _latest_cls(), list_docs(), original(), page_image() (+16 more)

### Community 36 - "Claims API & Stage Sign-off"
Cohesion: 0.15
Nodes (23): group_rows(), _image_ocr(), load(), load_image(), load_pdf(), _ocr_engine(), ocr_fix(), ocr_items() (+15 more)

### Community 37 - "ui.tsx · services/settlement.py"
Cohesion: 0.17
Nodes (23): adjustments(), approvers(), authority_rule(), candidates(), chain_for(), compute(), exceptions(), fingerprint() (+15 more)

### Community 38 - "now()"
Cohesion: 0.12
Nodes (24): AC-057: Extracted Data Editable While Machine Output and Evidence Are Retained, AI Capability: Estimate/Invoice Comparison, AI Governance, AI Capability: AI Insights Assistant, AI Output Contract, AI Capability: Policy Clause Retrieval, AI Services (Shared Capabilities, Not an Autonomous Decision-Maker), AI Capability: Summarisation (+16 more)

### Community 39 - "reports.py"
Cohesion: 0.14
Nodes (18): _addr(), Attachment, _content(), html_to_text(), _leaves(), parse(), Parsed, Outlook / RFC 822 emails (.eml): headers, body text, attachments, and a reading… (+10 more)

### Community 40 - "ollama.py"
Cohesion: 0.12
Nodes (16): call_stats(), _nvidia_smi(), _partial_array(), ProviderError, RuntimeError, Local model provider (Ollama). One GPU lane: calls are serialised process-wide…, From /api/show, cached. Ollama answers 400 when `think` is sent to a model…, What is loaded and how much of it sits in VRAM. `degraded` means layers that… (+8 more)

### Community 41 - "PRD: Estimate & Invoice Validation"
Cohesion: 0.14
Nodes (13): enqueue(), pick(), priority_for(), Session, In-process job queue on the `jobs` table. Two lanes: cpu (ingest/OCR, rules)…, Run the next queued job of a lane in this thread. False when there was none., Run queued jobs in the calling thread until none is left (the hosted demo has…, What the GPU must hold for this job: the model and whether its calls carry… (+5 more)

### Community 42 - "api.ts"
Cohesion: 0.13
Nodes (22): AC-055: Create a Claim and Locate It by Claim ID, AC-058: Parallel Stage Processing With Configured Dependencies, Claim ID (Shared Claim Identifier), Assignment-Based Claim-Level Access Scopes, Claim-Level Status Model, Claim Status: Pending Approval, End-to-End Claim Workflow (Nine Steps), Success Measure: Workflow Reliability (+14 more)

### Community 43 - "estimate.py · stages.py"
Cohesion: 0.21
Nodes (20): accept_proposals(), AcceptIn, adjuster_review(), coverage_review(), decision_view(), DecisionIn, decisions_for(), _fields() (+12 more)

### Community 44 - "pipeline.py"
Cohesion: 0.19
Nodes (18): main(), Photo bake-off: run damage analysis on a folder of photos, save box overlays +…, draw_boxes(), main(), Path, Vision CLI for fast prompt/model iteration. python -m app.vision.cli <file>…, classify(), family_counts() (+10 more)

### Community 45 - "Image Authenticity Checks"
Cohesion: 0.17
Nodes (18): Readers for files that are not PDFs or images: emails (.eml), spreadsheets…, client(), drain(), fake_chat_json(), make_docx(), make_eml(), png(), fixture (+10 more)

### Community 46 - "PRD: Security, RBAC & Audit"
Cohesion: 0.18
Nodes (20): _budget(), _chars(), clause_pages(), field_pages(), _hits(), home_pages(), is_table_page(), label_pages() (+12 more)

### Community 47 - "config.py"
Cohesion: 0.13
Nodes (14): _layers(), App settings, loaded from backend/.env (no extra dependency)., Hosted demo cold start: copy the bundled database and files into the writable…, GPU_LAYERS="qwen3.5:4b=33:3900/32:2800,qwen3:4b-instruct-2507-q4_K_M=37:3250"…, Settings, _unpack_bundle(), calibrate(), image() (+6 more)

### Community 48 - "refresh()"
Cohesion: 0.17
Nodes (18): approvals_for(), derive_claim_status(), doc_counts(), ensure_stages(), next_action(), Approval, Claim, Document (+10 more)

### Community 49 - "Claim Workspace & Overview UI · claim_data.py"
Cohesion: 0.19
Nodes (13): Build backend/demo_bundle: the database and files the hosted (Vercel) demo…, estimate_totals(), _estimate_v1_lines(), _estimate_v2_lines(), _inv(), InvLine, invoice_total(), leakage() (+5 more)

### Community 50 - "Ollama Provider"
Cohesion: 0.10
Nodes (19): compilerOptions, isolatedModules, jsx, lib, module, moduleResolution, noEmit, resolveJsonModule (+11 more)

### Community 51 - "Document Loading & OCR"
Cohesion: 0.14
Nodes (20): Actual Cash Value (ACV), Claim Exposure (Current Exposure), Decimal Arithmetic for Financial Values (No Binary Floating-Point), Open Decision: Geography, Currency, Language and Date Conventions, Open Decision: Settlement Methodology and Calculation Order, Depreciation (Recoverable and Non-Recoverable), Deterministic Calculation Service for Money Arithmetic, Financial Adjustments (+12 more)

### Community 52 - "PRD: Monetary Calculations"
Cohesion: 0.17
Nodes (17): _arg(), load(), main(), Path, Compare a claim processed by the main app (old pipeline) with its replay in…, _ro(), _secs(), _arg() (+9 more)

### Community 53 - "ui.tsx · Dashboard.tsx"
Cohesion: 0.21
Nodes (17): initial_review(), insights(), _label(), photos(), BaseModel, get, post, Session (+9 more)

### Community 54 - "reports.py · Writer"
Cohesion: 0.24
Nodes (8): clean(), font(), Reading copies: emails, sheets and Word files rendered to a plain PDF with a…, Running text, wrapped at word boundaries to the measured page width., (font file, or None for base-14 Helvetica; the Font used to measure text)., Lines onto pages, with a running header and a page footer., Characters of `text` that fit in `room` points, cut at a column bar or a space…, Writer

### Community 55 - "Brand Logo"
Cohesion: 0.24
Nodes (17): corrections_for(), doc_fields(), docs_of(), fields(), output_view(), AIOutput, Document, Session (+9 more)

### Community 56 - "reports.py · word.py"
Cohesion: 0.19
Nodes (14): clip(), _automation_words(), blocks(), _end(), has_macros(), _pdf_ok(), plain_pdf(), Path (+6 more)

### Community 57 - "Evidence & Initial Review UI"
Cohesion: 0.22
Nodes (15): children(), file_doc(), first_page(), is_active(), ordered(), page_of(), pages_of(), Document (+7 more)

### Community 58 - "Sandbox Demo Prep"
Cohesion: 0.20
Nodes (14): DocContent, arith_ok(), _d(), grounded_rows(), parse(), parse_cells(), Deterministic table rows from a document's own text lines (estimate and invoice…, One table row, or None. Layout: code | description | qty | unit | price | total… (+6 more)

### Community 59 - "Settlement API & Approvals"
Cohesion: 0.22
Nodes (13): First sentence, cut at a word boundary., short(), build(), category_of(), cause_profile(), clause_groups(), clause_type(), money() (+5 more)

### Community 60 - "Evidence & Initial Review UI · segments.py"
Cohesion: 0.27
Nodes (14): create_children(), duplicate_of(), _jac(), _ocr_in(), page_sets(), Document, Session, Child documents over page ranges of a long file (segment-v1): creating them,… (+6 more)

### Community 61 - "Sandbox Photo Upload"
Cohesion: 0.21
Nodes (14): boxStyle(), cellLabel(), Ctx, docOf(), EvidenceDrawer(), EvidenceProvider(), EvidenceReq, SourceButton() (+6 more)

### Community 62 - "Settlement API & Approvals · get"
Cohesion: 0.20
Nodes (14): Bluepond.ai, Internally Consistent End-to-End Sample Claim Before UAT, David Carter (Sample Adjuster), Property Claim Review & Settlement PRD v1.0, Prototype Issue: Estimate Line Items Do Not Sum to the Displayed RCV, Prototype Issue: Leakage Category Exclusivity and Amount Basis, Prototype Issue: Sample UI Dates Must Not Be Used as Real Dates, Nine-Screen Reference UI Board (Figure A1) (+6 more)

### Community 63 - "frontend"
Cohesion: 0.14
Nodes (13): entrypoint, framework, root, buildCommand, framework, outputDirectory, rewrites, root (+5 more)

### Community 64 - "pipeline.py · long.py"
Cohesion: 0.32
Nodes (11): main(), DocContent, Long-file eval (--set long): are the documents inside long files found, and…, _score_fields(), _sets(), _sub(), main(), match_rows() (+3 more)

### Community 65 - "Stage Views & Decisions API · BaseModel"
Cohesion: 0.23
Nodes (13): Append-Only Audit Trail, Role-Based Access Control (RBAC), Report: Audit/Export, SET-03: Decision Capture, WRK-06: Activity Timeline, Risk: Sensitive Claim Data Exposure, Auditor / Read-only Reviewer, Claims Handler (+5 more)

### Community 66 - "Photo Analysis · money.py"
Cohesion: 0.24
Nodes (9): Money, Decimal stored as exact text (SQLite has no decimal type). Never float., fmt(), Decimal, q(), RS-DEMO-1 money rule: Decimal only, two places, rounded half up. The rounding…, Display text for notes and reports, e.g. $172,052.00 or -$1,500.00. Never…, usd() (+1 more)

### Community 67 - "Stage Views & Decisions API · post"
Cohesion: 0.38
Nodes (10): best_match(), build(), fval(), invoices(), payment_evidence(), Claim, Session, Invoices & financial validation (PRD 5.8, FIN-01..08, AC-042..047). Invoice… (+2 more)

### Community 68 - "App Package"
Cohesion: 0.35
Nodes (10): completeness(), _days(), duplicate_candidates(), Claim, date, Session, Initial claim review rules (PRD 5.4): FNOL validations, document completeness,…, _refs() (+2 more)

### Community 69 - "Claim Intake UI"
Cohesion: 0.29
Nodes (10): image_for_model(), Downscale an image for a VLM call. Returns JPEG bytes and the size sent., analyze_photo(), box_format(), _dedupe(), _iou(), Damage photo analysis: visible components and damage with boxes, severity and…, Merge what small VLMs repeat, deterministically and without losing anything: 1.… (+2 more)

### Community 70 - "ui.tsx · Layout.tsx"
Cohesion: 0.42
Nodes (10): build(), email_page(), main(), _page(), photo_pages(), policy_forms(), Document, Long synthetic files for the splitting eval (seed/out/LONG), and the documents… (+2 more)

### Community 71 - "ui.tsx · ClaimsList.tsx"
Cohesion: 0.27
Nodes (6): finding_id(), FindingSink, Session, Deterministic rule catalogue (ruleset RS-DEMO-1). Rules turn facts into…, Stable id of the finding a rule raises for (claim, code, key); screens use it…, run_all()

### Community 72 - "Adjuster & Coverage Rules · AIOutput · Line"
Cohesion: 0.36
Nodes (6): Line, Return {status, match, lines, refs, ocr_conf}. status:…, _result(), _union(), verify(), Line

### Community 73 - "Core Models, DB & Auth · api/__init__.py"
Cohesion: 0.39
Nodes (8): active_jobs(), copy(), main(), Keep a copy of the processed demo database and put it back after a rehearsal.…, SQLite online backup: a consistent copy that includes pages still in the WAL…, server_up(), summary(), Path

### Community 74 - "models.py · schemas.py"
Cohesion: 0.36
Nodes (7): extraction_schema(), field_schema(), Document classes (PRD 6) and the fields/tables extracted from each. Field kinds…, One object per call: the requested fields (all of the type's fields when…, EXTRACT_SPARSE: only the fields a page group prints, as a list, so a group that…, sparse_schema(), _table_schema()

### Community 75 - "run()"
Cohesion: 0.36
Nodes (7): Path, skipif, Hosted (Vercel) demo mode: config.HOSTED_DEMO. Each check runs in a fresh…, run(), test_hosted_demo_refuses_to_start_without_a_secret(), test_hosted_demo_serves_the_bundle_read_only(), CompletedProcess

### Community 76 - "Claim Report & Pack"
Cohesion: 0.47
Nodes (5): abs_path(), derived_path(), Path, Originals are immutable and content-addressed (sha256); derived page images…, save_original()

### Community 77 - "Logo.tsx"
Cohesion: 0.60
Nodes (4): BRAND, join(), Logo(), PondMark()

### Community 78 - "sandbox_demo_prep.py"
Cohesion: 0.50
Nodes (3): ok(), Response, Sandbox only: make the reviewer decisions that come before settlement on the…

### Community 79 - "TypeScript Config"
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
- **166 isolated node(s):** `ReconFilter`, `Tab`, `Decision`, `PayStatus`, `ToastT` (+161 more)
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
- **Why does `record()` connect `Core Models, DB & Auth` to `Documents API`, `Review Actions & Documents UI`, `PRD: Intake & Non-Functional`, `main.py`, `Vision Tasks & CLI`, `Evidence & Initial Review UI · segments.py`?**
  _High betweenness centrality (0.017) - this node is a cross-community bridge._
- **Why does `OllamaProvider` connect `Deterministic Table Parsing` to `ollama.py`?**
  _High betweenness centrality (0.009) - this node is a cross-community bridge._
- **Why does `enqueue()` connect `PRD: Estimate & Invoice Validation` to `Vision Tasks & CLI`, `main.py`, `PRD: Intake & Non-Functional`?**
  _High betweenness centrality (0.007) - this node is a cross-community bridge._