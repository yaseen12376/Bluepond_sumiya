# Graph Report - practical-sinoussi-594728  (2026-11-21)

## Corpus Check
- 199 files · ~278,881 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 3789 nodes · 9448 edges · 192 communities (141 shown, 51 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 636 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- models.py
- Review Actions & Documents UI
- PRD: Settlement, Approval & Closure
- rows.py
- Claim Workspace & Overview UI
- Descriptions.tsx
- ui.tsx
- services/evidence.py
- test_segment.py
- generate_scanned_figures.py · generate_figures.py
- Document
- services/descriptions.py
- api/settlement.py
- Claims API & Stage Sign-off
- estimate.py
- ClaimLayout.tsx
- Coverage.tsx · Coverage.tsx
- ClaimLayout.tsx · ClaimLayout.tsx
- Adjuster & Coverage Rules
- Property Claim Review & Settlement Application
- ui.tsx · Reports.tsx
- settle()
- vision/photo_claims.py
- Extraction Grounding Checks
- Reports.tsx
- photo.py
- test_api_contract.py
- Financials.tsx
- Settlement Screen
- services/descriptions.py · photo.py
- kv.py
- ollama.py
- gpu.py
- sentence_mentions()
- Frontend Dependencies
- ui.tsx · Reports.tsx · initial.py
- Photo Analysis
- test_room_repeats.py
- Coverage.tsx · Page
- estimate.py · stages.py
- Stage Views & Decisions API
- Adjuster & Coverage Screens
- Seed Data & API Tests · test_api_contract.py
- test_fnol.py
- generate_scanned_figures.py
- api/settlement.py · review.py
- test_descriptions.py
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)
- models.py · Screen 8: Invoices & Financial Validation
- api/evidence.py
- backfill.py
- estimate.py · Screen 9: Settlement Review, Approval and Closure
- api.ts
- intake.py
- Adjuster & Coverage Rules · AIOutput
- test_photo_v4.py
- Image Authenticity Checks
- now()
- ui.tsx · Dashboard.tsx · autoclose_match()
- Financials.tsx · api/settlement.py
- Documents API · documents.py
- PRD: Security, RBAC & Audit
- intake.py · register()
- pipeline.py
- scan_figures.py
- Brand Logo
- End-to-End Claim Workflow (Nine Steps)
- Seed Data & API Tests · test_api_contract.py · photo_page()
- reports.py
- vision/figures.py
- PRD: Integrations & Roadmap
- row_mentions()
- ui.tsx · ClaimsList.tsx
- eval/photo_claims.py
- test_segment.py · estimate.py
- Core Models, DB & Auth · test_segment.py
- PRD: Monetary Calculations
- Vision Tasks & CLI
- row_mentions() · jobs.py
- Documents API · storage.py
- Evidence & Initial Review UI
- Reports.tsx · facts.py
- Core Models, DB & Auth · jobs.py
- Documents API
- ollama.py · ollama.py
- Settlement API & Approvals
- PRD: Intake & Non-Functional · config.py
- scans.py
- Sandbox Photo Upload
- Deterministic Table Parsing
- models.py · models.py
- pipeline.py · long.py
- main.py · claim_data.py
- Claim Intake UI
- eval/descriptions.py
- ui.tsx · test_gpu_lock.py
- vision/figures.py · reread.py
- models.py · models.py · test_evidence.py
- sandbox_photos.py
- Documents API · register()
- Adjuster & Coverage Rules · AIOutput · Line
- PRD: Intake & Non-Functional · demo_snapshot.py
- question_text()
- Ollama Provider
- question_text() · Role-Based Access Control (RBAC)
- intake.py · storage.py
- app/gpu_lock.py
- Coverage.tsx · Coverage.tsx · _Db
- Seed Data & API Tests · User
- Settlement API & Approvals · get
- test_segment.py · estimate.py · test_photo_check.py
- patch
- ui.tsx · replay_claim.py
- ui.tsx · test_gpu_lock.py · test_a_restarted_job_resumes_at_its_next_call()
- Settlement API & Approvals · get · compare_runs.py
- Settlement Screen · schemas.py
- Approval
- Extraction Grounding Checks · Group
- Seed Data & API Tests
- Claim Workspace & Overview UI · schemas.py
- test_descriptions.py · _main_db()
- intake.py · intake.py
- ollama.py · vision/calibrate.py
- Ollama Provider · Busy
- Documents API · storage.py · storage.py
- api/settlement.py · BaseModel
- ui.tsx · replay_claim.py · fresh_guard()
- batch_decide_gpu.sh
- batch_decide_long_gpu.sh
- eval/__init__.py
- post
- Dashboard.tsx · ok()
- Review Actions & Documents UI · User
- ui.tsx · RuntimeError
- User · User · app/__init__.py
- User · User · User · User
- Extraction Grounding Checks · AIOutput
- Deterministic Table Parsing · _Resp
- Deterministic Table Parsing · _Resp · get
- Deterministic Table Parsing · _Resp · post
- Deterministic Table Parsing · _Resp · Request
- Seed Data & API Tests · claim_data.py · Claim
- providers/__init__.py
- Core Models, DB & Auth · Claim
- tasks/__init__.py
- Path
- tests/__init__.py
- Vision Tasks & CLI · Claim
- Image Authenticity Checks · fixture
- vite.config.ts
- get
- Vision Tasks & CLI · Parsed
- test_segment.py · parametrize
- PRD: Security, RBAC & Audit · VPage
- App Package
- Response
- Coverage.tsx · Coverage.tsx · fixture
- Core Models, DB & Auth · handler
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker) · Image
- Core Models, DB & Auth · Job
- Page
- Sandbox Demo Prep
- Request
- User · User · User
- Claim
- Claim · Claim
- Claim · Claim · Claim
- date
- SimpleNamespace
- User
- date · date
- test_photo_v4.py · Box
- test_photo_v4.py · Image
- Path · Path
- parametrize
- Claim · Claim · Claim · Claim
- Connection
- Correction
- Photo Analysis · Finding
- ui.tsx · hold() · fixture
- Extraction Grounding Checks · handler
- JobLease
- Line
- User · User

## God Nodes (most connected - your core abstractions)
1. `DocContent` - 101 edges
2. `cx()` - 87 edges
3. `Document` - 61 edges
4. `Page` - 59 edges
5. `Claim` - 56 edges
6. `User` - 56 edges
7. `Line` - 44 edges
8. `ts` - 41 edges
9. `money()` - 41 edges
10. `AIOutput` - 37 edges

