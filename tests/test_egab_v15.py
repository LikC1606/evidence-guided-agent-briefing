from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

from scripts.egab_v15 import (
    V15_LIKELIHOOD_CALIBRATION_CONTRACT,
    V15_SCOPE_CONTRACT,
    V15_VISIBLE_DATA_CONTRACT,
    build_benchmark_admission,
    build_v15_utility_bridge,
    compile_v15_reference_prior,
    condition_visible_task_posterior,
    match_structured_scope,
    validate_benchmark_admission,
    validate_scope_schema,
    validate_v15_utility_bridge,
)
from scripts.generate_predictive_prior_v15_arms import (
    generate_predictive_prior_v15_arms,
    validate_predictive_prior_v15_arm_manifest,
)
from scripts.evidence_use_contracts import (
    V15_EVIDENCE_USE_TRACE_CONTRACT,
    validate_evidence_use_trace,
)
from scripts.local_evidence_store import (
    EVIDENCE_RESULTS_CONTRACT,
    EVIDENCE_STORE_CONTRACT,
    validate_local_evidence_store,
)
from scripts.run_fixed_prior_agent_round import (
    EVIDENCE_TRACE_CORRECTION_CONTRACT,
    EVIDENCE_TRACE_CORRECTION_NAME,
    _apply_evidence_trace_correction,
    _available_context_files,
    _build_v15_trace_correction_spec,
    _bundle_inputs,
    _install_agent_context,
    _mounted_context_files,
    _proposal_context,
    _proposal_instructions,
    _unmount_proposal_only_context,
)
from scripts.run_task_belief_agent_round import TaskBeliefAgentRound
from scripts.reference_class_predictive_prior import build_predictive_prior_card
from scripts.task_belief_contracts import canonical_sha256
from test_generate_predictive_prior_arms import _package


def _scope() -> dict[str, object]:
    return {
        "contract_version": V15_SCOPE_CONTRACT,
        "fields": {
            "n_train": {
                "kind": "integer",
                "match": "relative_tolerance",
                "tolerance": 0.2,
                "minimum_jaccard": None,
            },
            "modality": {
                "kind": "string",
                "match": "exact",
                "tolerance": None,
                "minimum_jaccard": None,
            },
        },
    }


def _reference() -> tuple[dict[str, object], dict[str, dict[str, object]], dict[str, str]]:
    cases = []
    contexts: dict[str, dict[str, object]] = {}
    families: dict[str, str] = {}
    for index in range(1, 7):
        case_id = f"C{index}"
        cases.append(
            {
                "case_id": case_id,
                "state": "true" if index <= 5 else "false",
                "source_id": f"S{index}",
                "evidence_id": f"E{index}",
                "context_match": True,
                "explicit_support": True,
                "locator": {"artifact": "paper.md", "line": index},
            }
        )
        contexts[case_id] = {"n_train": 100, "modality": "tabular"}
        families[case_id] = f"family-{index}"
    reference = {
        "contract_version": "egab.reference_class_cases.v1",
        "task_id": "v15-fixture",
        "evidence_snapshot_sha256": "a" * 64,
        "target_context": {"n_train": 100, "modality": "tabular"},
        "reference_class_rule": "same typed protocol and independent source family",
        "factors": [
            {
                "factor_id": "f-scale",
                "factor_type": "mechanism",
                "question": "Does scale normalization expose a stable signal?",
                "state_true": "The signal is scale-sensitive.",
                "state_false": "The signal is scale-invariant.",
                "observable_if_true": "A normalized residual changes consistently.",
                "observable_if_false": "The normalized residual is unchanged.",
                "scope_conditions": ["tabular inputs", "matched training scale"],
                "cases": cases,
            }
        ],
    }
    return reference, contexts, families


