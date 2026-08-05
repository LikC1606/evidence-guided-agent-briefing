from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

from scripts.finalize_predictive_prior_v13 import finalize_predictive_prior_v13
from scripts.generate_predictive_prior_arms import (
    ALL_ARMS,
    MAIN_ARMS,
    PREDICTIVE_ARM_CONTRACT,
    PREDICTIVE_ISOLATED_ARM_CONTRACT,
    generate_predictive_prior_v13_arms,
    generate_predictive_prior_v14_arms,
    validate_predictive_prior_arm_manifest,
)
from scripts.generate_bayesian_prior_arms import V5_ARM_CONTRACT, V6_ARM_CONTRACT
from scripts.generate_predictive_prior_v15_arms import V15_ARM_CONTRACT
from scripts.local_evidence_store import build_local_evidence_store
from scripts.run_fixed_prior_agent_round import _bundle_inputs
from scripts.run_task_belief_agent_round import TaskBeliefAgentRound
from scripts.reference_class_predictive_prior import (
    REFERENCE_CASES_CONTRACT,
    build_headroom_audit,
    build_prospective_headroom_audit,
    compile_reference_class_predictive_prior,
    validate_predictive_prior_curation_audit,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json
from scripts.source_bundle_binding import validate_source_bundle_binding


def _package(root: Path, *, source_count: int = 10) -> tuple[Path, dict[str, object]]:
    root.mkdir(parents=True)
    sources: list[dict[str, object]] = []
    evidence_rows: list[dict[str, object]] = []
    for index in range(1, source_count + 1):
        source_id = f"S{index:03d}"
        evidence_id = f"E{index:03d}"
        text = f"Explicit reference-class result {index}."
        source_root = root / "sources" / source_id
        source_root.mkdir(parents=True)
        parsed = source_root / "parsed.md"
        parsed.write_text(text + "\n", encoding="utf-8")
        digest = hashlib.sha256(parsed.read_bytes()).hexdigest()
        source = {
            "source_id": source_id,
            "status": "retained",
            "artifact": "parsed.md",
            "sha256": digest,
            "acquisition_kind": "page",
        }
        sources.append(source)
        atomic_write_json(source_root / "source.json", source)
        evidence_rows.append(
            {
                "evidence_id": evidence_id,
                "source_id": source_id,
                "evidence_kind": "fact",
                "claim": f"Reference result {index}",
                "quote": text,
                "locator": {
                    "artifact": "parsed.md",
                    "character_start": 0,
                    "character_end": len(text),
                },
                "task_relation": "Reference-class observation.",
                "route_implication": "No algorithm directive.",
                "limitations": [],
                "confidence": "high",
                "review_status": "accepted",
            }
        )
    evidence = {
        "contract_version": "egab.task_prior_evidence.v1",
        "sources": sources,
        "evidence": evidence_rows,
    }
    atomic_write_json(root / "evidence.json", evidence)
    atomic_write_json(root / "evidence_store.json", build_local_evidence_store(root, evidence))
    return root, evidence


def _reference(evidence: dict[str, object], *, two_factors: bool = True) -> dict[str, object]:
    states = ("true", "true", "true", "true", "false")

    def factor(factor_id: str, offset: int, factor_states: tuple[str, ...]):
        return {
            "factor_id": factor_id,
            "factor_type": "mechanism",
            "question": f"Is mechanism {factor_id} active?",
            "state_true": f"Mechanism {factor_id} is active.",
            "state_false": f"Mechanism {factor_id} is absent.",
            "observable_if_true": f"Observable {factor_id} increases.",
            "observable_if_false": f"Observable {factor_id} does not increase.",
            "scope_conditions": ["Matched fixture protocol."],
            "cases": [
                {
                    "case_id": f"{factor_id}-C{index}",
                    "state": state,
                    "source_id": f"S{offset + index:03d}",
                    "evidence_id": f"E{offset + index:03d}",
                    "context_match": True,
                    "explicit_support": True,
                    "locator": {"artifact": "parsed.md", "case": index},
                }
                for index, state in enumerate(factor_states, start=1)
            ],
        }

    factors = [factor("P001", 0, states)]
    if two_factors:
        factors.append(
            factor("P002", 5, ("true", "false", "false", "false", "false"))
        )
    return {
        "contract_version": REFERENCE_CASES_CONTRACT,
        "task_id": "fixture-task",
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "target_context": {"domain": "fixture"},
        "reference_class_rule": "Same frozen fixture protocol.",
        "factors": factors,
    }


def _headroom() -> dict[str, object]:
    return build_headroom_audit(
        task_id="fixture-task",
        ceiling_reached=False,
        native_artifact_sha256="a" * 64,
        evaluator_sha256="b" * 64,
    )


def test_generates_matched_v13_arms_and_identifiable_permutation(tmp_path: Path) -> None:
    package, evidence = _package(tmp_path / "package")
    reference = _reference(evidence)
    compiled = compile_reference_class_predictive_prior(reference)

    manifests = generate_predictive_prior_v13_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compiled,
        headroom_audit=_headroom(),
        output_root=tmp_path / "arms",
    )

    assert tuple(manifests) == ALL_ARMS
    assert all(
        manifest["contract_version"] == PREDICTIVE_ARM_CONTRACT
        for manifest in manifests.values()
    )
    assert all(
        validate_predictive_prior_arm_manifest(manifest) == []
        for manifest in manifests.values()
    )
    assert all(
        manifest["model_calls_per_round"] == 2
        for manifest in manifests.values()
    )
    assert not (tmp_path / "arms" / "NATIVE" / "evidence_packet.json").exists()
    assert not (tmp_path / "arms" / "NATIVE" / "source_bundle_binding.json").exists()
    assert not (tmp_path / "arms" / "EVIDENCE_ONLY" / "task_start_prior.json").exists()
    bindings = {
        arm: json.loads(
            (tmp_path / "arms" / arm / "source_bundle_binding.json").read_text()
        )
        for arm in ALL_ARMS[1:]
    }
    assert len({binding["tree_sha256"] for binding in bindings.values()}) == 1
    binding = bindings["LITERATURE_PRIOR"]
    bundle_root = tmp_path / binding["bundle_path"]
    assert validate_source_bundle_binding(binding, bundle_root=bundle_root) == []
    assert len(list((tmp_path / "source_bundles").iterdir())) == 1
    evidence_hashes = {
        hashlib.sha256(
            (tmp_path / "arms" / arm / "evidence_packet.json").read_bytes()
        ).hexdigest()
        for arm in ALL_ARMS[1:]
    }
    assert len(evidence_hashes) == 1
    cards = {
        arm: json.loads(
            (tmp_path / "arms" / arm / "task_start_prior.json").read_text()
        )
        for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR", "PERMUTED_PRIOR")
    }
    assert not (tmp_path / "arms" / "NATIVE" / "prior_curation_audit.json").exists()
    assert not (
        tmp_path / "arms" / "EVIDENCE_ONLY" / "prior_curation_audit.json"
    ).exists()
    for arm, card in cards.items():
        audit = json.loads(
            (tmp_path / "arms" / arm / "prior_curation_audit.json").read_text()
        )
        assert audit["status"] == "passed"
        assert validate_predictive_prior_curation_audit(audit, card=card) == []
        assert "prior_curation_audit.json" in {
            row["path"] for row in manifests[arm]["files"]
        }
    assert len({card["factor_text_sha256"] for card in cards.values()}) == 1
    assert [
        row["probability_true"] for row in cards["UNIFORM_PRIOR"]["factors"]
    ] == [0.5, 0.5]
    literature_values = [
        row["probability_true"] for row in cards["LITERATURE_PRIOR"]["factors"]
    ]
    permuted_values = [
        row["probability_true"] for row in cards["PERMUTED_PRIOR"]["factors"]
    ]
    assert permuted_values == [literature_values[1], literature_values[0]]
    assert all(manifest["raw_candidate_scoring_required"] for manifest in manifests.values())
    assert all(
        manifest["fallback_primary_metric_allowed"] is False
        for manifest in manifests.values()
    )


