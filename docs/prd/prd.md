# Property Claim Review & Settlement — PRD v1.0 (text extract)

> Extracted from docs/source/PRD_v1.0.pdf. Page tags [pN] match the PDF pages. Reference UI images: docs/reference/.

## [p1]
PRODUCT REQUIREMENTS
DOCUMENT
Property Claim Review & Settlement
End-to-end workflow application for property claim intake, document intelligence,
coverage review, estimate and invoice analysis, financial validation, settlement approval
and closure.
BLUEPOND.AI | PRODUCT SPECIFICATION
Reference UI concept supplied for this PRD. All displayed claim values and identities are illustrative.
VERSION 1.0 | DRAFT FOR PRODUCT & ENGINEERING REVIEW | 06 NOVEMBER 2026
Confidential product proposal. Carrier-specific coverage rules, calculation methodology and approval authorities require business
approval.

## [p2]
Document map
Section
Contents
1
Executive summary and product vision
2
Goals, non-goals and success measures
3
Users, roles and permissions
4
End-to-end workflow and state model
5
Screen-by-screen functional requirements
5.1
Claims Dashboard (Home)
5.2
Claim Intake - Create Claim & Upload Documents
5.3
Claim Workspace - Workflow Overview
5.4
Initial Claim Review
5.5
Policy & Coverage Review
5.6
Adjuster Findings Review
5.7
Estimate Analysis
5.8
Invoices & Financial Validation
5.9
Settlement Review, Approval and Closure
6
AI and intelligent automation requirements
7
Business rules and financial calculation controls
8
Data model and traceability
9
Integrations and API requirements
10
Security, privacy and audit
11
Non-functional requirements
12
Reporting and operational analytics
13
MVP scope and delivery approach
14
Acceptance strategy, risks and open decisions
Appendix A
Reference UI image and example data notes
Appendix B
Glossary

## [p3]
1. Executive summary and product vision
Property Claim Review & Settlement is a single claims intelligence workspace intended to support a property claim
from First Notice of Loss (FNOL) through review, settlement approval, payment tracking and closure. The application
combines document ingestion, structured extraction, deterministic validation rules, AI-assisted comparison and
human review in one claim-centred workflow.
The nine-screen reference board defines the intended primary user experience: an operational dashboard, claim
intake, a claim workspace, five analysis/review areas and a settlement/closure screen. This PRD expands those screens
into functional requirements, workflow behaviour, data expectations, quality controls and implementation
boundaries.
Product principle AI proposes, rules validate, people decide. AI findings must be explainable and traceable; coverage
decisions, material financial adjustments and settlement approvals remain governed by authorised users and configured
business rules.
1.1 Product vision
Give claims teams a clear, auditable view of every claim, reduce repetitive document handling, surface material
inconsistencies earlier and produce a defensible settlement recommendation supported by source evidence.
1.2 Product description
-
A unified claim record with a shared Claim ID across all stages.
-
Document intake through manual upload and, where integrated, email/API channels.
-
Classification and extraction for FNOL, policy, adjuster reports, estimates, invoices, photographs and supporting
reports.
-
Coverage, scope, estimate, invoice and financial checks using configurable rules and approved reference data.
-
Exception management with Human-in-the-Loop (HITL) review, resolution history and approval controls.
-
A settlement recommendation and a final claim pack with evidence, calculations, approvals and payment status.
1.3 Product assumptions
Assumption
Definition
Application type
Responsive browser-based enterprise application; desktop-first
workflow with tablet support.
Currency
The mockup uses USD. Multi-currency support is a
configuration decision.
Sample claim
CLM-78452 / Riverside Retail LLC is mock data only.
Systems of record
Existing policy, claim and payment platforms may remain
authoritative. Integration boundaries must be confirmed.
AI scope
AI supports classification, extraction, summarisation and
anomaly identification; deterministic rules govern calculations
and workflow gates.
Human authority
Only appropriately permissioned users can confirm coverage,
approve settlement or close a claim.

## [p4]
2. Goals, non-goals and success measures
2.1 Goals
-
Reduce manual document sorting and re-keying.
-
Improve completeness and consistency of claim file information.
-
Identify estimate and invoice discrepancies with evidence and potential financial impact.
-
Make policy and financial calculations transparent and reproducible.
-
Provide a single view of status, blockers, exceptions, approvals and next actions.
-
Create an audit-ready record of machine and human decisions.
2.2 Non-goals for the initial release
-
Autonomously accepting, denying or legally determining coverage.
-
Replacing a licensed adjuster, engineer or other qualified specialist.
-
Automatically accusing a claimant, contractor or vendor of fraud based on anomaly scores.
-
Guaranteeing repair pricing without an approved pricing source and regional context.
-
Replacing the carrier payment platform or policy administration system unless explicitly included in integration
scope.
-
Inferring cause of loss or engineering conclusions from photographs alone.
2.3 Proposed success measures
Measure
Definition / measurement
Intake cycle time
Median time from claim creation to initial data-ready status.
Extraction quality
Field-level precision/recall measured against reviewed test
documents.
Document classification quality
Correct classification rate by document type.
Review productivity
Median examiner time per claim and per exception.
Exception usefulness
Reviewer-confirmed precision of flagged discrepancies.
Traceability coverage
Percentage of material findings and calculations linked to
source evidence.
Workflow reliability
Successful processing-job rate, retry rate and unresolved job
failures.
Settlement quality
Percentage of settlements requiring post-approval correction;
monitored, not optimised in isolation.
Targets should be baselined using representative historical claims before numeric SLAs or quality thresholds are committed.
3. Users, roles and permissions
Role
Core permissions
Claims Handler
Create claims; upload documents; correct intake data; view
status; request missing information.
Claims Adjuster
Review damage findings, photos, repair scope and reserves; add
or correct assessment details.
Claims Examiner
Review coverage, estimates, invoices, exceptions and financial
calculations; recommend settlement.

