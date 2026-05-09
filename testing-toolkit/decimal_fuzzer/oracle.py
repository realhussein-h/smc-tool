"""Decides whether the server's response to a payload was correct, suspicious,
or a confirmed bug. Conservative: when in doubt, flag for human review."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, getcontext
from typing import Optional

from .payloads import Payload

# Bump the local Decimal context so large_balance - small_balance subtractions
# don't truncate the delta and trigger false WRONG_AMOUNT verdicts.
if getcontext().prec < 60:
    getcontext().prec = 60


@dataclass
class Verdict:
    label: str             # short tag (PASS, REJECT_OK, etc.)
    bug: bool              # True = confirmed problem
    note: str = ""


def classify(payload: Payload, status: int, before: Optional[Decimal],
             after: Optional[Decimal]) -> Verdict:
    delta = (after - before) if (before is not None and after is not None) else None
    expected = payload.expected

    # 1. Server crash / 5xx — always a bug
    if status >= 500:
        return Verdict("CRASH", True, f"5xx on payload {payload.label}")

    if expected == "accept_exact":
        if status >= 400:
            return Verdict("REJECTED_VALID", True,
                           f"server rejected a valid amount {payload.label}")
        if delta is None:
            return Verdict("UNKNOWN", False, "no balance delta available")
        if delta != payload.canonical:
            return Verdict("WRONG_AMOUNT", True,
                           f"expected delta {payload.canonical}, got {delta}")
        return Verdict("PASS", False, "exact accept")

    if expected == "reject":
        if status < 400:
            # Accepted something we expected to reject. Check if any money moved.
            if delta is not None and delta != Decimal(0):
                return Verdict("ACCEPTED_BAD", True,
                               f"server accepted {payload.label} and moved {delta}")
            return Verdict("ACCEPTED_NO_MOVE", True,
                           f"server returned 2xx for {payload.label} (no balance change but should have rejected)")
        return Verdict("REJECT_OK", False, "rejected as expected")

    # reject_or_normalize: accept iff the resulting move equals the *canonical*
    # interpretation of the payload (so we catch silent coercion to a wrong value).
    if status >= 400:
        return Verdict("REJECT_OK", False, "rejected (acceptable)")
    if payload.canonical is None:
        if delta is not None and delta != Decimal(0):
            return Verdict("COERCED_FROM_GARBAGE", True,
                           f"server accepted {payload.label} and moved {delta} — silent coercion")
        return Verdict("ACCEPTED_NO_MOVE", True,
                       f"server returned 2xx for un-parseable {payload.label}")
    if delta is None:
        return Verdict("UNKNOWN", False, "no delta visible")
    try:
        if delta == payload.canonical:
            return Verdict("NORMALIZED_OK", False, "normalized to canonical value")
    except (InvalidOperation, TypeError):
        pass
    return Verdict("DRIFT", True,
                   f"silent value drift on {payload.label}: canonical={payload.canonical} got {delta}")