def _write_calibration(root: Path) -> tuple[str, str]:
    calibration = {
        "contract_version": V15_LIKELIHOOD_CALIBRATION_CONTRACT,
        "calibration_id": "scale-signal-v1",
        "frozen_before_target_profile": True,
        "target_profile_seen": False,
        "target_outcomes_seen": False,
        "treatment_outcomes_seen": False,
        "entries": [
            {
                "calibration_entry_id": "cal-scale",
                "factor_id": "f-scale",
                "likelihood_model": "beta_binomial_binary_signal",
                "signal_definition": {
                    "profile_field": "scale_sensitive",
                    "operator": "equals",
                    "reference_value": True,
                },
                "cases": [
                    {
                        "case_id": f"K{index}",
                        "source_family": f"cal-family-{index}",
                        "state": "true" if index <= 3 else "false",
                        "signal_present": index <= 3,
                    }
                    for index in range(1, 7)
                ],
            }
        ],
    }
    path = root / "likelihood_calibration.json"
    path.write_text(json.dumps(calibration) + "\n", encoding="utf-8")
    return path.name, hashlib.sha256(path.read_bytes()).hexdigest()


def test_structured_scope_rejects_large_protocol_mismatch() -> None:
    schema = _scope()
    assert validate_scope_schema(schema) == []
    result = match_structured_scope(
        {"n_train": 30, "modality": "tabular"},
        {"n_train": 1000, "modality": "tabular"},
        schema,
    )
    assert result["matched"] is False
    assert result["mismatch_fields"] == ["n_train"]
    assert result["diagnostics"]["n_train"]["score"] == 0.0


def test_v15_compilation_uses_source_families_and_open_space() -> None:
    reference, contexts, families = _reference()
    matched, prior, audit = compile_v15_reference_prior(
        reference,
        target_context=reference["target_context"],
        case_contexts=contexts,
        case_source_families=families,
        scope_schema=_scope(),
    )
    assert all(row["context_match"] for row in matched["factors"][0]["cases"])
    assert prior["prior_readiness"] == "ready"
    assert prior["factors"][0]["matched_source_count"] == 6
    assert audit["independent_source_family_count"] == 6
    assert audit["factor_admission"]["admitted_factor_ids"] == ["f-scale"]
    assert prior["proposal_space"] == "open"


def test_v15_compilation_rejects_duplicate_source_family_within_factor() -> None:
    reference, contexts, families = _reference()
    families["C2"] = families["C1"]
    with pytest.raises(ValueError, match="duplicate eligible source families"):
        compile_v15_reference_prior(
            reference,
            target_context=reference["target_context"],
            case_contexts=contexts,
            case_source_families=families,
            scope_schema=_scope(),
        )


def test_visible_task_data_updates_reference_odds(tmp_path: Path) -> None:
    reference, contexts, families = _reference()
    _, base, _ = compile_v15_reference_prior(
        reference,
        target_context=reference["target_context"],
        case_contexts=contexts,
        case_source_families=families,
        scope_schema=_scope(),
    )
    evidence = tmp_path / "public_profile.json"
    evidence.write_text(
        '{"n_train": 100, "modality": "tabular", "scale_sensitive": true}\n',
        encoding="utf-8",
    )
    calibration_path, calibration_sha256 = _write_calibration(tmp_path)
    observation = {
        "contract_version": V15_VISIBLE_DATA_CONTRACT,
        "task_id": "v15-fixture",
        "timing": "before_first_attempt",
        "outcome_blind": True,
        "calibration_artifact_path": calibration_path,
        "calibration_artifact_sha256": calibration_sha256,
        "observations": [
            {
                "factor_id": "f-scale",
                "observation_id": "obs-scale",
                "value": "The public profile reports a scale-sensitive input summary.",
                "profile_field": "scale_sensitive",
                "observed_value": True,
                "calibration_entry_id": "cal-scale",
                "evidence_path": "public_profile.json",
                "evidence_sha256": hashlib.sha256(evidence.read_bytes()).hexdigest(),
                "rationale": "The profile is public and available before the first attempt.",
            }
        ],
    }
    posterior, audit = condition_visible_task_posterior(base, observation, task_root=tmp_path)
    base_probability = float(base["factors"][0]["probability_true"])
    expected = (base_probability * 4.0) / (base_probability * 4.0 + 1.0 - base_probability)
    assert posterior["probability_model"] == "beta_binomial_reference_class_then_visible_task_likelihood_ratio"
    assert posterior["factors"][0]["probability_true"] == round(expected, 12)
    assert audit["factors"][0]["likelihood_ratio"] == 4.0
    assert audit["outcome_blind"] is True
    tampered = json.loads(json.dumps(observation))
    tampered["observations"][0]["observed_value"] = False
    with pytest.raises(ValueError, match="observation value mismatch"):
        condition_visible_task_posterior(base, tampered, task_root=tmp_path)