## [p5]
Role
Core permissions
Finance Reviewer
Validate invoices, payments, taxes, financial adjustments and
settlement arithmetic.
Claims Manager / Approver
Approve, reject or return recommendations within assigned
authority; oversee workload and exceptions.
Administrator
Manage users, roles, configurable rules, workflow settings,
integrations and reference data.
Auditor / Read-only Reviewer
View claim data, evidence, decision history and reports without
changing business records.
3.1 Access control requirements
-
Enforce role-based access control (RBAC) at page, record and action level.
-
Support assignment-based access so users see claims permitted by team, region, business unit or claim ownership.
-
Separate submitter, reviewer and approver permissions where segregation of duties is required.
-
Restrict sensitive claimant, payment and policy information to authorised roles.
-
Record denied access to sensitive or restricted records where required by the organisation.
-
Support configurable approval authority limits and delegation rules.
4. End-to-end workflow and state model
Step
Screen / stage
Purpose
1
Claims Dashboard
Portfolio overview, queues, workload and
navigation.
2
Claim Intake
Create claim, capture FNOL metadata and
upload supporting documents.
3
Claim Workspace
View claim summary, workflow progress,
current status, exceptions and next action.
4
Initial Claim Review
Validate FNOL data, completeness,
duplicates and contradictions.
5
Policy & Coverage Review
Extract policy terms and prepare a sourced
coverage assessment.
6
Adjuster Findings Review
Structure damage findings, photographs,
scope and reserves.
7
Estimate Analysis
Review estimate versions and line items for
scope, quantity, pricing and duplication.
8
Invoices & Financial Validation
Reconcile invoices, identify potential leakage
and consolidate claim financials.
9
Settlement Review, Approval and Closure
Prepare recommendation, capture approval,
verify payment status and close.
4.1 Workflow orchestration
The workflow engine must support stage-level statuses and dependency-aware execution. It must not force all
processing into a single sequential chain where independent documents can be analysed in parallel. For example,
policy analysis can begin when a policy is available, and estimate analysis can begin when the estimate is available,
even if adjuster review is still underway. Settlement readiness is evaluated against configured mandatory gates.

## [p6]
4.2 Stage statuses
Status
Meaning
Not Started
No work has begun for the stage.
Queued
Eligible for processing but waiting for a worker or dependency.
In Progress
A user or processing job is actively working on the stage.
Needs Review
A human decision or correction is required.
Blocked
A required input, approval or dependency is missing.
Completed
Required activities and checks for the stage are satisfied.
Failed
Processing failed and requires retry or investigation.
Waived
An authorised user waived a configured requirement with a
reason.
4.3 Claim-level statuses
Claim status
Meaning
New
Claim record created; intake not yet submitted.
Intake Processing
Documents and initial data are being processed.
In Review
One or more review stages are active.
Pending Information
Waiting for claimant, vendor, adjuster or external source.
Pending Approval
Settlement recommendation is awaiting an authorised decision.
Approved
Required settlement approval has been recorded.
Payment Processing
Payment request has been sent; completion not yet confirmed.
Settled
Payment completion has been confirmed according to
configured rules.
On Hold
Claim is paused with a documented reason.
Closed
Closure checks are satisfied and claim is locked according to
policy.
Status distinction A claim may be in review while individual stages have different statuses. Claim-level status is
derived from workflow rules; it must not be inferred from a single stage or a screenshot badge.
5. Screen-by-screen functional requirements
The screens below follow the nine panels in the supplied reference image. The image labels are retained as navigation
names for traceability. Functional details refine the visual concept and are not limited to the exact sample values
shown.

## [p7]
5.1 Screen 1 - Claims Dashboard (Home)
Reference 01 - Claims Dashboard (Home)
Purpose: Provide claims operations users with a portfolio-level snapshot, work queues and a fast route into a claim
record.
UI components and behaviour
-
Metric cards: Total Claims, New Claims, In Progress, Pending Review, Exceptions, Awaiting Approval, Settled
Claims and Closed Claims. Cards must be clickable and apply the corresponding filter to the claims list.
-
Recent Claims table: Claim ID, Insured Name, Loss Type, Loss Date, Claim Amount, Status and an Open action.
-
Global navigation: Dashboard, Claims, Claim Intake, Claim Workbench, Reports and Administration. Navigation
items are permission-aware.
-
Global shell: product identity, breadcrumbs or page title, notifications, current-user menu and sign-out.
-
Search and filters: claim ID, policy number, insured name, loss type, date range, status, assigned owner and
exception state.
-
Dashboard refresh: data freshness timestamp and refresh action; metrics must reflect the same defined filters and
reporting scope.
ID
Requirement
Expected behaviour
Priority
DASH-01
Metric cards
Display counts from the claims
service, support
loading/empty/error states and
navigate to a filtered claim list.
Must
DASH-02
Recent claims
Show the most recently updated
or configured priority claims
with stable sorting and
pagination.
Must

## [p8]
ID
Requirement
Expected behaviour
Priority
DASH-03
Search and filters
Support combined filters and
preserve applied filters when
opening and returning from a
claim.
Must
DASH-04
Operational queues
Expose pending review,
approval and exception work
queues based on user access.
Should
DASH-05
Notifications
Display relevant assignment,
exception and approval
notifications.
Should
DASH-06
Role-aware navigation
Hide or disable destinations and
actions unavailable to the
signed-in role.
Must
ID
Acceptance criterion
AC-001
Each KPI count matches the source query for the displayed date
range and access scope.
AC-002
Selecting a KPI opens the claims list with the corresponding
filter applied.
AC-003
A user can search by Claim ID and open the matching claim
record.
AC-004
The recent-claims table shows status, owner and last-updated
time consistently.
AC-005
Empty, loading and service-error states are shown without
misleading zero values.
AC-006
Users cannot discover or open claims outside their permissions.

## [p9]
5.2 Screen 2 - Claim Intake: Create Claim & Upload Documents
Reference 02 - Claim Intake
Purpose: Create the central claim record, capture essential loss information and register the source documents
required for analysis.
Intake modes
Mode
Expected behaviour
Create New Claim
Manual entry of claim and policy reference information.
Email Intake
Receive documents from a configured mailbox; match to an
existing claim or create a pending intake.
API Intake
Accept claim and document metadata from an external system
through an authenticated API.
Bulk Upload
Upload multiple files or claim packages with a manifest or
matching key.
Claim fields
Field
Requirement
Policy Number
Required when available; validate format and optionally verify
against policy system.
Insured Name
Required; normalise whitespace but preserve source text.
Property Address
Capture address lines, city, state/province, postal code and country.

## [p10]
Field
Requirement
Date of Loss
Required; validate date format and configurable date rules.
Loss Type
Controlled vocabulary, e.g. water, fire, wind, hail, theft, other.
Cause of Loss
Free text plus optional controlled cause code; do not infer as
confirmed at intake.
Claimant / Contact
Name, email and phone where permitted and required.
Reported Claim Amount
Optional numeric amount, currency and source.
Description of Loss
Narrative of reported event and damage.
Document upload requirements
-
Accept configured formats such as PDF, DOCX, XLSX, CSV, JPG, JPEG, PNG and TIFF. ZIP or other archive formats
must be explicitly enabled and scanned before processing.
-
Support drag-and-drop and browse-to-upload, multi-file selection and visible upload progress.
-
Display filename, file type, size, upload timestamp, uploader, classification, processing status and validation
outcome.
-
Retain the original file in secure storage; extracted or transformed copies must not overwrite it.
-
Run file type validation, malware scanning, checksum generation and duplicate detection before downstream
processing.
-
Allow a user to correct document type and claim association; retain the original machine classification and
correction audit.
ID
Requirement
Expected behaviour
Priority
INT-01
Create claim
Generate or receive a unique
Claim ID and persist required
claim metadata.
Must
INT-02
Draft and submit
Allow save as draft; submit
triggers configured validation
and workflow creation.
Must
INT-03
Upload files
Support multi-file upload,
progress, cancellation where
safe and retry for failed
transfers.
Must
INT-04
Classify documents
Assign a proposed document
type and classification
confidence; route low-
confidence results to review.
Must
INT-05
Duplicate detection
Compare checksum and
configurable metadata/content
signals; flag likely duplicates
without silently deleting.
Must
INT-06
Intake channel
Record source channel, source
reference and received
timestamp for each intake.
Should
INT-07
Bulk intake
Provide per-record outcome
report for partial success and
failure.
Could

