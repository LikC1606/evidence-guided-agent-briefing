from __future__ import annotations

import json

import pytest

from scripts.condition_task_prior import (
    INPUT_CONTRACT,
    SCOPED_INPUT_CONTRACT,
    condition_task_prior,
)
from scripts.task_belief_contracts import canonical_sha256
from test_task_conditioned_reference_class import _contexts, _reference


def test_condition_task_prior_binds_audited_outputs_before_agent_calls(tmp_path) -> None:
    task = tmp_path / "task"
    task.mkdir()
    reference = _reference(("true", "true", "true", "true", "false"))
    (task / "reference_class_cases.json").write_text(
        json.dumps(reference), encoding="utf-8"
    )
    (task / "predictive_prior.json").write_text("{}", encoding="utf-8")
    (task / "build_manifest.json").write_text(
        json.dumps(
            {
                "task_id": "fixture-task",
                "target_agent_calls_seen": False,
                "target_metrics_computed": False,
            }
        ),
        encoding="utf-8",
    )
    inputs = {
        "contract_version": INPUT_CONTRACT,
        "task_id": "fixture-task",
        "required_context_fields": [
            "input_modality",
            "measurement_protocol",
            "label_budget",
        ],
        "target_context": reference["target_context"],
        "case_contexts": _contexts(5),
        "target_context_public_only": True,
        "matching_rule_frozen_before_target_outcomes": True,
        "target_outcomes_seen": False,
        "treatment_outcomes_seen": False,
    }

    binding = condition_task_prior(task_root=task, conditioning_inputs=inputs)

    audit = json.loads((task / "task_conditioning_audit.json").read_text())
    prior = json.loads((task / "predictive_prior.json").read_text())
    build = json.loads((task / "build_manifest.json").read_text())
    assert binding["status"] == "admitted_before_target_agent_calls"
    assert binding["matched_case_count"] == 5
    assert prior["factors"][0]["probability_true"] == pytest.approx(5 / 7)
    assert binding["task_conditioning_audit_sha256"] == canonical_sha256(audit)
    assert build["task_conditioning"] == binding


def test_scoped_conditioning_persists_abstention_instead_of_binding_treatment(
    tmp_path,
) -> None:
    task = tmp_path / "task"
    task.mkdir()
    reference = _reference(("true", "true", "true", "true", "false"))
    reference["target_context"]["train_size_regime"] = "small"
    contexts = _contexts(5)
    for context in contexts.values():
        context["train_size_regime"] = "large"
    (task / "reference_class_cases.json").write_text(
        json.dumps(reference), encoding="utf-8"
    )
    (task / "predictive_prior.json").write_text("{}", encoding="utf-8")
    (task / "build_manifest.json").write_text(
        json.dumps(
            {
                "task_id": "fixture-task",
                "target_agent_calls_seen": False,
                "target_metrics_computed": False,
            }
        ),
        encoding="utf-8",
    )
    inputs = {
        "contract_version": SCOPED_INPUT_CONTRACT,
        "task_id": "fixture-task",
        "required_context_fields": [
            "input_modality",
            "measurement_protocol",
            "label_budget",
        ],
        "factor_scope_context_fields": {
            "P001": [
                "input_modality",
                "measurement_protocol",
                "label_budget",
                "train_size_regime",
            ]
        },
        "case_source_groups": {
            f"C{index:03d}": f"G{index:03d}" for index in range(1, 6)
        },
        "target_context": reference["target_context"],
        "case_contexts": contexts,
        "target_context_public_only": True,
        "matching_rule_frozen_before_target_outcomes": True,
        "target_outcomes_seen": False,
        "treatment_outcomes_seen": False,
    }

    binding = condition_task_prior(task_root=task, conditioning_inputs=inputs)

    prior = json.loads((task / "predictive_prior.json").read_text())
    audit = json.loads((task / "task_conditioning_audit.json").read_text())
    assert binding["status"] == "abstained_before_target_agent_calls"
    assert prior["prior_readiness"] == "abstain"
    assert audit["factor_admission"][0]["abstain_reasons"] == [
        "factor_scope_not_covered_by_c0:train_size_regime"
    ]
