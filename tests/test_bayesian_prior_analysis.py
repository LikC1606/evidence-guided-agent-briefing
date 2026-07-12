import pytest

from scripts.analyze_bayesian_prior_experiment import (
    analyze_payload,
    bootstrap_mean_ci,
    normalized_utility,
    paired_differences,
    selected_route_prior_mass,
    summarize_trajectory,
)


def test_normalized_utility_handles_both_metric_directions() -> None:
    assert normalized_utility(
        0.7, baseline=0.5, target=0.9, direction="maximize"
    ) == pytest.approx(0.5)
    assert normalized_utility(
        0.3, baseline=0.5, target=0.1, direction="minimize"
    ) == pytest.approx(0.5)


def test_normalized_utility_rejects_nonimproving_target() -> None:
    with pytest.raises(ValueError, match="target must improve on baseline"):
        normalized_utility(0.6, baseline=0.5, target=0.4, direction="maximize")


def test_summary_uses_best_so_far_early_auc() -> None:
    result = summarize_trajectory([0.0, 0.4, 0.2, 0.8], early_horizon=3)

    assert result["best_at_1"] == 0.0
    assert result["best_at_3"] == 0.4
    assert result["early_best_so_far_auc"] == pytest.approx((0.0 + 0.4 + 0.4) / 3)
    assert result["final_best"] == 0.8


def test_paired_differences_require_complete_unique_blocks() -> None:
    rows = [
        {
            "task_id": "T1",
            "framework": "autoresearch",
            "seed": 11,
            "arm": "UNIFORM_PRIOR",
            "early_best_so_far_auc": 0.2,
        },
        {
            "task_id": "T1",
            "framework": "autoresearch",
            "seed": 11,
            "arm": "EGAB_PRIOR",
            "early_best_so_far_auc": 0.5,
        },
    ]

    assert paired_differences(
        rows,
        metric="early_best_so_far_auc",
        treatment="EGAB_PRIOR",
        control="UNIFORM_PRIOR",
    ) == [pytest.approx(0.3)]

    with pytest.raises(ValueError, match="incomplete paired block"):
        paired_differences(
            rows[:1],
            metric="early_best_so_far_auc",
            treatment="EGAB_PRIOR",
            control="UNIFORM_PRIOR",
        )


def test_bootstrap_interval_is_deterministic() -> None:
    first = bootstrap_mean_ci([0.1, 0.2, 0.3], seed=20260712, samples=200)
    second = bootstrap_mean_ci([0.1, 0.2, 0.3], seed=20260712, samples=200)

    assert first == second
    assert first[0] <= 0.2 <= first[1]


def test_selected_route_prior_mass_joins_trace_to_frozen_prior() -> None:
    prior = {
        "routes": [
            {"route_id": "R1", "prior_probability": 0.7},
            {"route_id": "R2", "prior_probability": 0.3},
        ]
    }
    trace = {"trace_status": "valid", "initial_route_id": "R2"}

    assert selected_route_prior_mass(prior, trace) == 0.3
    assert selected_route_prior_mass(prior, {"trace_status": "missing"}) is None


def test_analysis_payload_emits_both_preregistered_primary_comparisons() -> None:
    trajectories = []
    for seed in (11, 22):
        for arm, scores in {
            "NO_PRIOR": [0.5, 0.55, 0.6],
            "EVIDENCE_ONLY": [0.5, 0.6, 0.65],
            "UNIFORM_PRIOR": [0.5, 0.62, 0.68],
            "EGAB_PRIOR": [0.55, 0.7, 0.8],
        }.items():
            trajectories.append(
                {
                    "task_id": "T1",
                    "framework": "autoresearch",
                    "seed": seed,
                    "arm": arm,
                    "scores": scores,
                }
            )
    report = analyze_payload(
        {
            "metric_contracts": {
                "T1": {
                    "baseline": 0.5,
                    "target": 0.9,
                    "direction": "maximize",
                    "early_horizon": 3,
                }
            },
            "trajectories": trajectories,
            "analysis_seed": 7,
        }
    )

    assert report["status"] == "ok"
    comparisons = report["primary_comparisons"]
    assert {
        (row["control_arm"], row["treatment_arm"])
        for row in comparisons
    } == {
        ("EVIDENCE_ONLY", "EGAB_PRIOR"),
        ("UNIFORM_PRIOR", "EGAB_PRIOR"),
    }
    assert all(row["paired_block_count"] == 2 for row in comparisons)
    assert all(row["mean_delta"] > 0.0 for row in comparisons)
