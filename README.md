# Property Claim Review & Settlement (local-vision MVP)

A claims workbench for commercial property claims that runs on one laptop.
- **Local vision models** read the claim file (PDFs and damage photos) and cite every value back to a page, line and box.
- **Deterministic rules** check the file: FNOL vs adjuster, coverage, estimate, invoices, prior payments.
- **People** make every decision. Settlement amounts are calculated with `Decimal`, under a versioned rule set, through an approval chain with authority limits.

Nothing leaves the machine. The models run in Ollama and the data in SQLite.

> AI proposes, rules validate, people decide. AI outputs are never overwritten: corrections and decisions are stored next to them, and every change writes an audit event.

## Run it

You need Windows, Python 3.11, Node 20+ and [Ollama](https://ollama.com) with `qwen3.5:4b` and `qwen3-vl:4b-instruct` (photos). `gemma4:12b` and `bge-m3` are optional.

```bash
cd backend
python -m venv --system-site-packages .venv && .venv/Scripts/pip install -r requirements.txt
copy ..\.env.example .env        # then set DEMO_PASSWORD and APP_SECRET in backend/.env
.venv/Scripts/python -m seed.generate_docs            # synthetic claim documents (once)
.venv/Scripts/python -m seed.seed --reset --process   # users, 6 portfolio claims, demo claim CLM-78452; reads 10 PDFs + 6 photos (~20 min on a 4 GB GPU)
cd ../frontend && npm install && npm run build        # UI into backend/static
cd ../backend && .venv/Scripts/python -m uvicorn app.main:app --port 8000
```

Open http://localhost:8000 and sign in as one of the demo users below. The password is `DEMO_PASSWORD` in `backend/.env`. It is never shown in the UI or committed.

`--reset` deletes `backend/data/app.db` and the stored files. Make a backup first if the database holds anything you need.

### Share it with a tunnel

```bash
cloudflared tunnel --url http://localhost:8000
```

This prints a `https://….trycloudflare.com` address that changes on every start. Anyone with the address reaches the login page, so set a long `DEMO_PASSWORD` and `APP_SECRET` before you share it. Also turn the testing super admin off (`SUPERADMIN=off`, then restart): it signs in through the tunnel too, and it can delete claims.

### Save and restore the demo state

Rehearse the demo, then put the claim back the way it was. Stop the server first.

```bash
.venv/Scripts/python scripts/demo_snapshot.py save       # after seed --process: keeps a copy of the processed database
.venv/Scripts/python scripts/demo_snapshot.py restore    # back to that copy (decisions, approvals and payments are undone)
```

## Demo users

PRD v2.1 has two roles. They share every claim-level action (review, decisions, reconciliations, payments, closure, exports). Leadership also sees the **Leadership Dashboard** and gives the **final** settlement approval.

| User | Role (authority limit) | Lands on |
|---|---|---|
| `rachel` | Leadership, Claims Director ($500,000) | Leadership Dashboard |
| `michael` | Leadership, Claims Manager ($150,000) | Leadership Dashboard |
| `priya` | Adjuster, Financial Adjuster ($150,000) | Workbench |
| `sam` | Adjuster, Senior Claims Adjuster ($25,000) | Workbench |
| `alex` | Adjuster, Field Adjuster ($25,000) | Workbench |
| `hannah` | Adjuster, Intake Adjuster ($10,000) | Workbench |
| `superadmin` | Super admin, for testing (only while `SUPERADMIN=on`) | Everything, alone: skips the settlement controls (each skip is logged), platform administration, permanent deletion |

**Approvals:** anyone recommends. Above $100,000 a second approver of either role whose limit covers the net signs. The final approval is a Leadership user whose limit covers the net. The recommender never approves, and nobody signs two levels. The v1 accounts `admin` and `olivia` are inactive: administration is platform operations (the super admin).

The sign-in page lists the demo users as a row of avatars; a click fills in the username only. The super admin has its own row, marked *Testing*. Its password is `SUPERADMIN_PASSWORD` in `backend/.env`.

## Demo script (about 15 minutes)

The demo claim is **CLM-78452**, Riverside Retail LLC: a water loss with a $185,000 reported amount. It ends at a **$122,960.00** net settlement.

Every screen opens on its answer and on what needs a decision. The proof is one click away: a chip opens the cited region of the page. The rest is folded under **All details** or **Everything else**. The sun/moon button in the header switches between the light theme and Midnight.

**Moving around.** A claim opened from the Claims list (or from Home) shows its place in that list in the header: **‹ 3 of 7 ›**. The arrows, or **J** and **K**, step to the next or previous claim, keeping the list's filters and sort. **Claims** in the sidebar or the breadcrumb goes back to the list as you left it. **Ctrl K** (⌘K on a Mac) finds a claim and, inside a claim, its stages and documents; it also uploads files, switches the theme and signs out. **?** lists every shortcut, and **G** then a letter goes to a page (G H Home, G C Claims, G R Reports). Single-key shortcuts can be turned off in the account menu. Home's **Recently viewed** row reopens your last claims. On a phone, Home, Claims, Search, New claim and More sit in a bar at the bottom.

### 1. The file is read locally (as `sam`)

1. **Home:** *Needs you* lists the claims waiting on your role, most urgent first, above the KPIs and the recent claims. The header chip gives the local AI's state in two words ("AI ready"); its GPU and models are under **Admin › System**. Open **CLM-78452**.
2. **Brief:** the claim's answer first.
   - **Bottom line:** where the claim stands, in a few sentences.
   - **Needs your decision:** the top open items, each with its amount, one proof chip and its actions inline.
   - The key figures and the damage photos, then **Everything else** (checks passed, documents, timeline, contact, AI steps), folded.
   - The header holds the 7-segment stage bar (a click opens that stage) and the one next step.
3. **Documents:** open the estimate or the FNOL. Click a field and the page scrolls to its cited line, highlighted. Try **Find in document** (Enter jumps to the next match).
4. **Photos:** filed as **Damage** (grouped by area), **Needs a look** (the checks disagreed, so a person decides) and **Context** (no damage, folded).
   - Open a photo: its verdict, severity and one proof chip, with **Looks right**, **No damage here** and **Edit**.
   - **How the AI read this** holds the rest: each check, the model, image quality, EXIF and the authenticity signals.
   - Where the model gave one spot several labels, they fold into one box that reads "Could also be …". Where it repeated a spot, the repeats merge, and a note says how many.
   - The model describes visible damage only, never cause, coverage or safety.

### 2. Review stages: AI proposes, people decide

Every stage page has the same shape: a one-line summary, **Needs you** (open items only), up to 4 key figures, then **All details** (the full tables and tabs), folded. **How this was found** on an item shows the model, its checks and the cited source.

5. **Initial Review:** FNOL fields with the original value, source and confidence. Every field verifies against its cited line except the claim number.
   - This FNOL is a scan that prints no claim number, so the field shows as *missing* rather than a guess.
   - If a model copies the policy number from the page footer into that field, a rule flags it as a *conflict*.
6. **Policy & coverage** checks are part of **Initial Claim Review** (PRD v2.1 §8): insured name, peril vs exclusions, date of loss vs the policy term, deductible by peril. The page shows the eligibility result and only the exceptions.
7. **Adjuster Findings:** FNOL vs adjuster (cause matches, scope expanded), evidence gaps, and photo authenticity *signals* such as *Photo dated before the loss*. These are review prompts, not accusations.

Each stage ends with **Complete & proceed**. Open non-blocking flags do not stop it: they carry over to Settlement as exceptions, which you acknowledge when you submit the recommendation and when you close the claim. **Override and sign off** appears only if something would stop the stage: a blocking issue, an AI value nobody has reviewed, or a document still processing. It asks for a reason, which goes into the audit trail, and the stage shows as *Waived*.

### 3. Estimate and invoices: leakage is not savings until someone confirms it

8. **Estimate Analysis:** the estimate reconciles (RCV $182,400, depreciation $18,240, ACV $164,160). Its flags are under **Needs you**:
   - **B3** painting, 2,400 SF billed vs 2,000 SF measured: **Confirm issue** ($1,200)
   - **D4** equipment relocation, not in the adjuster's scope: **Confirm issue** ($3,500)
   - **C2** flooring rate above the reference price: **Dismiss** (the contractor's agreed commercial rate)
   - **F4** debris haul-off repeats F1: **Confirm issue** ($1,500)

   **All details** keeps the full tabs: line items, discrepancies, duplicate items, scope, prices, *Changes v1 → v2* (computed by the server) and totals.
9. **Supporting Reports & Invoices:** potential leakage ($12,500 flagged) is shown apart from confirmed adjustments. **Needs you** holds two items:
   - Invoice line INV-C-2216 is a *Duplicate*: the debris removal was billed twice. **Confirm issue**. A duplicate charge blocks settlement until someone decides it.
   - **Verify payment** on the prior $10,000 payment (reference `PAY-77105`).

### 4. Settlement, approvals, payment and closure

The page opens on the settlement amount and its five steps (Calculated, Submitted, Approved, Paid, Closed). **Needs you** always holds the next one. The approvals timeline sits below it, and the history is under **All details**.

10. **Settlement & Closure** (as `sam`): **Calculate recommendation**. Each step cites its source:
    ```
      RCV                              182,400.00
    − recoverable depreciation (held)   18,240.00   = ACV 164,160.00
    − deductible                        25,000.00
    − verified prior payment            10,000.00
    − confirmed adjustments (B3 D4 F4)   6,200.00
    = net settlement                   122,960.00   (RS-DEMO-1, half-up to 0.01; open flags are not deducted)
    ```
    Then **Submit for approval**: tick the acknowledgement of the open non-blocking exceptions and add a note. Level 1 is the examiner's own recommendation.
11. Sign in as **`michael`**: approve level 2 (second approval). Priya, Michael or Rachel could sign it: each limit covers $122,960.00. **Who can sign each level** in the Approvals card says why.
12. Sign in as **`rachel`**: approve level 3 (final, Leadership). While it waits, the step reads "Needs authority of at least $122,960.00". Once she approves, the rule records that her $500,000 authority covers it. Segregation of duties: nobody approves their own recommendation, and nobody approves two levels. Settlement & Closure stays open until the claim is closed.
13. Sign in as **`priya`** (any user may do this): **Request payment**, then **Mark sent** (platform reference), then **Confirm paid** (date and evidence). The claim moves from *Payment processing* to *Settled* only at confirmation.
14. Sign in as **`sam`**: **Generate report** (PDF), then **Close claim**.
    - The report holds the calculation with its sources, each approval and its authority rule, the payment, reviewer decisions, variances and the closure checklist. Its times are UTC.
    - The closure checklist covers approval, payment, documents, exceptions and the report. You tick the acknowledgement of the non-blocking exceptions, and the claim locks.
15. Download **Claim pack (ZIP)**. It holds the report, decisions, calculations, payments, audit trail, and documents with their checksums.
16. *(Optional)* **Reopen claim** with a reason (any user). The claim unlocks and goes back to the closure checks. The pack from the first closure stays in the record.

## PRD v2.1 showcase: CLM-78500 (about 10 minutes)

**CLM-78500**, Elmwood Medical Suites LLC: a burst supply line at 455 Elm Street, Unit 2, Chicago. It has 18 documents: FNOL, policy, SOV, endorsement END-03, two adjuster reports, a plumber report, a drying log, estimate v1 and v2, four invoices, a payment advice, SOL v1 and v2, and a settlement letter. Each was planted to exercise a v2.1 module. Everything below came from the local models reading the files and the rules checking them; nothing is typed in. Seed it with `python -m seed.seed --v21 --process`. Two small claims come with it: **CLM-78501** (date of loss outside the policy term) and **CLM-78502** (near inception, name mismatch).

1. **Landing by role.** Sign in as **`rachel`**: the **Leadership Dashboard** shows portfolio KPIs, leakage identified vs addressed, by category and by month. Click a metric: it opens the Workbench, filtered. Sign in as **`sam`**: the **Workbench** opens on its queues. CLM-78500 is in **Needs Review** with its reason; CLM-78501 is under **Ineligible / Hold**.
2. *(Optional, live)* **Intake.** Copy `backend/samples/inbox/claim_78500_invoice.eml` and `unknown_claim.eml` into `backend/data/inbox/`, then **Intake › Check inbox now**. The first files its attachment to CLM-78500 from the claim number in the subject. The second has no claim number and goes to **Ambiguous intake** (assign, create or discard, each audited). Bulk upload on the same page asks for the claim number only.
3. **Initial Claim Review:** *Needs review*, with three reasons and nothing else on top:
   - the insured name matches only through a d/b/a alias;
   - the loss is 12 days before the policy expires (a timing alert, never a denial);
   - endorsement END-03 adds Unit 2, so the SOV location is resolved by the endorsement.
   The policy's Business Income section is left out. **View extracted details** holds the rest. On CLM-78501 the result is *Ineligible candidate*; only a person confirms it.
4. **Adjuster Findings:** the **Report 1 / Report 2** selector.
   - Report 2 changes the cause (a burst supply pipe becomes a long-term leak at the fitting), the date of loss (18 to 17 September), the participation (60% vs the policy's 50%) and the Estimate of Loss ($96,000 to $112,500). The Estimate of Loss is kept apart from the estimate's totals.
   - **Experts:** Dana Whitfield, P.E. (structural engineer), with a stated fee of $3,850. Whitfield Engineering's invoice is $4,350, so the panel shows a $500 difference, raised once. Her own report is not in the file yet, and the panel says so.
   - **Photos:** "Estimate lists 2 water heaters; none evidenced in the supplied images", plus the carpet, dishwasher and paint scope prompts. Lens (the eye icon) opens a photo full width with zoom and its AI observation. It never states cause, age or coverage.
5. **Estimate Review:** the default view shows **changes only**, v1 to v2. **View All Line Items** holds the rest.
   - Each of the 10 legacy rules fires: lines over $10,000 (2, 4, 12, 21); a manual bid with O&P (21); 72 labour hours (20); an open item (7); an administrative expense (23); poor condition without depreciation (2); a specialist (22); O&P at 24.9% (a legacy baseline only); tax on labour in Illinois (18); carpet replacement (4).
   - Lines 14 and 15 replace *and* detach-and-reset the same dishwasher.
   - Totals reconcile: RCV $107,962.95 (each line carries its own tax and O&P) and ACV $85,532.37. Depreciation is kept by kind: recoverable `( )` $8,890.50 and non-recoverable `< >` $13,540.08, $22,430.58 in all.
   - **Export findings (.xlsx)**.
6. **Supporting Reports & Invoices:** the plumber report and the drying log, one line each, under the water peril.
   - Two contractor invoices bill quantities above the estimate.
   - The mitigation invoice (19 charges) and the engineer's invoice match no estimate line. They are **separate scope**: reconciled with the drying log and with the adjuster report, not flagged charge by charge.
   - The $15,000 prior payment (PAY-88310) is not verified yet.
7. **Statement of Loss:** the latest version is v2.
   - It applies a $5,000 deductible; the policy's water deductible is $10,000.
   - Its net is $2,500 above the net rebuilt from the app's figures.
   - The engineer's fee may be counted twice: once in SOL expenses and once in an estimate line.
8. **Settlement & Closure:** the settlement letter's net is $1,250 below SOL v2's net of $32,207.94 (gross $47,207.94, less $15,000 prior). The letter does not itemise the difference. Release terms are listed for a person to read, never interpreted.
9. **Audit.** In the claim's **⋯** menu, **Download Audit Checklist**: one sheet per part, with every check by stage *including the passes*, the explicit date-of-loss row, findings and changes, and the calculation bridge. The **Audit Trail** page filters by claim, date, stage, event and actor, and offers **Export Audit Trail (.xlsx)**.

### Testing alone, as the super admin

With `SUPERADMIN=on`, **`superadmin`** can run steps 10 to 14 by itself. It skips segregation of duties and approval routing, and its authority limit ($999,999,999.99) covers any amount. Each of its approvals says so in the timeline and in its audit event: "Super admin override (testing): segregation of duties, routing not applied".

It can also delete a claim permanently: **⋯ › Delete permanently** on the claim, or **Admin › Danger zone**. You type the claim number to confirm. The claim's files and rows are erased; the audit trail keeps its history and a record of the deletion, and the claim number is never reused.

## Guardrails

- Money is `Decimal` end to end and travels as exact strings. The browser never does money arithmetic.
- Every calculation stores its rule-set version (`RS-DEMO-1`, a demo methodology pending carrier approval), an input snapshot and its ordered steps. It goes stale if a material input changes.
- Photo analysis describes visible damage only. Authenticity checks are review signals, never fraud findings.
- Potential leakage counts as savings only after a reviewer confirms it.
- The testing super admin exists only while `SUPERADMIN=on`. Every control it skips and every claim it deletes is written to the audit trail.

## Open source and data

- **What it is built from:** open-source packages and open-weight models that all run on this machine.
- **Real data in the repository:** only eight openly licensed photos from Wikimedia Commons.
- **Made up:** the demo claim, its documents and its people.
- **Never committed:** real claim files.

Every source, version and license is in [`OPEN_SOURCE.md`](OPEN_SOURCE.md).

## Development

| Task | Command (from `backend/`) |
|---|---|
| API with reload | `.venv/Scripts/python -m uvicorn app.main:app --port 8000 --reload` |
| UI dev server (proxies `/api` to :8000) | `cd ../frontend && npm run dev` |
| Tests | `.venv/Scripts/python -m pytest -q` |
| Vision CLI | `.venv/Scripts/python -m app.vision.cli <file> --task classify\|extract\|photo` |
| Extraction eval | `.venv/Scripts/python -m app.eval --model qwen3.5:4b` |
| Isolated copy for signed-in testing | `.venv/Scripts/python scripts/sandbox.py --port 8002` |

Project notes: `HANDOFF.md` (state and next steps), `CLAUDE.md` (rules), `frontend/DESIGN_NOTES.md` (design tokens and motion), `docs/photo_v5.md` (how photos are read, and the measurements behind it).

**Layout:**
- `backend/app/`: the API (`api/`), the vision pipeline (`vision/`), rules and settlement (`services/`), and money helpers (`money.py`).
- `frontend/src/`: the React screens (`pages/`) and the shared UI (`components/`).
