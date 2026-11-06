# Graph Report - prd  (2026-11-06)

## Corpus Check
- Corpus is ~8,322 words - fits in a single context window. You may not need a graph.

## Summary
- 278 nodes · 652 edges · 10 communities
- Extraction: 61% EXTRACTED · 38% INFERRED · 1% AMBIGUOUS · INFERRED: 250 edges (avg confidence: 0.88)
- Token cost: 168,700 input · 0 output

## Community Hubs (Navigation)
- Rules and Exceptions
- Settlement Approval and Audit
- Release Acceptance Gates
- AI Capabilities and Guardrails
- APIs, Integrations and Intake
- Claim Data Model
- Workflow and Claim Statuses
- Open Decisions and Systems
- Monetary Calculations
- PRD Sample Data Issues

## God Nodes (most connected - your core abstractions)
1. `Property Claim Review & Settlement Application` - 21 edges
2. `Screen 2: Claim Intake - Create Claim & Upload Documents` - 21 edges
3. `AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)` - 19 edges
4. `Property Claim Review & Settlement PRD v1.0` - 18 edges
5. `Nine-Screen Reference UI Board (Figure A1)` - 18 edges
6. `Screen 5: Policy & Coverage Review` - 18 edges
7. `Claim Data Model and Traceability` - 18 edges
8. `Screen 9: Settlement Review, Approval and Closure` - 17 edges
9. `Screen 8: Invoices & Financial Validation` - 16 edges
10. `Role-Based Access Control (RBAC)` - 15 edges

## Surprising Connections (you probably didn't know these)
- `Data Entity: Coverage Assessment` --conceptually_related_to--> `Stage Status: Needs Review`  [AMBIGUOUS]
  prd.md → prd.md  _Bridges community 6 → community 5_
- `Claim Exposure (Current Exposure)` --conceptually_related_to--> `Reserve Amount (Adjuster-Recommended Reserve)`  [AMBIGUOUS]
  prd.md → prd.md  _Bridges community 5 → community 8_
- `Product Principle: AI Proposes, Rules Validate, People Decide` --rationale_for--> `AI Services (Shared Capabilities, Not an Autonomous Decision-Maker)`  [INFERRED]
  prd.md → prd.md  _Bridges community 3 → community 2_
- `Product Principle: AI Proposes, Rules Validate, People Decide` --rationale_for--> `Business Rule Catalogue (Configurable Rule Groups)`  [INFERRED]
  prd.md → prd.md  _Bridges community 3 → community 0_
- `COV-05: Coverage Status` --references--> `Human-in-the-Loop (HITL) Review`  [INFERRED]
  prd.md → prd.md  _Bridges community 3 → community 5_

## Hyperedges (group relationships)
- **Nine-Screen End-to-End Claim Workflow (Dashboard Through Settlement and Closure)** — prd_screen_claims_dashboard, prd_screen_claim_intake, prd_screen_claim_workspace, prd_screen_initial_claim_review, prd_screen_policy_coverage_review, prd_screen_adjuster_findings_review, prd_screen_estimate_analysis, prd_screen_invoices_financial_validation, prd_screen_settlement_approval_closure [EXTRACTED 1.00]
- **Settlement Calculation Components (RCV/ACV, Depreciation, Deductible, Prior Payments, Adjustments to Net Settlement)** — prd_rcv, prd_depreciation, prd_acv, prd_deductible, prd_prior_payments, prd_financial_adjustments, prd_net_settlement_consideration, prd_entity_settlement_recommendation [EXTRACTED 1.00]
- **Decision Architecture: AI Proposes, Rules Validate, People Decide** — prd_principle_ai_proposes_rules_validate_people_decide, prd_ai_services, prd_business_rule_catalogue, prd_hitl_review [EXTRACTED 1.00]

## Communities (10 total, 0 thin omitted)

