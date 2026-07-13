#!/usr/bin/env python3
"""Apply conservative generalized-Bayesian updates to task-local beliefs."""

from __future__ import annotations

import copy
import math
from typing import Any

from scripts.task_belief_contracts import (
    STATE_CONTRACT,
    UPDATE_CONTRACT,
    canonical_sha256,
    validate_belief_observation,
    validate_belief_state,
    validate_belief_update,
    validate_hypothesis_registration,
)


def _finite(value: object, field: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
    ):
        raise ValueError(f"{field} must be finite")
    return float(value)


def normalized_outcome_score(
    before: float,
    after: float,
    *,
    direction: str,
    noise_threshold: float,
    normalization_scale: float,
) -> float:
    before_value = _finite(before, "metric_before")
    after_value = _finite(after, "metric_after")
    threshold = _finite(noise_threshold, "noise_threshold")
    scale = _finite(normalization_scale, "normalization_scale")
    if direction not in {"increase", "decrease"}:
        raise ValueError("direction must be increase or decrease")
    if threshold < 0:
        raise ValueError("noise_threshold must be non-negative")
    if scale <= 0:
        raise ValueError("normalization_scale must be positive")
    improvement = (
        after_value - before_value
        if direction == "increase"
        else before_value - after_value
    )
    if abs(improvement) <= threshold:
        return 0.0
    return min(1.0, max(-1.0, improvement / scale))


def _validate_identity(
    previous: dict[str, object],
    hypothesis: dict[str, object],
    observation: dict[str, object],
) -> None:
    next_round = int(previous["round"]) + 1
    if hypothesis.get("round") != next_round or observation.get("round") != next_round:
        raise ValueError("belief update must use the next sequential round")
    for field in ("task_id",):
        if previous.get(field) != hypothesis.get(field) or hypothesis.get(field) != observation.get(field):
            raise ValueError(f"belief update {field} mismatch")
    if hypothesis.get("hypothesis_id") != observation.get("hypothesis_id"):
        raise ValueError("belief update hypothesis_id mismatch")
    if hypothesis.get("primary_claim_id") != observation.get("primary_claim_id"):
        raise ValueError("belief update primary_claim_id mismatch")
    if hypothesis.get("metric_key") != observation.get("metric_key"):
        raise ValueError("belief update metric contract mismatch")
    if hypothesis.get("predicted_direction") != observation.get("metric_direction"):
        raise ValueError("belief update metric direction mismatch")
    if not math.isclose(
        float(hypothesis["falsification_threshold"]),
        float(observation["noise_threshold"]),
        abs_tol=1e-12,
    ):
        raise ValueError("belief update noise threshold mismatch")
    if not math.isclose(
        float(hypothesis["normalization_scale"]),
        float(observation["normalization_scale"]),
        abs_tol=1e-12,
    ):
        raise ValueError("belief update normalization scale mismatch")


def update_belief_state(
    previous: dict[str, object],
    hypothesis: dict[str, object],
    observation: dict[str, object],
    *,
    eta: float = 0.5,
    lower_posterior: float = 0.05,
    upper_posterior: float = 0.95,
) -> tuple[dict[str, object], dict[str, object]]:
    fixture_mode = isinstance(previous.get("claims"), list) and len(previous["claims"]) < 5
    state_errors = validate_belief_state(previous, fixture_mode=fixture_mode)
    hypothesis_errors = validate_hypothesis_registration(hypothesis)
    observation_errors = validate_belief_observation(observation)
    if state_errors or hypothesis_errors or observation_errors:
        raise ValueError("; ".join([*state_errors, *hypothesis_errors, *observation_errors]))
    eta_value = _finite(eta, "eta")
    if eta_value <= 0:
        raise ValueError("eta must be positive")
    if not 0 < lower_posterior < 0.5 < upper_posterior < 1:
        raise ValueError("posterior bounds must straddle 0.5 inside (0, 1)")
    if hypothesis.get("origin") != "claim_linked":
        raise ValueError("belief update requires a claim_linked hypothesis")
    if observation.get("execution_status") != "ok":
        raise ValueError("belief update requires successful execution")
    if observation.get("attributable") is not True:
        raise ValueError("belief update requires an attributable experiment")
    if observation.get("metric_revealed_during_audit") is not False:
        raise ValueError("belief update requires metric-blind attribution")
    _validate_identity(previous, hypothesis, observation)
    if observation.get("hypothesis_sha256") != canonical_sha256(hypothesis):
        raise ValueError("belief update hypothesis hash mismatch")
    computed_score = normalized_outcome_score(
        float(observation["metric_before"]),
        float(observation["metric_after"]),
        direction=str(observation["metric_direction"]),
        noise_threshold=float(observation["noise_threshold"]),
        normalization_scale=float(observation["normalization_scale"]),
    )
    if not math.isclose(computed_score, float(observation["outcome_score"]), abs_tol=1e-12):
        raise ValueError("belief update outcome_score mismatch")

    primary_claim_id = str(hypothesis["primary_claim_id"])
    rows = previous["claims"]
    assert isinstance(rows, list)
    matching = [row for row in rows if isinstance(row, dict) and row.get("claim_id") == primary_claim_id]
    if len(matching) != 1:
        raise ValueError("belief update primary claim is not present exactly once")
    previous_probability = float(matching[0]["task_applicability"])
    log_odds = math.log(previous_probability / (1.0 - previous_probability))
    raw_probability = 1.0 / (1.0 + math.exp(-(log_odds + eta_value * computed_score)))
    next_probability = min(upper_posterior, max(lower_posterior, raw_probability))

    next_state = copy.deepcopy(previous)
    next_state["contract_version"] = STATE_CONTRACT
    next_state["round"] = int(previous["round"]) + 1
    next_state["previous_state_sha256"] = canonical_sha256(previous)
    next_rows = next_state["claims"]
    assert isinstance(next_rows, list)
    for row in next_rows:
        if isinstance(row, dict) and row.get("claim_id") == primary_claim_id:
            row["task_applicability"] = next_probability
            row["update_count"] = int(row["update_count"]) + 1
    next_errors = validate_belief_state(next_state, fixture_mode=fixture_mode)
    if next_errors:
        raise ValueError("; ".join(next_errors))

    status = "neutral" if computed_score == 0.0 else "updated"
    update: dict[str, Any] = {
        "contract_version": UPDATE_CONTRACT,
        "task_id": previous["task_id"],
        "round": next_state["round"],
        "primary_claim_id": primary_claim_id,
        "status": status,
        "previous_probability": previous_probability,
        "outcome_score": computed_score,
        "next_probability": next_probability,
        "previous_state_sha256": canonical_sha256(previous),
        "hypothesis_sha256": canonical_sha256(hypothesis),
        "observation_sha256": canonical_sha256(observation),
        "next_state_sha256": canonical_sha256(next_state),
    }
    update_errors = validate_belief_update(update)
    if update_errors:
        raise ValueError("; ".join(update_errors))
    return next_state, update
