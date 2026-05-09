"""Stale-rate detection: orders quoted against an old rate must be refused."""
from __future__ import annotations


def test_market_order_with_stale_rate_rejected(client):
    client.post("/wallet/deposit", json={"user_id": "alice", "amount": "10000"})
    rate_id = client.get("/rates/live").json()["id"]
    # advance 5 ticks past the captured rate (STALE_TICKS=3)
    for _ in range(5):
        client.get("/rates/live")
    r = client.post("/order/market", json={
        "user_id": "alice", "side": "buy", "gold_qty": "1", "rate_id": rate_id,
    })
    assert r.status_code == 409


def test_market_order_with_fresh_rate_accepted(client):
    client.post("/wallet/deposit", json={"user_id": "alice", "amount": "10000"})
    rate_id = client.get("/rates/live").json()["id"]
    r = client.post("/order/market", json={
        "user_id": "alice", "side": "buy", "gold_qty": "1", "rate_id": rate_id,
    })
    assert r.status_code == 200


def test_unknown_rate_id_rejected(client):
    client.post("/wallet/deposit", json={"user_id": "alice", "amount": "10000"})
    r = client.post("/order/market", json={
        "user_id": "alice", "side": "buy", "gold_qty": "1", "rate_id": 999999,
    })
    assert r.status_code in (404, 409)
