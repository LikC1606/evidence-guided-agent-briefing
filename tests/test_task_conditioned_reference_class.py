from __future__ import annotations

import pytest

from scripts.reference_class_predictive_prior import REFERENCE_CASES_CONTRACT
from scripts.task_conditioned_reference_class import (
    _loo_brier,
    compile_task_conditioned_prior,
    validate_task_conditioning_audit,
)


def _reference(states: tuple[str, ...]) -> dict[str, object]:
    return {
        "contract_version": REFERENCE_CASES_CONTRACT,
        "task_id": "fixture-task",
        "evidence_snapshot_sha256": "a" * 64,
        "target_context": {
            "input_modality": "ordered_sequence",
            "measurement_protocol": "boundary_aligned",
            "label_budget": "small",
        },
        "reference_class_rule": "Exact match on the frozen public C0 fields.",
        "factors": [
            {
                "factor_id": "P001",
                "factor_type": "mechanism",
                "question": "Is level-relative ordered shape predictive?",
                "state_true": "Ordered shape is predictive.",
                "state_false": "Ordered shape is not predictive.",
                "observable_if_true": "The ordered diagnostic gains at least 0.03 AUC.",
                "observable_if_false": "The ordered diagnostic gains less than 0.03 AUC.",
                "scope_conditions": ["Binary fixed-length sequence classification."],
                "cases": [
                    {
                        "case_id": f"C{index:03d}",
                        "state": state,
                        "source_id": f"S{index:03d}",
                        "evidence_id": f"E{index:03d}",
                        "context_match": True,
                        "explicit_support": True,
                        "locator": {"page": index},
                    }
                    for index, state in enumerate(states, start=1)
                ],
            }
        ],
    }


def _contexts(count: int) -> dict[str, dict[str, object]]:
    return {
        f"C{index:03d}": {
            "input_modality": "ordered_sequence",
            "measurement_protocol": "boundary_aligned",
            "label_budget": "small",
        }
        for index in range(1, count + 1)
    }


def _compile(
    reference: dict[str, object], contexts: dict[str, dict[str, object]]
) -> tuple[dict[str, object], dict[str, object], dict[str, object]]:
    return compile_task_conditioned_prior(
        reference,
        case_contexts=contexts,
        required_context_fields=[
            "input_modality",
            "measurement_protocol",
            "label_budget",
        ],
        target_context_public_only=True,
        matching_rule_frozen_before_target_outcomes=True,
        target_outcomes_seen=False,
        treatment_outcomes_seen=False,
    )


def test_exact_c0_matching_varies_by_case_and_admits_calibrated_factor() -> None:
    reference = _reference(("true", "true", "true", "true", "true", "false", "false"))
    contexts = _contexts(7)
    contexts["C007"]["measurement_protocol"] = "unaligned"

    matched, prior, audit = _compile(reference, contexts)

    assert sum(case["context_match"] for case in matched["factors"][0]["cases"]) == 6
    assert prior["prior_readiness"] == "ready"
    assert prior["factors"][0]["probability_true"] == pytest.approx(0.75)
    assert audit["status"] == "admitted"
    assert audit["matched_case_count"] == 6
    assert audit["factor_admission"][0]["calibration_beats_uniform"] is True
    assert validate_task_conditioning_audit(audit) == []


def test_reference_only_calibration_gate_abstains_without_rewriting_v1_compiler() -> None:
    reference = _reference(("true",) * 7 + ("false",) * 3)

    _, prior, audit = _compile(reference, _contexts(10))

    factor = prior["factors"][0]
    assert factor["probability_true"] == pytest.approx(2 / 3)
    assert factor["leave_one_source_out"]["direction_stable"] is True
    assert factor["informative"] is False
    assert prior["prior_readiness"] == "abstain"
    assert audit["factor_admission"][0]["leave_one_source_out_brier"] > 0.25
    assert "reference_only_loo_brier_does_not_beat_uniform" in factor[
        "abstain_reasons"
    ]


