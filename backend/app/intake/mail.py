"""Outlook / RFC 822 emails (.eml): headers, body text, attachments, and a reading copy. (Named mail.py, not
email.py, so it can never shadow the standard library's email package.)

Nothing in an email is executed or fetched: the HTML body is reduced to text, remote images are never loaded, and
attachments are only filed as documents of the claim (each one then goes through intake like an upload). Small
inline images (logos, signatures) are counted on the email but not filed."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from email import policy
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import getaddresses, parsedate_to_datetime
from html.parser import HTMLParser
from pathlib import PurePath

from app.intake.render import Writer, clip

SMALL_INLINE = 100 * 1024  # inline images below this are logos / signatures, not evidence
MAX_ATTACHMENTS = 60


@dataclass
class Attachment:
    filename: str
    content_type: str
    data: bytes
    inline: bool
    content_id: str | None
    part: int


@dataclass
class Parsed:
    headers: dict
    body: str
    body_type: str  # plain | html | none
    attachments: list[Attachment] = field(default_factory=list)
    skipped_inline: int = 0
    skipped_other: int = 0  # parts that cannot become documents (calendar data, TNEF winmail.dat, ...)


class _Text(HTMLParser):
    BLOCK = {"p", "div", "br", "tr", "li", "h1", "h2", "h3", "h4", "h5", "h6", "table", "blockquote", "hr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head"):
            self.skip += 1
        elif tag in self.BLOCK:
            self.out.append("\n")
        elif tag in ("td", "th"):
            self.out.append("  ")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head") and self.skip:
            self.skip -= 1
        elif tag in self.BLOCK:
            self.out.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data)


def html_to_text(html: str) -> str:
    p = _Text()
    try:
        p.feed(html)
        p.close()
    except Exception:  # noqa: BLE001  (malformed HTML: keep what was read)
        pass
    text = "".join(p.out).replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n\s*\n\s*\n+", "\n\n", text).strip()


def safe_name(name: str, fallback: str) -> str:
    name = PurePath(str(name or "").replace("\\", "/")).name
    name = re.sub(r"[\x00-\x1f<>:\"|?*]+", "_", name).strip(" .")
    return (name or fallback)[:180]


def _addr(v) -> str:
    return ", ".join(f"{n} <{a}>" if n else a for n, a in getaddresses([str(v)]) if a or n) if v else ""


def _content(part: EmailMessage) -> str:
    try:
        return part.get_content()
    except (LookupError, UnicodeError, AssertionError):
        raw = part.get_payload(decode=True) or b""
        return raw.decode("utf-8", "replace")


def _leaves(msg: EmailMessage):
    """Leaf parts in order. An attached email (message/rfc822) is one leaf: its own parts belong to it, not to us."""
    for part in msg.iter_parts():
        if part.get_content_type() == "message/rfc822":
            yield part
        elif part.is_multipart():
            yield from _leaves(part)
        else:
            yield part


def parse(data: bytes) -> Parsed:
    msg = BytesParser(policy=policy.default).parsebytes(data)
    date = None
    try:
        date = parsedate_to_datetime(str(msg["Date"])).isoformat() if msg["Date"] else None
    except (TypeError, ValueError):
        date = None
    headers = {"from": _addr(msg["From"]), "to": _addr(msg["To"]), "cc": _addr(msg["Cc"]), "date": date,
               "subject": str(msg["Subject"] or "").strip(), "message_id": str(msg["Message-ID"] or "").strip()}
    body_part = msg.get_body(preferencelist=("plain", "html"))
    body, body_type = "", "none"
    if body_part is not None:
        raw = _content(body_part)
        body_type = "html" if body_part.get_content_type() == "text/html" else "plain"
        body = html_to_text(raw) if body_type == "html" else raw.replace("\r\n", "\n")
    out = Parsed(headers, body.strip(), body_type)
    for i, part in enumerate(_leaves(msg) if msg.is_multipart() else []):
        if part is body_part:
            continue
        ctype, disp, fn = part.get_content_type(), part.get_content_disposition(), part.get_filename()
        if ctype in ("text/plain", "text/html") and not fn and disp != "attachment":
            continue  # the other version of the body
        if ctype == "message/rfc822":
            inner = part.get_payload()
            payload = (inner[0] if isinstance(inner, list) and inner else inner).as_bytes() if inner else b""
            fn = fn or "attached message.eml"
        else:
            payload = part.get_payload(decode=True) or b""
        if not payload:
            continue
        inline = disp == "inline" or (disp is None and bool(part.get("Content-ID")))
        if ctype.startswith("image/") and inline and len(payload) < SMALL_INLINE:
            out.skipped_inline += 1
            continue
        if ctype in ("application/ms-tnef", "text/calendar") or (fn or "").lower() == "winmail.dat":
            out.skipped_other += 1
            continue
        if len(out.attachments) >= MAX_ATTACHMENTS:
            out.skipped_other += 1
            continue
        ext = {"application/pdf": ".pdf", "image/jpeg": ".jpg", "image/png": ".png", "message/rfc822": ".eml"}.get(ctype, "")
        out.attachments.append(Attachment(safe_name(fn, f"attachment {i}{ext}"), ctype, payload, inline,
                                          str(part.get("Content-ID") or "").strip("<>") or None, i))
    return out


def reading_copy(p: Parsed) -> bytes:
    h = p.headers
    w = Writer(f"Email - {clip(h['subject'] or '(no subject)', 100)}")
    for label, key in (("From", "from"), ("Sent", "date"), ("To", "to"), ("Cc", "cc"), ("Subject", "subject")):
        if h.get(key):
            w.para(f"{label}: {h[key]}", bold=label == "Subject")
    if p.attachments:
        w.para(f"Attachments ({len(p.attachments)}): " + "; ".join(a.filename for a in p.attachments))
    if p.skipped_inline:
        w.line(f"Inline images not filed (logos, signatures): {p.skipped_inline}", size=8)
    w.space(1.2)
    w.para(p.body or "(no message text)")
    return w.finish()