def test_visible_task_observation_rejects_outcome_leakage(tmp_path: Path) -> None:
    reference, contexts, families = _reference()
    _, base, _ = compile_v15_reference_prior(
        reference,
        target_context=reference["target_context"],
        case_contexts=contexts,
        case_source_families=families,
        scope_schema=_scope(),
    )
    evidence = tmp_path / "profile.json"
    evidence.write_text('{"scale_sensitive": true}\n', encoding="utf-8")
    calibration_path, calibration_sha256 = _write_calibration(tmp_path)
    bad = {
        "contract_version": V15_VISIBLE_DATA_CONTRACT,
        "task_id": "v15-fixture",
        "timing": "before_first_attempt",
        "outcome_blind": True,
        "calibration_artifact_path": calibration_path,
        "calibration_artifact_sha256": calibration_sha256,
        "observations": [
            {
                "factor_id": "f-scale",
                "observation_id": "bad",
                "value": "validation metric is low",
                "profile_field": "scale_sensitive",
                "observed_value": True,
                "calibration_entry_id": "cal-scale",
                "evidence_path": "profile.json",
                "evidence_sha256": hashlib.sha256(evidence.read_bytes()).hexdigest(),
                "rationale": "public profile",
            }
        ],
    }
    with pytest.raises(ValueError, match="outcome information"):
        condition_visible_task_posterior(base, bad, task_root=tmp_path)


def test_v15_utility_bridge_cannot_become_a_route_menu() -> None:
    reference, contexts, families = _reference()
    _, prior, _ = compile_v15_reference_prior(
        reference,
        target_context=reference["target_context"],
        case_contexts=contexts,
        case_source_families=families,
        scope_schema=_scope(),
    )
    bridge = build_v15_utility_bridge(
        prior,
        [
            {
                "factor_id": "f-scale",
                "utility_if_true": "An intervention that tests scale sensitivity has useful information value.",
                "utility_if_false": "A scale-agnostic intervention avoids unnecessary sensitivity risk.",
                "discriminating_observation": "The public residual response changes under normalization.",
            }
        ],
    )
    assert validate_v15_utility_bridge(bridge, posterior=prior) == []
    assert bridge["proposal_space"] == "open"
    assert bridge["candidate_set_defined"] is False


def test_benchmark_admission_blocks_single_round_or_weak_provenance(tmp_path: Path) -> None:
    (tmp_path / "program.md").write_text("task\n", encoding="utf-8")
    admission = build_benchmark_admission(
        task_id="v15-fixture",
        benchmark_id="fixture",
        source_url="https://example.org/fixture",
        metric_key="validation_error",
        task_root=tmp_path,
        visible_files=["program.md"],
        outcome_files=["hidden_test.json"],
        scope_schema=_scope(),
        observed_source_family_count=6,
        planned_rounds=3,
        public_validation_defined=True,
        independent_validation_defined=True,
        metric_non_degenerate=True,
        metric_resolution=0.01,
        validation_sample_count=100,
        train_validation_feature_overlap=0.5,
        estimated_round_seconds=60,
        native_headroom=0.05,
    )
    assert admission["status"] == "admitted"
    assert validate_benchmark_admission(admission, task_root=tmp_path) == []
    blocked = dict(admission)
    blocked["planned_rounds"] = 1
    blocked["status"] = "rejected"
    blocked["reason_codes"] = ["benchmark_does_not_support_three_rounds"]
    assert validate_benchmark_admission(blocked, task_root=tmp_path) == []
    tampered = dict(blocked)
    tampered["status"] = "admitted"
    assert "benchmark admission status is not reproducible" in validate_benchmark_admission(
        tampered, task_root=tmp_path
    )


