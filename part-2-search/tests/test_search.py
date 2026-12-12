import datetime as dt

from shoebox import store
from shoebox.analytics import QuerySpec, run
from shoebox.schema import LineItem
from shoebox.search import fuse, hybrid, index, keyword

from .conftest import receipt


async def add(db, digest, duplicate_of=None, **kw):
    rid = store.save(
        db,
        receipt(**kw),
        digest=digest,
        source="upload",
        filename=f"{digest}.jpg",
        mime_type="image/jpeg",
        problems=[],
        duplicate_of=duplicate_of,
        model="m",
    )
    await index(db, rid)
    return rid


def test_fusion_rewards_agreement():
    assert fuse([1, 2, 3], [3, 1, 4])[:2] == [1, 3]


async def test_keyword_finds_items_and_ignores_stopwords(db):
    kettle = await add(
        db,
        "a",
        merchant="Bluecart",
        summary="Kettle and delivery",
        items=[LineItem(description="Kettle, 1.7L", quantity=1, amount=9000)],
        category="shopping",
    )
    await add(db, "b", summary="Coffee for the team")
    assert keyword(db, "the kettle", 5) == [kettle]
    assert keyword(db, "the", 5) == []


async def test_promotions_and_duplicates_stay_out(db):
    first = await add(db, "a")
    await add(db, "b", duplicate_of=first)
    await add(db, "c", is_receipt=False, summary="Flat white offer")
    assert await hybrid(db, "flat white", 5) == [first]


async def spend(db):
    await add(db, "a", date=dt.date(2026, 10, 2), total=9675)
    await add(db, "b", date=dt.date(2026, 11, 4), total=5000)
    await add(db, "c", date=dt.date(2026, 10, 13), currency="GBP", total=12.5)
    await add(db, "d", date=dt.date(2026, 10, 2), total=9675, duplicate_of=1)


async def test_totals_never_mix_currencies(db):
    await spend(db)
    rows = run(
        db,
        QuerySpec(
            metric="total_spent", date_from="2026-10-01", date_to="2026-10-31"
        ),
    )
    assert rows == [
        {"grp": "all", "currency": "GBP", "value": 12.5},
        {"grp": "all", "currency": "NGN", "value": 9675},
    ]


async def test_group_by_month_skips_the_duplicate(db):
    await spend(db)
    rows = run(
        db,
        QuerySpec(
            metric="receipt_count", group_by="month", categories=["dining"]
        ),
    )
    assert [(r["grp"], r["currency"], r["value"]) for r in rows] == [
        ("2026-10", "GBP", 1),
        ("2026-10", "NGN", 1),
        ("2026-11", "NGN", 1),
    ]
