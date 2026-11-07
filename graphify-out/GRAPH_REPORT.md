# Graph Report - sumaiya_proj  (2026-11-07)

## Corpus Check
- 107 files · ~108,421 words
- Verdict: corpus is large enough that graph structure adds value.

## Summary
- 1545 nodes · 4447 edges · 76 communities (65 shown, 11 thin omitted)
- Extraction: 90% EXTRACTED · 10% INFERRED · 0% AMBIGUOUS · INFERRED: 452 edges (avg confidence: 0.91)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- api/settlement.py
- estimate.py
- Claim Workspace & Overview UI
- Estimate & Financials Screens
- report.py
- ui.tsx
- Property Claim Review & Settlement Application
- App.tsx
- Core Models, DB & Auth
- Frontend Dependencies
- Estimate & Financials Screens · Financials.tsx
- Adjuster & Coverage Rules
- Review Actions & Documents UI
- Adjuster & Coverage Rules · AIOutput
- PRD: Intake & Non-Functional
- Claims API & Stage Sign-off
- models.py
- Seed Data & API Tests
- Settlement Screen
- pipeline.py
- PRD: Integrations & Roadmap
- Extraction Grounding Checks
- PRD: Review Screens & Data Model
- PRD: Settlement, Approval & Closure
- Photo Analysis
- PRD: Monetary Calculations
- Documents API
- Document Loading & OCR
- PRD: Workflow & Status Model
- Adjuster & Coverage Screens
- Coverage.tsx
- Stage Views & Decisions API
- Evidence & Initial Review UI
- TypeScript Config
- PRD: Estimate & Invoice Validation
- now()
- Claim Intake UI
- Seed Data & API Tests · test_api_contract.py
- Seed Data & API Tests · claim_data.py
- Core Models, DB & Auth · test_pipeline.py
- Core Models, DB & Auth · config.py
- Vision Tasks & CLI
- Deterministic Table Parsing
- App.tsx · App.tsx
- PRD: Overview, Risks & Sample
- ui.tsx · Dashboard.tsx
- PRD: Product Scope & HITL
- PRD: Security, RBAC & Audit
- Ollama Provider
- Adjuster & Coverage Screens · decisions.tsx
- Claim Workspace & Overview UI · ClaimLayout.tsx
- Image Authenticity Checks
- App.tsx · auth.tsx
- ui.tsx · ClaimsList.tsx
- Claim Workspace & Overview UI · ClaimTable.tsx
- Brand Logo
- Estimate & Financials Screens · qty()
- Sandbox Demo Prep
- SPA Fallback Route
- App.tsx · ApiError
- Sandbox Photo Upload
- Settlement API & Approvals
- Stage Views & Decisions API · Decimal
- Settlement API & Approvals · get
- Settlement API & Approvals · post
- Settlement API & Approvals · User
- Core Models, DB & Auth · get
- SPA Fallback Route · Request
- Claim Report & Pack
- Demo Snapshot Script · Path

## God Nodes (most connected - your core abstractions)
1. `cx()` - 73 edges
2. `User` - 62 edges
3. `money()` - 40 edges
4. `Document` - 37 edges
5. `ts` - 36 edges
6. `Claim` - 35 edges
7. `AIOutput` - 34 edges
8. `Finding` - 28 edges
9. `vars()` - 27 edges
10. `record()` - 26 edges

## Surprising Connections (you probably didn't know these)
- `doc_counts()` --uses--> `Document`  [INFERRED]
  backend/app/services/workflow.py → backend/app/models.py
- `claim_jobs()` --uses--> `Job`  [INFERRED]
  backend/app/api/claims.py → backend/app/models.py
- `complete_stage()` --uses--> `Job`  [INFERRED]
  backend/app/api/claims.py → backend/app/models.py
- `Runner` --uses--> `Job`  [INFERRED]
  backend/app/services/jobs.py → backend/app/models.py
- `refresh()` --uses--> `Job`  [INFERRED]
  backend/app/services/workflow.py → backend/app/models.py

