# Graph Report - infallible-nobel-411697  (2026-11-14)

## Corpus Check
- 145 files · ~171,895 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 2442 nodes · 6171 edges · 122 communities (96 shown, 26 thin omitted)
- Extraction: 93% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 401 edges (avg confidence: 0.9)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- report.py · report.py
- Estimate & Financials Screens
- app/gpu_lock.py
- vision/figures.py
- api/settlement.py
- cx()
- Financials.tsx
- reports.py
- models.py
- Coverage.tsx
- extract.py
- review.tsx
- test_segment.py
- App.tsx
- Coverage.tsx · Adjuster.tsx
- ClaimLayout.tsx
- Frontend Dependencies
- DocumentView.tsx
- Claim
- test_phase1.py
- pipeline.py
- test_gpu_guard.py
- intake.py
- sheets.py
- ClaimLayout.tsx · ClaimLayout.tsx
- PRD: Settlement, Approval & Closure
- Reports.tsx
- PRD: Review Screens & Data Model
- Extraction Grounding Checks
- PRD: Integrations & Roadmap
- test_phase1.py · test_phase1.py
- PRD: Estimate & Invoice Validation
- Core Models, DB & Auth
- api/settlement.py · review.py
- PRD: Intake & Non-Functional
- estimate.py
- estimate.py · pricing.py
- DocContent
- Adjuster & Coverage Rules
- Property Claim Review & Settlement Application
- Document Loading & OCR
- estimate.py · services/settlement.py
- route.py
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)
- gpu.py
- Documents API
- PRD: Workflow & Status Model
- test_figures.py
- TypeScript Config
- PRD: Monetary Calculations
- mail.py
- fit_probe.py
- Financials.tsx · cx()
- mail.py · Writer
- test_api_contract.py
- test_intake.py
- Adjuster & Coverage Rules · AIOutput · facts.py
- test_build2.py
- db.py
- mail.py · word.py
- autoclose_match()
- Job
- Adjuster & Coverage Rules · coverage.py
- Deterministic Table Parsing
- test_api_contract.py · test_api_contract.py
- test_build2.py · test_build3.py
- PRD: Overview, Risks & Sample
- system.py
- PRD: Settlement, Approval & Closure · Role-Based Access Control (RBAC)
- gpu.py · status()
- estimate.py · services/settlement.py · money.py
- api/settlement.py · refresh()
- api/settlement.py · financial.py
- config.py
- manual_close()
- models.py · rules/__init__.py
- test_build2.py · imagecheck.py
- estimate.py · test_price_records.py
- generate_long.py
- test_build2.py · test_build2.py
- holders()
- Seed Data & API Tests · test_api_contract.py · test_pipeline.py
- config.py · demo_snapshot.py
- config.py · calibrate.py
- intake.py · ingest()
- Brand Logo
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
- test_phase1.py · test_phase1.py
- intake.py · Parsed
- SPA Fallback Route
- api/settlement.py · User · User

## God Nodes (most connected - your core abstractions)
1. `cx()` - 79 edges
2. `DocContent` - 56 edges
3. `money()` - 42 edges
4. `ts` - 40 edges
5. `j()` - 32 edges
6. `get_claim()` - 29 edges
7. `vars()` - 28 edges
8. `titleCase()` - 28 edges
9. `Page` - 27 edges
10. `User` - 26 edges

## Surprising Connections (you probably didn't know these)
- `test_packet_split_repeat_and_undo()` --uses--> `AuditEvent`  [INFERRED]
  backend/tests/test_segment.py → backend/app/models.py
- `demo_users()` --uses--> `User`  [INFERRED]
  backend/app/api/auth.py → backend/app/models.py
- `me()` --uses--> `User`  [INFERRED]
  backend/app/api/auth.py → backend/app/models.py
- `approvers()` --uses--> `User`  [INFERRED]
  backend/app/services/settlement.py → backend/app/models.py
- `authority_rule()` --uses--> `User`  [INFERRED]
  backend/app/services/settlement.py → backend/app/models.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Decision Architecture: AI Proposes, Rules Validate, People Decide** — prd_principle_ai_proposes_rules_validate_people_decide, prd_ai_services, prd_business_rule_catalogue, prd_hitl_review [EXTRACTED 1.00]
