from __future__ import annotations

import pytest

from scripts.analyze_predictive_prior_v15_campaign import (
    ARMS,
    INPUT_CONTRACT,
    analyze_v15_trajectories,
)


def _input() -> dict[str, object]:
    utilities = {
        "NATIVE": [0.0, 0.1, 0.2],
        "EVIDENCE_ONLY": [0.05, 0.15, 0.25],
        "UNIFORM_PRIOR": [0.1, 0.2, 0.3],
        "LITERATURE_PRIOR": [0.2, 0.6, 0.8],
        "PERMUTED_PRIOR": [0.0, 0.1, 0.15],
    }
    rows = []
    for arm in ARMS:
        prior_available = arm in {"UNIFORM_PRIOR", "LITERATURE_PRIOR", "PERMUTED_PRIOR"}
        for round_index, utility in enumerate(utilities[arm], start=1):
            used = arm == "LITERATURE_PRIOR"
            rows.append(
                {
                    "task_id": "task-a",
                    "framework": "autoresearch",
                    "replicate_id": "1",
                    "arm": arm,
                    "round": round_index,
                    "normalized_utility": utility,
                    "cumulative_cost": round_index * 10.0,
                    "proposal_valid": not (arm == "NATIVE" and round_index == 2),
                    "prior_available": prior_available,
                    "prior_decision": "used" if used else "rejected" if prior_available else "not_available",
                    "factor_ids_used": ["f1"] if used else [],
                }
            )
    return {
        "contract_version": INPUT_CONTRACT,
        "round_budget": 3,
        "target_normalized_utility": 0.5,
        "bootstrap_seed": 17,
        "bootstrap_samples": 1000,
        "known_factor_ids_by_task": {"task-a": ["f1", "f2"]},
        "rows": rows,
    }


def test_v15_analysis_reports_complete_paired_efficacy_and_mechanism_metrics() -> None:
    report = analyze_v15_trajectories(_input())
    assert report["status"] == "complete"
    assert report["trajectory_count"] == 5
    literature = report["arms"]["LITERATURE_PRIOR"]
    assert literature["target_attainment_rate"] == 1.0
    assert literature["rounds_to_target_mean_among_attained"] == 2.0
    assert literature["cost_to_target_mean_among_attained"] == 20.0
    assert literature["prior_use_rate_mean"] == 1.0
    assert literature["factor_coverage_mean"] == 0.5
    assert report["arms"]["NATIVE"]["invalid_proposal_rate_mean"] == pytest.approx(1 / 3)
    primary = report["comparisons"][0]
    assert primary["role"] == "primary"
    assert primary["treatment"] == "LITERATURE_PRIOR"
    assert primary["control"] == "NATIVE"
    assert primary["metrics"]["best_so_far_auc"]["mean_improvement"] > 0
    assert primary["metrics"]["restricted_rounds_to_target"]["mean_improvement"] > 0
    assert len(report["mechanism_comparisons"]) == 3


def test_v15_analysis_rejects_an_incomplete_arm_trajectory() -> None:
    payload = _input()
    payload["rows"] = [
        row
        for row in payload["rows"]
        if not (row["arm"] == "PERMUTED_PRIOR" and row["round"] == 3)
    ]
    with pytest.raises(ValueError, match="trajectory is incomplete"):
        analyze_v15_trajectories(payload)