## Import Cycles
- None detected.

## Hyperedges (group relationships)
- **Decision Architecture: AI Proposes, Rules Validate, People Decide** — prd_principle_ai_proposes_rules_validate_people_decide, prd_ai_services, prd_business_rule_catalogue, prd_hitl_review [EXTRACTED 1.00]
- **Nine-Screen End-to-End Claim Workflow (Dashboard Through Settlement and Closure)** — prd_screen_claims_dashboard, prd_screen_claim_intake, prd_screen_claim_workspace, prd_screen_initial_claim_review, prd_screen_policy_coverage_review, prd_screen_adjuster_findings_review, prd_screen_estimate_analysis, prd_screen_invoices_financial_validation, prd_screen_settlement_approval_closure [EXTRACTED 1.00]
- **Settlement Calculation Components (RCV/ACV, Depreciation, Deductible, Prior Payments, Adjustments to Net Settlement)** — prd_rcv, prd_depreciation, prd_acv, prd_deductible, prd_prior_payments, prd_financial_adjustments, prd_net_settlement_consideration, prd_entity_settlement_recommendation [EXTRACTED 1.00]

## Communities (76 total, 11 thin omitted)

### Community 0 - "api/settlement.py"
Cohesion: 0.08
Nodes (76): Approval, AuditEvent, _amount(), approval_view(), ApprovalIn, by_status(), calc_view(), calculate() (+68 more)

### Community 1 - "estimate.py"
Cohesion: 0.07
Nodes (57): fmt(), Decimal, q(), RS-DEMO-1 money rule: Decimal only, two places, rounded half up. The rounding…, Display text for notes and reports, e.g. $172,052.00 or -$1,500.00. Never…, usd(), Unit-price reference for estimate rate checks (PRD 5.7 EST-04, AC-040). DEMO…, reference_for() (+49 more)

### Community 2 - "Claim Workspace & Overview UI"
Cohesion: 0.07
Nodes (46): Overview, LossType(), foldRulePasses(), isActive(), JOB_LABEL, JobsBanner(), JobsList(), useJobs() (+38 more)

### Community 3 - "Estimate & Financials Screens"
Cohesion: 0.05
Nodes (43): FLAG, COLORS, Discrepancies(), Duplicates(), Estimate(), FlagCard(), flagId(), KIND (+35 more)

### Community 4 - "report.py"
Cohesion: 0.11
Nodes (44): build_pack(), build_report(), _dump(), _h(), money(), Claim, Session, Final claim report (PDF) and claim pack (ZIP) for closure (PRD 5.9, AC-053).… (+36 more)

### Community 5 - "ui.tsx"
Cohesion: 0.07
Nodes (38): Layout(), NAV, Sidebar(), title(), useActiveRect(), BarList(), CountUp(), Donut() (+30 more)

### Community 6 - "Property Claim Review & Settlement Application"
Cohesion: 0.06
Nodes (46): AC-056: Documents Uploaded, Validated, Classified and Linked to the Correct Claim, AC-057: Extracted Data Editable While Machine Output and Evidence Are Retained, AC-059: Coverage, Estimate, Invoice and Financial Findings Are Evidence-Linked and Reviewable, AC-060: Financial Amounts Reproducible From Stored Inputs and Rule Versions, AC-064: Final Claim Pack Holds Documents, Calculations, Exceptions, Approvals and Payment History, AI Capability: Exception Detection, AI Governance, AI Capability: Image Analysis (+38 more)

### Community 7 - "App.tsx"
Cohesion: 0.09
Nodes (37): Placeholder, STAGE_LABEL, Skeleton(), vars(), isDone(), STAGE_PERM, StageBar(), useCanStage() (+29 more)

### Community 8 - "Core Models, DB & Auth"
Cohesion: 0.08
Nodes (34): demo_users(), Login, logout(), me(), BaseModel, get, post, Request (+26 more)

