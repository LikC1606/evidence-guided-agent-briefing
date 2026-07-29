from __future__ import annotations

from scripts.generate_predictive_prior_v15_arms import V15_ARMS
from scripts.run_ucr_predictive_v15_main_campaign import (
    CONTRACT,
    FRAMEWORKS,
    PROTOCOL_ID,
    ROUNDS,
    _validate_predecessor_invalidation,
    build_cell_blueprint,
)


def test_v15_main_blueprint_pairs_all_arms_across_frameworks() -> None:
    tasks = [
        {
            "task_id": "anonymous-a",
            "native_headroom": 0.2,
            "evaluator_sha256": "a" * 64,
        },
        {
            "task_id": "anonymous-b",
            "native_headroom": 0.4,
            "evaluator_sha256": "b" * 64,
        },
    ]
    rows = build_cell_blueprint(tasks)
    assert len(rows) == len(tasks) * len(FRAMEWORKS) * len(V15_ARMS)
    assert [row["execution_order"] for row in rows] == list(
        range(1, len(rows) + 1)
    )
    assert all(row["rounds"] == ROUNDS for row in rows)
    assert all(row["phase"] == "development" for row in rows)
    assert all(row["replicate_id"] == 1 for row in rows)
    for task in tasks:
        for framework in FRAMEWORKS:
            paired = {
                row["arm"]
                for row in rows
                if row["task_id"] == task["task_id"]
                and row["framework"] == framework
            }
            assert paired == set(V15_ARMS)


def test_v15_main_blueprint_is_deterministic() -> None:
    tasks = [
        {
            "task_id": "anonymous-a",
            "native_headroom": 0.2,
            "evaluator_sha256": "a" * 64,
        }
    ]
    assert build_cell_blueprint(tasks) == build_cell_blueprint(tasks)


def _v4_invalidation() -> dict[str, object]:
    return {
        "contract_version": "egab.ucr_predictive_v15_campaign_invalidation.v1",
        "status": "invalid_infrastructure_not_in_efficacy_analysis",
        "reason_code": "native_prompt_requested_unavailable_evidence_store",
        "selection_or_metric_rule_changed": False,
        "task_arm_or_framework_selection_changed": False,
        "hidden_metrics_computed": False,
        "all_v4_outcomes_excluded": True,
        "automatic_cell_retry_used": False,
        "active_campaign_processes_confirmed_absent": True,
        "partial_model_call_count": 80,
        "partial_public_round_count": 37,
        "failed_command_read_only": True,
        "failed_command_exit_code": 1,
        "failed_command_returned_file_content": False,
        "failed_command_was_controller_prompted": True,
        "corrected_offline_tool_audit": {
            "status": "ok",
            "failed_read_only_path_misses": 1,
            "violations": [],
        },
        "model_call_accounting": {"total_started_calls": 80},
    }


def test_v15_main_v5_accepts_only_fully_excluded_v4_predecessor() -> None:
    assert CONTRACT == "egab.ucr_predictive_v15_main_campaign.v5"
    assert PROTOCOL_ID == "ucr-predictive-v15-main-v5-20260727"
    _validate_predecessor_invalidation(_v4_invalidation())

    invalid = _v4_invalidation()
    invalid["all_v4_outcomes_excluded"] = False
    try:
        _validate_predecessor_invalidation(invalid)
    except ValueError as error:
        assert "not admissible" in str(error)
    else:
        raise AssertionError("non-excluded V4 outcomes must be rejected")
