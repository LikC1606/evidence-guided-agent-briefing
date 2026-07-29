from __future__ import annotations

from scripts.fixed_prior_admission import (
    build_fixed_prior_admission,
    validate_fixed_prior_admission,
)
from scripts.fixed_prior_decision import build_factor_decision_bridge
from scripts.fixed_task_prior import build_task_start_prior
from test_fixed_prior_decision import _rows, _valid_latent


def _inputs() -> dict[str, object]:
    latent = _valid_latent([0.7, 0.35])
    bridge = build_factor_decision_bridge(latent, _rows()[:2])
    prior = build_task_start_prior(
        latent, probability_mode="literature", decision_bridge=bridge
    )
    task = {"task_id": "fixture-task", "primary_metrics": ["score"]}
    native = {
        "task_id": "fixture-task",
        "hypothesis_id": "native-r1",
        "statement": "Test the visible baseline structure.",
    }
    robustness = {
        "contract_version": "egab.prior_source_robustness.v1",
        "task_id": "fixture-task",
        "robust_factor_ids": ["Z001", "Z002"],
        "fragile_factor_ids": [],
    }
    assessments = [
        {
            "factor_id": factor_id,
            "task_contract_overlap": "absent",
            "native_hypothesis_overlap": "absent",
            "decision_separation": "separating",
            "rationale": "The source-grounded mechanism changes the useful structural requirement.",
        }
        for factor_id in ("Z001", "Z002")
    ]
    return {
        "prior": prior,
        "decision_bridge": bridge,
        "task_contract": task,
        "native_hypothesis": native,
        "source_robustness": robustness,
        "assessments": assessments,
    }


def test_admits_only_robust_non_neutral_novel_separating_factor() -> None:
    inputs = _inputs()

    audit = build_fixed_prior_admission(
        **inputs,
        auditor_model="gpt-5.6-sol",
        auditor_reasoning_effort="xhigh",
    )

    assert audit["status"] == "admitted"
    assert audit["minimum_eligible_factor_count"] == 1
    assert audit["eligible_factor_ids"] == ["Z001", "Z002"]
    assert audit["treatment_outcomes_seen"] is False
    assert audit["prior_modified_after_native"] is False
    assert validate_fixed_prior_admission(
        audit,
        prior=inputs["prior"],
        decision_bridge=inputs["decision_bridge"],
        task_contract=inputs["task_contract"],
        native_hypothesis=inputs["native_hypothesis"],
        source_robustness=inputs["source_robustness"],
    ) == []


def test_rejects_route_collision_even_with_headroom_and_robust_evidence() -> None:
    inputs = _inputs()
    for row in inputs["assessments"]:
        row["native_hypothesis_overlap"] = "present"
        row["rationale"] = "Native already instantiates the same mechanism."

    audit = build_fixed_prior_admission(
        **inputs,
        auditor_model="gpt-5.6-sol",
        auditor_reasoning_effort="xhigh",
    )

    assert audit["status"] == "rejected"
    assert audit["eligible_factor_ids"] == []
    assert audit["reason_codes"] == [
        "no_conditionally_novel_decision_separating_factor"
    ]


def test_admits_when_only_one_factor_is_eligible() -> None:
    inputs = _inputs()
    inputs["assessments"][1]["native_hypothesis_overlap"] = "present"
    inputs["assessments"][1]["rationale"] = (
        "Native already instantiates the second mechanism."
    )

    audit = build_fixed_prior_admission(
        **inputs,
        auditor_model="gpt-5.6-sol",
        auditor_reasoning_effort="xhigh",
    )

    assert audit["status"] == "admitted"
    assert audit["eligible_factor_ids"] == ["Z001"]
    assert audit["reason_codes"] == []


def test_admits_opposing_native_state_as_corrective_information() -> None:
    inputs = _inputs()
    inputs["assessments"][0]["native_hypothesis_overlap"] = "opposing"
    inputs["assessments"][0]["rationale"] = (
        "Native commits to the false-state mechanism while literature favors the true state."
    )
    inputs["assessments"][1]["native_hypothesis_overlap"] = "present"

    audit = build_fixed_prior_admission(
        **inputs,
        auditor_model="gpt-5.6-sol",
        auditor_reasoning_effort="xhigh",
    )

    assert audit["status"] == "admitted"
    assert audit["eligible_factor_ids"] == ["Z001"]


def test_rejects_same_action_factor_despite_probability_shift() -> None:
    inputs = _inputs()
    for row in inputs["assessments"]:
        row["decision_separation"] = "same_action"
        row["rationale"] = "Both states favor the same broad nonlinear action."

    audit = build_fixed_prior_admission(
        **inputs,
        auditor_model="gpt-5.6-sol",
        auditor_reasoning_effort="xhigh",
    )

    assert audit["status"] == "rejected"