- **Nine-Screen End-to-End Claim Workflow (Dashboard Through Settlement and Closure)** — prd_screen_claims_dashboard, prd_screen_claim_intake, prd_screen_claim_workspace, prd_screen_initial_claim_review, prd_screen_policy_coverage_review, prd_screen_adjuster_findings_review, prd_screen_estimate_analysis, prd_screen_invoices_financial_validation, prd_screen_settlement_approval_closure [EXTRACTED 1.00]
- **Settlement Calculation Components (RCV/ACV, Depreciation, Deductible, Prior Payments, Adjustments to Net Settlement)** — prd_rcv, prd_depreciation, prd_acv, prd_deductible, prd_prior_payments, prd_financial_adjustments, prd_net_settlement_consideration, prd_entity_settlement_recommendation [EXTRACTED 1.00]

## Communities (122 total, 26 thin omitted)

### Community 0 - "report.py · report.py"
Cohesion: 0.07
Nodes (68): children(), file_doc(), first_page(), is_active(), ordered(), page_of(), pages_of(), Document (+60 more)

### Community 1 - "Estimate & Financials Screens"
Cohesion: 0.04
Nodes (66): Changes(), changeText(), COLORS, Discrepancies(), Duplicates(), Estimate(), FlagCard(), flagId() (+58 more)

### Community 2 - "app/gpu_lock.py"
Cohesion: 0.06
Nodes (63): alive(), Busy, enabled(), hold(), lock_path(), main_alive(), main_busy(), _mine() (+55 more)

### Community 3 - "vision/figures.py"
Cohesion: 0.05
Nodes (66): analyse(), detect(), main(), Path, Figure eval: photos printed inside PDFs (seed/generate_figures.py) found,…, Rules only: the scores and the (truth, found) pairs., One photo call per matched photo, with the context the pipeline would send…, _figure_ocr() (+58 more)

### Community 4 - "api/settlement.py"
Cohesion: 0.09
Nodes (66): AuditEvent, get_claim(), j(), JSON-safe conversion (Decimal as exact string)., _amount(), approval_view(), ApprovalIn, by_status() (+58 more)

### Community 5 - "cx()"
Cohesion: 0.06
Nodes (53): ClaimsList, Dashboard, Placeholder, useAuth(), useUser(), AttentionChips(), ClaimTable(), LOSS_ICONS (+45 more)

### Community 6 - "Financials.tsx"
Cohesion: 0.07
Nodes (55): FLAG, date(), dateTime(), money(), todayIso(), Financials(), FinFlagCard(), flagKey() (+47 more)

### Community 7 - "reports.py"
Cohesion: 0.08
Nodes (48): _ai(), audit_csv(), _dec(), _evals(), _event_view(), _exceptions(), _files(), _hours() (+40 more)

### Community 8 - "models.py"
Cohesion: 0.08
Nodes (39): new_id(), AIOutput, Approval, Claim, Correction, Decision, Document, Job (+31 more)

### Community 9 - "Coverage.tsx"
Cohesion: 0.07
Nodes (45): FindingList(), circle(), DONE, isWaiting(), SHORT, StageTracker(), stageWord(), statusColor() (+37 more)

### Community 10 - "extract.py"
Cohesion: 0.08
Nodes (44): main(), Photo bake-off: run damage analysis on a folder of photos, save box overlays +…, draw_boxes(), main(), Path, Vision CLI for fast prompt/model iteration. python -m app.vision.cli <file>…, image_for_model(), Downscale an image for a VLM call. Returns JPEG bytes and the size sent. (+36 more)

### Community 11 - "review.tsx"
Cohesion: 0.07
Nodes (42): Documents, COMPARE_LABEL, CompareTable(), DISP_LABEL, DispMode, FieldTable(), FindingActions(), isOpenFinding() (+34 more)

