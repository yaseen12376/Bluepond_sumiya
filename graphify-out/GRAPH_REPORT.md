# Graph Report - sumaiya_proj  (2026-11-07)

## Corpus Check
- 107 files · ~107,633 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 1521 nodes · 4675 edges · 64 communities (59 shown, 5 thin omitted)
- Extraction: 88% EXTRACTED · 11% INFERRED · 0% AMBIGUOUS · INFERRED: 537 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Core Models, DB & Auth
- ui.tsx
- Claim Workspace & Overview UI
- Seed Data & API Tests
- Estimate & Financials Screens
- Settlement API & Approvals
- Coverage.tsx
- App.tsx
- Frontend Dependencies
- Review Actions & Documents UI
- Stage Views & Decisions API
- PRD: Settlement, Approval & Closure
- Claims API & Stage Sign-off
- Adjuster & Coverage Screens
- Extraction Grounding Checks
- Settlement Screen
- PRD: Estimate & Invoice Validation
- PRD: Integrations & Roadmap
- Estimate Rules & Price Reference
- PRD: Product Scope & HITL
- PRD: Intake & Non-Functional
- PRD: Review Screens & Data Model
- Claim Report & Pack
- Settlement Calculation & Money
- Estimate & Financials Screens · Financials.tsx
- Adjuster & Coverage Rules
- PRD: AI Services & Traceability
- Documents API
- Vision Tasks & CLI
- Adjuster & Coverage Rules · AIOutput
- PRD: Workflow & Status Model
- Document Loading & OCR
- Evidence & Initial Review UI
- Photo Analysis
- TypeScript Config
- PRD: Monetary Calculations
- Synthetic Document Generator
- Claim Intake UI
- Image Authenticity Checks
- Initial Review Rules
- Core Models, DB & Auth · config.py
- Document Pipeline & Jobs
- Adjuster & Coverage Rules · initial_review()
- Adjuster & Coverage Rules · coverage.py
- Deterministic Table Parsing
- PRD: Overview, Risks & Sample
- PRD: Security, RBAC & Audit
- Settlement Calculation & Money · financial.py
- Ollama Provider
- Demo Snapshot Script
- Job Runner
- Brand Logo
- Sandbox Demo Prep
- SPA Fallback Route
- Sandbox Photo Upload
- Core Models, DB & Auth · get
- SPA Fallback Route · Request
- Demo Snapshot Script · Path

## God Nodes (most connected - your core abstractions)
1. `User` - 89 edges
2. `cx()` - 75 edges
3. `Claim` - 56 edges
4. `Finding` - 43 edges
5. `Document` - 42 edges
6. `AIOutput` - 41 edges
7. `j()` - 37 edges
8. `record()` - 36 edges
9. `ts` - 35 edges
10. `get_claim()` - 35 edges

## Surprising Connections (you probably didn't know these)
- `doc_counts()` --uses--> `Document`  [INFERRED]
  backend/app/services/workflow.py → backend/app/models.py
- `complete_stage()` --uses--> `AIOutput`  [INFERRED]
  backend/app/api/claims.py → backend/app/models.py
- `get_claim_detail()` --uses--> `AIOutput`  [INFERRED]
  backend/app/api/claims.py → backend/app/models.py
- `claim_card()` --uses--> `AIOutput`  [INFERRED]
  backend/app/api/common.py → backend/app/models.py
- `doc_view()` --uses--> `AIOutput`  [INFERRED]
  backend/app/api/documents.py → backend/app/models.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Decision Architecture: AI Proposes, Rules Validate, People Decide** — prd_principle_ai_proposes_rules_validate_people_decide, prd_ai_services, prd_business_rule_catalogue, prd_hitl_review [EXTRACTED 1.00]
- **Nine-Screen End-to-End Claim Workflow (Dashboard Through Settlement and Closure)** — prd_screen_claims_dashboard, prd_screen_claim_intake, prd_screen_claim_workspace, prd_screen_initial_claim_review, prd_screen_policy_coverage_review, prd_screen_adjuster_findings_review, prd_screen_estimate_analysis, prd_screen_invoices_financial_validation, prd_screen_settlement_approval_closure [EXTRACTED 1.00]
- **Settlement Calculation Components (RCV/ACV, Depreciation, Deductible, Prior Payments, Adjustments to Net Settlement)** — prd_rcv, prd_depreciation, prd_acv, prd_deductible, prd_prior_payments, prd_financial_adjustments, prd_net_settlement_consideration, prd_entity_settlement_recommendation [EXTRACTED 1.00]

