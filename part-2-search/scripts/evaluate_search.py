"""Score search and analytics against answers computed from data/truth.json.

    uv run --env-file .env python scripts/evaluate_search.py [--runs 3] [--raw]

The database must come from scripts/ingest_all.py, which keeps each
receipt's file name, so rows can be matched back to the truth.
"""

import argparse
import asyncio
import datetime as dt
import json
import sqlite3
from collections import defaultdict
from pathlib import Path

from shoebox import store
from shoebox.analytics import SpecError, run, to_spec
from shoebox.search import hybrid, keyword, semantic

DATA = Path(__file__).resolve().parents[2] / "data"
TODAY = dt.date(2026, 12, 12)

SEARCHES = {
    "coffee in October": ["r06"],
    "petrol": ["r11", "r12", "r13"],
    "fuel for the car": ["r11", "r12", "r13"],
    "hotel in London": ["r43"],
    "flight to London": ["r42"],
    "taxi from Heathrow": ["r27"],
    "medicine": ["r14", "r15"],
    "internet bill": ["r36", "r37", "r38"],
    "books": ["r41"],
    "electricity": ["r24", "r25"],
    "movie night": ["r26"],
    "groceries in London": ["r19"],
    "kettle": ["r30", "r31", "r32"],
    "subscriptions": ["r33", "r34", "r35", "r39", "r40"],
    "breakfast": ["r18", "r43"],
    "ride to the airport": ["r22", "r28"],
    "jollof": ["r10"],
    "laptop stand": ["r32"],
}


def month(t):
    return t["date"][:7]


# question -> (filter, group, metric) evaluated over truth.json
QUESTIONS = {
    "How much did I spend on transport in October?": (
        lambda t: t["category"] == "transport" and month(t) == "2026-10",
        None,
        "sum",
    ),
    "How many times did I buy from Brew & Co.?": (
        lambda t: t["merchant"] == "Brew & Co. Coffee",
        None,
        "count",
    ),
    "What did the London trip from 12 to 17 October cost?": (
        lambda t: "2026-10-12" <= t["date"] <= "2026-10-17",
        None,
        "sum",
    ),
    "How much have I spent at Bluecart?": (
        lambda t: t["merchant"] == "Bluecart",
        None,
        "sum",
    ),
    "How much did I spend in September?": (
        lambda t: month(t) == "2026-09",
        None,
        "sum",
    ),
    "What is my average grocery receipt?": (
        lambda t: t["category"] == "groceries",
        None,
        "avg",
    ),
    "How much did Streamly cost me this quarter?": (
        lambda t: t["merchant"] == "Streamly" and t["date"] >= "2026-10-01",
        None,
        "sum",
    ),
    "Dining spend by month": (
        lambda t: t["category"] == "dining",
        month,
        "sum",
    ),
    "Spending by category in November": (
        lambda t: month(t) == "2026-11",
        lambda t: t["category"],
        "sum",
    ),
    "How much have I spent on fuel since September?": (
        lambda t: t["category"] == "fuel" and t["date"] >= "2026-09-01",
        None,
        "sum",
    ),
}


def expected(truths, keep, group, metric) -> dict:
    buckets = defaultdict(list)
    for t in truths:
        if t["is_receipt"] and not t["duplicate_of"] and keep(t):
            g = group(t) if group else "all"
            buckets[(g, t["currency"])].append(t["total"])
    agg = {"sum": sum, "count": len, "avg": lambda v: sum(v) / len(v)}[metric]
    return {k: round(agg(v), 2) for k, v in buckets.items()}


def matches(got: list[dict], want: dict) -> bool:
    have = {(r["grp"], r["currency"]): r["value"] for r in got}
    return set(have) == set(want) and all(
        abs(have[k] - want[k]) <= 0.01 for k in want
    )


async def searches(db, file_of) -> None:
    methods = ("keyword", "meaning", "hybrid")
    print(f"{'query':<24}" + "".join(f"{m:>9}" for m in methods))
    recall, rr = defaultdict(float), defaultdict(float)
    for query, relevant in SEARCHES.items():
        k = 5
        results = {
            "keyword": keyword(db, query, k),
            "meaning": await semantic(db, query, k),
            "hybrid": await hybrid(db, query, k),
        }
        cells = []
        for name, ids in results.items():
            names = [file_of[i] for i in ids]
            found = set(names) & set(relevant)
            recall[name] += len(found) / len(relevant)
            first = next(
                (i for i, f in enumerate(names) if f in relevant), None
            )
            rr[name] += 0 if first is None else 1 / (first + 1)
            cells.append(f"{len(found)}/{len(relevant)}")
        print(f"{query:<24}" + "".join(f"{c:>9}" for c in cells))
    n = len(SEARCHES)
    for label, score in (
        ("mean recall@5", recall),
        ("mean reciprocal rank", rr),
    ):
        print(
            f"{label:<24}" + "".join(f"{score[m] / n:>9.2f}" for m in methods)
        )


async def questions(db, truths) -> int:
    right = 0
    for question, (keep, group, metric) in QUESTIONS.items():
        want = expected(truths, keep, group, metric)
        try:
            spec = await to_spec(db, question, today=TODAY)
            got = run(db, spec)
            ok = matches(got, want)
            shown = spec.model_dump_json(exclude_defaults=True)
            note = (
                ""
                if ok
                else f"\n     spec {shown}\n     got {got}\n     want {want}"
            )
        except SpecError as e:
            ok, note = False, f"  {e}"
        right += ok
        print(f"{'ok  ' if ok else 'MISS'} {question}{note}")
    print(f"{right}/{len(QUESTIONS)} questions answered correctly")
    return right


async def main(db_path: str, runs: int, raw: bool) -> None:
    db = sqlite3.connect(":memory:")
    store.connect(db_path).backup(db)  # work on a copy
    db.row_factory = sqlite3.Row
    if raw:  # undo merchant clean-up: names exactly as the model read them
        db.execute("UPDATE receipts SET merchant = merchant_raw")
        print("merchant names as read, not canonical\n")
    truths = json.loads((DATA / "truth.json").read_text())
    file_of = {
        r["id"]: Path(r["filename"]).stem
        for r in db.execute("SELECT id, filename FROM receipts")
    }
    if not raw:
        await searches(db, file_of)
    total = 0
    for i in range(runs):
        print(f"\nquestions, run {i + 1}")
        total += await questions(db, truths)
    print(f"\n{total}/{runs * len(QUESTIONS)} across {runs} run(s)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="shoebox.db")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--raw", action="store_true")
    a = ap.parse_args()
    asyncio.run(main(a.db, a.runs, a.raw))
