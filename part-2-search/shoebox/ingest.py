"""Every receipt, whatever its source, goes through the same steps."""

import os
from pathlib import Path

from . import search, store
from .checks import check
from .extract import extract
from .merchants import canonical

FAST = os.environ.get("SHOEBOX_FAST_MODEL", "gemini-3.5-flash-lite")
STRONG = os.environ.get("SHOEBOX_STRONG_MODEL", "gemini-4-hydrogen")
FILES = Path(os.environ.get("SHOEBOX_FILES", "files"))


async def ingest(
    db,
    content: list[dict],
    *,
    data: bytes,
    source: str,
    filename: str,
    mime_type: str,
) -> dict:
    digest = store.sha256(data)
    if (existing := store.by_hash(db, digest)) is not None:
        return {"id": existing, "status": "already stored"}

    receipt, usage = await extract(content, model=FAST)
    problems = escalated_because = check(receipt)
    if problems:  # escalate once to the stronger model
        retry, retry_usage = await extract(content, model=STRONG)
        retry_problems = check(retry)
        if len(retry_problems) < len(problems):
            receipt, usage, problems = retry, retry_usage, retry_problems

    FILES.mkdir(parents=True, exist_ok=True)
    (FILES / digest).write_bytes(data)
    duplicate_of = store.find_duplicate(db, receipt)
    rid = store.save(
        db,
        receipt,
        digest=digest,
        source=source,
        filename=filename,
        mime_type=mime_type,
        problems=problems,
        duplicate_of=duplicate_of,
        model=usage["model"],
        merchant=canonical(db, receipt.merchant),
    )
    await search.index(db, rid)
    status = (
        "not a receipt"
        if not receipt.is_receipt
        else "possible duplicate"
        if duplicate_of
        else "needs review"
        if problems
        else "stored"
    )
    return {
        "id": rid,
        "status": status,
        "problems": problems,
        "duplicate_of": duplicate_of,
        "usage": usage,
        "escalated_because": escalated_because,
        "receipt": receipt.model_dump(mode="json"),
    }