### Community 9 - "Frontend Dependencies"
Cohesion: 0.05
Nodes (41): @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, dependencies, @fontsource/instrument-serif, @fontsource-variable/geist, @fontsource-variable/geist-mono, lucide-react (+33 more)

### Community 10 - "Estimate & Financials Screens · Financials.tsx"
Cohesion: 0.10
Nodes (37): ClaimTable(), CommandPalette(), Item, Amt(), CategoryBreakdown(), FlagChip(), ReadMethod(), Signed() (+29 more)

### Community 11 - "Adjuster & Coverage Rules"
Cohesion: 0.10
Nodes (38): build(), _cats(), compare_cause(), compare_circumstances(), compare_location(), compare_scope(), _gradual_only(), is_pre_existing() (+30 more)

### Community 12 - "Review Actions & Documents UI"
Cohesion: 0.11
Nodes (35): DecisionControl(), COMPARE_LABEL, CompareTable(), DISP_LABEL, DispMode, FieldTable(), FindingActions(), isOpenFinding() (+27 more)

### Community 13 - "Adjuster & Coverage Rules · AIOutput"
Cohesion: 0.13
Nodes (35): initial_review(), insights(), _label(), photos(), BaseModel, get, post, Session (+27 more)

### Community 14 - "PRD: Intake & Non-Functional"
Cohesion: 0.08
Nodes (38): API Design Principles, Asynchronous Jobs and Webhooks, Correlation IDs and Trace Context, Date of Loss, Open Decision: Intake Channels in Release 1, Desktop-First Responsive Enterprise Web Application, Data Entity: Audit Event, Data Entity: Document (+30 more)

### Community 15 - "Claims API & Stage Sign-off"
Cohesion: 0.19
Nodes (35): activity(), audit_view(), c_locked(), claim_jobs(), ClaimIn, ClaimPatch, complete_stage(), create_claim() (+27 more)

### Community 16 - "models.py"
Cohesion: 0.14
Nodes (31): Base, Money, Decimal stored as exact text (SQLite has no decimal type). Never float., Approval, Calculation, Claim, Finding, Page (+23 more)

### Community 17 - "Seed Data & API Tests"
Cohesion: 0.10
Nodes (25): completeness(), _days(), duplicate_candidates(), Claim, date, Session, Initial claim review rules (PRD 5.4): FNOL validations, document completeness,…, _refs() (+17 more)

### Community 18 - "Settlement Screen"
Cohesion: 0.09
Nodes (31): dateTime(), todayIso(), APPROVAL_ICON, APPROVAL_TONE, Approvals(), CloseModal(), Closure(), DecideModal() (+23 more)

### Community 19 - "pipeline.py"
Cohesion: 0.18
Nodes (28): new_id(), Job, Session, User, Append-only audit row (DB triggers reject UPDATE/DELETE). System actions use…, record(), enqueue(), handler() (+20 more)

### Community 20 - "PRD: Integrations & Roadmap"
Cohesion: 0.09
Nodes (31): AC-063: Payment and Closure Statuses Based on Confirmed Evidence, Claim Status: Payment Processing, Claim Status: Settled, Open Decision: Required Document Formats, Open Decision: Payment Initiation vs External Payment Recording, Open Decision: Approved Pricing Source and Regions, Open Decision: Retention and Compliance Obligations, Open Decision: Service Levels (SLAs) (+23 more)

### Community 21 - "Extraction Grounding Checks"
Cohesion: 0.16
Nodes (28): main(), match_rows(), canonical(), confidence(), dates_in(), fuzzy_contains(), kind_of(), _mk() (+20 more)

### Community 22 - "PRD: Review Screens & Data Model"
Cohesion: 0.13
Nodes (29): AI Capability: OCR and Extraction, Claim Data Model and Traceability, Policy Deductible, Data Entity: Adjuster Report, Data Entity: Claim (Canonical Claim Record), Data Entity: Coverage Assessment, Data Entity: Damage Item, Data Entity: Extraction Result (+21 more)

