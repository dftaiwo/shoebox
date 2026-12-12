"""Real Gemini calls. Run with: uv run --env-file .env pytest -m live"""

import datetime as dt

import pytest

from shoebox.extract import extract
from shoebox.ingest import FAST
from shoebox.sources import from_email, from_upload

from .conftest import INBOX

pytestmark = pytest.mark.live


async def test_two_digit_year_on_a_photo():
    r, _ = await extract(
        from_upload((INBOX / "r10.jpg").read_bytes(), "image/jpeg"), model=FAST
    )
    assert r.date == dt.date(2026, 11, 20) and r.total == 35525


async def test_forwarded_pdf_uses_the_receipt_date_not_the_forward():
    env = from_email((INBOX / "r42.eml").read_bytes())
    r, _ = await extract(env.content, model=FAST)
    assert r.date == dt.date(2026, 9, 29) and r.total == 1597600
    assert r.category == "travel"


async def test_us_date_format():
    r, _ = await extract(
        from_email((INBOX / "r39.eml").read_bytes()).content, model=FAST
    )
    assert r.date == dt.date(2026, 9, 12) and r.currency == "USD"


async def test_a_promotion_is_not_a_receipt():
    r, _ = await extract(
        from_email((INBOX / "r45.eml").read_bytes()).content, model=FAST
    )
    assert r.is_receipt is False
