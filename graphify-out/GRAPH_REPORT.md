# Graph Report - merge-evidence-c  (2026-11-19)

## Corpus Check
- 193 files · ~272,866 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 3696 nodes · 9326 edges · 187 communities (138 shown, 49 thin omitted)
- Extraction: 93% EXTRACTED · 6% INFERRED · 0% AMBIGUOUS · INFERRED: 605 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Core Models, DB & Auth
- types.ts
- app/gpu_lock.py
- DocContent
- Adjuster & Coverage Rules
- main.py
- Reports.tsx
- PRD: Settlement, Approval & Closure
- ui.tsx
- Documents API
- Review Actions & Documents UI
- services/evidence.py
- Coverage.tsx · Coverage.tsx
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)
- models.py
- Dashboard.tsx
- Claim Workspace & Overview UI
- document.py
- Property Claim Review & Settlement Application
- Coverage.tsx
- config.py
- classify.py
- Stage Views & Decisions API
- models.py · models.py
- Document
- test_segment.py
- Seed Data & API Tests · claim_data.py
- Adjuster & Coverage Rules · AIOutput
- api/settlement.py
- services/descriptions.py
- Extraction Grounding Checks
- Claims API & Stage Sign-off
- now()
- reports.py
- PRD: Security, RBAC & Audit
- photo.py
- Reports.tsx · Reports.tsx
- sentence_mentions()
- estimate.py
- vision/photo_claims.py
- Vision Tasks & CLI
- jobs.py
- Financials.tsx
- pipeline.py
- refresh()
- api/settlement.py · adjuster.py
- config.py · review.py
- Image Authenticity Checks
- Deterministic Table Parsing
- PRD: Workflow & Status Model
- Stage Views & Decisions API · post
- Settlement API & Approvals · get
- estimate.py · stages.py
- Photo Analysis
- ui.tsx · services/settlement.py
- TypeScript Config
- Sandbox Demo Prep
- Ollama Provider
- storage.py
- ui.tsx · Layout.tsx
- generate_scanned_figures.py
- test_build3.py
- PRD: Integrations & Roadmap
- Descriptions.tsx
- Claim Workspace & Overview UI · claim_data.py
- scan_figures.py
- runner_probe.py
- Document Loading & OCR
- Brand Logo
- Evidence & Initial Review UI · segments.py
- Core Models, DB & Auth · api/__init__.py
- Sandbox Photo Upload
- api/settlement.py · stages.py
- llamacpp.py
- test_photo_v4.py
- Adjuster & Coverage Screens
- sandbox_photos.py
- reports.py · word.py
- Evidence & Initial Review UI
- Photo Analysis · money.py
- reports.py · Writer
- api/evidence.py
- Stage Views & Decisions API · BaseModel
- Evidence & Initial Review UI · User
- Adjuster & Coverage Rules · AIOutput · Line
- pipeline.py · long.py
- models.py · schemas.py
- test_descriptions.py
- BaseModel
- test_segment.py · Evidence.tsx
- api.ts
- Deterministic Table Parsing · _Resp
- Approval
- Logo.tsx
- Seed Data & API Tests · User
- test_evidence.py
- Seed Data & API Tests
- Settlement Screen
- api/settlement.py · coverage.py
- Image Authenticity Checks · fixture
- User · User
- patch
- tasks/__init__.py
- eval/__init__.py
- app/__init__.py
- User · User · Property Claim Review & Settlement PRD v1.0
- eval/photo_claims.py
- eval/descriptions.py
- _join()
- User · User · imagecheck.py
- test_scan_figures.py
- scans.py
- Claim Report & Pack
- tests/__init__.py
- Vision Tasks & CLI · Claim
- models.py · sections()
- rules/evidence.py
- Adjuster & Coverage Screens · manual_close()
- Settlement Screen · vision/calibrate.py
- Claim
- get
- App Package
- Vision Tasks & CLI · Parsed
- Claim Report & Pack · parse_counters()
- fetch_layout_model.py
- Response
- Image Authenticity Checks · skipif
- vercel.json
- ui.tsx · services/settlement.py · current_user()
- batch_evidence_gpu.sh
- Request
- intake/__init__.py
- sandbox_photos.py · sandbox_photos.py
- AIOutput
- patch · patch
- post
- User
- patch · patch
- User · User
- post · post
- Approval · Approval
- Documents API · BaseModel
- Claim · Claim
- Documents API · User
- BaseModel · BaseModel
- post · post
- User · User
- Request · Request
- PRD: Workflow & Status Model · RuntimeError
- User · User · Request
- User · User
- Document · Document
- AIOutput · AIOutput
- Document · Document
- Claim · Claim
- Extraction Grounding Checks · User
- Claim · Claim
- Claim · Claim
- Claim · Claim
- Claim · Claim
- date
- User · User
- date · date
- Path
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker) · parametrize
- ui.tsx · ClaimsList.tsx
- Claim · Claim
- Connection
- Correction
- Finding
- fixture
- get · get
- handler
- ollama.py
- Job
- Line
- Page
- Response · Response
- User · User

## God Nodes (most connected - your core abstractions)
1. `cx()` - 109 edges
2. `DocContent` - 104 edges
3. `Page` - 67 edges
4. `Document` - 58 edges
5. `User` - 45 edges
6. `Line` - 45 edges
7. `Claim` - 44 edges
8. `money()` - 41 edges
9. `ts` - 40 edges
10. `AIOutput` - 38 edges

## Surprising Connections (you probably didn't know these)
- `_Row` --uses--> `Line`  [INFERRED]
  backend/app/vision/rows.py → backend/app/vision/document.py
- `claim_jobs()` --uses--> `Job`  [INFERRED]
  backend/app/api/claims.py → backend/app/models.py
- `complete_stage()` --uses--> `Job`  [INFERRED]
  backend/app/api/claims.py → backend/app/models.py