## Surprising Connections (you probably didn't know these)
- `first_page()` --uses--> `Document`  [INFERRED]
  backend/app/services/docs.py → backend/app/models.py
- `c_locked()` --uses--> `Claim`  [INFERRED]
  backend/app/api/claims.py → backend/app/models.py
- `create_claim()` --uses--> `Claim`  [INFERRED]
  backend/app/api/claims.py → backend/app/models.py
- `dashboard()` --uses--> `Claim`  [INFERRED]
  backend/app/api/claims.py → backend/app/models.py
- `list_claims()` --uses--> `Claim`  [INFERRED]
  backend/app/api/claims.py → backend/app/models.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Decision Architecture: AI Proposes, Rules Validate, People Decide** — prd_principle_ai_proposes_rules_validate_people_decide, prd_ai_services, prd_business_rule_catalogue, prd_hitl_review [EXTRACTED 1.00]
- **Nine-Screen End-to-End Claim Workflow (Dashboard Through Settlement and Closure)** — prd_screen_claims_dashboard, prd_screen_claim_intake, prd_screen_claim_workspace, prd_screen_initial_claim_review, prd_screen_policy_coverage_review, prd_screen_adjuster_findings_review, prd_screen_estimate_analysis, prd_screen_invoices_financial_validation, prd_screen_settlement_approval_closure [EXTRACTED 1.00]
- **Settlement Calculation Components (RCV/ACV, Depreciation, Deductible, Prior Payments, Adjustments to Net Settlement)** — prd_rcv, prd_depreciation, prd_acv, prd_deductible, prd_prior_payments, prd_financial_adjustments, prd_net_settlement_consideration, prd_entity_settlement_recommendation [EXTRACTED 1.00]

## Communities (192 total, 51 thin omitted)

### Community 0 - "models.py"
Cohesion: 0.04
Nodes (72): api_route, _ctx(), _ollama_url(), App settings, loaded from backend/.env (no extra dependency)., NUM_CTX_MODEL="qwen3-vl:4b-instruct=4096" -> {model: context size}. Models not…, OLLAMA_URL with "localhost" read as 127.0.0.1. On Windows "localhost" resolves…, Settings, _add_missing_columns() (+64 more)

### Community 1 - "Review Actions & Documents UI"
Cohesion: 0.04
Nodes (75): api, Adjuster, ClaimLayout, ClaimsList, Coverage, Dashboard, Descriptions, Documents (+67 more)

### Community 2 - "PRD: Settlement, Approval & Closure"
Cohesion: 0.03
Nodes (74): Amt(), CategoryBreakdown(), FLAG, FlagChip(), ReadMethod(), Signed(), Tone, Changes() (+66 more)

### Community 3 - "rows.py"
Cohesion: 0.06
Nodes (73): aligned_lines(), _cells(), check(), _clusters(), Col, _cost(), dec(), _dedupe() (+65 more)

### Community 4 - "Claim Workspace & Overview UI"
Cohesion: 0.06
Nodes (73): draw_boxes(), main(), Path, Vision CLI for fast prompt/model iteration. python -m app.vision.cli <file>…, DocContent, _budget(), Call, _chars() (+65 more)

### Community 5 - "Descriptions.tsx"
Cohesion: 0.04
Nodes (62): boxStyle(), cellLabel(), Ctx, docOf(), EvidenceDrawer(), EvidenceProvider(), EvidenceReq, SourceButton() (+54 more)

### Community 6 - "ui.tsx"
Cohesion: 0.05
Nodes (66): date(), dateTime(), money(), todayIso(), usePhotos(), CauseTerm(), Proposal(), Financials() (+58 more)