## [p11]
ID
Acceptance criterion
AC-007
A claim can be saved as draft and resumed without losing
entered values or uploaded file associations.
AC-008
Submitting intake creates exactly one claim record for the
submitted request; retries must be idempotent.
AC-009
Every uploaded file has a unique document ID and is linked to a
claim or a pending-intake queue.
AC-010
Unsupported, corrupt or rejected files show a clear reason and
do not enter analysis processing.
AC-011
Duplicate candidates are flagged with the matching evidence
and reviewer action.
AC-012
A user can correct an incorrect document type or claim match
and the change is auditable.
5.3 Screen 3 - Claim Workspace: Workflow Overview
Reference 03 - Claim Workspace / Workflow Overview
Purpose: Act as the central workbench for an individual claim. It should show the claim identity, financial snapshot,
stage progress, outstanding issues and the next recommended user action.
Workspace layout
-
Claim header: Claim ID, insured name, policy number, loss type, loss date, reported date, current status, assigned
team/owner and priority.

## [p12]
-
Workflow tracker: the eight review/settlement stages with per-stage status, completion timestamp and blocker
indicator. Selecting a stage opens its screen.
-
Claim summary card: reported amount, current exposure, document count, open exception count and assignment
information.
-
Next Action panel: one primary task derived from workflow state, such as Complete Initial Claim Review, Resolve
Coverage Question or Submit Settlement Recommendation.
-
AI Insights entry point: opens a contextual panel of sourced observations, not a free-standing untraceable chatbot.
-
Activity and evidence: recent events, comments, document links and stage-level results.
ID
Requirement
Expected behaviour
Priority
WRK-01
Claim header
Display canonical claim and
policy fields from the claim
record; show source-of-truth
indicators when relevant.
Must
WRK-02
Stage tracker
Show all stages with status,
progress and accessible
navigation.
Must
WRK-03
Next action
Derive a single primary next
action from configured
workflow rules and unresolved
dependencies.
Must
WRK-04
Summary metrics
Display reported amount,
current exposure, documents
and open exceptions with drill-
down.
Must
WRK-05
AI insights
Provide contextual, cited
findings and link each insight to
source evidence and originating
stage.
Should
WRK-06
Activity timeline
Record intake, processing, edits,
reviews, assignments, approvals
and payments chronologically.
Must
ID
Acceptance criterion
AC-013
All nine navigation destinations are reachable from the global
shell or claim workspace according to permissions.
AC-014
Stage status updates after successful processing or a human
review action.
AC-015
Selecting a stage opens the correct claim-specific context
without losing the current Claim ID.
AC-016
Next Action changes when its underlying task is completed or
blocked.
AC-017
Claim summary numbers reconcile to their defined data source
and display an as-of timestamp.
AC-018
Every AI insight links to one or more source documents, pages
or structured records.

## [p13]
5.4 Screen 4 - Initial Claim Review
Reference 04 - Initial Claim Review
Purpose: Validate the information captured at FNOL, assess intake completeness and expose contradictions or missing
items before deeper review.
Tabs and content
-
FNOL Details: editable extracted fields with original value, corrected value, source and confidence.
-
Validations: policy number format, date sequence, insured/policy match, loss type, property address and duplicate
claim checks.
-
Document Completeness: required document checklist by claim type, received/missing state and requested-from
party.
-
AI Summary: concise summary of reported event and damage, with evidence references and uncertainty labels.
Validation examples
Validation
Expected behaviour
Missing loss date
Blocking or non-blocking according to configured intake policy;
require resolution or authorised waiver.
Policy/insured mismatch
Flag mismatch and show compared source values; do not silently
overwrite either value.
Loss date outside policy term
Create a coverage-review issue; initial review should not make a
final coverage decision.
Possible duplicate claim
Show candidate claim IDs and match reasons; reviewer confirms or
dismisses.
Missing adjuster report
Show as pending if expected at this stage; request document when
configured.
Low extraction confidence
Highlight field and provide source location for manual correction.

## [p14]
ID
Requirement
Expected behaviour
Priority
ICR-01
FNOL extraction review
Display extracted FNOL fields
with source, confidence and edit
history.
Must
ICR-02
Validation execution
Run deterministic checks and
return pass, warning, fail or not-
applicable outcomes.
Must
ICR-03
Document checklist
Evaluate required documents
based on loss type, property type
and configured workflow.
Must
ICR-04
Duplicate candidates
Provide evidence-backed
duplicate candidates and human
disposition.
Should
ICR-05
AI summary
Generate concise summary
grounded in extracted FNOL and
linked documents.
Should
ICR-06
Proceed gate
Allow progression only when
blocking rules are resolved or
validly waived.
Must
ID
Acceptance criterion
AC-019
Every displayed extracted field identifies its source document
and page or structured source.
AC-020
A user can correct an extracted value while preserving the
original machine value.
AC-021
Validation results distinguish blocking errors from warnings.
AC-022
Possible duplicates require human confirmation before merge
or closure.
AC-023
Document completeness reflects required documents for the
configured claim context.
AC-024
Proceeding with an unresolved blocker is prevented unless an
authorised override is recorded with a reason.

## [p15]
5.5 Screen 5 - Policy & Coverage Review
Reference 05 - Policy & Coverage Review
Purpose: Present policy information and a structured, evidence-linked coverage assessment for the reported loss and
individual damage items.
Tabs and data elements
Tab
Content
Policy Summary
Policy number, named insured, policy term, property type,
coverage type, limits, deductible and endorsements.
Coverage Validation
Damaged item, proposed coverage category, status, applicable
limit/sub-limit and reviewer notes.
Exclusions & Endorsements
Relevant clause text, clause type, effective dates and
applicability review.
Source Document
Policy PDF viewer with page navigation and highlighted
evidence spans.
Coverage evaluation rules
-
Check policy effective and expiration dates against the date of loss, including time-zone and date-boundary rules
where relevant.
-
Verify insured party, insured location and property identifiers against claim intake.
-
Map each damage or expense item to a candidate coverage category and applicable wording.
-
Consider deductibles, limits, sub-limits, endorsements, waiting periods and exclusions.
-
Display a coverage result as Covered, Not Covered, Needs Review or Not Applicable; status must include rationale
and reviewer ownership.
-
Provide policy clause citation, page number, extracted clause and the basis for the proposed interpretation.

