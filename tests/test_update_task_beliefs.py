from __future__ import annotations

import copy
import math

import pytest

from scripts.task_belief_contracts import (
    HYPOTHESIS_CONTRACT,
    OBSERVATION_CONTRACT,
    STATE_CONTRACT,
    canonical_sha256,
)
from scripts.update_task_beliefs import normalized_outcome_score, update_belief_state


def state(probability: float = 0.6) -> dict[str, object]:
    return {
        "contract_version": STATE_CONTRACT,
        "task_id": "fixture-task",
        "round": 0,
        "claims_sha256": "a" * 64,
        "previous_state_sha256": None,
        "claims": [
            {
                "claim_id": f"C{index:03d}",
                "source_reliability": 0.8,
                "task_applicability": probability if index == 1 else 0.5,
                "update_count": 0,
            }
            for index in range(1, 6)
        ],
    }


def hypothesis(round_index: int = 1) -> dict[str, object]:
    return {
        "contract_version": HYPOTHESIS_CONTRACT,
        "task_id": "fixture-task",
        "round": round_index,
        "hypothesis_id": f"H{round_index:03d}",
        "origin": "claim_linked",
        "statement": "Normalize residual terms.",
        "family": "loss-scaling",
        "primary_claim_id": "C001",
        "predicted_direction": "decrease",
        "metric_key": "validation_l2re",
        "falsification_threshold": 0.02,
        "normalization_scale": 0.1,
        "reference_kind": "incumbent",
        "allowed_edit_surface": ["repo/method.py"],
        "isolation_reason": "Only residual normalization changes.",
    }


def observation(
    *,
    before: float = 0.8,
    after: float = 0.7,
    round_index: int = 1,
) -> dict[str, object]:
    registered = hypothesis(round_index)
    return {
        "contract_version": OBSERVATION_CONTRACT,
        "task_id": "fixture-task",
        "round": round_index,
        "hypothesis_id": f"H{round_index:03d}",
        "primary_claim_id": "C001",
        "metric_key": "validation_l2re",
        "metric_before": before,
        "metric_after": after,
        "metric_direction": "decrease",
        "noise_threshold": 0.02,
        "normalization_scale": 0.1,
        "outcome_score": normalized_outcome_score(
            before,
            after,
            direction="decrease",
            noise_threshold=0.02,
            normalization_scale=0.1,
        ),
        "execution_status": "ok",
        "attributable": True,
        "metric_revealed_during_audit": False,
        "hypothesis_sha256": canonical_sha256(registered),
        "attribution_audit_sha256": "b" * 64,
        "evaluator_sha256": "c" * 64,
    }


def test_direction_normalization_and_neutral_threshold() -> None:
    assert normalized_outcome_score(
        0.8,
        0.7,
        direction="decrease",
        noise_threshold=0.02,
        normalization_scale=0.1,
    ) == pytest.approx(1.0)
    assert normalized_outcome_score(
        0.8,
        0.79,
        direction="decrease",
        noise_threshold=0.02,
        normalization_scale=0.1,
    ) == 0.0
    assert normalized_outcome_score(
        0.8,
        0.9,
        direction="decrease",
        noise_threshold=0.02,
        normalization_scale=0.1,
    ) == pytest.approx(-1.0)
    assert normalized_outcome_score(
        0.7,
        0.8,
        direction="increase",
        noise_threshold=0.02,
        normalization_scale=0.1,
    ) == pytest.approx(1.0)


def test_positive_observation_updates_only_primary_claim() -> None:
    previous = state()
    updated, record = update_belief_state(previous, hypothesis(), observation(), eta=0.5)
    expected = 1 / (1 + math.exp(-(math.log(0.6 / 0.4) + 0.5)))
    assert updated["claims"][0]["task_applicability"] == pytest.approx(expected)
    assert updated["claims"][0]["update_count"] == 1
    assert updated["claims"][1]["task_applicability"] == 0.5
    assert updated["claims"][0]["source_reliability"] == 0.8
    assert updated["round"] == 1
    assert updated["previous_state_sha256"] == canonical_sha256(previous)
    assert record["status"] == "updated"
    assert record["previous_state_sha256"] == canonical_sha256(previous)
    assert record["next_state_sha256"] == canonical_sha256(updated)


def test_neutral_observation_records_no_probability_change() -> None:
    updated, record = update_belief_state(
        state(), hypothesis(), observation(after=0.79), eta=0.5
    )
    assert updated["claims"][0]["task_applicability"] == 0.6
    assert updated["claims"][0]["update_count"] == 1
    assert record["status"] == "neutral"
    assert record["outcome_score"] == 0.0


def test_repeated_contradictions_recover_strong_prior_without_zero_support() -> None:
    current = state(0.75)
    for round_index in range(1, 11):
        registered = hypothesis(round_index)
        observed = observation(before=0.8, after=0.9, round_index=round_index)
        current, _ = update_belief_state(current, registered, observed, eta=0.5)
    probability = current["claims"][0]["task_applicability"]
    assert 0.05 <= probability < 0.5


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda row: row.update(execution_status="failed"), "successful execution"),
        (lambda row: row.update(attributable=False), "attributable experiment"),
        (lambda row: row.update(metric_revealed_during_audit=True), "metric-blind"),
        (lambda row: row.update(hypothesis_sha256="d" * 64), "hypothesis hash mismatch"),
        (lambda row: row.update(outcome_score=0.25), "outcome_score mismatch"),
        (lambda row: row.update(metric_key="hidden_test_score"), "metric contract mismatch"),
    ],
)
def test_update_rejects_invalid_or_result_contaminated_observations(mutate, message: str) -> None:
    observed = observation()
    mutate(observed)
    with pytest.raises(ValueError, match=message):
        update_belief_state(state(), hypothesis(), observed)


def test_update_rejects_stale_round_and_does_not_mutate_inputs() -> None:
    previous = state()
    registered = hypothesis()
    observed = observation()
    originals = copy.deepcopy((previous, registered, observed))
    update_belief_state(previous, registered, observed)
    assert (previous, registered, observed) == originals
    with pytest.raises(ValueError, match="next sequential round"):
        update_belief_state(previous, hypothesis(2), observation(round_index=2))


def test_score_rejects_nonfinite_values_and_invalid_parameters() -> None:
    with pytest.raises(ValueError, match="finite"):
        normalized_outcome_score(
            math.nan,
            0.7,
            direction="decrease",
            noise_threshold=0.02,
            normalization_scale=0.1,
        )
    with pytest.raises(ValueError, match="normalization_scale"):
        normalized_outcome_score(
            0.8,
            0.7,
            direction="decrease",
            noise_threshold=0.02,
            normalization_scale=0.0,
        )
