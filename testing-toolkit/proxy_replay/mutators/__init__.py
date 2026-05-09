"""Each mutator yields (label, mutated_request, expected_check) tuples.
The expected_check is a callable: (response_status, response_body) -> Verdict-like dict
{'pass': bool, 'note': str}. None means no check (just record what happened)."""
from __future__ import annotations

from .idempotency import IdempotencyMutator
from .decimal_mut import DecimalMutator
from .stale_rate import StaleRateMutator
from .idor import IDORMutator
from .concurrency import ConcurrencyMutator

ALL = {
    "idempotency": IdempotencyMutator,
    "decimal":     DecimalMutator,
    "stale_rate":  StaleRateMutator,
    "idor":        IDORMutator,
    "concurrency": ConcurrencyMutator,
}
