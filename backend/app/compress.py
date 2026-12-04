"""gzip for the API's JSON (2 Dec 2026).

CLM-90009's /financials is 8.3 MB of JSON and its /estimate 2.1 MB; gzipped they are 185 KB and 188 KB. Over the
tunnel this machine uploads every byte of every response, so a big claim's pages waited on the transfer.

Only JSON is compressed, and only when the browser accepts gzip. Everything else passes untouched: page images, the
ZIP pack and the spreadsheet are compressed already; a PDF viewer may ask for byte ranges, which a gzipped body would
break; and a browser fetches the UI bundle once, then revalidates it by ETag (a 304 with no body). Starlette's
GZipMiddleware compresses every content type, so it is not used.
"""
from __future__ import annotations

import gzip
from functools import partial

import anyio
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

MINIMUM_SIZE = 1024  # smaller bodies gain little
LEVEL = 6  # 8.3 MB in about 50 ms; 9 is slower for a few per cent
OFF_LOOP = 256 * 1024  # a bigger body is compressed in a worker thread, so other requests are not held up meanwhile


class JSONGzip:
    def __init__(self, app: ASGIApp, minimum_size: int = MINIMUM_SIZE, level: int = LEVEL) -> None:
        self.app, self.minimum_size, self.level = app, minimum_size, level

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or "gzip" not in Headers(scope=scope).get("accept-encoding", "").lower():
            await self.app(scope, receive, send)
            return
        held: Message | None = None

        async def send_json_gzipped(message: Message) -> None:
            nonlocal held
            if message["type"] == "http.response.start":
                h = Headers(raw=message["headers"])
                if h.get("content-type", "").startswith("application/json") and "content-encoding" not in h:
                    held = message  # kept until the body shows whether it is worth compressing
                    return
            elif held is not None:  # the first message after a held start: the start always goes out first
                start, held = held, None
                body = message.get("body", b"")
                whole = message["type"] == "http.response.body" and not message.get("more_body", False)
                if whole and len(body) >= self.minimum_size:  # a stream or a small body is sent as it is
                    pack = partial(gzip.compress, body, self.level, mtime=0)
                    body = await anyio.to_thread.run_sync(pack) if len(body) > OFF_LOOP else pack()
                    headers = MutableHeaders(raw=list(start["headers"]))
                    headers["Content-Encoding"] = "gzip"
                    headers["Content-Length"] = str(len(body))
                    headers.add_vary_header("Accept-Encoding")
                    start, message = {**start, "headers": headers.raw}, {**message, "body": body}
                await send(start)
            await send(message)

        await self.app(scope, receive, send_json_gzipped)
