"""gzip for the API's JSON (app/compress.py, 2 Dec 2026): a big JSON body goes out gzipped when the browser accepts
gzip, and unpacks to the same bytes. Small bodies, files, streams and bodies already encoded pass untouched."""
from __future__ import annotations

import gzip
import json

import anyio.to_thread
import pytest
from fastapi import FastAPI
from fastapi.responses import Response, StreamingResponse
from fastapi.testclient import TestClient

from app.api.common import JSONBody
from app.compress import MINIMUM_SIZE, OFF_LOOP, JSONGzip
from tests.test_api_contract import client  # noqa: F401  (module-scoped app fixture)
from tests.test_build3 import build_claim

BIG = {"rows": [{"n": i, "text": "Water extraction from carpet", "amount": "1234.50"} for i in range(400)]}
HUGE = {"rows": [{"n": i, "text": "Dehumidifier - per 24 hour period", "amount": "88.00"} for i in range(6000)]}


@pytest.fixture(scope="module")
def mini():
    app = FastAPI()
    app.add_middleware(JSONGzip)
    app.get("/big")(lambda: BIG)
    app.get("/body")(lambda: JSONBody(BIG))
    app.get("/huge")(lambda: JSONBody(HUGE))
    app.get("/small")(lambda: {"ok": True})
    app.get("/image")(lambda: Response(b"\xff\xd8" + bytes(5000), media_type="image/jpeg"))
    app.get("/stream")(lambda: StreamingResponse(iter([json.dumps(BIG).encode(), b" "]), media_type="application/json"))
    app.get("/encoded")(lambda: Response(gzip.compress(json.dumps(BIG).encode()), media_type="application/json",
                                         headers={"Content-Encoding": "gzip"}))
    return TestClient(app)


def sent(c: TestClient, path: str, accept: str = "gzip, deflate"):
    """The response and its body as sent: read undecoded, since httpx would unpack the gzip itself."""
    with c.stream("GET", path, headers={"Accept-Encoding": accept}) as r:
        return r, b"".join(r.iter_raw())


def test_a_big_json_body_goes_out_gzipped_and_unpacks_to_the_same_bytes(mini, monkeypatch):
    real, off_loop = anyio.to_thread.run_sync, []

    async def counting(fn, *a, **k):  # which bodies were compressed in a worker thread
        if getattr(fn, "func", None) is gzip.compress:
            off_loop.append(len(fn.args[0]))
        return await real(fn, *a, **k)

    monkeypatch.setattr(anyio.to_thread, "run_sync", counting)
    plain = mini.get("/body", headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in plain.headers and plain.content == JSONBody(BIG).body
    for path in ("/big", "/body", "/huge"):
        r, body = sent(mini, path)
        assert r.headers["content-encoding"] == "gzip" and "accept-encoding" in r.headers["vary"].lower(), path
        assert int(r.headers["content-length"]) == len(body) and body[4:8] == b"\0\0\0\0"  # mtime 0: the same bytes each time
        assert json.loads(gzip.decompress(body)) == (HUGE if path == "/huge" else BIG), path
    r, body = sent(mini, "/body")
    assert gzip.decompress(body) == JSONBody(BIG).body and len(body) < len(JSONBody(BIG).body) / 5
    assert off_loop == [len(JSONBody(HUGE).body)] and off_loop[0] > OFF_LOOP  # only /huge, the one over OFF_LOOP


def test_small_bodies_files_streams_and_encoded_bodies_pass_untouched(mini):
    r, body = sent(mini, "/small")
    assert "content-encoding" not in r.headers and json.loads(body) == {"ok": True} and len(body) < MINIMUM_SIZE
    r, body = sent(mini, "/image")
    assert "content-encoding" not in r.headers and body == b"\xff\xd8" + bytes(5000)
    r, body = sent(mini, "/stream")
    assert "content-encoding" not in r.headers and json.loads(body) == BIG
    r, body = sent(mini, "/encoded")  # gzipped once, by the route; not twice
    assert r.headers["content-encoding"] == "gzip" and json.loads(gzip.decompress(body)) == BIG
    r, body = sent(mini, "/big", accept="br")  # a browser that does not take gzip gets the JSON as it is
    assert "content-encoding" not in r.headers and json.loads(body) == BIG


def test_the_api_sends_a_claims_invoices_gzipped(client):  # noqa: F811
    build_claim(client, "CLM-GZ1")
    plain = client.get("/api/claims/CLM-GZ1/financials", headers={"Accept-Encoding": "identity"})
    r, body = sent(client, "/api/claims/CLM-GZ1/financials")
    assert r.status_code == 200 and r.headers["content-encoding"] == "gzip"
    assert gzip.decompress(body) == plain.content and plain.json()["invoices"]
