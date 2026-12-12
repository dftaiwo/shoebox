"""SQLite storage: one row per receipt, its items, and the original file."""

import datetime as dt
import hashlib
import json
import sqlite3
from pathlib import Path

from .schema import Receipt

SCHEMA = """
CREATE TABLE IF NOT EXISTS receipts (
    id INTEGER PRIMARY KEY,
    sha256 TEXT UNIQUE NOT NULL,
    source TEXT NOT NULL,          -- upload | email
    filename TEXT NOT NULL,
    mime_type TEXT NOT NULL,
    received_at TEXT NOT NULL,
    is_receipt INTEGER NOT NULL,
    merchant TEXT, merchant_raw TEXT, summary TEXT, date TEXT, currency TEXT,
    subtotal REAL, tax REAL, tax_included INTEGER, tip REAL, fees REAL,
    total REAL,
    payment_method TEXT, category TEXT,
    problems TEXT NOT NULL,        -- JSON list from checks.check
    duplicate_of INTEGER REFERENCES receipts(id),
    model TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS items (
    receipt_id INTEGER NOT NULL REFERENCES receipts(id),
    description TEXT, quantity REAL, amount REAL
);
"""


def connect(path: str | Path) -> sqlite3.Connection:
    from .search import SCHEMA as SEARCH_SCHEMA

    db = sqlite3.connect(path, check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA + SEARCH_SCHEMA)
    return db


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def by_hash(db: sqlite3.Connection, digest: str) -> int | None:
    row = db.execute(
        "SELECT id FROM receipts WHERE sha256 = ?", (digest,)
    ).fetchone()
    return row["id"] if row else None


def find_duplicate(db: sqlite3.Connection, r: Receipt) -> int | None:
    """Same amount, same currency, within a day: probably the same payment.

    A photo of the paper slip and the bank's debit alert never match byte
    for byte, and merchant names differ ("Brew & Co. Coffee" against
    "POS PURCHASE BREW AND CO VI"), so match on what both must agree on.
    """
    if not r.is_receipt:
        return None
    day = dt.timedelta(days=1)
    row = db.execute(
        """SELECT id FROM receipts
           WHERE is_receipt AND duplicate_of IS NULL
             AND currency = ? AND abs(total - ?) < 0.005
             AND date BETWEEN ? AND ?
           ORDER BY id LIMIT 1""",
        (
            r.currency,
            r.total,
            (r.date - day).isoformat(),
            (r.date + day).isoformat(),
        ),
    ).fetchone()
    return row["id"] if row else None


def save(
    db,
    r: Receipt,
    *,
    digest,
    source,
    filename,
    mime_type,
    problems,
    duplicate_of,
    model,
    merchant=None,
) -> int:
    cur = db.execute(
        """INSERT INTO receipts (sha256, source, filename, mime_type,
           received_at, is_receipt, merchant, merchant_raw, summary, date,
           currency, subtotal, tax,
           tax_included, tip, fees, total, payment_method, category, problems,
           duplicate_of, model)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            digest,
            source,
            filename,
            mime_type,
            dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            r.is_receipt,
            merchant or r.merchant,
            r.merchant,
            r.summary,
            r.date.isoformat(),
            r.currency.upper(),
            r.subtotal,
            r.tax,
            r.tax_included,
            r.tip,
            r.fees,
            r.total,
            r.payment_method,
            r.category,
            json.dumps(problems),
            duplicate_of,
            model,
        ),
    )
    db.executemany(
        "INSERT INTO items VALUES (?,?,?,?)",
        [(cur.lastrowid, i.description, i.quantity, i.amount) for i in r.items],
    )
    db.commit()
    return cur.lastrowid


def list_receipts(db: sqlite3.Connection) -> list[dict]:
    rows = db.execute("SELECT * FROM receipts ORDER BY date DESC, id DESC")
    out = []
    for row in rows:
        d = dict(row)
        d["problems"] = json.loads(d["problems"])
        out.append(d)
    return out
