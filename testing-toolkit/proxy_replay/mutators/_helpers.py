"""Shared helpers for body-mutating mutators."""
from __future__ import annotations

import secrets

from .idempotency import IDEM_HEADER_CANDIDATES, _find_idem_header


def freshen_idempotency_key(headers: dict[str, str], suffix: str) -> dict[str, str]:
    """If the request has an Idempotency-Key, give the mutated variant its own
    so the server doesn't 409 on body-mismatch (which would mask the real
    behavior we're trying to probe)."""
    out = dict(headers)
    name = _find_idem_header(out)
    if name is not None:
        out[name] = f"fuzz-{suffix}-{secrets.token_hex(4)}"
    return out
