"""Common dataclasses used by every mutator."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable, Optional

from ..capture import CapturedRequest

Verdict = dict  # {"pass": bool, "note": str}
Check = Optional[Callable[[int, dict | None], Verdict]]


@dataclass
class Variant:
    label: str            # e.g. "idem:strip_key"
    request: CapturedRequest
    check: Check = None   # post-response judgement; None = inspect manually


class Mutator:
    name: str = ""
    def variants(self, req: CapturedRequest) -> Iterable[Variant]:
        raise NotImplementedError
