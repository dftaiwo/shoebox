"""The shape every receipt is read into, whatever it arrived as."""

import datetime as dt
from typing import Literal

from pydantic import BaseModel, Field

Category = Literal[
    "groceries",
    "dining",
    "transport",
    "fuel",
    "utilities",
    "health",
    "shopping",
    "travel",
    "entertainment",
    "office",
    "other",
]


class LineItem(BaseModel):
    description: str
    quantity: float = Field(description="1 if the receipt shows no quantity")
    amount: float = Field(description="Line total, after quantity")


class Receipt(BaseModel):
    is_receipt: bool = Field(
        description="False for anything that is not proof of a payment: "
        "adverts, promotions, shipping notices, quotes."
    )
    merchant: str = Field(description="Trading name, as a person would say it")
    summary: str = Field(
        description="One line a person might search for: what was bought, "
        "the route, the stay or the billing period. No amounts."
    )
    date: dt.date = Field(
        description="The date of the purchase printed on the receipt. "
        "Never the date an email was sent or forwarded."
    )
    currency: str = Field(description="ISO 4217 code, e.g. NGN, GBP, USD")
    items: list[LineItem]
    subtotal: float | None = Field(
        None,
        description="Sum of the line items as printed. When tax is included "
        "in the prices, the subtotal includes it too.",
    )
    tax: float = Field(0, description="Sum of all tax lines (VAT, sales tax)")
    tax_included: bool = Field(
        False, description="True when tax is already inside the prices"
    )
    tip: float = Field(0, description="Tip, gratuity or service charge")
    fees: float = Field(
        0, description="Delivery, booking or other fees outside the subtotal"
    )
    total: float = Field(description="The amount actually paid")
    payment_method: Literal["card", "cash", "transfer", "wallet", "unknown"]
    category: Category = Field(
        description="utilities: power, water, internet, phone. "
        "entertainment: streaming, cinema, events. "
        "office: work supplies and software for work."
    )
