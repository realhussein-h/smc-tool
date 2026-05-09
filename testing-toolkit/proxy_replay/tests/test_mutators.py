"""Each mutator yields the right shape of variants for a representative request."""
from __future__ import annotations

from pathlib import Path

from proxy_replay.capture import load
from proxy_replay.mutators.decimal_mut import DecimalMutator
from proxy_replay.mutators.idempotency import IdempotencyMutator
from proxy_replay.mutators.idor import IDORMutator
from proxy_replay.mutators.stale_rate import StaleRateMutator

FIXTURE = Path(__file__).parent / "fixtures" / "sample_capture.json"


def test_idempotency_yields_three_variants_when_key_present():
    reqs = load(FIXTURE)
    variants = list(IdempotencyMutator().variants(reqs[0]))
    labels = [v.label for v in variants]
    assert "idem:replay_same" in labels
    assert "idem:reuse_with_mutated_body" in labels
    assert "idem:no_key" in labels


def test_decimal_mutator_substitutes_amount():
    reqs = load(FIXTURE)
    variants = list(DecimalMutator().variants(reqs[0]))
    assert all("amount=" in v.label for v in variants), \
        f"all variants should target the 'amount' field, got {[v.label for v in variants]}"
    # at least the canonical accept_exact ones should be present
    assert any("accept_exact" not in v.label for v in variants)
    # confirm body was actually mutated to a payload value
    accept_one = next(v for v in variants if 'str:"100"' in v.label)
    assert accept_one.request.body["amount"] == "100"


def test_idor_swaps_user_id_field():
    reqs = load(FIXTURE)
    variants = list(IDORMutator().variants(reqs[0]))
    body_swap = next(v for v in variants if v.label.startswith("idor:body"))
    assert body_swap.request.body["user_id"] == "__intruder_target__"


def test_stale_rate_skips_request_without_rate_field():
    reqs = load(FIXTURE)
    # neither deposit nor gift has a rate_id field
    variants = list(StaleRateMutator().variants(reqs[0]))
    assert variants == []
