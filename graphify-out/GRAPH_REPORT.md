# Graph Report - sumaiya_proj  (2026-11-26)

## Corpus Check
- 200 files · ~279,724 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 3796 nodes · 9358 edges · 201 communities (148 shown, 53 thin omitted)
- Extraction: 93% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 606 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- ClaimLayout.tsx
- cx()
- api/settlement.py
- Dashboard.tsx
- app/gpu_lock.py
- Core Models, DB & Auth
- User
- Estimate & Financials Screens
- report.py
- models.py
- Claim Workspace & Overview UI
- refresh()
- Extraction Grounding Checks
- Financials.tsx
- Claim Workspace & Overview UI · claim_data.py
- Review Actions & Documents UI
- Runner
- Frontend Dependencies
- report.py · pipeline.py
- Adjuster & Coverage Rules
- Coverage.tsx
- DocContent
- ts
- main.py
- Property Claim Review & Settlement Application
- Documents API
- estimate.py · stages.py
- ui.tsx
- Stage Views & Decisions API
- Ollama Provider
- Vision Tasks & CLI
- Reports.tsx
- Adjuster & Coverage Rules · AIOutput · Line
- reports.py · settle()
- Document
- Claims API & Stage Sign-off
- PRD: Intake & Non-Functional
- PRD: Monetary Calculations
- Photo Analysis
- Sandbox Photo Upload
- Adjuster & Coverage Screens
- Seed Data & API Tests · claim_data.py
- reports.py · word.py
- Approval
- Evidence & Initial Review UI · segments.py
- PRD: Workflow & Status Model
- Image Authenticity Checks
- pipeline.py · long.py
- PRD: Security, RBAC & Audit
- Brand Logo
- models.py · schemas.py
- models.py · checkpoints.py
- frontend
- Sandbox Photo Upload · Property Claim Review & Settlement Application
- Photo Analysis · money.py
- Stage Views & Decisions API · post
- Document · Model
- reports.py
- ui.tsx · ClaimsList.tsx
- Coverage.tsx · grounding.py
- ui.tsx · Dashboard.tsx
- config.py
- Seed Data & API Tests
- test_removal.py
- api/settlement.py · ui.tsx
- App Package
- Claim Report & Pack
- Claim Intake UI
- Logo.tsx
- Core Models, DB & Auth · api/__init__.py
- Claim Report & Pack · test_accuracy.py
- Deterministic Table Parsing · _Resp
- run()
- Seed Data & API Tests · User
- Seed Data & API Tests · test_api_contract.py
- User · User · test_api_contract.py
- User · Writer
- reports.py · Writer
- patch
- Evidence & Initial Review UI · User
- Coverage.tsx · Coverage.tsx
- TypeScript Config
- now()
- eval/__init__.py
- PRD: Intake & Non-Functional · sentence_mentions()
- app/__init__.py
- estimate.py
- api/__init__.py
- test_segment.py
- documents.py
- Core Models, DB & Auth · Line
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker) · build()
- providers/__init__.py
- ui.tsx · services/settlement.py
- Deterministic Table Parsing
- Adjuster & Coverage Rules · AIOutput
- PRD: Estimate & Invoice Validation
- Request
- User · User · coverage.py
- models.py · test_removal.py
- Deterministic Table Parsing · test_api_contract.py
- api/settlement.py · ui.tsx · record()
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)
- patch · ensure()
- Document Loading & OCR
- documents.py · segments.py
- Deterministic Table Parsing · test_insights.py
- tasks/__init__.py
- ui.tsx · services/settlement.py · row_mentions()
- Path
- Review Actions & Documents UI · User
- User · User · demo_snapshot.py
- conftest.py
- Financials.tsx · sections()
- Vision Tasks & CLI · Claim
- Response
- vite.config.ts
- User · User
- estimate.py · _get()
- image_for_model()
- models.py · remove()
- Coverage.tsx · Coverage.tsx · .chat_json()
- Coverage.tsx · Coverage.tsx · _get()
- User · User · ollama.py
- estimate.py · .layers()
- manual_close()
- Seed Data & API Tests · claim_data.py · ollama.py
- vision/calibrate.py
- Photo Analysis · Money
- reports.py · Writer · need_steps()
- reports.py · Writer · parse_counters()
- estimate.py · .gpu_status()
- need_steps()
- Coverage.tsx · Coverage.tsx · .gpu_status()
- fetch_layout_model.py
- models.py · schemas.py · main_health()
- Seed Data & API Tests · test_api_contract.py · clip()
- vercel.json
- Adjuster & Coverage Screens · _ask_round()
- Deterministic Table Parsing · _demo_claims()
- scripts/gpu_lock.py
- batch_evidence_gpu.sh
- post
- intake/__init__.py
- sandbox_photos.py · sandbox_photos.py
- Document Loading & OCR · Claim
- patch · patch
- PRD: Monetary Calculations · User
- User · User · patch
- api/settlement.py · ui.tsx · User
- api/__init__.py · api/__init__.py
- reports.py · Writer · Claim
- post · post
- BaseModel
- Claim
- User · User · Approval
- BaseModel · BaseModel
- post · post · Claim
- User · User · User
- Request · Request
- eval/__init__.py · eval/__init__.py
- RuntimeError
- app/__init__.py · app/__init__.py
- AIOutput · AIOutput
- api/settlement.py · ui.tsx · User
- Claim · Claim
- User · User · AIOutput
- api.ts · Job
- Claim · Claim · Claim
- Claim · Claim · User
- Claim · Claim · Job
- Claim · Claim · Claim
- date
- Settlement Screen · SimpleNamespace
- User · User · Claim
- Sandbox Demo Prep
- date · date
- providers/__init__.py · providers/__init__.py
- Seed Data & API Tests · test_api_contract.py · Sov
- tasks/__init__.py · tasks/__init__.py
- conftest.py · conftest.py
- tests/__init__.py · tests/__init__.py
- Box
- Correction
- Finding
- vite.config.ts · vite.config.ts
- get
- Image
- PRD: Monetary Calculations · get
- api.ts · JobLease
- Line
- Page
- User · User · User

## God Nodes (most connected - your core abstractions)
1. `DocContent` - 101 edges
2. `cx()` - 83 edges
3. `Document` - 61 edges
4. `Page` - 59 edges
5. `Claim` - 49 edges
6. `Line` - 44 edges
7. `ts` - 41 edges
8. `money()` - 41 edges
9. `User` - 40 edges
10. `AIOutput` - 34 edges

## Surprising Connections (you probably didn't know these)
- `first_page()` --uses--> `Document`  [INFERRED]
  backend/app/services/docs.py → backend/app/models.py