## Communities (64 total, 5 thin omitted)

### Community 0 - "Core Models, DB & Auth"
Cohesion: 0.06
Nodes (63): demo_users(), Login, logout(), me(), BaseModel, get, post, Request (+55 more)

### Community 1 - "ui.tsx"
Cohesion: 0.05
Nodes (68): ClaimsList, Dashboard, Protected(), useAuth(), useUser(), AttentionChips(), CommandPalette(), Item (+60 more)

### Community 2 - "Claim Workspace & Overview UI"
Cohesion: 0.05
Nodes (55): Overview, ClaimTable(), LOSS_ICONS, STAGE_LABEL, STAGE_ORDER, StageMini(), isActive(), JOB_LABEL (+47 more)

### Community 3 - "Seed Data & API Tests"
Cohesion: 0.07
Nodes (40): new_id(), FindingSink, Session, Deterministic rule catalogue (ruleset RS-DEMO-1). Rules turn facts into…, run_all(), estimate_totals(), _estimate_v1_lines(), _estimate_v2_lines() (+32 more)

### Community 4 - "Estimate & Financials Screens"
Cohesion: 0.05
Nodes (51): Amt(), CategoryBreakdown(), FLAG, FlagChip(), ReadMethod(), Signed(), money(), Changes() (+43 more)

### Community 5 - "Settlement API & Approvals"
Cohesion: 0.13
Nodes (55): get_claim(), approval_view(), ApprovalIn, calc_view(), calculate(), close_claim(), CloseIn, closure_state() (+47 more)

### Community 6 - "Coverage.tsx"
Cohesion: 0.06
Nodes (36): Coverage, InitialReview, Photos, ValidationList(), useCanStage(), Empty(), SectionHeader(), Stat() (+28 more)

### Community 7 - "App.tsx"
Cohesion: 0.08
Nodes (33): api, ApiError, App(), ClaimLayout, Documents, Estimate, Financials, Placeholder (+25 more)

### Community 8 - "Frontend Dependencies"
Cohesion: 0.05
Nodes (41): @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, dependencies, @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, lucide-react (+33 more)

### Community 9 - "Review Actions & Documents UI"
Cohesion: 0.11
Nodes (36): LossType(), COMPARE_LABEL, CompareTable(), DISP_LABEL, DispMode, FieldTable(), FindingActions(), FindingList() (+28 more)

### Community 10 - "Stage Views & Decisions API"
Cohesion: 0.11
Nodes (34): finding_view(), _amount(), by_status(), estimate_view(), financials_view(), _inv_status(), _join(), Decimal (+26 more)

### Community 11 - "PRD: Settlement, Approval & Closure"
Cohesion: 0.10
Nodes (35): AC-056: Documents Uploaded, Validated, Classified and Linked to the Correct Claim, AC-059: Coverage, Estimate, Invoice and Financial Findings Are Evidence-Linked and Reviewable, AC-060: Financial Amounts Reproducible From Stored Inputs and Rule Versions, AC-061: Exceptions Can Be Assigned, Dispositioned, Waived and Audited, AC-062: Settlement Approval Follows Authority and Segregation-of-Duties Controls, AC-064: Final Claim Pack Holds Documents, Calculations, Exceptions, Approvals and Payment History, Configurable Approval Authority Limits and Delegation, Authorised Override or Waiver With Recorded Reason (+27 more)

### Community 12 - "Claims API & Stage Sign-off"
Cohesion: 0.19
Nodes (33): activity(), audit_view(), c_locked(), claim_jobs(), ClaimIn, ClaimPatch, complete_stage(), create_claim() (+25 more)

### Community 13 - "Adjuster & Coverage Screens"
Cohesion: 0.08
Nodes (28): Adjuster, DecisionControl(), DecisionOption, OUTCOME, OutcomeIcon(), outcomeTone(), StageTitle(), TONE_ON (+20 more)

### Community 14 - "Extraction Grounding Checks"
Cohesion: 0.14
Nodes (32): main(), match_rows(), canonical(), confidence(), dates_in(), fuzzy_contains(), kind_of(), _mk() (+24 more)

### Community 15 - "Settlement Screen"
Cohesion: 0.09
Nodes (26): APPROVAL_ICON, APPROVAL_TONE, CloseModal(), Closure(), DecideModal(), Decision, Exceptions(), less() (+18 more)

