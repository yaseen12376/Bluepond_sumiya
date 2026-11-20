# Graph Report - evidence-c  (2026-11-21)

## Corpus Check
- 198 files · ~275,895 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 3758 nodes · 9422 edges · 199 communities (148 shown, 51 thin omitted)
- Extraction: 93% EXTRACTED · 7% INFERRED · 0% AMBIGUOUS · INFERRED: 649 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Review Actions & Documents UI
- Claim Workspace & Overview UI
- PRD: Settlement, Approval & Closure
- Document
- Descriptions.tsx
- ui.tsx
- services/descriptions.py
- ollama.py
- test_segment.py
- Financials.tsx
- generate_scanned_figures.py · generate_figures.py
- ClaimLayout.tsx
- Claims API & Stage Sign-off
- services/evidence.py
- Extraction Grounding Checks
- api/settlement.py
- ClaimLayout.tsx · ClaimLayout.tsx
- Frontend Dependencies
- Coverage.tsx · Coverage.tsx
- settle()
- row_mentions()
- backfill.py
- Deterministic Table Parsing
- app/gpu_lock.py
- Adjuster & Coverage Rules
- Seed Data & API Tests · test_api_contract.py
- Reports.tsx
- photo.py
- api/settlement.py · review.py
- Photo Analysis
- api.ts
- vision/photo_claims.py
- services/descriptions.py · photo.py
- Settlement Screen
- estimate.py
- estimate.py · stages.py
- Dashboard.tsx
- Stage Views & Decisions API
- generate_scanned_figures.py
- Property Claim Review & Settlement Application
- Adjuster & Coverage Screens
- api/evidence.py
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)
- test_segment.py · estimate.py
- ui.tsx · Reports.tsx
- Estimate & Financials Screens
- test_photo_v4.py
- Image Authenticity Checks
- PRD: Security, RBAC & Audit
- PRD: Integrations & Roadmap
- now()
- Adjuster & Coverage Rules · AIOutput
- test_fnol.py
- models.py
- question_text()
- sentence_mentions()
- main.py
- pipeline.py
- ui.tsx · test_gpu_lock.py
- models.py · models.py
- scan_figures.py
- Brand Logo
- test_descriptions.py
- Documents API · storage.py
- Documents API
- intake.py · intake.py
- Documents API · documents.py
- reports.py
- ui.tsx · ClaimsList.tsx
- End-to-End Claim Workflow (Nine Steps)
- PRD: Monetary Calculations
- Vision Tasks & CLI
- intake.py
- gpu.py
- intake.py · register()
- Evidence & Initial Review UI
- Dashboard.tsx · _Row
- Core Models, DB & Auth · test_segment.py
- Reports.tsx · facts.py
- ui.tsx · Dashboard.tsx · autoclose_match()
- vision/figures.py
- Core Models, DB & Auth · jobs.py
- Settlement API & Approvals · get
- Settlement API & Approvals
- ui.tsx · hold()
- PRD: Intake & Non-Functional · config.py
- api/settlement.py · field_signals()
- Coverage.tsx · Page
- Sandbox Photo Upload
- eval/photo_claims.py
- scans.py
- Coverage.tsx
- ui.tsx · Reports.tsx · initial.py
- pipeline.py · long.py
- Dashboard.tsx · header_model()
- main.py · claim_data.py
- Claim Intake UI
- Adjuster & Coverage Rules · AIOutput · Line
- eval/descriptions.py
- app/gpu_lock.py · config.py
- Estimate & Financials Screens · labels.py
- vision/figures.py · reread.py
- rules/evidence.py
- models.py · models.py · test_evidence.py
- Documents API · register()
- PRD: Intake & Non-Functional · demo_snapshot.py
- Dashboard.tsx · _read_pages()
- intake.py · storage.py
- Ollama Provider
- main.py · test_insights.py
- ui.tsx · main()
- sandbox_photos.py
- Approval
- Coverage.tsx · Coverage.tsx · _Db
- Seed Data & API Tests
- Seed Data & API Tests · User
- Photo Analysis · test_build3.py
- test_segment.py · estimate.py · test_photo_check.py
- patch
- ui.tsx · replay_claim.py
- examples_from_records()
- Settlement Screen · schemas.py
- Deterministic Table Parsing · sections()
- test_descriptions.py · _main_db()
- intake.py · models_of()
- api/settlement.py · BaseModel
- Financials.tsx · by_status()
- api/settlement.py · get
- models.py · clip()
- batch_decide_gpu.sh
- batch_decide_long_gpu.sh
- eval/__init__.py
- Ollama Provider · main()
- PRD: Integrations & Roadmap · main_health()
- post
- Dashboard.tsx · ok()
- Ollama Provider · Busy
- Review Actions & Documents UI · User
- ui.tsx · RuntimeError
- Photo Analysis · _demo_claims()
- ui.tsx · replay_claim.py · fresh_guard()
- User · User · app/__init__.py
- User · User · User · User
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
- Extraction Grounding Checks · AIOutput
- Extraction Grounding Checks · Job
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker) · Image
- Core Models, DB & Auth · Job
- Page
- Sandbox Demo Prep
- Request
- User · User · User
- Claim
- Claim · Claim
- Deterministic Table Parsing · Finding
- Claim · Claim · Claim
- date
- SimpleNamespace
- User
- date · date
- test_photo_v4.py · Box
- test_photo_v4.py · Image
- Path · Path
- parametrize
- Claim · Claim · Claim
- Connection
- Correction
- ui.tsx · hold() · fixture
- JobLease
- Line
- User · User

## God Nodes (most connected - your core abstractions)
1. `DocContent` - 101 edges
2. `cx()` - 94 edges
3. `Document` - 63 edges
4. `Claim` - 60 edges
5. `Page` - 59 edges
6. `User` - 56 edges
7. `Line` - 44 edges
8. `AIOutput` - 43 edges
9. `ts` - 41 edges
10. `money()` - 41 edges

## Surprising Connections (you probably didn't know these)
- `first_page()` --uses--> `Document`  [INFERRED]
  backend/app/services/docs.py → backend/app/models.py
- `_Row` --uses--> `Line`  [INFERRED]
  backend/app/vision/rows.py → backend/app/vision/document.py
- `Context` --uses--> `DocContent`  [INFERRED]
  backend/app/vision/confidence.py → backend/app/vision/document.py
- `candidates()` --uses--> `Approval`  [INFERRED]
  backend/app/services/settlement.py → backend/app/models.py
