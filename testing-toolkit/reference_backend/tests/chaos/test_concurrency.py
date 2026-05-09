"""Race conditions across the money-mutating flows. SQLite + WAL + BEGIN
IMMEDIATE means writes serialize, so the property to verify is: regardless
of arrival order, the wallet + ledger end in a consistent state and no
overdrafts slip through."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal


def _seed_cash(client, user, amount):
    client.post("/wallet/deposit", json={"user_id": user, "amount": str(amount)})


def _seed_gold(client, user, grams):
    rate_id = client.get("/rates/live").json()["id"]
    cost = (Decimal(str(grams)) * Decimal(client.get(f"/rates/{rate_id}").json()["cash_per_gram"]))
    _seed_cash(client, user, cost * Decimal("2"))  # buffer
    client.post("/order/market", json={
        "user_id": user, "side": "buy", "gold_qty": str(grams), "rate_id": rate_id,
    })


def test_race_to_zero_withdrawal(client):
    _seed_cash(client, "alice", "100")

    def withdraw_50():
        return client.post("/wallet/withdraw", json={"user_id": "alice", "amount": "60"})

    with ThreadPoolExecutor(max_workers=10) as ex:
        rs = list(ex.map(lambda _: withdraw_50(), range(10)))

    ok = sum(1 for r in rs if r.status_code == 200)
    fail = sum(1 for r in rs if r.status_code == 402)
    assert ok == 1, f"expected exactly one success, got {ok}; statuses={[r.status_code for r in rs]}"
    assert ok + fail == 10
    bal = client.get("/wallet/alice").json()
    assert Decimal(bal["cash"]) == Decimal("40")


def test_gift_double_spend_blocked(client):
    """Sender has 5g. Concurrently tries: gift 5g, sell 5g via market. Exactly one wins."""
    _seed_gold(client, "alice", "5")
    rate_id = client.get("/rates/live").json()["id"]

    def gift():
        return client.post("/gift/send", json={
            "sender": "alice", "recipient": "bob", "gold_grams": "5"
        })

    def sell():
        return client.post("/order/market", json={
            "user_id": "alice", "side": "sell", "gold_qty": "5", "rate_id": rate_id
        })

    with ThreadPoolExecutor(max_workers=2) as ex:
        f_g = ex.submit(gift)
        f_s = ex.submit(sell)
        rg, rs = f_g.result(), f_s.result()

    # exactly one of the two must have failed with 402 (insufficient gold)
    successes = [r for r in (rg, rs) if r.status_code == 200]
    failures = [r for r in (rg, rs) if r.status_code == 402]
    assert len(successes) == 1 and len(failures) == 1, \
        f"both ops should not succeed: gift={rg.status_code} sell={rs.status_code}"
    bal = client.get("/wallet/alice").json()
    assert Decimal(bal["gold_grams"]) == Decimal("0")


def test_limit_order_cancel_vs_execute_race(client):
    _seed_cash(client, "alice", "1000000")
    rate_id = client.get("/rates/live").json()["id"]
    rate_px = Decimal(client.get(f"/rates/{rate_id}").json()["cash_per_gram"])
    # set limit price WAY above market so a buy will cross at any rate
    o = client.post("/order/limit", json={
        "user_id": "alice", "side": "buy", "gold_qty": "1",
        "limit_price": str(rate_px * Decimal("10")),
    }).json()
    oid = o["order_id"]

    def cancel():
        return client.delete(f"/order/{oid}", params={"user_id": "alice"})

    def execute():
        return client.post(f"/order/{oid}/_execute", params={"rate_id": rate_id})

    with ThreadPoolExecutor(max_workers=2) as ex:
        f_c = ex.submit(cancel)
        f_e = ex.submit(execute)
        rc, re = f_c.result(), f_e.result()

    # final state must be exactly one of cancelled or filled, never both
    final = client.get(f"/wallet/alice").json()
    # ask the order back via a tiny query: just verify status via re-cancel
    status_check = client.delete(f"/order/{oid}", params={"user_id": "alice"})
    # re-cancelling a cancelled order returns 200; re-cancelling a filled order returns 409
    assert status_check.status_code in (200, 409)
    if status_check.status_code == 200:
        # was cancelled — no gold should have been credited
        assert Decimal(final["gold_grams"]) == Decimal("0")
    else:
        # was filled — gold should be credited, cash debited
        assert Decimal(final["gold_grams"]) == Decimal("1")


def test_concurrent_deposits_no_lost_updates(client):
    def dep():
        return client.post("/wallet/deposit", json={"user_id": "alice", "amount": "1"})

    with ThreadPoolExecutor(max_workers=20) as ex:
        rs = list(ex.map(lambda _: dep(), range(100)))

    assert all(r.status_code == 200 for r in rs)
    bal = client.get("/wallet/alice").json()
    assert Decimal(bal["cash"]) == Decimal("100")
    assert bal["version"] == 100  # every mutation bumped version exactly once
