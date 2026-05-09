"""Idempotency-key probes:
  - strip the key, replay → should still succeed (each call is its own op)
  - replay with SAME key → should return cached response (200, exact match)
  - replay with SAME key but different body → should return 409 (or equivalent)

Only meaningful for state-changing endpoints with money in the body."""
from __future__ import annotations

from copy import deepcopy
from typing import Iterable

from ..capture import CapturedRequest
from .base import Mutator, Variant

IDEM_HEADER_CANDIDATES = ("idempotency-key", "x-idempotency-key", "idempotency_key")


def _find_idem_header(headers: dict[str, str]) -> str | None:
    lower = {k.lower(): k for k in headers}
    for c in IDEM_HEADER_CANDIDATES:
        if c in lower:
            return lower[c]
    return None


class IdempotencyMutator(Mutator):
    name = "idempotency"

    def variants(self, req: CapturedRequest) -> Iterable[Variant]:
        if req.method == "GET":
            return
        idem_key_header = _find_idem_header(req.headers)

        # 1. Replay verbatim — record what happens (we can't assert without
        #    a baseline, but the report flags duplicates that mutate balance).
        yield Variant(label="idem:replay_same", request=req)

        # 2. Same key, different amount — must be rejected (409 expected).
        if idem_key_header and isinstance(req.body, dict):
            mutated = deepcopy(req)
            for fname in ("amount", "gold_grams", "gold_qty"):
                if fname in mutated.body and mutated.body[fname] is not None:
                    try:
                        from decimal import Decimal
                        mutated.body[fname] = str(Decimal(str(mutated.body[fname])) + Decimal("1"))
                    except Exception:
                        mutated.body[fname] = "999"
                    break
            def _check_409(status, body):
                ok = status in (409, 422)
                return {"pass": ok,
                        "note": "rejected (good)" if ok
                                else f"server accepted reused idem-key with mutated body (status {status})"}
            yield Variant(label="idem:reuse_with_mutated_body",
                          request=mutated, check=_check_409)

        # 3. Strip idem key and replay — second call should still process
        #    (no de-dup possible). Use to check whether server fakes idempotency
        #    via business-key dedup that *isn't* the documented header.
        if idem_key_header:
            stripped = deepcopy(req)
            del stripped.headers[idem_key_header]
            yield Variant(label="idem:no_key", request=stripped)
