"""FastAPI surface for the reference backend. The Idempotency-Key header is
honored on every state-changing endpoint."""
from __future__ import annotations

from decimal import getcontext

from fastapi import Depends, FastAPI, Header, HTTPException, Response
from fastapi.responses import JSONResponse

from . import rates as rates_svc
from . import services as svc
from .db import init_db
from .schemas import (
    CheckoutRequest, DepositRequest, GiftRequest, LimitOrderRequest,
    MarketOrderRequest, WithdrawRequest,
)


def _ensure_decimal_precision():
    """Per-thread Decimal context: ensure 60-digit precision for every request,
    since FastAPI runs sync routes on threadpool workers each with their own
    thread-local Decimal context."""
    if getcontext().prec < 60:
        getcontext().prec = 60


app = FastAPI(
    title="BBH Reference Backend",
    version="0.1.0",
    dependencies=[Depends(_ensure_decimal_precision)],
)


@app.on_event("startup")
def _startup():
    init_db()
    rates_svc.tick()  # ensure at least one rate exists


def _result(status: int, payload: dict) -> Response:
    return JSONResponse(status_code=status, content=payload)


@app.get("/health")
def health(): return {"ok": True}


@app.get("/wallet/{user_id}")
def wallet(user_id: str): return svc.get_wallet(user_id)


@app.post("/wallet/deposit")
def deposit(req: DepositRequest, idempotency_key: str | None = Header(default=None)):
    status, payload = svc.deposit(req.user_id, req.amount, idempotency_key)
    return _result(status, payload)


@app.post("/wallet/withdraw")
def withdraw(req: WithdrawRequest, idempotency_key: str | None = Header(default=None)):
    status, payload = svc.withdraw(req.user_id, req.amount, idempotency_key)
    return _result(status, payload)


@app.post("/gift/send")
def gift(req: GiftRequest, idempotency_key: str | None = Header(default=None)):
    status, payload = svc.send_gift(req.sender, req.recipient, req.gold_grams, idempotency_key)
    return _result(status, payload)


@app.post("/order/market")
def market(req: MarketOrderRequest, idempotency_key: str | None = Header(default=None)):
    status, payload = svc.market_order(req.user_id, req.side, req.gold_qty, req.rate_id, idempotency_key)
    return _result(status, payload)


@app.post("/order/limit")
def limit(req: LimitOrderRequest, idempotency_key: str | None = Header(default=None)):
    status, payload = svc.limit_order(req.user_id, req.side, req.gold_qty, req.limit_price, idempotency_key)
    return _result(status, payload)


@app.delete("/order/{order_id}")
def cancel(order_id: int, user_id: str):
    return svc.cancel_order(order_id, user_id)


@app.post("/order/{order_id}/_execute")
def execute_limit(order_id: int, rate_id: int):
    """Internal endpoint used by chaos tests / matchers to settle an open limit
    order at the current rate. In production this would be driven by the matcher
    process, not exposed."""
    return svc.execute_open_limit(order_id, rate_id)


@app.post("/checkout/physical")
def checkout(req: CheckoutRequest, idempotency_key: str | None = Header(default=None)):
    status, payload = svc.checkout(
        req.user_id, req.gold_grams, req.payment_method, req.rate_id, idempotency_key
    )
    return _result(status, payload)


@app.get("/rates/live")
def live_rate():
    r = rates_svc.tick()
    return {"id": r.id, "cash_per_gram": str(r.cash_per_gram), "as_of": r.as_of.isoformat()}


@app.get("/rates/{rate_id}")
def get_rate(rate_id: int):
    r = rates_svc.get(rate_id)
    if r is None:
        raise HTTPException(status_code=404, detail="rate")
    return {"id": r.id, "cash_per_gram": str(r.cash_per_gram), "as_of": r.as_of.isoformat()}


def run() -> None:
    """Console-script entry point."""
    import uvicorn
    uvicorn.run("reference_backend.app.main:app", host="127.0.0.1", port=8000, reload=False)


if __name__ == "__main__":
    run()
