# Graph Report - ab-trial  (2026-11-19)

## Corpus Check
- 167 files · ~232,736 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 3198 nodes · 8391 edges · 174 communities (125 shown, 49 thin omitted)
- Extraction: 91% EXTRACTED · 9% INFERRED · 0% AMBIGUOUS · INFERRED: 714 edges (avg confidence: 0.92)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Reports.tsx
- rows.py
- Dashboard.tsx
- app/gpu_lock.py
- AIOutput
- Adjuster & Coverage Rules
- Frontend Dependencies
- Claim Workspace & Overview UI
- api/settlement.py
- Document
- report.py
- confidence.py
- Job
- generate_docs.py
- PRD: Settlement, Approval & Closure
- PRD: Settlement, Approval & Closure · types.ts
- Stage Views & Decisions API
- extract.py
- OllamaProvider
- kv.py
- Estimate & Financials Screens
- Seed Data & API Tests · claim_data.py
- Documents API
- estimate.py
- test_api_contract.py
- Adjuster & Coverage Rules · AIOutput
- grounding.py
- DocContent
- Property Claim Review & Settlement Application
- test_segment.py
- test_fnol.py
- Adjuster & Coverage Screens
- __main__.py
- ui.tsx
- test_accuracy.py
- gpu.py
- main.py
- PRD: Workflow & Status Model
- models.py
- test_rule_precision.py
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)
- test_rows.py
- reports.py · word.py
- semantic.py
- Vision Tasks & CLI
- Photo Analysis
- Deterministic Table Parsing
- api/settlement.py · review.py
- Extraction Grounding Checks
- Review Actions & Documents UI
- ollama.py
- now()
- estimate.py · test_phase1.py
- Dashboard.tsx · Financials.tsx
- Ollama Provider
- build()
- Page
- PRD: Security, RBAC & Audit
- ui.tsx · test_gpu_lock.py
- classify.py
- Coverage.tsx
- pipeline.py
- Settlement API & Approvals
- config.py
- eval/calibrate.py
- Document Loading & OCR
- Claim Workspace & Overview UI · claim_data.py
- Seed Data & API Tests · test_api_contract.py
- Stage Views & Decisions API · post
- checkpoints.py
- Coverage.tsx · Coverage.tsx
- find()
- ui.tsx · replay_claim.py
- Brand Logo
- PRD: Monetary Calculations
- Claim
- Coverage.tsx · Coverage.tsx · test_gpu_guard.py
- config.py · test_figures.py
- Stage Views & Decisions API · BaseModel
- ensure()
- fnol.py
- PRD: Integrations & Roadmap
- Financials.tsx
- Sandbox Demo Prep
- Evidence & Initial Review UI
- Sandbox Photo Upload
- Core Models, DB & Auth
- reread.py
- Core Models, DB & Auth · segments.py
- ground()
- Coverage.tsx · profile.py
- Financials.tsx · test_build3.py
- Claim Intake UI
- pipeline.py · long.py
- api/settlement.py · workflow.py
- Evidence & Initial Review UI · segments.py
- frontend
- PRD: Intake & Non-Functional
- Financials.tsx · imagecheck.py
- ui.tsx · ClaimsList.tsx
- Reports.tsx · generate_long.py
- Financials.tsx · test_build2.py
- test_photo_check.py
- Core Models, DB & Auth · api/__init__.py
- models.py · schemas.py
- Image Authenticity Checks
- Evidence & Initial Review UI · segments.py · eval/figures.py
- reports.py
- ui.tsx · main()
- need_steps()
- State
- generate_hard.py
- main_health()
- models.py · col_letter()
- other_parts()
- PRD: Intake & Non-Functional · fetch_photos.py
- Seed Data & API Tests · User
- Seed Data & API Tests · claim_data.py · intake/__init__.py
- patch
- Core Models, DB & Auth · AIOutput
- User
- Extraction Grounding Checks · patch
- Extraction Grounding Checks · post
- api/__init__.py
- User · User
- Core Models, DB & Auth · User
- api/settlement.py · post
- api/settlement.py · Approval
- api/settlement.py · Claim
- api/settlement.py · date
- api/settlement.py · post
- eval/__init__.py
- app/__init__.py
- Review Actions & Documents UI · User
- Stage Views & Decisions API · BaseModel · Request
- User · User · User
- Core Models, DB & Auth · Document
- Reports.tsx · AIOutput
- Reports.tsx · Document
- Seed Data & API Tests · claim_data.py · Claim
- Seed Data & API Tests · claim_data.py · Document
- Core Models, DB & Auth · Claim
- Core Models, DB & Auth · Document
- test_segment.py · date
- test_segment.py · Claim
- tasks/__init__.py
- Reports.tsx · Claim
- Reports.tsx · date
- Path
- estimate.py · stages.py
- Image Authenticity Checks · fixture
- api/settlement.py · Calculation
- Response
- Core Models, DB & Auth · api/__init__.py · Connection
- Reports.tsx · Correction
- api/settlement.py · Finding
- Coverage.tsx · Coverage.tsx · fixture
- User · User · get
- Core Models, DB & Auth · handler
- Core Models, DB & Auth · Job
- TypeScript Config
- Page · Page
- parametrize
- api/settlement.py · Payment
- Seed Data & API Tests
- User · User