## [p16]
-
Route ambiguous clauses, conflicting endorsements and low-confidence extraction to an authorised coverage
reviewer.
ID
Requirement
Expected behaviour
Priority
COV-01
Policy extraction
Extract policy identity, term, risk
location, coverage, limits,
deductible and endorsements.
Must
COV-02
Term verification
Compare date of loss with
effective and expiration dates.
Must
COV-03
Damage-to-coverage mapping
Map each damage/expense item
to a proposed coverage category
and policy wording.
Must
COV-04
Exclusion review
Identify potentially relevant
exclusions and endorsements
with source evidence.
Must
COV-05
Coverage status
Record proposed status,
confidence, rationale and
human decision separately.
Must
COV-06
Policy viewer
Open source policy at cited page
and highlight supporting text
where technically supported.
Should
COV-07
Override and rationale
Allow authorised user to change
the status with reason and
supporting note.
Must
ID
Acceptance criterion
AC-025
Policy terms and all monetary limits show the source document
and relevant page.
AC-026
Date-of-loss validation uses the claim date and configured policy
term rules.
AC-027
Every damage item has a coverage status or an explicit not-yet-
reviewed state.
AC-028
AI interpretation is presented as a recommendation, not a
binding coverage decision.
AC-029
The reviewer can record a decision, rationale, reviewer identity
and timestamp.
AC-030
Changes to a coverage determination trigger recalculation or re-
review of dependent settlement outputs.

## [p17]
5.6 Screen 6 - Adjuster Findings Review
Reference 06 - Adjuster Findings Review
Purpose: Structure the adjuster report, damage inventory, supporting photographs and recommended reserve, then
compare them with the original FNOL.
Extracted report fields
-
Adjuster name and organisation.
-
Inspection date and inspection method.
-
Confirmed or proposed cause of loss.
-
Damage scope and affected building components.
-
Observed damage, pre-existing damage and items requiring further investigation.
-
Recommended repair scope and reserve amount.
-
Photograph references and location/room/component labels.
-
Assumptions, limitations and recommendations.
Comparison panel
The FNOL vs Adjuster comparison must identify matches, additions, omissions and contradictions across cause of loss,
damage scope, property location and reported circumstances. Example outcomes include Cause of Loss - Matches;
Damage Scope - Expanded; Location - Matches; Exceptions - Matches. Each outcome must be linked to the relevant
FNOL and adjuster source.
ID
Requirement
Expected behaviour
Priority
ADJ-01
Report extraction
Extract adjuster identity,
inspection date, cause, scope,
reserve and recommendations.
Must

## [p18]
ID
Requirement
Expected behaviour
Priority
ADJ-02
Damage inventory
Create structured damage items
by component, room/location,
damage type and severity where
available.
Must
ADJ-03
Photo association
Link images to claim and, where
possible, a damage item or
location.
Should
ADJ-04
FNOL comparison
Compare reported cause, scope,
location and damage against
adjuster findings.
Must
ADJ-05
Reserve review
Capture reserve amount,
currency, basis and date; flag
configured variance conditions.
Must
ADJ-06
Evidence gaps
Identify unsupported
statements, missing photographs
and contradictory evidence.
Should
ADJ-07
Human correction
Allow authorised users to
correct findings and preserve
original extraction.
Must
ID
Acceptance criterion
AC-031
Every structured damage item is linked to the adjuster source
and page/photo evidence.
AC-032
The comparison distinguishes exact match, expanded scope,
missing item and contradiction.
AC-033
Reserve amount is displayed with currency and source; it is not
treated as an approved settlement amount.
AC-034
Pre-existing or unrelated damage is flagged for review, not
automatically excluded.
AC-035
A reviewer can mark observations as confirmed, rejected or
requiring additional evidence.

## [p19]
5.7 Screen 7 - Estimate Analysis
Reference 07 - Estimate Analysis
Purpose: Review contractor or adjuster estimates at line-item level, compare versions and surface quantity, pricing,
duplication, labour and scope concerns.
Estimate header and summary
-
Estimate ID, vendor/author, estimate version, estimate date, source document and status.
-
Summary values: Replacement Cost Value (RCV), depreciation, Actual Cash Value (ACV), taxes, overhead/profit and
potential variance.
-
Version selector and compare-with selector for multiple estimates or revisions.
-
Tabs or filters for Line Items, Discrepancies, Duplicate Items and Scope Check.
Line-item data model
Field
Requirement
Line item ID
Unique identifier within the estimate version.
Description / category
Work description and trade category.
Quantity / unit
Numeric quantity and unit such as sq. ft., linear ft., hour or each.
Unit price
Rate, currency, pricing basis and source if benchmarked.
Labour and material
Separate cost components where available.
Tax / overhead / profit
Amounts and calculation bases.
RCV / depreciation / ACV
Line-level values when provided or calculated.
Flag and impact
Potential issue type, evidence, amount at risk and disposition.

## [p20]
Analysis rules
-
Quantity checks: compare submitted quantities with adjuster scope, measured quantities or a source explicitly
approved by the insurer.
-
Unit price checks: compare with an approved, region- and date-appropriate pricing reference; show reference
source and effective date.
-
Duplicate checks: exact and near-duplicate descriptions, overlapping scope and charges repeated across estimates.
-
Labour checks: hours, rates, crew size, equipment duration and possible double counting.
-
Scope checks: identify line items not supported by findings, outside policy scope or already included elsewhere.
-
Version comparison: align equivalent line items across versions and show additions, removals, quantity/rate
changes and total deltas.
-
Do not label an item as inflated or improper solely because it exceeds a generic threshold; present it as a potential
variance for review.
ID
Requirement
Expected behaviour
Priority
EST-01
Estimate extraction
Extract estimate header, line
items, quantities, rates, cost
components and totals.
Must
EST-02
Version management
Retain versions and support
side-by-side or delta
comparison.
Must
EST-03
Quantity validation
Compare quantities with
supported scope/measurements
and show source basis.
Must
EST-04
Rate validation
Use configured benchmark data
with geography, date and source
metadata.
Should
EST-05
Duplicate detection
Identify exact/near duplicates
within and across estimates.
Must
EST-06
Scope check
Compare estimate items with
adjuster findings and coverage
review.
Must
EST-07
RCV/ACV calculation
Calculate totals using configured
formulas and retain component
breakdown.
Must
EST-08
Disposition
Allow reviewer to accept, reject,
request evidence or waive each
flag.
Must
ID
Acceptance criterion
AC-036
Original estimate file and all parsed line items are retained.
AC-037
Every flagged line item displays the rule, comparison source,
submitted value, reference value and potential impact.
AC-038
Line-item totals reconcile to estimate header totals within
configured tolerance or are flagged.
AC-039
Estimate version changes are traceable; prior values remain
visible.
AC-040
Pricing benchmark checks disclose source, region, date and unit
normalisation.
AC-041
Reviewer dispositions update the exception record and
financial summary only through controlled recalculation.