### Community 16 - "PRD: Estimate & Invoice Validation"
Cohesion: 0.10
Nodes (33): AI Capability: Entity Resolution, AI Capability: Exception Detection, Business Rule Catalogue (Configurable Rule Groups), Duplicate Detection (Flag With Evidence, Never Silently Delete), Data Entity: Estimate / Estimate Line, Data Entity: Invoice / Invoice Line, Success Measure: Exception Usefulness, MVP 3 - Cost Review (+25 more)

### Community 17 - "PRD: Integrations & Roadmap"
Cohesion: 0.08
Nodes (31): AC-063: Payment and Closure Statuses Based on Confirmed Evidence, Claim Status: Payment Processing, Claim Status: Settled, Open Decision: Required Document Formats, Open Decision: Payment Initiation vs External Payment Recording, Open Decision: Approved Pricing Source and Regions, Open Decision: Retention and Compliance Obligations, Open Decision: Service Levels (SLAs) (+23 more)

### Community 18 - "Estimate Rules & Price Reference"
Cohesion: 0.15
Nodes (26): fmt(), Decimal, q(), RS-DEMO-1 money rule: Decimal only, two places, rounded half up. The rounding…, Unit-price reference for estimate rate checks (PRD 5.7 EST-04, AC-040). DEMO…, reference_for(), action(), acv_share() (+18 more)

### Community 19 - "PRD: Product Scope & HITL"
Cohesion: 0.09
Nodes (29): AI Capability: Document Classification, AI Capability: Image Analysis, AI Capability: OCR and Extraction, Cause of Loss, Final Claim Pack, Data Entity: Extraction Result, AI Guardrail: Mandatory Review for Low Confidence, Conflicts, Ambiguity and High Impact, AI Guardrail: No Invented Facts (Explicit Not Found / Needs Review States) (+21 more)

### Community 20 - "PRD: Intake & Non-Functional"
Cohesion: 0.10
Nodes (29): API Design Principles, Asynchronous Jobs and Webhooks, Correlation IDs and Trace Context, Open Decision: Intake Channels in Release 1, Desktop-First Responsive Enterprise Web Application, Data Entity: Audit Event, Data Entity: Document, Idempotency Keys (Claim Creation, Document Upload, Payment Initiation) (+21 more)

### Community 21 - "PRD: Review Screens & Data Model"
Cohesion: 0.13
Nodes (28): Claim Data Model and Traceability, Date of Loss, Policy Deductible, Data Entity: Adjuster Report, Data Entity: Claim (Canonical Claim Record), Data Entity: Coverage Assessment, Data Entity: Damage Item, Data Entity: FNOL Record (First Notice of Loss) (+20 more)

### Community 22 - "Claim Report & Pack"
Cohesion: 0.14
Nodes (23): Base, Money, Decimal stored as exact text (SQLite has no decimal type). Never float., Approval, AuditEvent, Decision, build_pack(), build_report() (+15 more)

### Community 23 - "Settlement Calculation & Money"
Cohesion: 0.16
Nodes (25): Display text for notes and reports, e.g. $172,052.00 or -$1,500.00. Never…, usd(), adjustments(), approvers(), authority_rule(), candidates(), chain_for(), compute() (+17 more)

### Community 24 - "Estimate & Financials Screens · Financials.tsx"
Cohesion: 0.11
Nodes (23): Financials(), FinFlagCard(), flagKey(), INVOICE_STATUS, Invoices(), Leakage(), less(), meta() (+15 more)

### Community 25 - "Adjuster & Coverage Rules"
Cohesion: 0.17
Nodes (24): build(), _cats(), compare_cause(), compare_circumstances(), compare_location(), compare_scope(), _gradual_only(), is_pre_existing() (+16 more)

### Community 26 - "PRD: AI Services & Traceability"
Cohesion: 0.12
Nodes (24): AC-057: Extracted Data Editable While Machine Output and Evidence Are Retained, AI Capability: Estimate/Invoice Comparison, AI Governance, AI Capability: AI Insights Assistant, AI Output Contract, AI Capability: Policy Clause Retrieval, AI Services (Shared Capabilities, Not an Autonomous Decision-Maker), AI Capability: Summarisation (+16 more)

### Community 27 - "Documents API"
Cohesion: 0.24
Nodes (21): correct_type(), doc_view(), _file(), get_doc(), _latest_cls(), list_docs(), original(), page_image() (+13 more)

