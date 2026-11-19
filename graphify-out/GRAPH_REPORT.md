# Graph Report - sumaiya_proj  (2026-11-19)

## Corpus Check
- 195 files · ~275,303 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 3738 nodes · 9553 edges · 192 communities (142 shown, 50 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 672 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- models.py
- Reports.tsx
- api/settlement.py
- app/gpu_lock.py
- Dashboard.tsx
- test_segment.py
- Core Models, DB & Auth
- Claim Workspace & Overview UI
- api/settlement.py · ui.tsx
- documents.py
- User
- Frontend Dependencies
- Document
- Adjuster & Coverage Rules
- Financials.tsx
- cx()
- Review Actions & Documents UI
- Coverage.tsx
- Stage Views & Decisions API
- Sandbox Photo Upload
- PRD: Security, RBAC & Audit
- report.py
- PRD: Intake & Non-Functional
- DocContent
- ui.tsx
- Property Claim Review & Settlement Application
- Deterministic Table Parsing
- Estimate & Financials Screens
- Photo Analysis
- Vision Tasks & CLI
- ts
- estimate.py
- reports.py · Writer
- patch
- Claim Workspace & Overview UI · claim_data.py
- Core Models, DB & Auth · Line
- PRD: Workflow & Status Model
- Coverage.tsx · grounding.py
- Claim Report & Pack
- Adjuster & Coverage Screens
- Documents API
- Claims API & Stage Sign-off
- estimate.py · stages.py
- Extraction Grounding Checks
- Image Authenticity Checks
- refresh()
- config.py
- Ollama Provider
- reports.py · word.py
- PRD: Monetary Calculations
- ui.tsx · Dashboard.tsx
- Adjuster & Coverage Rules · AIOutput · Line
- pipeline.py · long.py
- Brand Logo
- Seed Data & API Tests · claim_data.py
- Evidence & Initial Review UI · segments.py
- frontend
- models.py · checkpoints.py
- Seed Data & API Tests · test_api_contract.py
- Stage Views & Decisions API · BaseModel
- Photo Analysis · money.py
- Stage Views & Decisions API · post
- Adjuster & Coverage Rules · AIOutput
- reports.py
- Claim Intake UI
- ui.tsx · ClaimsList.tsx
- Core Models, DB & Auth · api/__init__.py
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)
- App Package
- now()
- models.py · schemas.py
- ui.tsx · Layout.tsx
- test_removal.py
- api.ts
- Logo.tsx
- TypeScript Config
- Deterministic Table Parsing · _Resp
- sandbox_photos.py
- Approval
- Settlement API & Approvals
- Seed Data & API Tests
- Seed Data & API Tests · User
- User · Writer
- reports.py · settle()
- User · User
- Coverage.tsx · Coverage.tsx
- eval/__init__.py
- ui.tsx · services/settlement.py
- api/__init__.py
- post
- app/__init__.py
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker) · build()
- providers/__init__.py
- run()
- User · User · coverage.py
- User · User · generate_figures.py
- PRD: Estimate & Invoice Validation
- ui.tsx · services/settlement.py · row_mentions()
- User · User · test_api_contract.py
- Image Authenticity Checks · skipif
- Request
- tasks/__init__.py
- Path
- Review Actions & Documents UI · User
- User · User · demo_snapshot.py
- conftest.py
- tests/__init__.py
- Vision Tasks & CLI · Claim
- vite.config.ts
- Evidence & Initial Review UI · User
- Image Authenticity Checks · fixture
- image_for_model()
- Document Loading & OCR
- holders()
- rules/evidence.py
- Vision Tasks & CLI · Parsed
- Coverage.tsx · Coverage.tsx · .chat_json()
- Coverage.tsx · Coverage.tsx · _get()
- Response
- Settlement Screen
- manual_close()
- sections()
- Seed Data & API Tests · claim_data.py · ollama.py
- Coverage.tsx · Coverage.tsx · .layers()
- Seed Data & API Tests · test_api_contract.py · Sov
- vision/calibrate.py
- scripts/gpu_lock.py
- need_steps()
- Coverage.tsx · Coverage.tsx · .gpu_status()
- fetch_layout_model.py
- generate_hard.py
- Seed Data & API Tests · test_api_contract.py · clip()
- vercel.json
- Adjuster & Coverage Screens · _ask_round()
- batch_evidence_gpu.sh
- intake/__init__.py
- sandbox_photos.py · sandbox_photos.py
- AIOutput
- Document Loading & OCR · Response
- patch · patch
- Document Loading & OCR · Claim
- patch · patch
- User · User
- reports.py · Writer · Claim
- post · post
- Approval · Approval
- BaseModel
- Claim
- User · User
- BaseModel · BaseModel
- post · post
- User · User
- Request · Request
- RuntimeError
- Document · Document
- AIOutput · AIOutput
- Document · Document
- Claim · Claim
- User · User
- api.ts · Job
- Claim · Claim
- Claim · Claim
- Claim · Claim
- Claim · Claim
- date
- Settlement Screen · SimpleNamespace
- User · User
- Sandbox Demo Prep
- date · date
- Path · Path
- parametrize
- Box
- Claim · Claim
- Connection
- Correction
- Finding
- get
- handler
- Image
- Job
- api.ts · JobLease
- Line
- Page
- User · User

## God Nodes (most connected - your core abstractions)
1. `DocContent` - 104 edges
2. `cx()` - 95 edges
3. `Claim` - 70 edges
4. `Page` - 67 edges
5. `User` - 64 edges
6. `Document` - 63 edges
7. `Job` - 49 edges
8. `Line` - 45 edges
9. `AIOutput` - 43 edges
10. `ts` - 41 edges

## Surprising Connections (you probably didn't know these)
- `counterfactuals()` --uses--> `Line`  [INFERRED]
  backend/app/vision/confidence.py → backend/app/vision/document.py
- `field_signals()` --uses--> `Line`  [INFERRED]
  backend/app/vision/confidence.py → backend/app/vision/document.py
- `_result()` --uses--> `Line`  [INFERRED]
  backend/app/vision/grounding.py → backend/app/vision/document.py
- `_union()` --uses--> `Line`  [INFERRED]
  backend/app/vision/grounding.py → backend/app/vision/document.py
