"""Decimal precision: 18 fractional digits preserved across all monetary ops."""
from __future__ import annotations

from decimal import Decimal


def test_micro_deposits_sum_exactly(client):
    micro = "0.000000000000000001"  # 1 attoUSD
    for _ in range(1000):
        client.post("/wallet/deposit", json={"user_id": "alice", "amount": micro})
    bal = client.get("/wallet/alice").json()
    assert Decimal(bal["cash"]) == Decimal(micro) * 1000


def test_no_float_drift_after_many_ops(client):
    # 0.1 + 0.2 = 0.3 in Decimal but 0.30000000000000004 in float
    client.post("/wallet/deposit", json={"user_id": "alice", "amount": "0.1"})
    client.post("/wallet/deposit", json={"user_id": "alice", "amount": "0.2"})
    bal = client.get("/wallet/alice").json()
    assert Decimal(bal["cash"]) == Decimal("0.3")


def test_float_amount_rejected(client):
    """Floats on the wire silently lose precision — server must refuse them."""
    r = client.post("/wallet/deposit", json={"user_id": "alice", "amount": 0.1})
    assert r.status_code == 422


def test_negative_amount_rejected(client):
    r = client.post("/wallet/deposit", json={"user_id": "alice", "amount": "-1"})
    assert r.status_code == 400


def test_zero_amount_rejected(client):
    r = client.post("/wallet/deposit", json={"user_id": "alice", "amount": "0"})
    assert r.status_code == 400
