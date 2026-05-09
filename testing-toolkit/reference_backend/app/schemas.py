"""Pydantic schemas. All amounts are Decimal — never float — and parsed from strings
to preserve precision across the wire."""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Strict wire format: optional leading minus, ASCII digits, optional .digits.
# No whitespace, no exponent, no locale separators, no Unicode digits, no leading
# `+`, no bare `.5` / `5.`. Up to 20 integer + 18 fractional digits.
# `\d` is Unicode-aware in Python — use [0-9] explicitly to keep it ASCII-only,
# otherwise Devanagari १, Arabic-Indic ١, etc. would be silently accepted.
_AMOUNT_RE = re.compile(r"^-?[0-9]{1,20}(\.[0-9]{1,18})?$")


def _to_decimal(v) -> Decimal:
    if isinstance(v, bool):
        # bool is an int subclass — catch it first.
        raise ValueError("amounts must be sent as decimal strings")
    if isinstance(v, Decimal):
        return v
    if isinstance(v, float):
        raise ValueError("amounts must be sent as decimal strings, not floats")
    if isinstance(v, int):
        # Force a uniform wire contract: every amount comes as a string. This
        # eliminates the JSON int-vs-number ambiguity that has bitten real
        # money systems.
        raise ValueError("amounts must be sent as decimal strings, not numbers")
    if isinstance(v, str):
        if not _AMOUNT_RE.fullmatch(v):
            raise ValueError(f"amount {v!r} does not match strict decimal format")
        try:
            d = Decimal(v)
        except InvalidOperation:
            raise ValueError(f"could not parse {v!r} as a decimal")
        if not d.is_finite():
            raise ValueError("amount must be finite")
        return d
    raise ValueError("invalid amount type")


class Amount(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    @classmethod
    def parse(cls, v) -> Decimal:
        return _to_decimal(v)


class DepositRequest(BaseModel):
    user_id: str
    amount: Decimal
    @field_validator("amount", mode="before")
    @classmethod
    def amt(cls, v): return _to_decimal(v)


class WithdrawRequest(BaseModel):
    user_id: str
    amount: Decimal
    @field_validator("amount", mode="before")
    @classmethod
    def amt(cls, v): return _to_decimal(v)


class WalletOut(BaseModel):
    user_id: str
    cash: Decimal
    gold_grams: Decimal
    version: int

    model_config = ConfigDict(from_attributes=True)


class GiftRequest(BaseModel):
    sender: str
    recipient: str
    gold_grams: Decimal
    @field_validator("gold_grams", mode="before")
    @classmethod
    def amt(cls, v): return _to_decimal(v)


class LimitOrderRequest(BaseModel):
    user_id: str
    side: Literal["buy", "sell"]
    gold_qty: Decimal
    limit_price: Decimal
    @field_validator("gold_qty", "limit_price", mode="before")
    @classmethod
    def amt(cls, v): return _to_decimal(v)


class MarketOrderRequest(BaseModel):
    user_id: str
    side: Literal["buy", "sell"]
    gold_qty: Decimal
    rate_id: int  # client must echo the rate_id it saw, for stale-rate detection
    @field_validator("gold_qty", mode="before")
    @classmethod
    def amt(cls, v): return _to_decimal(v)


class CheckoutRequest(BaseModel):
    user_id: str
    gold_grams: Decimal
    payment_method: Literal["cash", "metal"]
    rate_id: int
    @field_validator("gold_grams", mode="before")
    @classmethod
    def amt(cls, v): return _to_decimal(v)


class OrderOut(BaseModel):
    id: int
    user_id: str
    side: str
    kind: str
    gold_qty: Decimal
    limit_price: Optional[Decimal]
    status: str
    fill_price: Optional[Decimal]

    model_config = ConfigDict(from_attributes=True)


class RateOut(BaseModel):
    id: int
    cash_per_gram: Decimal
    as_of: str

    model_config = ConfigDict(from_attributes=True)