- `verify()` --uses--> `Line`  [INFERRED]
  backend/app/vision/grounding.py → backend/app/vision/document.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Decision Architecture: AI Proposes, Rules Validate, People Decide** — prd_principle_ai_proposes_rules_validate_people_decide, prd_ai_services, prd_business_rule_catalogue, prd_hitl_review [EXTRACTED 1.00]
- **Nine-Screen End-to-End Claim Workflow (Dashboard Through Settlement and Closure)** — prd_screen_claims_dashboard, prd_screen_claim_intake, prd_screen_claim_workspace, prd_screen_initial_claim_review, prd_screen_policy_coverage_review, prd_screen_adjuster_findings_review, prd_screen_estimate_analysis, prd_screen_invoices_financial_validation, prd_screen_settlement_approval_closure [EXTRACTED 1.00]
- **Settlement Calculation Components (RCV/ACV, Depreciation, Deductible, Prior Payments, Adjustments to Net Settlement)** — prd_rcv, prd_depreciation, prd_acv, prd_deductible, prd_prior_payments, prd_financial_adjustments, prd_net_settlement_consideration, prd_entity_settlement_recommendation [EXTRACTED 1.00]

## Communities (192 total, 50 thin omitted)

### Community 0 - "models.py"
Cohesion: 0.04
Nodes (87): api_route, This machine's local AI: the GPU guard's state for the header's GPU panel, Run…, _ctx(), _ollama_url(), App settings, loaded from backend/.env (no extra dependency)., NUM_CTX_MODEL="qwen3-vl:4b-instruct=4096" -> {model: context size}. Models not…, OLLAMA_URL with "localhost" read as 127.0.0.1. On Windows "localhost" resolves…, Settings (+79 more)

### Community 1 - "Reports.tsx"
Cohesion: 0.05
Nodes (76): aligned_lines(), _cells(), check(), _clusters(), Col, _cost(), dec(), _dedupe() (+68 more)

### Community 2 - "api/settlement.py"
Cohesion: 0.04
Nodes (59): api, ApiError, Adjuster, ClaimLayout, ClaimsList, Coverage, Dashboard, Descriptions (+51 more)

### Community 3 - "app/gpu_lock.py"
Cohesion: 0.03
Nodes (77): Amt(), CategoryBreakdown(), FLAG, FlagChip(), ReadMethod(), Signed(), Tone, Changes() (+69 more)

### Community 4 - "Dashboard.tsx"
Cohesion: 0.05
Nodes (71): annotate(), assess(), auc(), calibrate(), Context, _digit_variants(), ece(), Example (+63 more)

### Community 5 - "test_segment.py"
Cohesion: 0.05
Nodes (69): FindingActions(), FindingList(), isOpenFinding(), date(), dateTime(), money(), todayIso(), usePhotos() (+61 more)

### Community 6 - "Core Models, DB & Auth"
Cohesion: 0.06
Nodes (68): Page, Page images are read lazily: a 600-page document's text work never touches its…, _budget(), Call, _chars(), _chunks(), clause_pages(), clause_rows_on() (+60 more)

### Community 7 - "Claim Workspace & Overview UI"
Cohesion: 0.08
Nodes (66): Approval, AuditEvent, _amount(), approval_view(), ApprovalIn, by_status(), calc_view(), calculate() (+58 more)

### Community 8 - "api/settlement.py · ui.tsx"
Cohesion: 0.05
Nodes (50): Photos, Placeholder, ValidationList(), isDone(), STAGE_PERM, StageBar(), useCanStage(), ActionBar() (+42 more)

### Community 9 - "documents.py"
Cohesion: 0.05
Nodes (62): correct_type(), doc_view(), _file(), get_doc(), _latest_cls(), list_docs(), original(), page_image() (+54 more)

### Community 10 - "User"
Cohesion: 0.11
Nodes (58): me(), User, activity(), audit_view(), c_locked(), claim_eta(), claim_jobs(), ClaimIn (+50 more)

