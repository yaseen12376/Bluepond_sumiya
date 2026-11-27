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

| User | Role | Can |
|---|---|---|
| `hannah` | Claims handler | Open claims, upload documents, intake review |
| `alex` | Claims adjuster | Adjuster and estimate review |
| `sam` | Senior claims examiner (authority $25,000) | Every review stage, the settlement recommendation, closure |
| `priya` | Finance reviewer | Verify prior payments, request, send and confirm payments |
| `michael` | Claims manager (authority $100,000) | Approve, close, reopen |
| `rachel` | Claims manager (authority $500,000) | Approve, including the final level for large amounts |
| `admin` | Administrator | The Admin page: users, the local AI and its models, the rule set |
| `olivia` | Auditor | Read-only |
| `superadmin` | Super admin, for testing (only while `SUPERADMIN=on`) | Everything, alone: skips the settlement controls (each skip is logged) and can delete claims permanently |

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
   - The header holds the 8-segment stage bar (a click opens that stage) and the one next step.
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
6. **Policy & Coverage:** a page-cited coverage proposal for each damage item. The microbial-growth line is *needs review* because of the mold sub-limit. Record a decision with a rationale.
7. **Adjuster Findings:** FNOL vs adjuster (cause matches, scope expanded), evidence gaps, and photo authenticity *signals* such as *Photo dated before the loss*. These are review prompts, not accusations.

Each stage ends with **Complete & proceed**. Open non-blocking flags do not stop it: they carry over to Settlement as exceptions, which you acknowledge when you submit the recommendation and when you close the claim. **Override and sign off** appears only if something would stop the stage: a blocking issue, an AI value nobody has reviewed, or a document still processing. It asks for a reason, which goes into the audit trail, and the stage shows as *Waived*.

### 3. Estimate and invoices: leakage is not savings until someone confirms it

8. **Estimate Analysis:** the estimate reconciles (RCV $182,400, depreciation $18,240, ACV $164,160). Its flags are under **Needs you**:
   - **B3** painting, 2,400 SF billed vs 2,000 SF measured: **Confirm issue** ($1,200)
   - **D4** equipment relocation, not in the adjuster's scope: **Confirm issue** ($3,500)
   - **C2** flooring rate above the reference price: **Dismiss** (the contractor's agreed commercial rate)
   - **F4** debris haul-off repeats F1: **Confirm issue** ($1,500)

   **All details** keeps the full tabs: line items, discrepancies, duplicate items, scope, prices, *Changes v1 → v2* (computed by the server) and totals.
9. **Invoices & Financials:** potential leakage ($12,500 flagged) is shown apart from confirmed adjustments. **Needs you** holds two items:
   - Invoice line INV-C-2216 is a *Duplicate*: the debris removal was billed twice. **Confirm issue**. A duplicate charge blocks settlement until someone decides it.
   - **Verify payment** on the prior $10,000 payment (reference `PAY-77105`).

### 4. Settlement, approvals, payment and closure

The page opens on the settlement amount and its five steps (Calculated, Submitted, Approved, Paid, Closed). **Needs you** always holds the next one. The approvals timeline sits below it, and the history is under **All details**.

10. **Settlement & Approval** (as `sam`): **Calculate recommendation**. Each step cites its source:
    ```
      RCV                              182,400.00
    − recoverable depreciation (held)   18,240.00   = ACV 164,160.00
    − deductible                        25,000.00
    − verified prior payment            10,000.00
    − confirmed adjustments (B3 D4 F4)   6,200.00
    = net settlement                   122,960.00   (RS-DEMO-1, half-up to 0.01; open flags are not deducted)
    ```
    Then **Submit for approval**: tick the acknowledgement of the open non-blocking exceptions and add a note. Level 1 is the examiner's own recommendation.
11. Sign in as **`michael`**: approve level 2. His limit is $100,000, so he cannot give the final approval. The router keeps level 2 away from Rachel because she is the only approver who can sign level 3.
12. Sign in as **`rachel`**: approve level 3 (final). While it waits, the step reads "Needs authority of at least $122,960.00". Once she approves, the rule records that her $500,000 authority covers it. Segregation of duties: nobody approves their own recommendation, and nobody approves two levels.
13. Sign in as **`priya`**: **Request payment**, then **Mark sent** (platform reference), then **Confirm paid** (date and evidence). The claim moves from *Payment processing* to *Settled* only at confirmation.
14. Sign in as **`sam`**: **Generate report** (PDF), then **Close claim**.
    - The report holds the calculation with its sources, each approval and its authority rule, the payment, reviewer decisions, variances and the closure checklist. Its times are UTC.
    - The closure checklist covers approval, payment, documents, exceptions and the report. You tick the acknowledgement of the non-blocking exceptions, and the claim locks.
15. Download **Claim pack (ZIP)**. It holds the report, decisions, calculations, payments, audit trail, and documents with their checksums.
16. *(Optional)* As **`michael`**: **Reopen claim** with a reason. The claim unlocks and goes back to the closure checks. The pack from the first closure stays in the record.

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
