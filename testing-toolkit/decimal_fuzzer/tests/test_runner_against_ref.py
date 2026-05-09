"""End-to-end: run the fuzzer against the reference backend. Since the ref
backend is correct (rejects floats, rejects negatives, accepts valid decimals
exactly), the fuzzer should report ZERO bugs."""
from __future__ import annotations

import os
import pathlib
import threading
import time

import pytest
import uvicorn

# Use a fresh DB for the fuzzer demo backend
_DB = pathlib.Path(__file__).parent / "_fuzzer_test.db"
os.environ["BBH_DB_URL"] = f"sqlite:///{_DB}"

from decimal_fuzzer.runner import run_http
from reference_backend.app.db import reset_db
from reference_backend.app import rates as rates_svc


@pytest.fixture(scope="module")
def server():
    if _DB.exists():
        _DB.unlink()
    reset_db()
    rates_svc.tick()
    config = uvicorn.Config(
        "reference_backend.app.main:app", host="127.0.0.1", port=8765,
        log_level="warning",
    )
    server = uvicorn.Server(config)
    th = threading.Thread(target=server.run, daemon=True)
    th.start()
    # wait for boot
    import httpx
    for _ in range(40):
        try:
            httpx.get("http://127.0.0.1:8765/health", timeout=0.5)
            break
        except Exception:
            time.sleep(0.1)
    yield "http://127.0.0.1:8765"
    server.should_exit = True
    th.join(timeout=3)


def test_fuzzer_finds_no_bugs_against_reference(server):
    results = run_http(
        target=f"{server}/wallet/deposit",
        field="amount",
        balance_url=f"{server}/wallet/fuzz_user",
        extra_body={"user_id": "fuzz_user"},
    )
    bugs = [r for r in results if r.bug]
    if bugs:
        for b in bugs:
            print(f"BUG: {b.payload_label}  status={b.status}  verdict={b.verdict}  note={b.note}")
    assert not bugs, f"reference backend should pass clean, got {len(bugs)} flagged"
