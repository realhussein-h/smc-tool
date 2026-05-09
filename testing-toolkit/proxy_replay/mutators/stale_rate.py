"""Replay an order using an old rate_id. The server should refuse with a
stale-rate error (typically 409). Uses rate_id 1 as the canonical "ancient"
identifier — most live systems will be far past it after any real activity."""
from __future__ import annotations

from copy import deepcopy
from typing import Iterable

from ..capture import CapturedRequest
from ._helpers import freshen_idempotency_key
from .base import Mutator, Variant

RATE_FIELDS = ("rate_id", "rateId", "rate", "price_id", "priceId")


class StaleRateMutator(Mutator):
    name = "stale_rate"

    def variants(self, req: CapturedRequest) -> Iterable[Variant]:
        if not isinstance(req.body, dict):
            return
        for f in RATE_FIELDS:
            if f in req.body:
                v = deepcopy(req)
                v.body[f] = 1
                v.headers = freshen_idempotency_key(v.headers, "stale")
                def chk(status, body):
                    ok = status in (409, 410, 422)
                    return {"pass": ok,
                            "note": "rejected stale rate" if ok
                                    else f"server filled order with stale rate (status {status})"}
                yield Variant(label=f"stale_rate:{f}=1", request=v, check=chk)
                return  # only mutate first matching field
