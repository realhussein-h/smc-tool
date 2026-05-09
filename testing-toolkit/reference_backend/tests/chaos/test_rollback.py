"""Failure-mid-transaction must roll back wallet AND ledger together."""
from __future__ import annotations

from decimal import Decimal
from unittest.mock import patch

from reference_backend.app import services as svc


def test_exception_in_service_rolls_back(client):
    client.post("/wallet/deposit", json={"user_id": "alice", "amount": "100"})
    pre = client.get("/wallet/alice").json()

    # Patch _bump to raise after the wallet row was modified but before commit.
    real_bump = svc._bump

    def boom(w, **kw):
        real_bump(w, **kw)
        raise RuntimeError("simulated DB error after balance change")

    with patch.object(svc, "_bump", side_effect=boom):
        r = client.post("/wallet/withdraw", json={"user_id": "alice", "amount": "10"})
    assert r.status_code == 500

    post = client.get("/wallet/alice").json()
    assert Decimal(post["cash"]) == Decimal(pre["cash"])
    assert post["version"] == pre["version"]


def test_overdraft_keeps_state_clean(client):
    """Withdraw > balance must leave wallet untouched (version unchanged)."""
    client.post("/wallet/deposit", json={"user_id": "alice", "amount": "5"})
    pre = client.get("/wallet/alice").json()
    r = client.post("/wallet/withdraw", json={"user_id": "alice", "amount": "100"})
    assert r.status_code == 402
    post = client.get("/wallet/alice").json()
    assert Decimal(post["cash"]) == Decimal("5")
    assert post["version"] == pre["version"]
