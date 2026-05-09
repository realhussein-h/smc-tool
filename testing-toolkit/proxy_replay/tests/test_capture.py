"""Smoke-tests for the capture loader."""
from __future__ import annotations

import json
from pathlib import Path

from proxy_replay.capture import filter_money, load

FIXTURE = Path(__file__).parent / "fixtures" / "sample_capture.json"


def test_load_json_capture():
    reqs = load(FIXTURE)
    assert len(reqs) == 1
    assert reqs[0].method == "POST"
    assert reqs[0].path == "/wallet/deposit"
    assert reqs[0].body == {"user_id": "demo_user", "amount": "100"}


def test_filter_money_keeps_money_endpoints():
    reqs = load(FIXTURE)
    money = filter_money(reqs)
    assert len(money) == 1  # the deposit is a money endpoint


def test_with_base_rehosts_url():
    reqs = load(FIXTURE)
    rehosted = reqs[0].with_base("http://localhost:8000")
    assert rehosted.url == "http://localhost:8000/wallet/deposit"
    assert rehosted.body == reqs[0].body  # body unchanged
