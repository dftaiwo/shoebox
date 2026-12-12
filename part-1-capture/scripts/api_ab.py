"""Same receipts, same model, alternating generateContent and Interactions.

uv run --env-file .env python scripts/api_ab.py [--rounds 3]
"""

import argparse
import json
import statistics
import time
from pathlib import Path

from google import genai
from google.genai import types

from shoebox.extract import INSTRUCTION, RECEIPT_FORMAT
from shoebox.schema import Receipt

DATA = Path(__file__).resolve().parents[2] / "data"
MODEL = "gemini-3.5-flash-lite"
client = genai.Client()


def via_generate_content(data: bytes, mime: str) -> float:
    started = time.perf_counter()
    r = client.models.generate_content(
        model=MODEL,
        contents=[types.Part.from_bytes(data=data, mime_type=mime)],
        config=types.GenerateContentConfig(
            system_instruction=INSTRUCTION,
            response_mime_type="application/json",
            response_schema=Receipt,
        ),
    )
    Receipt.model_validate_json(r.text)
    return time.perf_counter() - started


def via_interactions(data: bytes, mime: str) -> float:
    started = time.perf_counter()
    it = client.interactions.create(
        model=MODEL,
        system_instruction=INSTRUCTION,
        input=[{"type": "image", "mime_type": mime, "data": data}],
        response_format=RECEIPT_FORMAT,
    )
    Receipt.model_validate_json(it.output_text)
    return time.perf_counter() - started


def main(rounds: int) -> None:
    truths = json.loads((DATA / "truth.json").read_text())
    files = [t["extra"]["file"] for t in truths if t["source"] != "email"]
    times = {"generate_content": [], "interactions": []}
    for n in range(rounds):
        for i, name in enumerate(files):
            data = (DATA / "inbox" / name).read_bytes()
            mime = "image/jpeg" if name.endswith(".jpg") else "image/png"
            pair = [
                ("generate_content", via_generate_content),
                ("interactions", via_interactions),
            ]
            if (i + n) % 2:  # alternate which API goes first
                pair.reverse()
            for label, call in pair:
                times[label].append(call(data, mime))
    for label, ts in times.items():
        q = statistics.quantiles(ts, n=10)
        print(
            f"{label:<17} n={len(ts)}  median {statistics.median(ts):.2f}s"
            f"  p90 {q[-1]:.2f}s"
        )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--rounds", type=int, default=3)
    main(ap.parse_args().rounds)