- `activity()` --uses--> `AuditEvent`  [INFERRED]
  backend/app/api/claims.py → backend/app/models.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Decision Architecture: AI Proposes, Rules Validate, People Decide** — prd_principle_ai_proposes_rules_validate_people_decide, prd_ai_services, prd_business_rule_catalogue, prd_hitl_review [EXTRACTED 1.00]
- **Nine-Screen End-to-End Claim Workflow (Dashboard Through Settlement and Closure)** — prd_screen_claims_dashboard, prd_screen_claim_intake, prd_screen_claim_workspace, prd_screen_initial_claim_review, prd_screen_policy_coverage_review, prd_screen_adjuster_findings_review, prd_screen_estimate_analysis, prd_screen_invoices_financial_validation, prd_screen_settlement_approval_closure [EXTRACTED 1.00]
- **Settlement Calculation Components (RCV/ACV, Depreciation, Deductible, Prior Payments, Adjustments to Net Settlement)** — prd_rcv, prd_depreciation, prd_acv, prd_deductible, prd_prior_payments, prd_financial_adjustments, prd_net_settlement_consideration, prd_entity_settlement_recommendation [EXTRACTED 1.00]

## Communities (199 total, 51 thin omitted)

### Community 0 - "Review Actions & Documents UI"
Cohesion: 0.04
Nodes (75): api, Adjuster, ClaimLayout, ClaimsList, Coverage, Dashboard, Descriptions, Documents (+67 more)

### Community 1 - "Claim Workspace & Overview UI"
Cohesion: 0.05
Nodes (77): draw_boxes(), main(), Path, Vision CLI for fast prompt/model iteration. python -m app.vision.cli <file>…, _budget(), Call, _chars(), _chunks() (+69 more)

### Community 2 - "PRD: Settlement, Approval & Closure"
Cohesion: 0.03
Nodes (77): Amt(), CategoryBreakdown(), FLAG, FlagChip(), ReadMethod(), Signed(), Tone, Changes() (+69 more)

### Community 3 - "Document"
Cohesion: 0.06
Nodes (65): Document, A page range of its parent's file: no bytes or pages of its own., _calibrated(), corrections_for(), doc_fields(), docs_of(), fields(), output_view() (+57 more)

### Community 4 - "Descriptions.tsx"
Cohesion: 0.04
Nodes (62): boxStyle(), cellLabel(), Ctx, docOf(), EvidenceDrawer(), EvidenceProvider(), EvidenceReq, SourceButton() (+54 more)

### Community 5 - "ui.tsx"
Cohesion: 0.05
Nodes (66): date(), dateTime(), money(), todayIso(), usePhotos(), CauseTerm(), Proposal(), Financials() (+58 more)

### Community 6 - "services/descriptions.py"
Cohesion: 0.07
Nodes (63): action_of(), area_key(), area_of_location(), areas_in(), build(), _claims_by_damage(), collect(), _comparable() (+55 more)

### Community 7 - "ollama.py"
Cohesion: 0.05
Nodes (45): calibrate(), image(), interpret(), iou(), main(), Bounding-box convention calibration. Draws shapes at known positions, asks the…, call_stats(), _get() (+37 more)

### Community 8 - "test_segment.py"
Cohesion: 0.11
Nodes (57): activity(), audit_view(), c_locked(), claim_eta(), claim_jobs(), ClaimIn, ClaimPatch, complete_stage() (+49 more)

### Community 9 - "Financials.tsx"
Cohesion: 0.10
Nodes (55): Approval, AuditEvent, approval_view(), ApprovalIn, calc_view(), calculate(), close_claim(), CloseIn (+47 more)

### Community 10 - "generate_scanned_figures.py · generate_figures.py"
Cohesion: 0.07
Nodes (52): Page, children(), file_doc(), first_page(), ordered(), page_of(), pages_of(), pdf_path() (+44 more)

### Community 11 - "ClaimLayout.tsx"
Cohesion: 0.06
Nodes (42): ApiError, InitialReview, Photos, ValidationList(), isDone(), STAGE_PERM, StageBar(), useCanStage() (+34 more)

### Community 12 - "Claims API & Stage Sign-off"
Cohesion: 0.05
Nodes (47): DecisionControl(), DecisionOption, OUTCOME, OutcomeIcon(), outcomeTone(), StageTitle(), TONE_ON, VarianceGauge() (+39 more)

### Community 13 - "services/evidence.py"
Cohesion: 0.10
Nodes (46): adjuster(), build(), estimate(), fnol(), fnol_fixtures(), fx_adjuster_status(), fx_carrier_report(), fx_email() (+38 more)

### Community 14 - "Extraction Grounding Checks"
Cohesion: 0.08
Nodes (45): AIOutput, _claim_refs(), _crop_hash(), evidence_job(), _expand(), _family(), Group, _holder() (+37 more)

### Community 15 - "api/settlement.py"
Cohesion: 0.08
Nodes (48): annotate(), assess(), auc(), calibrate(), ece(), Example, examples_from_corrections(), explain() (+40 more)

### Community 16 - "ClaimLayout.tsx · ClaimLayout.tsx"
Cohesion: 0.07
Nodes (40): Overview, useHealth(), etaText(), foldRulePasses(), isActive(), JOB_LABEL, JobsBanner(), JobsList() (+32 more)

### Community 17 - "Frontend Dependencies"
Cohesion: 0.08
Nodes (46): estimate_view(), applicable(), coverage(), data(), _demo_for(), demo_list_for(), item_for(), line_unit() (+38 more)

### Community 18 - "Coverage.tsx · Coverage.tsx"
Cohesion: 0.08
Nodes (48): is_active(), Takes part in the claim: not a duplicate, failed or retired document, and not a…, amount_label(), bottom_line(), bottom_line_job(), build(), _cached(), check() (+40 more)

### Community 19 - "settle()"
Cohesion: 0.12
Nodes (47): handler(), priority_for(), classify_job(), _cls_output(), _confidence(), content_for(), crosscheck_job(), enqueue_classify() (+39 more)

### Community 20 - "row_mentions()"
Cohesion: 0.08
Nodes (31): Claim, Job, _alive(), eta(), _pages(), pick(), Session, rates() (+23 more)

### Community 21 - "backfill.py"
Cohesion: 0.07
Nodes (46): AI Capability: Document Classification, AI Capability: Estimate/Invoice Comparison, AI Governance, AI Capability: Image Analysis, AI Capability: AI Insights Assistant, AI Capability: OCR and Extraction, AI Output Contract, AI Services (Shared Capabilities, Not an Autonomous Decision-Maker) (+38 more)

