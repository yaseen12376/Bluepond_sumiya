# Graph Report - sumaiya_proj  (2026-11-07)

## Corpus Check
- 109 files · ~115,047 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 1597 nodes · 4597 edges · 77 communities (64 shown, 13 thin omitted)
- Extraction: 90% EXTRACTED · 10% INFERRED · 0% AMBIGUOUS · INFERRED: 437 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- api/settlement.py
- Claim Workspace & Overview UI
- Financials.tsx
- estimate.py
- Core Models, DB & Auth
- reports.py
- report.py
- Coverage.tsx
- Reports.tsx
- Frontend Dependencies
- Adjuster & Coverage Rules
- Claims API & Stage Sign-off
- Review Actions & Documents UI
- Adjuster & Coverage Rules · AIOutput
- models.py
- PRD: Settlement, Approval & Closure
- Photo Analysis
- Extraction Grounding Checks
- PRD: Integrations & Roadmap
- PRD: Review Screens & Data Model
- Settlement Screen
- PRD: Estimate & Invoice Validation
- pipeline.py
- Property Claim Review & Settlement Application
- PRD: Intake & Non-Functional
- Seed Data & API Tests · test_api_contract.py
- Estimate & Financials Screens
- Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)
- Evidence & Initial Review UI
- PRD: Workflow & Status Model
- Documents API
- Vision Tasks & CLI
- TypeScript Config
- PRD: Monetary Calculations
- Stage Views & Decisions API
- now()
- Adjuster & Coverage Screens
- Claim Intake UI
- ui.tsx
- Document Loading & OCR
- Seed Data & API Tests · claim_data.py
- api.ts
- Deterministic Table Parsing
- App.tsx · App.tsx
- PRD: Overview, Risks & Sample
- PRD: Security, RBAC & Audit
- Image Authenticity Checks
- Ollama Provider
- ui.tsx · Dashboard.tsx
- Adjuster & Coverage Screens · decisions.tsx
- Seed Data & API Tests
- ui.tsx · Layout.tsx
- App.tsx
- ui.tsx · ClaimsList.tsx
- App.tsx · Placeholder.tsx
- Core Models, DB & Auth · config.py
- Brand Logo
- Sandbox Demo Prep
- Sandbox Photo Upload
- Settlement API & Approvals
- Stage Views & Decisions API · Decimal
- Settlement API & Approvals · get
- Settlement API & Approvals · post
- Settlement API & Approvals · User
- Stage Views & Decisions API · BaseModel
- Stage Views & Decisions API · post
- Stage Views & Decisions API · User
- Core Models, DB & Auth · User
- Claim Report & Pack
- Demo Snapshot Script · Path
- SPA Fallback Route

## God Nodes (most connected - your core abstractions)
1. `cx()` - 93 edges
2. `money()` - 56 edges
3. `User` - 50 edges
4. `ts` - 38 edges
5. `Document` - 37 edges
6. `Claim` - 35 edges
7. `AIOutput` - 34 edges
8. `titleCase()` - 32 edges
9. `btnClass()` - 27 edges
10. `Finding` - 26 edges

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

## Communities (77 total, 13 thin omitted)

### Community 0 - "api/settlement.py"
Cohesion: 0.08
Nodes (73): Approval, AuditEvent, _amount(), approval_view(), ApprovalIn, by_status(), calc_view(), calculate() (+65 more)

### Community 1 - "Claim Workspace & Overview UI"
Cohesion: 0.06
Nodes (56): LOSS_ICONS, LossType(), STAGE_LABEL, STAGE_ORDER, StageMini(), Dropzone(), foldRulePasses(), isActive() (+48 more)

### Community 2 - "Financials.tsx"
Cohesion: 0.05
Nodes (65): Amt(), FLAG, FlagChip(), ReadMethod(), Signed(), FindingActions(), FindingList(), isOpenFinding() (+57 more)

### Community 3 - "estimate.py"
Cohesion: 0.07
Nodes (56): fmt(), Decimal, q(), RS-DEMO-1 money rule: Decimal only, two places, rounded half up. The rounding…, Display text for notes and reports, e.g. $172,052.00 or -$1,500.00. Never…, usd(), Unit-price reference for estimate rate checks (PRD 5.7 EST-04, AC-040). DEMO…, reference_for() (+48 more)

