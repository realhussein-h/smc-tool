"""HTTP runner: POSTs each payload as the value of `field` in the request body,
reads the wallet balance before/after to compute delta, and classifies."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable

import httpx

from .oracle import Verdict, classify
from .payloads import PAYLOADS, Payload


@dataclass
class Result:
    payload_label: str
    payload_value_repr: str
    status: int
    before: str | None
    after: str | None
    verdict: str
    bug: bool
    note: str

    def as_dict(self) -> dict:
        return asdict(self)


def _read_balance(client: httpx.Client, balance_url: str) -> Decimal | None:
    if not balance_url:
        return None
    try:
        r = client.get(balance_url)
        if r.status_code != 200:
            return None
        body = r.json()
        # accept either {"cash": "..."} or {"balance": "..."} — user can override
        for k in ("cash", "balance", "amount", "value"):
            if k in body:
                return Decimal(str(body[k]))
        return None
    except (httpx.HTTPError, InvalidOperation, ValueError, KeyError):
        return None


def run_http(target: str, field: str, *,
             balance_url: str | None = None,
             extra_body: dict | None = None,
             headers: dict | None = None,
             timeout: float = 10.0) -> list[Result]:
    extra_body = dict(extra_body or {})
    headers = dict(headers or {})
    results: list[Result] = []
    with httpx.Client(timeout=timeout) as client:
        for p in PAYLOADS:
            before = _read_balance(client, balance_url) if balance_url else None
            body = dict(extra_body)
            body[field] = p.value
            try:
                r = client.post(target, json=body, headers=headers)
                status = r.status_code
            except httpx.HTTPError as e:
                results.append(Result(
                    payload_label=p.label,
                    payload_value_repr=repr(p.value),
                    status=-1, before=str(before) if before else None, after=None,
                    verdict="TRANSPORT_ERROR", bug=True, note=str(e),
                ))
                continue
            after = _read_balance(client, balance_url) if balance_url else None
            v: Verdict = classify(p, status, before, after)
            results.append(Result(
                payload_label=p.label,
                payload_value_repr=repr(p.value),
                status=status,
                before=str(before) if before is not None else None,
                after=str(after) if after is not None else None,
                verdict=v.label, bug=v.bug, note=v.note,
            ))
    return results


def run_callable(fn) -> list[Result]:
    """Library mode: call `fn(amount)` for each payload. fn either returns a
    Decimal (the stored amount) or raises to indicate rejection."""
    results: list[Result] = []
    for p in PAYLOADS:
        try:
            stored = fn(p.value)
            if not isinstance(stored, Decimal):
                stored = Decimal(str(stored))
            v: Verdict = classify(p, status=200, before=Decimal(0), after=stored)
            after_repr = str(stored)
            status = 200
        except Exception as e:
            v = classify(p, status=400, before=None, after=None)
            v.note = (v.note + f" raised={type(e).__name__}").strip()
            after_repr = None
            status = 400
        results.append(Result(
            payload_label=p.label,
            payload_value_repr=repr(p.value),
            status=status, before="0", after=after_repr,
            verdict=v.label, bug=v.bug, note=v.note,
        ))
    return results