## God Nodes (most connected - your core abstractions)
1. `DocContent` - 104 edges
2. `cx()` - 96 edges
3. `Document` - 89 edges
4. `User` - 71 edges
5. `Claim` - 62 edges
6. `Page` - 57 edges
7. `AIOutput` - 54 edges
8. `Job` - 50 edges
9. `Line` - 44 edges
10. `money()` - 41 edges

## Surprising Connections (you probably didn't know these)
- `first_page()` --uses--> `Document`  [INFERRED]
  backend/app/services/docs.py → backend/app/models.py
- `test_login_is_required()` --calls--> `login()`  [INFERRED]
  backend/tests/test_insights.py → backend/tests/test_pipeline.py
- `create_children()` --uses--> `Part`  [INFERRED]
  backend/app/services/segments.py → backend/app/vision/tasks/segment.py
- `StatusChip()` --calls--> `cx()`  [EXTRACTED]
  frontend/src/pages/ClaimsList.tsx → frontend/src/components/ui.tsx
- `LocalAi()` --calls--> `cx()`  [EXTRACTED]
  frontend/src/pages/Dashboard.tsx → frontend/src/components/ui.tsx

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Decision Architecture: AI Proposes, Rules Validate, People Decide** — prd_principle_ai_proposes_rules_validate_people_decide, prd_ai_services, prd_business_rule_catalogue, prd_hitl_review [EXTRACTED 1.00]
- **Nine-Screen End-to-End Claim Workflow (Dashboard Through Settlement and Closure)** — prd_screen_claims_dashboard, prd_screen_claim_intake, prd_screen_claim_workspace, prd_screen_initial_claim_review, prd_screen_policy_coverage_review, prd_screen_adjuster_findings_review, prd_screen_estimate_analysis, prd_screen_invoices_financial_validation, prd_screen_settlement_approval_closure [EXTRACTED 1.00]
- **Settlement Calculation Components (RCV/ACV, Depreciation, Deductible, Prior Payments, Adjustments to Net Settlement)** — prd_rcv, prd_depreciation, prd_acv, prd_deductible, prd_prior_payments, prd_financial_adjustments, prd_net_settlement_consideration, prd_entity_settlement_recommendation [EXTRACTED 1.00]

## Communities (174 total, 49 thin omitted)

### Community 0 - "Reports.tsx"
Cohesion: 0.05
Nodes (82): accept_proposals(), AcceptIn, adjuster_review(), coverage_review(), decision_view(), DecisionIn, decisions_for(), _fields() (+74 more)

### Community 1 - "rows.py"
Cohesion: 0.05
Nodes (76): aligned_lines(), _cells(), check(), _clusters(), Col, _cost(), dec(), _dedupe() (+68 more)

### Community 2 - "Dashboard.tsx"
Cohesion: 0.05
Nodes (71): Kpi(), KpiTone, TabDef, ts, ACRONYMS, ACTION_VERB, ago(), date() (+63 more)

### Community 3 - "app/gpu_lock.py"
Cohesion: 0.05
Nodes (56): Adjuster, ClaimLayout, ClaimsList, Coverage, Dashboard, Documents, DocumentView, Estimate (+48 more)

### Community 4 - "AIOutput"
Cohesion: 0.07
Nodes (57): AIOutput, PRD 6.1 AI output contract., is_active(), Takes part in the claim: not a duplicate, failed or retired document, and not a…, amount_label(), bottom_line(), bottom_line_job(), build() (+49 more)

### Community 5 - "Adjuster & Coverage Rules"
Cohesion: 0.07
Nodes (45): api, ApiError, EvidenceProvider(), RunAnyway(), COMPARE_LABEL, CompareTable(), DISP_LABEL, DispMode (+37 more)

### Community 6 - "Frontend Dependencies"
Cohesion: 0.07
Nodes (49): boxStyle(), cellLabel(), Ctx, docOf(), EvidenceDrawer(), EvidenceReq, SourceButton(), uniq() (+41 more)

### Community 7 - "Claim Workspace & Overview UI"
Cohesion: 0.05
Nodes (48): DecisionControl(), DecisionOption, OUTCOME, OutcomeIcon(), outcomeTone(), StageTitle(), TONE_ON, VarianceGauge() (+40 more)

### Community 8 - "api/settlement.py"
Cohesion: 0.13
Nodes (54): approval_view(), ApprovalIn, calc_view(), calculate(), close_claim(), CloseIn, closure_state(), decide() (+46 more)

### Community 9 - "Document"
Cohesion: 0.10
Nodes (51): Document, A page range of its parent's file: no bytes or pages of its own., children(), pdf_path(), The PDF a document's pages were read from: its own file, a segment's parent, or…, enqueue(), handler(), classify_job() (+43 more)

### Community 10 - "report.py"
Cohesion: 0.06
Nodes (44): Photos, Layout(), NAV, Sidebar(), title(), useActiveRect(), BRAND, join() (+36 more)

### Community 11 - "confidence.py"
Cohesion: 0.08
Nodes (49): annotate(), assess(), auc(), calibrate(), ece(), Example, explain(), features() (+41 more)

### Community 12 - "Job"
Cohesion: 0.07
Nodes (37): Job, JobLease, The server process running a running job, with its heartbeat…, _alive(), eta(), _pages(), pick(), priority_for() (+29 more)

### Community 13 - "generate_docs.py"
Cohesion: 0.11
Nodes (44): adjuster(), build(), estimate(), fnol(), fnol_fixtures(), fx_adjuster_status(), fx_carrier_report(), fx_email() (+36 more)

