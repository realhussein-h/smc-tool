"""All money-mutating operations live here. Every public function runs inside a
single write_tx() so balances + ledger entries land atomically."""
from __future__ import annotations

from decimal import Decimal
from typing import Tuple

from fastapi import HTTPException
from sqlalchemy import select

from . import rates as rates_svc
from .db import write_tx, read_tx
from .idem import with_idempotency
from .models import (
    CheckoutOrder, Gift, IdempotencyKey, LedgerEntry, Order, Rate, Wallet,
)

ZERO = Decimal("0")


def _get_or_create_wallet(s, user_id: str) -> Wallet:
    w = s.get(Wallet, user_id)
    if w is None:
        w = Wallet(user_id=user_id, cash=ZERO, gold_grams=ZERO, version=0)
        s.add(w)
        s.flush()
    return w


def _bump(w: Wallet, *, cash: Decimal = ZERO, gold: Decimal = ZERO) -> None:
    new_cash = w.cash + cash
    new_gold = w.gold_grams + gold
    if new_cash < 0:
        raise HTTPException(status_code=402, detail="insufficient cash")
    if new_gold < 0:
        raise HTTPException(status_code=402, detail="insufficient gold")
    w.cash = new_cash
    w.gold_grams = new_gold
    w.version += 1


def _wallet_view(w: Wallet) -> dict:
    return {
        "user_id": w.user_id,
        "cash": str(w.cash),
        "gold_grams": str(w.gold_grams),
        "version": w.version,
    }


# ---------- wallet ----------

def get_wallet(user_id: str) -> dict:
    with read_tx() as s:
        w = s.get(Wallet, user_id)
        if w is None:
            return {"user_id": user_id, "cash": "0", "gold_grams": "0", "version": 0}
        return _wallet_view(w)


def deposit(user_id: str, amount: Decimal, idem_key: str | None) -> Tuple[int, dict]:
    if amount <= 0:
        raise HTTPException(status_code=400, detail="amount must be positive")
    with write_tx() as s:
        body = {"user_id": user_id, "amount": str(amount)}

        def do():
            w = _get_or_create_wallet(s, user_id)
            _bump(w, cash=amount)
            s.add(LedgerEntry(user_id=user_id, kind="deposit", cash_delta=amount, ref_id=idem_key))
            return 200, _wallet_view(w)

        return with_idempotency(s, idem_key, "deposit", body, do)


def withdraw(user_id: str, amount: Decimal, idem_key: str | None) -> Tuple[int, dict]:
    if amount <= 0:
        raise HTTPException(status_code=400, detail="amount must be positive")
    with write_tx() as s:
        body = {"user_id": user_id, "amount": str(amount)}

        def do():
            w = _get_or_create_wallet(s, user_id)
            _bump(w, cash=-amount)
            s.add(LedgerEntry(user_id=user_id, kind="withdraw", cash_delta=-amount, ref_id=idem_key))
            return 200, _wallet_view(w)

        return with_idempotency(s, idem_key, "withdraw", body, do)


# ---------- gifts ----------

def send_gift(sender: str, recipient: str, gold_grams: Decimal, idem_key: str | None) -> Tuple[int, dict]:
    if sender == recipient:
        raise HTTPException(status_code=400, detail="cannot gift to self")
    if gold_grams <= 0:
        raise HTTPException(status_code=400, detail="gift must be positive")
    with write_tx() as s:
        body = {"sender": sender, "recipient": recipient, "gold_grams": str(gold_grams)}

        def do():
            sw = _get_or_create_wallet(s, sender)
            rw = _get_or_create_wallet(s, recipient)
            _bump(sw, gold=-gold_grams)
            _bump(rw, gold=gold_grams)
            g = Gift(sender=sender, recipient=recipient, gold_grams=gold_grams)
            s.add(g)
            s.add(LedgerEntry(user_id=sender, kind="gift_out", gold_delta=-gold_grams, ref_id=idem_key))
            s.add(LedgerEntry(user_id=recipient, kind="gift_in", gold_delta=gold_grams, ref_id=idem_key))
            s.flush()
            return 200, {"gift_id": g.id, "sender": _wallet_view(sw), "recipient": _wallet_view(rw)}

        return with_idempotency(s, idem_key, "gift", body, do)


# ---------- orders ----------

def market_order(user_id: str, side: str, gold_qty: Decimal, rate_id: int,
                 idem_key: str | None) -> Tuple[int, dict]:
    if gold_qty <= 0:
        raise HTTPException(status_code=400, detail="qty must be positive")
    if rates_svc.is_stale(rate_id):
        raise HTTPException(status_code=409, detail="stale rate; refresh and retry")
    rate = rates_svc.get(rate_id)
    if rate is None:
        raise HTTPException(status_code=404, detail="unknown rate_id")

    cash_amount = (gold_qty * rate.cash_per_gram).quantize(Decimal("0.000000000000000001"))

    with write_tx() as s:
        body = {"user_id": user_id, "side": side, "gold_qty": str(gold_qty), "rate_id": rate_id}

        def do():
            w = _get_or_create_wallet(s, user_id)
            if side == "buy":
                _bump(w, cash=-cash_amount, gold=gold_qty)
            else:
                _bump(w, cash=cash_amount, gold=-gold_qty)
            o = Order(
                user_id=user_id, side=side, kind="market",
                gold_qty=gold_qty, status="filled",
                fill_price=rate.cash_per_gram, fill_rate_id=rate.id,
            )
            s.add(o)
            s.add(LedgerEntry(
                user_id=user_id,
                kind=f"market_{side}",
                cash_delta=(-cash_amount if side == "buy" else cash_amount),
                gold_delta=(gold_qty if side == "buy" else -gold_qty),
                rate_id=rate.id, ref_id=idem_key,
            ))
            s.flush()
            return 200, {"order_id": o.id, "fill_price": str(rate.cash_per_gram),
                         "wallet": _wallet_view(w)}

        return with_idempotency(s, idem_key, f"market_{side}", body, do)


