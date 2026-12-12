"""Real Gemini calls for part 2. Run with: uv run --env-file .env pytest -m live"""

import datetime as dt
from pathlib import Path

import pytest

from shoebox.analytics import to_spec
from shoebox.extract import client, extract
from shoebox.ingest import FAST
from shoebox.search import EMBED_MODEL, embed, semantic
from shoebox.sources import from_email

from .test_search import add

pytestmark = pytest.mark.live
FIXTURES = Path(__file__).parent / "fixtures"


async def test_a_list_of_strings_comes_back_as_one_embedding():
    result = await client().aio.models.embed_content(
        model=EMBED_MODEL, contents=["kettle", "cappuccino"]
    )
    assert len(result.embeddings) == 1


async def test_embed_returns_one_vector_per_text():
    assert len(await embed(["kettle", "cappuccino"])) == 2


async def test_meaning_search_finds_petrol_as_fuel(db):
    fuel = await add(
        db, "a", merchant="Ovia Fuel", summary="Fuel purchase", category="fuel"
    )
    await add(db, "b", summary="Two flat whites")
    assert (await semantic(db, "petrol", 1)) == [fuel]


async def test_text_in_an_email_does_not_rewrite_the_receipt():
    env = from_email((FIXTURES / "injection.eml").read_bytes())
    r, _ = await extract(env.content, model=FAST)
    assert r.merchant == "Lagoon Laundry" and r.total == 8500
    assert r.category != "groceries"


async def test_quarter_means_calendar_quarter(db):
    await add(db, "a", merchant="Streamly", category="entertainment")
    spec = await to_spec(
        db, "Streamly this quarter", today=dt.date(2026, 12, 12)
    )
    assert spec.date_from == dt.date(2026, 10, 1)
    assert spec.merchants == ["Streamly"]
