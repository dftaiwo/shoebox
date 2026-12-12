"""One name per merchant, so totals by merchant add up."""

import re
import sqlite3

# Words that change the legal name, not the shop.
SUFFIXES = {"ltd", "limited", "plc", "inc", "llc", "nigeria", "uk"}


def key(name: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", name.casefold().replace("&", " and "))
    while words and words[-1] in SUFFIXES:
        words.pop()
    return words


def same(a: list[str], b: list[str]) -> bool:
    """Equal, or one is the other plus extra trailing words."""
    short, long = sorted((a, b), key=len)
    return bool(short) and long[: len(short)] == short


def canonical(db: sqlite3.Connection, raw: str) -> str:
    """The name already on file for this merchant, else `raw`."""
    k = key(raw)
    rows = db.execute(
        "SELECT merchant FROM receipts WHERE is_receipt "
        "GROUP BY merchant ORDER BY min(id)"
    )
    for (known,) in rows:
        if same(key(known), k):
            return known
    return raw
