"""The concurrency probe is special: it doesn't produce many *variants*, it
produces one variant flagged for the runner to fan out N times in parallel.
The runner inspects the responses to verify that:
  - if an Idempotency-Key is present, exactly one effect lands
  - if no key, all N succeed (or all N fail consistently — not partial)
"""
from __future__ import annotations

from typing import Iterable

from ..capture import CapturedRequest
from .base import Mutator, Variant


class ConcurrencyMutator(Mutator):
    name = "concurrency"

    def variants(self, req: CapturedRequest) -> Iterable[Variant]:
        if req.method == "GET":
            return
        # The runner recognises the magic label prefix and fans out.
        yield Variant(label="concurrency:fanout", request=req)
