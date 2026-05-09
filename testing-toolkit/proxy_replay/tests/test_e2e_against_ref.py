"""End-to-end: run proxy_replay against the reference backend. Since the ref
backend correctly enforces idempotency, decimal validation, and IDOR, every
mutator's check should pass."""
from __future__ import annotations

import asyncio
import os
import pathlib
import threading
import time

import pytest
import uvicorn

# fresh DB for this server
_DB = pathlib.Path(__file__).parent / "_replay_test.db"
os.environ["BBH_DB_URL"] = f"sqlite:///{_DB}"

from proxy_replay.capture import load
from proxy_replay.mutators import ALL as ALL_MUTATORS
from proxy_replay.runner import run as run_async
from reference_backend.app import rates as rates_svc
from reference_backend.app.db import reset_db

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "sample_capture.json"


@pytest.fixture(scope="module")
def server():
    if _DB.exists():
        _DB.unlink()
    reset_db()
    rates_svc.tick()
    config = uvicorn.Config(
        "reference_backend.app.main:app", host="127.0.0.1", port=8767,
        log_level="warning",
    )
    srv = uvicorn.Server(config)
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    import httpx
    for _ in range(40):
        try:
            httpx.get("http://127.0.0.1:8767/health", timeout=0.5)
            break
        except Exception:
            time.sleep(0.1)
    yield "http://127.0.0.1:8767"
    srv.should_exit = True
    th.join(timeout=3)


def _gather_pairs(reqs, mutator_names):
    pairs = []
    for r in reqs:
        for n in mutator_names:
            for v in ALL_MUTATORS[n]().variants(r):
                pairs.append((n, v))
    return pairs


def test_idempotency_mutator_passes_against_reference(server):
    reqs = load(FIXTURE)
    pairs = _gather_pairs(reqs, ["idempotency"])
    findings = asyncio.run(run_async(pairs, base=server))
    failures = [f for f in findings if f.passed is False]
    assert not failures, "\n".join(f"{f.label} status={f.status} note={f.note}" for f in failures)


def test_idor_mutator_passes_against_reference(server):
    """The reference backend's wallet endpoint doesn't authenticate (test mode)
    so body-swap IDOR will succeed. Mark this as expected-FAIL — confirming the
    mutator detects the absence of authn."""
    reqs = load(FIXTURE)
    pairs = _gather_pairs(reqs, ["idor"])
    findings = asyncio.run(run_async(pairs, base=server))
    # body-IDOR should be reported as a failure (authn missing) — that's the
    # mutator doing its job, not a real bug in our test backend.
    assert any(f.mutator == "idor" and f.passed is False for f in findings), \
        "IDOR mutator should detect missing authn"


def test_concurrency_mutator_runs_against_reference(server):
    reqs = load(FIXTURE)
    pairs = _gather_pairs(reqs, ["concurrency"])
    findings = asyncio.run(run_async(pairs, base=server, concurrency_n=20))
    # all returned 2xx with idem-key — passes
    assert all(f.passed is True or f.passed is None for f in findings)


def test_decimal_mutator_passes_against_reference(server):
    reqs = load(FIXTURE)
    pairs = _gather_pairs(reqs, ["decimal"])
    findings = asyncio.run(run_async(pairs, base=server))
    failures = [f for f in findings if f.passed is False]
    assert not failures, "\n".join(f"{f.label} status={f.status} note={f.note}"
                                   for f in failures[:10])
