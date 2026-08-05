from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.egab_lite import generate_egab_lite_arms
from scripts.literature_calibrated_prior import (
    EMPIRICAL_CALIBRATION_SCOPE_CONTRACT,
    LITERATURE_GROUNDING_CONTRACT,
    build_prior_admission,
    validate_empirical_calibration_scope,
    validate_literature_grounding,
    validate_literature_passage_files,
)
from scripts.local_evidence_store import build_local_evidence_store
from scripts.reference_class_predictive_prior import (
    compile_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


def _literature_package(root: Path) -> tuple[dict[str, object], dict[str, object]]:
    root.mkdir(parents=True)
    parsed_text = (
        "Small translation and smooth deformation can be nuisance variation while "
        "multiscale shape remains discriminative."
    )
    source_root = root / "sources" / "L001"
    source_root.mkdir(parents=True)
    parsed = source_root / "parsed.md"
    parsed.write_text(parsed_text + "\n", encoding="utf-8")
    source = {
        "source_id": "L001",
        "status": "retained",
        "title": "Mechanism paper",
        "url": "https://example.org/mechanism",
        "parsed_artifact": "parsed.md",
        "sha256": hashlib.sha256(parsed.read_bytes()).hexdigest(),
        "acquisition_kind": "open_pdf_exact_passage",
    }
    atomic_write_json(source_root / "source.json", source)
    locator = {
        "artifact": "parsed.md",
        "character_start": 0,
        "character_end": len(parsed_text),
    }
    evidence = {
        "contract_version": "egab.task_prior_evidence.v1",
        "sources": [source],
        "evidence": [
            {
                "evidence_id": "LE001",
                "source_id": "L001",
                "evidence_kind": "fact",
                "claim": "Stable multiscale shape can preserve signal under nuisance deformation.",
                "quote": parsed_text,
                "locator": locator,
                "task_relation": "Defines a target-disjoint scientific mechanism.",
                "route_implication": "Test the property without prescribing an algorithm.",
                "limitations": ["The paper does not evaluate the target task."],
                "confidence": "high",
                "review_status": "accepted",
            }
        ],
    }
    atomic_write_json(root / "evidence.json", evidence)
    atomic_write_json(root / "evidence_store.json", build_local_evidence_store(root, evidence))
    grounding = {
        "contract_version": LITERATURE_GROUNDING_CONTRACT,
        "task_id": "target-task",
        "property_id": "P_STABLE_SHAPE",
        "calibration_factor_id": "P001",
        "property": "Is class signal stable under small sequence deformations?",
        "state_true": "Small deformations are mostly nuisance while shape remains stable.",
        "state_false": "Exact local alignment carries essential class information.",
        "observable_if_true": "A matched deformation-stable diagnostic gains at least 0.02.",
        "observable_if_false": "The matched diagnostic gains less than 0.02.",
        "scope_conditions": ["Equal-length ordered sequence classification."],
        "literature_direction": "true",
        "direction_rationale": "The cited mechanism predicts useful deformation stability.",
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "source_refs": [
            {
                "source_id": "L001",
                "evidence_id": "LE001",
                "locator": locator,
                "stance": "supports_true",
            }
        ],
    }
    return evidence, grounding


def _empirical_reference(states: tuple[str, ...]) -> dict[str, object]:
    return {
        "contract_version": "egab.reference_class_cases.v1",
        "task_id": "controller-private-ucr-reference-class",
        "evidence_snapshot_sha256": "e" * 64,
        "target_context": {
            "domain": "binary equal-length ordered sequence classification"
        },
        "reference_class_rule": "Frozen target-disjoint comparable task outcomes.",
        "factors": [
            {
                "factor_id": "P001",
                "factor_type": "property",
                "question": "Is class signal stable under small sequence deformations?",
                "state_true": "Stable shape has material predictive utility.",
                "state_false": "Exact alignment is competitive.",
                "observable_if_true": "A fixed diagnostic gains at least 0.02.",
                "observable_if_false": "The diagnostic gains less than 0.02.",
                "scope_conditions": ["Equal-length ordered sequence classification."],
                "cases": [
                    {
                        "case_id": f"R{index:03d}",
                        "state": state,
                        "source_id": f"PRIVATE-{index:03d}",
                        "source_cluster_id": f"PRIVATE-FAMILY-{index:03d}",
                        "evidence_id": f"PRIVATE-E{index:03d}",
                        "context_match": True,
                        "explicit_support": True,
                        "locator": {"artifact": "private-result.json"},
                    }
                    for index, state in enumerate(states, start=1)
                ],
            }
        ],
    }


def _scope(
    reference: dict[str, object], compiled: dict[str, object]
) -> dict[str, object]:
    return {
        "contract_version": EMPIRICAL_CALIBRATION_SCOPE_CONTRACT,
        "calibration_id": "ucr-target-disjoint-v1",
        "target_task_id": "target-task",
        "reference_class_id": "ucr-sequence-property-v1",
        "outcome_kind": "comparable_target_disjoint_task_outcome",
        "target_disjoint": True,
        "frozen_before_target_outcomes": True,
        "target_outcomes_seen": False,
        "treatment_outcomes_seen": False,
        "reference_cases_sha256": canonical_sha256(reference),
        "compiled_prior_sha256": canonical_sha256(compiled),
    }


def test_direction_conflict_abstains_instead_of_turning_papers_into_votes(
    tmp_path: Path,
) -> None:
    evidence, grounding = _literature_package(tmp_path / "literature")
    reference = _empirical_reference(
        ("true", "true", "false", "false", "false", "false", "false", "false")
    )
    compiled = compile_reference_class_predictive_prior(reference)

    admission = build_prior_admission(
        literature_grounding=grounding,
        literature_evidence=evidence,
        reference_cases=reference,
        compiled_prior=compiled,
        calibration_scope=_scope(reference, compiled),
    )

    assert compiled["factors"][0]["probability_true"] == 0.3
    assert admission["status"] == "abstained"
    assert admission["empirical_direction"] == "false"
    assert admission["reasons"] == ["literature_empirical_direction_conflict"]


def test_separated_arms_expose_literature_but_keep_calibration_cases_private(
    tmp_path: Path,
) -> None:
    _, grounding = _literature_package(tmp_path / "literature")
    reference = _empirical_reference(
        ("true", "true", "true", "true", "true", "true", "false", "false")
    )
    compiled = compile_reference_class_predictive_prior(reference)

    manifests = generate_egab_lite_arms(
        package_root=tmp_path / "literature",
        reference_cases=reference,
        compiled_prior=compiled,
        output_root=tmp_path / "arms",
        literature_grounding=grounding,
        empirical_calibration_scope=_scope(reference, compiled),
    )

    assert manifests["LITERATURE_PRIOR"]["model_calls_per_round"] == 2
    assert manifests["EVIDENCE_ONLY"]["model_calls_per_round"] == 2
    card = json.loads(
        (tmp_path / "arms" / "LITERATURE_PRIOR" / "task_start_prior.json").read_text()
    )
    assert card["task_id"] == "target-task"
    assert card["properties"][0]["property_id"] == "P_STABLE_SHAPE"
    assert card["properties"][0]["probability_true"] == 0.7
    assert card["properties"][0]["source_refs"] == [
        {
            "source_id": "L001",
            "evidence_id": "LE001",
            "locator": grounding["source_refs"][0]["locator"],
        }
    ]
    raw_packet = json.loads(
        (tmp_path / "arms" / "EVIDENCE_ONLY" / "evidence_packet.json").read_text()
    )
    raw_passages = [
        hit["content"]
        for result in raw_packet["results"]
        for hit in result["hits"]
    ]
    assert any("Small translation and smooth deformation" in text for text in raw_passages)
    public_text = "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in (tmp_path / "arms").rglob("*")
        if path.is_file() and "_controller" not in path.parts
    )
    assert "PRIVATE-" not in public_text
    assert "R001" not in public_text
    controller_reference = json.loads(
        (tmp_path / "arms" / "_controller" / "reference_class_cases.json").read_text()
    )
    assert controller_reference["factors"][0]["cases"][0]["case_id"] == "R001"
    admission = json.loads(
        (tmp_path / "arms" / "_controller" / "prior_admission.json").read_text()
    )
    assert admission["status"] == "admitted"