### Community 4 - "Core Models, DB & Auth"
Cohesion: 0.06
Nodes (41): api_route, demo_users(), Login, logout(), me(), BaseModel, get, post (+33 more)

### Community 5 - "reports.py"
Cohesion: 0.08
Nodes (40): _ai(), audit_csv(), _dec(), _evals(), _event_view(), _exceptions(), _files(), _hours() (+32 more)

### Community 6 - "report.py"
Cohesion: 0.10
Nodes (47): build_pack(), build_report(), cell(), _dump(), _h(), money(), Claim, Session (+39 more)

### Community 7 - "Coverage.tsx"
Cohesion: 0.06
Nodes (44): InitialReview, Photos, vars(), ValidationList(), useCanStage(), btnClass(), Button(), Empty() (+36 more)

### Community 8 - "Reports.tsx"
Cohesion: 0.08
Nodes (41): ClaimTable(), DecisionControl(), CategoryBreakdown(), BarList(), CountUp(), Donut(), isTyping(), join() (+33 more)

### Community 9 - "Frontend Dependencies"
Cohesion: 0.05
Nodes (41): @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, dependencies, @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, lucide-react (+33 more)

### Community 10 - "Adjuster & Coverage Rules"
Cohesion: 0.10
Nodes (38): build(), _cats(), compare_cause(), compare_circumstances(), compare_location(), compare_scope(), _gradual_only(), is_pre_existing() (+30 more)

### Community 11 - "Claims API & Stage Sign-off"
Cohesion: 0.18
Nodes (37): activity(), audit_view(), c_locked(), claim_jobs(), ClaimIn, ClaimPatch, complete_stage(), create_claim() (+29 more)

### Community 12 - "Review Actions & Documents UI"
Cohesion: 0.12
Nodes (33): Documents, COMPARE_LABEL, CompareTable(), DISP_LABEL, DispMode, FieldTable(), LEAKAGE, OriginChip() (+25 more)

### Community 13 - "Adjuster & Coverage Rules · AIOutput"
Cohesion: 0.14
Nodes (35): finding_view(), initial_review(), insights(), _label(), photos(), BaseModel, get, post (+27 more)

### Community 14 - "models.py"
Cohesion: 0.14
Nodes (31): Base, Money, Decimal stored as exact text (SQLite has no decimal type). Never float., Approval, Calculation, Claim, Decision, Finding (+23 more)

### Community 15 - "PRD: Settlement, Approval & Closure"
Cohesion: 0.10
Nodes (35): AC-056: Documents Uploaded, Validated, Classified and Linked to the Correct Claim, AC-059: Coverage, Estimate, Invoice and Financial Findings Are Evidence-Linked and Reviewable, AC-060: Financial Amounts Reproducible From Stored Inputs and Rule Versions, AC-061: Exceptions Can Be Assigned, Dispositioned, Waived and Audited, AC-062: Settlement Approval Follows Authority and Segregation-of-Duties Controls, AC-064: Final Claim Pack Holds Documents, Calculations, Exceptions, Approvals and Payment History, Configurable Approval Authority Limits and Delegation, Authorised Override or Waiver With Recorded Reason (+27 more)

