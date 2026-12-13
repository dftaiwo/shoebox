"""Push every receipt in data/inbox through the real pipeline and score it.

    uv run --env-file .env python scripts/ingest_all.py [--db shoebox.db]

Uploads go in as uploads, .eml files as forwarded email, in date order, as
they would arrive. Then the stored rows are compared with data/truth.json.
"""

import argparse
import asyncio
import json
import os
import time
from pathlib import Path

from shoebox import store
from shoebox.ingest import ingest
from shoebox.sources import from_email, from_upload

DATA = Path(__file__).resolve().parents[2] / "data"
MIME = {".jpg": "image/jpeg", ".png": "image/png"}


async def main(db_path: str) -> None:
    Path(db_path).unlink(missing_ok=True)
    db = store.connect(db_path)
    truths = json.loads((DATA / "truth.json").read_text())
    by_row, escalated, started = {}, [], time.perf_counter()
    for t in sorted(truths, key=lambda t: (t["date"], t["id"])):
        path = DATA / "inbox" / t["extra"]["file"]
        data = path.read_bytes()
        if path.suffix == ".eml":
            parts, kw = (
                from_email(data).content,
                dict(
                    source="email",
                    filename=path.name,
                    mime_type="message/rfc822",
                ),
            )
        else:
            parts, kw = (
                from_upload(data, MIME[path.suffix]),
                dict(
                    source="upload",
                    filename=path.name,
                    mime_type=MIME[path.suffix],
                ),
            )
        out = await ingest(db, parts, data=data, **kw)
        by_row[out["id"]] = t
        if out["usage"]["model"] != "gemini-3.5-flash-lite":
            escalated.append(t["id"])
        print(
            f"{t['id']} {out['status']:<18} {out['usage']['model']:<22}"
            f"{out['usage']['seconds']:>5}s  "
            f"{'; '.join(out['escalated_because'])}"
        )
    total = time.perf_counter() - started

    rows = store.list_receipts(db)
    id_of = {row["id"]: by_row[row["id"]]["id"] for row in rows}
    wrong = []
    for row in rows:
        t = by_row[row["id"]]
        if not t["is_receipt"]:
            if row["is_receipt"]:
                wrong.append(f"{t['id']} stored a promotion as a receipt")
            continue
        for f in ("date", "currency", "category"):
            if row[f] != t[f]:
                wrong.append(f"{t['id']} {f}: want {t[f]} got {row[f]}")
        if abs(row["total"] - t["total"]) > 0.01:
            wrong.append(
                f"{t['id']} total: want {t['total']} got {row['total']}"
            )
        dup = id_of.get(row["duplicate_of"])
        if dup != t["duplicate_of"]:
            wrong.append(
                f"{t['id']} duplicate_of: want {t['duplicate_of']} got {dup}"
            )
    review = [by_row[r["id"]]["id"] for r in rows if r["problems"]]
    print(
        f"\n{len(rows)} stored in {total:.0f}s; escalated to the strong "
        f"model: {', '.join(escalated) or 'none'}; needs review: "
        f"{', '.join(review) or 'none'}"
    )
    print("\n".join(wrong) or "every stored field matches the truth")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=os.environ.get("SHOEBOX_DB", "shoebox.db"))
    asyncio.run(main(ap.parse_args().db))
