"""Idempotency: same key + same body returns cached response. Same key + different
body is 409. Concurrent same-key replays land exactly one effect."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal


def test_same_key_same_body_returns_cached(client):
    body = {"user_id": "alice", "amount": "100"}
    h = {"idempotency-key": "dep-1"}
    r1 = client.post("/wallet/deposit", json=body, headers=h)
    r2 = client.post("/wallet/deposit", json=body, headers=h)
    assert r1.status_code == 200 and r2.status_code == 200
    assert r1.json() == r2.json()
    bal = client.get("/wallet/alice").json()
    assert Decimal(bal["cash"]) == Decimal("100")


def test_same_key_different_body_rejected(client):
    h = {"idempotency-key": "dep-2"}
    r1 = client.post("/wallet/deposit", json={"user_id": "alice", "amount": "100"}, headers=h)
    r2 = client.post("/wallet/deposit", json={"user_id": "alice", "amount": "200"}, headers=h)
    assert r1.status_code == 200
    assert r2.status_code == 409


def test_concurrent_same_key_lands_once(client):
    body = {"user_id": "bob", "amount": "10"}
    h = {"idempotency-key": "concurrent-dep"}

    def fire():
        return client.post("/wallet/deposit", json=body, headers=h)

    with ThreadPoolExecutor(max_workers=20) as ex:
        results = list(ex.map(lambda _: fire(), range(50)))

    assert all(r.status_code == 200 for r in results)
    bal = client.get("/wallet/bob").json()
    assert Decimal(bal["cash"]) == Decimal("10")  # exactly one deposit landed


def test_no_key_means_no_dedup(client):
    body = {"user_id": "carol", "amount": "5"}
    for _ in range(3):
        r = client.post("/wallet/deposit", json=body)
        assert r.status_code == 200
    bal = client.get("/wallet/carol").json()
    assert Decimal(bal["cash"]) == Decimal("15")