def limit_order(user_id: str, side: str, gold_qty: Decimal, limit_price: Decimal,
                idem_key: str | None) -> Tuple[int, dict]:
    if gold_qty <= 0 or limit_price <= 0:
        raise HTTPException(status_code=400, detail="qty and price must be positive")
    with write_tx() as s:
        body = {"user_id": user_id, "side": side, "gold_qty": str(gold_qty),
                "limit_price": str(limit_price)}

        def do():
            _ = _get_or_create_wallet(s, user_id)
            o = Order(user_id=user_id, side=side, kind="limit",
                      gold_qty=gold_qty, limit_price=limit_price, status="open")
            s.add(o)
            s.flush()
            return 200, {"order_id": o.id, "status": "open"}

        return with_idempotency(s, idem_key, f"limit_{side}", body, do)


def cancel_order(order_id: int, user_id: str) -> dict:
    """Cancel-or-fail. If the order has already filled, returns 409.
    The fill path also runs inside write_tx, so cancel + fill serialize cleanly."""
    with write_tx() as s:
        o = s.get(Order, order_id)
        if o is None:
            raise HTTPException(status_code=404, detail="order not found")
        if o.user_id != user_id:
            raise HTTPException(status_code=403, detail="not your order")
        if o.status == "cancelled":
            return {"order_id": o.id, "status": "cancelled"}
        if o.status == "filled":
            raise HTTPException(status_code=409, detail="order already filled")
        o.status = "cancelled"
        return {"order_id": o.id, "status": "cancelled"}


def execute_open_limit(order_id: int, rate_id: int) -> dict:
    """Settle an open limit order at the current rate (if it crosses the limit).
    Used by chaos tests to race against cancel_order."""
    rate = rates_svc.get(rate_id)
    if rate is None:
        raise HTTPException(status_code=404, detail="rate")
    with write_tx() as s:
        o = s.get(Order, order_id)
        if o is None or o.kind != "limit":
            raise HTTPException(status_code=404, detail="limit order")
        if o.status != "open":
            raise HTTPException(status_code=409, detail=f"order is {o.status}")
        # naive crossing rule
        crosses = (o.side == "buy" and rate.cash_per_gram <= o.limit_price) or \
                  (o.side == "sell" and rate.cash_per_gram >= o.limit_price)
        if not crosses:
            return {"order_id": o.id, "status": "open", "crossed": False}
        cash_amount = (o.gold_qty * rate.cash_per_gram).quantize(Decimal("0.000000000000000001"))
        w = _get_or_create_wallet(s, o.user_id)
        if o.side == "buy":
            _bump(w, cash=-cash_amount, gold=o.gold_qty)
        else:
            _bump(w, cash=cash_amount, gold=-o.gold_qty)
        o.status = "filled"
        o.fill_price = rate.cash_per_gram
        o.fill_rate_id = rate.id
        s.add(LedgerEntry(
            user_id=o.user_id, kind=f"limit_fill_{o.side}",
            cash_delta=(-cash_amount if o.side == "buy" else cash_amount),
            gold_delta=(o.gold_qty if o.side == "buy" else -o.gold_qty),
            rate_id=rate.id, ref_id=str(o.id),
        ))
        return {"order_id": o.id, "status": "filled", "fill_price": str(rate.cash_per_gram)}


# ---------- physical checkout ----------

def checkout(user_id: str, gold_grams: Decimal, payment_method: str, rate_id: int,
             idem_key: str | None) -> Tuple[int, dict]:
    if gold_grams <= 0:
        raise HTTPException(status_code=400, detail="grams must be positive")
    if payment_method not in ("cash", "metal"):
        raise HTTPException(status_code=400, detail="payment_method must be cash or metal")
    if rates_svc.is_stale(rate_id):
        raise HTTPException(status_code=409, detail="stale rate")
    rate = rates_svc.get(rate_id)
    if rate is None:
        raise HTTPException(status_code=404, detail="rate")

    with write_tx() as s:
        body = {"user_id": user_id, "gold_grams": str(gold_grams),
                "payment_method": payment_method, "rate_id": rate_id}

        def do():
            w = _get_or_create_wallet(s, user_id)
            cash_paid = None
            gold_surrendered = None
            if payment_method == "cash":
                cost = (gold_grams * rate.cash_per_gram).quantize(Decimal("0.000000000000000001"))
                _bump(w, cash=-cost)
                cash_paid = cost
                s.add(LedgerEntry(user_id=user_id, kind="checkout_cash",
                                  cash_delta=-cost, rate_id=rate.id, ref_id=idem_key))
            else:  # metal exchange — surrender same amount of gold
                _bump(w, gold=-gold_grams)
                gold_surrendered = gold_grams
                s.add(LedgerEntry(user_id=user_id, kind="checkout_metal",
                                  gold_delta=-gold_grams, rate_id=rate.id, ref_id=idem_key))
            c = CheckoutOrder(
                user_id=user_id, gold_grams=gold_grams, payment_method=payment_method,
                cash_paid=cash_paid, gold_surrendered=gold_surrendered, rate_id=rate.id,
            )
            s.add(c)
            s.flush()
            return 200, {"checkout_id": c.id, "wallet": _wallet_view(w)}

        return with_idempotency(s, idem_key, "checkout", body, do)