### Community 14 - "PRD: Settlement, Approval & Closure"
Cohesion: 0.08
Nodes (44): StageMini(), Amt(), CategoryBreakdown(), FlagChip(), ReadMethod(), Signed(), FindingActions(), FindingList() (+36 more)

### Community 15 - "PRD: Settlement, Approval & Closure · types.ts"
Cohesion: 0.05
Nodes (42): DOC_ICON, LikelyFnol(), pagesText(), Sec, SECS, AdjustmentT, AmountsByStatusT, BenchmarkT (+34 more)

### Community 16 - "Stage Views & Decisions API"
Cohesion: 0.07
Nodes (32): _add_missing_columns(), Base, init_db(), _json_default(), new_id(), now(), _pragma(), Last line of defence for JSON columns: numpy values from OpenCV checks,… (+24 more)

### Community 17 - "extract.py"
Cohesion: 0.08
Nodes (42): main(), Photo bake-off: run damage analysis on a folder of photos, save box overlays +…, draw_boxes(), main(), Path, Vision CLI for fast prompt/model iteration. python -m app.vision.cli <file>…, image_for_model(), Downscale an image for a VLM call. Returns JPEG bytes and the size sent. (+34 more)

### Community 18 - "OllamaProvider"
Cohesion: 0.07
Nodes (28): call_stats(), _get(), _http(), ollama_log(), OllamaProvider, ProviderError, Path, Response (+20 more)

### Community 19 - "kv.py"
Cohesion: 0.09
Nodes (40): _after_label(), _candidates(), Cell, compare(), _estimate(), is_table_header(), KV, _line_h() (+32 more)

### Community 20 - "Estimate & Financials Screens"
Cohesion: 0.05
Nodes (41): @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, dependencies, @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, lucide-react (+33 more)

### Community 21 - "Seed Data & API Tests · claim_data.py"
Cohesion: 0.08
Nodes (39): _cell_refs(), dedupe_pool(), file_attachments(), file_figures(), looks_like_email(), _parts_sum(), Decimal, Path (+31 more)

### Community 22 - "Documents API"
Cohesion: 0.07
Nodes (33): Overview, exifTime(), KIND, MATCH, PhotoViewer(), SEV_COLOR, SEV_RANK, SIGNAL_TITLE (+25 more)

### Community 23 - "estimate.py"
Cohesion: 0.09
Nodes (37): acv_share(), build(), _cites(), colhdr(), component(), delta(), heading(), hval() (+29 more)

### Community 24 - "test_api_contract.py"
Cohesion: 0.08
Nodes (32): calibrate(), image(), interpret(), iou(), main(), Bounding-box convention calibration. Draws shapes at known positions, asks the…, analyze_photo(), box_format() (+24 more)

### Community 25 - "Adjuster & Coverage Rules · AIOutput"
Cohesion: 0.08
Nodes (38): API Design Principles, Asynchronous Jobs and Webhooks, Correlation IDs and Trace Context, Date of Loss, Open Decision: Intake Channels in Release 1, Desktop-First Responsive Enterprise Web Application, Data Entity: Audit Event, Data Entity: Document (+30 more)

### Community 26 - "grounding.py"
Cohesion: 0.10
Nodes (36): _days(), _date(), _digit_variants(), format_ok(), The OCR words (text, score) on the evidence lines that make up the value: words…, value_words(), _values_in(), canonical() (+28 more)

### Community 27 - "DocContent"
Cohesion: 0.11
Nodes (34): DocContent, photo_page(), A page that is (nearly) all photos: its content is analysed as photos, not read…, _budget(), _chars(), _chunks(), clause_pages(), clause_rows_on() (+26 more)

### Community 28 - "Property Claim Review & Settlement Application"
Cohesion: 0.11
Nodes (32): Money, Decimal stored as exact text (SQLite has no decimal type). Never float., fmt(), Decimal, q(), RS-DEMO-1 money rule: Decimal only, two places, rounded half up. The rounding…, Display text for notes and reports, e.g. $172,052.00 or -$1,500.00. Never…, usd() (+24 more)

### Community 29 - "test_segment.py"
Cohesion: 0.10
Nodes (32): applicable(), data(), _demo_for(), item_for(), months_apart(), policy(), public_for(), Unit-price references for estimate rate checks (PRD 5.7 EST-04, AC-040). Two… (+24 more)

