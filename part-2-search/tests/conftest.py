import array
import datetime as dt
import hashlib
from pathlib import Path

import pytest

from shoebox import app as app_module
from shoebox import ingest as ingest_module
from shoebox import search
from shoebox import store
from shoebox.schema import LineItem, Receipt

INBOX = Path(__file__).resolve().parents[2] / "data" / "inbox"


def receipt(**kw) -> Receipt:
    base = dict(
        is_receipt=True,
        merchant="Brew & Co. Coffee",
        summary="Two flat whites",
        date=dt.date(2026, 10, 2),
        currency="NGN",
        items=[LineItem(description="Flat White", quantity=2, amount=9000)],
        subtotal=9000,
        tax=675,
        tax_included=False,
        tip=0,
        total=9675,
        payment_method="card",
        category="dining",
    )
    return Receipt(**(base | kw))


class ScriptedExtract:
    """Stands in for extract(): a fixed Receipt per model, calls recorded."""

    def __init__(self, by_model: dict[str, Receipt]):
        self.by_model, self.calls = by_model, []

    async def __call__(self, content, model, **_):
        self.calls.append(model)
        return self.by_model[model], {
            "model": model,
            "seconds": 0,
            "tokens": 0,
            "thinking_tokens": 0,
        }


async def fake_embed(texts: list[str]) -> list[array.array]:
    """Stable 8-number vectors from a hash; no API call."""
    return [
        array.array("f", hashlib.sha256(t.encode()).digest()[:8]) for t in texts
    ]


@pytest.fixture(autouse=True)
def no_embedding_calls(request, monkeypatch):
    if "live" not in request.keywords:
        monkeypatch.setattr(search, "embed", fake_embed)


@pytest.fixture
def db(tmp_path, monkeypatch):
    conn = store.connect(tmp_path / "test.db")
    monkeypatch.setattr(app_module, "db", conn)
    monkeypatch.setattr(ingest_module, "FILES", tmp_path / "files")
    monkeypatch.setattr(app_module, "FILES", tmp_path / "files")
    return conn


@pytest.fixture
def scripted(monkeypatch):
    def install(fast: Receipt, strong: Receipt | None = None):
        fake = ScriptedExtract(
            {ingest_module.FAST: fast, ingest_module.STRONG: strong or fast}
        )
        monkeypatch.setattr(ingest_module, "extract", fake)
        return fake

    return install