def test_conflicted_prior_cannot_generate_a_treatment_arm(tmp_path: Path) -> None:
    _, grounding = _literature_package(tmp_path / "literature")
    reference = _empirical_reference(
        ("true", "true", "false", "false", "false", "false", "false", "false")
    )
    compiled = compile_reference_class_predictive_prior(reference)

    with pytest.raises(ValueError, match="direction_conflict"):
        generate_egab_lite_arms(
            package_root=tmp_path / "literature",
            reference_cases=reference,
            compiled_prior=compiled,
            output_root=tmp_path / "arms",
            literature_grounding=grounding,
            empirical_calibration_scope=_scope(reference, compiled),
        )
    assert not (tmp_path / "arms").exists()


def test_grounding_and_scope_validators_bind_sources_and_prospectivity(
    tmp_path: Path,
) -> None:
    evidence, grounding = _literature_package(tmp_path / "literature")
    reference = _empirical_reference(("true",) * 6 + ("false",) * 2)
    compiled = compile_reference_class_predictive_prior(reference)
    scope = _scope(reference, compiled)

    assert validate_literature_grounding(grounding, evidence_snapshot=evidence) == []
    assert validate_empirical_calibration_scope(scope) == []
    scope["target_outcomes_seen"] = True
    assert "empirical calibration target_outcomes_seen invariant failed" in (
        validate_empirical_calibration_scope(scope)
    )


def test_new_prior_path_rejects_summary_only_or_mislocated_passages(
    tmp_path: Path,
) -> None:
    evidence, grounding = _literature_package(tmp_path / "literature")
    evidence["sources"][0]["acquisition_kind"] = "open_pdf_abstract_or_summary_excerpt"
    assert "literature grounding requires exact source passages" in (
        validate_literature_grounding(grounding, evidence_snapshot=evidence)
    )

    evidence["sources"][0]["acquisition_kind"] = "open_pdf_exact_passage"
    evidence["evidence"][0]["quote"] = "A paraphrase that is not in the source file."
    assert "literature passage quote does not match its local locator" in (
        validate_literature_passage_files(
            tmp_path / "literature", grounding, evidence
        )
    )
