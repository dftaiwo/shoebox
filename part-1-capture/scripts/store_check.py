"""Is an interaction stored by default, and what does storing cost in time?

uv run --env-file .env python scripts/store_check.py
"""

import statistics
import time
from pathlib import Path

from google import genai

from shoebox.extract import INSTRUCTION, RECEIPT_FORMAT

c = genai.Client()
data = (Path("../data/inbox/r20.png")).read_bytes()


def call(**kw):
    t = time.perf_counter()
    it = c.interactions.create(
        model="gemini-3.5-flash-lite",
        system_instruction=INSTRUCTION,
        input=[{"type": "image", "mime_type": "image/png", "data": data}],
        response_format=RECEIPT_FORMAT,
        **kw,
    )
    return it, time.perf_counter() - t


it, _ = call()
print("default: id", it.id is not None)
try:
    got = c.interactions.get(it.id)
    print("default: retrievable by id ->", got.status)
except Exception as e:
    print("default: get failed:", type(e).__name__, str(e)[:120])
it2, _ = call(store=False)
try:
    c.interactions.get(it2.id)
    print("store=False: still retrievable")
except Exception as e:
    print("store=False: get ->", type(e).__name__, str(e)[:120])
ts = {"default": [], "store=False": []}
for i in range(12):
    for label, kw in [("default", {}), ("store=False", {"store": False})][
        :: (1 if i % 2 else -1)
    ]:
        ts[label].append(call(**kw)[1])
for k, v in ts.items():
    print(f"{k:<12} median {statistics.median(v):.2f}s")
