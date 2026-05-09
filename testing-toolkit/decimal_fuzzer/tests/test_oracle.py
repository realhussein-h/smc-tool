"""Unit tests for the oracle's classification rules."""
from __future__ import annotations

from decimal import Decimal

from decimal_fuzzer.oracle import classify
from decimal_fuzzer.payloads import Payload


def test_accept_exact_pass():
    p = Payload("t", "1", "accept_exact", Decimal("1"))
    v = classify(p, status=200, before=Decimal(0), after=Decimal(1))
    assert v.label == "PASS" and not v.bug


def test_accept_exact_wrong_amount_is_bug():
    p = Payload("t", "1", "accept_exact", Decimal("1"))
    v = classify(p, status=200, before=Decimal(0), after=Decimal("0.999"))
    assert v.label == "WRONG_AMOUNT" and v.bug


def test_reject_payload_accepted_is_bug():
    p = Payload("t", "-1", "reject", Decimal("-1"))
    v = classify(p, status=200, before=Decimal(0), after=Decimal("-1"))
    assert v.bug


def test_reject_payload_actually_rejected_passes():
    p = Payload("t", "-1", "reject", Decimal("-1"))
    v = classify(p, status=400, before=None, after=None)
    assert not v.bug


def test_5xx_always_bug():
    p = Payload("t", "1", "accept_exact", Decimal("1"))
    v = classify(p, status=500, before=None, after=None)
    assert v.bug and v.label == "CRASH"


def test_garbage_silently_coerced_is_bug():
    p = Payload("t", "garbage", "reject_or_normalize", canonical=None)
    v = classify(p, status=200, before=Decimal(0), after=Decimal("1"))
    assert v.bug and v.label == "COERCED_FROM_GARBAGE"
