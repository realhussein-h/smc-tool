"""Idempotency-key helper. Same (key, endpoint, body-hash) returns the cached
response. Same key with a different body is a 409 — that's the spec the BBH
backend MUST follow if it accepts an Idempotency-Key header at all."""
from __future__ import annotations

import hashlib
import json
from typing import Callable, Tuple

from fastapi import HTTPException
from sqlalchemy.orm import Session

from .models import IdempotencyKey


def hash_body(body: dict) -> str:
    canonical = json.dumps(body, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def with_idempotency(
    session: Session,
    key: str | None,
    endpoint: str,
    body: dict,
    do: Callable[[], Tuple[int, dict]],
) -> Tuple[int, dict]:
    """Wraps an action with idempotency. Caller passes the action as a thunk so
    we don't run it on a cache hit."""
    if not key:
        return do()

    body_hash = hash_body(body)
    existing = session.get(IdempotencyKey, key)
    if existing is not None:
        if existing.endpoint != endpoint or existing.request_hash != body_hash:
            raise HTTPException(
                status_code=409,
                detail="Idempotency-Key reused with a different request body or endpoint",
            )
        return existing.status_code, json.loads(existing.response_json)

    status, payload = do()
    session.add(IdempotencyKey(
        key=key,
        endpoint=endpoint,
        request_hash=body_hash,
        response_json=json.dumps(payload, default=str),
        status_code=status,
    ))
    session.flush()
    return status, payload