def test_v15_arms_mount_the_complete_store_and_keep_native_clean(tmp_path: Path) -> None:
    package, evidence = _package(tmp_path / "package", source_count=6)
    reference, contexts, families = _reference()
    reference["evidence_snapshot_sha256"] = canonical_sha256(evidence)
    for index, case in enumerate(reference["factors"][0]["cases"], start=1):
        case["source_id"] = f"S{index:03d}"
        case["evidence_id"] = f"E{index:03d}"
        contexts[case["case_id"]] = {"n_train": 100, "modality": "tabular"}
        families[case["case_id"]] = f"family-{index}"
    (package / "program.md").write_text("benchmark task\n", encoding="utf-8")
    profile = package / "public_profile.json"
    profile.write_text(
        '{"n_train": 100, "modality": "tabular", "scale_sensitive": true}\n',
        encoding="utf-8",
    )
    calibration_path, calibration_sha256 = _write_calibration(package)
    _, base, scope_audit = compile_v15_reference_prior(
        reference,
        target_context=reference["target_context"],
        case_contexts=contexts,
        case_source_families=families,
        scope_schema=_scope(),
    )
    observation = {
        "contract_version": V15_VISIBLE_DATA_CONTRACT,
        "task_id": "v15-fixture",
        "timing": "before_first_attempt",
        "outcome_blind": True,
        "calibration_artifact_path": calibration_path,
        "calibration_artifact_sha256": calibration_sha256,
        "observations": [
            {
                "factor_id": "f-scale",
                "observation_id": "obs-scale",
                "value": "Public protocol profile for the first attempt.",
                "profile_field": "scale_sensitive",
                "observed_value": True,
                "calibration_entry_id": "cal-scale",
                "evidence_path": "public_profile.json",
                "evidence_sha256": hashlib.sha256(profile.read_bytes()).hexdigest(),
                "rationale": "The protocol profile is public before execution.",
            }
        ],
    }
    posterior, posterior_audit = condition_visible_task_posterior(base, observation, task_root=package)
    bridge = build_v15_utility_bridge(
        posterior,
        [
            {
                "factor_id": "f-scale",
                "utility_if_true": "A mechanism that tests the scale response has information value.",
                "utility_if_false": "A mechanism robust to scale avoids sensitivity risk.",
                "discriminating_observation": "The public response changes under the scale perturbation.",
            }
        ],
    )
    admission = build_benchmark_admission(
        task_id="v15-fixture",
        benchmark_id="fixture",
        source_url="https://example.org/fixture",
        metric_key="validation_error",
        task_root=package,
        visible_files=["program.md", "public_profile.json"],
        outcome_files=["hidden.json"],
        scope_schema=_scope(),
        observed_source_family_count=6,
        planned_rounds=3,
        public_validation_defined=True,
        independent_validation_defined=True,
        metric_non_degenerate=True,
        metric_resolution=0.01,
        validation_sample_count=100,
        train_validation_feature_overlap=0.5,
        estimated_round_seconds=60,
        native_headroom=0.05,
    )
    arms = generate_predictive_prior_v15_arms(
        package_root=package,
        reference_cases=reference,
        posterior_prior=posterior,
        scope_audit=scope_audit,
        posterior_audit=posterior_audit,
        visible_task_observations=observation,
        likelihood_calibration=json.loads(
            (package / calibration_path).read_text(encoding="utf-8")
        ),
        benchmark_admission=admission,
        decision_bridge=bridge,
        output_root=tmp_path / "arms",
    )
    assert set(arms) == {"NATIVE", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR"}
    native = tmp_path / "arms" / "NATIVE"
    literature = tmp_path / "arms" / "LITERATURE_PRIOR"
    assert not (native / "evidence_store.json").exists()
    assert (literature / "evidence_store.json").is_file()
    assert (literature / "evidence_store" / "sources" / "S001" / "parsed.md").is_file()
    store = json.loads((literature / "evidence_store.json").read_text(encoding="utf-8"))
    assert validate_local_evidence_store(store, root=literature) == []
    manifest = json.loads((literature / "arm_manifest.json").read_text(encoding="utf-8"))
    assert validate_predictive_prior_v15_arm_manifest(manifest) == []

    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "program.md").write_text("benchmark task\n", encoding="utf-8")
    (workspace / "public_profile.json").write_bytes(profile.read_bytes())
    (workspace / "task_contract.json").write_text(
        json.dumps({"task_id": "v15-fixture", "primary_metrics": ["validation_error"]}),
        encoding="utf-8",
    )
    codex_home = tmp_path / "codex-home"
    codex_home.mkdir()
    job = TaskBeliefAgentRound(
        framework="autoresearch",
        arm="LITERATURE_PRIOR",
        task_id="v15-fixture",
        round_index=1,
        workspace=workspace,
        treatment_bundle=literature,
        allowed_edit_surface=("method.py",),
        codex_binary=Path("codex"),
        execution_codex_home=codex_home,
        model="gpt-5.6-terra",
        reasoning_effort="medium",
        python=Path(sys.executable),
    )
    (workspace / "method.py").write_text("VALUE = 1\n", encoding="utf-8")
    literature_instructions = "\n".join(_proposal_instructions(job))
    assert "V15 posterior cards are conditioned" in literature_instructions
    assert "Read `evidence_store.json` first" in literature_instructions

    native_workspace = tmp_path / "native-workspace"
    native_workspace.mkdir()
    (native_workspace / "program.md").write_text("benchmark task\n", encoding="utf-8")
    (native_workspace / "public_profile.json").write_bytes(profile.read_bytes())
    (native_workspace / "task_contract.json").write_text(
        json.dumps({"task_id": "v15-fixture", "primary_metrics": ["validation_error"]}),
        encoding="utf-8",
    )
    (native_workspace / "method.py").write_text("VALUE = 1\n", encoding="utf-8")
    native_job = TaskBeliefAgentRound(
        framework="autoresearch",
        arm="NATIVE",
        task_id="v15-fixture",
        round_index=1,
        workspace=native_workspace,
        treatment_bundle=native,
        allowed_edit_surface=("method.py",),
        codex_binary=Path("codex"),
        execution_codex_home=codex_home,
        model="gpt-5.6-terra",
        reasoning_effort="medium",
        python=Path(sys.executable),
    )
    native_instructions = "\n".join(_proposal_instructions(native_job))
    assert "V15 posterior cards are conditioned" not in native_instructions
    assert "evidence_store.json" not in native_instructions

    (workspace / "public_profile.json").write_text("changed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="visible file hashes"):
        _bundle_inputs(job)
    (workspace / "public_profile.json").write_bytes(profile.read_bytes())
    manifest_loaded, packet, prior = _bundle_inputs(job)
    assert packet is not None and prior is not None
    _install_agent_context(job, manifest_loaded, packet, prior)
    assert (workspace / "evidence_store.json").is_file()
    assert (workspace / "evidence_store" / "sources" / "S001" / "parsed.md").is_file()
    available = _available_context_files(job, manifest_loaded, packet, prior)
    mounted = _mounted_context_files(manifest_loaded, packet, prior)
    assert "evidence_store.json" in available
    assert "evidence_store/sources/S001/parsed.md" in available
    assert "evidence_store/sources/S001/parsed.md" in mounted
    context = _proposal_context(job)
    assert "full_local_evidence_store" in context
    removed = _unmount_proposal_only_context(workspace)
    assert "evidence_store.json" in removed
    assert "evidence_store/" in removed
    assert "factor_decision_bridge.json" in removed
    assert not (workspace / "evidence_store.json").exists()
    assert not (workspace / "evidence_store").exists()
    assert not (workspace / "factor_decision_bridge.json").exists()


def _v15_trace(*, property_ids: list[str], bridge_ids: list[str], citation: dict[str, str] | None = None) -> dict[str, object]:
    return {
        "contract_version": V15_EVIDENCE_USE_TRACE_CONTRACT,
        "task_id": "v15-fixture",
        "round": 1,
        "arm": "LITERATURE_PRIOR",
        "proposal_space": "open",
        "prior_available": True,
        "prior_read": True,
        "retrieval_available": True,
        "retrieval_read": True,
        "prior_decision": "used" if property_ids else "rejected",
        "retrieval_decision": "used" if citation else "rejected",
        "property_ids_used": property_ids,
        "citations": [citation] if citation else [],
        "generated_hypothesis_id": "h1",
        "predictive_rationale": "Expected utility changes under the referenced factor.",
        "falsifying_observation": "The public response moves in the opposite direction.",
        "utility_bridge_available": True,
        "utility_bridge_read": True,
        "utility_bridge_decision": "used" if bridge_ids else "rejected",
        "utility_bridge_factor_ids_used": bridge_ids,
    }


def test_v15_bridge_metadata_can_be_corrected_without_mutating_hypothesis(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    hypothesis = {
        "contract_version": "egab.scientific_hypothesis.v1",
        "task_id": "v15-fixture",
        "round": 1,
        "hypothesis_id": "h1",
        "statement": "Use a nonlinear sequence classifier.",
        "mechanism": "An RBF kernel models nonlinear trajectory similarity.",
        "predicted_direction": "increase",
        "metric_key": "roc_auc",
        "falsification_threshold": 0.01,
        "normalization_scale": 0.1,
        "reference_kind": "incumbent",
        "allowed_edit_surface": ["method.py"],
        "isolation_reason": "Only the estimator family changes.",
    }
    trace = _v15_trace(property_ids=[], bridge_ids=[])
    trace["utility_bridge_decision"] = "used"
    (workspace / "scientific_hypothesis.json").write_text(
        json.dumps(hypothesis, sort_keys=True), encoding="utf-8"
    )
    (workspace / "evidence_use_trace.json").write_text(
        json.dumps(trace, sort_keys=True), encoding="utf-8"
    )
    hypothesis_sha256 = hashlib.sha256(
        (workspace / "scientific_hypothesis.json").read_bytes()
    ).hexdigest()
    trace_sha256 = hashlib.sha256(
        (workspace / "evidence_use_trace.json").read_bytes()
    ).hexdigest()
    spec = _build_v15_trace_correction_spec(
        trace=trace,
        trace_sha256=trace_sha256,
        trace_errors=["used V15 utility bridge requires factor IDs"],
        available_bridge_factor_ids={"f-scale"},
    )
    assert spec is not None
    assert "predictive_rationale" not in spec
    assert "citations" not in spec
    correction = {
        "contract_version": EVIDENCE_TRACE_CORRECTION_CONTRACT,
        "task_id": "v15-fixture",
        "round": 1,
        "generated_hypothesis_id": "h1",
        "original_trace_sha256": trace_sha256,
        "utility_bridge_decision": "rejected",
        "utility_bridge_factor_ids_used": [],
        "hypothesis_preserved": True,
        "correction_reason": "The prior and bridge were both rejected.",
    }
    (workspace / EVIDENCE_TRACE_CORRECTION_NAME).write_text(
        json.dumps(correction), encoding="utf-8"
    )

    corrected, errors = _apply_evidence_trace_correction(workspace, spec)

    assert errors == []
    assert corrected is not None
    assert corrected["utility_bridge_decision"] == "rejected"
    assert corrected["utility_bridge_factor_ids_used"] == []
    assert hashlib.sha256(
        (workspace / "scientific_hypothesis.json").read_bytes()
    ).hexdigest() == hypothesis_sha256


def test_v15_bridge_correction_cannot_claim_use_after_prior_rejection(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    trace = _v15_trace(property_ids=[], bridge_ids=[])
    trace["utility_bridge_decision"] = "used"
    trace_path = workspace / "evidence_use_trace.json"
    trace_path.write_text(json.dumps(trace, sort_keys=True), encoding="utf-8")
    trace_sha256 = hashlib.sha256(trace_path.read_bytes()).hexdigest()
    spec = _build_v15_trace_correction_spec(
        trace=trace,
        trace_sha256=trace_sha256,
        trace_errors=["used V15 utility bridge requires factor IDs"],
        available_bridge_factor_ids={"f-scale"},
    )
    assert spec is not None
    correction = {
        "contract_version": EVIDENCE_TRACE_CORRECTION_CONTRACT,
        "task_id": "v15-fixture",
        "round": 1,
        "generated_hypothesis_id": "h1",
        "original_trace_sha256": trace_sha256,
        "utility_bridge_decision": "used",
        "utility_bridge_factor_ids_used": ["f-scale"],
        "hypothesis_preserved": True,
        "correction_reason": "Claim bridge use.",
    }
    (workspace / EVIDENCE_TRACE_CORRECTION_NAME).write_text(
        json.dumps(correction), encoding="utf-8"
    )

    corrected, errors = _apply_evidence_trace_correction(workspace, spec)

    assert corrected is None
    assert errors == [
        "trace correction cannot claim utility-bridge use after prior rejection"
    ]
    assert hashlib.sha256(trace_path.read_bytes()).hexdigest() == trace_sha256


def test_v15_trace_binds_bridge_use_to_prior_factor_use_and_resolves_store_citations() -> None:
    reference, contexts, families = _reference()
    _, prior, _ = compile_v15_reference_prior(
        reference,
        target_context=reference["target_context"],
        case_contexts=contexts,
        case_source_families=families,
        scope_schema=_scope(),
    )
    bridge = build_v15_utility_bridge(
        prior,
        [
            {
                "factor_id": "f-scale",
                "utility_if_true": "Testing scale response has information value.",
                "utility_if_false": "Scale robustness avoids sensitivity risk.",
                "discriminating_observation": "The public response changes under perturbation.",
            }
        ],
    )
    prior_card = build_predictive_prior_card(prior, probability_mode="literature")
    packet = {"contract_version": EVIDENCE_RESULTS_CONTRACT, "results": []}
    store = {
        "contract_version": EVIDENCE_STORE_CONTRACT,
        "evidence_snapshot_sha256": "a" * 64,
        "source_count": 1,
        "document_count": 1,
        "sources": [
            {
                "source_id": "S001",
                "acquisition_kind": "paper",
                "title": "Source",
                "url": "https://example.org/source",
                "evidence_ids": ["E001"],
            }
        ],
        "documents": [
            {
                "document_id": "D00001",
                "source_id": "S001",
                "path": "evidence_store/sources/S001/parsed.md",
                "sha256": "b" * 64,
                "bytes": 10,
            }
        ],
    }
    hypothesis = {"hypothesis_id": "h1"}
    mismatched = _v15_trace(property_ids=[], bridge_ids=["f-scale"])
    errors = validate_evidence_use_trace(
        mismatched,
        hypothesis=hypothesis,
        latent_prior=prior_card,
        retrieval_results=packet,
        task_id="v15-fixture",
        round_index=1,
        arm="LITERATURE_PRIOR",
        utility_bridge=bridge,
        local_evidence_store=store,
    )
    assert "V15 utility bridge factor use must be backed by prior factor use" in errors

    citation = {
        "query_id": "LOCAL_STORE",
        "document_id": "D00001",
        "source_id": "S001",
        "path": "evidence_store/sources/S001/parsed.md",
        "locator": "full_document",
        "usage": "supported",
        "influence": "The source changed the mechanism-level hypothesis.",
    }
    valid = _v15_trace(
        property_ids=["f-scale"], bridge_ids=["f-scale"], citation=citation
    )
    assert validate_evidence_use_trace(
        valid,
        hypothesis=hypothesis,
        latent_prior=prior_card,
        retrieval_results=packet,
        task_id="v15-fixture",
        round_index=1,
        arm="LITERATURE_PRIOR",
        utility_bridge=bridge,
        local_evidence_store=store,
    ) == []
