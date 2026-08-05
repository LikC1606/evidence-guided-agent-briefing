from __future__ import annotations

import pytest

from scripts.analyze_egab_lite_experiment import (
    LITE_ANALYSIS_CONTRACT,
    LITE_TRAJECTORY_ANALYSIS_CONTRACT,
    analyze_egab_lite_results,
    analyze_egab_lite_trajectory_results,
)


def test_lite_analysis_is_block_aware_with_independent_arm_sensitivity() -> None:
    offsets = {
        "NATIVE": 0.0,
        "EVIDENCE_ONLY": 0.01,
        "UNIFORM_PRIOR": 0.02,
        "LITERATURE_PRIOR": 0.10,
    }
    rows = []
    for replicate in range(1, 9):
        block_effect = replicate * 0.01
        for arm, offset in offsets.items():
            rows.append(
                    {
                        "task_id": "fixture-task",
                        "framework": "deepscientist",
                        "replicate_id": f"r{replicate:02d}",
                        "arm": arm,
                        "score": 0.5 + block_effect + offset,
                        "model_invocations": 2,
                        "metric_blind_repair_attempted": False,
                    }
            )

    report = analyze_egab_lite_results(
        rows,
        metric_field="score",
        metric_direction="increase",
        bootstrap_samples=500,
        bootstrap_seed=20260731,
    )

    assert report["contract_version"] == LITE_ANALYSIS_CONTRACT
    assert report["design"] == {
        "randomization_unit": "arm_order_within_replicate_block",
        "model_calls": "independent",
        "paired_model_seeds": False,
        "common_random_numbers": False,
    }
    literature = report["block_adjusted_contrasts"]["LITERATURE_PRIOR"]
    assert literature["estimator"] == "randomized_complete_block_fixed_effects"
    assert literature["coefficient_positive_favors_arm"] == pytest.approx(0.10)
    assert literature["bootstrap_95_interval"] == pytest.approx([0.10, 0.10])
    assert literature["task_generalization"]["bootstrap_status"] == (
        "not_estimated_requires_3_tasks"
    )
    assert report["task_generalization_status"] == (
        "task_generalization_not_estimated_requires_3_tasks"
    )
    sensitivity = report["independent_arm_sensitivity"]["LITERATURE_PRIOR"]
    assert sensitivity["difference_positive_favors_arm"] == pytest.approx(0.10)
    assert report["component_contrasts"]["RAW_EVIDENCE"][
        "coefficient_positive_favors_treatment"
    ] == pytest.approx(0.01)
    assert report["component_contrasts"]["COMPILED_PRIOR"][
        "coefficient_positive_favors_treatment"
    ] == pytest.approx(0.09)
    assert report["component_contrasts"]["PROPERTY_SEMANTICS"][
        "coefficient_positive_favors_treatment"
    ] == pytest.approx(0.01)
    assert report["component_contrasts"]["CALIBRATED_PROBABILITY"][
        "coefficient_positive_favors_treatment"
    ] == pytest.approx(0.08)
    assert report["component_contrasts"]["FULL_SYSTEM"][
        "coefficient_positive_favors_treatment"
    ] == pytest.approx(0.10)
    assert report["execution_budget_audit"] == {
        "available": True,
        "status": "passed_equal_realized_calls_without_repair",
        "realized_model_invocation_counts": [2],
        "metric_blind_repair_count": 0,
        "cell_count": 32,
    }
    assert "predictive_draw_strata" not in report
    assert "paired_differences" not in report


