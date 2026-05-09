"""Append-only price feed. Each call to `tick()` records a new row. Stale-rate
checks compare the rate_id supplied with an order against the latest id and
reject if the gap exceeds STALE_TICKS."""
from __future__ import annotations

import random
from decimal import Decimal

from sqlalchemy import select

from .db import write_tx, read_tx
from .models import Rate

STALE_TICKS = 3            # >3 ticks behind = reject (configurable)
BASE_PRICE = Decimal("65.00")  # USD per gram, illustrative


def tick() -> Rate:
    """Append a new rate. Random walk ±0.5% so chaos tests can probe stale-rate logic."""
    with read_tx() as s:
        latest = s.execute(select(Rate).order_by(Rate.id.desc()).limit(1)).scalar_one_or_none()
    last = latest.cash_per_gram if latest else BASE_PRICE
    drift = Decimal(str(random.uniform(-0.005, 0.005)))
    new_price = (last * (Decimal("1") + drift)).quantize(Decimal("0.000000000000000001"))
    with write_tx() as s:
        rate = Rate(cash_per_gram=new_price)
        s.add(rate)
        s.flush()
        s.refresh(rate)
        return rate


def latest() -> Rate:
    with read_tx() as s:
        rate = s.execute(select(Rate).order_by(Rate.id.desc()).limit(1)).scalar_one_or_none()
        if rate is None:
            # ensure there is always at least one tick available
            return tick()
        return rate


def get(rate_id: int) -> Rate | None:
    with read_tx() as s:
        return s.get(Rate, rate_id)


def is_stale(rate_id: int) -> bool:
    cur = latest()
    return (cur.id - rate_id) > STALE_TICKS