### Community 23 - "PRD: Settlement, Approval & Closure"
Cohesion: 0.13
Nodes (28): AC-061: Exceptions Can Be Assigned, Dispositioned, Waived and Audited, AC-062: Settlement Approval Follows Authority and Segregation-of-Duties Controls, Configurable Approval Authority Limits and Delegation, Authorised Override or Waiver With Recorded Reason, Claim Status: Closed, Open Decision: Approval Authority Bands, Delegation and Segregation, Data Entity: Approval, Data Entity: Exception (+20 more)

### Community 24 - "Photo Analysis"
Cohesion: 0.17
Nodes (20): main(), Photo bake-off: run damage analysis on a folder of photos, save box overlays +…, draw_boxes(), main(), Path, Vision CLI for fast prompt/model iteration. python -m app.vision.cli <file>…, image_for_model(), Downscale an image for a VLM call. Returns JPEG bytes and the size sent. (+12 more)

### Community 25 - "PRD: Monetary Calculations"
Cohesion: 0.12
Nodes (24): Actual Cash Value (ACV), AI Capability: Estimate/Invoice Comparison, Claim Exposure (Current Exposure), Decimal Arithmetic for Financial Values (No Binary Floating-Point), Open Decision: Geography, Currency, Language and Date Conventions, Open Decision: Settlement Methodology and Calculation Order, Depreciation (Recoverable and Non-Recoverable), Deterministic Calculation Service for Money Arithmetic (+16 more)

### Community 26 - "Documents API"
Cohesion: 0.23
Nodes (21): correct_type(), doc_view(), _file(), get_doc(), _latest_cls(), list_docs(), original(), page_image() (+13 more)

### Community 27 - "Document Loading & OCR"
Cohesion: 0.17
Nodes (18): DocContent, group_rows(), Line, load(), load_image(), load_pdf(), _ocr_engine(), ocr_fix() (+10 more)

### Community 28 - "PRD: Workflow & Status Model"
Cohesion: 0.13
Nodes (22): AC-055: Create a Claim and Locate It by Claim ID, AC-058: Parallel Stage Processing With Configured Dependencies, Claim ID (Shared Claim Identifier), Assignment-Based Claim-Level Access Scopes, Claim-Level Status Model, Claim Status: Pending Approval, End-to-End Claim Workflow (Nine Steps), Success Measure: Workflow Reliability (+14 more)

### Community 29 - "Adjuster & Coverage Screens"
Cohesion: 0.12
Nodes (16): sevColor(), Adjuster(), GROUPS, OPTIONS, PhotoEvidence(), ReportSummary(), ReserveCard(), Severity() (+8 more)

### Community 30 - "Coverage.tsx"
Cohesion: 0.10
Nodes (15): ClauseCard(), clauseTitle(), Coverage(), OPTIONS, POLICY, PolicySummary(), RELEVANCE, SHORT_CATEGORY (+7 more)

### Community 31 - "Stage Views & Decisions API"
Cohesion: 0.23
Nodes (19): adjuster_review(), coverage_review(), decision_view(), DecisionIn, decisions_for(), _fields(), _findings(), BaseModel (+11 more)

### Community 32 - "Evidence & Initial Review UI"
Cohesion: 0.18
Nodes (16): api, boxStyle(), Ctx, docOf(), EvidenceDrawer(), EvidenceReq, SourceButton(), uniq() (+8 more)

### Community 33 - "TypeScript Config"
Cohesion: 0.10
Nodes (19): compilerOptions, isolatedModules, jsx, lib, module, moduleResolution, noEmit, resolveJsonModule (+11 more)

### Community 34 - "PRD: Estimate & Invoice Validation"
Cohesion: 0.17
Nodes (20): AI Capability: Entity Resolution, Duplicate Detection (Flag With Evidence, Never Silently Delete), Data Entity: Estimate / Estimate Line, Data Entity: Invoice / Invoice Line, MVP 3 - Cost Review, Potential Leakage, EST-01: Estimate Extraction, EST-02: Version Management (+12 more)