- `bottom_line_job()` --uses--> `Job`  [INFERRED]
  backend/app/services/insights.py → backend/app/models.py
- `_request()` --uses--> `Job`  [INFERRED]
  backend/app/services/insights.py → backend/app/models.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Decision Architecture: AI Proposes, Rules Validate, People Decide** — prd_principle_ai_proposes_rules_validate_people_decide, prd_ai_services, prd_business_rule_catalogue, prd_hitl_review [EXTRACTED 1.00]
- **Nine-Screen End-to-End Claim Workflow (Dashboard Through Settlement and Closure)** — prd_screen_claims_dashboard, prd_screen_claim_intake, prd_screen_claim_workspace, prd_screen_initial_claim_review, prd_screen_policy_coverage_review, prd_screen_adjuster_findings_review, prd_screen_estimate_analysis, prd_screen_invoices_financial_validation, prd_screen_settlement_approval_closure [EXTRACTED 1.00]
- **Settlement Calculation Components (RCV/ACV, Depreciation, Deductible, Prior Payments, Adjustments to Net Settlement)** — prd_rcv, prd_depreciation, prd_acv, prd_deductible, prd_prior_payments, prd_financial_adjustments, prd_net_settlement_consideration, prd_entity_settlement_recommendation [EXTRACTED 1.00]

## Communities (187 total, 49 thin omitted)

### Community 0 - "Core Models, DB & Auth"
Cohesion: 0.03
Nodes (89): api, ApiError, ClaimLayout, ClaimsList, Coverage, Dashboard, Descriptions, Documents (+81 more)

### Community 1 - "types.ts"
Cohesion: 0.03
Nodes (87): StageMini(), Amt(), CategoryBreakdown(), FlagChip(), ReadMethod(), Signed(), OriginChip(), cx() (+79 more)

### Community 2 - "app/gpu_lock.py"
Cohesion: 0.05
Nodes (78): aligned_lines(), _cells(), check(), _clusters(), Col, _cost(), dec(), _dedupe() (+70 more)

