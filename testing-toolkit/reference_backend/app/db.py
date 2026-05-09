"""SQLite + SQLAlchemy setup. WAL mode + serialized writes for safe concurrency."""
from __future__ import annotations

import os
from contextlib import contextmanager
from decimal import getcontext
from typing import Iterator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker, DeclarativeBase

# Default Decimal context precision is 28; bump it well above 38 (our column
# width) so monetary arithmetic never silently rounds at the edges.
getcontext().prec = 60

DB_URL = os.environ.get("BBH_DB_URL", "sqlite:///./demo.db")

# check_same_thread=False so async route handlers can share a sessionmaker.
# isolation_level=None lets us drive BEGIN IMMEDIATE manually so writes serialize
# instead of racing each other into a "database is locked" error.
engine = create_engine(
    DB_URL,
    connect_args={"check_same_thread": False, "isolation_level": None},
    future=True,
)


@event.listens_for(engine, "connect")
def _sqlite_pragmas(dbapi_conn, _):
    cur = dbapi_conn.cursor()
    cur.execute("PRAGMA journal_mode=WAL;")
    cur.execute("PRAGMA synchronous=NORMAL;")
    cur.execute("PRAGMA foreign_keys=ON;")
    cur.execute("PRAGMA busy_timeout=5000;")
    cur.close()


SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)


class Base(DeclarativeBase):
    pass


def _ensure_prec() -> None:
    """The Decimal context is thread-local. FastAPI dispatches sync routes onto
    a fresh threadpool worker each call, so we re-set precision at every
    transaction boundary to guarantee no silent rounding."""
    from decimal import getcontext as _gc
    if _gc().prec < 60:
        _gc().prec = 60


@contextmanager
def write_tx() -> Iterator[Session]:
    """Serialized write transaction. BEGIN IMMEDIATE acquires the SQLite write lock
    up-front, so concurrent writers wait their turn instead of failing mid-flight."""
    _ensure_prec()
    session = SessionLocal()
    conn = session.connection()
    conn.exec_driver_sql("BEGIN IMMEDIATE")
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


@contextmanager
def read_tx() -> Iterator[Session]:
    _ensure_prec()
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def init_db() -> None:
    from . import models  # noqa: F401  -- register models
    Base.metadata.create_all(bind=engine)


def reset_db() -> None:
    """Used by tests."""
    from . import models  # noqa: F401
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