### Community 35 - "now()"
Cohesion: 0.14
Nodes (9): now(), Session, Runner, finding_id(), FindingSink, Session, Deterministic rule catalogue (ruleset RS-DEMO-1). Rules turn facts into…, Stable id of the finding a rule raises for (claim, code, key); screens use it… (+1 more)

### Community 36 - "Claim Intake UI"
Cohesion: 0.15
Nodes (16): Dropzone(), ActionBar(), Tabs(), fileSize(), cleanAmount(), EMPTY, Form, Intake() (+8 more)

### Community 37 - "Seed Data & API Tests · test_api_contract.py"
Cohesion: 0.13
Nodes (13): _cross_checks(), Consistency rules between fields of one document. They never change a value…, client(), _jpeg(), login(), fixture, Contract tests for the endpoints the React screens read: response shapes match…, Regression: numpy booleans in the photo quality check made every photo ingest… (+5 more)

### Community 38 - "Seed Data & API Tests · claim_data.py"
Cohesion: 0.24
Nodes (12): estimate_totals(), _estimate_v1_lines(), _estimate_v2_lines(), _inv(), InvLine, invoice_total(), leakage(), Line (+4 more)

### Community 39 - "Core Models, DB & Auth · test_pipeline.py"
Cohesion: 0.18
Nodes (11): _add_missing_columns(), init_db(), create_all only makes new tables: add new nullable columns to existing SQLite…, Isolated copy of the app for UI checks and model runs, without touching the…, client(), drain(), fake_chat_json(), login() (+3 more)

### Community 40 - "Core Models, DB & Auth · config.py"
Cohesion: 0.18
Nodes (9): App settings, loaded from backend/.env (no extra dependency)., Settings, calibrate(), image(), interpret(), iou(), main(), Bounding-box convention calibration. Draws shapes at known positions, asks the… (+1 more)

