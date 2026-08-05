from __future__ import annotations

import pytest

from scripts.egab_lite_task_admission import build_egab_lite_task_admission


def _inputs() -> dict[str, dict[str, object]]:
    task_id = "fixture-task"
    return {
        "prior_finalization": {
            "task_id": task_id,
            "status": "admitted",
            "reference_cases_sha256": "a" * 64,
            "proposal_space": "open",
            "prior_timing": "task_start_frozen",
            "online_prior_update": False,
        },
        "source_independence_audit": {
            "task_id": task_id,
            "reference_cases_sha256": "a" * 64,
            "target_leakage_detected": False,
            "independent_source_family_count": 5,
            "evidence_scope": "external_task_relevant",
            "positive_efficacy_eligible": True,
        },
        "native_screen": {
            "task_id": task_id,
            "status": "passed",
            "native_headroom_valid": True,
            "round1_meaningful_progress": True,
            "saturated_by_round1": False,
            "round1_runtime_within_budget": True,
            "round1_owner_endpoint_valid": True,
            "round1_hidden_feedback_revealed_to_agent": False,
            "native_reaches_round2_saturation": True,
            "treatment_outcomes_seen": False,
        },
        "open_action_audit": {
            "task_id": task_id,
            "proposal_space": "open",
            "strict_open_action_shift": True,
            "owner_endpoint_used": False,
        },
    }


def test_admits_only_after_all_paper_validity_gates_pass() -> None:
    decision = build_egab_lite_task_admission(**_inputs())

    assert decision["contract_version"] == "egab.egab_lite_task_admission.v4"
    assert decision["status"] == "admitted"
    assert decision["reason_codes"] == []
    assert decision["positive_efficacy_campaign_permitted"] is True
    assert decision["candidate_set_defined"] is False
    assert decision["minimum_independent_source_families"] == 5
    assert all(decision["checks"].values())
    assert decision["selection_basis"] == "treatment_blind_pre_endpoint"
    assert decision["open_action_audit_used_for_selection"] is False
    assert decision["reference_cases_sha256"] == "a" * 64
    assert set(decision["input_artifact_sha256"]) == {
        "prior_finalization",
        "source_independence_audit",
        "native_screen",
        "open_action_audit",
    }
    assert all(
        len(value) == 64
        for value in decision["input_artifact_sha256"].values()
    )
    assert decision["mechanism_diagnostic"]["strict_open_action_shift"] is True
    assert "candidates" not in decision


def test_rejects_every_known_invalid_experiment_condition() -> None:
    inputs = _inputs()
    inputs["prior_finalization"].update(
        {
            "status": "rejected",
            "proposal_space": "bounded",
            "prior_timing": "online",
            "online_prior_update": True,
        }
    )
    inputs["source_independence_audit"].update(
        {
            "target_leakage_detected": True,
            "independent_source_family_count": 1,
            "evidence_scope": "benchmark_sibling_metadata",
            "positive_efficacy_eligible": False,
        }
    )
    inputs["native_screen"].update(
        {
            "status": "failed",
            "native_headroom_valid": False,
            "round1_meaningful_progress": False,
            "saturated_by_round1": True,
            "round1_runtime_within_budget": False,
            "round1_owner_endpoint_valid": False,
            "round1_hidden_feedback_revealed_to_agent": True,
            "treatment_outcomes_seen": True,
        }
    )
    inputs["open_action_audit"].update(
        {
            "proposal_space": "bounded",
            "strict_open_action_shift": False,
            "owner_endpoint_used": True,
        }
    )

    decision = build_egab_lite_task_admission(**inputs)

    assert decision["status"] == "rejected"
    assert decision["positive_efficacy_campaign_permitted"] is False
    assert decision["reason_codes"] == [
        "prior_finalization_not_admitted",
        "proposal_space_not_open",
        "prior_not_frozen_at_task_start",
        "online_prior_update_enabled",
        "target_leakage_detected",
        "insufficient_independent_source_families",
        "evidence_not_external_task_relevant",
        "source_evidence_not_positive_efficacy_eligible",
        "native_screen_not_passed",
        "native_headroom_not_demonstrated",
        "native_round1_progress_not_demonstrated",
        "native_saturated_by_round1",
        "native_round1_runtime_budget_exceeded",
        "round1_owner_endpoint_not_validated",
        "round1_hidden_feedback_revealed_to_agent",
        "treatment_outcomes_seen_before_admission",
    ]


def test_open_action_shift_is_diagnostic_not_a_task_selection_gate() -> None:
    inputs = _inputs()
    inputs["open_action_audit"].update(
        {
            "strict_open_action_shift": False,
            "owner_endpoint_used": False,
        }
    )

    decision = build_egab_lite_task_admission(**inputs)

    assert decision["status"] == "admitted"
    assert decision["reason_codes"] == []
    assert decision["mechanism_diagnostic"] == {
        "status": "observed",
        "strict_open_action_shift": False,
        "owner_endpoint_unused": True,
        "proposal_space_open": True,
        "used_for_task_selection": False,
    }


def test_admission_does_not_require_treatment_generated_action_audit() -> None:
    inputs = _inputs()
    inputs.pop("open_action_audit")

    decision = build_egab_lite_task_admission(**inputs)

    assert decision["status"] == "admitted"
    assert decision["mechanism_diagnostic"]["status"] == "not_measured"


def test_rejects_mixed_task_artifacts() -> None:
    inputs = _inputs()
    inputs["open_action_audit"]["task_id"] = "different-task"

    with pytest.raises(ValueError, match="same task_id"):
        build_egab_lite_task_admission(**inputs)


def test_rejects_source_audit_bound_to_different_reference_cases() -> None:
    inputs = _inputs()
    inputs["source_independence_audit"]["reference_cases_sha256"] = "b" * 64

    decision = build_egab_lite_task_admission(**inputs)

    assert decision["status"] == "rejected"
    assert decision["reason_codes"] == [
        "source_audit_reference_cases_mismatch"
    ]


def test_allows_native_round2_catch_up_for_startup_prior_question() -> None:
    inputs = _inputs()
    inputs["native_screen"]["native_reaches_round2_saturation"] = True

    decision = build_egab_lite_task_admission(**inputs)

    assert decision["status"] == "admitted"
    assert "native_not_saturated_by_turn_2" not in decision["checks"]


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        (
            "round1_meaningful_progress",
            False,
            "native_round1_progress_not_demonstrated",
        ),
        ("saturated_by_round1", True, "native_saturated_by_round1"),
        (
            "round1_runtime_within_budget",
            False,
            "native_round1_runtime_budget_exceeded",
        ),
        (
            "round1_owner_endpoint_valid",
            False,
            "round1_owner_endpoint_not_validated",
        ),
        (
            "round1_hidden_feedback_revealed_to_agent",
            True,
            "round1_hidden_feedback_revealed_to_agent",
        ),
    ],
)
def test_rejects_each_invalid_round1_startup_window_condition(
    field: str,
    value: bool,
    reason: str,
) -> None:
    inputs = _inputs()
    inputs["native_screen"][field] = value

    decision = build_egab_lite_task_admission(**inputs)

    assert decision["status"] == "rejected"
    assert decision["reason_codes"] == [reason]
