# Property Claim Review & Settlement (local-vision MVP)

A claims workbench for commercial property claims that runs on one laptop.
- **Local vision models** read the claim file (PDFs and damage photos) and cite every value back to a page, line and box.
- **Deterministic rules** check the file: FNOL vs adjuster, coverage, estimate, invoices, prior payments.
- **People** make every decision. Settlement amounts are calculated with `Decimal`, under a versioned rule set, through an approval chain with authority limits.

Nothing leaves the machine. The models run in Ollama and the data in SQLite.

> AI proposes, rules validate, people decide. AI outputs are never overwritten: corrections and decisions are stored next to them, and every change writes an audit event.

## Run it

You need Windows, Python 3.11, Node 20+ and [Ollama](https://ollama.com) with `qwen3.5:4b`. `gemma4:12b` and `bge-m3` are optional.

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

This prints a `https://….trycloudflare.com` address that changes on every start. Anyone with the address reaches the login page, so set a long `DEMO_PASSWORD` and `APP_SECRET` before you share it.

### Hosted demo on Vercel (read-only)

`vercel.json` deploys two services on one domain. `frontend` is the Vite build. `backend` is FastAPI and serves `/api/*` and `/files/*`. On Vercel the API runs as a read-only demo (`HOSTED_DEMO`, on whenever `VERCEL` is set):
- **Data:** each cold start copies `backend/demo_bundle` (the database and its files) into `/tmp`. Changes last only as long as that instance does.
- **AI:** uploads and reprocessing answer 403. Ollama is never called. Rule passes run inside the request.

1. Rebuild the bundle from the local database whenever the demo state should change. Stop the API first. The script refuses claims that are not seeded demo data, and blanks the password hashes.
   ```bash
   .venv/Scripts/python scripts/build_demo_bundle.py
   ```
2. In the Vercel project, set `APP_SECRET` (a long random string) and `DEMO_PASSWORD`. Without `APP_SECRET` the API refuses to start. Without `DEMO_PASSWORD`, nobody can sign in.
3. Deploy from GitHub or with `vercel deploy`. `.vercelignore` keeps `backend/data`, `backend/storage`, `samples/`, `docs/`, `.claude/` and `.env` out of CLI uploads.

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
| `admin` | Administrator | Users, models, rule set |
| `olivia` | Auditor | Read-only |

## Demo script (about 15 minutes)

The demo claim is **CLM-78452**, Riverside Retail LLC: a water loss with a $185,000 reported amount. It ends at a **$122,960.00** net settlement.

### 1. The file is read locally (as `sam`)

1. **Dashboard:** KPIs, recent claims and the local-AI card. Open **CLM-78452**.
2. **Overview:** the worst-severity photo, the 8-stage tracker, the next action, and AI Insights (top right).
3. **Documents:** open the estimate or the FNOL. Click a field and the cited line lights up on the page. Try *find* (Enter / Shift+Enter).
4. **Photos:** damage boxes draw onto each photo.
   - Where the model gave one spot several labels, they fold into one observation with an "also consistent with" line. The ceiling water-damage photo has one.
   - Where the model repeated a spot, the repeats merge, and a note says so. The flooded storage room shows "4 overlapping observations were merged".
   - The note under the photos says it plainly: the model describes visible damage only, never cause, coverage or safety.

### 2. Review stages: AI proposes, people decide

5. **Initial Review:** FNOL fields with the original value, source and confidence. Every field verifies against its cited line except the claim number.
   - This FNOL is a scan that prints no claim number, so the field shows as *missing* rather than a guess.
   - If a model copies the policy number from the page footer into that field, a rule flags it as a *conflict*.
6. **Policy & Coverage:** a page-cited coverage proposal for each damage item. The microbial-growth line is *needs review* because of the mold sub-limit. Record a decision with a rationale.
7. **Adjuster Findings:** FNOL vs adjuster (cause matches, scope expanded), evidence gaps, and photo authenticity *signals* such as *Photo dated before the loss*. These are review prompts, not accusations.

Each stage ends with **Complete & proceed**. Open non-blocking flags do not stop it: they carry over to Settlement as exceptions, which you acknowledge when you close the claim. **Override and sign off** appears only if something would stop the stage: a blocking issue, an AI value nobody has reviewed, or a document still processing. It asks for a reason, which goes into the audit trail, and the stage shows as *Waived*.

### 3. Estimate and invoices: leakage is not savings until someone confirms it

8. **Estimate Analysis:** the estimate reconciles (RCV $182,400, depreciation $18,240, ACV $164,160). Work the **Discrepancies** tab:
   - **B3** painting, 2,400 SF billed vs 2,000 SF measured: **Confirm issue** ($1,200)
   - **D4** equipment relocation, not in the adjuster's scope: **Confirm issue** ($3,500)
   - **C2** flooring rate above the reference price: **Dismiss** (the contractor's agreed commercial rate)

   Then the **Duplicate items** tab: **F4** debris haul-off repeats F1, so **Confirm issue** ($1,500). Also show the *Changes v1→v2* tab, which the server computes.
9. **Invoices & Financials:**
   - *Summary* shows potential leakage ($12,500 flagged) separately from confirmed adjustments.
   - Under *Invoices*, line INV-C-2216 carries a *Duplicate* flag: the debris removal was billed twice. Confirm it on *Leakage & exceptions* (**Confirm issue**): a duplicate charge blocks settlement until someone decides it.
   - Under *Payments*, **Verify payment** on the prior $10,000 payment (reference `PAY-77105`).

### 4. Settlement, approvals, payment and closure

10. **Settlement & Approval** (as `sam`): **Calculate recommendation**. Each step cites its source:
    ```
      RCV                              182,400.00
    − recoverable depreciation (held)   18,240.00   = ACV 164,160.00
    − deductible                        25,000.00
    − verified prior payment            10,000.00
    − confirmed adjustments (B3 D4 F4)   6,200.00
    = net settlement                   122,960.00   (RS-DEMO-1, half-up to 0.01; open flags are not deducted)
    ```
    Then **Submit for approval**. Level 1 is the examiner's own recommendation.
11. Sign in as **`michael`**: approve level 2. His limit is $100,000, so he cannot give the final approval. The router keeps level 2 away from Rachel because she is the only approver who can sign level 3.
12. Sign in as **`rachel`**: approve level 3 (final). While it waits, the step reads "Needs authority of at least $122,960.00". Once she approves, the rule records that her $500,000 authority covers it. Segregation of duties: nobody approves their own recommendation, and nobody approves two levels.
13. Sign in as **`priya`**: **Request payment**, then **Mark sent** (platform reference), then **Confirm paid** (date and evidence). The claim moves from *Payment processing* to *Settled* only at confirmation.
14. Sign in as **`sam`**: **Generate final report** (PDF), then **Close claim**.
    - The report holds the calculation with its sources, each approval and its authority rule, the payment, reviewer decisions, variances and the closure checklist. Its times are UTC.
    - The closure checklist covers approval, payment, documents, exceptions and the report. You tick the acknowledgement of the non-blocking exceptions, and the claim locks.
15. Download **Claim pack (ZIP)**. It holds the report, decisions, calculations, payments, audit trail, and documents with their checksums.
16. *(Optional)* As **`michael`**: **Reopen claim** with a reason. The claim unlocks and goes back to the closure checks. The pack from the first closure stays in the record.

## Guardrails

- Money is `Decimal` end to end and travels as exact strings. The browser never does money arithmetic.
- Every calculation stores its rule-set version (`RS-DEMO-1`, a demo methodology pending carrier approval), an input snapshot and its ordered steps. It goes stale if a material input changes.
- Photo analysis describes visible damage only. Authenticity checks are review signals, never fraud findings.
- Potential leakage counts as savings only after a reviewer confirms it.

## Development

| Task | Command (from `backend/`) |
|---|---|
| API with reload | `.venv/Scripts/python -m uvicorn app.main:app --port 8000 --reload` |
| UI dev server (proxies `/api` to :8000) | `cd ../frontend && npm run dev` |
| Tests | `.venv/Scripts/python -m pytest -q` |
| Vision CLI | `.venv/Scripts/python -m app.vision.cli <file> --task classify\|extract\|photo` |
| Extraction eval | `.venv/Scripts/python -m app.eval --model qwen3.5:4b` |
| Isolated copy for signed-in testing | `.venv/Scripts/python scripts/sandbox.py --port 8002` |

Project notes: `HANDOFF.md` (state and next steps), `CLAUDE.md` (rules), `frontend/DESIGN_NOTES.md` (design tokens and motion).

**Layout:**
- `backend/app/`: the API (`api/`), the vision pipeline (`vision/`), rules and settlement (`services/`), and money helpers (`money.py`).
- `frontend/src/`: the React screens (`pages/`) and the shared UI (`components/`).
