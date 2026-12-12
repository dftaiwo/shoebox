"""Keyword search (SQLite FTS5) and meaning search (embeddings), fused."""

import array
import asyncio
import re
import sqlite3

from google.genai import types

from .extract import TIMEOUT, client

EMBED_MODEL = "gemini-embedding-2"
DIMS = 768  # gemini-embedding-2 normalises truncated vectors itself

SCHEMA = """
CREATE VIRTUAL TABLE IF NOT EXISTS receipts_fts USING fts5(
    merchant, summary, items, category, tokenize='porter unicode61'
);
CREATE TABLE IF NOT EXISTS vectors (
    receipt_id INTEGER PRIMARY KEY REFERENCES receipts(id),
    vector BLOB NOT NULL
);
"""


def document_text(row: sqlite3.Row, items: list[str]) -> str:
    return (
        f"title: {row['merchant']} | text: {row['summary']}. "
        f"{row['category']}. {'; '.join(items)}. {row['date']}"
    )


async def embed(texts: list[str]) -> list[array.array]:
    # One Content per text: several parts in one Content would come back
    # as a single, aggregated embedding.
    async with asyncio.timeout(TIMEOUT):
        result = await client().aio.models.embed_content(
            model=EMBED_MODEL,
            contents=[types.Content(parts=[types.Part(text=t)]) for t in texts],
            config=types.EmbedContentConfig(output_dimensionality=DIMS),
        )
    return [array.array("f", e.values) for e in result.embeddings]


async def index(db: sqlite3.Connection, receipt_id: int) -> None:
    row = db.execute(
        "SELECT * FROM receipts WHERE id = ?", (receipt_id,)
    ).fetchone()
    if not row["is_receipt"] or row["duplicate_of"]:
        return  # promotions and duplicates stay out of search
    items = [
        r[0]
        for r in db.execute(
            "SELECT description FROM items WHERE receipt_id = ?", (receipt_id,)
        )
    ]
    db.execute(
        "INSERT INTO receipts_fts (rowid, merchant, summary, items, category) "
        "VALUES (?, ?, ?, ?, ?)",
        (
            receipt_id,
            row["merchant"],
            row["summary"],
            " ".join(items),
            row["category"],
        ),
    )
    [vector] = await embed([document_text(row, items)])
    db.execute(
        "INSERT OR REPLACE INTO vectors VALUES (?, ?)",
        (receipt_id, vector.tobytes()),
    )
    db.commit()


STOPWORDS = {
    "a",
    "an",
    "and",
    "at",
    "for",
    "from",
    "i",
    "in",
    "my",
    "of",
    "on",
    "the",
    "to",
    "with",
}


def keyword(db: sqlite3.Connection, query: str, k: int) -> list[int]:
    words = [w for w in re.findall(r"\w+", query.lower()) if w not in STOPWORDS]
    if not words:
        return []
    match = " OR ".join(f'"{w}"' for w in words)
    rows = db.execute(
        "SELECT rowid FROM receipts_fts WHERE receipts_fts MATCH ? "
        "ORDER BY bm25(receipts_fts) LIMIT ?",
        (match, k),
    )
    return [r[0] for r in rows]


async def semantic(db: sqlite3.Connection, query: str, k: int) -> list[int]:
    [q] = await embed([f"task: search result | query: {query}"])
    scored = []
    for rid, blob in db.execute("SELECT receipt_id, vector FROM vectors"):
        v = array.array("f")
        v.frombytes(blob)
        scored.append((sum(a * b for a, b in zip(q, v)), rid))
    return [rid for _, rid in sorted(scored, reverse=True)[:k]]


def fuse(*rankings: list[int], k: int = 60) -> list[int]:
    """Reciprocal rank fusion: reward ids ranked high in any list."""
    score: dict[int, float] = {}
    for ranking in rankings:
        for rank, rid in enumerate(ranking):
            score[rid] = score.get(rid, 0) + 1 / (k + rank + 1)
    return sorted(score, key=score.get, reverse=True)


async def hybrid(db: sqlite3.Connection, query: str, k: int = 5) -> list[int]:
    wide = 20
    return fuse(keyword(db, query, wide), await semantic(db, query, wide))[:k]
