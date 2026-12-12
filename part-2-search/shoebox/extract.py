"""One Gemini call turns receipt content (image, PDF, text) into a Receipt."""

import asyncio
import os
import time

from google import genai
from pydantic import ValidationError

from .schema import Receipt

MODEL = os.environ.get("SHOEBOX_MODEL", "gemini-3.5-flash-lite")

INSTRUCTION = """\
You read receipts for a personal expense tracker.
Extract exactly what the receipt shows; never invent line items.
If the input is not proof of a payment, set is_receipt to false and fill
the other fields as best you can.
Dates: outside the US, receipts print day/month/year, and a two-digit
year is the last two digits of the year (20/11/26 is 20 November 2026).
US merchants print month/day/year.
"""

RECEIPT_FORMAT = {
    "type": "text",
    "mime_type": "application/json",
    "schema": Receipt.model_json_schema(),
}

_client: genai.Client | None = None


def client() -> genai.Client:
    global _client
    if _client is None:
        _client = genai.Client()  # reads GOOGLE_API_KEY
    return _client


TIMEOUT = float(os.environ.get("SHOEBOX_TIMEOUT", 60))  # seconds


async def create(**request):
    """interactions.create with a deadline and one retry.

    The SDK sets no read timeout by default, so a reply that never comes
    waits forever. One did, and stalled a batch for two hours.
    """
    for attempt in (1, 2):
        try:
            async with asyncio.timeout(TIMEOUT):
                return await client().aio.interactions.create(**request)
        except TimeoutError:
            if attempt == 2:
                raise


class ExtractionError(Exception):
    """The model's reply did not validate against Receipt."""


async def extract(
    content: list[dict],
    model: str = MODEL,
    instruction: str = INSTRUCTION,
) -> tuple[Receipt, dict]:
    started = time.perf_counter()
    interaction = await create(
        model=model,
        system_instruction=instruction,
        input=content,
        response_format=RECEIPT_FORMAT,
        store=False,  # stored by default; receipts are personal data
    )
    try:
        receipt = Receipt.model_validate_json(interaction.output_text)
    except ValidationError as e:
        raise ExtractionError(interaction.output_text) from e
    usage = interaction.usage
    return receipt, {
        "model": model,
        "seconds": round(time.perf_counter() - started, 1),
        "tokens": usage.total_tokens,
        "input_tokens": usage.total_input_tokens,
        "thinking_tokens": usage.total_thought_tokens or 0,
    }
