import pytest

from scripts.analyze_bayesian_prior_experiment import (
    analyze_payload,
    bootstrap_mean_ci,
    normalized_utility,
    paired_differences,
    selected_route_prior_mass,
    summarize_trajectory,
)


def endpoint_payload(mechanism_rows: object) -> dict[str, object]:
    trajectories = []
    for arm in ("NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"):
        trajectories.append(
            {
                "task_id": "T1",
                "framework": "autoresearch",
                "seed": 11,
                "arm": arm,
                "scores": [0.5],
            }
        )
    return {
        "metric_contracts": {
            "T1": {
                "baseline": 0.0,
                "target": 1.0,
                "direction": "maximize",
                "early_horizon": 1,
            }
        },
        "trajectories": trajectories,
        "mechanism_rows": mechanism_rows,
    }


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

    with pytest.raises(ValueError, match="duplicate arm in paired block"):
        paired_differences(
            [*rows, dict(rows[-1])],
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
    assert {(row["control_arm"], row["treatment_arm"]) for row in comparisons} == {
        ("EVIDENCE_ONLY", "EGAB_PRIOR"),
        ("UNIFORM_PRIOR", "EGAB_PRIOR"),
    }
    assert all(row["paired_block_count"] == 2 for row in comparisons)
    assert all(row["mean_delta"] > 0.0 for row in comparisons)
    assert all(row["pooled_scope"] == "exploratory" for row in comparisons)
    assert all(
        row["standardized_paired_effect_size_method"] == "cohen_dz"
        for row in comparisons
    )
    assert all(row["per_task"][0]["task_id"] == "T1" for row in comparisons)
    assert all(
        row["per_task"][0]["standardized_paired_effect_size"] is None
        for row in comparisons
    )
    supporting = report["supporting_comparisons"]
    assert [(row["control_arm"], row["treatment_arm"]) for row in supporting] == [
        ("NO_PRIOR", "EGAB_PRIOR")
    ]
    assert supporting[0]["evidential_role"] == (
        "supporting_only_not_bayesian_mechanism_evidence"
    )
    assert report["mechanism_analysis"]["status"] == "not_available"


def test_analysis_reports_per_task_paired_effects() -> None:
    trajectories = []
    values = {
        ("T1", 11): {
            "NO_PRIOR": 0.0,
            "EVIDENCE_ONLY": 0.2,
            "UNIFORM_PRIOR": 0.1,
            "EGAB_PRIOR": 0.4,
        },
        ("T1", 22): {
            "NO_PRIOR": 0.1,
            "EVIDENCE_ONLY": 0.3,
            "UNIFORM_PRIOR": 0.2,
            "EGAB_PRIOR": 0.6,
        },
        ("T2", 11): {
            "NO_PRIOR": 0.3,
            "EVIDENCE_ONLY": 0.5,
            "UNIFORM_PRIOR": 0.4,
            "EGAB_PRIOR": 0.6,
        },
        ("T2", 22): {
            "NO_PRIOR": 0.2,
            "EVIDENCE_ONLY": 0.4,
            "UNIFORM_PRIOR": 0.3,
            "EGAB_PRIOR": 0.7,
        },
    }
    for (task_id, seed), by_arm in values.items():
        for arm, score in by_arm.items():
            trajectories.append(
                {
                    "task_id": task_id,
                    "framework": "autoresearch",
                    "seed": seed,
                    "arm": arm,
                    "scores": [score],
                }
            )

    report = analyze_payload(
        {
            "metric_contracts": {
                task_id: {
                    "baseline": 0.0,
                    "target": 1.0,
                    "direction": "maximize",
                    "early_horizon": 1,
                }
                for task_id in ("T1", "T2")
            },
            "trajectories": trajectories,
            "analysis_seed": 7,
        }
    )

    for comparison in [
        *report["primary_comparisons"],
        *report["supporting_comparisons"],
    ]:
        assert [row["task_id"] for row in comparison["per_task"]] == ["T1", "T2"]
        assert all(row["paired_block_count"] == 2 for row in comparison["per_task"])
        assert all(
            row["standardized_paired_effect_size"] is not None
            for row in comparison["per_task"]
        )
        assert all(
            row["bootstrap_ci95"]
            == list(
                bootstrap_mean_ci(
                    row["paired_differences"], seed=7
                )
            )
            for row in comparison["per_task"]
        )
        assert comparison["standardized_paired_effect_size"] is not None


def test_mechanism_analysis_uses_only_frozen_prior_and_valid_trace() -> None:
    prior = {
        "routes": [
            {"route_id": "R1", "prior_probability": 0.75},
            {"route_id": "R2", "prior_probability": 0.25},
        ]
    }
    mechanism_rows = [
        {
            "arm": "EGAB_PRIOR",
            "task_id": "T1",
            "framework": "autoresearch",
            "seed": 11,
            "prior": prior,
            "trace": {"trace_status": "valid", "initial_route_id": "R1"},
        },
        {
            "arm": "EGAB_PRIOR",
            "task_id": "T1",
            "framework": "autoresearch",
            "seed": 22,
            "prior": prior,
            "trace": {"trace_status": "valid", "initial_route_id": "R2"},
        },
        {
            "arm": "EGAB_PRIOR",
            "task_id": "T1",
            "framework": "autoresearch",
            "seed": 33,
            "prior": prior,
            "trace": {"trace_status": "missing"},
        },
    ]
    trajectories = []
    for seed in (11, 22):
        for arm in ("NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"):
            trajectories.append(
                {
                    "task_id": "T1",
                    "framework": "autoresearch",
                    "seed": seed,
                    "arm": arm,
                    "scores": [0.5],
                }
            )

    report = analyze_payload(
        {
            "metric_contracts": {
                "T1": {
                    "baseline": 0.0,
                    "target": 1.0,
                    "direction": "maximize",
                    "early_horizon": 1,
                }
            },
            "trajectories": trajectories,
            "mechanism_rows": mechanism_rows,
        }
    )

    mechanism = report["mechanism_analysis"]
    assert mechanism["status"] == "available"
    summary = mechanism["by_arm"]["EGAB_PRIOR"]
    assert summary["valid_trace_count"] == 2
    assert summary["missing_trace_count"] == 1
    assert summary["initial_route_adoption"] == {
        "R1": {"count": 1, "rate": 0.5},
        "R2": {"count": 1, "rate": 0.5},
    }
    assert summary["mean_selected_prior_mass"] == pytest.approx(0.5)
    assert summary["top_prior_adoption_rate"] == pytest.approx(0.5)
    assert summary["prior_action_rank_correlation"] == pytest.approx(0.0)
    assert summary["route_selection_brier_score"] == pytest.approx(0.625)
    assert summary["route_level_prior_calibration"] == {
        "status": "not_available",
        "reason": "route_outcomes missing",
        "outcome_count": 0,
        "invalid_outcome_row_count": 0,
    }


def test_route_level_calibration_uses_improvement_outcomes_not_actions() -> None:
    prior = {
        "routes": [
            {"route_id": "R1", "prior_probability": 0.75},
            {"route_id": "R2", "prior_probability": 0.25},
        ]
    }
    report = analyze_payload(
        endpoint_payload(
            [
                {
                    "arm": "EGAB_PRIOR",
                    "task_id": "T1",
                    "framework": "autoresearch",
                    "seed": 11,
                    "prior": prior,
                    "trace": {
                        "trace_status": "valid",
                        "initial_route_id": "R1",
                    },
                    "route_outcomes": {"R1": True, "R2": 0},
                }
            ]
        )
    )

    summary = report["mechanism_analysis"]["by_arm"]["EGAB_PRIOR"]
    assert summary["route_selection_brier_score"] == pytest.approx(0.125)
    assert summary["route_level_prior_calibration"] == {
        "status": "available",
        "metric": "mean_route_outcome_brier_score",
        "mean_route_outcome_brier_score": pytest.approx(0.0625),
        "outcome_count": 2,
        "route_outcome_row_count": 1,
        "invalid_outcome_row_count": 0,
    }


def test_missing_and_incomplete_mechanism_rows_do_not_abort_endpoint() -> None:
    report = analyze_payload(endpoint_payload([None, {}]))

    assert report["status"] == "ok"
    mechanism = report["mechanism_analysis"]
    assert mechanism["status"] == "not_available"
    assert mechanism["reason"] == "no valid mechanism rows"
    assert mechanism["input_row_count"] == 2
    assert mechanism["accepted_row_count"] == 0
    assert mechanism["missing_row_count"] == 1
    assert mechanism["invalid_row_count"] == 1
    assert mechanism["invalid_reasons"] == {"incomplete_row": 1}


def test_invalid_prior_and_trace_do_not_abort_endpoint() -> None:
    report = analyze_payload(
        endpoint_payload(
            [
                {
                    "arm": "EGAB_PRIOR",
                    "task_id": "T1",
                    "framework": "autoresearch",
                    "seed": 11,
                    "prior": "invalid",
                    "trace": [],
                }
            ]
        )
    )

    assert report["status"] == "ok"
    mechanism = report["mechanism_analysis"]
    assert mechanism["status"] == "not_available"
    assert mechanism["reason"] == "no valid mechanism rows"
    assert mechanism["input_row_count"] == 1
    assert mechanism["accepted_row_count"] == 0
    assert mechanism["missing_row_count"] == 0
    assert mechanism["invalid_row_count"] == 1
    assert mechanism["invalid_reasons"] == {"invalid_prior_or_trace": 1}


@pytest.mark.parametrize("mechanism_rows", ["invalid", 7, {}, True])
def test_arbitrary_mechanism_rows_input_does_not_abort_endpoint(
    mechanism_rows: object,
) -> None:
    report = analyze_payload(endpoint_payload(mechanism_rows))

    assert report["status"] == "ok"
    assert report["mechanism_analysis"] == {
        "status": "not_available",
        "reason": "mechanism_rows must be a list",
        "input_row_count": 0,
        "accepted_row_count": 0,
        "missing_row_count": 0,
        "invalid_row_count": 1,
        "invalid_reasons": {"mechanism_rows_not_list": 1},
    }


def test_malformed_nested_mechanism_data_is_counted_not_raised() -> None:
    report = analyze_payload(
        endpoint_payload(
            [
                {
                    "arm": "EGAB_PRIOR",
                    "task_id": "T1",
                    "framework": "autoresearch",
                    "seed": 11,
                    "prior": {"routes": [None]},
                    "trace": {
                        "trace_status": "valid",
                        "initial_route_id": "R1",
                    },
                }
            ]
        )
    )

    assert report["status"] == "ok"
    mechanism = report["mechanism_analysis"]
    assert mechanism["status"] == "not_available"
    assert mechanism["invalid_row_count"] == 1
    assert mechanism["invalid_reasons"] == {"invalid_prior_routes": 1}


def test_malformed_route_outcomes_are_excluded_from_calibration() -> None:
    prior = {
        "routes": [
            {"route_id": "R1", "prior_probability": 0.75},
            {"route_id": "R2", "prior_probability": 0.25},
        ]
    }
    report = analyze_payload(
        endpoint_payload(
            [
                {
                    "arm": "EGAB_PRIOR",
                    "task_id": "T1",
                    "framework": "autoresearch",
                    "seed": 11,
                    "prior": prior,
                    "trace": {
                        "trace_status": "valid",
                        "initial_route_id": "R1",
                    },
                    "route_outcomes": {"R1": "improved", "R2": 0},
                }
            ]
        )
    )

    assert report["status"] == "ok"
    calibration = report["mechanism_analysis"]["by_arm"]["EGAB_PRIOR"][
        "route_level_prior_calibration"
    ]
    assert calibration == {
        "status": "not_available",
        "reason": "no valid route outcomes",
        "outcome_count": 0,
        "invalid_outcome_row_count": 1,
    }


def test_partial_route_outcomes_cannot_selectively_enter_calibration() -> None:
    prior = {
        "routes": [
            {"route_id": "R1", "prior_probability": 0.75},
            {"route_id": "R2", "prior_probability": 0.25},
        ]
    }
    report = analyze_payload(
        endpoint_payload(
            [
                {
                    "arm": "EGAB_PRIOR",
                    "task_id": "T1",
                    "framework": "autoresearch",
                    "seed": 11,
                    "prior": prior,
                    "trace": {"trace_status": "valid", "initial_route_id": "R1"},
                    "route_outcomes": {"R1": True},
                }
            ]
        )
    )

    calibration = report["mechanism_analysis"]["by_arm"]["EGAB_PRIOR"][
        "route_level_prior_calibration"
    ]
    assert calibration["status"] == "not_available"
    assert calibration["reason"] == "no complete route outcome rows"
    assert calibration["invalid_outcome_row_count"] == 1


def test_mechanism_analysis_is_not_available_without_usable_observations() -> None:
    prior = {
        "routes": [
            {"route_id": "R1", "prior_probability": 0.75},
            {"route_id": "R2", "prior_probability": 0.25},
        ]
    }
    report = analyze_payload(
        endpoint_payload(
            [
                {
                    "arm": "EGAB_PRIOR",
                    "task_id": "T1",
                    "framework": "autoresearch",
                    "seed": 11,
                    "prior": prior,
                    "trace": {"trace_status": "missing"},
                }
            ]
        )
    )

    assert report["status"] == "ok"
    mechanism = report["mechanism_analysis"]
    assert mechanism["status"] == "not_available"
    assert mechanism["reason"] == "no usable mechanism observations"
    assert mechanism["accepted_row_count"] == 1
    assert mechanism["by_arm"]["EGAB_PRIOR"]["missing_trace_count"] == 1
