import datetime as dt

from shoebox.checks import check
from shoebox.schema import LineItem

from .conftest import receipt

TODAY = dt.date(2026, 12, 12)


def test_a_receipt_that_adds_up_has_no_problems():
    assert check(receipt(), TODAY) == []


def test_items_that_do_not_match_the_subtotal():
    r = receipt(
        items=[LineItem(description="Flat White", quantity=1, amount=4500)]
    )
    assert check(r, TODAY) == ["items add up to 4500.0, subtotal says 9000.0"]


def test_wrong_total():
    assert check(receipt(total=9000), TODAY) == [
        "subtotal + tax + tip + fees = 9675.0, total says 9000.0"
    ]


def test_tax_included_is_not_added_again():
    r = receipt(
        currency="GBP",
        subtotal=15.60,
        tax=2.60,
        tax_included=True,
        total=15.60,
        items=[LineItem(description="x", quantity=1, amount=15.60)],
    )
    assert check(r, TODAY) == []


def test_naira_rounding_is_tolerated():
    assert check(receipt(total=9676), TODAY) == []


def test_two_digit_year_misread_is_caught():
    # 20/11/26 read as year/month/day gives 2020-11-26.
    problems = check(receipt(date=dt.date(2020, 11, 26)), TODAY)
    assert problems == ["date 2020-11-26 is more than three years old"]


def test_future_date():
    assert "in the future" in check(receipt(date=dt.date(2027, 1, 5)), TODAY)[0]


def test_not_a_receipt_is_not_checked():
    assert check(receipt(is_receipt=False, total=0), TODAY) == []


def test_delivery_fee_outside_the_subtotal():
    r = receipt(
        subtotal=45900,
        tax=0,
        fees=2500,
        total=48400,
        items=[LineItem(description="Earbuds", quantity=1, amount=45900)],
    )
    assert check(r, TODAY) == []