### Community 41 - "Vision Tasks & CLI"
Cohesion: 0.22
Nodes (12): Extraction / classification eval against the synthetic ground truth (PRD 2.3…, extraction_schema(), field_schema(), extract(), _groups(), _prompt(), Field + table extraction with cited line ids, then deterministic grounding of…, Re-extract critical fields with a different model; agreement raises trust,… (+4 more)

### Community 42 - "Deterministic Table Parsing"
Cohesion: 0.22
Nodes (13): arith_ok(), _d(), grounded_rows(), parse(), parse_cells(), Deterministic table rows from a document's own text lines (estimate and invoice…, One table row, or None. Layout: code | description | qty | unit | price | total…, A wrapped cell sits directly under the line above (within ~1.3 line heights),… (+5 more)

### Community 43 - "App.tsx · App.tsx"
Cohesion: 0.15
Nodes (12): Adjuster, App(), Coverage, Documents, DocumentView, Estimate, Financials, InitialReview (+4 more)

### Community 44 - "PRD: Overview, Risks & Sample"
Cohesion: 0.20
Nodes (14): Bluepond.ai, Internally Consistent End-to-End Sample Claim Before UAT, David Carter (Sample Adjuster), Property Claim Review & Settlement PRD v1.0, Prototype Issue: Estimate Line Items Do Not Sum to the Displayed RCV, Prototype Issue: Leakage Category Exclusivity and Amount Basis, Prototype Issue: Sample UI Dates Must Not Be Used as Real Dates, Nine-Screen Reference UI Board (Figure A1) (+6 more)

### Community 45 - "ui.tsx · Dashboard.tsx"
Cohesion: 0.19
Nodes (9): Dashboard, Kpi(), KpiTone, Attention(), CLOSED, Dashboard(), greeting(), isOpen() (+1 more)

### Community 46 - "PRD: Product Scope & HITL"
Cohesion: 0.15
Nodes (13): AI Capability: Document Classification, AI Guardrail: Segmented Performance Evaluation and Drift Monitoring, Document AI / OCR Service, Success Measure: Document Classification Quality, Success Measure: Extraction Quality, Success Measure: Review Productivity, Report: AI Quality, Report: Claims Operations Dashboard (+5 more)

### Community 47 - "PRD: Security, RBAC & Audit"
Cohesion: 0.23
Nodes (13): Append-Only Audit Trail, Role-Based Access Control (RBAC), Report: Audit/Export, SET-03: Decision Capture, WRK-06: Activity Timeline, Risk: Sensitive Claim Data Exposure, Auditor / Read-only Reviewer, Claims Handler (+5 more)

### Community 48 - "Ollama Provider"
Cohesion: 0.20
Nodes (6): OllamaProvider, ProviderError, 4 GB GPU: unload every other model so the requested one gets all of the VRAM., main(), Download the openly licensed damage photos used for the photo bake-off and the…, RuntimeError

### Community 49 - "Adjuster & Coverage Screens · decisions.tsx"
Cohesion: 0.18
Nodes (11): DecisionOption, OUTCOME, OutcomeIcon(), outcomeTone(), StageTitle(), TONE_ON, VarianceGauge(), ReasonModal() (+3 more)

### Community 50 - "Claim Workspace & Overview UI · ClaimLayout.tsx"
Cohesion: 0.18
Nodes (5): ClaimLayout, EvidenceProvider(), ClaimCtx, TabKey, InsightT

### Community 51 - "Image Authenticity Checks"
Cohesion: 0.27
Nodes (9): _gps(), hamming(), _km(), metadata(), phash(), date, quality(), Photo metadata and quality signals (no model). Authenticity signals are review… (+1 more)

### Community 52 - "App.tsx · auth.tsx"
Cohesion: 0.27
Nodes (9): Protected(), AuthProvider(), AuthState, Ctx, fetchMe(), useAuth(), useUser(), ClaimsList() (+1 more)

### Community 53 - "ui.tsx · ClaimsList.tsx"
Cohesion: 0.22
Nodes (8): ClaimsList, PageHeader(), STATUS_TONE, TONE_HEX, PRIORITY, SORTS, STATUS_ORDER, StatusChip()

### Community 54 - "Claim Workspace & Overview UI · ClaimTable.tsx"
Cohesion: 0.29
Nodes (6): AttentionChips(), LOSS_ICONS, STAGE_ORDER, StageMini(), ClaimCard, ClaimDetail

### Community 55 - "Brand Logo"
Cohesion: 0.60
Nodes (4): BRAND, join(), Logo(), PondMark()

### Community 56 - "Estimate & Financials Screens · qty()"
Cohesion: 0.50
Nodes (5): Changes(), changeText(), LineMini(), LinesTable(), qty()

### Community 57 - "Sandbox Demo Prep"
Cohesion: 0.50
Nodes (3): ok(), Response, Sandbox only: make the reviewer decisions that come before settlement on the…

### Community 58 - "SPA Fallback Route"
Cohesion: 0.67
Nodes (3): api_route, spa(), Request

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
- **141 isolated node(s):** `Item`, `TabDef`, `ToastT`, `Variant`, `ClaimCtx` (+136 more)
  These have ≤1 connection - possible missing edges or undocumented components.
- **11 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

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
- **Why does `User` connect `Claims API & Stage Sign-off` to `estimate.py`, `Core Models, DB & Auth`, `Adjuster & Coverage Rules · AIOutput`, `models.py`, `pipeline.py`, `Documents API`, `Stage Views & Decisions API`?**
  _High betweenness centrality (0.013) - this node is a cross-community bridge._
- **Why does `AIOutput` connect `Adjuster & Coverage Rules · AIOutput` to `Core Models, DB & Auth`, `Adjuster & Coverage Rules`, `Claims API & Stage Sign-off`, `models.py`, `pipeline.py`, `Documents API`?**
  _High betweenness centrality (0.007) - this node is a cross-community bridge._
- **Why does `OllamaProvider` connect `Ollama Provider` to `Core Models, DB & Auth · config.py`?**
  _High betweenness centrality (0.006) - this node is a cross-community bridge._