- `claim_card()` --uses--> `Document`  [INFERRED]
  backend/app/api/common.py → backend/app/models.py
- `_fnol_target()` --uses--> `Document`  [INFERRED]
  backend/app/api/review.py → backend/app/models.py
- `photos()` --uses--> `Document`  [INFERRED]
  backend/app/api/review.py → backend/app/models.py
- `children()` --uses--> `Document`  [INFERRED]
  backend/app/services/docs.py → backend/app/models.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Decision Architecture: AI Proposes, Rules Validate, People Decide** — prd_principle_ai_proposes_rules_validate_people_decide, prd_ai_services, prd_business_rule_catalogue, prd_hitl_review [EXTRACTED 1.00]
- **Nine-Screen End-to-End Claim Workflow (Dashboard Through Settlement and Closure)** — prd_screen_claims_dashboard, prd_screen_claim_intake, prd_screen_claim_workspace, prd_screen_initial_claim_review, prd_screen_policy_coverage_review, prd_screen_adjuster_findings_review, prd_screen_estimate_analysis, prd_screen_invoices_financial_validation, prd_screen_settlement_approval_closure [EXTRACTED 1.00]
- **Settlement Calculation Components (RCV/ACV, Depreciation, Deductible, Prior Payments, Adjustments to Net Settlement)** — prd_rcv, prd_depreciation, prd_acv, prd_deductible, prd_prior_payments, prd_financial_adjustments, prd_net_settlement_consideration, prd_entity_settlement_recommendation [EXTRACTED 1.00]

## Communities (201 total, 53 thin omitted)

### Community 0 - "ClaimLayout.tsx"
Cohesion: 0.03
Nodes (77): api, ApiError, Adjuster, ClaimLayout, Coverage, Descriptions, Documents, DocumentView (+69 more)

### Community 1 - "cx()"
Cohesion: 0.05
Nodes (68): InitialReview, Photos, Placeholder, ValidationList(), isDone(), STAGE_PERM, StageBar(), useCanStage() (+60 more)

### Community 2 - "api/settlement.py"
Cohesion: 0.03
Nodes (77): Amt(), CategoryBreakdown(), FLAG, FlagChip(), ReadMethod(), Signed(), Tone, Changes() (+69 more)

### Community 3 - "Dashboard.tsx"
Cohesion: 0.05
Nodes (79): draw_boxes(), main(), Path, Vision CLI for fast prompt/model iteration. python -m app.vision.cli <file>…, DocContent, photo_page(), A page that is (nearly) all photos: its content is analysed as photos, not read…, _budget() (+71 more)

### Community 4 - "app/gpu_lock.py"
Cohesion: 0.06
Nodes (71): aligned_lines(), check(), _clusters(), Col, _cost(), dec(), _dedupe(), _find_tables() (+63 more)

### Community 5 - "Core Models, DB & Auth"
Cohesion: 0.05
Nodes (68): FindingActions(), FindingList(), isOpenFinding(), date(), dateTime(), money(), todayIso(), usePhotos() (+60 more)

### Community 6 - "User"
Cohesion: 0.07
Nodes (62): AIOutput, PRD 6.1 AI output contract., _calibrated(), corrections_for(), doc_fields(), docs_of(), fields(), output_view() (+54 more)

### Community 7 - "Estimate & Financials Screens"
Cohesion: 0.09
Nodes (62): Approval, _amount(), approval_view(), ApprovalIn, by_status(), calc_view(), calculate(), close_claim() (+54 more)

### Community 8 - "report.py"
Cohesion: 0.05
Nodes (57): main(), Photo bake-off: run damage analysis on a folder of photos, save box overlays +…, backfill(), candidates(), pdf_of(), Document, Path, Session (+49 more)

### Community 9 - "models.py"
Cohesion: 0.05
Nodes (43): _ctx(), _ollama_url(), App settings, loaded from backend/.env (no extra dependency)., NUM_CTX_MODEL="qwen3-vl:4b-instruct=4096" -> {model: context size}. Models not…, OLLAMA_URL with "localhost" read as 127.0.0.1. On Windows "localhost" resolves…, Settings, _add_missing_columns(), Base (+35 more)