def test_generates_one_balanced_excerpt_per_factor_state(tmp_path: Path) -> None:
    package, evidence = _package(tmp_path / "package")
    reference = _reference(evidence)
    compiled = compile_reference_class_predictive_prior(reference)

    generate_predictive_prior_v13_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compiled,
        headroom_audit=_headroom(),
        output_root=tmp_path / "arms",
        include_permuted=False,
        balance_evidence_states=True,
    )

    packet = json.loads(
        (tmp_path / "arms" / "LITERATURE_PRIOR" / "evidence_packet.json").read_text()
    )
    selected_ids = {str(row["query_id"]) for row in packet["results"]}
    assert len(selected_ids) == 4
    for factor in compiled["factors"]:
        selected_states = {
            str(row["state"])
            for row in factor["source_refs"]
            if str(row["evidence_id"]) in selected_ids
        }
        assert selected_states == {"true", "false"}


def test_omits_unidentifiable_permuted_arm(tmp_path: Path) -> None:
    package, evidence = _package(tmp_path / "package", source_count=5)
    reference = _reference(evidence, two_factors=False)
    compiled = compile_reference_class_predictive_prior(reference)

    manifests = generate_predictive_prior_v13_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compiled,
        headroom_audit=_headroom(),
        output_root=tmp_path / "arms",
    )

    assert tuple(manifests) == MAIN_ARMS


