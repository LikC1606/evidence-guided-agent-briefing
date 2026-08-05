from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from scripts.build_egab_lite_reference_cohort import (
    CURATION_CONTRACT,
    build_egab_lite_reference_cohort,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import EVIDENCE_CONTRACT


def _evidence() -> dict[str, object]:
    return {
        "contract_version": EVIDENCE_CONTRACT,
        "sources": [{"source_id": f"S{index:03d}"} for index in range(1, 7)],
        "evidence": [
            {
                "evidence_id": f"E{index:03d}",
                "source_id": f"S{index:03d}",
                "evidence_kind": "fact",
                "claim": f"Source {index} reports the scoped property.",
                "quote": f"Scoped observation {index}.",
                "locator": {"artifact": "parsed.md", "page": index},
                "task_relation": "Same public task regime.",
                "route_implication": "The property can affect scientific decisions.",
                "limitations": [],
                "confidence": "high",
                "review_status": "accepted",
            }
            for index in range(1, 7)
        ],
    }


def _curation(evidence: dict[str, object]) -> dict[str, object]:
    return {
        "contract_version": CURATION_CONTRACT,
        "task_id": "fixture-task",
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "property": {
            "factor_id": "P001",
            "factor_type": "property",
            "question": "Does the scoped structure carry predictive signal?",
            "state_true": "The scoped structure carries predictive signal.",
            "state_false": "The scoped structure does not carry predictive signal.",
            "observable_if_true": "A structure-sensitive diagnostic improves.",
            "observable_if_false": "A structure-sensitive diagnostic does not improve.",
            "scope_conditions": ["Fixed public measurement protocol."],
        },
        "target_context": {
            "modality": "ordered",
            "measurement_protocol": "fixed",
        },
        "required_context_fields": ["modality", "measurement_protocol"],
        "scope_context_fields": ["modality", "measurement_protocol"],
        "reference_class_rule": "Exact match on frozen public context fields.",
        "target_source_ids": ["TARGET"],
        "target_context_public_only": True,
        "matching_rule_frozen_before_target_outcomes": True,
        "target_outcomes_seen": False,
        "treatment_outcomes_seen": False,
        "source_decisions": [
            {
                "source_id": f"S{index:03d}",
                "disposition": "include",
                "reason": "Direct scoped report." if index <= 5 else "Scope matches but the property outcome is not explicit.",
                "evidence_id": f"E{index:03d}",
                "state": "true" if index <= 5 else "unknown",
                "case_id": f"C{index:03d}",
                "source_cluster_id": f"CL{index:03d}",
                "source_family_id": f"F{index:03d}",
                "external_task_relevant": True,
                "case_context": {
                    "modality": "ordered",
                    "measurement_protocol": "fixed",
                },
                "explicit_support": index <= 5,
            }
            for index in range(1, 7)
        ],
    }


def _task_contract() -> dict[str, object]:
    return {"task_id": "fixture-task"}


def _load(path: Path) -> dict[str, object]:
    return json.loads(path.read_text(encoding="utf-8"))


def test_bridge_compiles_exhaustive_reviewed_sources_into_beta_prior(
    tmp_path: Path,
) -> None:
    evidence = _evidence()
    decision = build_egab_lite_reference_cohort(
        evidence=evidence,
        task_contract=_task_contract(),
        curation=_curation(evidence),
        output_root=tmp_path / "cohort",
    )

    assert decision["status"] == "admitted"
    assert decision["source_decision_count"] == 6
    assert decision["included_case_count"] == 6
    assert decision["counted_source_family_count"] == 5
    assert decision["unknown_case_count"] == 1
    assert decision["unknown_counted_as_false"] is False
    prior = _load(tmp_path / "cohort" / "predictive_prior.json")
    assert prior["factors"][0]["matched_true_count"] == 5
    assert prior["factors"][0]["matched_false_count"] == 0
    assert prior["factors"][0]["probability_true"] == pytest.approx(6 / 7)


def test_bridge_rejects_curation_that_omits_a_retrieved_source(tmp_path: Path) -> None:
    evidence = _evidence()
    curation = _curation(evidence)
    curation["source_decisions"] = curation["source_decisions"][:-1]

    with pytest.raises(ValueError, match="include or exclude every frozen source"):
        build_egab_lite_reference_cohort(
            evidence=evidence,
            task_contract=_task_contract(),
            curation=curation,
            output_root=tmp_path / "cohort",
        )


def test_bridge_rejects_unknown_as_explicit_negative_or_positive_support(
    tmp_path: Path,
) -> None:
    evidence = _evidence()
    curation = copy.deepcopy(_curation(evidence))
    curation["source_decisions"][-1]["explicit_support"] = True

    with pytest.raises(ValueError, match="unknown must not count"):
        build_egab_lite_reference_cohort(
            evidence=evidence,
            task_contract=_task_contract(),
            curation=curation,
            output_root=tmp_path / "cohort",
        )


def test_bridge_rejects_curation_for_a_different_package_task(
    tmp_path: Path,
) -> None:
    evidence = _evidence()

    with pytest.raises(ValueError, match="does not match the package task"):
        build_egab_lite_reference_cohort(
            evidence=evidence,
            task_contract={"task_id": "different-task"},
            curation=_curation(evidence),
            output_root=tmp_path / "cohort",
        )