### Community 11 - "Frontend Dependencies"
Cohesion: 0.09
Nodes (52): _plan_split(), Find the documents inside a long file (model calls run here, outside any open…, load(), main(), FNOL fixtures (seed/generate_docs.fnol_fixtures): is each of the four forms a…, adjuster(), build(), estimate() (+44 more)

### Community 12 - "Document"
Cohesion: 0.07
Nodes (48): Document, Page, A page range of its parent's file: no bytes or pages of its own., first_page(), is_active(), Documents and their pages, including child documents. A long file can be split…, Takes part in the claim: not a duplicate, failed or retired document, and not a…, _doc() (+40 more)

### Community 13 - "Adjuster & Coverage Rules"
Cohesion: 0.07
Nodes (48): _claim_refs(), _crop_hash(), evidence_job(), _expand(), _family(), Group, _holder(), Index (+40 more)

### Community 14 - "Financials.tsx"
Cohesion: 0.07
Nodes (48): is_deduction(), to_decimal(), _after_label(), _amounts(), _candidates(), Cell, compare(), _dates() (+40 more)

### Community 15 - "cx()"
Cohesion: 0.07
Nodes (45): boxStyle(), cellLabel(), Ctx, docOf(), EvidenceDrawer(), EvidenceProvider(), EvidenceReq, SourceButton() (+37 more)

### Community 16 - "Review Actions & Documents UI"
Cohesion: 0.07
Nodes (46): applicable(), coverage(), data(), _demo_for(), demo_list_for(), item_for(), line_unit(), months_apart() (+38 more)

### Community 17 - "Coverage.tsx"
Cohesion: 0.06
Nodes (44): vars(), SEV_COLOR, circle(), DONE, isWaiting(), SHORT, StageTracker(), stageWord() (+36 more)

### Community 18 - "Stage Views & Decisions API"
Cohesion: 0.12
Nodes (47): enqueue(), handler(), classify_job(), _cls_output(), _confidence(), content_for(), crosscheck_job(), enqueue_classify() (+39 more)

### Community 19 - "Sandbox Photo Upload"
Cohesion: 0.07
Nodes (35): FindingSink, Session, run_all(), estimate_totals(), _estimate_v1_lines(), _estimate_v2_lines(), _inv(), InvLine (+27 more)

### Community 20 - "PRD: Security, RBAC & Audit"
Cohesion: 0.10
Nodes (45): confirm_fnol(), dismiss_fnol(), _fnol_target(), FnolChoice, initial_review(), insights(), insights_summary(), _label() (+37 more)

### Community 21 - "report.py"
Cohesion: 0.08
Nodes (46): amount_label(), bottom_line(), bottom_line_job(), build(), _cached(), check(), clip(), _date_known() (+38 more)

### Community 22 - "PRD: Intake & Non-Functional"
Cohesion: 0.08
Nodes (45): acv_share(), build(), _cites(), component(), delta(), flags(), grouping(), hrefs() (+37 more)

### Community 23 - "DocContent"
Cohesion: 0.08
Nodes (41): draw_boxes(), main(), Path, Vision CLI for fast prompt/model iteration. python -m app.vision.cli <file>…, DocContent, classify(), family_counts(), fnol_prior() (+33 more)

### Community 24 - "ui.tsx"
Cohesion: 0.08
Nodes (40): RunAnyway(), ClaimRow(), ORDER, PhotoClaims(), refsOf(), VERDICT, VerdictPill(), COMPARE_LABEL (+32 more)

### Community 25 - "Property Claim Review & Settlement Application"
Cohesion: 0.05
Nodes (41): @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, dependencies, @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, lucide-react (+33 more)

### Community 26 - "Deterministic Table Parsing"
Cohesion: 0.09
Nodes (34): compactUsd, copyText(), EmailCard(), INACTIVE, KindIcon(), PARTS, short(), SovCard() (+26 more)

### Community 27 - "Estimate & Financials Screens"
Cohesion: 0.10
Nodes (37): _figure_ocr(), _figures(), group_rows(), _image_ocr(), keep_words(), load(), load_image(), load_pdf() (+29 more)

### Community 28 - "Photo Analysis"
Cohesion: 0.07
Nodes (37): AC-063: Payment and Closure Statuses Based on Confirmed Evidence, Claim Status: Payment Processing, Claim Status: Settled, Open Decision: Required Document Formats, Open Decision: Payment Initiation vs External Payment Recording, Open Decision: Approved Pricing Source and Regions, Open Decision: Retention and Compliance Obligations, Open Decision: Service Levels (SLAs) (+29 more)

### Community 29 - "Vision Tasks & CLI"
Cohesion: 0.11
Nodes (32): Money, Decimal stored as exact text (SQLite has no decimal type). Never float., fmt(), Decimal, q(), RS-DEMO-1 money rule: Decimal only, two places, rounded half up. The rounding…, Display text for notes and reports, e.g. $172,052.00 or -$1,500.00. Never…, usd() (+24 more)

### Community 30 - "ts"
Cohesion: 0.09
Nodes (32): BUSY_STATES, CHIP, chipOf(), clock(), DOT, GpuPanel(), HolderRow(), layersOf() (+24 more)

### Community 31 - "estimate.py"
Cohesion: 0.10
Nodes (35): AC-056: Documents Uploaded, Validated, Classified and Linked to the Correct Claim, AC-059: Coverage, Estimate, Invoice and Financial Findings Are Evidence-Linked and Reviewable, AC-060: Financial Amounts Reproducible From Stored Inputs and Rule Versions, AC-061: Exceptions Can Be Assigned, Dispositioned, Waived and Audited, AC-062: Settlement Approval Follows Authority and Segregation-of-Duties Controls, AC-064: Final Claim Pack Holds Documents, Calculations, Exceptions, Approvals and Payment History, Configurable Approval Authority Limits and Delegation, Authorised Override or Waiver With Recorded Reason (+27 more)

### Community 32 - "reports.py · Writer"
Cohesion: 0.13
Nodes (32): _ai(), audit_csv(), _dec(), _evals(), _event_view(), _exceptions(), _files(), _hours() (+24 more)

### Community 33 - "patch"
Cohesion: 0.12
Nodes (31): collect(), family(), fit_stage(), fixtures(), load_doc(), load_records(), main(), _peers() (+23 more)

### Community 34 - "Claim Workspace & Overview UI · claim_data.py"
Cohesion: 0.11
Nodes (32): alive(), enabled(), hold(), lock_path(), main_alive(), main_busy(), main_health(), _main_queue() (+24 more)

### Community 35 - "Core Models, DB & Auth · Line"
Cohesion: 0.11
Nodes (29): Line, Rule-read rows of every table in the document (estimate and invoice line items,…, read(), What the rules read of the document's line-item table and what is left to the…, table_plan(), Fake, _ids(), _invoice_doc() (+21 more)

### Community 36 - "PRD: Workflow & Status Model"
Cohesion: 0.10
Nodes (29): parts(), The building parts a line names, one form each ("walls" and "wall", "shelving"…, _demo_claims(), _dups(), _fake_model(), _l(), _page(), _ps() (+21 more)

### Community 37 - "Coverage.tsx · grounding.py"
Cohesion: 0.12
Nodes (31): counterfactuals(), _date(), Wrong answers a reader could have given for this field, as extracted fields…, _values_in(), confidence(), dates_in(), fuzzy_contains(), id_match() (+23 more)

### Community 38 - "Claim Report & Pack"
Cohesion: 0.11
Nodes (31): _aligned(), attach_captions(), _band_runs(), _bottom(), crop(), _inter(), _iou(), _join() (+23 more)

### Community 39 - "Adjuster & Coverage Screens"
Cohesion: 0.11
Nodes (31): photo_verify_schema(), One answer per question q1..qn, shaped by the question's kind…, analyze_photo(), box_format(), _box_words(), _clean(), context_text(), _count() (+23 more)

### Community 40 - "Documents API"
Cohesion: 0.09
Nodes (25): DecisionControl(), DecisionOption, OUTCOME, OutcomeIcon(), outcomeTone(), StageTitle(), TONE_ON, VarianceGauge() (+17 more)

### Community 41 - "Claims API & Stage Sign-off"
Cohesion: 0.12
Nodes (27): BarList(), CountUp(), Donut(), join(), played, prefersReducedMotion(), Ring(), Skeleton() (+19 more)

### Community 42 - "estimate.py · stages.py"
Cohesion: 0.12
Nodes (31): AI Capability: Policy Clause Retrieval, Claim Data Model and Traceability, Date of Loss, Policy Deductible, Data Entity: Adjuster Report, Data Entity: Claim (Canonical Claim Record), Data Entity: Coverage Assessment, Data Entity: Damage Item (+23 more)

### Community 43 - "Extraction Grounding Checks"
Cohesion: 0.13
Nodes (28): main(), Long-file eval (--set long): are the documents inside long files found, and…, One part of a file, as a segment is read: its pages keep their numbers, and the…, _score_fields(), _sets(), _sub(), calibrated(), calibrated_summary() (+20 more)

### Community 44 - "Image Authenticity Checks"
Cohesion: 0.14
Nodes (29): build(), _cats(), compare_cause(), compare_circumstances(), compare_location(), compare_scope(), _gradual_only(), held_photo_keys() (+21 more)

### Community 45 - "refresh()"
Cohesion: 0.10
Nodes (29): API Design Principles, Asynchronous Jobs and Webhooks, Correlation IDs and Trace Context, Open Decision: Intake Channels in Release 1, Desktop-First Responsive Enterprise Web Application, Data Entity: Audit Event, Data Entity: Document, Idempotency Keys (Claim Creation, Document Upload, Payment Initiation) (+21 more)

### Community 46 - "config.py"
Cohesion: 0.10
Nodes (25): Intake, ACCEPT, BY_EXT, BY_TYPE, Dropzone(), extOf(), OLD_OFFICE, take() (+17 more)

### Community 47 - "Ollama Provider"
Cohesion: 0.12
Nodes (28): AI Capability: Entity Resolution, AI Capability: Exception Detection, Business Rule Catalogue (Configurable Rule Groups), Duplicate Detection (Flag With Evidence, Never Silently Delete), Data Entity: Estimate / Estimate Line, Data Entity: Invoice / Invoice Line, MVP 3 - Cost Review, Non-Goal: Automatic Fraud Accusation From Anomaly Scores (+20 more)

### Community 48 - "reports.py · word.py"
Cohesion: 0.13
Nodes (26): norm(), Before a model call in a server. Returns at once in the main checkout, when no…, wait_turn(), _ago(), _blocks(), _dead_pid(), lk(), _main_db() (+18 more)

### Community 49 - "PRD: Monetary Calculations"
Cohesion: 0.15
Nodes (21): Embedding, A text's vector for matching by meaning (services/rules/semantic.py), one per…, cached(), clean(), cpu_embed(), _free_ram_mb(), key(), mode() (+13 more)

### Community 50 - "ui.tsx · Dashboard.tsx"
Cohesion: 0.10
Nodes (27): AI Capability: Document Classification, AI Capability: Image Analysis, AI Capability: OCR and Extraction, Cause of Loss, Data Entity: Extraction Result, AI Guardrail: Mandatory Review for Low Confidence, Conflicts, Ambiguity and High Impact, AI Guardrail: No Invented Facts (Explicit Not Found / Needs Review States), AI Guardrail: Segmented Performance Evaluation and Drift Monitoring (+19 more)

### Community 51 - "Adjuster & Coverage Rules · AIOutput · Line"
Cohesion: 0.17
Nodes (25): accept_proposals(), AcceptIn, adjuster_review(), coverage_review(), decision_view(), DecisionIn, decisions_for(), _fields() (+17 more)

### Community 52 - "pipeline.py · long.py"
Cohesion: 0.15
Nodes (25): ordered(), Upload order, with each file's children right after it (segments by page,…, build_pack(), build_report(), cell(), _dump(), _h(), money() (+17 more)

### Community 53 - "Brand Logo"
Cohesion: 0.14
Nodes (25): card(), enabled(), ensure(), free_for_model(), ollama_ps(), _override_on(), planned_layers(), GPU guard: keep each model wholly where it was planned on the 4 GB card… (+17 more)

### Community 54 - "Seed Data & API Tests · claim_data.py"
Cohesion: 0.15
Nodes (22): _layers(), GPU_LAYERS="qwen3.5:4b=33:3900/32:2800,qwen3:4b-instruct-2507-q4_K_M=37:3250"…, _stats(), doc(), _estimate(), _fake_cls(), _filler(), page() (+14 more)

### Community 55 - "Evidence & Initial Review UI · segments.py"
Cohesion: 0.15
Nodes (19): _text(), _above(), _below(), _box(), build(), build_pages(), main(), Document (+11 more)

### Community 56 - "frontend"
Cohesion: 0.09
Nodes (19): useDescriptions(), ATTR, Cell(), Chip, Col, COLUMN, Descriptions(), DOUBT_FIRST (+11 more)

### Community 57 - "models.py · checkpoints.py"
Cohesion: 0.11
Nodes (22): bind(), count(), current(), drop(), get(), put(), Call checkpoints (Session A3, 14 Nov 2026): every model answer a running job…, The job bound to this thread, or None. (+14 more)

### Community 58 - "Seed Data & API Tests · test_api_contract.py"
Cohesion: 0.16
Nodes (23): _cell(), _cents(), _column(), detect_sov(), find_sov(), _is_sov(), _map(), _match() (+15 more)

### Community 59 - "Stage Views & Decisions API · BaseModel"
Cohesion: 0.13
Nodes (23): _area(), _confident_words(), find(), The figures of one page. words: the text layer (pg.get_text("words"));…, available(), caption_items(), _caption_like(), _center_in() (+15 more)

### Community 60 - "Photo Analysis · money.py"
Cohesion: 0.14
Nodes (22): gpu_proc_mb(), gpu_used_mb(), main(), med(), page_text(), Runner memory probe (19 Nov 2026, plan step 1a): does Ollama's model runner…, (dedicated, shared) GPU memory of one process, from Windows' GPU Process Memory…, The runner's prompt-cache lines in Ollama's server log written since `since`:… (+14 more)

### Community 61 - "Stage Views & Decisions API · post"
Cohesion: 0.12
Nodes (24): AC-057: Extracted Data Editable While Machine Output and Evidence Are Retained, AI Capability: Estimate/Invoice Comparison, AI Governance, AI Capability: AI Insights Assistant, AI Output Contract, AI Services (Shared Capabilities, Not an Autonomous Decision-Maker), AI Capability: Summarisation, Evidence Traceability (Source-Linked Findings) (+16 more)

### Community 62 - "Adjuster & Coverage Rules · AIOutput"
Cohesion: 0.17
Nodes (21): Correction, _calibrated(), corrections_for(), doc_fields(), docs_of(), fields(), output_view(), Session (+13 more)

### Community 63 - "reports.py"
Cohesion: 0.13
Nodes (18): Claim, claims_from_text(), _component(), _conditions(), _dist(), extent_bin(), _labels(), _nearest() (+10 more)

### Community 64 - "Claim Intake UI"
Cohesion: 0.16
Nodes (18): PageProfile, boundaries(), _family_label(), join(), label(), _new_id(), _opens(), Part (+10 more)

### Community 65 - "ui.tsx · ClaimsList.tsx"
Cohesion: 0.13
Nodes (22): AC-055: Create a Claim and Locate It by Claim ID, AC-058: Parallel Stage Processing With Configured Dependencies, Claim ID (Shared Claim Identifier), Assignment-Based Claim-Level Access Scopes, Claim-Level Status Model, Claim Status: Pending Approval, End-to-End Claim Workflow (Nine Steps), Success Measure: Workflow Reliability (+14 more)

### Community 66 - "Core Models, DB & Auth · api/__init__.py"
Cohesion: 0.11
Nodes (13): Busy, hold(wait=False) found the lock taken, or the main app working through jobs., blobs(), chat_json(), LlamaServer, llama.cpp's llama-server run directly (plan step 1c, 19 Nov 2026): the A/B…, One structured call, as providers.ollama.OllamaProvider.chat_json (same answer…, The GGUF files behind an Ollama model name: {"model": path, "projector": path |… (+5 more)

### Community 67 - "Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)"
Cohesion: 0.20
Nodes (17): _comparable(), differences(), _ext_gap(), _ext_text(), group(), _label(), Mention, _num() (+9 more)

### Community 68 - "App Package"
Cohesion: 0.17
Nodes (20): action(), best_match(), build(), _compatible(), finding_key(), fval(), invoices(), lexical() (+12 more)

### Community 69 - "now()"
Cohesion: 0.22
Nodes (20): quality_blur(), 0 for a good scan (>= SHARP_REF), 1 at SHARP_FLOOR and below, on a log scale…, Every field of the document type that the page prints after one of its labels., read(), doc(), _field(), _fnol(), page() (+12 more)

### Community 70 - "models.py · schemas.py"
Cohesion: 0.14
Nodes (20): answer_for(), The model's raw answer to one question, as settle() reads it. `to_box` turns a…, analyze_photo_v4(), caption_match_of(), check_claims(), photo-v4: the verdict on each claim (photo_claims.Claim) about one photo. Three…, photo-v3's caption chip from the caption's claims, so the viewer and the review…, photo-v4 in photo-v3's shape (observations with boxes, the caption chip,… (+12 more)

### Community 71 - "ui.tsx · Layout.tsx"
Cohesion: 0.18
Nodes (19): client(), drain(), fake_chat_json(), make_docx(), make_eml(), png(), fixture, Intake of emails (.eml), spreadsheets (.xlsx, .csv) and Word files (.docx):… (+11 more)

### Community 72 - "test_removal.py"
Cohesion: 0.18
Nodes (19): hold_removed_claims(), Hold queued steps of removed claims before the runner starts…, hold_strays(), Session, Hold queued steps of removed claims. A server on older code, without the hold…, client(), _drop_test_steps(), ids() (+11 more)

### Community 73 - "api.ts"
Cohesion: 0.15
Nodes (9): _alive(), Session, Whether the process still runs: the same pid with the same start time. None…, Whether a live server holds the lease: this runner, or another whose process…, Running jobs that no live server holds go back to the queue, or fail once they…, Heartbeat for this runner's leases, and the same recovery as at start for jobs…, Before a gpu job: the GPU guard makes room for the job's model at its planned…, One claimed job to its end: done, back in the queue (an error with attempts… (+1 more)

### Community 74 - "Logo.tsx"
Cohesion: 0.21
Nodes (19): apply(), _groups(), _is_pdf(), _page_words(), ndarray, Page, A second OCR look at unsure numbers (ocr-reread-v1, A4, 14 Nov 2026). Ingest…, The same token, read better: as many digit groups (one more or fewer when a… (+11 more)

### Community 75 - "TypeScript Config"
Cohesion: 0.10
Nodes (19): compilerOptions, isolatedModules, jsx, lib, module, moduleResolution, noEmit, resolveJsonModule (+11 more)

### Community 76 - "Deterministic Table Parsing · _Resp"
Cohesion: 0.14
Nodes (20): Actual Cash Value (ACV), Claim Exposure (Current Exposure), Decimal Arithmetic for Financial Values (No Binary Floating-Point), Open Decision: Geography, Currency, Language and Date Conventions, Open Decision: Settlement Methodology and Calculation Order, Depreciation (Recoverable and Non-Recoverable), Deterministic Calculation Service for Money Arithmetic, Financial Adjustments (+12 more)

### Community 77 - "sandbox_photos.py"
Cohesion: 0.20
Nodes (18): check_all(), check_photo(), claim_view(), damage_descriptions(), _name(), photo_evidence(), AIOutput, Document (+10 more)

### Community 78 - "Approval"
Cohesion: 0.16
Nodes (14): _addr(), Attachment, _content(), html_to_text(), _leaves(), parse(), Parsed, Outlook / RFC 822 emails (.eml): headers, body text, attachments, and a reading… (+6 more)

### Community 79 - "Settlement API & Approvals"
Cohesion: 0.13
Nodes (14): end_batch(), Let the current batch run without waiting (Ollama places the model itself,…, The GPU queue ran dry: an override lasts for one batch only., run_anyway(), Machine, A fake 4 GB card, Ollama and the apps on it. `apps`: name -> (pid, MB)., test_a_copy_at_a_lower_step_runs_through_the_batch_and_is_measured_again_at_the_next(), test_a_copy_at_ollamas_own_placement_is_kept_during_a_run_anyway() (+6 more)

### Community 80 - "Seed Data & API Tests"
Cohesion: 0.17
Nodes (17): _arg(), load(), main(), Connection, Path, Compare a claim processed by the main app (old pipeline) with its replay in…, _ro(), _secs() (+9 more)

### Community 81 - "Seed Data & API Tests · User"
Cohesion: 0.20
Nodes (15): Api, _arg(), counts(), main(), _norm(), _password(), Connection, Path (+7 more)

### Community 82 - "User · Writer"
Cohesion: 0.24
Nodes (8): clean(), font(), Reading copies: emails, sheets and Word files rendered to a plain PDF with a…, Running text, wrapped at word boundaries to the measured page width., (font file, or None for base-14 Helvetica; the Font used to measure text)., Lines onto pages, with a running header and a page footer., Characters of `text` that fit in `room` points, cut at a column bar or a space…, Writer

### Community 83 - "reports.py · settle()"
Cohesion: 0.22
Nodes (15): The verdict on one claim: {verdict, observed, why, box, ask}. `desc` is the…, settle(), _by(), _claim(), Photo claims (app/vision/photo_claims.py): text split into claims, and the…, test_a_caption_splits_into_component_damage_and_extent(), test_an_unsettled_claim_asks_a_neutral_question_then_decides(), test_counts() (+7 more)

### Community 84 - "User · User"
Cohesion: 0.18
Nodes (17): doc_ids(), _family(), _fnol_title(), image_cover(), _markers(), _norm_head(), profile(), profile_page() (+9 more)

### Community 85 - "Coverage.tsx · Coverage.tsx"
Cohesion: 0.14
Nodes (11): OllamaProvider, Will `model` with forced layers fit? Free = card total minus what other apps…, Embeddings on the CPU (num_gpu 0): bge-m3 is small, and loading it on the 4 GB…, test_a_model_ollama_placed_itself_is_not_reloaded_on_every_call(), A new process (the next eval, a restarted server) holds no placement for a…, A model still loaded holds compute buffers that /api/ps does not report.…, test_a_model_left_loaded_by_another_process_gets_its_planned_layers(), test_chat_json_fixed_options_and_salvage() (+3 more)

### Community 86 - "eval/__init__.py"
Cohesion: 0.15
Nodes (14): client(), _drain(), _found(), _jpeg(), made(), fixture, Photos printed inside PDFs (vision/figures.py, fig-v1): found with their kind…, Qwen3-VL repeated one limitation until the output cap, so the summary after it… (+6 more)

### Community 87 - "ui.tsx · services/settlement.py"
Cohesion: 0.15
Nodes (17): _claims_by_damage(), _component_of(), _listed(), _mask(), _negated(), quantity(), _quantity_of(), The text with the areas blanked out, so "sales floor" is no floor and "first… (+9 more)

### Community 88 - "api/__init__.py"
Cohesion: 0.16
Nodes (15): damage_words(), What a statement's damage word says, for people: the first reading of its word…, claim(), _inventory(), _line_row(), _ms(), fixture, Damage descriptions compared across documents (services/descriptions.py,… (+7 more)

### Community 89 - "post"
Cohesion: 0.18
Nodes (13): candidates(), opens_with_title(), FNOL detection (fnol-v1): scores a document's first pages, or an email's own…, (the line can be a title, its text without an email subject prefix). Short…, Score the given pages together (a document's first pages, an email's body, or a…, A first-notice title on a title-like line among the page's first OPEN_LINES…, A document's first pages; an email's whole body (its reading copy holds only…, Where in one document a first notice may sit: (first page, last page, score),… (+5 more)

### Community 90 - "app/__init__.py"
Cohesion: 0.20
Nodes (13): _automation_words(), blocks(), _end(), has_macros(), _pdf_ok(), plain_pdf(), Path, Word files (.docx): the reading copy is made by Microsoft Word when it is… (+5 more)

### Community 91 - "Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker) · build()"
Cohesion: 0.17
Nodes (16): build(), collect(), Context, page_mentions(), _pages(), _photo_results(), Session, What a sentence leaves for the next one in its paragraph: the area it named,… (+8 more)

### Community 92 - "providers/__init__.py"
Cohesion: 0.25
Nodes (15): pages_of(), Page rows of a document in order. For a segment: the parent's pages in its…, create_children(), duplicate_of(), _jac(), _ocr_in(), page_sets(), Document (+7 more)

### Community 93 - "run()"
Cohesion: 0.18
Nodes (16): _auto_running(), autoclose_match(), autoclose_names(), base(), close_app(), _env_list(), _post_close(), protected() (+8 more)

### Community 94 - "User · User · coverage.py"
Cohesion: 0.20
Nodes (13): First sentence, cut at a word boundary., short(), build(), category_of(), cause_profile(), clause_groups(), clause_type(), money() (+5 more)

### Community 95 - "User · User · generate_figures.py"
Cohesion: 0.19
Nodes (15): _background(), build(), _invoice_scan(), _logo(), main(), _photo(), Page, Path (+7 more)

### Community 96 - "PRD: Estimate & Invoice Validation"
Cohesion: 0.16
Nodes (15): close_app(), CloseApp, gpu_status(), _loopback(), BaseModel, get, Session, User (+7 more)

### Community 97 - "ui.tsx · services/settlement.py · row_mentions()"
Cohesion: 0.18
Nodes (15): action_of(), area_key(), area_of_location(), areas_in(), heading_area(), line_mention(), An inventory row's location column: the area it names, else the location itself…, The one wall side a text names ("Sales floor - east wall"); none for "the east… (+7 more)

### Community 98 - "User · User · test_api_contract.py"
Cohesion: 0.17
Nodes (11): client(), _jpeg(), login(), fixture, Contract tests for the endpoints the React screens read: response shapes match…, Regression: numpy booleans in the photo quality check made every photo ingest…, Real qwen3.5:4b output on the flooded storage-room photo: four damage types on…, test_claim_screens_contract() (+3 more)

### Community 99 - "Image Authenticity Checks · skipif"
Cohesion: 0.25
Nodes (11): Verdict, _Db, fresh_guard(), _lane(), fixture, GPU guard (services/gpu.py), its place in the GPU lane (jobs.py) and its API…, Guard on, a clean state, the test ladder, and nothing slow or real underneath., test_a_failing_guard_never_fails_the_job() (+3 more)

### Community 100 - "Request"
Cohesion: 0.26
Nodes (12): Figure, attach_captions(), Captions for the photos found inside sheets. The page's layout is the side…, _items(), _lines(), _photo(), Photos printed on scanned sheets (vision/scan_figures.py, scan-v1): the pixel…, test_a_grid_takes_the_row_below_and_body_text_beside_a_photo_is_no_caption() (+4 more)

### Community 101 - "tasks/__init__.py"
Cohesion: 0.22
Nodes (13): arith_ok(), _d(), grounded_rows(), parse(), parse_cells(), Deterministic table rows from a document's own text lines (estimate and invoice…, One table row, or None. Layout: code | description | qty | unit | price | total…, A wrapped cell sits directly under the line above (within ~1.3 line heights),… (+5 more)

### Community 102 - "Path"
Cohesion: 0.18
Nodes (7): _doc(), _field(), Build #2: FNOL vs adjuster comparison, coverage proposals and reviewer…, One photo can carry several review signals, so each finding's title names its…, _row(), test_adjuster_and_coverage_screens_and_decisions(), test_every_photo_review_signal_has_its_own_title()

### Community 103 - "Review Actions & Documents UI · User"
Cohesion: 0.22
Nodes (12): claim(), fake_model(), _photo(), _png(), fixture, Photos as evidence (services/evidence.py): photo references in the file's text,…, Teardown: this module's claim leaves no queued job behind. Its documents are…, _run() (+4 more)

### Community 104 - "User · User · demo_snapshot.py"
Cohesion: 0.23
Nodes (11): main(), Photo bake-off: run damage analysis on a folder of photos, save box overlays +…, derived_path(), active_jobs(), copy(), main(), Keep a copy of the processed demo database and put it back after a rehearsal.…, SQLite online backup: a consistent copy that includes pages still in the WAL… (+3 more)

### Community 105 - "conftest.py"
Cohesion: 0.23
Nodes (13): Append-Only Audit Trail, Role-Based Access Control (RBAC), Report: Audit/Export, SET-03: Decision Capture, WRK-06: Activity Timeline, Risk: Sensitive Claim Data Exposure, Auditor / Read-only Reviewer, Claims Handler (+5 more)

### Community 106 - "tests/__init__.py"
Cohesion: 0.30
Nodes (11): approvals_for(), derive_claim_status(), doc_counts(), ensure_stages(), next_action(), Approval, Claim, Document (+3 more)

### Community 107 - "Vision Tasks & CLI · Claim"
Cohesion: 0.23
Nodes (12): Bluepond.ai, Internally Consistent End-to-End Sample Claim Before UAT, David Carter (Sample Adjuster), Property Claim Review & Settlement PRD v1.0, Prototype Issue: Estimate Line Items Do Not Sum to the Displayed RCV, Prototype Issue: Leakage Category Exclusivity and Amount Basis, Prototype Issue: Sample UI Dates Must Not Be Used as Real Dates, Nine-Screen Reference UI Board (Figure A1) (+4 more)

### Community 108 - "vite.config.ts"
Cohesion: 0.27
Nodes (10): found_differences(), _lines(), main(), _matches(), mentions_of(), Cross-document description eval (plan step 3d): one claim file written out as…, What services/descriptions.collect reads from the database, read from the…, As descriptions.build shows them: each difference once, on its area's card or… (+2 more)

### Community 109 - "Evidence & Initial Review UI · User"
Cohesion: 0.25
Nodes (10): analyse(), detect(), main(), Path, Figure eval: photos printed inside PDFs (seed/generate_figures.py) found,…, Rules only: the scores and the (truth, found) pairs., One photo call per matched photo, with the context the pipeline would send…, photo_page() (+2 more)

### Community 110 - "Image Authenticity Checks · fixture"
Cohesion: 0.31
Nodes (10): claims_of(), _damage_true(), label(), main(), Photo-claim eval (photo-v4): does the photo check confirm what the text truly…, True or false for the photo's truth; None when the truth says nothing about it…, A photo's claims from all its texts, each once: (claim, label, index of the…, run() (+2 more)

### Community 111 - "image_for_model()"
Cohesion: 0.31
Nodes (10): image_for_model(), Downscale an image for a VLM call. Returns JPEG bytes and the size sent., call(), caps(), main(), placement(), _probe(), How much of each model fits on the 4 GB card, and how fast it runs there (Phase… (+2 more)

### Community 112 - "Document Loading & OCR"
Cohesion: 0.22
Nodes (10): demo_users(), Login, logout(), BaseModel, get, post, Request, Session (+2 more)

### Community 113 - "holders()"
Cohesion: 0.20
Nodes (10): cached_holders(), holders(), _names(), parse_counters(), process_vram(), `pid_N_luid_X_phys_0=bytes` lines -> {pid: MB} on one adapter. A laptop lists…, {pid: MB of dedicated GPU memory}, or None when the counters could not be read., pid -> {name, parent} for the pids that still exist. (+2 more)

### Community 114 - "rules/evidence.py"
Cohesion: 0.31
Nodes (9): cross_doc(), _photo_name(), Document, Session, Evidence rules (plan step 3, 19 Nov 2026): review signals from the photo checks…, run(), text_photo(), asserted_text() (+1 more)

### Community 115 - "Vision Tasks & CLI · Parsed"
Cohesion: 0.27
Nodes (7): _gps(), hamming(), _km(), metadata(), date, Photo metadata and quality signals (no model). Authenticity signals are review…, signals()

### Community 116 - "Coverage.tsx · Coverage.tsx · .chat_json()"
Cohesion: 0.20
Nodes (7): call_stats(), ProviderError, RuntimeError, From /api/show, cached. Ollama answers 400 when `think` is sent to a model…, Where the model sat for the call just made: the share of it in VRAM (size_vram…, One structured call. Returns (data, meta). A cut-off (`done_reason ==…, Per-call numbers from Ollama's response: where the time went and whether the…

### Community 117 - "Coverage.tsx · Coverage.tsx · _get()"
Cohesion: 0.22
Nodes (7): _get(), _http(), Response, One keep-alive connection pool for every Ollama request. A fresh httpx.get()…, Unload `names` (keep_alive 0). Returns once they are gone and the VRAM they…, 4 GB GPU: unload every other model so the requested one gets all of the VRAM.…, Client

### Community 118 - "Response"
Cohesion: 0.36
Nodes (8): main(), _match(), _norm(), Path, Scan-figure eval: photos printed on scanned sheets…, run(), similarity(), test_photos_on_scanned_sheets_are_found_and_captioned()

### Community 119 - "Settlement Screen"
Cohesion: 0.28
Nodes (9): children(), file_doc(), page_of(), pdf_path(), Page, Session, The document whose bytes back `doc`: the parent for a segment, the document…, One page by its real (original) number, for the page image and thumbnail routes. (+1 more)

### Community 120 - "manual_close()"
Cohesion: 0.25
Nodes (9): _audit(), _make_room(), manual_close(), _note_close(), Close listed apps, biggest first, until `target` MB are free. Only when closing…, An administrator's click on Close for one listed app (api/system.py checks the…, recent_closes(), test_listed_apps_are_closed_when_that_reaches_the_planned_step() (+1 more)

### Community 121 - "sections()"
Cohesion: 0.32
Nodes (8): colhdr(), heading(), A table's column header: three or more different column words on one printed…, A short all-capitals heading row between line items ("C | FLOORING",…, Section number per row, from the printed page lines between consecutive rows: a…, sections(), _shape(), test_heading_and_header_shapes()

### Community 122 - "Seed Data & API Tests · claim_data.py · ollama.py"
Cohesion: 0.36
Nodes (7): _partial_array(), Local model provider (Ollama). One GPU lane: calls are serialised process-wide…, Keep every complete top-level field of a cut-off or broken JSON object. Returns…, Complete elements of a JSON array that may be cut off. Returns (elements,…, salvage_json(), _ws(), test_salvage_keeps_complete_fields_and_rows()

### Community 123 - "Coverage.tsx · Coverage.tsx · .layers()"
Cohesion: 0.25
Nodes (5): ollama_log(), Path, The model's weights file name (sha256-...), from the FROM line /api/show gives;…, {"gpu": 32, "total": 34}: how many of the model's layers its latest load put on…, Ollama's server log: OLLAMA_LOG, else where Ollama writes it on Windows…

### Community 124 - "Seed Data & API Tests · test_api_contract.py · Sov"
Cohesion: 0.33
Nodes (4): col_letter(), The cells read on one sheet row in A1 notation, e.g. SOV!A5:K5 (the name quoted…, A 0-based column index as its letters: 0 -> A, 25 -> Z, 26 -> AA., Sov

### Community 125 - "vision/calibrate.py"
Cohesion: 0.48
Nodes (6): calibrate(), image(), interpret(), iou(), main(), Bounding-box convention calibration. Draws shapes at known positions, asks the…

### Community 126 - "scripts/gpu_lock.py"
Cohesion: 0.47
Nodes (5): main(), _opt(), The machine-wide GPU lock from the command line (the lock itself is…, The program to start. On Windows a relative path like .venv/Scripts/python…, _resolve()

### Community 127 - "need_steps()"
Cohesion: 0.50
Nodes (5): need_mb(), need_steps(), (MB for the planned placement, MB for the lowest forced step), margins…, VRAM the model's planned placement needs (GPU_LAYERS first step plus the…, test_need_steps()

### Community 128 - "Coverage.tsx · Coverage.tsx · .gpu_status()"
Cohesion: 0.40
Nodes (4): _nvidia_smi(), After an unload: read nvidia-smi afresh (not the 10 s cache) until the used…, What is loaded and how much of it sits in VRAM. `degraded` means layers that…, _settle_vram()

### Community 129 - "fetch_layout_model.py"
Cohesion: 0.50
Nodes (4): main(), Path, Fetch the layout model that finds photos on scanned sheets…, sha256()

### Community 130 - "generate_hard.py"
Cohesion: 0.60
Nodes (4): degrade(), main(), Path, Degraded scans of the synthetic documents, for calibrating the field confidence…

### Community 131 - "Seed Data & API Tests · test_api_contract.py · clip()"
Cohesion: 0.83
Nodes (4): clip(), amount(), reading_copy(), row_line()

### Community 132 - "vercel.json"
Cohesion: 0.50
Nodes (3): git, deploymentEnabled, $schema

### Community 133 - "Adjuster & Coverage Screens · _ask_round()"
Cohesion: 0.67
Nodes (3): question_key(), _ask_round(), The open questions of one round, each asked once however many claims need it:…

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
- **189 isolated node(s):** `ToastT`, `Variant`, `Tab`, `Tone`, `Entry` (+184 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **50 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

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
- **Why does `DocContent` connect `DocContent` to `models.py`, `Reports.tsx`, `Dashboard.tsx`, `Core Models, DB & Auth`, `Frontend Dependencies`, `Document`, `Financials.tsx`, `Stage Views & Decisions API`, `Estimate & Financials Screens`, `patch`, `Core Models, DB & Auth · Line`, `Coverage.tsx · grounding.py`, `Extraction Grounding Checks`, `Seed Data & API Tests · claim_data.py`, `Claim Intake UI`, `now()`, `Logo.tsx`, `User · User`, `post`, `tasks/__init__.py`?**
  _High betweenness centrality (0.027) - this node is a cross-community bridge._
- **Why does `Page` connect `Core Models, DB & Auth` to `Reports.tsx`, `Core Models, DB & Auth · Line`, `Request`, `now()`, `Logo.tsx`, `Document`, `Financials.tsx`, `Stage Views & Decisions API`, `User · User`, `DocContent`, `Seed Data & API Tests · claim_data.py`, `Evidence & Initial Review UI · segments.py`, `api/__init__.py`, `Estimate & Financials Screens`?**
  _High betweenness centrality (0.025) - this node is a cross-community bridge._
- **Why does `AIOutput` connect `PRD: Security, RBAC & Audit` to `reports.py · Writer`, `models.py`, `ui.tsx · Layout.tsx`, `User`, `Image Authenticity Checks`, `Document`, `report.py`, `eval/__init__.py`, `DocContent`, `Adjuster & Coverage Rules · AIOutput`?**
  _High betweenness centrality (0.014) - this node is a cross-community bridge._