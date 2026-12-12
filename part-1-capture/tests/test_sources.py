import pytest

from shoebox.sources import from_email, from_upload

from .conftest import INBOX


def test_forwarded_html_email_becomes_one_text_part():
    env = from_email((INBOX / "r30.eml").read_bytes())
    assert env.sender == "femi@example.com"
    assert env.subject.startswith("Fwd: Your Bluecart order")
    [part] = env.parts
    assert "Forwarded message" in part.text
    assert "Order total" in part.text and "<td" not in part.text


def test_pdf_attachment_is_passed_through():
    env = from_email((INBOX / "r42.eml").read_bytes())
    assert [p.inline_data.mime_type for p in env.parts[1:]] == [
        "application/pdf"
    ]
    assert env.parts[1].inline_data.data.startswith(b"%PDF")


def test_auto_forward_keeps_original_sender():
    env = from_email((INBOX / "r33.eml").read_bytes())
    assert env.sender == "billing@streamly.example"
    assert "femi@example.com" in env.forwarded_for


def test_plain_text_email():
    env = from_email((INBOX / "r41.eml").read_bytes())
    assert "Things Fall Apart" in env.parts[0].text


def test_upload_rejects_unreadable_types():
    assert from_upload(b"x", "image/png")[0].inline_data.mime_type == (
        "image/png"
    )
    with pytest.raises(ValueError, match="can't read text/plain"):
        from_upload(b"x", "text/plain")