### Community 7 - "services/evidence.py"
Cohesion: 0.07
Nodes (60): _plan_split(), Find the documents inside a long file (model calls run here, outside any open…, load(), main(), FNOL fixtures (seed/generate_docs.fnol_fixtures): is each of the four forms a…, adjuster(), build(), estimate() (+52 more)

### Community 8 - "test_segment.py"
Cohesion: 0.11
Nodes (56): activity(), audit_view(), c_locked(), claim_eta(), claim_jobs(), ClaimIn, ClaimPatch, complete_stage() (+48 more)

### Community 9 - "generate_scanned_figures.py · generate_figures.py"
Cohesion: 0.07
Nodes (54): Page, children(), file_doc(), first_page(), is_active(), ordered(), page_of(), pages_of() (+46 more)

### Community 10 - "Document"
Cohesion: 0.07
Nodes (47): Document, A page range of its parent's file: no bytes or pages of its own., build(), _cats(), compare_cause(), compare_circumstances(), compare_location(), compare_scope() (+39 more)

### Community 11 - "services/descriptions.py"
Cohesion: 0.07
Nodes (52): action_of(), area_key(), area_of_location(), areas_in(), build(), _claims_by_damage(), collect(), _comparable() (+44 more)

### Community 12 - "api/settlement.py"
Cohesion: 0.07
Nodes (53): annotate(), assess(), auc(), calibrate(), ece(), Example, examples_from_records(), explain() (+45 more)

### Community 13 - "Claims API & Stage Sign-off"
Cohesion: 0.05
Nodes (47): DecisionControl(), DecisionOption, OUTCOME, OutcomeIcon(), outcomeTone(), StageTitle(), TONE_ON, VarianceGauge() (+39 more)

### Community 14 - "estimate.py"
Cohesion: 0.06
Nodes (53): acv_share(), _anchor(), build(), _cites(), colhdr(), component(), flags(), heading() (+45 more)

### Community 15 - "ClaimLayout.tsx"
Cohesion: 0.06
Nodes (41): ApiError, InitialReview, Photos, ValidationList(), isDone(), STAGE_PERM, StageBar(), useCanStage() (+33 more)

### Community 16 - "Coverage.tsx · Coverage.tsx"
Cohesion: 0.08
Nodes (50): amount_label(), bottom_line(), bottom_line_job(), build(), _cached(), check(), clip(), _date_known() (+42 more)

### Community 17 - "ClaimLayout.tsx · ClaimLayout.tsx"
Cohesion: 0.07
Nodes (40): Overview, useHealth(), etaText(), foldRulePasses(), isActive(), JOB_LABEL, JobsBanner(), JobsList() (+32 more)

### Community 18 - "Adjuster & Coverage Rules"
Cohesion: 0.08
Nodes (49): counterfactuals(), _date(), _digit_variants(), format_ok(), label_right(), The OCR words (text, score) on the evidence lines that make up the value: words…, Wrong answers a reader could have given for this field, as extracted fields…, Calibration label: would a reviewer accept the value? As the eval's same_value,… (+41 more)

### Community 19 - "Property Claim Review & Settlement Application"
Cohesion: 0.06
Nodes (50): AC-063: Payment and Closure Statuses Based on Confirmed Evidence, AC-064: Final Claim Pack Holds Documents, Calculations, Exceptions, Approvals and Payment History, AI Capability: Document Classification, AI Capability: Image Analysis, Cause of Loss, Final Claim Pack, Claim Status: Payment Processing, Claim Status: Settled (+42 more)

### Community 20 - "ui.tsx · Reports.tsx"
Cohesion: 0.11
Nodes (46): confirm_fnol(), dismiss_fnol(), _fnol_target(), FnolChoice, initial_review(), insights(), insights_summary(), _label() (+38 more)

### Community 21 - "settle()"
Cohesion: 0.12
Nodes (47): enqueue(), handler(), classify_job(), _cls_output(), _confidence(), content_for(), crosscheck_job(), enqueue_classify() (+39 more)

### Community 22 - "vision/photo_claims.py"
Cohesion: 0.08
Nodes (42): _component_of(), _listed(), _mask(), _negated(), The text with the areas blanked out, so "sales floor" is no floor and "first…, The damage a sentence says is not there ("no visible mould", "free of cracks"):…, The mentions one sentence makes, and the context it leaves for the next…, The parts listed next to a damage word in its clause, each with its own… (+34 more)

### Community 23 - "Extraction Grounding Checks"
Cohesion: 0.09
Nodes (45): page_mentions(), The mentions of one page's lines (a report page): sentence by sentence, each…, _claim_refs(), _crop_hash(), evidence_job(), _expand(), _family(), _holder() (+37 more)

### Community 24 - "Reports.tsx"
Cohesion: 0.05
Nodes (41): @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, dependencies, @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, lucide-react (+33 more)

### Community 25 - "photo.py"
Cohesion: 0.08
Nodes (35): compactUsd, copyText(), EmailCard(), INACTIVE, KindIcon(), PARTS, short(), SovCard() (+27 more)

### Community 26 - "test_api_contract.py"
Cohesion: 0.08
Nodes (29): chat_json(), One structured call, as providers.ollama.OllamaProvider.chat_json (same answer…, client(), _jpeg(), login(), fixture, Contract tests for the endpoints the React screens read: response shapes match…, Regression: numpy booleans in the photo quality check made every photo ingest… (+21 more)

### Community 27 - "Financials.tsx"
Cohesion: 0.12
Nodes (38): Approval, approval_view(), ApprovalIn, calc_view(), calculate(), close_claim(), CloseIn, closure_state() (+30 more)

### Community 28 - "Settlement Screen"
Cohesion: 0.11
Nodes (33): Money, Decimal stored as exact text (SQLite has no decimal type). Never float., Calculation, fmt(), Decimal, q(), RS-DEMO-1 money rule: Decimal only, two places, rounded half up. The rounding…, Display text for notes and reports, e.g. $172,052.00 or -$1,500.00. Never… (+25 more)

### Community 29 - "services/descriptions.py · photo.py"
Cohesion: 0.09
Nodes (36): question_key(), photo_verify_schema(), One answer per question q1..qn, shaped by the question's kind…, analyze_photo(), _ask_round(), box_format(), _box_words(), _clean() (+28 more)

### Community 30 - "kv.py"
Cohesion: 0.10
Nodes (33): kind_of(), _after_label(), _candidates(), Cell, compare(), is_table_header(), KV, _line_h() (+25 more)

### Community 31 - "ollama.py"
Cohesion: 0.08
Nodes (22): _nvidia_smi(), ollama_log(), OllamaProvider, Path, After an unload: read nvidia-smi afresh (not the 10 s cache) until the used…, What is loaded and how much of it sits in VRAM. `degraded` means layers that…, Will `model` with forced layers fit? Free = card total minus what other apps…, Where the model sat for the call just made: the share of it in VRAM (size_vram… (+14 more)

### Community 32 - "gpu.py"
Cohesion: 0.09
Nodes (34): _audit(), cached_holders(), card(), free_for_model(), holders(), _make_room(), manual_close(), _names() (+26 more)

### Community 33 - "sentence_mentions()"
Cohesion: 0.11
Nodes (29): enabled(), end_batch(), ensure(), _override_on(), planned_layers(), How long a GPU job waits for memory before it runs anyway with Ollama's own…, Before a GPU job: make room for `model` on the GPU, or say why not (the lane…, Let the current batch run without waiting (Ollama places the model itself,… (+21 more)

### Community 34 - "Frontend Dependencies"
Cohesion: 0.10
Nodes (34): applicable(), coverage(), data(), _demo_for(), demo_list_for(), item_for(), line_unit(), months_apart() (+26 more)

### Community 35 - "ui.tsx · Reports.tsx · initial.py"
Cohesion: 0.12
Nodes (31): Claim, Decision, Payment, finding_key(), fval(), invoices(), payment_evidence(), Session (+23 more)

### Community 36 - "Photo Analysis"
Cohesion: 0.11
Nodes (30): grouping(), ({row: group}, "room" | "section" | None). Rows without one are compared with…, _demo_claims(), _dups(), _fake_model(), _l(), _page(), _ps() (+22 more)

### Community 37 - "test_room_repeats.py"
Cohesion: 0.10
Nodes (26): FindingSink, Session, Deterministic rule catalogue (ruleset RS-DEMO-1). Rules turn facts into…, run_all(), fetch(), main(), path_of(), Path (+18 more)

### Community 38 - "Coverage.tsx · Page"
Cohesion: 0.13
Nodes (31): Context, field_signals(), page_quality(), quality_blur(), quality_low_contrast(), Line id -> its OCR words (x0, x1, text, score): the live `_words` of a freshly…, Sharpness and contrast of a page image, at a 1,275 px width: the variance of…, 0 for a good scan (>= SHARP_REF), 1 at SHARP_FLOOR and below, on a log scale… (+23 more)

### Community 39 - "estimate.py · stages.py"
Cohesion: 0.12
Nodes (30): _figure_ocr(), _figures(), group_rows(), _image_ocr(), keep_words(), Line, load(), load_image() (+22 more)

### Community 40 - "Stage Views & Decisions API"
Cohesion: 0.09
Nodes (31): COMPARE_LABEL, CompareTable(), DISP_LABEL, DispMode, FieldTable(), FindingActions(), FindingList(), isOpenFinding() (+23 more)

### Community 41 - "Adjuster & Coverage Screens"
Cohesion: 0.11
Nodes (33): AI Capability: OCR and Extraction, Claim Data Model and Traceability, Date of Loss, Policy Deductible, Data Entity: Adjuster Report, Data Entity: Claim (Canonical Claim Record), Data Entity: Coverage Assessment, Data Entity: Damage Item (+25 more)

### Community 42 - "Seed Data & API Tests · test_api_contract.py"
Cohesion: 0.12
Nodes (30): attach_captions(), _band_runs(), _bottom(), _confident_words(), Figure, find(), inside(), _line_ids() (+22 more)

### Community 43 - "test_fnol.py"
Cohesion: 0.12
Nodes (29): _doc(), _doc_with_pages(), _fake(), _lines(), SimpleNamespace, FNOL detection (vision/fnol.py, classify-v3 and v4): the four forms a first…, The model typed a document FNOL that does not read like one while another does…, test_a_model_fnol_that_does_not_read_like_one_gives_way_to_the_rules_pick() (+21 more)

### Community 44 - "generate_scanned_figures.py"
Cohesion: 0.12
Nodes (27): BarList(), CountUp(), Donut(), join(), played, prefersReducedMotion(), Ring(), Skeleton() (+19 more)

### Community 45 - "api/settlement.py · review.py"
Cohesion: 0.14
Nodes (29): _ai(), audit_csv(), _dec(), _evals(), _event_view(), _exceptions(), _files(), _hours() (+21 more)

### Community 46 - "test_descriptions.py"
Cohesion: 0.13
Nodes (29): hold(), _mine(), norm(), The live holder, or None. A stale lock is removed on the way., Hold the lock for one measurement. Re-entrant within a process and for children…, Before a model call in a server. Returns at once in the main checkout, when no…, read(), _started() (+21 more)

### Community 47 - "Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)"
Cohesion: 0.14
Nodes (27): amount(), _cell(), _cents(), _column(), detect_sov(), find_sov(), _is_sov(), _map() (+19 more)

### Community 48 - "models.py · Screen 8: Invoices & Financial Validation"
Cohesion: 0.11
Nodes (30): AI Capability: Entity Resolution, AI Capability: Exception Detection, Business Rule Catalogue (Configurable Rule Groups), Duplicate Detection (Flag With Evidence, Never Silently Delete), Data Entity: Estimate / Estimate Line, Data Entity: Invoice / Invoice Line, Success Measure: Exception Usefulness, MVP 3 - Cost Review (+22 more)

### Community 49 - "api/evidence.py"
Cohesion: 0.13
Nodes (28): demo_users(), Login, logout(), me(), Session, User, Usernames and roles for the demo login picker (never passwords)., accept_proposals() (+20 more)

### Community 50 - "backfill.py"
Cohesion: 0.10
Nodes (29): AC-056: Documents Uploaded, Validated, Classified and Linked to the Correct Claim, AC-057: Extracted Data Editable While Machine Output and Evidence Are Retained, AC-059: Coverage, Estimate, Invoice and Financial Findings Are Evidence-Linked and Reviewable, AC-060: Financial Amounts Reproducible From Stored Inputs and Rule Versions, AI Capability: Estimate/Invoice Comparison, AI Governance, AI Capability: AI Insights Assistant, AI Output Contract (+21 more)

### Community 51 - "estimate.py · Screen 9: Settlement Review, Approval and Closure"
Cohesion: 0.12
Nodes (29): AC-061: Exceptions Can Be Assigned, Dispositioned, Waived and Audited, AC-062: Settlement Approval Follows Authority and Segregation-of-Duties Controls, Configurable Approval Authority Limits and Delegation, Authorised Override or Waiver With Recorded Reason, Claim Status: Closed, Open Decision: Approval Authority Bands, Delegation and Segregation, Data Entity: Approval, Data Entity: Exception (+21 more)

### Community 52 - "api.ts"
Cohesion: 0.10
Nodes (29): API Design Principles, Asynchronous Jobs and Webhooks, Correlation IDs and Trace Context, Open Decision: Intake Channels in Release 1, Desktop-First Responsive Enterprise Web Application, Data Entity: Audit Event, Data Entity: Document, Idempotency Keys (Claim Creation, Document Upload, Payment Initiation) (+21 more)

### Community 53 - "intake.py"
Cohesion: 0.13
Nodes (23): main(), Long-file eval (--set long): are the documents inside long files found, and…, One part of a file, as a segment is read: its pages keep their numbers, and the…, _score_fields(), _sets(), _sub(), calibrated(), calibrated_summary() (+15 more)

### Community 54 - "Adjuster & Coverage Rules · AIOutput"
Cohesion: 0.12
Nodes (25): Rule-read rows of every table in the document (estimate and invoice line items,…, read(), Fake, _ids(), _invoice_doc(), _match(), parametrize, Session A (A2/A3): table rows read by rules (vision/rows.py), what is left to… (+17 more)

### Community 55 - "test_photo_v4.py"
Cohesion: 0.11
Nodes (25): available(), caption_items(), _center_in(), detect(), _layout(), photos_in(), picture_share(), Photos printed on scanned sheets (plan step 3a, scan-v1, 19 Nov 2026). fig-v1… (+17 more)

### Community 56 - "Image Authenticity Checks"
Cohesion: 0.10
Nodes (25): Intake, ACCEPT, BY_EXT, BY_TYPE, Dropzone(), extOf(), OLD_OFFICE, take() (+17 more)

### Community 57 - "now()"
Cohesion: 0.15
Nodes (21): Embedding, A text's vector for matching by meaning (services/rules/semantic.py), one per…, cached(), clean(), cpu_embed(), _free_ram_mb(), key(), mode() (+13 more)

### Community 58 - "ui.tsx · Dashboard.tsx · autoclose_match()"
Cohesion: 0.10
Nodes (27): Actual Cash Value (ACV), Claim Exposure (Current Exposure), Decimal Arithmetic for Financial Values (No Binary Floating-Point), Open Decision: Required Document Formats, Open Decision: Geography, Currency, Language and Date Conventions, Open Decision: Retention and Compliance Obligations, Open Decision: Service Levels (SLAs), Open Decision: Settlement Methodology and Calculation Order (+19 more)

### Community 59 - "Financials.tsx · api/settlement.py"
Cohesion: 0.15
Nodes (25): AuditEvent, _amount(), by_status(), download_pack(), download_report(), estimate_view(), _event(), _file_event() (+17 more)

### Community 60 - "Documents API · documents.py"
Cohesion: 0.17
Nodes (24): correct_type(), doc_view(), _file(), get_doc(), _latest_cls(), list_docs(), original(), page_image() (+16 more)

### Community 61 - "PRD: Security, RBAC & Audit"
Cohesion: 0.16
Nodes (22): _layers(), GPU_LAYERS="qwen3.5:4b=33:3900/32:2800,qwen3:4b-instruct-2507-q4_K_M=37:3250"…, doc(), _estimate(), _fake_cls(), _filler(), _lm(), page() (+14 more)

### Community 62 - "intake.py · register()"
Cohesion: 0.14
Nodes (23): Page, Page images are read lazily: a 600-page document's text work never touches its…, _estimate(), page_cells(), _pdf_cells(), VPage, Cell x-ranges spread over the line box by character count (no word positions…, Per line, the x-range of each " | " cell, from the word positions stored at… (+15 more)

### Community 63 - "pipeline.py"
Cohesion: 0.16
Nodes (19): _above(), _below(), _box(), build(), build_pages(), main(), Document, Path (+11 more)

### Community 64 - "scan_figures.py"
Cohesion: 0.14
Nodes (20): PageProfile, Counts only (for job payloads and logs)., summary(), boundaries(), _family_label(), join(), label(), _new_id() (+12 more)

### Community 65 - "Brand Logo"
Cohesion: 0.14
Nodes (22): gpu_proc_mb(), gpu_used_mb(), main(), med(), page_text(), Runner memory probe (19 Nov 2026, plan step 1a): does Ollama's model runner…, (dedicated, shared) GPU memory of one process, from Windows' GPU Process Memory…, The runner's prompt-cache lines in Ollama's server log written since `since`:… (+14 more)

### Community 66 - "End-to-End Claim Workflow (Nine Steps)"
Cohesion: 0.12
Nodes (24): AC-055: Create a Claim and Locate It by Claim ID, AC-058: Parallel Stage Processing With Configured Dependencies, Claim ID (Shared Claim Identifier), Assignment-Based Claim-Level Access Scopes, Claim-Level Status Model, Claim Status: Pending Approval, End-to-End Claim Workflow (Nine Steps), AI Guardrail: No Invented Facts (Explicit Not Found / Needs Review States) (+16 more)

### Community 67 - "Seed Data & API Tests · test_api_contract.py · photo_page()"
Cohesion: 0.12
Nodes (22): analyse(), detect(), main(), Path, Figure eval: photos printed inside PDFs (seed/generate_figures.py) found,…, Rules only: the scores and the (truth, found) pairs., One photo call per matched photo, with the context the pipeline would send…, _aligned() (+14 more)

### Community 68 - "reports.py"
Cohesion: 0.16
Nodes (21): check_all(), check_photo(), claim_view(), damage_descriptions(), _name(), photo_evidence(), AIOutput, Document (+13 more)

### Community 69 - "vision/figures.py"
Cohesion: 0.19
Nodes (21): collect(), family(), fit_stage(), fixtures(), load_doc(), load_records(), main(), _peers() (+13 more)

### Community 70 - "PRD: Integrations & Roadmap"
Cohesion: 0.13
Nodes (21): alive(), enabled(), lock_path(), main_alive(), main_busy(), main_health(), _main_queue(), _paused() (+13 more)

### Community 71 - "row_mentions()"
Cohesion: 0.15
Nodes (11): JobLease, The server process running a running job, with its heartbeat…, _alive(), Session, Whether the process still runs: the same pid with the same start time. None…, Whether a live server holds the lease: this runner, or another whose process…, Running jobs that no live server holds go back to the queue, or fail once they…, Heartbeat for this runner's leases, and the same recovery as at start for jobs… (+3 more)

### Community 72 - "ui.tsx · ClaimsList.tsx"
Cohesion: 0.13
Nodes (21): answer_for(), The model's raw answer to one question, as settle() reads it. `to_box` turns a…, analyze_photo_v4(), caption_match_of(), check_claims(), photo-v4: the verdict on each claim (photo_claims.Claim) about one photo. Three…, photo-v3's caption chip from the caption's claims, so the viewer and the review…, photo-v4 in photo-v3's shape (observations with boxes, the caption chip,… (+13 more)

### Community 73 - "eval/photo_claims.py"
Cohesion: 0.14
Nodes (19): close_app(), CloseApp, gpu_status(), _loopback(), BaseModel, get, Session, User (+11 more)

### Community 74 - "test_segment.py · estimate.py"
Cohesion: 0.14
Nodes (20): image_for_model(), Downscale an image for a VLM call. Returns JPEG bytes and the size sent., Does the (image part of the) rendered page look like a scanned document rather…, scan_like(), classify(), family_counts(), fnol_prior(), keyword_prior() (+12 more)

### Community 75 - "Core Models, DB & Auth · test_segment.py"
Cohesion: 0.18
Nodes (19): The first title rule that matches the opening lines of page 1. A short letter…, title_prior(), body(), drain(), fake_chat_json(), packet_pdf(), page(), _pp() (+11 more)

### Community 76 - "PRD: Monetary Calculations"
Cohesion: 0.18
Nodes (19): client(), drain(), fake_chat_json(), make_docx(), make_eml(), png(), fixture, Intake of emails (.eml), spreadsheets (.xlsx, .csv) and Word files (.docx):… (+11 more)

### Community 77 - "Vision Tasks & CLI"
Cohesion: 0.14
Nodes (19): BUSY_STATES, CHIP, chipOf(), clock(), DOT, GpuPanel(), HolderRow(), layersOf() (+11 more)

### Community 78 - "row_mentions() · jobs.py"
Cohesion: 0.18
Nodes (18): Job, eta(), _pages(), pick(), priority_for(), rates(), In-process job queue on the `jobs` table. Two lanes: cpu (ingest/OCR, rules)…, A document's pages: known after ingest; before it, a PDF's own page count… (+10 more)

### Community 79 - "Documents API · storage.py"
Cohesion: 0.15
Nodes (18): backfill(), candidates(), pdf_of(), Document, Path, Session, Photos in files that were read before photos were looked for (plan step 3f, 19…, The PDF a file's pages were read from: the file itself, or the reading copy of… (+10 more)

### Community 80 - "Evidence & Initial Review UI"
Cohesion: 0.21
Nodes (19): apply(), _groups(), _is_pdf(), _page_words(), ndarray, Page, A second OCR look at unsure numbers (ocr-reread-v1, A4, 14 Nov 2026). Ingest…, The same token, read better: as many digit groups (one more or fewer when a… (+11 more)

### Community 81 - "Reports.tsx · facts.py"
Cohesion: 0.10
Nodes (19): compilerOptions, isolatedModules, jsx, lib, module, moduleResolution, noEmit, resolveJsonModule (+11 more)

### Community 82 - "Core Models, DB & Auth · jobs.py"
Cohesion: 0.16
Nodes (14): _addr(), Attachment, _content(), html_to_text(), _leaves(), parse(), Parsed, Outlook / RFC 822 emails (.eml): headers, body text, attachments, and a reading… (+6 more)

### Community 83 - "Documents API"
Cohesion: 0.16
Nodes (18): _cell_refs(), looks_like_email(), _parts_sum(), Decimal, Files into a claim: what a file is (sniff), how it becomes a Document…, Sheet row -> [(page, Line)] of its reading-copy row (a row too wide for the…, Refs to one sheet row's reading-copy lines that also name the sheet cells they…, Classification, totals and one location row per SOV row, each citing its… (+10 more)

### Community 84 - "ollama.py · ollama.py"
Cohesion: 0.13
Nodes (16): call_stats(), _http(), _partial_array(), ProviderError, RuntimeError, Local model provider (Ollama). One GPU lane: calls are serialised process-wide…, Keep every complete top-level field of a cut-off or broken JSON object. Returns…, One keep-alive connection pool for every Ollama request. A fresh httpx.get()… (+8 more)

### Community 85 - "Settlement API & Approvals"
Cohesion: 0.20
Nodes (15): Api, _arg(), counts(), main(), _norm(), _password(), Connection, Path (+7 more)

### Community 86 - "PRD: Intake & Non-Functional · config.py"
Cohesion: 0.24
Nodes (8): clean(), font(), Reading copies: emails, sheets and Word files rendered to a plain PDF with a…, Running text, wrapped at word boundaries to the measured page width., (font file, or None for base-14 Helvetica; the Font used to measure text)., Lines onto pages, with a running header and a page footer., Characters of `text` that fit in `room` points, cut at a column bar or a space…, Writer

### Community 87 - "scans.py"
Cohesion: 0.18
Nodes (15): clip(), _automation_words(), blocks(), _end(), has_macros(), _pdf_ok(), plain_pdf(), Path (+7 more)

### Community 88 - "Sandbox Photo Upload"
Cohesion: 0.15
Nodes (14): client(), _drain(), _found(), _jpeg(), made(), fixture, Photos printed inside PDFs (vision/figures.py, fig-v1): found with their kind…, Qwen3-VL repeated one limitation until the output cap, so the summary after it… (+6 more)

### Community 89 - "Deterministic Table Parsing"
Cohesion: 0.20
Nodes (16): version_view(), delta(), hrefs(), hval(), line_view(), money(), plain(), Decimal (+8 more)

### Community 90 - "models.py · models.py"
Cohesion: 0.15
Nodes (15): damage_words(), What a statement's damage word says, for people: the first reading of its word…, claim(), _inventory(), _line_row(), _ms(), fixture, Damage descriptions compared across documents (services/descriptions.py,… (+7 more)

### Community 91 - "pipeline.py · long.py"
Cohesion: 0.18
Nodes (13): candidates(), opens_with_title(), FNOL detection (fnol-v1): scores a document's first pages, or an email's own…, (the line can be a title, its text without an email subject prefix). Short…, Score the given pages together (a document's first pages, an email's body, or a…, A first-notice title on a title-like line among the page's first OPEN_LINES…, A document's first pages; an email's whole body (its reading copy holds only…, Where in one document a first notice may sit: (first page, last page, score),… (+5 more)

### Community 92 - "main.py · claim_data.py"
Cohesion: 0.24
Nodes (12): estimate_totals(), _estimate_v1_lines(), _estimate_v2_lines(), _inv(), InvLine, invoice_total(), leakage(), Line (+4 more)

### Community 93 - "Claim Intake UI"
Cohesion: 0.18
Nodes (16): _auto_running(), autoclose_match(), autoclose_names(), base(), close_app(), _env_list(), _post_close(), protected() (+8 more)

### Community 94 - "eval/descriptions.py"
Cohesion: 0.19
Nodes (15): _background(), build(), _invoice_scan(), _logo(), main(), _photo(), Page, Path (+7 more)

### Community 95 - "ui.tsx · test_gpu_lock.py"
Cohesion: 0.20
Nodes (13): bind(), count(), current(), drop(), get(), put(), Call checkpoints (Session A3, 14 Nov 2026): every model answer a running job…, The job bound to this thread, or None. (+5 more)

### Community 96 - "vision/figures.py · reread.py"
Cohesion: 0.20
Nodes (14): crop(), _describe(), plan(), _priority(), Targeted re-read of one disputed value (reread-v1, A4, 14 Nov 2026). Whole…, Read one value again from its region at 300 DPI. Returns the answer with its…, A disputed value with a place to look: the second reader disagrees, a check or…, The box to read: the model's evidence lines and, on the same page, the second… (+6 more)

### Community 97 - "models.py · models.py · test_evidence.py"
Cohesion: 0.21
Nodes (13): claim(), fake_model(), _page(), _photo(), _png(), fixture, Photos as evidence (services/evidence.py): photo references in the file's text,…, Teardown: this module's claim leaves no queued job behind. Its documents are… (+5 more)

### Community 98 - "sandbox_photos.py"
Cohesion: 0.24
Nodes (12): claims_of(), _damage_true(), label(), main(), Photo-claim eval (photo-v4): does the photo check confirm what the text truly…, True or false for the photo's truth; None when the truth says nothing about it…, A photo's claims from all its texts, each once: (claim, label, index of the…, run() (+4 more)

### Community 99 - "Documents API · register()"
Cohesion: 0.24
Nodes (14): dedupe_pool(), file_attachments(), file_figures(), Document, Path, Session, A new Document for the file (a repeat of an identical file is kept and marked),…, (copy path, its storage path, facts for doc.meta, objects for the next step)… (+6 more)

### Community 100 - "Adjuster & Coverage Rules · AIOutput · Line"
Cohesion: 0.22
Nodes (13): arith_ok(), _d(), grounded_rows(), parse(), parse_cells(), Deterministic table rows from a document's own text lines (estimate and invoice…, One table row, or None. Layout: code | description | qty | unit | price | total…, A wrapped cell sits directly under the line above (within ~1.3 line heights),… (+5 more)

### Community 101 - "PRD: Intake & Non-Functional · demo_snapshot.py"
Cohesion: 0.18
Nodes (7): _doc(), _field(), Build #2: FNOL vs adjuster comparison, coverage proposals and reviewer…, One photo can carry several review signals, so each finding's title names its…, _row(), test_adjuster_and_coverage_screens_and_decisions(), test_every_photo_review_signal_has_its_own_title()

### Community 102 - "question_text()"
Cohesion: 0.20
Nodes (14): Bluepond.ai, Internally Consistent End-to-End Sample Claim Before UAT, David Carter (Sample Adjuster), Property Claim Review & Settlement PRD v1.0, Prototype Issue: Estimate Line Items Do Not Sum to the Displayed RCV, Prototype Issue: Leakage Category Exclusivity and Amount Basis, Prototype Issue: Sample UI Dates Must Not Be Used as Real Dates, Nine-Screen Reference UI Board (Figure A1) (+6 more)

### Community 103 - "Ollama Provider"
Cohesion: 0.19
Nodes (6): blobs(), LlamaServer, llama.cpp's llama-server run directly (plan step 1c, 19 Nov 2026): the A/B…, The GGUF files behind an Ollama model name: {"model": path, "projector": path |…, The one llama-server process: started for a (model, vision) setup, replaced…, The extraction eval with llama-server run directly in place of Ollama (plan…

### Community 104 - "question_text() · Role-Based Access Control (RBAC)"
Cohesion: 0.23
Nodes (13): Append-Only Audit Trail, Role-Based Access Control (RBAC), Report: Audit/Export, SET-03: Decision Capture, WRK-06: Activity Timeline, Risk: Sensitive Claim Data Exposure, Auditor / Read-only Reviewer, Claims Handler (+5 more)

### Community 105 - "intake.py · storage.py"
Cohesion: 0.26
Nodes (11): found_differences(), _lines(), main(), _matches(), mentions_of(), Cross-document description eval (plan step 3d): one claim file written out as…, What services/descriptions.collect reads from the database, read from the…, As descriptions.build shows them: each difference once, on its area's card or… (+3 more)

### Community 106 - "app/gpu_lock.py"
Cohesion: 0.30
Nodes (11): approvals_for(), derive_claim_status(), doc_counts(), ensure_stages(), next_action(), Approval, Claim, Document (+3 more)

### Community 107 - "Coverage.tsx · Coverage.tsx · _Db"
Cohesion: 0.29
Nodes (10): attach_captions(), Captions for the photos found inside sheets. The page's layout is the side…, _items(), _lines(), _photo(), Photos printed on scanned sheets (vision/scan_figures.py, scan-v1): the pixel…, test_a_grid_takes_the_row_below_and_body_text_beside_a_photo_is_no_caption(), test_a_sheet_photo_is_filed_with_how_it_was_found() (+2 more)

### Community 108 - "Seed Data & API Tests · User"
Cohesion: 0.27
Nodes (7): _gps(), hamming(), _km(), metadata(), date, Photo metadata and quality signals (no model). Authenticity signals are review…, signals()

### Community 109 - "Settlement API & Approvals · get"
Cohesion: 0.33
Nodes (9): _arg(), gpu_mem(), main(), main_alive(), ollama_ps(), Path, queue_state(), Exit 0 only when the main app is not working through jobs, so a GPU step here… (+1 more)

### Community 110 - "test_segment.py · estimate.py · test_photo_check.py"
Cohesion: 0.38
Nodes (9): _answers(), _image(), _jpeg(), _no_model(), _png(), Photo check (classify.photo_check, photo-check-v1): an uploaded image with few…, test_a_photo_is_typed_by_rule_without_a_model_call(), test_an_uploaded_damage_photo_is_filed_as_a_photo_by_rule() (+1 more)

### Community 111 - "patch"
Cohesion: 0.36
Nodes (8): main(), _match(), _norm(), Path, Scan-figure eval: photos printed on scanned sheets…, run(), similarity(), test_photos_on_scanned_sheets_are_found_and_captioned()

### Community 112 - "ui.tsx · replay_claim.py"
Cohesion: 0.36
Nodes (7): Verdict, _Db, _lane(), test_a_failing_guard_never_fails_the_job(), test_a_gpu_job_waits_with_its_reason_then_runs_with_a_fresh_start(), test_a_stopping_server_leaves_the_waiting_job_for_the_next_start(), test_jobs_without_a_model_or_with_the_guard_off_go_straight_on()

### Community 113 - "ui.tsx · test_gpu_lock.py · test_a_restarted_job_resumes_at_its_next_call()"
Cohesion: 0.25
Nodes (8): _started(), _dead_pid(), jobdb(), _ollama_http(), A database of its own: recovery looks at every running job, and must never…, Ollama's HTTP answers, faked under the real chat_json (so its checkpoint lookup…, test_a_restarted_job_resumes_at_its_next_call(), test_recovery_takes_only_jobs_no_live_server_holds()

### Community 114 - "Settlement API & Approvals · get · compare_runs.py"
Cohesion: 0.36
Nodes (8): _arg(), load(), main(), Connection, Path, Compare a claim processed by the main app (old pipeline) with its replay in…, _ro(), _secs()

### Community 115 - "Settlement Screen · schemas.py"
Cohesion: 0.39
Nodes (8): active_jobs(), copy(), main(), Keep a copy of the processed demo database and put it back after a rehearsal.…, SQLite online backup: a consistent copy that includes pages still in the WAL…, server_up(), summary(), Path

### Community 116 - "Approval"
Cohesion: 0.39
Nodes (8): call(), caps(), main(), placement(), _probe(), How much of each model fits on the 4 GB card, and how fast it runs there (Phase…, smi(), unload_all()

### Community 117 - "Extraction Grounding Checks · Group"
Cohesion: 0.32
Nodes (3): Group, One picture: its first copy (checked), the other copies, the numbers it carries…, The claims to check on `doc_id` (the first copy: every copy's texts; a crop:…

### Community 118 - "Seed Data & API Tests"
Cohesion: 0.43
Nodes (7): cross_doc(), _photo_name(), Document, Session, Evidence rules (plan step 3, 19 Nov 2026): review signals from the photo checks…, run(), text_photo()

### Community 119 - "Claim Workspace & Overview UI · schemas.py"
Cohesion: 0.36
Nodes (7): extraction_schema(), field_schema(), Document classes (PRD 6) and the fields/tables extracted from each. Field kinds…, One object per call: the requested fields (all of the type's fields when…, EXTRACT_SPARSE: only the fields a page group prints, as a list, so a group that…, sparse_schema(), _table_schema()

### Community 120 - "test_descriptions.py · _main_db()"
Cohesion: 0.32
Nodes (8): _ago(), _main_db(), A main database with a jobs table: rows of (status, started_at, finished_at),…, 19 Nov: the main app answered on :8000 with nothing running while its database…, RUN_JOBS=off: :8000 serves main for browsing, its health reports jobs.paused,…, test_a_job_runner_that_is_off_holds_nothing_back(), test_a_paused_main_queue_does_not_hold_measurements(), test_main_queue_counts_only_while_the_main_app_answers()

### Community 121 - "intake.py · intake.py"
Cohesion: 0.33
Nodes (7): action(), best_match(), _compatible(), lexical(), meaning(), (estimate line, score, how) for an invoice charge: by the line code it carries…, The estimate line closest in meaning to a charge no line matches otherwise,…

### Community 122 - "ollama.py · vision/calibrate.py"
Cohesion: 0.48
Nodes (6): calibrate(), image(), interpret(), iou(), main(), Bounding-box convention calibration. Draws shapes at known positions, asks the…

### Community 123 - "Ollama Provider · Busy"
Cohesion: 0.33
Nodes (5): Busy, hold(wait=False) found the lock taken, or the main app working through jobs., main(), Download the openly licensed damage photos used for the photo bake-off and the…, RuntimeError

### Community 124 - "Documents API · storage.py · storage.py"
Cohesion: 0.47
Nodes (5): abs_path(), derived_path(), Path, Originals are immutable and content-addressed (sha256); derived page images…, save_original()

### Community 125 - "api/settlement.py · BaseModel"
Cohesion: 0.47
Nodes (5): main(), _opt(), The machine-wide GPU lock from the command line (the lock itself is…, The program to start. On Windows a relative path like .venv/Scripts/python…, _resolve()

### Community 126 - "ui.tsx · replay_claim.py · fresh_guard()"
Cohesion: 0.40
Nodes (5): _set(), State, fresh_guard(), fixture, Guard on, a clean state, the test ladder, and nothing slow or real underneath.

### Community 127 - "batch_decide_gpu.sh"
Cohesion: 0.50
Nodes (3): OLLAMA_URL, batch_decide_gpu.sh script, st()

### Community 128 - "batch_decide_long_gpu.sh"
Cohesion: 0.50
Nodes (3): OLLAMA_URL, batch_decide_long_gpu.sh script, st()

### Community 129 - "eval/__init__.py"
Cohesion: 0.60
Nodes (4): degrade(), main(), Path, Degraded scans of the synthetic documents, for calibrating the field confidence…

### Community 130 - "post"
Cohesion: 0.50
Nodes (3): col_letter(), The cells read on one sheet row in A1 notation, e.g. SOV!A5:K5 (the name quoted…, A 0-based column index as its letters: 0 -> A, 25 -> Z, 26 -> AA.

### Community 131 - "Dashboard.tsx · ok()"
Cohesion: 0.50
Nodes (3): ok(), Response, Sandbox only: make the reviewer decisions that come before settlement on the…

### Community 132 - "Review Actions & Documents UI · User"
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
- **192 isolated node(s):** `AuthState`, `Item`, `ToastT`, `Variant`, `Sec` (+187 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **51 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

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
- **Why does `DocContent` connect `Claim Workspace & Overview UI` to `models.py`, `rows.py`, `services/evidence.py`, `api/settlement.py`, `Adjuster & Coverage Rules`, `settle()`, `kv.py`, `Coverage.tsx · Page`, `estimate.py · stages.py`, `Adjuster & Coverage Rules · AIOutput`, `PRD: Security, RBAC & Audit`, `intake.py · register()`, `scan_figures.py`, `vision/figures.py`, `test_segment.py · estimate.py`, `Core Models, DB & Auth · test_segment.py`, `Evidence & Initial Review UI`, `pipeline.py · long.py`, `vision/figures.py · reread.py`, `Adjuster & Coverage Rules · AIOutput · Line`, `test_segment.py · estimate.py · test_photo_check.py`?**
  _High betweenness centrality (0.034) - this node is a cross-community bridge._
- **Why does `Page` connect `intake.py · register()` to `models.py · models.py · test_evidence.py`, `rows.py`, `Claim Workspace & Overview UI`, `Coverage.tsx · Page`, `estimate.py · stages.py`, `Core Models, DB & Auth · test_segment.py`, `test_segment.py · estimate.py · test_photo_check.py`, `Evidence & Initial Review UI`, `settle()`, `Adjuster & Coverage Rules · AIOutput`, `PRD: Security, RBAC & Audit`, `kv.py`?**
  _High betweenness centrality (0.016) - this node is a cross-community bridge._
- **Why does `Job` connect `row_mentions() · jobs.py` to `models.py`, `ui.tsx · Reports.tsx · initial.py`, `row_mentions()`, `test_segment.py`, `Core Models, DB & Auth · test_segment.py`, `test_segment.py · estimate.py · test_photo_check.py`, `ui.tsx · test_gpu_lock.py · test_a_restarted_job_resumes_at_its_next_call()`, `settle()`, `Adjuster & Coverage Rules · AIOutput`, `PRD: Security, RBAC & Audit`?**
  _High betweenness centrality (0.010) - this node is a cross-community bridge._