### Community 12 - "test_segment.py"
Cohesion: 0.08
Nodes (41): _plan_split(), Find the documents inside a long file (model calls run here, outside any open…, Page, Page images are read lazily: a 600-page document's text work never touches its…, doc_ids(), _family(), _markers(), _norm_head() (+33 more)

### Community 13 - "App.tsx"
Cohesion: 0.06
Nodes (35): api, ApiError, Adjuster, ClaimLayout, Coverage, DocumentView, Estimate, Financials (+27 more)

### Community 14 - "Coverage.tsx · Adjuster.tsx"
Cohesion: 0.06
Nodes (38): DecisionControl(), DecisionOption, OUTCOME, OutcomeIcon(), outcomeTone(), StageTitle(), TONE_ON, VarianceGauge() (+30 more)

### Community 15 - "ClaimLayout.tsx"
Cohesion: 0.08
Nodes (37): InitialReview, usePresence(), ValidationList(), isDone(), STAGE_PERM, StageBar(), useCanStage(), ActionBar() (+29 more)

### Community 16 - "Frontend Dependencies"
Cohesion: 0.05
Nodes (41): @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, dependencies, @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, lucide-react (+33 more)

### Community 17 - "DocumentView.tsx"
Cohesion: 0.09
Nodes (37): boxStyle(), cellLabel(), Ctx, docOf(), EvidenceDrawer(), EvidenceProvider(), EvidenceReq, SourceButton() (+29 more)

### Community 18 - "Claim"
Cohesion: 0.16
Nodes (38): activity(), audit_view(), c_locked(), claim_jobs(), ClaimIn, ClaimPatch, complete_stage(), create_claim() (+30 more)

### Community 19 - "test_phase1.py"
Cohesion: 0.08
Nodes (25): call_stats(), _nvidia_smi(), OllamaProvider, _partial_array(), ProviderError, Local model provider (Ollama). One GPU lane: calls are serialised process-wide…, After an unload: read nvidia-smi afresh (not the 10 s cache) until the used…, From /api/show, cached. Ollama answers 400 when `think` is sent to a model… (+17 more)

### Community 20 - "pipeline.py"
Cohesion: 0.14
Nodes (38): AIOutput, classify_job(), _cls_output(), content_for(), crosscheck_job(), enqueue_classify(), extract_job(), _failed() (+30 more)

### Community 21 - "test_gpu_guard.py"
Cohesion: 0.08
Nodes (24): _Db, fresh_guard(), _lane(), Machine, GPU guard (services/gpu.py), its place in the GPU lane (jobs.py) and its API…, Guard on, a clean state, the test ladder, and nothing slow or real underneath., A fake 4 GB card, Ollama and the apps on it. `apps`: name -> (pid, MB)., test_a_copy_at_a_lower_step_runs_through_the_batch_and_is_measured_again_at_the_next() (+16 more)

### Community 22 - "intake.py"
Cohesion: 0.10
Nodes (36): post, upload(), Readers for files that are not PDFs or images: emails (.eml), spreadsheets…, _cell_refs(), dedupe_pool(), file_attachments(), file_figures(), looks_like_email() (+28 more)

### Community 23 - "sheets.py"
Cohesion: 0.12
Nodes (32): clip(), amount(), _cell(), _cents(), col_letter(), _column(), detect_sov(), find_sov() (+24 more)

### Community 24 - "ClaimLayout.tsx · ClaimLayout.tsx"
Cohesion: 0.09
Nodes (29): BUSY_STATES, CHIP, chipOf(), clock(), DOT, GpuChip(), GpuPanel(), HolderRow() (+21 more)

### Community 25 - "PRD: Settlement, Approval & Closure"
Cohesion: 0.10
Nodes (35): AC-056: Documents Uploaded, Validated, Classified and Linked to the Correct Claim, AC-059: Coverage, Estimate, Invoice and Financial Findings Are Evidence-Linked and Reviewable, AC-060: Financial Amounts Reproducible From Stored Inputs and Rule Versions, AC-061: Exceptions Can Be Assigned, Dispositioned, Waived and Audited, AC-062: Settlement Approval Follows Authority and Segregation-of-Duties Controls, AC-064: Final Claim Pack Holds Documents, Calculations, Exceptions, Approvals and Payment History, Configurable Approval Authority Limits and Delegation, Authorised Override or Waiver With Recorded Reason (+27 more)

### Community 26 - "Reports.tsx"
Cohesion: 0.10
Nodes (29): BarList(), CountUp(), Donut(), join(), played, prefersReducedMotion(), Ring(), Skeleton() (+21 more)

### Community 27 - "PRD: Review Screens & Data Model"
Cohesion: 0.11
Nodes (33): AI Capability: OCR and Extraction, Claim Data Model and Traceability, Date of Loss, Policy Deductible, Data Entity: Adjuster Report, Data Entity: Claim (Canonical Claim Record), Data Entity: Coverage Assessment, Data Entity: Damage Item (+25 more)

### Community 28 - "Extraction Grounding Checks"
Cohesion: 0.13
Nodes (30): canonical(), dates_in(), fuzzy_contains(), id_match(), _id_tokens(), _idn(), is_deduction(), _mk() (+22 more)

### Community 29 - "PRD: Integrations & Roadmap"
Cohesion: 0.09
Nodes (31): AC-063: Payment and Closure Statuses Based on Confirmed Evidence, Claim Status: Payment Processing, Claim Status: Settled, Open Decision: Required Document Formats, Open Decision: Payment Initiation vs External Payment Recording, Open Decision: Approved Pricing Source and Regions, Open Decision: Retention and Compliance Obligations, Open Decision: Service Levels (SLAs) (+23 more)

### Community 30 - "test_phase1.py · test_phase1.py"
Cohesion: 0.12
Nodes (26): _layers(), GPU_LAYERS="qwen3.5:4b=33:3900/32:2800,qwen3:4b-instruct-2507-q4_K_M=37:3250"…, _check_field(), doc(), _estimate(), _fake_cls(), _lm(), page() (+18 more)

### Community 31 - "PRD: Estimate & Invoice Validation"
Cohesion: 0.11
Nodes (30): AI Capability: Entity Resolution, AI Capability: Exception Detection, Business Rule Catalogue (Configurable Rule Groups), Duplicate Detection (Flag With Evidence, Never Silently Delete), Data Entity: Estimate / Estimate Line, Data Entity: Invoice / Invoice Line, Success Measure: Exception Usefulness, MVP 3 - Cost Review (+22 more)

### Community 32 - "Core Models, DB & Auth"
Cohesion: 0.10
Nodes (23): api_route, demo_users(), Login, logout(), me(), BaseModel, get, post (+15 more)

### Community 33 - "api/settlement.py · review.py"
Cohesion: 0.13
Nodes (27): initial_review(), insights(), _label(), photos(), BaseModel, get, post, Session (+19 more)

### Community 34 - "PRD: Intake & Non-Functional"
Cohesion: 0.10
Nodes (29): API Design Principles, Asynchronous Jobs and Webhooks, Correlation IDs and Trace Context, Open Decision: Intake Channels in Release 1, Desktop-First Responsive Enterprise Web Application, Data Entity: Audit Event, Data Entity: Document, Idempotency Keys (Claim Creation, Document Upload, Payment Initiation) (+21 more)

### Community 35 - "estimate.py"
Cohesion: 0.16
Nodes (27): version_view(), action(), acv_share(), build(), delta(), flags(), hrefs(), hval() (+19 more)

### Community 36 - "estimate.py · pricing.py"
Cohesion: 0.12
Nodes (27): applicable(), data(), _demo_for(), item_for(), months_apart(), policy(), public_for(), date (+19 more)

### Community 37 - "DocContent"
Cohesion: 0.17
Nodes (23): main(), Long-file eval (--set long): are the documents inside long files found, and…, _score_fields(), _sets(), _sub(), main(), match_rows(), Extraction / classification eval against the synthetic ground truth (PRD 2.3… (+15 more)

### Community 38 - "Adjuster & Coverage Rules"
Cohesion: 0.16
Nodes (25): build(), _cats(), compare_cause(), compare_circumstances(), compare_location(), compare_scope(), _gradual_only(), is_pre_existing() (+17 more)

### Community 39 - "Property Claim Review & Settlement Application"
Cohesion: 0.09
Nodes (27): AI Capability: Document Classification, AI Capability: Image Analysis, Cause of Loss, AI Guardrail: Mandatory Review for Low Confidence, Conflicts, Ambiguity and High Impact, AI Guardrail: No Invented Facts (Explicit Not Found / Needs Review States), AI Guardrail: Segmented Performance Evaluation and Drift Monitoring, Human-in-the-Loop (HITL) Review, Document AI / OCR Service (+19 more)

### Community 40 - "Document Loading & OCR"
Cohesion: 0.14
Nodes (22): group_rows(), _image_ocr(), Line, load(), load_image(), load_pdf(), _ocr_engine(), ocr_fix() (+14 more)

### Community 41 - "estimate.py · services/settlement.py"
Cohesion: 0.16
Nodes (24): Calculation, adjustments(), approvers(), authority_rule(), candidates(), chain_for(), compute(), exceptions() (+16 more)

### Community 42 - "route.py"
Cohesion: 0.14
Nodes (23): photo_page(), A page that is (nearly) all photos: its content is analysed as photos, not read…, _budget(), _chars(), clause_pages(), field_pages(), _hits(), home_pages() (+15 more)

### Community 43 - "Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)"
Cohesion: 0.12
Nodes (24): AC-057: Extracted Data Editable While Machine Output and Evidence Are Retained, AI Capability: Estimate/Invoice Comparison, AI Governance, AI Capability: AI Insights Assistant, AI Output Contract, AI Capability: Policy Clause Retrieval, AI Services (Shared Capabilities, Not an Autonomous Decision-Maker), AI Capability: Summarisation (+16 more)

### Community 44 - "gpu.py"
Cohesion: 0.14
Nodes (22): end_batch(), ensure(), free_for_model(), need_mb(), need_steps(), ollama_ps(), _override_on(), GPU guard: keep each model wholly where it was planned on the 4 GB card… (+14 more)

### Community 45 - "Documents API"
Cohesion: 0.20
Nodes (21): correct_type(), doc_view(), _file(), get_doc(), _latest_cls(), list_docs(), original(), page_image() (+13 more)

### Community 46 - "PRD: Workflow & Status Model"
Cohesion: 0.13
Nodes (22): AC-055: Create a Claim and Locate It by Claim ID, AC-058: Parallel Stage Processing With Configured Dependencies, Claim ID (Shared Claim Identifier), Assignment-Based Claim-Level Access Scopes, Claim-Level Status Model, Claim Status: Pending Approval, End-to-End Claim Workflow (Nine Steps), Success Measure: Workflow Reliability (+14 more)

### Community 47 - "test_figures.py"
Cohesion: 0.12
Nodes (18): _progress(), Write a running job's progress line from its own short session (the job's…, client(), _drain(), _found(), _jpeg(), made(), fixture (+10 more)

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

### Community 52 - "Financials.tsx · cx()"
Cohesion: 0.14
Nodes (16): Intake, ACCEPT, Dropzone(), Tabs(), cleanAmount(), EMPTY, Form, Intake() (+8 more)

### Community 53 - "mail.py · Writer"
Cohesion: 0.24
Nodes (8): clean(), font(), Reading copies: emails, sheets and Word files rendered to a plain PDF with a…, Running text, wrapped at word boundaries to the measured page width., (font file, or None for base-14 Helvetica; the Font used to measure text)., Lines onto pages, with a running header and a page footer., Characters of `text` that fit in `room` points, cut at a column bar or a space…, Writer

### Community 54 - "test_api_contract.py"
Cohesion: 0.19
Nodes (17): analyze_photo(), box_format(), _clean(), context_text(), _dedupe(), has_caption(), _iou(), _once() (+9 more)

### Community 55 - "test_intake.py"
Cohesion: 0.22
Nodes (15): drain(), fake_chat_json(), make_docx(), make_eml(), png(), Intake of emails (.eml), spreadsheets (.xlsx, .csv) and Word files (.docx):…, sov_csv(), sov_rows() (+7 more)

### Community 56 - "Adjuster & Coverage Rules · AIOutput · facts.py"
Cohesion: 0.25
Nodes (16): corrections_for(), doc_fields(), docs_of(), fields(), output_view(), AIOutput, Document, Session (+8 more)

### Community 57 - "test_build2.py"
Cohesion: 0.24
Nodes (12): estimate_totals(), _estimate_v1_lines(), _estimate_v2_lines(), _inv(), InvLine, invoice_total(), leakage(), Line (+4 more)

### Community 58 - "db.py"
Cohesion: 0.14
Nodes (11): _add_missing_columns(), Base, get_db(), init_db(), _json_default(), _pragma(), Last line of defence for JSON columns: numpy values from OpenCV checks,…, create_all only makes new tables: add new nullable columns to existing SQLite… (+3 more)

### Community 59 - "mail.py · word.py"
Cohesion: 0.20
Nodes (13): _automation_words(), blocks(), _end(), has_macros(), _pdf_ok(), plain_pdf(), Path, Word files (.docx): the reading copy is made by Microsoft Word when it is… (+5 more)

### Community 60 - "autoclose_match()"
Cohesion: 0.20
Nodes (14): _auto_running(), autoclose_match(), autoclose_names(), base(), close_app(), _env_list(), _post_close(), protected() (+6 more)

### Community 61 - "Job"
Cohesion: 0.19
Nodes (7): pick(), Session, Before a gpu job: the GPU guard makes room for the job's model at its planned…, What the GPU must hold for this job: the model and whether its calls carry…, `jobs` are queued and sorted by (priority, id). The most urgent runs first,…, Runner, setup_of()

### Community 62 - "Adjuster & Coverage Rules · coverage.py"
Cohesion: 0.24
Nodes (13): First sentence, cut at a word boundary., short(), build(), category_of(), cause_profile(), clause_groups(), clause_type(), money() (+5 more)

### Community 63 - "Deterministic Table Parsing"
Cohesion: 0.22
Nodes (13): arith_ok(), _d(), grounded_rows(), parse(), parse_cells(), Deterministic table rows from a document's own text lines (estimate and invoice…, One table row, or None. Layout: code | description | qty | unit | price | total…, A wrapped cell sits directly under the line above (within ~1.3 line heights),… (+5 more)

### Community 64 - "test_api_contract.py · test_api_contract.py"
Cohesion: 0.18
Nodes (10): client(), _jpeg(), login(), fixture, Contract tests for the endpoints the React screens read: response shapes match…, Regression: numpy booleans in the photo quality check made every photo ingest…, Real qwen3.5:4b output on the flooded storage-room photo: four damage types on…, test_claim_screens_contract() (+2 more)

### Community 65 - "test_build2.py · test_build3.py"
Cohesion: 0.31
Nodes (12): _doc(), _field(), _row(), test_adjuster_and_coverage_screens_and_decisions(), build_claim(), _estimate(), _flag(), _line() (+4 more)

### Community 66 - "PRD: Overview, Risks & Sample"
Cohesion: 0.20
Nodes (14): Bluepond.ai, Internally Consistent End-to-End Sample Claim Before UAT, David Carter (Sample Adjuster), Property Claim Review & Settlement PRD v1.0, Prototype Issue: Estimate Line Items Do Not Sum to the Displayed RCV, Prototype Issue: Leakage Category Exclusivity and Amount Basis, Prototype Issue: Sample UI Dates Must Not Be Used as Real Dates, Nine-Screen Reference UI Board (Figure A1) (+6 more)

### Community 67 - "system.py"
Cohesion: 0.24
Nodes (12): close_app(), CloseApp, _loopback(), Request, Session, This machine's local AI: the GPU guard's state for the header's GPU panel, Run…, These actions touch this machine, so they are accepted only from the app's own…, Let the waiting GPU jobs of this batch run now, with Ollama's own placement… (+4 more)

### Community 68 - "PRD: Settlement, Approval & Closure · Role-Based Access Control (RBAC)"
Cohesion: 0.23
Nodes (13): Append-Only Audit Trail, Role-Based Access Control (RBAC), Report: Audit/Export, SET-03: Decision Capture, WRK-06: Activity Timeline, Risk: Sensitive Claim Data Exposure, Auditor / Read-only Reviewer, Claims Handler (+5 more)

### Community 69 - "gpu.py · status()"
Cohesion: 0.17
Nodes (12): gpu_status(), get, The guard's state plus the apps holding GPU memory (read from the performance…, health(), get, enabled(), planned_layers(), Let the current batch run without waiting (Ollama places the model itself,… (+4 more)

### Community 70 - "estimate.py · services/settlement.py · money.py"
Cohesion: 0.24
Nodes (9): Money, Decimal stored as exact text (SQLite has no decimal type). Never float., fmt(), Decimal, q(), RS-DEMO-1 money rule: Decimal only, two places, rounded half up. The rounding…, Display text for notes and reports, e.g. $172,052.00 or -$1,500.00. Never…, usd() (+1 more)

### Community 71 - "api/settlement.py · refresh()"
Cohesion: 0.30
Nodes (11): approvals_for(), derive_claim_status(), doc_counts(), ensure_stages(), next_action(), Approval, Claim, Document (+3 more)

### Community 72 - "api/settlement.py · financial.py"
Cohesion: 0.36
Nodes (10): Payment, best_match(), build(), fval(), invoices(), payment_evidence(), Session, Invoices & financial validation (PRD 5.8, FIN-01..08, AC-042..047). Invoice… (+2 more)

### Community 73 - "config.py"
Cohesion: 0.20
Nodes (4): _ctx(), App settings, loaded from backend/.env (no extra dependency)., NUM_CTX_MODEL="qwen3-vl:4b-instruct=4096" -> {model: context size}. Models not…, Settings

### Community 74 - "manual_close()"
Cohesion: 0.22
Nodes (10): _audit(), card(), _make_room(), manual_close(), _note_close(), Total, used and free MB from nvidia-smi, or None (no NVIDIA driver, or the card…, Close listed apps, biggest first, until `target` MB are free. Only when closing…, Free MB once a closed app's memory is released (polled briefly). (+2 more)

### Community 75 - "models.py · rules/__init__.py"
Cohesion: 0.27
Nodes (6): finding_id(), FindingSink, Session, Deterministic rule catalogue (ruleset RS-DEMO-1). Rules turn facts into…, Stable id of the finding a rule raises for (claim, code, key); screens use it…, run_all()

### Community 76 - "test_build2.py · imagecheck.py"
Cohesion: 0.27
Nodes (7): _gps(), hamming(), _km(), metadata(), date, Photo metadata and quality signals (no model). Authenticity signals are review…, signals()

### Community 77 - "estimate.py · test_price_records.py"
Cohesion: 0.29
Nodes (8): fetch(), main(), path_of(), Path, Download the public price sources listed in app/services/price_records.json and…, _line(), Public price records (services/price_records.json): complete, Decimal, cited to…, test_price_flags_name_their_sources()

### Community 78 - "generate_long.py"
Cohesion: 0.42
Nodes (9): build(), email_page(), main(), _page(), photo_pages(), policy_forms(), Long synthetic files for the splitting eval (seed/out/LONG), and the documents…, _wrap() (+1 more)

### Community 79 - "test_build2.py · test_build2.py"
Cohesion: 0.20
Nodes (3): Build #2: FNOL vs adjuster comparison, coverage proposals and reviewer…, One photo can carry several review signals, so each finding's title names its…, test_every_photo_review_signal_has_its_own_title()

### Community 80 - "holders()"
Cohesion: 0.22
Nodes (9): cached_holders(), holders(), _names(), parse_counters(), process_vram(), `pid_N_luid_X_phys_0=bytes` lines -> {pid: MB} on one adapter. A laptop lists…, {pid: MB of dedicated GPU memory}, or None when the counters could not be read., pid -> {name, parent} for the pids that still exist. (+1 more)

### Community 81 - "Seed Data & API Tests · test_api_contract.py · test_pipeline.py"
Cohesion: 0.31
Nodes (8): kind_of(), client(), drain(), fake_chat_json(), login(), fixture, End-to-end API + pipeline test with a fake model (no GPU): upload -> ingest ->…, test_flow()

### Community 82 - "config.py · demo_snapshot.py"
Cohesion: 0.39
Nodes (8): active_jobs(), copy(), main(), Keep a copy of the processed demo database and put it back after a rehearsal.…, SQLite online backup: a consistent copy that includes pages still in the WAL…, server_up(), summary(), Path

### Community 83 - "config.py · calibrate.py"
Cohesion: 0.48
Nodes (6): calibrate(), image(), interpret(), iou(), main(), Bounding-box convention calibration. Draws shapes at known positions, asks the…

### Community 84 - "intake.py · ingest()"
Cohesion: 0.47
Nodes (5): abs_path(), derived_path(), Path, Originals are immutable and content-addressed (sha256); derived page images…, save_original()

### Community 85 - "Brand Logo"
Cohesion: 0.60
Nodes (4): BRAND, join(), Logo(), PondMark()

### Community 86 - "Sandbox Demo Prep"
Cohesion: 0.50
Nodes (3): ok(), Sandbox only: make the reviewer decisions that come before settlement on the…, Response

### Community 87 - "vercel.json"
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
- **168 isolated node(s):** `Tab`, `AdjustmentT`, `BenchmarkT`, `CalcInputsT`, `CalcResultT` (+163 more)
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
- **Why does `Page` connect `test_segment.py` to `report.py · report.py`, `vision/figures.py`, `Document Loading & OCR`, `models.py`, `route.py`, `pipeline.py`, `test_phase1.py · test_phase1.py`?**
  _High betweenness centrality (0.009) - this node is a cross-community bridge._
- **Why does `Runner` connect `Job` to `Core Models, DB & Auth`?**
  _High betweenness centrality (0.008) - this node is a cross-community bridge._
- **Why does `run_anyway()` connect `system.py` to `gpu.py · status()`?**
  _High betweenness centrality (0.007) - this node is a cross-community bridge._