### Community 3 - "DocContent"
Cohesion: 0.05
Nodes (72): DocContent, Call, home_pages(), The page a field most likely belongs to (used to settle two verified values…, extraction_schema(), field_schema(), Document classes (PRD 6) and the fields/tables extracted from each. Field kinds…, One object per call: the requested fields (all of the type's fields when… (+64 more)

### Community 4 - "Adjuster & Coverage Rules"
Cohesion: 0.05
Nodes (70): annotate(), assess(), auc(), calibrate(), Context, ece(), Example, examples_from_corrections() (+62 more)

### Community 5 - "main.py"
Cohesion: 0.06
Nodes (59): LOSS_ICONS, LossType(), STAGE_LABEL, useHealth(), etaText(), foldRulePasses(), isActive(), JOB_LABEL (+51 more)

### Community 6 - "Reports.tsx"
Cohesion: 0.05
Nodes (63): FLAG, FindingActions(), FindingList(), isOpenFinding(), dateTime(), money(), todayIso(), Proposal() (+55 more)

### Community 7 - "PRD: Settlement, Approval & Closure"
Cohesion: 0.06
Nodes (57): RunAnyway(), ClaimRow(), ORDER, PhotoClaims(), refsOf(), VERDICT, VerdictPill(), COMPARE_LABEL (+49 more)

### Community 8 - "ui.tsx"
Cohesion: 0.05
Nodes (50): Adjuster, DecisionControl(), DecisionOption, OUTCOME, OutcomeIcon(), outcomeTone(), StageTitle(), TONE_ON (+42 more)

### Community 9 - "Documents API"
Cohesion: 0.10
Nodes (55): Approval, AuditEvent, approval_view(), ApprovalIn, calc_view(), calculate(), close_claim(), CloseIn (+47 more)

### Community 10 - "Review Actions & Documents UI"
Cohesion: 0.09
Nodes (49): adjuster(), build(), estimate(), fnol(), fnol_fixtures(), fx_adjuster_status(), fx_carrier_report(), fx_email() (+41 more)

### Community 11 - "services/evidence.py"
Cohesion: 0.07
Nodes (48): _claim_refs(), _crop_hash(), evidence_job(), _expand(), _family(), Group, _holder(), Index (+40 more)

### Community 12 - "Coverage.tsx · Coverage.tsx"
Cohesion: 0.07
Nodes (49): is_deduction(), kind_of(), _after_label(), _amounts(), _candidates(), Cell, compare(), _dates() (+41 more)

### Community 13 - "Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)"
Cohesion: 0.08
Nodes (46): estimate_view(), applicable(), coverage(), data(), _demo_for(), demo_list_for(), item_for(), line_unit() (+38 more)

### Community 14 - "models.py"
Cohesion: 0.08
Nodes (47): version_view(), acv_share(), build(), _cites(), component(), delta(), flags(), hrefs() (+39 more)

### Community 15 - "Dashboard.tsx"
Cohesion: 0.08
Nodes (48): is_active(), Takes part in the claim: not a duplicate, failed or retired document, and not a…, amount_label(), bottom_line(), bottom_line_job(), build(), _cached(), check() (+40 more)

### Community 16 - "Claim Workspace & Overview UI"
Cohesion: 0.12
Nodes (48): enqueue(), handler(), classify_job(), _cls_output(), _confidence(), content_for(), crosscheck_job(), enqueue_classify() (+40 more)

### Community 17 - "document.py"
Cohesion: 0.08
Nodes (45): main(), Photo bake-off: run damage analysis on a folder of photos, save box overlays +…, draw_boxes(), main(), Path, Vision CLI for fast prompt/model iteration. python -m app.vision.cli <file>…, _figure_ocr(), _figures() (+37 more)

### Community 18 - "Property Claim Review & Settlement Application"
Cohesion: 0.09
Nodes (45): _days(), counterfactuals(), _date(), _digit_variants(), format_ok(), label_right(), The OCR words (text, score) on the evidence lines that make up the value: words…, Wrong answers a reader could have given for this field, as extracted fields… (+37 more)

### Community 19 - "Coverage.tsx"
Cohesion: 0.06
Nodes (30): call_stats(), _get(), _http(), _nvidia_smi(), ollama_log(), OllamaProvider, ProviderError, Path (+22 more)

### Community 20 - "config.py"
Cohesion: 0.07
Nodes (36): _ctx(), _layers(), _ollama_url(), App settings, loaded from backend/.env (no extra dependency)., GPU_LAYERS="qwen3.5:4b=33:3900/32:2800,qwen3:4b-instruct-2507-q4_K_M=37:3250"…, NUM_CTX_MODEL="qwen3-vl:4b-instruct=4096" -> {model: context size}. Models not…, OLLAMA_URL with "localhost" read as 127.0.0.1. On Windows "localhost" resolves…, Settings (+28 more)

### Community 21 - "classify.py"
Cohesion: 0.08
Nodes (42): main(), Long-file eval (--set long): are the documents inside long files found, and…, One part of a file, as a segment is read: its pages keep their numbers, and the…, _score_fields(), _sets(), _sub(), calibrated(), calibrated_summary() (+34 more)

### Community 22 - "Stage Views & Decisions API"
Cohesion: 0.07
Nodes (31): _add_missing_columns(), Base, init_db(), _json_default(), new_id(), now(), _pragma(), Last line of defence for JSON columns: numpy values from OpenCV checks,… (+23 more)

### Community 23 - "models.py · models.py"
Cohesion: 0.08
Nodes (39): bind(), count(), current(), drop(), get(), put(), Call checkpoints (Session A3, 14 Nov 2026): every model answer a running job…, The job bound to this thread, or None. (+31 more)

### Community 24 - "Document"
Cohesion: 0.10
Nodes (36): Claim, Document, A page range of its parent's file: no bytes or pages of its own., children(), file_doc(), first_page(), ordered(), page_of() (+28 more)

### Community 25 - "test_segment.py"
Cohesion: 0.08
Nodes (36): compactUsd, copyText(), EmailCard(), INACTIVE, KindIcon(), PARTS, short(), SovCard() (+28 more)

### Community 26 - "Seed Data & API Tests · claim_data.py"
Cohesion: 0.05
Nodes (41): @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, dependencies, @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, lucide-react (+33 more)

### Community 27 - "Adjuster & Coverage Rules · AIOutput"
Cohesion: 0.10
Nodes (32): Money, Decimal stored as exact text (SQLite has no decimal type). Never float., fmt(), Decimal, q(), RS-DEMO-1 money rule: Decimal only, two places, rounded half up. The rounding…, Display text for notes and reports, e.g. $172,052.00 or -$1,500.00. Never…, usd() (+24 more)

### Community 28 - "api/settlement.py"
Cohesion: 0.11
Nodes (35): AIOutput, Correction, PRD 6.1 AI output contract., _calibrated(), corrections_for(), doc_fields(), docs_of(), fields() (+27 more)

### Community 29 - "services/descriptions.py"
Cohesion: 0.12
Nodes (33): build(), collect(), _comparable(), Context, differences(), _ext_gap(), _ext_text(), group() (+25 more)

### Community 30 - "Extraction Grounding Checks"
Cohesion: 0.10
Nodes (36): _cell_refs(), dedupe_pool(), file_attachments(), file_figures(), looks_like_email(), _parts_sum(), Decimal, Document (+28 more)

### Community 31 - "Claims API & Stage Sign-off"
Cohesion: 0.07
Nodes (37): AC-063: Payment and Closure Statuses Based on Confirmed Evidence, Claim Status: Payment Processing, Claim Status: Settled, Open Decision: Required Document Formats, Open Decision: Payment Initiation vs External Payment Recording, Open Decision: Approved Pricing Source and Regions, Open Decision: Retention and Compliance Obligations, Open Decision: Service Levels (SLAs) (+29 more)

### Community 32 - "now()"
Cohesion: 0.12
Nodes (31): clip(), amount(), _cell(), _cents(), col_letter(), _column(), detect_sov(), find_sov() (+23 more)

### Community 33 - "reports.py"
Cohesion: 0.10
Nodes (32): grouping(), ({row: group}, "room" | "section" | None). Rows without one are compared with…, finding_id(), Stable id of the finding a rule raises for (claim, code, key); screens use it…, _demo_claims(), _dups(), _fake_model(), _l() (+24 more)

### Community 34 - "PRD: Security, RBAC & Audit"
Cohesion: 0.10
Nodes (35): AC-056: Documents Uploaded, Validated, Classified and Linked to the Correct Claim, AC-059: Coverage, Estimate, Invoice and Financial Findings Are Evidence-Linked and Reviewable, AC-060: Financial Amounts Reproducible From Stored Inputs and Rule Versions, AC-061: Exceptions Can Be Assigned, Dispositioned, Waived and Audited, AC-062: Settlement Approval Follows Authority and Segregation-of-Duties Controls, AC-064: Final Claim Pack Holds Documents, Calculations, Exceptions, Approvals and Payment History, Configurable Approval Authority Limits and Delegation, Authorised Override or Waiver With Recorded Reason (+27 more)

### Community 35 - "photo.py"
Cohesion: 0.09
Nodes (33): question_key(), photo_verify_schema(), One answer per question q1..qn, shaped by the question's kind…, _ask_round(), box_format(), _box_words(), _clean(), context_text() (+25 more)

### Community 36 - "Reports.tsx · Reports.tsx"
Cohesion: 0.10
Nodes (30): BarList(), CountUp(), Donut(), join(), played, prefersReducedMotion(), Ring(), Seg (+22 more)

### Community 37 - "sentence_mentions()"
Cohesion: 0.09
Nodes (33): action_of(), area_key(), area_of_location(), areas_in(), _claims_by_damage(), _component_of(), heading_area(), line_mention() (+25 more)

### Community 38 - "estimate.py"
Cohesion: 0.13
Nodes (31): Every field of the document type that the page prints after one of its labels., read(), crop(), _describe(), plan(), _priority(), Targeted re-read of one disputed value (reread-v1, A4, 14 Nov 2026). Whole…, Read one value again from its region at 300 DPI. Returns the answer with its… (+23 more)

### Community 39 - "vision/photo_claims.py"
Cohesion: 0.11
Nodes (28): claims_from_text(), _component(), _conditions(), _dist(), extent_bin(), _labels(), _opposite_disagrees(), question_text() (+20 more)

### Community 40 - "Vision Tasks & CLI"
Cohesion: 0.14
Nodes (30): Page, Page images are read lazily: a 600-page document's text work never touches its…, photo_page(), A page that is (nearly) all photos: its content is analysed as photos, not read…, _budget(), _chars(), _chunks(), clause_pages() (+22 more)

### Community 41 - "jobs.py"
Cohesion: 0.09
Nodes (27): api_route, CloseApp, gpu_status(), _loopback(), BaseModel, get, Session, User (+19 more)

### Community 42 - "Financials.tsx"
Cohesion: 0.10
Nodes (19): _alive(), pick(), Job, Session, rates(), Whether a live server holds the lease: this runner, or another whose process…, Running jobs that no live server holds go back to the queue, or fail once they…, Heartbeat for this runner's leases, and the same recovery as at start for jobs… (+11 more)

### Community 43 - "pipeline.py"
Cohesion: 0.12
Nodes (31): AI Capability: Policy Clause Retrieval, Claim Data Model and Traceability, Date of Loss, Policy Deductible, Data Entity: Adjuster Report, Data Entity: Claim (Canonical Claim Record), Data Entity: Coverage Assessment, Data Entity: Damage Item (+23 more)

### Community 44 - "refresh()"
Cohesion: 0.21
Nodes (29): activity(), audit_view(), c_locked(), claim_eta(), claim_jobs(), ClaimIn, ClaimPatch, complete_stage() (+21 more)

### Community 45 - "api/settlement.py · adjuster.py"
Cohesion: 0.14
Nodes (29): build(), _cats(), compare_cause(), compare_circumstances(), compare_location(), compare_scope(), _gradual_only(), held_photo_keys() (+21 more)

### Community 46 - "config.py · review.py"
Cohesion: 0.17
Nodes (28): finding_view(), confirm_fnol(), dismiss_fnol(), _fnol_target(), FnolChoice, initial_review(), insights(), insights_summary() (+20 more)

### Community 47 - "Image Authenticity Checks"
Cohesion: 0.10
Nodes (26): Intake, ACCEPT, BY_EXT, BY_TYPE, Dropzone(), extOf(), OLD_OFFICE, take() (+18 more)

### Community 48 - "Deterministic Table Parsing"
Cohesion: 0.10
Nodes (29): API Design Principles, Asynchronous Jobs and Webhooks, Correlation IDs and Trace Context, Open Decision: Intake Channels in Release 1, Desktop-First Responsive Enterprise Web Application, Data Entity: Audit Event, Data Entity: Document, Idempotency Keys (Claim Creation, Document Upload, Payment Initiation) (+21 more)

### Community 49 - "PRD: Workflow & Status Model"
Cohesion: 0.14
Nodes (27): alive(), enabled(), hold(), lock_path(), main_busy(), _main_queue(), _mine(), norm() (+19 more)

### Community 50 - "Stage Views & Decisions API · post"
Cohesion: 0.12
Nodes (28): AI Capability: Entity Resolution, AI Capability: Exception Detection, Business Rule Catalogue (Configurable Rule Groups), Duplicate Detection (Flag With Evidence, Never Silently Delete), Data Entity: Estimate / Estimate Line, Data Entity: Invoice / Invoice Line, MVP 3 - Cost Review, Non-Goal: Automatic Fraud Accusation From Anomaly Scores (+20 more)

### Community 51 - "Settlement API & Approvals · get"
Cohesion: 0.12
Nodes (24): demo_users(), Login, logout(), me(), BaseModel, get, post, Request (+16 more)

### Community 52 - "estimate.py · stages.py"
Cohesion: 0.14
Nodes (21): cached(), clean(), cpu_embed(), _free_ram_mb(), key(), _lock_taken(), mode(), model() (+13 more)

### Community 53 - "Photo Analysis"
Cohesion: 0.10
Nodes (27): AI Capability: Document Classification, AI Capability: Image Analysis, AI Capability: OCR and Extraction, Cause of Loss, Data Entity: Extraction Result, AI Guardrail: Mandatory Review for Low Confidence, Conflicts, Ambiguity and High Impact, AI Guardrail: No Invented Facts (Explicit Not Found / Needs Review States), AI Guardrail: Segmented Performance Evaluation and Drift Monitoring (+19 more)

### Community 54 - "ui.tsx · services/settlement.py"
Cohesion: 0.15
Nodes (25): _ai(), audit_csv(), _dec(), _evals(), _event_view(), _exceptions(), _files(), _hours() (+17 more)

### Community 55 - "TypeScript Config"
Cohesion: 0.14
Nodes (25): card(), enabled(), ensure(), free_for_model(), ollama_ps(), _override_on(), planned_layers(), GPU guard: keep each model wholly where it was planned on the 4 GB card… (+17 more)

### Community 56 - "Sandbox Demo Prep"
Cohesion: 0.13
Nodes (25): _ago(), _blocks(), _dead_pid(), lk(), _main_db(), fixture, The machine-wide GPU lock (app/gpu_lock.py): hold and release, stale locks, who…, A main database with a jobs table: rows of (status, started_at, finished_at),… (+17 more)

### Community 57 - "Ollama Provider"
Cohesion: 0.17
Nodes (24): correct_type(), doc_view(), _file(), get_doc(), _latest_cls(), list_docs(), original(), page_image() (+16 more)

### Community 58 - "storage.py"
Cohesion: 0.12
Nodes (21): backfill(), candidates(), pdf_of(), Document, Path, Session, Photos in files that were read before photos were looked for (plan step 3f, 19…, The PDF a file's pages were read from: the file itself, or the reading copy of… (+13 more)

### Community 59 - "ui.tsx · Layout.tsx"
Cohesion: 0.13
Nodes (19): end_batch(), Let the current batch run without waiting (Ollama places the model itself,…, The GPU queue ran dry: an override lasts for one batch only., recent_closes(), run_anyway(), Machine, GPU guard (services/gpu.py), its place in the GPU lane (jobs.py) and its API…, A fake 4 GB card, Ollama and the apps on it. `apps`: name -> (pid, MB). (+11 more)

### Community 60 - "generate_scanned_figures.py"
Cohesion: 0.15
Nodes (19): _text(), _above(), _below(), _box(), build(), build_pages(), main(), Document (+11 more)

### Community 61 - "test_build3.py"
Cohesion: 0.13
Nodes (19): build_claim(), _demo_claims(), _estimate(), _flag(), _line(), fixture, Build #3 and release: estimate flags, invoice leakage, the 122,960.00…, These claims are built from the demo's ground truth, so the made-up demo price… (+11 more)

### Community 62 - "PRD: Integrations & Roadmap"
Cohesion: 0.13
Nodes (23): test_photos_in_a_pdf_are_filed_and_read_in_context(), test_gpu_api_roles_origin_and_audit(), _answers(), _image(), _jpeg(), _no_model(), _png(), Photo check (classify.photo_check, photo-check-v1): an uploaded image with few… (+15 more)

### Community 63 - "Descriptions.tsx"
Cohesion: 0.09
Nodes (19): useDescriptions(), ATTR, Cell(), Chip, Col, COLUMN, Descriptions(), DOUBT_FIRST (+11 more)

### Community 64 - "Claim Workspace & Overview UI · claim_data.py"
Cohesion: 0.16
Nodes (23): build_pack(), build_report(), cell(), _dump(), _h(), money(), Claim, Path (+15 more)

### Community 65 - "scan_figures.py"
Cohesion: 0.13
Nodes (23): _area(), _confident_words(), find(), The figures of one page. words: the text layer (pg.get_text("words"));…, available(), caption_items(), _caption_like(), _center_in() (+15 more)

### Community 66 - "runner_probe.py"
Cohesion: 0.14
Nodes (22): gpu_proc_mb(), gpu_used_mb(), main(), med(), page_text(), Runner memory probe (19 Nov 2026, plan step 1a): does Ollama's model runner…, (dedicated, shared) GPU memory of one process, from Windows' GPU Process Memory…, The runner's prompt-cache lines in Ollama's server log written since `since`:… (+14 more)

### Community 67 - "Document Loading & OCR"
Cohesion: 0.12
Nodes (24): AC-057: Extracted Data Editable While Machine Output and Evidence Are Retained, AI Capability: Estimate/Invoice Comparison, AI Governance, AI Capability: AI Insights Assistant, AI Output Contract, AI Services (Shared Capabilities, Not an Autonomous Decision-Maker), AI Capability: Summarisation, Evidence Traceability (Source-Linked Findings) (+16 more)

### Community 68 - "Brand Logo"
Cohesion: 0.16
Nodes (22): action(), money(), to_line(), best_match(), build(), _compatible(), finding_key(), fval() (+14 more)

### Community 69 - "Evidence & Initial Review UI · segments.py"
Cohesion: 0.16
Nodes (18): PageProfile, boundaries(), _family_label(), join(), label(), _new_id(), _opens(), Part (+10 more)

### Community 70 - "Core Models, DB & Auth · api/__init__.py"
Cohesion: 0.17
Nodes (20): client(), drain(), fake_chat_json(), make_docx(), make_eml(), png(), fixture, Intake of emails (.eml), spreadsheets (.xlsx, .csv) and Word files (.docx):… (+12 more)

### Community 71 - "Sandbox Photo Upload"
Cohesion: 0.13
Nodes (22): AC-055: Create a Claim and Locate It by Claim ID, AC-058: Parallel Stage Processing With Configured Dependencies, Claim ID (Shared Claim Identifier), Assignment-Based Claim-Level Access Scopes, Claim-Level Status Model, Claim Status: Pending Approval, End-to-End Claim Workflow (Nine Steps), Success Measure: Workflow Reliability (+14 more)

### Community 72 - "api/settlement.py · stages.py"
Cohesion: 0.23
Nodes (20): accept_proposals(), AcceptIn, adjuster_review(), coverage_review(), decision_view(), DecisionIn, decisions_for(), _fields() (+12 more)

### Community 73 - "llamacpp.py"
Cohesion: 0.11
Nodes (13): Busy, hold(wait=False) found the lock taken, or the main app working through jobs., blobs(), chat_json(), LlamaServer, llama.cpp's llama-server run directly (plan step 1c, 19 Nov 2026): the A/B…, One structured call, as providers.ollama.OllamaProvider.chat_json (same answer…, The GGUF files behind an Ollama model name: {"model": path, "projector": path |… (+5 more)

### Community 74 - "test_photo_v4.py"
Cohesion: 0.14
Nodes (20): answer_for(), The model's raw answer to one question, as settle() reads it. `to_box` turns a…, analyze_photo_v4(), caption_match_of(), check_claims(), photo-v4: the verdict on each claim (photo_claims.Claim) about one photo. Three…, photo-v3's caption chip from the caption's claims, so the viewer and the review…, photo-v4 in photo-v3's shape (observations with boxes, the caption chip,… (+12 more)

### Community 75 - "Adjuster & Coverage Screens"
Cohesion: 0.14
Nodes (20): _auto_running(), autoclose_match(), autoclose_names(), base(), close_app(), _env_list(), holders(), _names() (+12 more)

### Community 76 - "sandbox_photos.py"
Cohesion: 0.20
Nodes (18): attach_captions(), _band_runs(), _bottom(), Figure, _line_ids(), Figures on PDF pages: the pictures a page carries, and what each one is. A…, The words of a row that the seed words belong to: the seed, grown left and…, Each row of the band that has words over the figure's width: (its run of words,… (+10 more)

### Community 77 - "reports.py · word.py"
Cohesion: 0.21
Nodes (19): apply(), _groups(), _is_pdf(), _page_words(), ndarray, Page, A second OCR look at unsure numbers (ocr-reread-v1, A4, 14 Nov 2026). Ingest…, The same token, read better: as many digit groups (one more or fewer when a… (+11 more)

### Community 78 - "Evidence & Initial Review UI"
Cohesion: 0.17
Nodes (18): body(), client(), drain(), fake_chat_json(), packet_pdf(), page(), _pp(), fixture (+10 more)

### Community 79 - "Photo Analysis · money.py"
Cohesion: 0.10
Nodes (19): compilerOptions, isolatedModules, jsx, lib, module, moduleResolution, noEmit, resolveJsonModule (+11 more)

### Community 80 - "reports.py · Writer"
Cohesion: 0.14
Nodes (20): Actual Cash Value (ACV), Claim Exposure (Current Exposure), Decimal Arithmetic for Financial Values (No Binary Floating-Point), Open Decision: Geography, Currency, Language and Date Conventions, Open Decision: Settlement Methodology and Calculation Order, Depreciation (Recoverable and Non-Recoverable), Deterministic Calculation Service for Money Arithmetic, Financial Adjustments (+12 more)

### Community 81 - "api/evidence.py"
Cohesion: 0.20
Nodes (18): check_all(), check_photo(), claim_view(), damage_descriptions(), _name(), photo_evidence(), AIOutput, Document (+10 more)

### Community 82 - "Stage Views & Decisions API · BaseModel"
Cohesion: 0.16
Nodes (14): _addr(), Attachment, _content(), html_to_text(), _leaves(), parse(), Parsed, Outlook / RFC 822 emails (.eml): headers, body text, attachments, and a reading… (+6 more)

### Community 83 - "Evidence & Initial Review UI · User"
Cohesion: 0.17
Nodes (17): _arg(), load(), main(), Connection, Path, Compare a claim processed by the main app (old pipeline) with its replay in…, _ro(), _secs() (+9 more)

### Community 84 - "Adjuster & Coverage Rules · AIOutput · Line"
Cohesion: 0.20
Nodes (15): Api, _arg(), counts(), main(), _norm(), _password(), Connection, Path (+7 more)

### Community 85 - "pipeline.py · long.py"
Cohesion: 0.25
Nodes (17): collect(), family(), fit_stage(), fixtures(), load_doc(), load_records(), main(), _peers() (+9 more)

### Community 86 - "models.py · schemas.py"
Cohesion: 0.24
Nodes (8): clean(), font(), Reading copies: emails, sheets and Word files rendered to a plain PDF with a…, Running text, wrapped at word boundaries to the measured page width., (font file, or None for base-14 Helvetica; the Font used to measure text)., Lines onto pages, with a running header and a page footer., Characters of `text` that fit in `room` points, cut at a column bar or a space…, Writer

### Community 87 - "test_descriptions.py"
Cohesion: 0.14
Nodes (16): damage_words(), What a statement's damage word says, for people: the first reading of its word…, claim(), _inventory(), _line_row(), _ms(), fixture, Damage descriptions compared across documents (services/descriptions.py,… (+8 more)

### Community 88 - "BaseModel"
Cohesion: 0.18
Nodes (17): doc_ids(), _family(), _fnol_title(), image_cover(), _markers(), _norm_head(), profile(), profile_page() (+9 more)

### Community 89 - "test_segment.py · Evidence.tsx"
Cohesion: 0.18
Nodes (16): boxStyle(), cellLabel(), Ctx, docOf(), EvidenceDrawer(), EvidenceProvider(), EvidenceReq, SourceButton() (+8 more)

### Community 90 - "api.ts"
Cohesion: 0.17
Nodes (16): BUSY_STATES, CHIP, chipOf(), clock(), DOT, GpuChip(), GpuPanel(), HolderRow() (+8 more)

### Community 91 - "Deterministic Table Parsing · _Resp"
Cohesion: 0.18
Nodes (13): candidates(), opens_with_title(), FNOL detection (fnol-v1): scores a document's first pages, or an email's own…, (the line can be a title, its text without an email subject prefix). Short…, Score the given pages together (a document's first pages, an email's body, or a…, A first-notice title on a title-like line among the page's first OPEN_LINES…, A document's first pages; an email's whole body (its reading copy holds only…, Where in one document a first notice may sit: (first page, last page, score),… (+5 more)

### Community 92 - "Approval"
Cohesion: 0.24
Nodes (12): estimate_totals(), _estimate_v1_lines(), _estimate_v2_lines(), _inv(), InvLine, invoice_total(), leakage(), Line (+4 more)

### Community 93 - "Logo.tsx"
Cohesion: 0.15
Nodes (13): client(), _drain(), _found(), _jpeg(), made(), fixture, Photos printed inside PDFs (vision/figures.py, fig-v1): found with their kind…, Qwen3-VL repeated one limitation until the output cap, so the summary after it… (+5 more)

### Community 94 - "Seed Data & API Tests · User"
Cohesion: 0.20
Nodes (13): _automation_words(), blocks(), _end(), has_macros(), _pdf_ok(), plain_pdf(), Path, Word files (.docx): the reading copy is made by Microsoft Word when it is… (+5 more)

### Community 95 - "test_evidence.py"
Cohesion: 0.21
Nodes (14): latest(), claim(), fake_model(), _page(), _photo(), _png(), fixture, Photos as evidence (services/evidence.py): photo references in the file's text,… (+6 more)

### Community 96 - "Seed Data & API Tests"
Cohesion: 0.19
Nodes (15): _background(), build(), _invoice_scan(), _logo(), main(), _photo(), Page, Path (+7 more)

### Community 97 - "Settlement Screen"
Cohesion: 0.16
Nodes (12): client(), _jpeg(), login(), fixture, Contract tests for the endpoints the React screens read: response shapes match…, Regression: numpy booleans in the photo quality check made every photo ingest…, Real qwen3.5:4b output on the flooded storage-room photo: four damage types on…, test_claim_number_equal_to_policy_number_is_flagged() (+4 more)

### Community 98 - "api/settlement.py · coverage.py"
Cohesion: 0.22
Nodes (13): First sentence, cut at a word boundary., short(), build(), category_of(), cause_profile(), clause_groups(), clause_type(), money() (+5 more)

### Community 99 - "Image Authenticity Checks · fixture"
Cohesion: 0.20
Nodes (13): analyse(), detect(), main(), Path, Figure eval: photos printed inside PDFs (seed/generate_figures.py) found,…, Rules only: the scores and the (truth, found) pairs., One photo call per matched photo, with the context the pipeline would send…, crop() (+5 more)

### Community 100 - "User · User"
Cohesion: 0.29
Nodes (13): create_children(), duplicate_of(), _jac(), _ocr_in(), page_sets(), Document, Session, Child documents over page ranges of a long file (segment-v1): creating them,… (+5 more)

### Community 101 - "patch"
Cohesion: 0.22
Nodes (13): arith_ok(), _d(), grounded_rows(), parse(), parse_cells(), Deterministic table rows from a document's own text lines (estimate and invoice…, One table row, or None. Layout: code | description | qty | unit | price | total…, A wrapped cell sits directly under the line above (within ~1.3 line heights),… (+5 more)

### Community 102 - "tasks/__init__.py"
Cohesion: 0.18
Nodes (7): _doc(), _field(), Build #2: FNOL vs adjuster comparison, coverage proposals and reviewer…, One photo can carry several review signals, so each finding's title names its…, _row(), test_adjuster_and_coverage_screens_and_decisions(), test_every_photo_review_signal_has_its_own_title()

### Community 103 - "eval/__init__.py"
Cohesion: 0.23
Nodes (13): Append-Only Audit Trail, Role-Based Access Control (RBAC), Report: Audit/Export, SET-03: Decision Capture, WRK-06: Activity Timeline, Risk: Sensitive Claim Data Exposure, Auditor / Read-only Reviewer, Claims Handler (+5 more)

### Community 104 - "app/__init__.py"
Cohesion: 0.30
Nodes (11): approvals_for(), derive_claim_status(), doc_counts(), ensure_stages(), next_action(), Approval, Claim, Document (+3 more)

### Community 105 - "User · User · Property Claim Review & Settlement PRD v1.0"
Cohesion: 0.23
Nodes (12): Bluepond.ai, Internally Consistent End-to-End Sample Claim Before UAT, David Carter (Sample Adjuster), Property Claim Review & Settlement PRD v1.0, Prototype Issue: Estimate Line Items Do Not Sum to the Displayed RCV, Prototype Issue: Leakage Category Exclusivity and Amount Basis, Prototype Issue: Sample UI Dates Must Not Be Used as Real Dates, Nine-Screen Reference UI Board (Figure A1) (+4 more)

### Community 106 - "eval/photo_claims.py"
Cohesion: 0.31
Nodes (10): claims_of(), _damage_true(), label(), main(), Photo-claim eval (photo-v4): does the photo check confirm what the text truly…, True or false for the photo's truth; None when the truth says nothing about it…, A photo's claims from all its texts, each once: (claim, label, index of the…, run() (+2 more)

### Community 107 - "eval/descriptions.py"
Cohesion: 0.31
Nodes (9): found_differences(), _lines(), main(), _matches(), mentions_of(), Cross-document description eval (plan step 3d): one claim file written out as…, What services/descriptions.collect reads from the database, read from the…, As descriptions.build shows them: each difference once, on its area's card or… (+1 more)

### Community 108 - "_join()"
Cohesion: 0.22
Nodes (10): _aligned(), _join(), placements(), Box, Tiles of one picture (strips a scanner or PDF writer cut it into) and stacked…, Top to bottom by rows (boxes that overlap vertically by half share a row), left…, The page's picture boxes (0-1), joined, without logos and icons, in reading…, _reading_order() (+2 more)

### Community 109 - "User · User · imagecheck.py"
Cohesion: 0.27
Nodes (7): _gps(), hamming(), _km(), metadata(), date, Photo metadata and quality signals (no model). Authenticity signals are review…, signals()

### Community 110 - "test_scan_figures.py"
Cohesion: 0.36
Nodes (9): _items(), _lines(), _photo(), Photos printed on scanned sheets (vision/scan_figures.py, scan-v1): the pixel…, test_a_grid_takes_the_row_below_and_body_text_beside_a_photo_is_no_caption(), test_a_sheet_photo_is_filed_with_how_it_was_found(), test_picture_share_counts_pictures_not_paper_or_text(), test_the_photo_sheet_captions_come_from_the_block_right_of_each_photo() (+1 more)

### Community 111 - "scans.py"
Cohesion: 0.36
Nodes (8): main(), _match(), _norm(), Path, Scan-figure eval: photos printed on scanned sheets…, run(), similarity(), test_photos_on_scanned_sheets_are_found_and_captioned()

### Community 112 - "Claim Report & Pack"
Cohesion: 0.36
Nodes (7): Verdict, _Db, _lane(), test_a_failing_guard_never_fails_the_job(), test_a_gpu_job_waits_with_its_reason_then_runs_with_a_fresh_start(), test_a_stopping_server_leaves_the_waiting_job_for_the_next_start(), test_jobs_without_a_model_or_with_the_guard_off_go_straight_on()

### Community 113 - "tests/__init__.py"
Cohesion: 0.39
Nodes (8): active_jobs(), copy(), main(), Keep a copy of the processed demo database and put it back after a rehearsal.…, SQLite online backup: a consistent copy that includes pages still in the WAL…, server_up(), summary(), Path

### Community 114 - "Vision Tasks & CLI · Claim"
Cohesion: 0.39
Nodes (8): call(), caps(), main(), placement(), _probe(), How much of each model fits on the 4 GB card, and how fast it runs there (Phase…, smi(), unload_all()

### Community 115 - "models.py · sections()"
Cohesion: 0.32
Nodes (8): colhdr(), heading(), A table's column header: three or more different column words on one printed…, A short all-capitals heading row between line items ("C | FLOORING",…, Section number per row, from the printed page lines between consecutive rows: a…, sections(), _shape(), test_heading_and_header_shapes()

### Community 116 - "rules/evidence.py"
Cohesion: 0.43
Nodes (7): cross_doc(), _photo_name(), Document, Session, Evidence rules (plan step 3, 19 Nov 2026): review signals from the photo checks…, run(), text_photo()

### Community 117 - "Adjuster & Coverage Screens · manual_close()"
Cohesion: 0.33
Nodes (7): _audit(), cached_holders(), _make_room(), manual_close(), _note_close(), Close listed apps, biggest first, until `target` MB are free. Only when closing…, An administrator's click on Close for one listed app (api/system.py checks the…

### Community 118 - "Settlement Screen · vision/calibrate.py"
Cohesion: 0.48
Nodes (6): calibrate(), image(), interpret(), iou(), main(), Bounding-box convention calibration. Draws shapes at known positions, asks the…

### Community 119 - "Claim"
Cohesion: 0.33
Nodes (4): Claim, _opposite_needed(), _q(), One thing the text asserts about the photo. `asserted` is a code value: a…

### Community 120 - "get"
Cohesion: 0.47
Nodes (5): main(), _opt(), The machine-wide GPU lock from the command line (the lock itself is…, The program to start. On Windows a relative path like .venv/Scripts/python…, _resolve()

### Community 121 - "App Package"
Cohesion: 0.50
Nodes (5): _amount(), by_status(), Decimal, Finding, AC-046: potential (open), evidence requested, confirmed and dismissed amounts…

### Community 122 - "Vision Tasks & CLI · Parsed"
Cohesion: 0.50
Nodes (5): need_mb(), need_steps(), (MB for the planned placement, MB for the lowest forced step), margins…, VRAM the model's planned placement needs (GPU_LAYERS first step plus the…, test_need_steps()

### Community 123 - "Claim Report & Pack · parse_counters()"
Cohesion: 0.40
Nodes (5): parse_counters(), process_vram(), `pid_N_luid_X_phys_0=bytes` lines -> {pid: MB} on one adapter. A laptop lists…, {pid: MB of dedicated GPU memory}, or None when the counters could not be read., test_counters_are_read_on_the_nvidia_adapter()

### Community 124 - "fetch_layout_model.py"
Cohesion: 0.50
Nodes (4): main(), Path, Fetch the layout model that finds photos on scanned sheets…, sha256()

### Community 125 - "Response"
Cohesion: 0.60
Nodes (4): degrade(), main(), Path, Degraded scans of the synthetic documents, for calibrating the field confidence…

### Community 126 - "Image Authenticity Checks · skipif"
Cohesion: 0.67
Nodes (4): main_alive(), main_health(), (alive, health): whether the main claims app answers on :8000, and its…, test_only_the_claims_app_on_8000_counts_as_the_main_app()

### Community 127 - "vercel.json"
Cohesion: 0.50
Nodes (3): git, deploymentEnabled, $schema

### Community 128 - "ui.tsx · services/settlement.py · current_user()"
Cohesion: 0.67
Nodes (3): current_user(), Request, Session

### Community 130 - "Request"
Cohesion: 0.67
Nodes (3): fresh_guard(), fixture, Guard on, a clean state, the test ladder, and nothing slow or real underneath.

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
- **189 isolated node(s):** `Sec`, `Decision`, `PayStatus`, `TabKey`, `Item` (+184 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **49 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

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
- **Why does `DocContent` connect `DocContent` to `app/gpu_lock.py`, `Adjuster & Coverage Rules`, `Coverage.tsx · Coverage.tsx`, `Claim Workspace & Overview UI`, `document.py`, `Property Claim Review & Settlement Application`, `config.py`, `classify.py`, `Stage Views & Decisions API`, `estimate.py`, `Vision Tasks & CLI`, `PRD: Integrations & Roadmap`, `Evidence & Initial Review UI · segments.py`, `reports.py · word.py`, `Evidence & Initial Review UI`, `pipeline.py · long.py`, `BaseModel`, `Deterministic Table Parsing · _Resp`, `patch`?**
  _High betweenness centrality (0.037) - this node is a cross-community bridge._
- **Why does `Page` connect `Vision Tasks & CLI` to `app/gpu_lock.py`, `DocContent`, `Adjuster & Coverage Rules`, `estimate.py`, `Coverage.tsx · Coverage.tsx`, `reports.py · word.py`, `test_scan_figures.py`, `Evidence & Initial Review UI`, `Claim Workspace & Overview UI`, `document.py`, `config.py`, `BaseModel`, `generate_scanned_figures.py`, `PRD: Integrations & Roadmap`, `test_evidence.py`?**
  _High betweenness centrality (0.017) - this node is a cross-community bridge._
- **Why does `Document` connect `Document` to `runner_probe.py`, `Core Models, DB & Auth · api/__init__.py`, `api/settlement.py · adjuster.py`, `config.py · review.py`, `Dashboard.tsx`, `Evidence & Initial Review UI`, `Stage Views & Decisions API`, `models.py · models.py`, `api/settlement.py`, `Logo.tsx`, `PRD: Integrations & Roadmap`?**
  _High betweenness centrality (0.015) - this node is a cross-community bridge._