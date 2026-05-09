"""Substitute money fields with payloads from decimal_fuzzer.payloads."""
from __future__ import annotations

from copy import deepcopy
from typing import Iterable

from decimal_fuzzer.payloads import PAYLOADS

from ..capture import CapturedRequest
from ._helpers import freshen_idempotency_key
from .base import Mutator, Variant

MONEY_FIELDS = ("amount", "gold_grams", "gold_qty", "limit_price", "price", "value")


class DecimalMutator(Mutator):
    name = "decimal"

    def variants(self, req: CapturedRequest) -> Iterable[Variant]:
        if not isinstance(req.body, dict):
            return
        targets = [f for f in MONEY_FIELDS if f in req.body]
        if not targets:
            return
        for field in targets:
            for p in PAYLOADS:
                v = deepcopy(req)
                v.body[field] = p.value
                v.headers = freshen_idempotency_key(v.headers, f"dec-{field}")
                # Build a check from the payload's expectation
                expected = p.expected
                def _make_check(payload=p, expected=expected):
                    def chk(status, body):
                        if status >= 500:
                            return {"pass": False, "note": f"5xx for {payload.label}"}
                        if expected == "reject":
                            ok = status >= 400
                            return {"pass": ok,
                                    "note": "rejected" if ok
                                            else f"unexpectedly accepted {payload.label}"}
                        if expected == "accept_exact":
                            ok = status < 400
                            return {"pass": ok,
                                    "note": "accepted" if ok
                                            else f"rejected valid amount {payload.label}"}
                        return {"pass": True, "note": "informational"}
                    return chk
                yield Variant(
                    label=f"decimal:{field}={p.label}",
                    request=v, check=_make_check(),
                )
