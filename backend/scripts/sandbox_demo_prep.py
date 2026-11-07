"""Sandbox only: make the reviewer decisions that come before settlement on the demo claim, as Sam (examiner).

    .venv/Scripts/python scripts/sandbox_demo_prep.py <port> [claim_id]      # port of a sandbox server (8002, 8003) or a worktree server (8010)

This is steps 5-9 of the README demo script, done through the API:
- On the estimate, confirm flags B3, D4 and F4 at their ACV impact ($6,200 in all) and dismiss C2 (rate accepted).
- Verify the unverified prior payment record as PAY-77105.
- Confirm the blocking exceptions (the debris charge billed twice).
- Sign off the review stages with an override reason.

After it, Settlement & Approval can calculate $122,960.00. It signs in with the test-suite password from
tests/conftest.py, which exists only in sandbox copies (scripts/sandbox.py). Never point it at the real server.
"""
import importlib.util
import os
import sys
from pathlib import Path

import httpx

BACKEND = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("pcr_fixture", BACKEND / "tests" / "conftest.py")
spec.loader.exec_module(importlib.util.module_from_spec(spec))  # sets DEMO_PASSWORD (the test value) in os.environ

if len(sys.argv) < 2 or sys.argv[1] not in ("8002", "8003", "8010"):
    sys.exit(__doc__)
port, cid = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "CLM-78452")


def ok(r: httpx.Response, what: str) -> httpx.Response:
    print(f"{r.status_code} {what}" + ("" if r.is_success else f" -> {r.text[:300]}"))
    return r


with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=120) as c:
    ok(c.post("/api/auth/login", json={"username": "sam", "password": os.environ["DEMO_PASSWORD"]}), "sign in as sam")
    est = c.get(f"/api/claims/{cid}/estimate").json()
    plan = {"B3": "confirmed", "D4": "confirmed", "F4": "confirmed", "C2": "dismissed"}
    for f in est["flags"]:
        want, fd = plan.get(f["code"]), f["finding"]
        if not want or not fd or fd["status"] not in ("open", "evidence_requested"):
            continue
        body = {"status": want,
                "reason": "Checked against the adjuster scope and the price reference" if want == "confirmed"
                else "Rate accepted: matches the contractor's agreed commercial rate",
                "amount": f["acv_impact"] if want == "confirmed" else None}
        ok(c.post(f"/api/findings/{fd['id']}/disposition", json=body), f"{want} {f['code']} {f['acv_impact']}")

    fin = c.get(f"/api/claims/{cid}/financials").json()
    for p in fin["payment_evidence"]:
        if p["status"] == "unverified":
            ok(c.post(f"/api/claims/{cid}/payments/verify", json={
                "document_id": p["document_id"], "amount": p["amount"], "payment_ref": "PAY-77105", "paid_on": p["date"],
                "note": "Matched to the carrier payment ledger"}), f"verify payment {p['payment_ref']} {p['amount']}")

    st = c.get(f"/api/claims/{cid}/settlement").json()
    for x in st["live"]["exceptions"]:
        if x["treatment"] == "blocks":
            ok(c.post(f"/api/findings/{x['finding_id']}/disposition", json={
                "status": "confirmed", "reason": "Same vendor billed the debris removal twice", "amount": x["amount"]}),
               f"confirm {x['code']}")

    for key in ("initial_review", "coverage", "adjuster", "estimate", "financials"):
        ok(c.post(f"/api/claims/{cid}/stages/{key}/complete", json={"override": True, "reason": "Reviewed for the settlement demo"}),
           f"sign off {key}")

    st = c.get(f"/api/claims/{cid}/settlement").json()
    print("live net", st["live"]["result"]["net"], "| issues:", [i["text"] for i in st["live"]["issues"]])