def test_task_conditioning_rejects_post_outcome_matching() -> None:
    reference = _reference(("true", "true", "true", "true", "false"))

    with pytest.raises(ValueError, match="precede all target outcomes"):
        compile_task_conditioned_prior(
            reference,
            case_contexts=_contexts(5),
            required_context_fields=["input_modality"],
            target_context_public_only=True,
            matching_rule_frozen_before_target_outcomes=True,
            target_outcomes_seen=True,
            treatment_outcomes_seen=False,
        )


def test_factor_scope_fields_force_abstention_when_c0_omits_effect_modifier() -> None:
    reference = _reference(("true", "true", "true", "true", "false"))
    reference["target_context"]["train_size_regime"] = "small"
    contexts = _contexts(5)
    for context in contexts.values():
        context["train_size_regime"] = "large"

    _, prior, audit = compile_task_conditioned_prior(
        reference,
        case_contexts=contexts,
        required_context_fields=[
            "input_modality",
            "measurement_protocol",
            "label_budget",
        ],
        factor_scope_context_fields={
            "P001": [
                "input_modality",
                "measurement_protocol",
                "label_budget",
                "train_size_regime",
            ]
        },
        target_context_public_only=True,
        matching_rule_frozen_before_target_outcomes=True,
        target_outcomes_seen=False,
        treatment_outcomes_seen=False,
    )

    assert prior["prior_readiness"] == "abstain"
    assert audit["status"] == "abstain"
    assert audit["factor_admission"][0]["abstain_reasons"] == [
        "factor_scope_not_covered_by_c0:train_size_regime"
    ]


def test_source_group_loo_does_not_count_related_cases_as_independent() -> None:
    reference = _reference(("true", "true", "true", "true", "false"))
    source_groups = {
        f"C{index:03d}": "G-RELATED" if index <= 4 else "G-INDEPENDENT"
        for index in range(1, 6)
    }

    _, prior, audit = compile_task_conditioned_prior(
        reference,
        case_contexts=_contexts(5),
        required_context_fields=[
            "input_modality",
            "measurement_protocol",
            "label_budget",
        ],
        case_source_groups=source_groups,
        target_context_public_only=True,
        matching_rule_frozen_before_target_outcomes=True,
        target_outcomes_seen=False,
        treatment_outcomes_seen=False,
    )

    assert prior["prior_readiness"] == "abstain"
    assert audit["factor_admission"][0]["leave_one_source_out_brier"] > 0.25
    assert "reference_only_loo_brier_does_not_beat_uniform" in audit[
        "factor_admission"
    ][0]["abstain_reasons"]


def test_default_loo_uses_declared_source_clusters() -> None:
    reference = _reference(("true", "true", "true", "true", "false"))
    for index, case in enumerate(reference["factors"][0]["cases"], start=1):
        case["source_cluster_id"] = (
            "G-RELATED" if index <= 4 else "G-INDEPENDENT"
        )

    _, prior, audit = _compile(reference, _contexts(5))

    assert prior["prior_readiness"] == "abstain"
    assert audit["factor_admission"][0]["leave_one_source_out_brier"] > 0.25
    assert "reference_only_loo_brier_does_not_beat_uniform" in audit[
        "factor_admission"
    ][0]["abstain_reasons"]


def test_source_group_loo_is_invariant_to_duplicate_cases_in_one_group() -> None:
    base = _reference(("true", "true", "false"))["factors"][0]["cases"]
    groups = {"C001": "G1", "C002": "G2", "C003": "G3"}
    expected = _loo_brier(base, groups)
    duplicated = [dict(case) for case in base]
    for index in range(4, 8):
        duplicate = dict(base[0])
        duplicate.update(
            {
                "case_id": f"C{index:03d}",
                "source_id": f"S{index:03d}",
                "evidence_id": f"E{index:03d}",
            }
        )
        duplicated.append(duplicate)
        groups[str(duplicate["case_id"])] = "G1"

    assert _loo_brier(duplicated, groups) == pytest.approx(expected)


def test_source_group_loo_rejects_conflicting_group_states() -> None:
    cases = _reference(("true", "false"))["factors"][0]["cases"]

    with pytest.raises(ValueError, match="conflicting reference states"):
        _loo_brier(cases, {"C001": "G1", "C002": "G1"})
