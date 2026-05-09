"""All amounts are Numeric(38,18) — never Float. Wallets carry a version column
for optimistic locking; every mutation must increment it."""
from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import (
    String, Integer, DateTime, Numeric, ForeignKey, UniqueConstraint, CheckConstraint,
    TypeDecorator, Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class DecimalText(TypeDecorator):
    """Store Decimal as TEXT to dodge SQLite's REAL (float) affinity.
    Numeric(38,18) on SQLite silently coerces through float, which is the
    canonical money-handling bug we're trying to demonstrate doesn't happen here."""
    impl = Text
    cache_ok = True
    python_type = Decimal

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if isinstance(value, Decimal):
            return format(value, "f")
        return format(Decimal(str(value)), "f")

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return Decimal(value)


AMOUNT = DecimalText()


class Wallet(Base):
    __tablename__ = "wallets"
    user_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    cash: Mapped[Decimal] = mapped_column(AMOUNT, nullable=False, default=Decimal("0"))
    gold_grams: Mapped[Decimal] = mapped_column(AMOUNT, nullable=False, default=Decimal("0"))
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    __table_args__ = (
        CheckConstraint("cash >= 0", name="cash_nonneg"),
        CheckConstraint("gold_grams >= 0", name="gold_nonneg"),
    )


class LedgerEntry(Base):
    __tablename__ = "ledger"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("wallets.user_id"), index=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    cash_delta: Mapped[Decimal] = mapped_column(AMOUNT, nullable=False, default=Decimal("0"))
    gold_delta: Mapped[Decimal] = mapped_column(AMOUNT, nullable=False, default=Decimal("0"))
    ref_id: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    rate_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)


class IdempotencyKey(Base):
    __tablename__ = "idempotency_keys"
    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    endpoint: Mapped[str] = mapped_column(String(64), nullable=False)
    request_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    response_json: Mapped[str] = mapped_column(String, nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)


class Order(Base):
    __tablename__ = "orders"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("wallets.user_id"), index=True)
    side: Mapped[str] = mapped_column(String(8), nullable=False)   # buy|sell
    kind: Mapped[str] = mapped_column(String(8), nullable=False)   # limit|market
    gold_qty: Mapped[Decimal] = mapped_column(AMOUNT, nullable=False)
    limit_price: Mapped[Decimal | None] = mapped_column(AMOUNT, nullable=True)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="open")
    fill_price: Mapped[Decimal | None] = mapped_column(AMOUNT, nullable=True)
    fill_rate_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    settled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    __table_args__ = (
        CheckConstraint("gold_qty > 0", name="qty_pos"),
        CheckConstraint("status in ('open','filled','cancelled')", name="status_valid"),
        CheckConstraint("side in ('buy','sell')", name="side_valid"),
        CheckConstraint("kind in ('limit','market')", name="kind_valid"),
    )


class Gift(Base):
    __tablename__ = "gifts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sender: Mapped[str] = mapped_column(String(64), ForeignKey("wallets.user_id"), index=True)
    recipient: Mapped[str] = mapped_column(String(64), ForeignKey("wallets.user_id"), index=True)
    gold_grams: Mapped[Decimal] = mapped_column(AMOUNT, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="settled")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    __table_args__ = (
        CheckConstraint("sender != recipient", name="no_self_gift"),
        CheckConstraint("gold_grams > 0", name="gift_pos"),
    )


class Rate(Base):
    """Append-only price feed. Each tick gets a fresh id; stale-rate checks compare
    the rate_id used at order time against the latest id."""
    __tablename__ = "rates"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    cash_per_gram: Mapped[Decimal] = mapped_column(AMOUNT, nullable=False)
    as_of: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False, index=True)


class CheckoutOrder(Base):
    """Physical gold checkout. Either pay in cash from wallet, or surrender gold from wallet."""
    __tablename__ = "checkouts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(String(64), ForeignKey("wallets.user_id"), index=True)
    gold_grams: Mapped[Decimal] = mapped_column(AMOUNT, nullable=False)
    payment_method: Mapped[str] = mapped_column(String(8), nullable=False)  # cash|metal
    cash_paid: Mapped[Decimal | None] = mapped_column(AMOUNT, nullable=True)
    gold_surrendered: Mapped[Decimal | None] = mapped_column(AMOUNT, nullable=True)
    rate_id: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=_utcnow, nullable=False)
    __table_args__ = (
        CheckConstraint("gold_grams > 0", name="checkout_pos"),
        CheckConstraint("payment_method in ('cash','metal')", name="pay_valid"),
    )
