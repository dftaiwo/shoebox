"""Turn an upload or a forwarded email into parts Gemini can read."""

import email
import html
import re
from dataclasses import dataclass, field
from email import policy
from email.utils import parseaddr

from google.genai import types

READABLE = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "image/heic",
    "application/pdf",
}


@dataclass
class Envelope:
    sender: str
    subject: str
    sent: str
    forwarded_for: list[str] = field(default_factory=list)
    parts: list[types.Part] = field(default_factory=list)


def from_upload(data: bytes, mime_type: str) -> list[types.Part]:
    if mime_type not in READABLE:
        raise ValueError(f"can't read {mime_type}; send an image or a PDF")
    return [types.Part.from_bytes(data=data, mime_type=mime_type)]


def html_to_text(markup: str) -> str:
    markup = re.sub(r"(?is)<(script|style).*?</\1>", "", markup)
    markup = re.sub(r"(?i)<(br|/p|/div|/tr|/h\d|/li)[^>]*>", "\n", markup)
    markup = re.sub(r"(?i)</t[dh]>", "  ", markup)
    text = html.unescape(re.sub(r"<[^>]+>", "", markup))
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def from_email(raw: bytes) -> Envelope:
    msg = email.message_from_bytes(raw, policy=policy.default)
    env = Envelope(
        sender=parseaddr(msg["From"] or "")[1].lower(),
        subject=str(msg["Subject"] or ""),
        sent=str(msg["Date"] or ""),
        forwarded_for=(msg["X-Forwarded-For"] or "").lower().split(),
    )
    body = msg.get_body(preferencelist=("plain", "html"))
    text = ""
    if body is not None:
        text = body.get_content()
        if body.get_content_type() == "text/html":
            text = html_to_text(text)
    env.parts.append(
        types.Part.from_text(
            text=(
                f"An email forwarded to my receipts inbox.\n"
                f"From: {msg['From']}\nSubject: {env.subject}\n"
                f"Email sent: {env.sent}\n\n{text}"
            )
        )
    )
    for att in msg.iter_attachments():
        mime = att.get_content_type()
        if mime in READABLE:
            env.parts.append(
                types.Part.from_bytes(data=att.get_content(), mime_type=mime)
            )
    return env
