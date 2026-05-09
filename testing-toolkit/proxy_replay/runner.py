"""Async runner: feeds variants through httpx, executes the variant's check (if
any), and emits Findings."""
from __future__ import annotations

import asyncio
from collections import Counter
from dataclasses import asdict, dataclass, field
from typing import Iterable

import httpx

from .capture import CapturedRequest
from .mutators.base import Variant


@dataclass
class Finding:
    mutator: str
    label: str
    method: str
    url: str
    status: int
    response_excerpt: str = ""
    passed: bool | None = None  # None = no check defined
    note: str = ""

    def as_dict(self): return asdict(self)


def _excerpt(text: str, n: int = 200) -> str:
    return (text[:n] + "...") if len(text) > n else text


async def _fire(client: httpx.AsyncClient, req: CapturedRequest) -> httpx.Response:
    return await client.request(
        req.method, req.url, headers=req.headers,
        json=req.body if isinstance(req.body, (dict, list)) else None,
        content=None if isinstance(req.body, (dict, list)) else (req.raw_body or None),
    )


async def _run_one_variant(client, mutator_name, var: Variant) -> Finding:
    try:
        r = await _fire(client, var.request)
        status = r.status_code
        text = r.text
        body = None
        try:
            body = r.json()
        except Exception:
            pass
    except httpx.HTTPError as e:
        return Finding(
            mutator=mutator_name, label=var.label, method=var.request.method,
            url=var.request.url, status=-1, response_excerpt=str(e),
            passed=False, note=f"transport error: {e}",
        )
    if var.check is not None:
        v = var.check(status, body)
        return Finding(
            mutator=mutator_name, label=var.label, method=var.request.method,
            url=var.request.url, status=status, response_excerpt=_excerpt(text),
            passed=v.get("pass"), note=v.get("note", ""),
        )
    return Finding(
        mutator=mutator_name, label=var.label, method=var.request.method,
        url=var.request.url, status=status, response_excerpt=_excerpt(text),
        passed=None, note="informational",
    )


async def _run_concurrency_fanout(client, req: CapturedRequest, n: int) -> list[Finding]:
    """Fire N copies of req in parallel; analyze the collective response."""
    coros = [_fire(client, req) for _ in range(n)]
    results = await asyncio.gather(*coros, return_exceptions=True)
    statuses = []
    for r in results:
        if isinstance(r, Exception):
            statuses.append(-1)
        else:
            statuses.append(r.status_code)
    counter = Counter(statuses)

    has_idem = any(k.lower() in ("idempotency-key", "x-idempotency-key")
                   for k in req.headers)

    findings: list[Finding] = []
    if has_idem:
        # All responses should be 2xx and identical (cached).
        ok = all(200 <= s < 300 for s in statuses)
        passed = ok
        note = (f"with idem-key, {n} parallel calls returned distribution {dict(counter)}; "
                f"check that wallet moved exactly once for the underlying op")
    else:
        # Without a key, exactly N successes is one failure mode (over-process)
        # but reasonable — we just record and let the human verify ledger.
        passed = None
        note = (f"no idem-key on captured request; {n} parallel calls "
                f"returned distribution {dict(counter)} — verify ledger")

    findings.append(Finding(
        mutator="concurrency", label=f"concurrency:fanout:n={n}",
        method=req.method, url=req.url,
        status=max(statuses) if statuses else 0,
        response_excerpt=str(dict(counter))[:200],
        passed=passed, note=note,
    ))
    return findings


async def run(variants: Iterable[tuple[str, Variant]],
              *, base: str | None = None, concurrency_n: int = 50,
              timeout: float = 10.0) -> list[Finding]:
    findings: list[Finding] = []
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        for mutator_name, var in variants:
            if base:
                var.request = var.request.with_base(base)
            if mutator_name == "concurrency":
                findings.extend(
                    await _run_concurrency_fanout(client, var.request, concurrency_n)
                )
            else:
                findings.append(await _run_one_variant(client, mutator_name, var))
    return findings