### Community 16 - "Photo Analysis"
Cohesion: 0.11
Nodes (22): App settings, loaded from backend/.env (no extra dependency)., Settings, Extraction / classification eval against the synthetic ground truth (PRD 2.3…, main(), Photo bake-off: run damage analysis on a folder of photos, save box overlays +…, draw_boxes(), Vision CLI for fast prompt/model iteration. python -m app.vision.cli <file>…, image_for_model() (+14 more)

### Community 17 - "Extraction Grounding Checks"
Cohesion: 0.14
Nodes (28): main(), match_rows(), Line, canonical(), confidence(), dates_in(), fuzzy_contains(), kind_of() (+20 more)

### Community 18 - "PRD: Integrations & Roadmap"
Cohesion: 0.09
Nodes (31): AC-063: Payment and Closure Statuses Based on Confirmed Evidence, Claim Status: Payment Processing, Claim Status: Settled, Open Decision: Required Document Formats, Open Decision: Payment Initiation vs External Payment Recording, Open Decision: Approved Pricing Source and Regions, Open Decision: Retention and Compliance Obligations, Open Decision: Service Levels (SLAs) (+23 more)

### Community 19 - "PRD: Review Screens & Data Model"
Cohesion: 0.12
Nodes (31): AI Capability: Policy Clause Retrieval, Claim Data Model and Traceability, Date of Loss, Policy Deductible, Data Entity: Adjuster Report, Data Entity: Claim (Canonical Claim Record), Data Entity: Coverage Assessment, Data Entity: Damage Item (+23 more)

### Community 20 - "Settlement Screen"
Cohesion: 0.10
Nodes (26): todayIso(), APPROVAL_ICON, APPROVAL_TONE, CloseModal(), Closure(), DecideModal(), Decision, Exceptions() (+18 more)

### Community 21 - "PRD: Estimate & Invoice Validation"
Cohesion: 0.11
Nodes (30): AI Capability: Entity Resolution, AI Capability: Exception Detection, Business Rule Catalogue (Configurable Rule Groups), Duplicate Detection (Flag With Evidence, Never Silently Delete), Data Entity: Estimate / Estimate Line, Data Entity: Invoice / Invoice Line, Success Measure: Exception Usefulness, MVP 3 - Cost Review (+22 more)

### Community 22 - "pipeline.py"
Cohesion: 0.21
Nodes (25): new_id(), Document, Job, enqueue(), handler(), In-process job queue on the `jobs` table. Two lanes: cpu (ingest/OCR, rules)…, classify_job(), content_for() (+17 more)

### Community 23 - "Property Claim Review & Settlement Application"
Cohesion: 0.09
Nodes (29): AI Capability: Document Classification, AI Capability: Image Analysis, AI Capability: OCR and Extraction, Cause of Loss, Data Entity: Extraction Result, AI Guardrail: Mandatory Review for Low Confidence, Conflicts, Ambiguity and High Impact, AI Guardrail: No Invented Facts (Explicit Not Found / Needs Review States), AI Guardrail: Segmented Performance Evaluation and Drift Monitoring (+21 more)

### Community 24 - "PRD: Intake & Non-Functional"
Cohesion: 0.10
Nodes (29): API Design Principles, Asynchronous Jobs and Webhooks, Correlation IDs and Trace Context, Open Decision: Intake Channels in Release 1, Desktop-First Responsive Enterprise Web Application, Data Entity: Audit Event, Data Entity: Document, Idempotency Keys (Claim Creation, Document Upload, Payment Initiation) (+21 more)

### Community 25 - "Seed Data & API Tests · test_api_contract.py"
Cohesion: 0.10
Nodes (20): _add_missing_columns(), init_db(), create_all only makes new tables: add new nullable columns to existing SQLite…, client(), _jpeg(), login(), fixture, Contract tests for the endpoints the React screens read: response shapes match… (+12 more)

### Community 26 - "Estimate & Financials Screens"
Cohesion: 0.08
Nodes (25): AdjustmentT, AmountsByStatusT, AuditT, BenchmarkT, CalcInputsT, CalcResultT, CalculationT, CategoryAmountsT (+17 more)

### Community 27 - "Property Claim Review & Settlement Application · AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)"
Cohesion: 0.12
Nodes (24): AC-057: Extracted Data Editable While Machine Output and Evidence Are Retained, AI Capability: Estimate/Invoice Comparison, AI Governance, AI Capability: AI Insights Assistant, AI Output Contract, AI Services (Shared Capabilities, Not an Autonomous Decision-Maker), AI Capability: Summarisation, Evidence Traceability (Source-Linked Findings) (+16 more)

### Community 28 - "Evidence & Initial Review UI"
Cohesion: 0.14
Nodes (20): DocumentView, boxStyle(), Ctx, docOf(), EvidenceDrawer(), EvidenceProvider(), EvidenceReq, SourceButton() (+12 more)

### Community 29 - "PRD: Workflow & Status Model"
Cohesion: 0.13
Nodes (22): AC-055: Create a Claim and Locate It by Claim ID, AC-058: Parallel Stage Processing With Configured Dependencies, Claim ID (Shared Claim Identifier), Assignment-Based Claim-Level Access Scopes, Claim-Level Status Model, Claim Status: Pending Approval, End-to-End Claim Workflow (Nine Steps), Success Measure: Workflow Reliability (+14 more)

### Community 30 - "Documents API"
Cohesion: 0.24
Nodes (20): correct_type(), doc_view(), _file(), get_doc(), _latest_cls(), list_docs(), original(), page_image() (+12 more)

### Community 31 - "Vision Tasks & CLI"
Cohesion: 0.18
Nodes (18): DocContent, extraction_schema(), field_schema(), Document classes (PRD 6) and the fields/tables extracted from each. Field kinds…, _arith(), _cross_checks(), extract(), ground() (+10 more)

### Community 32 - "TypeScript Config"
Cohesion: 0.10
Nodes (19): compilerOptions, isolatedModules, jsx, lib, module, moduleResolution, noEmit, resolveJsonModule (+11 more)

### Community 33 - "PRD: Monetary Calculations"
Cohesion: 0.14
Nodes (20): Actual Cash Value (ACV), Claim Exposure (Current Exposure), Decimal Arithmetic for Financial Values (No Binary Floating-Point), Open Decision: Geography, Currency, Language and Date Conventions, Open Decision: Settlement Methodology and Calculation Order, Depreciation (Recoverable and Non-Recoverable), Deterministic Calculation Service for Money Arithmetic, Financial Adjustments (+12 more)

### Community 34 - "Stage Views & Decisions API"
Cohesion: 0.24
Nodes (18): accept_proposals(), AcceptIn, adjuster_review(), coverage_review(), decision_view(), DecisionIn, decisions_for(), _fields() (+10 more)

### Community 35 - "now()"
Cohesion: 0.14
Nodes (9): now(), Session, Runner, finding_id(), FindingSink, Session, Deterministic rule catalogue (ruleset RS-DEMO-1). Rules turn facts into…, Stable id of the finding a rule raises for (claim, code, key); screens use it… (+1 more)

### Community 36 - "Adjuster & Coverage Screens"
Cohesion: 0.13
Nodes (14): sevColor(), GROUPS, OPTIONS, PhotoEvidence(), ReportSummary(), ReserveCard(), Severity(), show() (+6 more)

### Community 37 - "Claim Intake UI"
Cohesion: 0.15
Nodes (16): Intake, ActionBar(), Tabs(), fileSize(), cleanAmount(), EMPTY, Form, Intake() (+8 more)

### Community 38 - "ui.tsx"
Cohesion: 0.17
Nodes (17): cx(), Drawer(), Kpi(), KPI_TONES, LIVE, Modal(), push(), Ripples() (+9 more)

### Community 39 - "Document Loading & OCR"
Cohesion: 0.23
Nodes (16): group_rows(), load(), load_image(), load_pdf(), _ocr_engine(), ocr_fix(), ocr_items(), open_image() (+8 more)

### Community 40 - "Seed Data & API Tests · claim_data.py"
Cohesion: 0.24
Nodes (12): estimate_totals(), _estimate_v1_lines(), _estimate_v2_lines(), _inv(), InvLine, invoice_total(), leakage(), Line (+4 more)

### Community 41 - "api.ts"
Cohesion: 0.18
Nodes (11): api, ApiError, AuthProvider(), AuthState, Ctx, fetchMe(), useAuth(), useUser() (+3 more)

### Community 42 - "Deterministic Table Parsing"
Cohesion: 0.22
Nodes (13): arith_ok(), _d(), grounded_rows(), parse(), parse_cells(), Deterministic table rows from a document's own text lines (estimate and invoice…, One table row, or None. Layout: code | description | qty | unit | price | total…, A wrapped cell sits directly under the line above (within ~1.3 line heights),… (+5 more)

### Community 43 - "App.tsx · App.tsx"
Cohesion: 0.15
Nodes (11): Adjuster, App(), ClaimLayout, Coverage, Dashboard, Estimate, Financials, Overview (+3 more)

### Community 44 - "PRD: Overview, Risks & Sample"
Cohesion: 0.20
Nodes (14): Bluepond.ai, Internally Consistent End-to-End Sample Claim Before UAT, David Carter (Sample Adjuster), Property Claim Review & Settlement PRD v1.0, Prototype Issue: Estimate Line Items Do Not Sum to the Displayed RCV, Prototype Issue: Leakage Category Exclusivity and Amount Basis, Prototype Issue: Sample UI Dates Must Not Be Used as Real Dates, Nine-Screen Reference UI Board (Figure A1) (+6 more)

### Community 45 - "PRD: Security, RBAC & Audit"
Cohesion: 0.23
Nodes (13): Append-Only Audit Trail, Role-Based Access Control (RBAC), Report: Audit/Export, SET-03: Decision Capture, WRK-06: Activity Timeline, Risk: Sensitive Claim Data Exposure, Auditor / Read-only Reviewer, Claims Handler (+5 more)

### Community 46 - "Image Authenticity Checks"
Cohesion: 0.26
Nodes (11): main(), Path, _gps(), hamming(), _km(), metadata(), phash(), date (+3 more)

### Community 47 - "Ollama Provider"
Cohesion: 0.20
Nodes (6): OllamaProvider, ProviderError, 4 GB GPU: unload every other model so the requested one gets all of the VRAM., main(), Download the openly licensed damage photos used for the photo bake-off and the…, RuntimeError

### Community 48 - "ui.tsx · Dashboard.tsx"
Cohesion: 0.21
Nodes (8): AttentionChips(), KpiTone, Attention(), CLOSED, Dashboard(), greeting(), isOpen(), Pipeline()

### Community 49 - "Adjuster & Coverage Screens · decisions.tsx"
Cohesion: 0.18
Nodes (11): DecisionOption, OUTCOME, OutcomeIcon(), outcomeTone(), StageTitle(), TONE_ON, VarianceGauge(), ReasonModal() (+3 more)

### Community 50 - "Seed Data & API Tests"
Cohesion: 0.35
Nodes (10): completeness(), _days(), duplicate_candidates(), Claim, date, Session, Initial claim review rules (PRD 5.4): FNOL validations, document completeness,…, _refs() (+2 more)

### Community 51 - "ui.tsx · Layout.tsx"
Cohesion: 0.24
Nodes (8): Layout(), NAV, Sidebar(), title(), useActiveRect(), Avatar(), Loading(), DashboardT

### Community 52 - "App.tsx"
Cohesion: 0.28
Nodes (7): ErrorBox(), Field(), AVATAR_TONES, initials(), Login(), safeNext(), DemoUser

### Community 53 - "ui.tsx · ClaimsList.tsx"
Cohesion: 0.25
Nodes (7): ClaimsList, STATUS_TONE, TONE_HEX, ClaimsList(), PRIORITY, SORTS, STATUS_ORDER

### Community 54 - "App.tsx · Placeholder.tsx"
Cohesion: 0.25
Nodes (6): Placeholder, Card(), KV(), PageHeader(), Admin(), HealthT

### Community 55 - "Core Models, DB & Auth · config.py"
Cohesion: 0.48
Nodes (6): calibrate(), image(), interpret(), iou(), main(), Bounding-box convention calibration. Draws shapes at known positions, asks the…

### Community 56 - "Brand Logo"
Cohesion: 0.60
Nodes (4): BRAND, join(), Logo(), PondMark()

### Community 57 - "Sandbox Demo Prep"
Cohesion: 0.50
Nodes (3): ok(), Response, Sandbox only: make the reviewer decisions that come before settlement on the…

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
- **143 isolated node(s):** `ReconFilter`, `Tab`, `DispMode`, `Decision`, `PayStatus` (+138 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **13 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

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
- **Why does `User` connect `Claims API & Stage Sign-off` to `estimate.py`, `Core Models, DB & Auth`, `Adjuster & Coverage Rules · AIOutput`, `models.py`, `Documents API`?**
  _High betweenness centrality (0.015) - this node is a cross-community bridge._
- **Why does `cx()` connect `ui.tsx` to `Claim Workspace & Overview UI`, `Financials.tsx`, `Adjuster & Coverage Screens`, `Claim Intake UI`, `Coverage.tsx`, `Reports.tsx`, `api.ts`, `Review Actions & Documents UI`, `ui.tsx · Dashboard.tsx`, `Adjuster & Coverage Screens · decisions.tsx`, `ui.tsx · Layout.tsx`, `App.tsx`, `Settlement Screen`, `App.tsx · Placeholder.tsx`, `ui.tsx · ClaimsList.tsx`, `Evidence & Initial Review UI`?**
  _High betweenness centrality (0.010) - this node is a cross-community bridge._
- **Why does `Claim` connect `models.py` to `estimate.py`, `Core Models, DB & Auth`, `Adjuster & Coverage Rules`, `Claims API & Stage Sign-off`, `pipeline.py`?**
  _High betweenness centrality (0.007) - this node is a cross-community bridge._