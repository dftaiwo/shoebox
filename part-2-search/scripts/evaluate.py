"""Score extraction against the known answers in data/truth.json.

uv run --env-file .env python scripts/evaluate.py [--model M] [--runs N]
"""

import argparse
import asyncio
import json
import re
import statistics
from collections import defaultdict
from pathlib import Path

from shoebox.extract import MODEL, ExtractionError, extract
from shoebox.sources import from_email, from_upload

DATA = Path(__file__).resolve().parents[2] / "data"
# USD per 1M tokens, paid Standard tier, aistudio.google.com/docs/pricing,
# read 2026-12-12. Output prices include thinking tokens.
PRICE = {
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.8-flash": (0.75, 3.75),  # doubles on 2027-01-01
    "gemini-4-hydrogen": (1.50, 7.50),
}
FIELDS = ("is_receipt", "merchant", "date", "currency", "total", "category")
MIME = {".jpg": "image/jpeg", ".png": "image/png"}


def norm(name: str) -> str:
    name = name.lower().replace("&", "and")
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\b(the|co|ltd|inc)\b", "", name))


def score(truth: dict, got) -> dict[str, bool]:
    s = {"is_receipt": got.is_receipt == truth["is_receipt"]}
    if not truth["is_receipt"]:
        return s
    a, b = norm(truth["merchant"]), norm(got.merchant)
    s["merchant"] = a in b or b in a
    s["date"] = got.date.isoformat() == truth["date"]
    s["currency"] = got.currency.upper() == truth["currency"]
    s["total"] = abs(got.total - truth["total"]) <= (
        1 if truth["currency"] == "NGN" else 0.01
    )
    s["category"] = got.category == truth["category"]
    return s


def content_for(truth: dict):
    path = DATA / "inbox" / truth["extra"]["file"]
    if path.suffix == ".eml":
        return from_email(path.read_bytes()).content
    return from_upload(path.read_bytes(), MIME[path.suffix])


async def run_one(truth, model, sem):
    async with sem:
        try:
            got, usage = await extract(content_for(truth), model=model)
        except ExtractionError as e:
            return truth, None, {"error": str(e)[:200]}
        return truth, got, usage


async def main(model: str, runs: int, only: str | None) -> None:
    truths = json.loads((DATA / "truth.json").read_text())
    if only:
        truths = [t for t in truths if t["id"] in only.split(",")]
    sem = asyncio.Semaphore(8)
    tally = defaultdict(lambda: defaultdict(list))
    seconds, tokens, misses, costs = [], [], [], []
    for _ in range(runs):
        results = await asyncio.gather(
            *(run_one(t, model, sem) for t in truths)
        )
        for truth, got, usage in results:
            if got is None:
                misses.append(f"{truth['id']} {usage['error']}")
                continue
            seconds.append(usage["seconds"])
            tokens.append(usage["tokens"])
            p_in, p_out = PRICE.get(model, (0, 0))
            out_tokens = usage["tokens"] - usage["input_tokens"]
            costs.append(
                (usage["input_tokens"] * p_in + out_tokens * p_out) / 1e6
            )
            for f, ok in score(truth, got).items():
                tally[truth["source"]][f].append(ok)
                tally["all"][f].append(ok)
                if not ok:
                    want = truth[f] if f != "date" else truth["date"]
                    have = getattr(got, f)
                    misses.append(
                        f"{truth['id']} {truth['source']:<10} "
                        f"{f:<10} want {want!r} got {have!r}"
                    )
    print(f"model {model}, {len(truths)} receipts x {runs} run(s)")
    print(f"{'source':<11}" + "".join(f"{f:>11}" for f in FIELDS))
    for src in ("photo", "screenshot", "email", "all"):
        row = tally[src]
        cells = [
            f"{sum(row[f])}/{len(row[f])}" if row[f] else "-" for f in FIELDS
        ]
        print(f"{src:<11}" + "".join(f"{c:>11}" for c in cells))
    print(
        f"median {statistics.median(seconds):.1f}s per receipt, "
        f"median {statistics.median(tokens):.0f} tokens, "
        f"${1000 * statistics.mean(costs):.2f} per 1,000 receipts"
    )
    print("\n".join(sorted(misses)) or "no misses")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--only")
    a = ap.parse_args()
    asyncio.run(main(a.model, a.runs, a.only))