def test_lite_analysis_accepts_the_three_arm_main_profile() -> None:
    rows = []
    for replicate in range(1, 3):
        for arm, score in {
            "NATIVE": 0.50,
            "EVIDENCE_ONLY": 0.55,
            "LITERATURE_PRIOR": 0.65,
        }.items():
            rows.append(
                {
                    "task_id": "fixture-task",
                    "framework": "deepscientist",
                    "replicate_id": f"r{replicate:02d}",
                    "arm": arm,
                    "score": score,
                    "model_invocations": 2,
                    "metric_blind_repair_attempted": False,
                }
            )

    report = analyze_egab_lite_results(
        rows,
        metric_field="score",
        metric_direction="increase",
        bootstrap_samples=100,
    )

    assert report["arms"] == ["NATIVE", "EVIDENCE_ONLY", "LITERATURE_PRIOR"]
    assert report["component_contrasts"]["COMPILED_PRIOR"][
        "coefficient_positive_favors_treatment"
    ] == pytest.approx(0.10)
    assert "CALIBRATED_PROBABILITY" not in report["component_contrasts"]


def test_lite_analysis_marks_one_block_as_descriptive_only() -> None:
    rows = [
        {
            "task_id": "fixture-task",
            "framework": "deepscientist",
            "replicate_id": "r01",
            "arm": arm,
            "score": score,
            "model_invocations": 2,
            "metric_blind_repair_attempted": False,
        }
        for arm, score in {
            "NATIVE": 0.50,
            "EVIDENCE_ONLY": 0.51,
            "UNIFORM_PRIOR": 0.52,
            "LITERATURE_PRIOR": 0.60,
        }.items()
    ]

    report = analyze_egab_lite_results(
        rows,
        metric_field="score",
        metric_direction="increase",
        bootstrap_samples=500,
        bootstrap_seed=20260731,
    )

    assert report["inference_status"] == "descriptive_only_insufficient_replication"
    assert report["execution_budget_audit"]["status"] == (
        "passed_equal_realized_calls_without_repair"
    )
    for arm in ("EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR"):
        block = report["block_adjusted_contrasts"][arm]
        assert block["bootstrap_status"] == "not_estimated_requires_2_blocks"
        assert block["bootstrap_95_interval"] is None
        sensitivity = report["independent_arm_sensitivity"][arm]
        assert sensitivity["bootstrap_status"] == "not_estimated_requires_2_per_arm"
        assert sensitivity["bootstrap_95_interval"] is None
    assert report["component_contrasts"]["CALIBRATED_PROBABILITY"][
        "bootstrap_95_interval"
    ] is None


def test_lite_analysis_equal_weights_tasks_for_cross_task_inference() -> None:
    rows = []
    task_specs = {
        "task-a": (1, 0.30),
        "task-b": (10, 0.00),
        "task-c": (1, 0.00),
    }
    for task_id, (replicates, literature_effect) in task_specs.items():
        for replicate in range(1, replicates + 1):
            for arm in ("NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR"):
                rows.append(
                    {
                        "task_id": task_id,
                        "framework": "deepscientist",
                        "replicate_id": f"r{replicate:02d}",
                        "arm": arm,
                        "score": 0.5 + (
                            literature_effect if arm == "LITERATURE_PRIOR" else 0.0
                        ),
                        "model_invocations": 2,
                        "metric_blind_repair_attempted": False,
                    }
                )

    report = analyze_egab_lite_results(
        rows,
        metric_field="score",
        metric_direction="increase",
        bootstrap_samples=500,
    )

    literature = report["block_adjusted_contrasts"]["LITERATURE_PRIOR"]
    assert literature["coefficient_positive_favors_arm"] == pytest.approx(0.025)
    task_level = literature["task_generalization"]
    assert task_level["coefficient_positive_favors_treatment"] == pytest.approx(0.10)
    assert task_level["task_count"] == 3
    assert task_level["bootstrap_status"] == "estimated"
    assert report["task_generalization_status"] == (
        "task_bootstrap_intervals_available"
    )


def test_lite_analysis_rejects_unequal_or_repair_augmented_budgets() -> None:
    rows = []
    for arm in ("NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR"):
        rows.append(
            {
                "task_id": "fixture-task",
                "framework": "deepscientist",
                "replicate_id": "r01",
                "arm": arm,
                "score": 0.5,
                "model_invocations": 3 if arm == "LITERATURE_PRIOR" else 2,
                "metric_blind_repair_attempted": arm == "LITERATURE_PRIOR",
            }
        )

    with pytest.raises(ValueError, match="equal realized model calls"):
        analyze_egab_lite_results(
            rows,
            metric_field="score",
            metric_direction="increase",
            bootstrap_samples=100,
        )