### Community 10 - "Claim Workspace & Overview UI"
Cohesion: 0.09
Nodes (52): _plan_split(), Find the documents inside a long file (model calls run here, outside any open…, load(), main(), FNOL fixtures (seed/generate_docs.fnol_fixtures): is each of the four forms a…, adjuster(), build(), estimate() (+44 more)

### Community 11 - "refresh()"
Cohesion: 0.09
Nodes (51): claim_card(), exposure(), get_claim(), j(), Session, User, JSON-safe conversion (Decimal as exact string)., The claim, or 404; 410 once it was removed (services/removal.py), so every… (+43 more)

### Community 12 - "Extraction Grounding Checks"
Cohesion: 0.07
Nodes (49): Decision, Document, A page range of its parent's file: no bytes or pages of its own., completeness(), _days(), duplicate_candidates(), fnol_candidate(), _pages_text() (+41 more)

### Community 13 - "Financials.tsx"
Cohesion: 0.08
Nodes (54): version_view(), acv_share(), build(), _cites(), component(), delta(), flags(), grouping() (+46 more)

### Community 14 - "Claim Workspace & Overview UI · claim_data.py"
Cohesion: 0.07
Nodes (48): applicable(), coverage(), data(), _demo_for(), demo_list_for(), item_for(), line_unit(), months_apart() (+40 more)

### Community 15 - "Review Actions & Documents UI"
Cohesion: 0.08
Nodes (50): amount_label(), bottom_line(), bottom_line_job(), build(), _cached(), check(), clip(), _date_known() (+42 more)

### Community 16 - "Runner"
Cohesion: 0.06
Nodes (35): bind(), count(), current(), drop(), get(), put(), Call checkpoints (Session A3, 14 Nov 2026): every model answer a running job…, The job bound to this thread, or None. (+27 more)

### Community 17 - "Frontend Dependencies"
Cohesion: 0.09
Nodes (45): action_of(), area_key(), area_of_location(), areas_in(), build(), _claims_by_damage(), collect(), _comparable() (+37 more)

### Community 18 - "report.py · pipeline.py"
Cohesion: 0.12
Nodes (48): enqueue(), handler(), priority_for(), classify_job(), _cls_output(), _confidence(), content_for(), crosscheck_job() (+40 more)

### Community 19 - "Adjuster & Coverage Rules"
Cohesion: 0.06
Nodes (41): DecisionControl(), DecisionOption, OUTCOME, OutcomeIcon(), outcomeTone(), StageTitle(), TONE_ON, VarianceGauge() (+33 more)

### Community 20 - "Coverage.tsx"
Cohesion: 0.07
Nodes (44): Overview, exifTime(), KIND, MATCH, PhotoSource(), PhotoViewer(), SEV_COLOR, SEV_RANK (+36 more)

### Community 21 - "DocContent"
Cohesion: 0.09
Nodes (43): _claim_refs(), _crop_hash(), evidence_job(), _expand(), _family(), _holder(), Index, latest() (+35 more)

### Community 22 - "ts"
Cohesion: 0.08
Nodes (42): _after_label(), _amounts(), _candidates(), Cell, _dates(), _estimate(), extract_value(), is_table_header() (+34 more)

### Community 23 - "main.py"
Cohesion: 0.07
Nodes (38): api_route, demo_users(), Login, logout(), me(), BaseModel, get, post (+30 more)

### Community 24 - "Property Claim Review & Settlement Application"
Cohesion: 0.09
Nodes (36): compactUsd, copyText(), EmailCard(), INACTIVE, PARTS, short(), SovCard(), SovLinks() (+28 more)

### Community 25 - "Documents API"
Cohesion: 0.07
Nodes (39): ClaimRow(), ORDER, PhotoClaims(), refsOf(), VERDICT, VerdictPill(), COMPARE_LABEL, CompareTable() (+31 more)

### Community 26 - "estimate.py · stages.py"
Cohesion: 0.09
Nodes (40): _figure_ocr(), _figures(), Pictures of paper on a text page: their OCR rows join the page's text-layer…, fig-v1 (vision/figures.py): the page's pictures, their kinds and captions, in…, _aligned(), _area(), attach_captions(), _band_runs() (+32 more)

### Community 27 - "ui.tsx"
Cohesion: 0.05
Nodes (41): @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, dependencies, @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, lucide-react (+33 more)

### Community 28 - "Stage Views & Decisions API"
Cohesion: 0.11
Nodes (40): counterfactuals(), _date(), _digit_variants(), format_ok(), The OCR words (text, score) on the evidence lines that make up the value: words…, Wrong answers a reader could have given for this field, as extracted fields…, value_words(), _values_in() (+32 more)

### Community 29 - "Ollama Provider"
Cohesion: 0.12
Nodes (31): clip(), amount(), _cell(), _cents(), col_letter(), _column(), detect_sov(), find_sov() (+23 more)

### Community 30 - "Vision Tasks & CLI"
Cohesion: 0.11
Nodes (34): image_for_model(), Downscale an image for a VLM call. Returns JPEG bytes and the size sent., question_key(), photo_verify_schema(), One answer per question q1..qn, shaped by the question's kind…, analyze_photo(), _ask_round(), box_format() (+26 more)

### Community 31 - "Reports.tsx"
Cohesion: 0.09
Nodes (26): ClaimsList, Dashboard, AttentionChips(), ClaimTable(), LOSS_ICONS, LossType(), STAGE_LABEL, STAGE_ORDER (+18 more)

### Community 32 - "Adjuster & Coverage Rules · AIOutput · Line"
Cohesion: 0.10
Nodes (35): AC-056: Documents Uploaded, Validated, Classified and Linked to the Correct Claim, AC-059: Coverage, Estimate, Invoice and Financial Findings Are Evidence-Linked and Reviewable, AC-060: Financial Amounts Reproducible From Stored Inputs and Rule Versions, AC-061: Exceptions Can Be Assigned, Dispositioned, Waived and Audited, AC-062: Settlement Approval Follows Authority and Segregation-of-Duties Controls, AC-064: Final Claim Pack Holds Documents, Calculations, Exceptions, Approvals and Payment History, Configurable Approval Authority Limits and Delegation, Authorised Override or Waiver With Recorded Reason (+27 more)

### Community 33 - "reports.py · settle()"
Cohesion: 0.11
Nodes (33): _cell_refs(), dedupe_pool(), file_attachments(), file_figures(), looks_like_email(), _parts_sum(), Decimal, Document (+25 more)

### Community 34 - "Document"
Cohesion: 0.11
Nodes (33): auc(), calibrate(), ece(), Example, examples_from_corrections(), examples_from_records(), _field_checks(), fit() (+25 more)

### Community 35 - "Claims API & Stage Sign-off"
Cohesion: 0.11
Nodes (33): AI Capability: OCR and Extraction, Claim Data Model and Traceability, Date of Loss, Policy Deductible, Data Entity: Adjuster Report, Data Entity: Claim (Canonical Claim Record), Data Entity: Coverage Assessment, Data Entity: Damage Item (+25 more)

### Community 36 - "PRD: Intake & Non-Functional"
Cohesion: 0.12
Nodes (27): claims_from_text(), _component(), _conditions(), _dist(), extent_bin(), _labels(), _nearest(), question_text() (+19 more)

### Community 37 - "PRD: Monetary Calculations"
Cohesion: 0.14
Nodes (29): accept_proposals(), AcceptIn, adjuster_review(), coverage_review(), decision_view(), DecisionIn, decisions_for(), _fields() (+21 more)

### Community 38 - "Photo Analysis"
Cohesion: 0.14
Nodes (29): fmt(), Decimal, q(), RS-DEMO-1 money rule: Decimal only, two places, rounded half up. The rounding…, Display text for notes and reports, e.g. $172,052.00 or -$1,500.00. Never…, usd(), adjustments(), approvers() (+21 more)

### Community 39 - "Sandbox Photo Upload"
Cohesion: 0.09
Nodes (31): AC-063: Payment and Closure Statuses Based on Confirmed Evidence, Claim Status: Payment Processing, Claim Status: Settled, Open Decision: Required Document Formats, Open Decision: Payment Initiation vs External Payment Recording, Open Decision: Approved Pricing Source and Regions, Open Decision: Retention and Compliance Obligations, Open Decision: Service Levels (SLAs) (+23 more)

### Community 40 - "Adjuster & Coverage Screens"
Cohesion: 0.13
Nodes (27): group_rows(), _image_ocr(), keep_words(), Line, load(), load_image(), load_pdf(), _norm() (+19 more)

### Community 41 - "Seed Data & API Tests · claim_data.py"
Cohesion: 0.12
Nodes (27): Rule-read rows of every table in the document (estimate and invoice line items,…, read(), _keep_cols(), What the rules read of the document's line-item table and what is left to the…, table_plan(), Fake, _ids(), _invoice_doc() (+19 more)

### Community 42 - "reports.py · word.py"
Cohesion: 0.11
Nodes (30): AI Capability: Entity Resolution, AI Capability: Exception Detection, Business Rule Catalogue (Configurable Rule Groups), Duplicate Detection (Flag With Evidence, Never Silently Delete), Data Entity: Estimate / Estimate Line, Data Entity: Invoice / Invoice Line, Success Measure: Exception Usefulness, MVP 3 - Cost Review (+22 more)

### Community 43 - "Approval"
Cohesion: 0.13
Nodes (26): Job, eta(), _pages(), pick(), rates(), In-process job queue on the `jobs` table. Two lanes: cpu (ingest/OCR, rules)…, A document's pages: known after ingest; before it, a PDF's own page count…, Seconds per page (ingest, extract, photo) or per job (the rest), measured on… (+18 more)

### Community 44 - "Evidence & Initial Review UI · segments.py"
Cohesion: 0.10
Nodes (26): available(), caption_items(), _center_in(), detect(), _layout(), photos_in(), picture_share(), Photos printed on scanned sheets (plan step 3a, scan-v1, 19 Nov 2026). fig-v1… (+18 more)

### Community 45 - "PRD: Workflow & Status Model"
Cohesion: 0.12
Nodes (26): _demo_claims(), _dups(), _fake_model(), _l(), _page(), _ps(), fixture, Fewer false findings (B4): duplicates are looked for within a room or section,… (+18 more)

### Community 46 - "Image Authenticity Checks"
Cohesion: 0.12
Nodes (25): BarList(), CountUp(), Donut(), join(), played, prefersReducedMotion(), Ring(), Skeleton() (+17 more)

### Community 47 - "pipeline.py · long.py"
Cohesion: 0.10
Nodes (29): API Design Principles, Asynchronous Jobs and Webhooks, Correlation IDs and Trace Context, Open Decision: Intake Channels in Release 1, Desktop-First Responsive Enterprise Web Application, Data Entity: Audit Event, Data Entity: Document, Idempotency Keys (Claim Creation, Document Upload, Payment Initiation) (+21 more)

### Community 48 - "PRD: Security, RBAC & Audit"
Cohesion: 0.19
Nodes (27): confirm_fnol(), dismiss_fnol(), _fnol_target(), FnolChoice, initial_review(), insights(), insights_summary(), _label() (+19 more)

### Community 49 - "Brand Logo"
Cohesion: 0.14
Nodes (23): main(), Long-file eval (--set long): are the documents inside long files found, and…, One part of a file, as a segment is read: its pages keep their numbers, and the…, _score_fields(), _sets(), _sub(), calibrated(), calibrated_summary() (+15 more)

### Community 50 - "models.py · schemas.py"
Cohesion: 0.13
Nodes (26): alive(), enabled(), lock_path(), main_busy(), _main_queue(), _mine(), norm(), _paused() (+18 more)

### Community 51 - "models.py · checkpoints.py"
Cohesion: 0.15
Nodes (21): Embedding, A text's vector for matching by meaning (services/rules/semantic.py), one per…, cached(), clean(), cpu_embed(), _free_ram_mb(), key(), mode() (+13 more)

### Community 52 - "frontend"
Cohesion: 0.11
Nodes (24): Intake, ACCEPT, BY_EXT, BY_TYPE, Dropzone(), extOf(), OLD_OFFICE, take() (+16 more)

### Community 53 - "Sandbox Photo Upload · Property Claim Review & Settlement Application"
Cohesion: 0.09
Nodes (27): AI Capability: Document Classification, AI Capability: Image Analysis, Cause of Loss, AI Guardrail: Mandatory Review for Low Confidence, Conflicts, Ambiguity and High Impact, AI Guardrail: No Invented Facts (Explicit Not Found / Needs Review States), AI Guardrail: Segmented Performance Evaluation and Drift Monitoring, Human-in-the-Loop (HITL) Review, Document AI / OCR Service (+19 more)

### Community 54 - "Photo Analysis · money.py"
Cohesion: 0.17
Nodes (24): correct_type(), doc_view(), _file(), get_doc(), _latest_cls(), list_docs(), original(), page_image() (+16 more)

### Community 55 - "Stage Views & Decisions API · post"
Cohesion: 0.16
Nodes (22): _layers(), GPU_LAYERS="qwen3.5:4b=33:3900/32:2800,qwen3:4b-instruct-2507-q4_K_M=37:3250"…, doc(), _estimate(), _fake_cls(), _filler(), _lm(), page() (+14 more)

### Community 56 - "Document · Model"
Cohesion: 0.12
Nodes (23): annotate(), assess(), explain(), features(), _load(), load_weights(), mismatch(), Model (+15 more)

### Community 57 - "reports.py"
Cohesion: 0.16
Nodes (19): _above(), _below(), _box(), build(), build_pages(), main(), Document, Path (+11 more)

### Community 58 - "ui.tsx · ClaimsList.tsx"
Cohesion: 0.14
Nodes (22): gpu_proc_mb(), gpu_used_mb(), main(), med(), page_text(), Runner memory probe (19 Nov 2026, plan step 1a): does Ollama's model runner…, (dedicated, shared) GPU memory of one process, from Windows' GPU Process Memory…, The runner's prompt-cache lines in Ollama's server log written since `since`:… (+14 more)

### Community 59 - "Coverage.tsx · grounding.py"
Cohesion: 0.13
Nodes (21): _claim(), estimates(), _lines(), _open(), _pairs(), planted(), fixture, Per-room repeats on long Xactimate estimates (HANDOFF entry 30). An estimate… (+13 more)

### Community 60 - "ui.tsx · Dashboard.tsx"
Cohesion: 0.12
Nodes (24): AC-057: Extracted Data Editable While Machine Output and Evidence Are Retained, AI Capability: Estimate/Invoice Comparison, AI Governance, AI Capability: AI Insights Assistant, AI Output Contract, AI Capability: Policy Clause Retrieval, AI Services (Shared Capabilities, Not an Autonomous Decision-Maker), AI Capability: Summarisation (+16 more)

### Community 61 - "config.py"
Cohesion: 0.15
Nodes (22): Busy, hold(), Hold the lock for one measurement. Re-entrant within a process and for children…, hold(wait=False) found the lock taken, or the main app working through jobs., _started(), _blocks(), _dead_pid(), lk() (+14 more)

### Community 62 - "Seed Data & API Tests"
Cohesion: 0.19
Nodes (21): Page, Page images are read lazily: a 600-page document's text work never touches its…, apply(), _groups(), _is_pdf(), _page_words(), ndarray, Page (+13 more)

### Community 63 - "test_removal.py"
Cohesion: 0.13
Nodes (22): answer_for(), The model's raw answer to one question, as settle() reads it. `to_box` turns a…, analyze_photo_v4(), caption_match_of(), check_claims(), photo-v4: the verdict on each claim (photo_claims.Claim) about one photo. Three…, photo-v3's caption chip from the caption's claims, so the viewer and the review…, photo-v4 in photo-v3's shape (observations with boxes, the caption chip,… (+14 more)

### Community 64 - "api/settlement.py · ui.tsx"
Cohesion: 0.20
Nodes (21): activity(), audit_view(), c_locked(), claim_eta(), claim_jobs(), dashboard(), Disposition, finding_view() (+13 more)

### Community 65 - "App Package"
Cohesion: 0.16
Nodes (21): check_all(), check_photo(), claim_view(), damage_descriptions(), _name(), photo_evidence(), AIOutput, Document (+13 more)

### Community 66 - "Claim Report & Pack"
Cohesion: 0.12
Nodes (21): Context, field_signals(), page_quality(), quality_blur(), quality_low_contrast(), Line id -> its OCR words (x0, x1, text, score): the live `_words` of a freshly…, Sharpness and contrast of a page image, at a 1,275 px width: the variance of…, 0 for a good scan (>= SHARP_REF), 1 at SHARP_FLOOR and below, on a log scale… (+13 more)

### Community 67 - "Claim Intake UI"
Cohesion: 0.16
Nodes (18): PageProfile, boundaries(), _family_label(), join(), label(), _new_id(), _opens(), Part (+10 more)

### Community 68 - "Logo.tsx"
Cohesion: 0.13
Nodes (21): Does the (image part of the) rendered page look like a scanned document rather…, scan_like(), classify(), family_counts(), fnol_prior(), keyword_prior(), needs_image(), _opening() (+13 more)

### Community 69 - "Core Models, DB & Auth · api/__init__.py"
Cohesion: 0.13
Nodes (22): AC-055: Create a Claim and Locate It by Claim ID, AC-058: Parallel Stage Processing With Configured Dependencies, Claim ID (Shared Claim Identifier), Assignment-Based Claim-Level Access Scopes, Claim-Level Status Model, Claim Status: Pending Approval, End-to-End Claim Workflow (Nine Steps), Success Measure: Workflow Reliability (+14 more)

### Community 70 - "Claim Report & Pack · test_accuracy.py"
Cohesion: 0.23
Nodes (20): Every field of the document type that the page prints after one of its labels., read(), doc(), _examples(), _field(), _fnol(), page(), _pdf() (+12 more)

### Community 71 - "Deterministic Table Parsing · _Resp"
Cohesion: 0.18
Nodes (19): client(), drain(), fake_chat_json(), make_docx(), make_eml(), png(), fixture, Intake of emails (.eml), spreadsheets (.xlsx, .csv) and Word files (.docx):… (+11 more)

### Community 72 - "run()"
Cohesion: 0.14
Nodes (20): _auto_running(), autoclose_match(), autoclose_names(), base(), close_app(), _env_list(), holders(), _names() (+12 more)

### Community 73 - "Seed Data & API Tests · User"
Cohesion: 0.10
Nodes (19): compilerOptions, isolatedModules, jsx, lib, module, moduleResolution, noEmit, resolveJsonModule (+11 more)

### Community 74 - "Seed Data & API Tests · test_api_contract.py"
Cohesion: 0.14
Nodes (20): Actual Cash Value (ACV), Claim Exposure (Current Exposure), Decimal Arithmetic for Financial Values (No Binary Floating-Point), Open Decision: Geography, Currency, Language and Date Conventions, Open Decision: Settlement Methodology and Calculation Order, Depreciation (Recoverable and Non-Recoverable), Deterministic Calculation Service for Money Arithmetic, Financial Adjustments (+12 more)

### Community 75 - "User · User · test_api_contract.py"
Cohesion: 0.16
Nodes (16): claims_of(), _damage_true(), label(), main(), Photo-claim eval (photo-v4): does the photo check confirm what the text truly…, True or false for the photo's truth; None when the truth says nothing about it…, A photo's claims from all its texts, each once: (claim, label, index of the…, run() (+8 more)

### Community 76 - "User · Writer"
Cohesion: 0.16
Nodes (14): _addr(), Attachment, _content(), html_to_text(), _leaves(), parse(), Parsed, Outlook / RFC 822 emails (.eml): headers, body text, attachments, and a reading… (+6 more)

### Community 77 - "reports.py · Writer"
Cohesion: 0.16
Nodes (18): _audit(), cached_holders(), card(), free_for_model(), _make_room(), manual_close(), _note_close(), ollama_ps() (+10 more)

### Community 78 - "patch"
Cohesion: 0.13
Nodes (14): end_batch(), Let the current batch run without waiting (Ollama places the model itself,…, The GPU queue ran dry: an override lasts for one batch only., run_anyway(), Machine, A fake 4 GB card, Ollama and the apps on it. `apps`: name -> (pid, MB)., test_a_copy_at_a_lower_step_runs_through_the_batch_and_is_measured_again_at_the_next(), test_a_copy_at_ollamas_own_placement_is_kept_during_a_run_anyway() (+6 more)

### Community 79 - "Evidence & Initial Review UI · User"
Cohesion: 0.17
Nodes (17): _arg(), load(), main(), Connection, Path, Compare a claim processed by the main app (old pipeline) with its replay in…, _ro(), _secs() (+9 more)

### Community 80 - "Coverage.tsx · Coverage.tsx"
Cohesion: 0.20
Nodes (15): Api, _arg(), counts(), main(), _norm(), _password(), Connection, Path (+7 more)

### Community 81 - "TypeScript Config"
Cohesion: 0.19
Nodes (17): body(), client(), drain(), fake_chat_json(), packet_pdf(), page(), _pp(), fixture (+9 more)

### Community 82 - "now()"
Cohesion: 0.25
Nodes (17): collect(), family(), fit_stage(), fixtures(), load_doc(), load_records(), main(), _peers() (+9 more)

### Community 83 - "eval/__init__.py"
Cohesion: 0.24
Nodes (8): clean(), font(), Reading copies: emails, sheets and Word files rendered to a plain PDF with a…, Running text, wrapped at word boundaries to the measured page width., (font file, or None for base-14 Helvetica; the Font used to measure text)., Lines onto pages, with a running header and a page footer., Characters of `text` that fit in `room` points, cut at a column bar or a space…, Writer

### Community 84 - "PRD: Intake & Non-Functional · sentence_mentions()"
Cohesion: 0.15
Nodes (18): _component_of(), Context, _listed(), _mask(), _negated(), page_mentions(), The text with the areas blanked out, so "sales floor" is no floor and "first…, The damage a sentence says is not there ("no visible mould", "free of cracks"):… (+10 more)

### Community 85 - "app/__init__.py"
Cohesion: 0.15
Nodes (16): damage_words(), What a statement's damage word says, for people: the first reading of its word…, claim(), _inventory(), _line_row(), _ms(), fixture, Damage descriptions compared across documents (services/descriptions.py,… (+8 more)

### Community 86 - "estimate.py"
Cohesion: 0.14
Nodes (11): OllamaProvider, Will `model` with forced layers fit? Free = card total minus what other apps…, Embeddings on the CPU (num_gpu 0): bge-m3 is small, and loading it on the 4 GB…, test_a_model_ollama_placed_itself_is_not_reloaded_on_every_call(), A new process (the next eval, a restarted server) holds no placement for a…, A model still loaded holds compute buffers that /api/ps does not report.…, test_a_model_left_loaded_by_another_process_gets_its_planned_layers(), test_chat_json_fixed_options_and_salvage() (+3 more)

### Community 87 - "api/__init__.py"
Cohesion: 0.15
Nodes (14): client(), _drain(), _found(), _jpeg(), made(), fixture, Photos printed inside PDFs (vision/figures.py, fig-v1): found with their kind…, Qwen3-VL repeated one limitation until the output cap, so the summary after it… (+6 more)

### Community 88 - "test_segment.py"
Cohesion: 0.18
Nodes (16): boxStyle(), cellLabel(), Ctx, docOf(), EvidenceDrawer(), EvidenceProvider(), EvidenceReq, SourceButton() (+8 more)

### Community 89 - "documents.py"
Cohesion: 0.19
Nodes (16): Page, children(), file_doc(), first_page(), is_active(), page_of(), pages_of(), pdf_path() (+8 more)

### Community 90 - "Core Models, DB & Auth · Line"
Cohesion: 0.19
Nodes (16): action(), best_match(), _compatible(), finding_key(), fval(), invoices(), lexical(), meaning() (+8 more)

### Community 91 - "Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker) · build()"
Cohesion: 0.18
Nodes (13): candidates(), opens_with_title(), FNOL detection (fnol-v1): scores a document's first pages, or an email's own…, (the line can be a title, its text without an email subject prefix). Short…, Score the given pages together (a document's first pages, an email's body, or a…, A first-notice title on a title-like line among the page's first OPEN_LINES…, A document's first pages; an email's whole body (its reading copy holds only…, Where in one document a first notice may sit: (first page, last page, score),… (+5 more)

### Community 92 - "providers/__init__.py"
Cohesion: 0.24
Nodes (12): estimate_totals(), _estimate_v1_lines(), _estimate_v2_lines(), _inv(), InvLine, invoice_total(), leakage(), Line (+4 more)

### Community 93 - "ui.tsx · services/settlement.py"
Cohesion: 0.20
Nodes (13): _automation_words(), blocks(), _end(), has_macros(), _pdf_ok(), plain_pdf(), Path, Word files (.docx): the reading copy is made by Microsoft Word when it is… (+5 more)

### Community 94 - "Deterministic Table Parsing"
Cohesion: 0.23
Nodes (12): FindingSink, Session, run_all(), build_claim(), _estimate(), _flag(), _line(), Build #3 and release: estimate flags, invoice leakage, the 122,960.00… (+4 more)

### Community 95 - "Adjuster & Coverage Rules · AIOutput"
Cohesion: 0.21
Nodes (15): doc_ids(), _family(), _fnol_title(), image_cover(), _markers(), _norm_head(), profile(), profile_page() (+7 more)

### Community 96 - "PRD: Estimate & Invoice Validation"
Cohesion: 0.19
Nodes (15): compact(), crop(), _describe(), plan(), _priority(), Targeted re-read of one disputed value (reread-v1, A4, 14 Nov 2026). Whole…, Read one value again from its region at 300 DPI. Returns the answer with its…, A disputed value with a place to look: the second reader disagrees, a check or… (+7 more)

### Community 97 - "Request"
Cohesion: 0.18
Nodes (15): arith_ok(), _d(), grounded_rows(), parse(), parse_cells(), Deterministic table rows from a document's own text lines (estimate and invoice…, One table row, or None. Layout: code | description | qty | unit | price | total…, A wrapped cell sits directly under the line above (within ~1.3 line heights),… (+7 more)

### Community 98 - "User · User · coverage.py"
Cohesion: 0.19
Nodes (15): _background(), build(), _invoice_scan(), _logo(), main(), _photo(), Page, Path (+7 more)

### Community 99 - "models.py · test_removal.py"
Cohesion: 0.27
Nodes (15): client(), _drop_test_steps(), ids(), login(), new_claim(), fixture, Removing a claim and restoring it (services/removal.py): the claim leaves every…, Leave no queued step of these claims for the tests that run the job runner… (+7 more)

### Community 100 - "Deterministic Table Parsing · test_api_contract.py"
Cohesion: 0.17
Nodes (11): client(), _jpeg(), login(), fixture, Contract tests for the endpoints the React screens read: response shapes match…, Regression: numpy booleans in the photo quality check made every photo ingest…, Real qwen3.5:4b output on the flooded storage-room photo: four damage types on…, test_claim_screens_contract() (+3 more)

### Community 101 - "api/settlement.py · ui.tsx · record()"
Cohesion: 0.22
Nodes (14): AuditEvent, ClaimIn, ClaimPatch, complete_stage(), create_claim(), patch_claim(), BaseModel, post (+6 more)

### Community 102 - "Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)"
Cohesion: 0.20
Nodes (13): analyse(), detect(), main(), Path, Figure eval: photos printed inside PDFs (seed/generate_figures.py) found,…, Rules only: the scores and the (truth, found) pairs., One photo call per matched photo, with the context the pipeline would send…, crop() (+5 more)

### Community 103 - "patch · ensure()"
Cohesion: 0.19
Nodes (14): enabled(), ensure(), planned_layers(), How long a GPU job waits for memory before it runs anyway with Ollama's own…, Every other Ollama model out, with its VRAM released (the provider waits for…, Before a GPU job: make room for `model` on the GPU, or say why not (the lane…, Unload `model` and wait until its VRAM reads as released; its next load picks…, What the header chip and its GPU panel show. Without holders it reads no… (+6 more)

### Community 104 - "Document Loading & OCR"
Cohesion: 0.26
Nodes (11): recent_closes(), Verdict, _Db, _lane(), GPU guard (services/gpu.py), its place in the GPU lane (jobs.py) and its API…, test_a_failing_guard_never_fails_the_job(), test_a_gpu_job_waits_with_its_reason_then_runs_with_a_fresh_start(), test_a_stopping_server_leaves_the_waiting_job_for_the_next_start() (+3 more)

### Community 105 - "documents.py · segments.py"
Cohesion: 0.29
Nodes (13): create_children(), duplicate_of(), _jac(), _ocr_in(), page_sets(), Document, Session, Child documents over page ranges of a long file (segment-v1): creating them,… (+5 more)

### Community 106 - "Deterministic Table Parsing · test_insights.py"
Cohesion: 0.16
Nodes (10): chat_json(), One structured call, as providers.ollama.OllamaProvider.chat_json (same answer…, _answer(), _demo_claims(), fixture, Grouped AI Insights (services/insights.py): one ranked card per stage and rule…, These claims are built from the demo's ground truth (build_claim), so the made-…, test_a_failed_check_is_kept_for_audit_but_never_shown() (+2 more)

### Community 107 - "tasks/__init__.py"
Cohesion: 0.18
Nodes (7): _doc(), _field(), Build #2: FNOL vs adjuster comparison, coverage proposals and reviewer…, One photo can carry several review signals, so each finding's title names its…, _row(), test_adjuster_and_coverage_screens_and_decisions(), test_every_photo_review_signal_has_its_own_title()

### Community 108 - "ui.tsx · services/settlement.py · row_mentions()"
Cohesion: 0.22
Nodes (12): claim(), fake_model(), _photo(), _png(), fixture, Photos as evidence (services/evidence.py): photo references in the file's text,…, Teardown: this module's claim leaves no queued job behind. Its documents are…, _run() (+4 more)

### Community 109 - "Path"
Cohesion: 0.20
Nodes (14): Bluepond.ai, Internally Consistent End-to-End Sample Claim Before UAT, David Carter (Sample Adjuster), Property Claim Review & Settlement PRD v1.0, Prototype Issue: Estimate Line Items Do Not Sum to the Displayed RCV, Prototype Issue: Leakage Category Exclusivity and Amount Basis, Prototype Issue: Sample UI Dates Must Not Be Used as Real Dates, Nine-Screen Reference UI Board (Figure A1) (+6 more)

### Community 110 - "Review Actions & Documents UI · User"
Cohesion: 0.19
Nodes (6): blobs(), LlamaServer, llama.cpp's llama-server run directly (plan step 1c, 19 Nov 2026): the A/B…, The GGUF files behind an Ollama model name: {"model": path, "projector": path |…, The one llama-server process: started for a (model, vision) setup, replaced…, The extraction eval with llama-server run directly in place of Ollama (plan…

### Community 111 - "User · User · demo_snapshot.py"
Cohesion: 0.23
Nodes (13): Append-Only Audit Trail, Role-Based Access Control (RBAC), Report: Audit/Export, SET-03: Decision Capture, WRK-06: Activity Timeline, Risk: Sensitive Claim Data Exposure, Auditor / Read-only Reviewer, Claims Handler (+5 more)

### Community 112 - "conftest.py"
Cohesion: 0.26
Nodes (11): found_differences(), _lines(), main(), _matches(), mentions_of(), Cross-document description eval (plan step 3d): one claim file written out as…, What services/descriptions.collect reads from the database, read from the…, As descriptions.build shows them: each difference once, on its area's card or… (+3 more)

### Community 113 - "Financials.tsx · sections()"
Cohesion: 0.20
Nodes (12): _anchor(), colhdr(), heading(), A table's column header: three or more different column words on one printed…, A short all-capitals heading row between line items ("C | FLOORING",…, A room's totals line or its measurements ("Totals: Kitchen", "Height: 8' 352.00…, A row's own printed line among the ones it cites: the one sharing most words…, Section number per row, from the printed page lines between consecutive rows: a… (+4 more)

### Community 114 - "Vision Tasks & CLI · Claim"
Cohesion: 0.33
Nodes (9): attach_captions(), Captions for the photos found inside sheets. The page's layout is the side…, _items(), _lines(), _photo(), Photos printed on scanned sheets (vision/scan_figures.py, scan-v1): the pixel…, test_a_grid_takes_the_row_below_and_body_text_beside_a_photo_is_no_caption(), test_a_sheet_photo_is_filed_with_how_it_was_found() (+1 more)

### Community 115 - "Response"
Cohesion: 0.31
Nodes (9): cross_doc(), _photo_name(), Document, Session, Evidence rules (plan step 3, 19 Nov 2026): review signals from the photo checks…, run(), text_photo(), asserted_text() (+1 more)

### Community 116 - "vite.config.ts"
Cohesion: 0.27
Nodes (7): _gps(), hamming(), _km(), metadata(), date, Photo metadata and quality signals (no model). Authenticity signals are review…, signals()

### Community 117 - "User · User"
Cohesion: 0.20
Nodes (7): call_stats(), ProviderError, RuntimeError, From /api/show, cached. Ollama answers 400 when `think` is sent to a model…, Where the model sat for the call just made: the share of it in VRAM (size_vram…, One structured call. Returns (data, meta). A cut-off (`done_reason ==…, Per-call numbers from Ollama's response: where the time went and whether the…

### Community 118 - "estimate.py · _get()"
Cohesion: 0.22
Nodes (7): _get(), _http(), Response, One keep-alive connection pool for every Ollama request. A fresh httpx.get()…, Unload `names` (keep_alive 0). Returns once they are gone and the VRAM they…, 4 GB GPU: unload every other model so the requested one gets all of the VRAM.…, Client

### Community 119 - "image_for_model()"
Cohesion: 0.36
Nodes (8): main(), _match(), _norm(), Path, Scan-figure eval: photos printed on scanned sheets…, run(), similarity(), test_photos_on_scanned_sheets_are_found_and_captioned()

### Community 120 - "models.py · remove()"
Cohesion: 0.28
Nodes (9): hold_strays(), Session, User, Hide the claim and hold its steps. The caller commits., Bring the claim back and queue its held steps again. The caller commits, then…, Hold queued steps of removed claims. A server on older code, without the hold…, _reason(), remove() (+1 more)

### Community 121 - "Coverage.tsx · Coverage.tsx · .chat_json()"
Cohesion: 0.39
Nodes (8): call(), caps(), main(), placement(), _probe(), How much of each model fits on the 4 GB card, and how fast it runs there (Phase…, smi(), unload_all()

### Community 122 - "Coverage.tsx · Coverage.tsx · _get()"
Cohesion: 0.32
Nodes (3): Group, One picture: its first copy (checked), the other copies, the numbers it carries…, The claims to check on `doc_id` (the first copy: every copy's texts; a crop:…

### Community 123 - "User · User · ollama.py"
Cohesion: 0.36
Nodes (7): _partial_array(), Local model provider (Ollama). One GPU lane: calls are serialised process-wide…, Keep every complete top-level field of a cut-off or broken JSON object. Returns…, Complete elements of a JSON array that may be cut off. Returns (elements,…, salvage_json(), _ws(), test_salvage_keeps_complete_fields_and_rows()

### Community 124 - "estimate.py · .layers()"
Cohesion: 0.25
Nodes (5): ollama_log(), Path, The model's weights file name (sha256-...), from the FROM line /api/show gives;…, {"gpu": 32, "total": 34}: how many of the model's layers its latest load put on…, Ollama's server log: OLLAMA_LOG, else where Ollama writes it on Windows…

### Community 125 - "manual_close()"
Cohesion: 0.32
Nodes (8): _ago(), _main_db(), A main database with a jobs table: rows of (status, started_at, finished_at),…, 19 Nov: the main app answered on :8000 with nothing running while its database…, RUN_JOBS=off: :8000 serves main for browsing, its health reports jobs.paused,…, test_a_job_runner_that_is_off_holds_nothing_back(), test_a_paused_main_queue_does_not_hold_measurements(), test_main_queue_counts_only_while_the_main_app_answers()

### Community 126 - "Seed Data & API Tests · claim_data.py · ollama.py"
Cohesion: 0.48
Nodes (6): calibrate(), image(), interpret(), iou(), main(), Bounding-box convention calibration. Draws shapes at known positions, asks the…

### Community 127 - "vision/calibrate.py"
Cohesion: 0.47
Nodes (5): main(), _opt(), The machine-wide GPU lock from the command line (the lock itself is…, The program to start. On Windows a relative path like .venv/Scripts/python…, _resolve()

### Community 128 - "Photo Analysis · Money"
Cohesion: 0.40
Nodes (3): Money, Decimal stored as exact text (SQLite has no decimal type). Never float., TypeDecorator

### Community 129 - "reports.py · Writer · need_steps()"
Cohesion: 0.50
Nodes (5): need_mb(), need_steps(), (MB for the planned placement, MB for the lowest forced step), margins…, VRAM the model's planned placement needs (GPU_LAYERS first step plus the…, test_need_steps()

### Community 130 - "reports.py · Writer · parse_counters()"
Cohesion: 0.40
Nodes (5): parse_counters(), process_vram(), `pid_N_luid_X_phys_0=bytes` lines -> {pid: MB} on one adapter. A laptop lists…, {pid: MB of dedicated GPU memory}, or None when the counters could not be read., test_counters_are_read_on_the_nvidia_adapter()

### Community 131 - "estimate.py · .gpu_status()"
Cohesion: 0.40
Nodes (4): _nvidia_smi(), After an unload: read nvidia-smi afresh (not the 10 s cache) until the used…, What is loaded and how much of it sits in VRAM. `degraded` means layers that…, _settle_vram()

### Community 132 - "need_steps()"
Cohesion: 0.50
Nodes (3): OLLAMA_URL, batch_decide_gpu.sh script, st()

### Community 133 - "Coverage.tsx · Coverage.tsx · .gpu_status()"
Cohesion: 0.50
Nodes (3): OLLAMA_URL, batch_decide_long_gpu.sh script, st()

### Community 134 - "fetch_layout_model.py"
Cohesion: 0.60
Nodes (4): degrade(), main(), Path, Degraded scans of the synthetic documents, for calibrating the field confidence…

### Community 135 - "models.py · schemas.py · main_health()"
Cohesion: 0.67
Nodes (4): main_alive(), main_health(), (alive, health): whether the main claims app answers on :8000, and its…, test_only_the_claims_app_on_8000_counts_as_the_main_app()

### Community 136 - "Seed Data & API Tests · test_api_contract.py · clip()"
Cohesion: 0.50
Nodes (3): ok(), Response, Sandbox only: make the reviewer decisions that come before settlement on the…

### Community 137 - "vercel.json"
Cohesion: 0.50
Nodes (3): git, deploymentEnabled, $schema

### Community 139 - "Deterministic Table Parsing · _demo_claims()"
Cohesion: 0.67
Nodes (3): _demo_claims(), fixture, These claims are built from the demo's ground truth, so the made-up demo price…

### Community 140 - "scripts/gpu_lock.py"
Cohesion: 0.67
Nodes (3): fresh_guard(), fixture, Guard on, a clean state, the test ladder, and nothing slow or real underneath.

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
- **191 isolated node(s):** `TabKey`, `ToastT`, `Variant`, `Sec`, `ClaimCtx` (+186 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **53 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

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
- **Why does `DocContent` connect `Dashboard.tsx` to `app/gpu_lock.py`, `models.py`, `Claim Workspace & Overview UI`, `report.py · pipeline.py`, `ts`, `Stage Views & Decisions API`, `Document`, `Adjuster & Coverage Screens`, `Seed Data & API Tests · claim_data.py`, `Approval`, `Stage Views & Decisions API · post`, `Document · Model`, `Seed Data & API Tests`, `Claim Report & Pack`, `Claim Intake UI`, `Logo.tsx`, `Claim Report & Pack · test_accuracy.py`, `TypeScript Config`, `now()`, `Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker) · build()`, `Adjuster & Coverage Rules · AIOutput`, `PRD: Estimate & Invoice Validation`, `Request`?**
  _High betweenness centrality (0.038) - this node is a cross-community bridge._
- **Why does `Page` connect `Seed Data & API Tests` to `Request`, `Claim Report & Pack`, `Dashboard.tsx`, `app/gpu_lock.py`, `Claim Report & Pack · test_accuracy.py`, `Adjuster & Coverage Screens`, `Seed Data & API Tests · claim_data.py`, `Approval`, `TypeScript Config`, `report.py · pipeline.py`, `app/__init__.py`, `ts`, `Stage Views & Decisions API · post`, `Adjuster & Coverage Rules · AIOutput`?**
  _High betweenness centrality (0.023) - this node is a cross-community bridge._
- **Why does `Line` connect `Adjuster & Coverage Screens` to `Request`, `Claim Report & Pack`, `Document`, `app/gpu_lock.py`, `Dashboard.tsx`, `Claim Report & Pack · test_accuracy.py`, `Seed Data & API Tests · claim_data.py`, `Approval`, `TypeScript Config`, `report.py · pipeline.py`, `ts`, `Stage Views & Decisions API · post`, `estimate.py · stages.py`, `Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker) · build()`, `Stage Views & Decisions API`, `Seed Data & API Tests`?**
  _High betweenness centrality (0.012) - this node is a cross-community bridge._