### Community 22 - "Deterministic Table Parsing"
Cohesion: 0.09
Nodes (44): version_view(), acv_share(), build(), _cites(), component(), delta(), flags(), hrefs() (+36 more)

### Community 23 - "app/gpu_lock.py"
Cohesion: 0.08
Nodes (36): _add_missing_columns(), Base, init_db(), _json_default(), new_id(), now(), _pragma(), Last line of defence for JSON columns: numpy values from OpenCV checks,… (+28 more)

### Community 24 - "Adjuster & Coverage Rules"
Cohesion: 0.10
Nodes (44): counterfactuals(), _date(), _digit_variants(), format_ok(), _money(), Decimal, The OCR words (text, score) on the evidence lines that make up the value: words…, Wrong answers a reader could have given for this field, as extracted fields… (+36 more)

### Community 25 - "Seed Data & API Tests · test_api_contract.py"
Cohesion: 0.09
Nodes (40): _aligned(), _area(), attach_captions(), _band_runs(), _bottom(), _confident_words(), crop(), Figure (+32 more)

### Community 26 - "Reports.tsx"
Cohesion: 0.05
Nodes (41): @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, dependencies, @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, lucide-react (+33 more)

### Community 27 - "photo.py"
Cohesion: 0.08
Nodes (35): compactUsd, copyText(), EmailCard(), INACTIVE, KindIcon(), PARTS, short(), SovCard() (+27 more)

### Community 28 - "api/settlement.py · review.py"
Cohesion: 0.11
Nodes (37): _ai(), audit_csv(), _dec(), _evals(), _event_view(), _exceptions(), _files(), _hours() (+29 more)

