from __future__ import annotations

from scripts.build_structural_pmlb_reference import (
    augment_reference_cases,
    higher_order_state,
)
from scripts.reference_class_predictive_prior import REFERENCE_CASES_CONTRACT


def test_higher_order_state_uses_the_frozen_material_gain_threshold() -> None:
    assert higher_order_state(pairwise_auc=0.60, degree3_auc=0.61) == "true"
    assert higher_order_state(pairwise_auc=0.60, degree3_auc=0.609999) == "false"


def test_augment_reference_cases_adds_an_algorithm_independent_resolution_factor() -> None:
    base = {
        "contract_version": REFERENCE_CASES_CONTRACT,
        "task_id": "base-task",
        "evidence_snapshot_sha256": "a" * 64,
        "target_context": {"protocol": "n96"},
        "reference_class_rule": "Frozen base rule.",
        "factors": [
            {
                "factor_id": "P001",
                "factor_type": "mechanism",
                "question": "Old question",
                "state_true": "Old true state",
                "state_false": "Old false state",
                "observable_if_true": "Old true observation",
                "observable_if_false": "Old false observation",
                "scope_conditions": ["Frozen n96 protocol."],
                "cases": [
                    {
                        "case_id": "RC-001",
                        "state": "true",
                        "source_id": "S001",
                        "evidence_id": "E001",
                        "context_match": True,
                        "explicit_support": True,
                        "locator": {"artifact": "parsed.md"},
                    }
                ],
            }
        ],
    }
    diagnostics = [
        {
            "base_case_id": "RC-001",
            "source_id": "S001",
            "evidence_id": "E101",
            "state": "false",
            "locator": {
                "artifact": "parsed.md",
                "character_start": 10,
                "character_end": 20,
            },
        }
    ]

    result = augment_reference_cases(
        base,
        evidence_snapshot_sha256="b" * 64,
        diagnostics=diagnostics,
    )

    assert result["task_id"] == "pmlb-discrete-n96-structural-reference-v2"
    assert [factor["factor_id"] for factor in result["factors"]] == ["P001", "P002"]
    assert all(factor["factor_type"] == "property" for factor in result["factors"])
    assert result["factors"][1]["cases"] == [
        {
            "case_id": "HO-RC-001",
            "state": "false",
            "source_id": "S001",
            "evidence_id": "E101",
            "context_match": True,
            "explicit_support": True,
            "locator": {
                "artifact": "parsed.md",
                "character_start": 10,
                "character_end": 20,
            },
        }
    ]