### Community 0 - "Rules and Exceptions"
Cohesion: 0.09
Nodes (36): AC-060: Financial Amounts Reproducible From Stored Inputs and Rule Versions, AC-061: Exceptions Can Be Assigned, Dispositioned, Waived and Audited, AI Capability: Exception Detection, Business Rule Catalogue (Configurable Rule Groups), Calculation Traceability (Reproducible Settlement Amounts), Duplicate Detection (Flag With Evidence, Never Silently Delete), Data Entity: Estimate / Estimate Line, Data Entity: Exception (+28 more)

### Community 1 - "Settlement Approval and Audit"
Cohesion: 0.10
Nodes (36): AC-062: Settlement Approval Follows Authority and Segregation-of-Duties Controls, Configurable Approval Authority Limits and Delegation, Append-Only Audit Trail, Claim Status: Closed, Open Decision: Approval Authority Bands, Delegation and Segregation, Data Entity: Approval, Data Entity: Settlement Recommendation, Success Measure: Settlement Quality (+28 more)

### Community 2 - "Release Acceptance Gates"
Cohesion: 0.08
Nodes (33): AC-055: Create a Claim and Locate It by Claim ID, AC-056: Documents Uploaded, Validated, Classified and Linked to the Correct Claim, AC-057: Extracted Data Editable While Machine Output and Evidence Are Retained, AC-059: Coverage, Estimate, Invoice and Financial Findings Are Evidence-Linked and Reviewable, AC-064: Final Claim Pack Holds Documents, Calculations, Exceptions, Approvals and Payment History, AI Capability: Entity Resolution, AI Capability: Estimate/Invoice Comparison, AI Governance (+25 more)

### Community 3 - "AI Capabilities and Guardrails"
Cohesion: 0.08
Nodes (32): AI Capability: Document Classification, AI Capability: Image Analysis, AI Capability: OCR and Extraction, Cause of Loss, Final Claim Pack, Open Decision: Approved Pricing Source and Regions, Data Entity: Extraction Result, AI Guardrail: Mandatory Review for Low Confidence, Conflicts, Ambiguity and High Impact (+24 more)

### Community 4 - "APIs, Integrations and Intake"
Cohesion: 0.10
Nodes (29): API Design Principles, Asynchronous Jobs and Webhooks, Correlation IDs and Trace Context, Open Decision: Intake Channels in Release 1, Desktop-First Responsive Enterprise Web Application, Data Entity: Audit Event, Data Entity: Document, Idempotency Keys (Claim Creation, Document Upload, Payment Initiation) (+21 more)

### Community 5 - "Claim Data Model"
Cohesion: 0.13
Nodes (28): Claim Data Model and Traceability, Date of Loss, Policy Deductible, Data Entity: Adjuster Report, Data Entity: Claim (Canonical Claim Record), Data Entity: Coverage Assessment, Data Entity: Damage Item, Data Entity: FNOL Record (First Notice of Loss) (+20 more)

### Community 6 - "Workflow and Claim Statuses"
Cohesion: 0.10
Nodes (27): AC-058: Parallel Stage Processing With Configured Dependencies, Authorised Override or Waiver With Recorded Reason, Assignment-Based Claim-Level Access Scopes, Claim-Level Status Model, Claim Status: Payment Processing, Claim Status: Pending Approval, Claim Status: Settled, End-to-End Claim Workflow (Nine Steps) (+19 more)

### Community 7 - "Open Decisions and Systems"
Cohesion: 0.11
Nodes (23): AC-063: Payment and Closure Statuses Based on Confirmed Evidence, Open Decision: Required Document Formats, Open Decision: Payment Initiation vs External Payment Recording, Open Decision: Retention and Compliance Obligations, Open Decision: Service Levels (SLAs), Open Decision: System of Record, Data Entity: Financial Transaction, Claims Management System Integration (+15 more)