## [p21]
5.8 Screen 8 - Invoices & Financial Validation
Reference 08 - Invoices & Financial Validation
Purpose: Reconcile contractor and mitigation invoices to estimates, approved scope and payment records, then
consolidate the claim's financial position and potential leakage.
Main views
-
Invoices: invoice list, vendor, invoice number/date, amount, status and duplicate indicators.
-
Invoice vs Estimate: line-by-line comparison of quantities, units, rates, labour, materials and totals.
-
Financial Summary: estimate RCV, invoice amount, deductible, depreciation, prior payments, adjustments and net
settlement consideration.
-
Leakage & Exceptions: categorised potential quantity inflation, price variance, duplicate charges, out-of-scope
work and other exceptions.
Financial data and calculations
Component
Control / definition
Gross estimate RCV
Source estimate total; identify whether taxes, overhead and profit
are included.
Invoiced amount
Sum of accepted invoices, separately identifying disputed or
unreviewed amounts.
Depreciation
Recoverable/non-recoverable amounts based on policy and
configured methodology.
Deductible
Apply the policy-specific deductible exactly once according to the
approved settlement basis.

## [p22]
Component
Control / definition
Prior payments
Deduct only verified payments that apply to the same claim and
payment component.
Adjustments
Each adjustment must have a category, source, amount, currency,
sign and approval status.
Potential leakage
Aggregate open or confirmed discrepancy amounts without treating
all flags as realised savings.
Net settlement consideration
Calculate from reviewed covered amounts and approved
adjustments using configured rules.
Invoice reconciliation rules
-
Detect duplicate invoice number, vendor/amount/date matches, duplicate document hashes and semantically
similar line items.
-
Compare billed quantities and unit prices with reviewed estimate lines and approved scope.
-
Separate billed, reviewed, accepted, disputed and paid amounts.
-
Check tax, discount, retainage and currency handling according to configured accounting rules.
-
Reconcile payment references against the connected payment or claims system; do not infer paid status from
invoice labels alone.
-
Display variance amount and percentage, with the reason and source evidence.
ID
Requirement
Expected behaviour
Priority
FIN-01
Invoice extraction
Extract invoice header and line-
item details, vendor, dates, tax
and totals.
Must
FIN-02
Invoice matching
Match invoice to claim, vendor,
estimate and previous invoices.
Must
FIN-03
Duplicate detection
Flag exact and likely duplicate
invoices or charges for reviewer
resolution.
Must
FIN-04
Line-item reconciliation
Compare billed work and price
with estimate and approved
scope.
Must
FIN-05
Financial summary
Consolidate estimate, invoices,
deductible, depreciation, prior
payments and adjustments.
Must
FIN-06
Leakage breakdown
Group potential discrepancy
amounts by category and
disposition.
Must
FIN-07
Payment reconciliation
Import or record confirmed
payments with external
reference and status.
Should
FIN-08
Recalculation
Recalculate dependent totals
after an approved data or
disposition change.
Must
ID
Acceptance criterion
AC-042
Invoice total equals the sum of line items, taxes and
adjustments or a reconciliation warning is raised.

## [p23]
ID
Acceptance criterion
AC-043
Duplicate candidates are visible with match reasons and can be
accepted or dismissed by a reviewer.
AC-044
Financial summary separates submitted, accepted, disputed and
paid values.
AC-045
Every financial adjustment is traceable to source, rule, reviewer
and approval status.
AC-046
Potential leakage is clearly distinguished from confirmed
savings or approved reductions.
AC-047
The settlement calculation can be reproduced from stored
inputs and the configured rule version.
5.9 Screen 9 - Settlement Review, Approval and Closure
Reference 09 - Settlement Review, Approval and Closure
Purpose: Present the recommended settlement and its derivation, run approval routing, track payment confirmation
and enforce closure readiness.
Settlement recommendation
-
Display gross/approved amount, depreciation, deductible, prior payments, taxes and approved adjustments as
separate components.
-
Show recommended net amount, currency, calculation timestamp, rule version and source data snapshot.
-
Provide drill-through to the estimate, invoice, coverage and exception records behind each amount.
-
Show unresolved exceptions and indicate whether they block approval, require acknowledgement or can be
waived.

## [p24]
Approval workflow
-
Route approvals using configurable amount bands, claim type, jurisdiction, risk class and role.
-
Support serial or parallel approvals, delegation, rejection, return-for-information and re-submission.
-
Prevent an approver from approving their own material financial change where segregation of duties is
configured.
-
Capture decision, comments, amount approved, approver identity, timestamp and authority rule applied.
-
If a recommendation is changed after approval, invalidate or re-open impacted approvals according to
configuration.
Payment and closure
-
Create a payment request only after required approvals and payment validations are complete.
-
Capture payment request ID, external payment reference, amount, currency, payee, submission date and current
status.
-
Mark as paid/settled only after verified confirmation from the payment platform or authorised manual evidence.
-
Closure checklist: settlement approved, payment state satisfied or an approved non-payment closure reason,
required documents filed, exceptions resolved/waived and final report generated.
-
On closure, lock or version-control material claim data; allow authorised re-open with reason and audit record.
ID
Requirement
Expected behaviour
Priority
SET-01
Recommendation
Generate a calculation-backed
settlement summary with linked
evidence.
Must
SET-02
Authority routing
Select approvers based on
configured rules and authority
limits.
Must
SET-03
Decision capture
Record approve, reject or
request-information outcomes
with comments and identity.
Must
SET-04
Re-approval control
Re-open approval when material
amount or supporting inputs
change.
Must
SET-05
Payment initiation
Submit to integrated payment
system only after approval gates.
Should
SET-06
Payment confirmation
Update payment status from
verified response or authorised
evidence.
Must
SET-07
Closure gate
Evaluate closure checklist and
prevent closure with unresolved
blockers.
Must
SET-08
Reopen control
Permit authorised reopen with
reason and full audit history.
Should
ID
Acceptance criterion
AC-048
The recommendation amount reconciles to the displayed
components and configured calculation version.
AC-049
The application shows the approval chain and each approver's
current status.
AC-050
A pending approval cannot be represented as final approval or
successful settlement.
AC-051
Payment Processing and Settled are distinct statuses.