### Community 29 - "Photo Analysis"
Cohesion: 0.09
Nodes (35): grouping(), parts(), ({row: group}, "room" | "section" | None). Rows without one are compared with…, The building parts a line names, one form each ("walls" and "wall", "shelving"…, finding_id(), Stable id of the finding a rule raises for (claim, code, key); screens use it…, _demo_claims(), _dups() (+27 more)

### Community 30 - "api.ts"
Cohesion: 0.08
Nodes (39): AC-057: Extracted Data Editable While Machine Output and Evidence Are Retained, API Design Principles, Asynchronous Jobs and Webhooks, Correlation IDs and Trace Context, Open Decision: Intake Channels in Release 1, Desktop-First Responsive Enterprise Web Application, Data Entity: Audit Event, Data Entity: Document (+31 more)

### Community 31 - "vision/photo_claims.py"
Cohesion: 0.10
Nodes (31): Claim, claims_from_text(), _component(), _conditions(), _dist(), extent_bin(), _nearest(), _opposite_disagrees() (+23 more)

### Community 32 - "services/descriptions.py · photo.py"
Cohesion: 0.09
Nodes (36): answer_for(), question_key(), The model's raw answer to one question, as settle() reads it. `to_box` turns a…, photo_verify_schema(), One answer per question q1..qn, shaped by the question's kind…, analyze_photo(), _ask_round(), box_format() (+28 more)

### Community 33 - "Settlement Screen"
Cohesion: 0.11
Nodes (32): Money, Decimal stored as exact text (SQLite has no decimal type). Never float., fmt(), Decimal, q(), RS-DEMO-1 money rule: Decimal only, two places, rounded half up. The rounding…, Display text for notes and reports, e.g. $172,052.00 or -$1,500.00. Never…, usd() (+24 more)

### Community 34 - "estimate.py"
Cohesion: 0.10
Nodes (35): AC-056: Documents Uploaded, Validated, Classified and Linked to the Correct Claim, AC-059: Coverage, Estimate, Invoice and Financial Findings Are Evidence-Linked and Reviewable, AC-060: Financial Amounts Reproducible From Stored Inputs and Rule Versions, AC-061: Exceptions Can Be Assigned, Dispositioned, Waived and Audited, AC-062: Settlement Approval Follows Authority and Segregation-of-Duties Controls, AC-064: Final Claim Pack Holds Documents, Calculations, Exceptions, Approvals and Payment History, Configurable Approval Authority Limits and Delegation, Authorised Override or Waiver With Recorded Reason (+27 more)

### Community 35 - "estimate.py · stages.py"
Cohesion: 0.12
Nodes (32): _figure_ocr(), _figures(), group_rows(), _image_ocr(), keep_words(), Line, load(), load_image() (+24 more)

### Community 36 - "Dashboard.tsx"
Cohesion: 0.12
Nodes (31): _pdf_cells(), Exact cell x-ranges of a text-layer page from the PDF itself (PyMuPDF words),…, aligned_lines(), _cells(), _clusters(), header_line(), _layout(), Model (+23 more)

### Community 37 - "Stage Views & Decisions API"
Cohesion: 0.09
Nodes (31): COMPARE_LABEL, CompareTable(), DISP_LABEL, DispMode, FieldTable(), FindingActions(), FindingList(), isOpenFinding() (+23 more)

### Community 38 - "generate_scanned_figures.py"
Cohesion: 0.12
Nodes (27): BarList(), CountUp(), Donut(), join(), played, prefersReducedMotion(), Ring(), Skeleton() (+19 more)

### Community 39 - "Property Claim Review & Settlement Application"
Cohesion: 0.09
Nodes (31): AC-063: Payment and Closure Statuses Based on Confirmed Evidence, Claim Status: Payment Processing, Claim Status: Settled, Open Decision: Required Document Formats, Open Decision: Payment Initiation vs External Payment Recording, Open Decision: Approved Pricing Source and Regions, Open Decision: Retention and Compliance Obligations, Open Decision: Service Levels (SLAs) (+23 more)

### Community 40 - "Adjuster & Coverage Screens"
Cohesion: 0.12
Nodes (31): AI Capability: Policy Clause Retrieval, Claim Data Model and Traceability, Date of Loss, Policy Deductible, Data Entity: Adjuster Report, Data Entity: Claim (Canonical Claim Record), Data Entity: Coverage Assessment, Data Entity: Damage Item (+23 more)

### Community 41 - "api/evidence.py"
Cohesion: 0.13
Nodes (28): demo_users(), Login, logout(), me(), Session, User, Usernames and roles for the demo login picker (never passwords)., accept_proposals() (+20 more)

### Community 42 - "Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)"
Cohesion: 0.14
Nodes (27): amount(), _cell(), _cents(), _column(), detect_sov(), find_sov(), _is_sov(), _map() (+19 more)

### Community 43 - "test_segment.py · estimate.py"
Cohesion: 0.12
Nodes (26): _plan_split(), Find the documents inside a long file (model calls run here, outside any open…, DocContent, classify(), family_counts(), fnol_prior(), keyword_prior(), needs_image() (+18 more)

### Community 44 - "ui.tsx · Reports.tsx"
Cohesion: 0.17
Nodes (28): confirm_fnol(), dismiss_fnol(), _fnol_target(), FnolChoice, initial_review(), insights(), insights_summary(), _label() (+20 more)

### Community 45 - "Estimate & Financials Screens"
Cohesion: 0.11
Nodes (27): _after_label(), _amounts(), _candidates(), Cell, _dates(), _estimate(), extract_value(), is_table_header() (+19 more)

### Community 46 - "test_photo_v4.py"
Cohesion: 0.10
Nodes (26): available(), caption_items(), _center_in(), detect(), _layout(), photos_in(), picture_share(), Photos printed on scanned sheets (plan step 3a, scan-v1, 19 Nov 2026). fig-v1… (+18 more)

### Community 47 - "Image Authenticity Checks"
Cohesion: 0.10
Nodes (25): Intake, ACCEPT, BY_EXT, BY_TYPE, Dropzone(), extOf(), OLD_OFFICE, take() (+17 more)

### Community 48 - "PRD: Security, RBAC & Audit"
Cohesion: 0.14
Nodes (24): _layers(), GPU_LAYERS="qwen3.5:4b=33:3900/32:2800,qwen3:4b-instruct-2507-q4_K_M=37:3250"…, doc(), _estimate(), _fake_cls(), _filler(), _lm(), page() (+16 more)

### Community 49 - "PRD: Integrations & Roadmap"
Cohesion: 0.13
Nodes (26): alive(), enabled(), lock_path(), main_busy(), _main_queue(), _mine(), norm(), _paused() (+18 more)

### Community 50 - "now()"
Cohesion: 0.15
Nodes (21): Embedding, A text's vector for matching by meaning (services/rules/semantic.py), one per…, cached(), clean(), cpu_embed(), _free_ram_mb(), key(), mode() (+13 more)

### Community 51 - "Adjuster & Coverage Rules · AIOutput"
Cohesion: 0.13
Nodes (24): Rule-read rows of every table in the document (estimate and invoice line items,…, read(), Fake, _ids(), _invoice_doc(), _match(), parametrize, Session A (A2/A3): table rows read by rules (vision/rows.py), what is left to… (+16 more)

### Community 52 - "test_fnol.py"
Cohesion: 0.14
Nodes (25): _doc(), _doc_with_pages(), _fake(), _lines(), SimpleNamespace, FNOL detection (vision/fnol.py, classify-v3 and v4): the four forms a first…, The model typed a document FNOL that does not read like one while another does…, test_a_model_fnol_that_does_not_read_like_one_gives_way_to_the_rules_pick() (+17 more)

### Community 53 - "models.py"
Cohesion: 0.12
Nodes (27): AI Capability: Entity Resolution, AI Capability: Exception Detection, Business Rule Catalogue (Configurable Rule Groups), Duplicate Detection (Flag With Evidence, Never Silently Delete), Data Entity: Estimate / Estimate Line, Data Entity: Invoice / Invoice Line, Success Measure: Exception Usefulness, MVP 3 - Cost Review (+19 more)

### Community 54 - "question_text()"
Cohesion: 0.11
Nodes (27): Append-Only Audit Trail, Bluepond.ai, Internally Consistent End-to-End Sample Claim Before UAT, David Carter (Sample Adjuster), Property Claim Review & Settlement PRD v1.0, Prototype Issue: Estimate Line Items Do Not Sum to the Displayed RCV, Prototype Issue: Leakage Category Exclusivity and Amount Basis, Prototype Issue: Sample UI Dates Must Not Be Used as Real Dates (+19 more)

### Community 55 - "sentence_mentions()"
Cohesion: 0.12
Nodes (20): end_batch(), Let the current batch run without waiting (Ollama places the model itself,…, The GPU queue ran dry: an override lasts for one batch only., recent_closes(), run_anyway(), Machine, GPU guard (services/gpu.py), its place in the GPU lane (jobs.py) and its API…, A fake 4 GB card, Ollama and the apps on it. `apps`: name -> (pid, MB). (+12 more)

### Community 56 - "main.py"
Cohesion: 0.11
Nodes (22): api_route, health(), hold_removed_claims(), lifespan(), get, Request, Queue a rule pass for every open claim the rules have already run on, so its…, Hold queued steps of removed claims before the runner starts… (+14 more)

### Community 57 - "pipeline.py"
Cohesion: 0.16
Nodes (19): _above(), _below(), _box(), build(), build_pages(), main(), Document, Path (+11 more)

### Community 58 - "ui.tsx · test_gpu_lock.py"
Cohesion: 0.11
Nodes (22): bind(), count(), current(), drop(), get(), put(), Call checkpoints (Session A3, 14 Nov 2026): every model answer a running job…, The job bound to this thread, or None. (+14 more)

### Community 59 - "models.py · models.py"
Cohesion: 0.12
Nodes (19): damage_words(), What a statement's damage word says, for people: the first reading of its word…, FindingSink, Session, Deterministic rule catalogue (ruleset RS-DEMO-1). Rules turn facts into…, run_all(), claim(), _inventory() (+11 more)

### Community 60 - "scan_figures.py"
Cohesion: 0.14
Nodes (20): PageProfile, Counts only (for job payloads and logs)., summary(), boundaries(), _family_label(), join(), label(), _new_id() (+12 more)

### Community 61 - "Brand Logo"
Cohesion: 0.14
Nodes (22): gpu_proc_mb(), gpu_used_mb(), main(), med(), page_text(), Runner memory probe (19 Nov 2026, plan step 1a): does Ollama's model runner…, (dedicated, shared) GPU memory of one process, from Windows' GPU Process Memory…, The runner's prompt-cache lines in Ollama's server log written since `since`:… (+14 more)

### Community 62 - "test_descriptions.py"
Cohesion: 0.15
Nodes (22): Busy, hold(), Hold the lock for one measurement. Re-entrant within a process and for children…, hold(wait=False) found the lock taken, or the main app working through jobs., _started(), _blocks(), _dead_pid(), lk() (+14 more)

### Community 63 - "Documents API · storage.py"
Cohesion: 0.14
Nodes (20): backfill(), candidates(), pdf_of(), Document, Path, Session, Photos in files that were read before photos were looked for (plan step 3f, 19…, The PDF a file's pages were read from: the file itself, or the reading copy of… (+12 more)

### Community 64 - "Documents API"
Cohesion: 0.13
Nodes (22): _cell_refs(), looks_like_email(), _parts_sum(), Decimal, Path, Files into a claim: what a file is (sniff), how it becomes a Document…, (copy path, its storage path, facts for doc.meta, objects for the next step)…, Sheet row -> [(page, Line)] of its reading-copy row (a row too wide for the… (+14 more)

### Community 65 - "intake.py · intake.py"
Cohesion: 0.15
Nodes (22): action(), overlap(), to_line(), best_match(), build(), _compatible(), finding_key(), fval() (+14 more)

### Community 66 - "Documents API · documents.py"
Cohesion: 0.20
Nodes (21): correct_type(), doc_view(), _file(), get_doc(), _latest_cls(), list_docs(), original(), page_image() (+13 more)

### Community 67 - "reports.py"
Cohesion: 0.16
Nodes (21): check_all(), check_photo(), claim_view(), damage_descriptions(), _name(), photo_evidence(), AIOutput, Document (+13 more)

### Community 68 - "ui.tsx · ClaimsList.tsx"
Cohesion: 0.13
Nodes (21): _labels(), question_text(), The words of one question. Neutral kinds never carry the text's asserted value;…, analyze_photo_v4(), caption_match_of(), check_claims(), photo-v4: the verdict on each claim (photo_claims.Claim) about one photo. Three…, photo-v3's caption chip from the caption's claims, so the viewer and the review… (+13 more)

### Community 69 - "End-to-End Claim Workflow (Nine Steps)"
Cohesion: 0.13
Nodes (22): AC-055: Create a Claim and Locate It by Claim ID, AC-058: Parallel Stage Processing With Configured Dependencies, Claim ID (Shared Claim Identifier), Assignment-Based Claim-Level Access Scopes, Claim-Level Status Model, Claim Status: Pending Approval, End-to-End Claim Workflow (Nine Steps), Success Measure: Workflow Reliability (+14 more)

### Community 70 - "PRD: Monetary Calculations"
Cohesion: 0.18
Nodes (19): client(), drain(), fake_chat_json(), make_docx(), make_eml(), png(), fixture, Intake of emails (.eml), spreadsheets (.xlsx, .csv) and Word files (.docx):… (+11 more)

### Community 71 - "Vision Tasks & CLI"
Cohesion: 0.14
Nodes (19): BUSY_STATES, CHIP, chipOf(), clock(), DOT, GpuPanel(), HolderRow(), layersOf() (+11 more)

### Community 72 - "intake.py"
Cohesion: 0.19
Nodes (18): main(), Long-file eval (--set long): are the documents inside long files found, and…, One part of a file, as a segment is read: its pages keep their numbers, and the…, _score_fields(), _sets(), _sub(), calibrated(), calibrated_summary() (+10 more)

### Community 73 - "gpu.py"
Cohesion: 0.16
Nodes (19): _audit(), cached_holders(), card(), close_app(), free_for_model(), _make_room(), manual_close(), _note_close() (+11 more)

### Community 74 - "intake.py · register()"
Cohesion: 0.18
Nodes (18): Page, Page images are read lazily: a 600-page document's text work never touches its…, doc_ids(), _family(), _fnol_title(), image_cover(), _markers(), _norm_head() (+10 more)

### Community 75 - "Evidence & Initial Review UI"
Cohesion: 0.21
Nodes (19): apply(), _groups(), _is_pdf(), _page_words(), ndarray, Page, A second OCR look at unsure numbers (ocr-reread-v1, A4, 14 Nov 2026). Ingest…, The same token, read better: as many digit groups (one more or fewer when a… (+11 more)

### Community 76 - "Dashboard.tsx · _Row"
Cohesion: 0.16
Nodes (20): check(), dec(), _ft_rows(), _ft_strays(), _ln(), _norm(), _out(), Decimal (+12 more)

### Community 77 - "Core Models, DB & Auth · test_segment.py"
Cohesion: 0.18
Nodes (18): body(), client(), drain(), fake_chat_json(), packet_pdf(), page(), _pp(), fixture (+10 more)

### Community 78 - "Reports.tsx · facts.py"
Cohesion: 0.10
Nodes (19): compilerOptions, isolatedModules, jsx, lib, module, moduleResolution, noEmit, resolveJsonModule (+11 more)

### Community 79 - "ui.tsx · Dashboard.tsx · autoclose_match()"
Cohesion: 0.14
Nodes (20): Actual Cash Value (ACV), Claim Exposure (Current Exposure), Decimal Arithmetic for Financial Values (No Binary Floating-Point), Open Decision: Geography, Currency, Language and Date Conventions, Open Decision: Settlement Methodology and Calculation Order, Depreciation (Recoverable and Non-Recoverable), Deterministic Calculation Service for Money Arithmetic, Financial Adjustments (+12 more)

### Community 80 - "vision/figures.py"
Cohesion: 0.24
Nodes (18): collect(), family(), fit_stage(), fixtures(), load_doc(), load_records(), main(), _peers() (+10 more)

### Community 81 - "Core Models, DB & Auth · jobs.py"
Cohesion: 0.16
Nodes (14): _addr(), Attachment, _content(), html_to_text(), _leaves(), parse(), Parsed, Outlook / RFC 822 emails (.eml): headers, body text, attachments, and a reading… (+6 more)

### Community 82 - "Settlement API & Approvals · get"
Cohesion: 0.17
Nodes (17): _arg(), load(), main(), Connection, Path, Compare a claim processed by the main app (old pipeline) with its replay in…, _ro(), _secs() (+9 more)

### Community 83 - "Settlement API & Approvals"
Cohesion: 0.20
Nodes (15): Api, _arg(), counts(), main(), _norm(), _password(), Connection, Path (+7 more)

### Community 84 - "ui.tsx · hold()"
Cohesion: 0.20
Nodes (18): old_read(), fixture, CLM-BKF with one photo report, ingested, then stripped back to how a read…, client(), _drop_test_steps(), ids(), login(), new_claim() (+10 more)

### Community 85 - "PRD: Intake & Non-Functional · config.py"
Cohesion: 0.24
Nodes (8): clean(), font(), Reading copies: emails, sheets and Word files rendered to a plain PDF with a…, Running text, wrapped at word boundaries to the measured page width., (font file, or None for base-14 Helvetica; the Font used to measure text)., Lines onto pages, with a running header and a page footer., Characters of `text` that fit in `room` points, cut at a column bar or a space…, Writer

### Community 86 - "api/settlement.py · field_signals()"
Cohesion: 0.14
Nodes (17): Context, field_signals(), page_quality(), quality_blur(), quality_low_contrast(), Line id -> its OCR words (x0, x1, text, score): the live `_words` of a freshly…, Sharpness and contrast of a page image, at a 1,275 px width: the variance of…, 0 for a good scan (>= SHARP_REF), 1 at SHARP_FLOOR and below, on a log scale… (+9 more)

### Community 87 - "Coverage.tsx · Page"
Cohesion: 0.28
Nodes (17): Every field of the document type that the page prints after one of its labels., read(), doc(), _field(), _fnol(), page(), _pdf(), A4 accuracy layer: the second field reader (labels + kv), the targeted re-read… (+9 more)

### Community 88 - "Sandbox Photo Upload"
Cohesion: 0.15
Nodes (14): client(), _drain(), _found(), _jpeg(), made(), fixture, Photos printed inside PDFs (vision/figures.py, fig-v1): found with their kind…, Qwen3-VL repeated one limitation until the output cap, so the summary after it… (+6 more)

### Community 89 - "eval/photo_claims.py"
Cohesion: 0.18
Nodes (16): close_app(), CloseApp, gpu_status(), _loopback(), BaseModel, get, Session, User (+8 more)

### Community 90 - "scans.py"
Cohesion: 0.19
Nodes (14): clip(), _automation_words(), blocks(), _end(), has_macros(), _pdf_ok(), plain_pdf(), Path (+6 more)

### Community 91 - "Coverage.tsx"
Cohesion: 0.15
Nodes (17): enabled(), ensure(), _override_on(), planned_layers(), How long a GPU job waits for memory before it runs anyway with Ollama's own…, Every other Ollama model out, with its VRAM released (the provider waits for…, Before a GPU job: make room for `model` on the GPU, or say why not (the lane…, Unload `model` and wait until its VRAM reads as released; its next load picks… (+9 more)

### Community 92 - "ui.tsx · Reports.tsx · initial.py"
Cohesion: 0.22
Nodes (16): completeness(), _days(), duplicate_candidates(), fnol_candidate(), _pages_text(), Session, Initial claim review rules (PRD 5.4): FNOL validations, document completeness,…, The document's pages as the FNOL scorer reads them (line ids and text only). (+8 more)

### Community 93 - "pipeline.py · long.py"
Cohesion: 0.18
Nodes (13): candidates(), opens_with_title(), FNOL detection (fnol-v1): scores a document's first pages, or an email's own…, (the line can be a title, its text without an email subject prefix). Short…, Score the given pages together (a document's first pages, an email's body, or a…, A first-notice title on a title-like line among the page's first OPEN_LINES…, A document's first pages; an email's whole body (its reading copy holds only…, Where in one document a first notice may sit: (first page, last page, score),… (+5 more)

### Community 94 - "Dashboard.tsx · header_model()"
Cohesion: 0.15
Nodes (15): Col, _cost(), _dedupe(), header_model(), label_of(), _merge_stacked(), _near(), Each column's region: from the midpoint with its left neighbour to the midpoint… (+7 more)

### Community 95 - "main.py · claim_data.py"
Cohesion: 0.24
Nodes (12): estimate_totals(), _estimate_v1_lines(), _estimate_v2_lines(), _inv(), InvLine, invoice_total(), leakage(), Line (+4 more)

### Community 96 - "Claim Intake UI"
Cohesion: 0.17
Nodes (16): _auto_running(), autoclose_match(), autoclose_names(), base(), _env_list(), holders(), _names(), protected() (+8 more)

### Community 97 - "Adjuster & Coverage Rules · AIOutput · Line"
Cohesion: 0.18
Nodes (15): arith_ok(), _d(), grounded_rows(), parse(), parse_cells(), Deterministic table rows from a document's own text lines (estimate and invoice…, One table row, or None. Layout: code | description | qty | unit | price | total…, A wrapped cell sits directly under the line above (within ~1.3 line heights),… (+7 more)

### Community 98 - "eval/descriptions.py"
Cohesion: 0.19
Nodes (15): _background(), build(), _invoice_scan(), _logo(), main(), _photo(), Page, Path (+7 more)

### Community 99 - "app/gpu_lock.py · config.py"
Cohesion: 0.13
Nodes (7): _ctx(), _ollama_url(), App settings, loaded from backend/.env (no extra dependency)., NUM_CTX_MODEL="qwen3-vl:4b-instruct=4096" -> {model: context size}. Models not…, OLLAMA_URL with "localhost" read as 127.0.0.1. On Windows "localhost" resolves…, Settings, Photo bake-off: run damage analysis on a folder of photos, save box overlays +…

### Community 100 - "Estimate & Financials Screens · labels.py"
Cohesion: 0.22
Nodes (14): _all_labels(), any_label(), is_label(), labels_for(), match(), norm_label(), Printed labels of every extracted field (labels-v1, 14 Nov 2026), for the…, Policy No.:' -> 'policy number'; 'Cause of loss (as reported)' -> 'cause of… (+6 more)

### Community 101 - "vision/figures.py · reread.py"
Cohesion: 0.20
Nodes (14): crop(), _describe(), plan(), _priority(), Targeted re-read of one disputed value (reread-v1, A4, 14 Nov 2026). Whole…, Read one value again from its region at 300 DPI. Returns the answer with its…, A disputed value with a place to look: the second reader disagrees, a check or…, The box to read: the model's evidence lines and, on the same page, the second… (+6 more)

### Community 102 - "rules/evidence.py"
Cohesion: 0.17
Nodes (11): client(), _jpeg(), login(), fixture, Contract tests for the endpoints the React screens read: response shapes match…, Regression: numpy booleans in the photo quality check made every photo ingest…, Real qwen3.5:4b output on the flooded storage-room photo: four damage types on…, test_claim_screens_contract() (+3 more)

### Community 103 - "models.py · models.py · test_evidence.py"
Cohesion: 0.21
Nodes (13): claim(), fake_model(), _page(), _photo(), _png(), fixture, Photos as evidence (services/evidence.py): photo references in the file's text,…, Teardown: this module's claim leaves no queued job behind. Its documents are… (+5 more)

### Community 104 - "Documents API · register()"
Cohesion: 0.24
Nodes (14): post, upload(), dedupe_pool(), file_attachments(), file_figures(), Document, Session, A new Document for the file (a repeat of an identical file is kept and marked),… (+6 more)

### Community 105 - "PRD: Intake & Non-Functional · demo_snapshot.py"
Cohesion: 0.18
Nodes (7): _doc(), _field(), Build #2: FNOL vs adjuster comparison, coverage proposals and reviewer…, One photo can carry several review signals, so each finding's title names its…, _row(), test_adjuster_and_coverage_screens_and_decisions(), test_every_photo_review_signal_has_its_own_title()

### Community 106 - "Dashboard.tsx · _read_pages()"
Cohesion: 0.19
Nodes (9): _find_tables(), _Pdf, _rank(), How well one reading of a page did: rows that check out, then fewer lines left…, The document's PDF, opened on first use and once per read (a 115-page ledger…, Rows from PyMuPDF's table finder on one page, in read_page's shape: ruling…, _read_pages(), Result (+1 more)

### Community 107 - "intake.py · storage.py"
Cohesion: 0.26
Nodes (11): found_differences(), _lines(), main(), _matches(), mentions_of(), Cross-document description eval (plan step 3d): one claim file written out as…, What services/descriptions.collect reads from the database, read from the…, As descriptions.build shows them: each difference once, on its area's card or… (+3 more)

### Community 108 - "Ollama Provider"
Cohesion: 0.21
Nodes (7): blobs(), chat_json(), LlamaServer, llama.cpp's llama-server run directly (plan step 1c, 19 Nov 2026): the A/B…, One structured call, as providers.ollama.OllamaProvider.chat_json (same answer…, The GGUF files behind an Ollama model name: {"model": path, "projector": path |…, The one llama-server process: started for a (model, vision) setup, replaced…

### Community 109 - "main.py · test_insights.py"
Cohesion: 0.20
Nodes (8): _answer(), _demo_claims(), fixture, Grouped AI Insights (services/insights.py): one ranked card per stage and rule…, These claims are built from the demo's ground truth (build_claim), so the made-…, test_a_failed_check_is_kept_for_audit_but_never_shown(), test_bottom_line_template_then_model_then_cache(), test_cards_group_rank_and_total_the_demo_claim()

### Community 110 - "ui.tsx · main()"
Cohesion: 0.25
Nodes (10): analyse(), detect(), main(), Path, Figure eval: photos printed inside PDFs (seed/generate_figures.py) found,…, Rules only: the scores and the (truth, found) pairs., One photo call per matched photo, with the context the pipeline would send…, photo_page() (+2 more)

### Community 111 - "sandbox_photos.py"
Cohesion: 0.31
Nodes (10): claims_of(), _damage_true(), label(), main(), Photo-claim eval (photo-v4): does the photo check confirm what the text truly…, True or false for the photo's truth; None when the truth says nothing about it…, A photo's claims from all its texts, each once: (claim, label, index of the…, run() (+2 more)

### Community 112 - "Approval"
Cohesion: 0.31
Nodes (10): image_for_model(), Downscale an image for a VLM call. Returns JPEG bytes and the size sent., call(), caps(), main(), placement(), _probe(), How much of each model fits on the 4 GB card, and how fast it runs there (Phase… (+2 more)

### Community 113 - "Coverage.tsx · Coverage.tsx · _Db"
Cohesion: 0.33
Nodes (9): attach_captions(), Captions for the photos found inside sheets. The page's layout is the side…, _items(), _lines(), _photo(), Photos printed on scanned sheets (vision/scan_figures.py, scan-v1): the pixel…, test_a_grid_takes_the_row_below_and_body_text_beside_a_photo_is_no_caption(), test_a_sheet_photo_is_filed_with_how_it_was_found() (+1 more)

### Community 114 - "Seed Data & API Tests"
Cohesion: 0.31
Nodes (9): cross_doc(), _photo_name(), Document, Session, Evidence rules (plan step 3, 19 Nov 2026): review signals from the photo checks…, run(), text_photo(), asserted_text() (+1 more)

### Community 115 - "Seed Data & API Tests · User"
Cohesion: 0.27
Nodes (7): _gps(), hamming(), _km(), metadata(), date, Photo metadata and quality signals (no model). Authenticity signals are review…, signals()

### Community 116 - "Photo Analysis · test_build3.py"
Cohesion: 0.40
Nodes (8): build_claim(), _estimate(), _flag(), _line(), Build #3 and release: estimate flags, invoice leakage, the 122,960.00…, test_estimate_and_invoice_checks(), test_evidence_requested_counts_as_open(), test_settlement_approval_payment_and_closure()

### Community 117 - "test_segment.py · estimate.py · test_photo_check.py"
Cohesion: 0.38
Nodes (9): _answers(), _image(), _jpeg(), _no_model(), _png(), Photo check (classify.photo_check, photo-check-v1): an uploaded image with few…, test_a_photo_is_typed_by_rule_without_a_model_call(), test_an_uploaded_damage_photo_is_filed_as_a_photo_by_rule() (+1 more)

### Community 118 - "patch"
Cohesion: 0.36
Nodes (8): main(), _match(), _norm(), Path, Scan-figure eval: photos printed on scanned sheets…, run(), similarity(), test_photos_on_scanned_sheets_are_found_and_captioned()

### Community 119 - "ui.tsx · replay_claim.py"
Cohesion: 0.36
Nodes (7): Verdict, _Db, _lane(), test_a_failing_guard_never_fails_the_job(), test_a_gpu_job_waits_with_its_reason_then_runs_with_a_fresh_start(), test_a_stopping_server_leaves_the_waiting_job_for_the_next_start(), test_jobs_without_a_model_or_with_the_guard_off_go_straight_on()

### Community 120 - "examples_from_records()"
Cohesion: 0.22
Nodes (9): examples_from_records(), _field_checks(), label_right(), peers_from(), Consistency rules between the fields of one document: {field: [(ok, note)]}.…, {document key: {field: [(value, verified, other key)]}} for documents of one…, Calibration label: would a reviewer accept the value? As the eval's same_value,…, Calibration records (app/eval/calibrate.py) with their loaded documents ->… (+1 more)

### Community 121 - "Settlement Screen · schemas.py"
Cohesion: 0.39
Nodes (8): active_jobs(), copy(), main(), Keep a copy of the processed demo database and put it back after a rehearsal.…, SQLite online backup: a consistent copy that includes pages still in the WAL…, server_up(), summary(), Path

### Community 122 - "Deterministic Table Parsing · sections()"
Cohesion: 0.32
Nodes (8): colhdr(), heading(), A table's column header: three or more different column words on one printed…, A short all-capitals heading row between line items ("C | FLOORING",…, Section number per row, from the printed page lines between consecutive rows: a…, sections(), _shape(), test_heading_and_header_shapes()

### Community 123 - "test_descriptions.py · _main_db()"
Cohesion: 0.32
Nodes (8): _ago(), _main_db(), A main database with a jobs table: rows of (status, started_at, finished_at),…, 19 Nov: the main app answered on :8000 with nothing running while its database…, RUN_JOBS=off: :8000 serves main for browsing, its health reports jobs.paused,…, test_a_job_runner_that_is_off_holds_nothing_back(), test_a_paused_main_queue_does_not_hold_measurements(), test_main_queue_counts_only_while_the_main_app_answers()

### Community 124 - "intake.py · models_of()"
Cohesion: 0.40
Nodes (4): models_of(), A run's extraction models, for every set: --text-model / --vision-model, else…, The eval's model options choose the extraction models on every set (the long…, test_model_options_choose_the_extraction_models()

### Community 125 - "api/settlement.py · BaseModel"
Cohesion: 0.47
Nodes (5): main(), _opt(), The machine-wide GPU lock from the command line (the lock itself is…, The program to start. On Windows a relative path like .venv/Scripts/python…, _resolve()

### Community 126 - "Financials.tsx · by_status()"
Cohesion: 0.50
Nodes (5): _amount(), by_status(), Decimal, Finding, AC-046: potential (open), evidence requested, confirmed and dismissed amounts…

### Community 127 - "api/settlement.py · get"
Cohesion: 0.50
Nodes (5): need_mb(), need_steps(), (MB for the planned placement, MB for the lowest forced step), margins…, VRAM the model's planned placement needs (GPU_LAYERS first step plus the…, test_need_steps()

### Community 128 - "models.py · clip()"
Cohesion: 0.40
Nodes (5): parse_counters(), process_vram(), `pid_N_luid_X_phys_0=bytes` lines -> {pid: MB} on one adapter. A laptop lists…, {pid: MB of dedicated GPU memory}, or None when the counters could not be read., test_counters_are_read_on_the_nvidia_adapter()

### Community 129 - "batch_decide_gpu.sh"
Cohesion: 0.50
Nodes (3): OLLAMA_URL, batch_decide_gpu.sh script, st()

### Community 130 - "batch_decide_long_gpu.sh"
Cohesion: 0.50
Nodes (3): OLLAMA_URL, batch_decide_long_gpu.sh script, st()

### Community 131 - "eval/__init__.py"
Cohesion: 0.60
Nodes (4): degrade(), main(), Path, Degraded scans of the synthetic documents, for calibrating the field confidence…

### Community 132 - "Ollama Provider · main()"
Cohesion: 0.67
Nodes (3): main(), main(), The extraction eval with llama-server run directly in place of Ollama (plan…

### Community 133 - "PRD: Integrations & Roadmap · main_health()"
Cohesion: 0.67
Nodes (4): main_alive(), main_health(), (alive, health): whether the main claims app answers on :8000, and its…, test_only_the_claims_app_on_8000_counts_as_the_main_app()

### Community 134 - "post"
Cohesion: 0.50
Nodes (3): col_letter(), The cells read on one sheet row in A1 notation, e.g. SOV!A5:K5 (the name quoted…, A 0-based column index as its letters: 0 -> A, 25 -> Z, 26 -> AA.

### Community 135 - "Dashboard.tsx · ok()"
Cohesion: 0.50
Nodes (3): ok(), Response, Sandbox only: make the reviewer decisions that come before settlement on the…

### Community 136 - "Ollama Provider · Busy"
Cohesion: 0.50
Nodes (3): main(), Download the openly licensed damage photos used for the photo bake-off and the…, RuntimeError

### Community 137 - "Review Actions & Documents UI · User"
Cohesion: 0.50
Nodes (3): git, deploymentEnabled, $schema

### Community 139 - "Photo Analysis · _demo_claims()"
Cohesion: 0.67
Nodes (3): _demo_claims(), fixture, These claims are built from the demo's ground truth, so the made-up demo price…

### Community 140 - "ui.tsx · replay_claim.py · fresh_guard()"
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
- **Why does `DocContent` connect `test_segment.py · estimate.py` to `Claim Workspace & Overview UI`, `api/settlement.py`, `settle()`, `app/gpu_lock.py`, `Adjuster & Coverage Rules`, `estimate.py · stages.py`, `Dashboard.tsx`, `Estimate & Financials Screens`, `PRD: Security, RBAC & Audit`, `Adjuster & Coverage Rules · AIOutput`, `scan_figures.py`, `intake.py · register()`, `Evidence & Initial Review UI`, `Dashboard.tsx · _Row`, `Core Models, DB & Auth · test_segment.py`, `vision/figures.py`, `api/settlement.py · field_signals()`, `Coverage.tsx · Page`, `pipeline.py · long.py`, `Adjuster & Coverage Rules · AIOutput · Line`, `vision/figures.py · reread.py`, `Dashboard.tsx · _read_pages()`, `test_segment.py · estimate.py · test_photo_check.py`, `examples_from_records()`?**
  _High betweenness centrality (0.024) - this node is a cross-community bridge._
- **Why does `Page` connect `intake.py · register()` to `Claim Workspace & Overview UI`, `Adjuster & Coverage Rules · AIOutput · Line`, `estimate.py · stages.py`, `Dashboard.tsx`, `models.py · models.py · test_evidence.py`, `Dashboard.tsx · _read_pages()`, `Evidence & Initial Review UI`, `Dashboard.tsx · _Row`, `Estimate & Financials Screens`, `Core Models, DB & Auth · test_segment.py`, `PRD: Security, RBAC & Audit`, `settle()`, `Adjuster & Coverage Rules · AIOutput`, `test_segment.py · estimate.py · test_photo_check.py`, `api/settlement.py · field_signals()`, `Coverage.tsx · Page`, `Dashboard.tsx · header_model()`?**
  _High betweenness centrality (0.023) - this node is a cross-community bridge._
- **Why does `Job` connect `row_mentions()` to `test_segment.py`, `ui.tsx · Reports.tsx`, `Core Models, DB & Auth · test_segment.py`, `ui.tsx · Reports.tsx · initial.py`, `PRD: Security, RBAC & Audit`, `Coverage.tsx · Coverage.tsx`, `Adjuster & Coverage Rules · AIOutput`, `test_segment.py · estimate.py · test_photo_check.py`, `app/gpu_lock.py`, `main.py`, `ui.tsx · test_gpu_lock.py`, `api/settlement.py · review.py`?**
  _High betweenness centrality (0.014) - this node is a cross-community bridge._