"""One Gemini call turns receipt parts (image, PDF, text) into a Receipt."""

import os
import time

from google import genai
from google.genai import types

from .schema import Receipt

MODEL = os.environ.get("SHOEBOX_MODEL", "gemini-3.8-flash")

INSTRUCTION = """\
You read receipts for a personal expense tracker.
Extract exactly what the receipt shows; never invent line items.
If the input is not proof of a payment, set is_receipt to false and fill
the other fields as best you can.
Dates: outside the US, receipts print day/month/year, and a two-digit
year is the last two digits of the year (20/11/26 is 20 November 2026).
US merchants print month/day/year.
"""

_client: genai.Client | None = None


def client() -> genai.Client:
    global _client
    if _client is None:
        _client = genai.Client()  # reads GOOGLE_API_KEY
    return _client


class ExtractionError(Exception):
    """The model's reply did not validate against Receipt."""


async def extract(
    parts: list[types.Part],
    model: str = MODEL,
    instruction: str = INSTRUCTION,
    thinking: str | None = None,
) -> tuple[Receipt, dict]:
    started = time.perf_counter()
    response = await client().aio.models.generate_content(
        model=model,
        contents=parts,
        config=types.GenerateContentConfig(
            system_instruction=instruction,
            response_mime_type="application/json",
            response_schema=Receipt,
            thinking_config=types.ThinkingConfig(thinking_level=thinking)
            if thinking
            else None,
        ),
    )
    # parsed is None, not an exception, when the JSON fails validation.
    if response.parsed is None:
        raise ExtractionError(response.text)
    usage = response.usage_metadata
    return response.parsed, {
        "model": model,
        "seconds": round(time.perf_counter() - started, 1),
        "tokens": usage.total_token_count,
        "thinking_tokens": usage.thoughts_token_count or 0,
    }