## [p25]
ID
Acceptance criterion
AC-052
The claim cannot be closed while configured blocking
exceptions or approvals remain unresolved.
AC-053
Closure generates a final claim pack and preserves the complete
decision history.
AC-054
Any reopen action records the reason, actor and timestamp and
restores the appropriate workflow state.
6. AI and intelligent automation requirements
AI services operate across the workflow. They are shared capabilities, not an autonomous decision-maker or separate
claim system.
Capability
Requirement
Document classification
Identify FNOL, policy, adjuster report, estimate, invoice,
photograph, engineering report and correspondence; return class,
confidence and model metadata.
OCR and extraction
Extract text, key-value fields, tables and line items. Preserve
document/page coordinates where available, confidence and raw
extracted values.
Entity resolution
Suggest matches among Claim ID, policy number, insured, property,
vendor and invoice references. Require review for ambiguous
matches.
Policy clause retrieval
Retrieve potentially relevant clauses with page and section
references; do not declare coverage conclusively.
Estimate/invoice comparison
Normalise descriptions and units, align comparable line items and
identify unexplained deltas.
Image analysis
Describe visible property components and apparent damage with
confidence and limitations; do not conclude cause, coverage or
engineering safety.
Exception detection
Combine deterministic rules and statistical/semantic signals to
produce reviewable exception candidates.
Summarisation
Generate stage summaries and an overall claim narrative grounded
only in available records.
AI insights assistant
Answer questions within the current claim context and cite source
files, pages and structured fields.
6.1 AI output contract
Field
Description
output_id
Unique identifier for the generated result.
claim_id / stage_id
Claim and workflow stage context.
output_type
Extraction, classification, comparison, summary, image observation
or suggestion.
content
Structured value or narrative result.
source_refs
Document ID, page, line item, image or structured record reference.
confidence
Calibrated confidence where applicable; null when unavailable.

## [p26]
Field
Description
model_metadata
Provider, model/version, prompt/template version and processing
time where permitted.
review_status
Unreviewed, accepted, corrected, rejected or superseded.
reviewer_metadata
Reviewer, timestamp, correction and reason when applicable.
6.2 AI guardrails
-
Do not invent missing claim facts, policy wording, unit prices, damage measurements or payment records. Use
explicit “not found” or “needs review” states.
-
Cite source document, page and extracted span for material findings. A summary without evidence is not sufficient
for a coverage or financial decision.
-
Keep machine-extracted and human-corrected values separately versioned.
-
Use deterministic calculation services for money arithmetic; language models may explain but must not be the
system of record for totals.
-
Require review for low-confidence extraction, conflicting documents, ambiguous coverage, unusual financial
differences and high-impact decisions.
-
Record model and rule versions for reproducibility. Support model fallback and manual processing when an AI
service is unavailable.
-
Evaluate performance by document class, geography, trade, language, scan quality and claim complexity; monitor
drift and exception quality.
7. Business rules and financial calculation controls
7.1 Rule catalogue
Rule group
Examples
Intake validation
Required fields, date formats, allowed loss categories, duplicate
candidates and document completeness.
Coverage controls
Policy term, insured interest, risk location, coverage wording,
exclusions, limits, sub-limits and deductible.
Damage controls
FNOL/adjuster differences, unsupported damage, pre-existing
damage and evidence sufficiency.
Estimate controls
Quantity, unit conversion, rate benchmark, labour, duplicate
work, scope and version comparison.
Invoice controls
Vendor/invoice matching, duplicates, billed-vs-estimated
differences, tax and payment matching.
Financial controls
Depreciation, deductible, limits, prior payments, recoverable
depreciation and approved adjustments.
Approval controls
Authority limits, segregation of duties, delegation, re-approval
and exception waiver permissions.
Closure controls
Approval complete, payment evidence, document completeness,
exception disposition and final report.

## [p27]
7.2 Monetary calculation principles
-
All monetary values must include currency, precision, sign convention and source. Do not mix currencies without
a configured conversion source and rate timestamp.
-
Use decimal arithmetic, not binary floating-point, for financial values. Store calculation inputs and outputs with a
rule-set/version reference.
-
RCV, depreciation and ACV must be calculated according to the applicable policy and carrier methodology. The
simplified formula ACV = RCV - depreciation is only a conceptual example.
-
Apply deductibles, limits, sub-limits, taxes, prior payments and recoverable depreciation in the correct order for
the relevant product, jurisdiction and policy wording.
-
Do not assume every invoice amount is payable or every estimate amount is covered. Coverage and approval
dispositions determine which values enter the settlement basis.
-
Potential leakage is an investigative metric. It must not automatically reduce settlement or be reported as realised
savings until a qualified reviewer confirms the disposition.
-
Keep gross amount, accepted amount, disputed amount, paid amount and recommended settlement separate.
Critical rule The PRD does not prescribe one universal settlement formula. The carrier's approved claims methodology
and policy wording must be translated into version-controlled calculation rules and validated by business, finance and
legal stakeholders.
7.3 Calculation traceability
For each settlement calculation, persist the input line items, accepted/rejected statuses, applicable policy values,
calculation order, formula/rule identifiers, rounding method, currency and timestamps. A reviewer must be able to
reproduce the amount and see how any input change affects the result.
8. Data model and traceability
Entity
Core attributes / purpose
Claim
Canonical claim record, status, policy/property references, loss facts,
assigned team and reported amount.
Policy
Policy number, insured, term, risk locations, coverage provisions
and source reference.
Property
Insured location, type, attributes and related damage locations.
Document
File metadata, storage pointer, checksum, type, upload channel,
versions and classification.
Extraction Result
Extracted field/table, raw value, normalised value, confidence,
source coordinates and model metadata.
FNOL Record
Reported event facts, claimant statements and intake validations.
Adjuster Report
Adjuster identity, inspection data, findings, scope, reserve and
recommendations.
Damage Item
Property component, location, damage type, observed facts,
evidence and coverage mapping.
Estimate / Estimate Line
Versioned estimate header and line-level quantities, units, rates and
costs.
Invoice / Invoice Line
Vendor invoice header and billed work at line level.
Coverage Assessment
Proposed and human-confirmed coverage status with clause
evidence and rationale.

