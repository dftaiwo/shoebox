import datetime as dt

from shoebox import store

from .conftest import receipt


def save(db, r, digest):
    return store.save(
        db,
        r,
        digest=digest,
        source="upload",
        filename="f",
        mime_type="image/jpeg",
        problems=[],
        duplicate_of=None,
        model="m",
    )


def test_same_amount_within_a_day_is_a_duplicate(db):
    first = save(db, receipt(), "a")
    alert = receipt(
        merchant="BREW AND CO VI",
        items=[],
        subtotal=None,
        tax=0,
        date=dt.date(2026, 10, 3),
    )
    assert store.find_duplicate(db, alert) == first


def test_two_days_apart_is_not(db):
    save(db, receipt(), "a")
    assert store.find_duplicate(db, receipt(date=dt.date(2026, 10, 4))) is None


def test_other_currency_is_not(db):
    save(db, receipt(), "a")
    assert store.find_duplicate(db, receipt(currency="GBP")) is None


def test_items_are_stored(db):
    rid = save(db, receipt(), "a")
    rows = db.execute(
        "SELECT description, amount FROM items WHERE receipt_id = ?", (rid,)
    ).fetchall()
    assert [tuple(r) for r in rows] == [("Flat White", 9000)]
