"""Turn an upload or a forwarded email into Interactions API content."""

import email
import html
import re
from dataclasses import dataclass, field
from email import policy
from email.utils import parseaddr

KIND = {
    "image/jpeg": "image",
    "image/png": "image",
    "image/webp": "image",
    "image/heic": "image",
    "application/pdf": "document",
}


@dataclass
class Envelope:
    sender: str
    subject: str
    sent: str
    forwarded_for: list[str] = field(default_factory=list)
    content: list[dict] = field(default_factory=list)


def item(data: bytes, mime_type: str) -> dict:
    if mime_type not in KIND:
        raise ValueError(f"can't read {mime_type}; send an image or a PDF")
    return {"type": KIND[mime_type], "mime_type": mime_type, "data": data}


def from_upload(data: bytes, mime_type: str) -> list[dict]:
    return [item(data, mime_type)]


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
    env.content.append(
        {
            "type": "text",
            "text": (
                f"An email forwarded to my receipts inbox.\n"
                f"From: {msg['From']}\nSubject: {env.subject}\n"
                f"Email sent: {env.sent}\n\n{text}"
            ),
        }
    )
    for att in msg.iter_attachments():
        if att.get_content_type() in KIND:
            env.content.append(item(att.get_content(), att.get_content_type()))
    return env