### Community 28 - "Vision Tasks & CLI"
Cohesion: 0.17
Nodes (17): Extraction / classification eval against the synthetic ground truth (PRD 2.3…, DocContent, extraction_schema(), field_schema(), Document classes (PRD 6) and the fields/tables extracted from each. Field kinds…, classify(), keyword_prior(), Document classification: fast local VLM + a keyword prior from the page title… (+9 more)

### Community 29 - "Adjuster & Coverage Rules · AIOutput"
Cohesion: 0.20
Nodes (21): _label(), Generic stage view: extracted fields and table rows per document, plus the…, stage_view(), AIOutput, Correction, PRD 6.1 AI output contract., corrections_for(), doc_fields() (+13 more)

### Community 30 - "PRD: Workflow & Status Model"
Cohesion: 0.13
Nodes (22): AC-055: Create a Claim and Locate It by Claim ID, AC-058: Parallel Stage Processing With Configured Dependencies, Claim ID (Shared Claim Identifier), Assignment-Based Claim-Level Access Scopes, Claim-Level Status Model, Claim Status: Pending Approval, End-to-End Claim Workflow (Nine Steps), Success Measure: Workflow Reliability (+14 more)

### Community 31 - "Document Loading & OCR"
Cohesion: 0.17
Nodes (17): group_rows(), Line, load(), load_image(), load_pdf(), _ocr_engine(), ocr_fix(), ocr_items() (+9 more)

### Community 32 - "Evidence & Initial Review UI"
Cohesion: 0.15
Nodes (19): DocumentView, boxStyle(), Ctx, docOf(), EvidenceDrawer(), EvidenceProvider(), EvidenceReq, SourceButton() (+11 more)

### Community 33 - "Photo Analysis"
Cohesion: 0.20
Nodes (17): main(), Photo bake-off: run damage analysis on a folder of photos, save box overlays +…, draw_boxes(), main(), Path, Vision CLI for fast prompt/model iteration. python -m app.vision.cli <file>…, image_for_model(), Downscale an image for a VLM call. Returns JPEG bytes and the size sent. (+9 more)

### Community 34 - "TypeScript Config"
Cohesion: 0.10
Nodes (19): compilerOptions, isolatedModules, jsx, lib, module, moduleResolution, noEmit, resolveJsonModule (+11 more)

### Community 35 - "PRD: Monetary Calculations"
Cohesion: 0.14
Nodes (20): Actual Cash Value (ACV), Claim Exposure (Current Exposure), Decimal Arithmetic for Financial Values (No Binary Floating-Point), Open Decision: Geography, Currency, Language and Date Conventions, Open Decision: Settlement Methodology and Calculation Order, Depreciation (Recoverable and Non-Recoverable), Deterministic Calculation Service for Money Arithmetic, Financial Adjustments (+12 more)

### Community 36 - "Synthetic Document Generator"
Cohesion: 0.37
Nodes (18): adjuster(), build(), estimate(), fnol(), ground_truth(), invoice(), kv_table(), long_date() (+10 more)

### Community 37 - "Claim Intake UI"
Cohesion: 0.15
Nodes (16): Intake, Dropzone(), ActionBar(), fileSize(), cleanAmount(), EMPTY, Form, Intake() (+8 more)

### Community 38 - "Image Authenticity Checks"
Cohesion: 0.17
Nodes (16): ingest(), _thumb(), abs_path(), derived_path(), Path, Originals are immutable and content-addressed (sha256); derived page images…, save_original(), _gps() (+8 more)

### Community 39 - "Initial Review Rules"
Cohesion: 0.24
Nodes (16): Claim, completeness(), _days(), duplicate_candidates(), date, Session, Initial claim review rules (PRD 5.4): FNOL validations, document completeness,…, _refs() (+8 more)

### Community 40 - "Core Models, DB & Auth · config.py"
Cohesion: 0.18
Nodes (9): App settings, loaded from backend/.env (no extra dependency)., Settings, calibrate(), image(), interpret(), iou(), main(), Bounding-box convention calibration. Draws shapes at known positions, asks the… (+1 more)

### Community 41 - "Document Pipeline & Jobs"
Cohesion: 0.37
Nodes (14): enqueue(), handler(), classify_job(), content_for(), crosscheck_job(), extract_job(), _failed(), _meta() (+6 more)

### Community 42 - "Adjuster & Coverage Rules · initial_review()"
Cohesion: 0.23
Nodes (14): initial_review(), insights(), photos(), BaseModel, get, post, Session, User (+6 more)

### Community 43 - "Adjuster & Coverage Rules · coverage.py"
Cohesion: 0.24
Nodes (13): First sentence, cut at a word boundary., short(), build(), category_of(), cause_profile(), clause_groups(), clause_type(), money() (+5 more)

### Community 44 - "Deterministic Table Parsing"
Cohesion: 0.22
Nodes (13): arith_ok(), _d(), grounded_rows(), parse(), parse_cells(), Deterministic table rows from a document's own text lines (estimate and invoice…, One table row, or None. Layout: code | description | qty | unit | price | total…, A wrapped cell sits directly under the line above (within ~1.3 line heights),… (+5 more)

### Community 45 - "PRD: Overview, Risks & Sample"
Cohesion: 0.20
Nodes (14): Bluepond.ai, Internally Consistent End-to-End Sample Claim Before UAT, David Carter (Sample Adjuster), Property Claim Review & Settlement PRD v1.0, Prototype Issue: Estimate Line Items Do Not Sum to the Displayed RCV, Prototype Issue: Leakage Category Exclusivity and Amount Basis, Prototype Issue: Sample UI Dates Must Not Be Used as Real Dates, Nine-Screen Reference UI Board (Figure A1) (+6 more)

### Community 46 - "PRD: Security, RBAC & Audit"
Cohesion: 0.23
Nodes (13): Append-Only Audit Trail, Role-Based Access Control (RBAC), Report: Audit/Export, SET-03: Decision Capture, WRK-06: Activity Timeline, Risk: Sensitive Claim Data Exposure, Auditor / Read-only Reviewer, Claims Handler (+5 more)

### Community 47 - "Settlement Calculation & Money · financial.py"
Cohesion: 0.33
Nodes (11): overlap(), words(), best_match(), build(), fval(), invoices(), payment_evidence(), Session (+3 more)

### Community 48 - "Ollama Provider"
Cohesion: 0.20
Nodes (6): OllamaProvider, ProviderError, 4 GB GPU: unload every other model so the requested one gets all of the VRAM., main(), Download the openly licensed damage photos used for the photo bake-off and the…, RuntimeError

### Community 49 - "Demo Snapshot Script"
Cohesion: 0.39
Nodes (8): active_jobs(), copy(), main(), Keep a copy of the processed demo database and put it back after a rehearsal.…, SQLite online backup: a consistent copy that includes pages still in the WAL…, server_up(), summary(), Path

### Community 51 - "Brand Logo"
Cohesion: 0.60
Nodes (4): BRAND, join(), Logo(), PondMark()

### Community 52 - "Sandbox Demo Prep"
Cohesion: 0.50
Nodes (3): ok(), Response, Sandbox only: make the reviewer decisions that come before settlement on the…

### Community 53 - "SPA Fallback Route"
Cohesion: 0.67
Nodes (3): api_route, spa(), Request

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
- **141 isolated node(s):** `TabDef`, `ToastT`, `Variant`, `Form`, `Step` (+136 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **5 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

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
- **Why does `User` connect `Claims API & Stage Sign-off` to `Core Models, DB & Auth`, `Settlement API & Approvals`, `Adjuster & Coverage Rules · initial_review()`, `Stage Views & Decisions API`, `Claim Report & Pack`, `Settlement Calculation & Money`, `Documents API`, `Adjuster & Coverage Rules · AIOutput`?**
  _High betweenness centrality (0.019) - this node is a cross-community bridge._
- **Why does `Claim` connect `Initial Review Rules` to `Core Models, DB & Auth`, `Seed Data & API Tests`, `Settlement API & Approvals`, `Image Authenticity Checks`, `Document Pipeline & Jobs`, `Adjuster & Coverage Rules · coverage.py`, `Claims API & Stage Sign-off`, `Settlement Calculation & Money · financial.py`, `Estimate Rules & Price Reference`, `Claim Report & Pack`, `Settlement Calculation & Money`, `Adjuster & Coverage Rules`?**
  _High betweenness centrality (0.015) - this node is a cross-community bridge._
- **Why does `Property Claim Review & Settlement PRD v1.0` connect `PRD: Overview, Risks & Sample` to `PRD: Settlement, Approval & Closure`, `PRD: Security, RBAC & Audit`, `PRD: Estimate & Invoice Validation`, `PRD: Integrations & Roadmap`, `PRD: Product Scope & HITL`, `PRD: Intake & Non-Functional`, `PRD: Review Screens & Data Model`, `PRD: AI Services & Traceability`, `PRD: Workflow & Status Model`?**
  _High betweenness centrality (0.009) - this node is a cross-community bridge._