def test_lite_analysis_allows_budget_variation_only_as_diagnostic() -> None:
    rows = [
        {
            "task_id": "fixture-task",
            "framework": "deepscientist",
            "replicate_id": "r01",
            "arm": arm,
            "score": 0.5,
        }
        for arm in ("NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR")
    ]

    report = analyze_egab_lite_results(
        rows,
        metric_field="score",
        metric_direction="increase",
        bootstrap_samples=100,
        require_fixed_execution_budget=False,
    )

    assert report["execution_budget_audit"] == {"available": False}


def test_lite_analysis_rejects_uncounted_rows_as_confirmatory() -> None:
    rows = [
        {
            "task_id": "fixture-task",
            "framework": "deepscientist",
            "replicate_id": "r01",
            "arm": arm,
            "score": 0.5,
            "model_invocations": 2,
            "metric_blind_repair_attempted": False,
            "counted": False,
            "phase": "development",
        }
        for arm in ("NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR")
    ]

    with pytest.raises(ValueError, match="counted confirmatory rows"):
        analyze_egab_lite_results(
            rows,
            metric_field="score",
            metric_direction="increase",
            bootstrap_samples=100,
        )


def test_lite_trajectory_analysis_derives_preregistered_multiround_outcomes() -> None:
    offsets = {
        "NATIVE": (0.0, 0.02),
        "EVIDENCE_ONLY": (0.01, 0.03),
        "UNIFORM_PRIOR": (0.02, 0.04),
        "LITERATURE_PRIOR": (0.10, 0.12),
    }
    rows = []
    for replicate in range(1, 3):
        for arm, round_offsets in offsets.items():
            for round_index, offset in enumerate(round_offsets, start=1):
                rows.append(
                    {
                        "task_id": "fixture-task",
                        "framework": "deepscientist",
                        "replicate_id": f"r{replicate:02d}",
                        "arm": arm,
                        "round": round_index,
                        "score": 0.5 + replicate * 0.01 + offset,
                        "model_invocations": 2,
                        "metric_blind_repair_attempted": False,
                    }
                )

    report = analyze_egab_lite_trajectory_results(
        rows,
        metric_field="score",
        metric_direction="increase",
        bootstrap_samples=100,
    )

    assert report["contract_version"] == LITE_TRAJECTORY_ANALYSIS_CONTRACT
    assert report["round_count"] == 2
    assert report["cell_count"] == 8
    assert report["primary_outcomes"] == [
        "round1_quality",
        "best_so_far_area",
    ]
    assert report["outcome_analyses"]["round1_quality"]["component_contrasts"][
        "CALIBRATED_PROBABILITY"
    ]["coefficient_positive_favors_treatment"] == pytest.approx(0.08)
    assert report["outcome_analyses"]["best_so_far_area"][
        "component_contrasts"
    ]["CALIBRATED_PROBABILITY"][
        "coefficient_positive_favors_treatment"
    ] == pytest.approx(0.08)
    assert report["outcome_analyses"]["final_endpoint"][
        "execution_budget_audit"
    ]["realized_model_invocation_counts"] == [4]


def test_lite_trajectory_analysis_rejects_incomplete_rounds() -> None:
    rows = []
    for arm in ("NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR"):
        rows.append(
            {
                "task_id": "fixture-task",
                "framework": "deepscientist",
                "replicate_id": "r01",
                "arm": arm,
                "round": 2,
                "score": 0.5,
                "model_invocations": 2,
                "metric_blind_repair_attempted": False,
            }
        )

    with pytest.raises(ValueError, match="contiguous from one"):
        analyze_egab_lite_trajectory_results(
            rows,
            metric_field="score",
            metric_direction="increase",
            bootstrap_samples=100,
        )