## [p28]
Entity
Core attributes / purpose
Exception
Discrepancy, source, comparison values, potential impact, owner
and resolution.
Financial Transaction
Expense, adjustment, reserve, payment or recovery with type,
currency and reference.
Settlement Recommendation
Calculation snapshot, rule version, component totals and proposed
amount.
Approval
Approval request, authority rule, decision, approver and decision
history.
Audit Event
Immutable event for actor, action, timestamp, before/after values
and correlation ID.
8.1 Relationship and traceability requirements
-
Every business record must reference Claim ID. Documents and extracts must also reference a stable Document
ID.
-
Every AI finding and exception must point to one or more source document/page/line references or structured
record IDs.
-
Every estimate/invoice line must preserve source line identity and normalised values; normalisation must not
destroy original text.
-
Every calculation must preserve its input snapshot and rule-set version.
-
Every human decision must retain actor, role, timestamp, action, reason/comment and prior state.
-
Use stable IDs rather than filenames or display names as relational keys.
9. Integrations and API requirements
Integration
Data exchanged / purpose
Claims management system
Claim creation/update, claim identifiers, status, notes and
assignment.
Policy administration system
Policy term, insured details, location, coverages, limits,
endorsements and policy documents.
Email intake
Mailbox ingestion, attachment capture, sender metadata and
threading.
Document AI / OCR
Classification, OCR, extraction and table recognition.
AI / LLM services
Grounded summaries, clause retrieval, comparison and natural-
language review assistance.
Image analysis
Property image classification and visual observations.
Pricing reference service
Regional/date-effective labour and material rates with units and
source attribution.
Payment system
Payment request, status updates, payment reference, failure and
reversal notifications.
Identity provider
SSO, MFA, user groups and role mapping.
Reporting / BI
Aggregated operational, quality and financial metrics.
9.1 API design principles
-
Use authenticated, encrypted APIs with documented schemas and versioning.

## [p29]
-
Use idempotency keys for claim creation, document upload and payment initiation.
-
Support asynchronous jobs and webhooks for long-running extraction and external processing.
-
Include correlation IDs and trace context across claim, document and payment operations.
-
Validate payloads and reject invalid data with structured error codes.
-
Implement retry with backoff for transient errors; prevent duplicate side effects on retries.
-
Record integration health, latency, error rate and last successful synchronisation.
10. Security, privacy and audit
Control area
Requirement
Authentication
SSO where available, MFA for privileged or sensitive actions, session
timeout and secure sign-out.
Authorisation
RBAC plus claim-level access scopes; least privilege and segregation
of duties.
Encryption
TLS in transit and organisation-approved encryption at rest for files,
databases and backups.
Document security
Malware scanning, content-type validation, restricted download
links, access logging and retention controls.
Sensitive data
Mask or restrict personal, banking and payment data according to
role and jurisdiction.
Audit trail
Append-only audit events for create, edit, view of sensitive data,
exception disposition, approval, payment and closure.
Retention
Configurable retention, legal hold, archival and deletion according
to policy and applicable law.
AI governance
Approved providers, data handling restrictions, prompt/output
logging controls, model versioning and human review.
Recovery
Backups, disaster recovery testing and documented recovery
objectives.
10.1 Audit event minimum fields
-
Event ID, Claim ID, record type and record ID.
-
Actor ID, actor role, source channel and action.
-
Timestamp in UTC plus display time zone.
-
Before and after values for material edits, with sensitive fields appropriately protected.
-
Reason/comment for override, waiver, rejection, approval and reopen actions.
-
Correlation ID, workflow stage, processing job ID and model/rule version when applicable.
11. Non-functional requirements
Quality attribute
Requirement
Performance
Define measurable targets for dashboard, search, claim workspace
and document preview; long-running AI jobs must be asynchronous
with progress.
Scalability
Scale ingestion and analysis workers independently; support bursty
bulk uploads and concurrent review sessions.
Availability
Set availability objectives for core UI, workflow service, file storage
and integrations with clear dependency behaviour.

## [p30]
Quality attribute
Requirement
Reliability
Detect failed jobs, support safe retry, dead-letter handling and
operator visibility.
Accessibility
Keyboard navigation, accessible labels, contrast, focus states and
screen-reader support for key workflows.
Compatibility
Support current approved enterprise browsers and standard
desktop resolutions; responsive layout for smaller screens.
Observability
Central logs, metrics, traces, job health, integration latency and
actionable alerts.
Maintainability
Configurable rules, workflow definitions, document types and
authority levels without frequent code releases.
Data integrity
Transactional updates, idempotent operations, versioning and
reconciliation checks.
Localization
Date, number, currency, address and language settings should be
configurable where required.
12. Reporting and operational analytics
Report
Content
Claims operations dashboard
Claim volume by status, ageing, assignment, loss type, region
and work queue.
Intake quality report
Document completeness, missing data, upload failures,
classification confidence and duplicate candidates.
Review productivity report
Stage cycle time, rework, pending workload and reviewer
throughput.
Exception report
Counts and amounts by category, status, source, reviewer and
disposition.
Estimate/invoice variance report
Submitted vs reference vs accepted values by trade, vendor and
claim.
Settlement report
Recommended, approved and paid amounts; approval duration
and adjustment reasons.
AI quality report
Extraction quality, confidence distribution, human correction
rate, false positives and false negatives.
Audit/export report
Chronological claim activity, approvals, overrides and evidence
references.
Dashboards must state the reporting period, currency and included statuses. Aggregated potential leakage must not be
represented as realised savings unless the business has explicitly confirmed that classification.
13. MVP scope and delivery approach
Release
Scope
Outcome
MVP 1 - Foundation
Claim creation, document upload, document
repository, document classification, FNOL
extraction, claim workspace, manual
correction and audit history.
Usable claim intake and review shell.

## [p31]
Release
Scope
Outcome
MVP 2 - Claim review
Policy extraction, coverage evidence viewer,
adjuster report extraction, damage
inventory and validation workflows.
Structured review with human decisions.
MVP 3 - Cost review
Estimate line extraction, version
comparison, configurable quantity/scope
checks, invoice extraction and duplicate
detection.
Line-level estimate and invoice review.
MVP 4 - Financial and settlement
Financial rules service, exception
dispositions, settlement recommendation,
approval routing and closure checks.
End-to-end settlement workflow.
MVP 5 - Enterprise hardening
External system integrations, payment
confirmation, dashboards, scale/security
testing and operational controls.
Production-ready enterprise deployment.
13.1 MVP prioritisation
Must-have: claim creation, secure document handling, FNOL and core document extraction, evidence traceability,
structured exception review, deterministic financial calculation, approval audit and a final claim summary. Should-
have: email/API intake, side-by-side estimates, advanced duplicate detection and full BI dashboards. Later scope:
computer-vision damage analysis, external pricing benchmarks and payment initiation when the required providers
and rules are confirmed.
13.2 Suggested delivery workstreams
-
Product and claims operations: workflow, business rules, exception taxonomy and approval model.
-
UX and design: responsive screen layouts, document viewer, line-item review and accessibility.
-
Platform engineering: claim service, workflow orchestration, data model, file storage and event/audit
infrastructure.
-
AI engineering: document classification, OCR, extraction, grounding, confidence calibration and evaluation.
-
Integration engineering: policy, claims, pricing, email, identity and payment connectors.
-
Quality and governance: test corpus, calculation validation, access/security testing, audit and model monitoring.
14. Acceptance strategy, risks and open decisions
14.1 Cross-product acceptance gates
ID
Acceptance criterion
AC-055
A user can create a claim and locate it later using its Claim ID.
AC-056
Supported documents can be uploaded, validated, classified and
linked to the correct claim.
AC-057
Extracted information is editable while original machine output
and source evidence are retained.
AC-058
The workflow supports parallel stage processing and configured
dependencies.
AC-059
Coverage, estimate, invoice and financial findings are evidence-
linked and reviewable.
AC-060
Financial amounts can be reproduced from stored inputs and
rule versions.

