"""Arithmetic a receipt must satisfy. The model never grades itself."""

import datetime as dt

from .schema import Receipt


def close(a: float, b: float, currency: str) -> bool:
    # Naira receipts round tax lines to whole naira; allow a naira either way.
    return abs(a - b) <= (1 if currency == "NGN" else 0.02)


def check(r: Receipt, today: dt.date | None = None) -> list[str]:
    """Return human-readable problems; an empty list means it adds up."""
    if not r.is_receipt:
        return []
    today = today or dt.date.today()
    problems = []
    items = round(sum(i.amount for i in r.items), 2)
    if (
        r.items
        and r.subtotal is not None
        and not close(items, r.subtotal, r.currency)
    ):
        problems.append(f"items add up to {items}, subtotal says {r.subtotal}")
    base = r.subtotal if r.subtotal is not None else items
    expected = base + (0 if r.tax_included else r.tax) + r.tip + r.fees
    if not close(expected, r.total, r.currency):
        problems.append(
            f"subtotal + tax + tip + fees = {round(expected, 2)}, "
            f"total says {r.total}"
        )
    if r.date > today:
        problems.append(f"date {r.date} is in the future")
    elif (today - r.date).days > 3 * 365:
        problems.append(f"date {r.date} is more than three years old")
    if r.total <= 0:
        problems.append("total is zero or negative")
    return problems
