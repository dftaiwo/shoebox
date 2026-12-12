import datetime as dt

from shoebox.ingest import FAST, STRONG, ingest

from .conftest import receipt

ARGS = dict(source="upload", filename="r.jpg", mime_type="image/jpeg")


async def test_a_receipt_that_adds_up_uses_one_cheap_call(db, scripted):
    fake = scripted(receipt())
    out = await ingest(db, [], data=b"1", **ARGS)
    assert out["status"] == "stored" and fake.calls == [FAST]


async def test_failed_checks_escalate_to_the_stronger_model(db, scripted):
    fake = scripted(receipt(date=dt.date(2020, 11, 26)), receipt())
    out = await ingest(db, [], data=b"1", **ARGS)
    assert fake.calls == [FAST, STRONG]
    assert out["status"] == "stored" and out["usage"]["model"] == STRONG


async def test_escalation_that_does_not_help_keeps_the_flag(db, scripted):
    bad = receipt(total=1)
    scripted(bad, bad)
    out = await ingest(db, [], data=b"1", **ARGS)
    assert out["status"] == "needs review"
    assert out["problems"] == [
        "subtotal + tax + tip + fees = 9675.0, total says 1.0"
    ]


async def test_the_same_file_twice_never_calls_the_model(db, scripted):
    fake = scripted(receipt())
    await ingest(db, [], data=b"same bytes", **ARGS)
    out = await ingest(db, [], data=b"same bytes", **ARGS)
    assert out["status"] == "already stored" and fake.calls == [FAST]


async def test_a_bank_alert_for_a_stored_receipt_is_a_duplicate(db, scripted):
    scripted(receipt())
    first = await ingest(db, [], data=b"photo", **ARGS)
    scripted(receipt(merchant="Brew and Co VI", items=[], subtotal=None))
    out = await ingest(db, [], data=b"alert", **ARGS)
    assert out["status"] == "possible duplicate"
    assert out["duplicate_of"] == first["id"]
