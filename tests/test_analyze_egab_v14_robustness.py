from __future__ import annotations

import pytest

from scripts.analyze_egab_v14_robustness import (
    describe,
    weighted_contributions,
    weighted_estimate,
)


PAIRS = [
    {"pair_id": "a1", "task_id": "a", "stratum": "x", "delta": 1.0},
    {"pair_id": "a2", "task_id": "a", "stratum": "x", "delta": 3.0},
    {"pair_id": "a3", "task_id": "a", "stratum": "y", "delta": -2.0},
    {"pair_id": "b1", "task_id": "b", "stratum": "x", "delta": 2.0},
    {"pair_id": "b2", "task_id": "b", "stratum": "x", "delta": 4.0},
    {"pair_id": "b3", "task_id": "b", "stratum": "y", "delta": 0.0},
]


def test_describe_includes_distribution_and_sign_counts() -> None:
    summary = describe([-2.0, 0.0, 1.0, 3.0])
    assert summary["mean"] == pytest.approx(0.5)
    assert summary["median"] == pytest.approx(0.5)
    assert summary["q1"] == pytest.approx(-0.5)
    assert summary["q3"] == pytest.approx(1.5)
    assert (summary["wins"], summary["ties"], summary["losses"]) == (2, 1, 1)


def test_weighted_estimate_respects_task_and_stratum_weights() -> None:
    estimate = weighted_estimate(
        PAIRS,
        metric="delta",
        task_ids=["a", "b"],
        probabilities={"x": 0.75, "y": 0.25},
    )
    assert estimate == pytest.approx(1.625)


def test_pair_contributions_sum_to_weighted_estimate() -> None:
    contributions = weighted_contributions(
        PAIRS,
        metric="delta",
        task_ids=["a", "b"],
        probabilities={"x": 0.75, "y": 0.25},
    )
    assert sum(row["weighted_contribution"] for row in contributions) == pytest.approx(
        1.625
    )
