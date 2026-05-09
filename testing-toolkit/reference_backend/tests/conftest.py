"""Pytest fixtures. Sets BBH_DB_URL to a temp file BEFORE importing app modules
so the engine binds to the test DB. Each test gets a freshly reset schema."""
from __future__ import annotations

import os
import pathlib

# Must run before any reference_backend.* import below.
_TEST_DB = pathlib.Path(__file__).parent / "_test.db"
os.environ["BBH_DB_URL"] = f"sqlite:///{_TEST_DB}"

import pytest
from fastapi.testclient import TestClient

from reference_backend.app import rates as rates_svc
from reference_backend.app.db import reset_db
from reference_backend.app.main import app


@pytest.fixture(autouse=True)
def fresh_db():
    reset_db()
    rates_svc.tick()
    yield


@pytest.fixture
def client():
    # raise_server_exceptions=False so 500s come back as responses, not raised
    # exceptions — necessary for the rollback chaos tests that intentionally
    # trigger errors mid-transaction.
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c
