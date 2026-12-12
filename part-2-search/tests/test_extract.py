import asyncio
from types import SimpleNamespace

import pytest

from shoebox import extract


class Hangs:
    """An interactions client whose first `hangs` calls never answer."""

    def __init__(self, hangs: int):
        self.hangs, self.calls = hangs, 0
        self.aio = SimpleNamespace(interactions=self)

    async def create(self, **request):
        self.calls += 1
        if self.calls <= self.hangs:
            await asyncio.sleep(3600)
        return "answer"


@pytest.fixture
def fast_timeout(monkeypatch):
    monkeypatch.setattr(extract, "TIMEOUT", 0.05)


async def test_a_hung_call_is_retried_once(monkeypatch, fast_timeout):
    fake = Hangs(hangs=1)
    monkeypatch.setattr(extract, "client", lambda: fake)
    assert await extract.create(model="m") == "answer"
    assert fake.calls == 2


async def test_two_hung_calls_raise(monkeypatch, fast_timeout):
    fake = Hangs(hangs=2)
    monkeypatch.setattr(extract, "client", lambda: fake)
    with pytest.raises(TimeoutError):
        await extract.create(model="m")
    assert fake.calls == 2
