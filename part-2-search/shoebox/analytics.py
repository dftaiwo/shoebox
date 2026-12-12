"""Questions in plain English, answered by SQL the model never writes.

The model fills in a QuerySpec. Code validates it against the categories
and merchants that exist, then runs a fixed, parameterised query. Totals are
always split by currency: naira and pounds are never added together.
"""

import datetime as dt
import sqlite3
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from .extract import create
from .schema import Category

MODEL = "gemini-3.5-flash-lite"


class QuerySpec(BaseModel):
    metric: Literal["total_spent", "receipt_count", "average_receipt"]
    date_from: dt.date | None = Field(None, description="Inclusive")
    date_to: dt.date | None = Field(None, description="Inclusive")
    categories: list[Category] = Field(default_factory=list)
    merchants: list[str] = Field(
        default_factory=list, description="Exact names from the merchant list"
    )
    group_by: Literal["none", "month", "category", "merchant"] = "none"


class SpecError(Exception):
    """The model asked for something that doesn't exist."""


INSTRUCTION = """\
You turn questions about my receipts into a QuerySpec. Today is {today}.
Merchants that exist: {merchants}.
Use only those merchant names, exactly as written. Leave a filter empty
when the question doesn't ask for it. Quarters are calendar quarters.
"""


async def to_spec(
    db: sqlite3.Connection, question: str, today: dt.date | None = None
) -> QuerySpec:
    merchants = known_merchants(db)
    interaction = await create(
        model=MODEL,
        system_instruction=INSTRUCTION.format(
            today=(today or dt.date.today()).isoformat(),
            merchants="; ".join(merchants),
        ),
        input=question,
        response_format={
            "type": "text",
            "mime_type": "application/json",
            "schema": QuerySpec.model_json_schema(),
        },
        store=False,
    )
    try:
        spec = QuerySpec.model_validate_json(interaction.output_text)
    except ValidationError as e:
        raise SpecError(str(e)) from e
    unknown = set(spec.merchants) - set(merchants)
    if unknown:
        raise SpecError(f"unknown merchants: {sorted(unknown)}")
    return spec


def known_merchants(db: sqlite3.Connection) -> list[str]:
    rows = db.execute(
        "SELECT DISTINCT merchant FROM receipts WHERE is_receipt "
        "ORDER BY merchant"
    )
    return [r[0] for r in rows]


GROUP = {
    "none": "'all'",
    "month": "substr(date, 1, 7)",
    "category": "category",
    "merchant": "merchant",
}
METRIC = {
    "total_spent": "round(sum(total), 2)",
    "receipt_count": "count(*)",
    "average_receipt": "round(avg(total), 2)",
}


def run(db: sqlite3.Connection, spec: QuerySpec) -> list[dict]:
    where = ["is_receipt", "duplicate_of IS NULL"]
    args: list = []
    if spec.date_from:
        where.append("date >= ?")
        args.append(spec.date_from.isoformat())
    if spec.date_to:
        where.append("date <= ?")
        args.append(spec.date_to.isoformat())
    for column, values in (
        ("category", spec.categories),
        ("merchant", spec.merchants),
    ):
        if values:
            where.append(f"{column} IN ({','.join('?' * len(values))})")
            args += values
    group = GROUP[spec.group_by]
    sql = (
        f"SELECT {group} AS grp, currency, {METRIC[spec.metric]} AS value "
        f"FROM receipts WHERE {' AND '.join(where)} "
        f"GROUP BY grp, currency ORDER BY grp, currency"
    )
    return [dict(r) for r in db.execute(sql, args)]