def test_explicit_prior_budget_is_recorded_without_changing_the_default(
    tmp_path: Path,
) -> None:
    package, evidence = _package(tmp_path / "package", source_count=5)
    reference = _reference(evidence, two_factors=False)
    compiled = compile_reference_class_predictive_prior(reference)

    generate_predictive_prior_v13_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compiled,
        headroom_audit=_headroom(),
        output_root=tmp_path / "arms",
        maximum_prior_bytes_per_factor=4096,
    )

    audit = json.loads(
        (tmp_path / "arms" / "LITERATURE_PRIOR" / "prior_curation_audit.json").read_text()
    )
    assert audit["maximum_bytes"] == 4096


def test_isolated_base_probability_arms_do_not_mount_result_evidence(
    tmp_path: Path,
) -> None:
    package, evidence = _package(tmp_path / "package", source_count=5)
    reference = _reference(evidence, two_factors=False)
    compiled = compile_reference_class_predictive_prior(reference)

    manifests = generate_predictive_prior_v13_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compiled,
        headroom_audit=_headroom(),
        output_root=tmp_path / "arms",
        include_permuted=False,
        isolate_probability=True,
    )

    assert tuple(manifests) == MAIN_ARMS
    assert all(
        row["contract_version"] == PREDICTIVE_ISOLATED_ARM_CONTRACT
        for row in manifests.values()
    )
    assert manifests["EVIDENCE_ONLY"]["evidence_enabled"] is True
    for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR"):
        assert manifests[arm]["evidence_enabled"] is False
        assert manifests[arm]["prior_enabled"] is True
        assert not (tmp_path / "arms" / arm / "evidence_packet.json").exists()
        assert validate_predictive_prior_arm_manifest(manifests[arm]) == []
        manifest, packet, prior = _bundle_inputs(
            TaskBeliefAgentRound(
                framework="autoresearch",
                arm=arm,
                task_id="fixture-task",
                round_index=1,
                workspace=tmp_path,
                treatment_bundle=tmp_path / "arms" / arm,
                allowed_edit_surface=("method.py",),
                codex_binary=tmp_path / "codex.exe",
                execution_codex_home=tmp_path / "codex-home",
            )
        )
        assert manifest["contract_version"] == PREDICTIVE_ISOLATED_ARM_CONTRACT
        assert packet is None
        assert prior is not None


def test_runtime_arm_contracts_are_globally_unambiguous() -> None:
    contracts = {
        PREDICTIVE_ARM_CONTRACT,
        PREDICTIVE_ISOLATED_ARM_CONTRACT,
        V15_ARM_CONTRACT,
        V5_ARM_CONTRACT,
        V6_ARM_CONTRACT,
    }

    assert len(contracts) == 5


def test_v14_arms_allow_prospective_outcome_blind_admission(tmp_path: Path) -> None:
    package, evidence = _package(tmp_path / "package", source_count=5)
    reference = _reference(evidence, two_factors=False)
    compiled = compile_reference_class_predictive_prior(reference)
    audit = build_prospective_headroom_audit(
        task_id="fixture-task", evaluator_sha256="b" * 64
    )

    manifests = generate_predictive_prior_v14_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compiled,
        headroom_audit=audit,
        output_root=tmp_path / "arms",
        include_permuted=False,
    )

    assert tuple(manifests) == MAIN_ARMS
    assert all(
        manifest["headroom_audit_sha256"] == canonical_sha256(audit)
        for manifest in manifests.values()
    )


def test_finalizer_records_rejection_without_generating_treatment(tmp_path: Path) -> None:
    package, evidence = _package(tmp_path / "package", source_count=5)
    reference = _reference(evidence, two_factors=False)
    reference["factors"][0]["cases"][2]["state"] = "false"
    reference["factors"][0]["cases"][3]["state"] = "false"
    reference_path = tmp_path / "reference.json"
    headroom_path = tmp_path / "headroom.json"
    atomic_write_json(reference_path, reference)
    atomic_write_json(headroom_path, _headroom())

    decision = finalize_predictive_prior_v13(
        package_root=package,
        reference_cases_path=reference_path,
        headroom_audit_path=headroom_path,
        output_root=tmp_path / "final",
    )

    assert decision["status"] == "rejected"
    assert decision["treatment_arms_generated"] is False
    assert not (tmp_path / "final" / "arms").exists()


def test_finalizer_rejects_reference_case_not_bound_to_evidence(tmp_path: Path) -> None:
    package, evidence = _package(tmp_path / "package", source_count=5)
    reference = _reference(evidence, two_factors=False)
    reference["factors"][0]["cases"][0]["evidence_id"] = "MISSING"
    reference_path = tmp_path / "reference.json"
    headroom_path = tmp_path / "headroom.json"
    atomic_write_json(reference_path, reference)
    atomic_write_json(headroom_path, _headroom())

    try:
        finalize_predictive_prior_v13(
            package_root=package,
            reference_cases_path=reference_path,
            headroom_audit_path=headroom_path,
            output_root=tmp_path / "final",
        )
    except ValueError as exc:
        assert "does not resolve to frozen evidence" in str(exc)
    else:
        raise AssertionError("missing evidence binding should fail")