### Community 8 - "Monetary Calculations"
Cohesion: 0.14
Nodes (20): Actual Cash Value (ACV), Claim Exposure (Current Exposure), Decimal Arithmetic for Financial Values (No Binary Floating-Point), Open Decision: Geography, Currency, Language and Date Conventions, Open Decision: Settlement Methodology and Calculation Order, Depreciation (Recoverable and Non-Recoverable), Deterministic Calculation Service for Money Arithmetic, Financial Adjustments (+12 more)

### Community 9 - "PRD Sample Data Issues"
Cohesion: 0.20
Nodes (14): Bluepond.ai, Internally Consistent End-to-End Sample Claim Before UAT, David Carter (Sample Adjuster), Property Claim Review & Settlement PRD v1.0, Prototype Issue: Estimate Line Items Do Not Sum to the Displayed RCV, Prototype Issue: Leakage Category Exclusivity and Amount Basis, Prototype Issue: Sample UI Dates Must Not Be Used as Real Dates, Nine-Screen Reference UI Board (Figure A1) (+6 more)

## Ambiguous Edges - Review These
- `End-to-End Claim Workflow (Nine Steps)` → `WRK-02: Stage Tracker`  [AMBIGUOUS]
  prd.md · relation: references
- `Claim-Level Status Model` → `DASH-01: Metric Cards`  [AMBIGUOUS]
  prd.md · relation: references
- `Stage Status: Needs Review` → `Data Entity: Coverage Assessment`  [AMBIGUOUS]
  prd.md · relation: conceptually_related_to
- `Reserve Amount (Adjuster-Recommended Reserve)` → `Claim Exposure (Current Exposure)`  [AMBIGUOUS]
  prd.md · relation: conceptually_related_to

## Knowledge Gaps
- **5 isolated node(s):** `PRD_v1.0.pdf (Source PDF)`, `Bluepond.ai`, `DASH-05: Notifications`, `Riverside Retail LLC (Sample Insured)`, `David Carter (Sample Adjuster)`
  These have ≤1 connection - possible missing edges or undocumented components.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **What is the exact relationship between `End-to-End Claim Workflow (Nine Steps)` and `WRK-02: Stage Tracker`?**
  _Edge tagged AMBIGUOUS (relation: references) - confidence is low._
- **What is the exact relationship between `Claim-Level Status Model` and `DASH-01: Metric Cards`?**
  _Edge tagged AMBIGUOUS (relation: references) - confidence is low._
- **What is the exact relationship between `Stage Status: Needs Review` and `Data Entity: Coverage Assessment`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._
- **What is the exact relationship between `Reserve Amount (Adjuster-Recommended Reserve)` and `Claim Exposure (Current Exposure)`?**
  _Edge tagged AMBIGUOUS (relation: conceptually_related_to) - confidence is low._
- **Why does `Property Claim Review & Settlement PRD v1.0` connect `PRD Sample Data Issues` to `Rules and Exceptions`, `Settlement Approval and Audit`, `Release Acceptance Gates`, `AI Capabilities and Guardrails`, `APIs, Integrations and Intake`, `Claim Data Model`, `Workflow and Claim Statuses`, `Open Decisions and Systems`?**
  _High betweenness centrality (0.250) - this node is a cross-community bridge._
- **Why does `Nine-Screen Reference UI Board (Figure A1)` connect `PRD Sample Data Issues` to `Rules and Exceptions`, `Settlement Approval and Audit`, `APIs, Integrations and Intake`, `Claim Data Model`, `Workflow and Claim Statuses`, `Monetary Calculations`?**
  _High betweenness centrality (0.123) - this node is a cross-community bridge._
- **Why does `End-to-End Claim Workflow (Nine Steps)` connect `Workflow and Claim Statuses` to `Rules and Exceptions`, `Settlement Approval and Audit`, `APIs, Integrations and Intake`, `Claim Data Model`, `PRD Sample Data Issues`?**
  _High betweenness centrality (0.109) - this node is a cross-community bridge._