### Community 30 - "test_fnol.py"
Cohesion: 0.10
Nodes (33): fnol_candidate(), The document whose pages read most like a first notice of loss (a rules result,…, _doc(), _doc_with_pages(), _fake(), fixtures(), _lines(), fixture (+25 more)

### Community 31 - "Adjuster & Coverage Screens"
Cohesion: 0.07
Nodes (34): AC-064: Final Claim Pack Holds Documents, Calculations, Exceptions, Approvals and Payment History, AI Capability: Document Classification, AI Capability: Exception Detection, AI Capability: Image Analysis, Business Rule Catalogue (Configurable Rule Groups), Cause of Loss, Final Claim Pack, AI Guardrail: No Invented Facts (Explicit Not Found / Needs Review States) (+26 more)

### Community 32 - "__main__.py"
Cohesion: 0.12
Nodes (31): main(), Long-file eval (--set long): are the documents inside long files found, and…, One part of a file, as a segment is read: its pages keep their numbers, and the…, _score_fields(), _sets(), _sub(), calibrated(), calibrated_summary() (+23 more)

### Community 33 - "ui.tsx"
Cohesion: 0.11
Nodes (32): alive(), Busy, enabled(), hold(), lock_path(), main_busy(), _main_queue(), _mine() (+24 more)

### Community 34 - "test_accuracy.py"
Cohesion: 0.13
Nodes (31): Context, field_signals(), page_quality(), quality_blur(), quality_low_contrast(), Line id -> its OCR words (x0, x1, text, score): the live `_words` of a freshly…, Sharpness and contrast of a page image, at a 1,275 px width: the variance of…, 0 for a good scan (>= SHARP_REF), 1 at SHARP_FLOOR and below, on a log scale… (+23 more)

### Community 35 - "gpu.py"
Cohesion: 0.12
Nodes (30): _audit(), _auto_running(), autoclose_match(), autoclose_names(), base(), cached_holders(), close_app(), _env_list() (+22 more)

### Community 36 - "main.py"
Cohesion: 0.09
Nodes (31): AC-063: Payment and Closure Statuses Based on Confirmed Evidence, Claim Status: Payment Processing, Claim Status: Settled, Open Decision: Required Document Formats, Open Decision: Payment Initiation vs External Payment Recording, Open Decision: Approved Pricing Source and Regions, Open Decision: Retention and Compliance Obligations, Open Decision: Service Levels (SLAs) (+23 more)

### Community 37 - "PRD: Workflow & Status Model"
Cohesion: 0.12
Nodes (29): AuditEvent, _ai(), audit_csv(), _dec(), _evals(), _event_view(), _exceptions(), _files() (+21 more)

### Community 38 - "models.py"
Cohesion: 0.14
Nodes (27): amount(), _cell(), _cents(), _column(), detect_sov(), find_sov(), _is_sov(), _map() (+19 more)

### Community 39 - "test_rule_precision.py"
Cohesion: 0.12
Nodes (27): grouping(), ({row: group}, "room" | "section" | None). Rows without one are compared with…, Embeddings on the CPU (num_gpu 0): bge-m3 is small, and loading it on the 4 GB…, _dups(), _fake_model(), _l(), _page(), Fewer false findings (B4): duplicates are looked for within a room or section,… (+19 more)

### Community 40 - "Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)"
Cohesion: 0.13
Nodes (28): group_rows(), _image_ocr(), keep_words(), Line, load(), load_image(), load_pdf(), _ocr_engine() (+20 more)

### Community 41 - "test_rows.py"
Cohesion: 0.12
Nodes (27): Rule-read rows of every table in the document (estimate and invoice line items,…, read(), _keep_cols(), What the rules read of the document's line-item table and what is left to the…, table_plan(), Fake, _ids(), _invoice_doc() (+19 more)

### Community 42 - "reports.py · word.py"
Cohesion: 0.12
Nodes (27): BUSY_STATES, CHIP, chipOf(), clock(), DOT, GpuChip(), GpuPanel(), HolderRow() (+19 more)

### Community 43 - "semantic.py"
Cohesion: 0.14
Nodes (22): Embedding, A text's vector for matching by meaning (services/rules/semantic.py), one per…, cached(), clean(), cpu_embed(), _free_ram_mb(), key(), model() (+14 more)

### Community 44 - "Vision Tasks & CLI"
Cohesion: 0.13
Nodes (29): AI Capability: OCR and Extraction, Claim Data Model and Traceability, Policy Deductible, Data Entity: Adjuster Report, Data Entity: Claim (Canonical Claim Record), Data Entity: Coverage Assessment, Data Entity: Damage Item, Data Entity: Extraction Result (+21 more)

### Community 45 - "Photo Analysis"
Cohesion: 0.10
Nodes (25): Intake, ACCEPT, BY_EXT, BY_TYPE, Dropzone(), extOf(), OLD_OFFICE, take() (+17 more)

### Community 46 - "Deterministic Table Parsing"
Cohesion: 0.13
Nodes (28): AC-061: Exceptions Can Be Assigned, Dispositioned, Waived and Audited, AC-062: Settlement Approval Follows Authority and Segregation-of-Duties Controls, Configurable Approval Authority Limits and Delegation, Authorised Override or Waiver With Recorded Reason, Claim Status: Closed, Open Decision: Approval Authority Bands, Delegation and Segregation, Data Entity: Approval, Data Entity: Exception (+20 more)

### Community 47 - "api/settlement.py · review.py"
Cohesion: 0.18
Nodes (26): confirm_fnol(), dismiss_fnol(), _fnol_target(), FnolChoice, initial_review(), insights(), insights_summary(), _label() (+18 more)

### Community 48 - "Extraction Grounding Checks"
Cohesion: 0.22
Nodes (25): activity(), audit_view(), c_locked(), claim_eta(), claim_jobs(), ClaimIn, ClaimPatch, complete_stage() (+17 more)

### Community 49 - "Review Actions & Documents UI"
Cohesion: 0.15
Nodes (25): ordered(), Upload order, with each file's children right after it (segments by page,…, build_pack(), build_report(), cell(), _dump(), _h(), money() (+17 more)

### Community 50 - "ollama.py"
Cohesion: 0.17
Nodes (24): correct_type(), doc_view(), _file(), get_doc(), _latest_cls(), list_docs(), original(), page_image() (+16 more)

### Community 51 - "now()"
Cohesion: 0.11
Nodes (25): AC-056: Documents Uploaded, Validated, Classified and Linked to the Correct Claim, AC-057: Extracted Data Editable While Machine Output and Evidence Are Retained, AC-059: Coverage, Estimate, Invoice and Financial Findings Are Evidence-Linked and Reviewable, AC-060: Financial Amounts Reproducible From Stored Inputs and Rule Versions, AI Governance, AI Capability: AI Insights Assistant, AI Output Contract, AI Capability: Policy Clause Retrieval (+17 more)

### Community 52 - "estimate.py · test_phase1.py"
Cohesion: 0.16
Nodes (21): _layers(), GPU_LAYERS="qwen3.5:4b=33:3900/32:2800,qwen3:4b-instruct-2507-q4_K_M=37:3250"…, doc(), _estimate(), _fake_cls(), _lm(), page(), _policy() (+13 more)

### Community 53 - "Dashboard.tsx · Financials.tsx"
Cohesion: 0.12
Nodes (22): FLAG, Financials(), FinFlagCard(), flagKey(), INVOICE_STATUS, Invoices(), Leakage(), less() (+14 more)

### Community 54 - "Ollama Provider"
Cohesion: 0.12
Nodes (24): Actual Cash Value (ACV), AI Capability: Estimate/Invoice Comparison, Claim Exposure (Current Exposure), Decimal Arithmetic for Financial Values (No Binary Floating-Point), Open Decision: Geography, Currency, Language and Date Conventions, Open Decision: Settlement Methodology and Calculation Order, Depreciation (Recoverable and Non-Recoverable), Deterministic Calculation Service for Money Arithmetic (+16 more)

### Community 55 - "build()"
Cohesion: 0.14
Nodes (23): version_view(), The comparison source named in a finding: each applicable record (issuer,…, source_text(), action(), flags(), hrefs(), line_view(), money() (+15 more)

### Community 56 - "Page"
Cohesion: 0.19
Nodes (21): Page, Page images are read lazily: a 600-page document's text work never touches its…, apply(), _groups(), _is_pdf(), _page_words(), ndarray, Page (+13 more)

### Community 57 - "PRD: Security, RBAC & Audit"
Cohesion: 0.15
Nodes (21): The first title rule that matches the opening lines of page 1. A short letter…, title_prior(), body(), client(), drain(), fake_chat_json(), packet_pdf(), page() (+13 more)

### Community 58 - "ui.tsx · test_gpu_lock.py"
Cohesion: 0.15
Nodes (21): _started(), _ago(), _blocks(), _dead_pid(), lk(), _main_db(), fixture, The machine-wide GPU lock (app/gpu_lock.py): hold and release, stale locks, who… (+13 more)

### Community 59 - "classify.py"
Cohesion: 0.14
Nodes (20): _plan_split(), Find the documents inside a long file (model calls run here, outside any open…, classify(), family_counts(), fnol_prior(), keyword_prior(), needs_image(), _opening() (+12 more)

### Community 60 - "Coverage.tsx"
Cohesion: 0.16
Nodes (18): PageProfile, boundaries(), _family_label(), join(), label(), _new_id(), _opens(), Part (+10 more)

### Community 61 - "pipeline.py"
Cohesion: 0.13
Nodes (22): AC-055: Create a Claim and Locate It by Claim ID, AC-058: Parallel Stage Processing With Configured Dependencies, Claim ID (Shared Claim Identifier), Assignment-Based Claim-Level Access Scopes, Claim-Level Status Model, Claim Status: Pending Approval, End-to-End Claim Workflow (Nine Steps), Success Measure: Workflow Reliability (+14 more)

### Community 62 - "Settlement API & Approvals"
Cohesion: 0.14
Nodes (20): demo_users(), Login, logout(), me(), BaseModel, get, post, Request (+12 more)

### Community 63 - "config.py"
Cohesion: 0.11
Nodes (14): _ctx(), _ollama_url(), App settings, loaded from backend/.env (no extra dependency)., NUM_CTX_MODEL="qwen3-vl:4b-instruct=4096" -> {model: context size}. Models not…, OLLAMA_URL with "localhost" read as 127.0.0.1. On Windows "localhost" resolves…, Settings, finding_key(), fval() (+6 more)

### Community 64 - "eval/calibrate.py"
Cohesion: 0.20
Nodes (20): collect(), family(), fit_stage(), fixtures(), load_doc(), load_records(), main(), _peers() (+12 more)

### Community 65 - "Document Loading & OCR"
Cohesion: 0.16
Nodes (15): _addr(), Attachment, _content(), html_to_text(), _leaves(), parse(), Parsed, Outlook / RFC 822 emails (.eml): headers, body text, attachments, and a reading… (+7 more)

### Community 66 - "Claim Workspace & Overview UI · claim_data.py"
Cohesion: 0.10
Nodes (19): compilerOptions, isolatedModules, jsx, lib, module, moduleResolution, noEmit, resolveJsonModule (+11 more)

### Community 67 - "Seed Data & API Tests · test_api_contract.py"
Cohesion: 0.17
Nodes (20): AI Capability: Entity Resolution, Duplicate Detection (Flag With Evidence, Never Silently Delete), Data Entity: Estimate / Estimate Line, Data Entity: Invoice / Invoice Line, MVP 3 - Cost Review, Potential Leakage, EST-01: Estimate Extraction, EST-02: Version Management (+12 more)

### Community 68 - "Stage Views & Decisions API · post"
Cohesion: 0.17
Nodes (15): finding_view(), _amount(), by_status(), estimate_view(), _join(), Decimal, AC-046: potential (open), evidence requested, confirmed and dismissed amounts…, Finding (+7 more)

### Community 69 - "checkpoints.py"
Cohesion: 0.15
Nodes (17): bind(), count(), current(), drop(), get(), put(), Call checkpoints (Session A3, 14 Nov 2026): every model answer a running job…, The job bound to this thread, or None. (+9 more)

### Community 70 - "Coverage.tsx · Coverage.tsx"
Cohesion: 0.13
Nodes (14): end_batch(), Let the current batch run without waiting (Ollama places the model itself,…, The GPU queue ran dry: an override lasts for one batch only., run_anyway(), Machine, A fake 4 GB card, Ollama and the apps on it. `apps`: name -> (pid, MB)., test_a_copy_at_a_lower_step_runs_through_the_batch_and_is_measured_again_at_the_next(), test_a_copy_at_ollamas_own_placement_is_kept_during_a_run_anyway() (+6 more)

### Community 71 - "find()"
Cohesion: 0.14
Nodes (19): _figure_ocr(), _figures(), Pictures of paper on a text page: their OCR rows join the page's text-layer…, fig-v1 (vision/figures.py): the page's pictures, their kinds and captions, in…, _confident_words(), find(), inside(), line_items() (+11 more)

### Community 72 - "ui.tsx · replay_claim.py"
Cohesion: 0.20
Nodes (15): Api, _arg(), counts(), main(), _norm(), _password(), Connection, Path (+7 more)

### Community 73 - "Brand Logo"
Cohesion: 0.21
Nodes (17): drain(), fake_chat_json(), make_docx(), make_eml(), png(), Intake of emails (.eml), spreadsheets (.xlsx, .csv) and Word files (.docx):…, sov_csv(), sov_rows() (+9 more)

### Community 74 - "PRD: Monetary Calculations"
Cohesion: 0.24
Nodes (8): clean(), font(), Reading copies: emails, sheets and Word files rendered to a plain PDF with a…, Running text, wrapped at word boundaries to the measured page width., (font file, or None for base-14 Helvetica; the Font used to measure text)., Lines onto pages, with a running header and a page footer., Characters of `text` that fit in `room` points, cut at a column bar or a space…, Writer

### Community 75 - "Claim"
Cohesion: 0.22
Nodes (15): Claim, Decision, completeness(), duplicate_candidates(), _pages_text(), Session, Initial claim review rules (PRD 5.4): FNOL validations, document completeness,…, _refs() (+7 more)

### Community 76 - "Coverage.tsx · Coverage.tsx · test_gpu_guard.py"
Cohesion: 0.18
Nodes (15): parse_counters(), `pid_N_luid_X_phys_0=bytes` lines -> {pid: MB} on one adapter. A laptop lists…, recent_closes(), Verdict, _Db, _lane(), GPU guard (services/gpu.py), its place in the GPU lane (jobs.py) and its API…, test_a_failing_guard_never_fails_the_job() (+7 more)

### Community 77 - "config.py · test_figures.py"
Cohesion: 0.14
Nodes (14): client(), _drain(), _found(), _jpeg(), made(), fixture, Photos printed inside PDFs (vision/figures.py, fig-v1): found with their kind…, Qwen3-VL repeated one limitation until the output cap, so the summary after it… (+6 more)

### Community 78 - "Stage Views & Decisions API · BaseModel"
Cohesion: 0.18
Nodes (16): close_app(), CloseApp, gpu_status(), _loopback(), BaseModel, get, Session, User (+8 more)

### Community 79 - "ensure()"
Cohesion: 0.15
Nodes (17): health(), get, enabled(), ensure(), _override_on(), planned_layers(), How long a GPU job waits for memory before it runs anyway with Ollama's own…, Every other Ollama model out, with its VRAM released (the provider waits for… (+9 more)

### Community 80 - "fnol.py"
Cohesion: 0.18
Nodes (13): candidates(), opens_with_title(), FNOL detection (fnol-v1): scores a document's first pages, or an email's own…, (the line can be a title, its text without an email subject prefix). Short…, Score the given pages together (a document's first pages, an email's body, or a…, A first-notice title on a title-like line among the page's first OPEN_LINES…, A document's first pages; an email's whole body (its reading copy holds only…, Where in one document a first notice may sit: (first page, last page, score),… (+5 more)

### Community 81 - "PRD: Integrations & Roadmap"
Cohesion: 0.23
Nodes (15): attach_captions(), _band_runs(), _bottom(), Figure, _line_ids(), Figures on PDF pages: the pictures a page carries, and what each one is. A…, The words of a row that the seed words belong to: the seed, grown left and…, Each row of the band that has words over the figure's width: (its run of words,… (+7 more)

### Community 82 - "Financials.tsx"
Cohesion: 0.24
Nodes (12): estimate_totals(), _estimate_v1_lines(), _estimate_v2_lines(), _inv(), InvLine, invoice_total(), leakage(), Line (+4 more)

### Community 83 - "Sandbox Demo Prep"
Cohesion: 0.18
Nodes (16): _background(), build(), _invoice_scan(), _logo(), main(), _photo(), Page, Path (+8 more)

### Community 84 - "Evidence & Initial Review UI"
Cohesion: 0.20
Nodes (13): _automation_words(), blocks(), _end(), has_macros(), _pdf_ok(), plain_pdf(), Path, Word files (.docx): the reading copy is made by Microsoft Word when it is… (+5 more)

### Community 85 - "Sandbox Photo Upload"
Cohesion: 0.18
Nodes (15): arith_ok(), _d(), grounded_rows(), parse(), parse_cells(), Deterministic table rows from a document's own text lines (estimate and invoice…, One table row, or None. Layout: code | description | qty | unit | price | total…, A wrapped cell sits directly under the line above (within ~1.3 line heights),… (+7 more)

### Community 86 - "Core Models, DB & Auth"
Cohesion: 0.20
Nodes (14): Page, file_doc(), first_page(), page_of(), pages_of(), Page, Session, Documents and their pages, including child documents. A long file can be split… (+6 more)

### Community 87 - "reread.py"
Cohesion: 0.20
Nodes (14): crop(), _describe(), plan(), _priority(), Targeted re-read of one disputed value (reread-v1, A4, 14 Nov 2026). Whole…, Read one value again from its region at 300 DPI. Returns the answer with its…, A disputed value with a place to look: the second reader disagrees, a check or…, The box to read: the model's evidence lines and, on the same page, the second… (+6 more)

### Community 88 - "Core Models, DB & Auth · segments.py"
Cohesion: 0.29
Nodes (13): create_children(), duplicate_of(), _jac(), _ocr_in(), page_sets(), Document, Session, Child documents over page ranges of a long file (segment-v1): creating them,… (+5 more)

### Community 89 - "ground()"
Cohesion: 0.18
Nodes (14): confidence(), Return {status, match, lines, refs, ocr_conf}. status:…, _result(), _union(), verify(), _arith(), _check_field(), _cross_checks() (+6 more)

### Community 90 - "Coverage.tsx · profile.py"
Cohesion: 0.25
Nodes (13): doc_ids(), _family(), _fnol_title(), _markers(), _norm_head(), profile(), profile_page(), VPage (+5 more)

### Community 91 - "Financials.tsx · test_build3.py"
Cohesion: 0.31
Nodes (12): _doc(), _field(), _row(), test_adjuster_and_coverage_screens_and_decisions(), build_claim(), _estimate(), _flag(), _line() (+4 more)

### Community 92 - "Claim Intake UI"
Cohesion: 0.20
Nodes (14): Bluepond.ai, Internally Consistent End-to-End Sample Claim Before UAT, David Carter (Sample Adjuster), Property Claim Review & Settlement PRD v1.0, Prototype Issue: Estimate Line Items Do Not Sum to the Displayed RCV, Prototype Issue: Leakage Category Exclusivity and Amount Basis, Prototype Issue: Sample UI Dates Must Not Be Used as Real Dates, Nine-Screen Reference UI Board (Figure A1) (+6 more)

### Community 93 - "pipeline.py · long.py"
Cohesion: 0.23
Nodes (13): Append-Only Audit Trail, Role-Based Access Control (RBAC), Report: Audit/Export, SET-03: Decision Capture, WRK-06: Activity Timeline, Risk: Sensitive Claim Data Exposure, Auditor / Read-only Reviewer, Claims Handler (+5 more)

### Community 94 - "api/settlement.py · workflow.py"
Cohesion: 0.30
Nodes (11): approvals_for(), derive_claim_status(), doc_counts(), ensure_stages(), next_action(), Approval, Claim, Document (+3 more)

### Community 95 - "Evidence & Initial Review UI · segments.py"
Cohesion: 0.20
Nodes (12): _aligned(), _area(), crop(), _inter(), _iou(), _join(), Tiles of one picture (strips a scanner or PDF writer cut it into) and stacked…, The figure as the page shows it (JPEG): at the picture's own resolution when… (+4 more)

### Community 96 - "frontend"
Cohesion: 0.25
Nodes (9): api_route, lifespan(), Request, Queue a rule pass for every open claim the rules have already run on, so its…, recheck_open_claims(), spa(), Startup re-check (app.main.recheck_open_claims): rules re-run only on claims…, test_startup_recheck_leaves_claims_without_a_rule_pass_alone() (+1 more)

### Community 97 - "PRD: Intake & Non-Functional"
Cohesion: 0.25
Nodes (10): _nvidia_smi(), _partial_array(), Local model provider (Ollama). One GPU lane: calls are serialised process-wide…, Keep every complete top-level field of a cut-off or broken JSON object. Returns…, After an unload: read nvidia-smi afresh (not the 10 s cache) until the used…, Complete elements of a JSON array that may be cut off. Returns (elements,…, salvage_json(), _settle_vram() (+2 more)

### Community 98 - "Financials.tsx · imagecheck.py"
Cohesion: 0.27
Nodes (7): _gps(), hamming(), _km(), metadata(), date, Photo metadata and quality signals (no model). Authenticity signals are review…, signals()

### Community 99 - "ui.tsx · ClaimsList.tsx"
Cohesion: 0.33
Nodes (9): _arg(), gpu_mem(), main(), main_alive(), ollama_ps(), Path, queue_state(), Exit 0 only when the main app is not working through jobs, so a GPU step here… (+1 more)

### Community 100 - "Reports.tsx · generate_long.py"
Cohesion: 0.42
Nodes (9): build(), email_page(), main(), _page(), photo_pages(), policy_forms(), Long synthetic files for the splitting eval (seed/out/LONG), and the documents…, _wrap() (+1 more)

### Community 101 - "Financials.tsx · test_build2.py"
Cohesion: 0.20
Nodes (3): Build #2: FNOL vs adjuster comparison, coverage proposals and reviewer…, One photo can carry several review signals, so each finding's title names its…, test_every_photo_review_signal_has_its_own_title()

### Community 102 - "test_photo_check.py"
Cohesion: 0.38
Nodes (9): _answers(), _image(), _jpeg(), _no_model(), _png(), Photo check (classify.photo_check, photo-check-v1): an uploaded image with few…, test_a_photo_is_typed_by_rule_without_a_model_call(), test_an_uploaded_damage_photo_is_filed_as_a_photo_by_rule() (+1 more)

### Community 103 - "Core Models, DB & Auth · api/__init__.py"
Cohesion: 0.36
Nodes (8): _arg(), load(), main(), Connection, Path, Compare a claim processed by the main app (old pipeline) with its replay in…, _ro(), _secs()

### Community 104 - "models.py · schemas.py"
Cohesion: 0.39
Nodes (8): active_jobs(), copy(), main(), Keep a copy of the processed demo database and put it back after a rehearsal.…, SQLite online backup: a consistent copy that includes pages still in the WAL…, server_up(), summary(), Path

### Community 105 - "Image Authenticity Checks"
Cohesion: 0.39
Nodes (8): call(), caps(), main(), placement(), _probe(), How much of each model fits on the 4 GB card, and how fast it runs there (Phase…, smi(), unload_all()

### Community 106 - "Evidence & Initial Review UI · segments.py · eval/figures.py"
Cohesion: 0.39
Nodes (7): analyse(), detect(), main(), Path, Figure eval: photos printed inside PDFs (seed/generate_figures.py) found,…, Rules only: the scores and the (truth, found) pairs., One photo call per matched photo, with the context the pipeline would send…

### Community 107 - "reports.py"
Cohesion: 0.29
Nodes (7): card(), free_for_model(), ollama_ps(), Total, used and free MB from nvidia-smi, or None (no NVIDIA driver, or the card…, What the card would have free with every Ollama model unloaded: total minus…, Free MB once a closed app's memory is released (polled briefly)., _settle()

### Community 108 - "ui.tsx · main()"
Cohesion: 0.47
Nodes (5): main(), _opt(), The machine-wide GPU lock from the command line (the lock itself is…, The program to start. On Windows a relative path like .venv/Scripts/python…, _resolve()

### Community 109 - "need_steps()"
Cohesion: 0.50
Nodes (5): need_mb(), need_steps(), (MB for the planned placement, MB for the lowest forced step), margins…, VRAM the model's planned placement needs (GPU_LAYERS first step plus the…, test_need_steps()

### Community 110 - "State"
Cohesion: 0.40
Nodes (5): _set(), State, fresh_guard(), fixture, Guard on, a clean state, the test ladder, and nothing slow or real underneath.

### Community 111 - "generate_hard.py"
Cohesion: 0.60
Nodes (4): degrade(), main(), Path, Degraded scans of the synthetic documents, for calibrating the field confidence…

### Community 112 - "main_health()"
Cohesion: 0.67
Nodes (4): main_alive(), main_health(), (alive, health): whether the main claims app answers on :8000, and its…, test_only_the_claims_app_on_8000_counts_as_the_main_app()

### Community 113 - "models.py · col_letter()"
Cohesion: 0.50
Nodes (3): col_letter(), The cells read on one sheet row in A1 notation, e.g. SOV!A5:K5 (the name quoted…, A 0-based column index as its letters: 0 -> A, 25 -> Z, 26 -> AA.

### Community 114 - "other_parts()"
Cohesion: 0.50
Nodes (4): other_parts(), parts(), The building parts a line names, one form each ("walls" and "wall", "shelving"…, Each line names a building part the other does not: walls and ceiling are…

### Community 115 - "PRD: Intake & Non-Functional · fetch_photos.py"
Cohesion: 0.50
Nodes (3): main(), Download the openly licensed damage photos used for the photo bake-off and the…, RuntimeError

### Community 116 - "Seed Data & API Tests · User"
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
- **172 isolated node(s):** `Item`, `Form`, `Step`, `StepState`, `ReconFilter` (+167 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **49 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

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
- **Why does `DocContent` connect `DocContent` to `rows.py`, `Document`, `confidence.py`, `Stage Views & Decisions API`, `extract.py`, `kv.py`, `__main__.py`, `test_accuracy.py`, `Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)`, `test_rows.py`, `estimate.py · test_phase1.py`, `Page`, `PRD: Security, RBAC & Audit`, `classify.py`, `Coverage.tsx`, `eval/calibrate.py`, `fnol.py`, `Sandbox Photo Upload`, `reread.py`, `ground()`, `Coverage.tsx · profile.py`, `test_photo_check.py`?**
  _High betweenness centrality (0.024) - this node is a cross-community bridge._
- **Why does `Document` connect `Document` to `Reports.tsx`, `AIOutput`, `Reports.tsx · generate_long.py`, `test_photo_check.py`, `Brand Logo`, `Claim`, `Job`, `config.py · test_figures.py`, `api/settlement.py · review.py`, `Stage Views & Decisions API`, `Review Actions & Documents UI`, `Seed Data & API Tests · claim_data.py`, `Core Models, DB & Auth`, `PRD: Security, RBAC & Audit`, `test_fnol.py`?**
  _High betweenness centrality (0.021) - this node is a cross-community bridge._
- **Why does `OllamaProvider` connect `OllamaProvider` to `PRD: Intake & Non-Functional`, `test_rule_precision.py`, `Coverage.tsx · Coverage.tsx · test_gpu_guard.py`, `Job`, `estimate.py · test_phase1.py`?**
  _High betweenness centrality (0.016) - this node is a cross-community bridge._