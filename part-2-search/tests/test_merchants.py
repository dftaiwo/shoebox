import pytest

from shoebox import store
from shoebox.merchants import canonical, key, same

from .conftest import receipt


@pytest.mark.parametrize(
    "a, b",
    [
        ("Ovia Fuel", "OVIA FUEL"),
        ("Bluecart", "Bluecart Retail Ltd"),
        ("Brew & Co. Coffee", "Brew and Co Coffee"),
        ("Mama Tee's Kitchen", "MAMA TEE'S KITCHEN"),
    ],
)
def test_variants_match(a, b):
    assert same(key(a), key(b))


@pytest.mark.parametrize(
    "a, b",
    [
        ("Zuma Ride", "Capital Cabs"),
        ("Bluecart", "Bluefin Grill"),
        ("Larder & Loaf", "Loaf"),
    ],
)
def test_different_merchants_do_not(a, b):
    assert not same(key(a), key(b))


def save(db, name, digest):
    return store.save(
        db,
        receipt(merchant=name),
        digest=digest,
        source="upload",
        filename=f"{digest}.jpg",
        mime_type="image/jpeg",
        problems=[],
        duplicate_of=None,
        model="m",
        merchant=canonical(db, name),
    )


def test_first_name_seen_wins(db):
    save(db, "Ovia Fuel", "a")
    save(db, "OVIA FUEL", "b")
    rows = db.execute("SELECT merchant, merchant_raw FROM receipts").fetchall()
    assert [tuple(r) for r in rows] == [
        ("Ovia Fuel", "Ovia Fuel"),
        ("Ovia Fuel", "OVIA FUEL"),
    ]