## [p32]
ID
Acceptance criterion
AC-061
Exceptions can be assigned, dispositioned, waived and audited.
AC-062
Settlement approval follows configurable authority and
segregation-of-duties controls.
AC-063
Payment and closure statuses are based on confirmed evidence,
not request submission alone.
AC-064
The final claim pack includes key documents, calculations,
exceptions, approvals and payment/closure history.
14.2 Key risks and mitigations
Risk
Mitigation
Inconsistent source documents
Use source ranking, conflict flags and human reconciliation; do not
overwrite source values.
Incorrect AI extraction
Confidence thresholds, evaluation corpus, field-level correction and
source evidence.
Unreliable pricing benchmarks
Use approved region/date-specific data and show benchmark
provenance; allow manual review.
False-positive leakage flags
Tune rules by trade and claim type; measure reviewer-confirmed
precision; avoid punitive language.
Incorrect settlement arithmetic
Centralise deterministic calculation service, version rules and run
finance-approved test cases.
Integration outages
Queue work, retries, idempotency and explicit pending/failed states.
Prototype data ambiguity
Reconcile mock values and approval states before creating test
fixtures or production rules.
Sensitive claim data exposure
Least privilege, encrypted storage, access auditing and retention
controls.
14.3 Open decisions required from product owner
Decision
Question to resolve
Intake channels
Which channels are in Release 1: manual, email, API and bulk?
System of record
Which platform owns Claim ID, policy terms, claim status and
payment status?
Geography and currency
Which jurisdictions, currencies, languages and date conventions are
in scope?
Document formats
Are Xactimate exports, ESX files, ZIP archives and image formats
required?
Pricing source
Which approved repair-cost database and regions are supported?
Settlement methodology
What is the authoritative order for deductible, depreciation, sub-
limits, prior payments, taxes and recoverable depreciation?
Approval authority
What amount bands, roles, delegation and segregation rules apply?
Payment operation
Does this application initiate payment or only record an external
payment result?
Retention and compliance
What retention, privacy, legal hold and audit obligations apply?

## [p33]
Decision
Question to resolve
Service levels
What response-time, availability and processing-time objectives are
required?
Appendix A - Reference UI image and example data notes
The following board is the user-supplied visual reference and the source for the nine screen names used throughout
this PRD. It is a conceptual mockup, not a production screenshot or validated source of business rules.
Figure A1. Nine-screen reference board supplied for the PRD.
A.1 Illustrative sample claim shown in the reference
Field
Illustrative value
Claim ID
CLM-78452
Insured
Riverside Retail LLC
Policy number
PN-456721
Property
123 Lakeview Ave, Chicago, IL
Loss date
05 March 2026
Loss type / reported cause
Water damage / pipe burst
Reported amount
USD 185,000
Current exposure on workspace
USD 172,500

## [p34]
Field
Illustrative value
Adjuster
David Carter
Inspection date
07 March 2026
Recommended reserve
USD 170,000
Policy limit / deductible shown
USD 5,000,000 / USD 25,000
Estimate RCV / depreciation / ACV
USD 182,400 / USD 18,240 / USD 164,160
Invoice amount shown
USD 176,200
Prior payments shown
USD 10,000
Potential leakage shown
USD 12,500
Recommended settlement shown
USD 122,960
Payment reference shown
PAY-89321
A.2 Prototype inconsistencies to resolve
-
The dashboard, workspace, estimate and financial screens show different claim amounts/exposure figures (for
example, reported amount USD 185,000, current exposure USD 172,500 and estimate RCV USD 182,400). These may
represent different financial bases, but the product data definitions must explicitly distinguish them.
-
The financial summary arithmetic shown appears to use ACV USD 164,160 less deductible USD 25,000, prior
payments USD 10,000 and adjustments USD 6,200 to reach USD 122,960. This is an illustrative arithmetic check
only; the actual order and components must be approved by the carrier.
-
The potential leakage total of USD 12,500 is illustrated as quantity inflation USD 5,000, price variance USD 3,500,
duplicate charges USD 2,000 and out-of-scope USD 2,000. Confirm whether categories are mutually exclusive and
whether values are gross, accepted or avoided amounts.
-
The settlement panel shows Claims Examiner approved, Claims Manager pending and Final Approval not started,
while the closure checklist says settlement approved. The actual workflow must not show settlement approved
until all mandatory approval steps are complete.
-
The estimate line items visible in the reference are illustrative examples and do not sum to the displayed RCV. Test
fixtures must include a complete estimate dataset that reconciles to the header total.
-
Dates in the screens are sample UI values and must not be used as the current date, default policy dates or
production timestamps.
Implementation note Before UAT, create one internally consistent end-to-end sample claim whose FNOL, policy,
adjuster findings, estimate, invoices, exception values, financial calculations, approvals and payment states reconcile
exactly.
Appendix B - Glossary
Term
Definition
ACV
Actual Cash Value; value after applicable depreciation under
the relevant policy methodology.
AI
Artificial Intelligence; used for document understanding,
extraction, comparison and summarisation.
API
Application Programming Interface used for system-to-system
integration.

## [p35]
Term
Definition
FNOL
First Notice of Loss; initial report of an insured loss.
HITL
Human-in-the-Loop; human review and decision-making within
an automated workflow.
OCR
Optical Character Recognition; conversion of scanned image
text into machine-readable text.
RCV
Replacement Cost Value; repair/replacement cost basis before
applicable depreciation.
RBAC
Role-Based Access Control.
SLA
Service Level Agreement or service-level objective.
Claim exposure
An estimate of financial liability or claim cost; exact definition
must be configured.
Potential leakage
An identified variance or unsupported amount requiring
review; not automatically a realised saving.
Exception
A reviewable issue raised by a rule, comparison or AI signal.
Settlement recommendation
A proposed amount and rationale pending required approval.
Claim pack
Consolidated final set of claim documents, findings, calculations
and decision records.
End of document.
