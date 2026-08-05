from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path
import sys

import pytest

from scripts.egab_lite import (
    LITE_ARM_CONTRACT,
    LITE_CALIBRATION_REPORT_CONTRACT,
    LITE_DIRECT_PROMPT_PROFILE,
    LITE_PRIOR_CARD_CONTRACT,
    LITE_STATE_PROMPT_PROFILE,
    build_lite_calibration_report,
    build_lite_predictive_prior_card,
    generate_egab_lite_arms,
    validate_egab_lite_arm_manifest,
    validate_lite_calibration_report,
    validate_lite_predictive_prior_card,
)
from scripts.local_evidence_store import (
    build_local_evidence_store,
    validate_local_evidence_store,
)
from scripts.evidence_use_contracts import (
    derive_lite_decision_leverage,
    validate_evidence_use_trace,
)
from scripts.finalize_egab_lite import finalize_egab_lite
from scripts.build_egab_lite_canary import build_egab_lite_canary
from scripts.egab_lite_source_independence import (
    build_lite_source_independence_audit,
)
from scripts.egab_lite_task_admission import build_egab_lite_task_admission
from scripts.run_fixed_prior_agent_round import (
    _available_context_files,
    _bundle_inputs,
    _install_agent_context,
    _mounted_context_files,
    _normalize_lite_no_prior_counterfactuals,
    _proposal_context,
    _trace_example,
    _unmount_proposal_only_context,
    render_fixed_prior_prompt,
)
from scripts.run_task_belief_agent_round import TaskBeliefAgentRound
from scripts.reference_class_predictive_prior import (
    compile_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_conditioned_reference_class import (
    compile_task_conditioned_prior,
)
from scripts.task_prior_contracts import atomic_write_json


def _reference_cases() -> dict[str, object]:
    cases = []
    for index, state in enumerate(
        ("true", "true", "true", "true", "false"), start=1
    ):
        cases.append(
            {
                "case_id": f"C{index:03d}",
                "state": state,
                "source_id": f"S{index:03d}",
                "source_cluster_id": f"cluster-{index}",
                "evidence_id": f"E{index:03d}",
                "context_match": True,
                "explicit_support": True,
                "locator": {"artifact": "parsed.md"},
            }
        )
    return {
        "contract_version": "egab.reference_class_cases.v1",
        "task_id": "lite-fixture",
        "evidence_snapshot_sha256": "a" * 64,
        "target_context": {"domain": "fixture"},
        "reference_class_rule": "Same task family and evaluation protocol.",
        "factors": [
            {
                "factor_id": "P001",
                "factor_type": "property",
                "question": "Does target-specific nonlinear structure matter?",
                "state_true": "Target-specific nonlinear structure matters.",
                "state_false": "Target-specific nonlinear structure does not matter.",
                "observable_if_true": "A held-out nonlinear diagnostic has positive gain.",
                "observable_if_false": "The held-out nonlinear diagnostic has no gain.",
                "scope_conditions": ["Small tabular scientific data."],
                "operational_boundary": {
                    "supported_structure": ["target-wise nonlinear estimator"],
                    "required_invariants": ["use ExtraTrees for every target"],
                    "unsupported_substitutions": ["linear estimator"],
                },
                "cases": cases,
            }
        ],
    }


def _package(root: Path) -> tuple[Path, dict[str, object]]:
    root.mkdir(parents=True)
    atomic_write_json(root / "task_contract.json", {"task_id": "lite-fixture"})
    sources = []
    evidence_rows = []
    for index in range(1, 8):
        source_id = f"S{index:03d}"
        evidence_id = f"E{index:03d}"
        text = (
            f"Controller reference outcome {index}."
            if index <= 5
            else f"Raw scientific documentation {index}."
        )
        source_root = root / "sources" / source_id
        source_root.mkdir(parents=True)
        parsed = source_root / "parsed.md"
        parsed.write_text(text + "\n", encoding="utf-8")
        source = {
            "source_id": source_id,
            "status": "retained",
            "artifact": "parsed.md",
            "sha256": hashlib.sha256(parsed.read_bytes()).hexdigest(),
            "acquisition_kind": "page",
        }
        sources.append(source)
        atomic_write_json(source_root / "source.json", source)
        evidence_rows.append(
            {
                "evidence_id": evidence_id,
                "source_id": source_id,
                "evidence_kind": "fact",
                "claim": f"Source statement {index}",
                "quote": text,
                "locator": {
                    "artifact": "parsed.md",
                    "character_start": 0,
                    "character_end": len(text),
                },
                "task_relation": "Task-local scientific context.",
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
    atomic_write_json(
        root / "evidence_store.json", build_local_evidence_store(root, evidence)
    )
    return root, evidence


def _freeze_conditioned_prior(
    package: Path,
    reference: dict[str, object],
    reference_path: Path,
) -> tuple[dict[str, object], dict[str, object]]:
    case_ids = {
        str(case["case_id"])
        for factor in reference["factors"]
        for case in factor["cases"]
    }
    matched, prior, audit = compile_task_conditioned_prior(
        reference,
        case_contexts={case_id: {"domain": "fixture"} for case_id in case_ids},
        required_context_fields=["domain"],
        factor_scope_context_fields={"P001": ["domain"]},
        target_context_public_only=True,
        matching_rule_frozen_before_target_outcomes=True,
        target_outcomes_seen=False,
        treatment_outcomes_seen=False,
    )
    atomic_write_json(reference_path, matched)
    atomic_write_json(package / "predictive_prior.json", prior)
    atomic_write_json(package / "task_conditioning_audit.json", audit)
    return prior, audit


def _lite_job(tmp_path: Path, arm_root: Path) -> TaskBeliefAgentRound:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "program.md").write_text("Optimize the fixture.\n", encoding="utf-8")
    atomic_write_json(
        workspace / "task_contract.json",
        {"task_id": "lite-fixture", "primary_metrics": ["validation_error"]},
    )
    (workspace / "method.py").write_text("VALUE = 1\n", encoding="utf-8")
    codex_home = tmp_path / "codex-home"
    codex_home.mkdir()
    return TaskBeliefAgentRound(
        framework="autoresearch",
        arm=arm_root.name,
        task_id="lite-fixture",
        round_index=1,
        workspace=workspace,
        treatment_bundle=arm_root,
        allowed_edit_surface=("method.py",),
        codex_binary=Path("codex"),
        execution_codex_home=codex_home,
        model="gpt-5.6-terra",
        reasoning_effort="medium",
        python=Path(sys.executable),
    )


def test_lite_cards_expose_properties_without_route_boundaries() -> None:
    reference = _reference_cases()
    compiled = compile_reference_class_predictive_prior(reference)

    literature = build_lite_predictive_prior_card(
        compiled, reference, probability_mode="literature"
    )
    uniform = build_lite_predictive_prior_card(
        compiled, reference, probability_mode="uniform"
    )

    assert literature["contract_version"] == LITE_PRIOR_CARD_CONTRACT
    assert literature["property_text_sha256"] == uniform["property_text_sha256"]
    assert "probability_mode" not in literature
    assert literature["properties"][0]["probability_true"] == pytest.approx(5 / 7)
    assert uniform["properties"][0]["probability_true"] == 0.5
    assert set(literature["properties"][0]) == {
        "property_id",
        "property",
        "state_true",
        "state_false",
        "observable_if_true",
        "observable_if_false",
        "scope_conditions",
        "source_refs",
        "probability_true",
        "probability_false",
    }
    assert "cluster-" not in json.dumps(literature)
    assert literature["properties"][0]["source_refs"][0] == {
        "source_id": "S001",
        "evidence_id": "E001",
        "locator": {"artifact": "parsed.md"},
    }
    assert "credible_interval" not in literature["properties"][0]
    literature_semantics = copy.deepcopy(literature)
    uniform_semantics = copy.deepcopy(uniform)
    for card in (literature_semantics, uniform_semantics):
        for property_row in card["properties"]:
            property_row.pop("probability_true")
            property_row.pop("probability_false")
    assert literature_semantics == uniform_semantics
    assert "operational_boundary" not in str(literature)
    assert "ExtraTrees" not in str(literature)
    assert validate_lite_predictive_prior_card(literature) == []
    assert validate_lite_predictive_prior_card(uniform) == []


def test_lite_card_rejects_algorithm_specific_properties() -> None:
    reference = _reference_cases()
    reference["factors"][0]["question"] = "Should ExtraTrees be used?"
    compiled = compile_reference_class_predictive_prior(reference)

    with pytest.raises(ValueError, match="algorithm-specific"):
        build_lite_predictive_prior_card(
            compiled, reference, probability_mode="literature"
        )


def test_lite_card_rejects_multiple_marginals_without_a_joint_prior() -> None:
    reference = _reference_cases()
    second = copy.deepcopy(reference["factors"][0])
    second["factor_id"] = "P002"
    second["question"] = "Does a second task property hold?"
    for index, case in enumerate(second["cases"], start=1):
        case["case_id"] = f"P2-C{index:03d}"
    reference["factors"].append(second)
    compiled = compile_reference_class_predictive_prior(reference)

    with pytest.raises(ValueError, match="exactly one binary"):
        build_lite_predictive_prior_card(
            compiled, reference, probability_mode="literature"
        )

    reference = _reference_cases()
    compiled = compile_reference_class_predictive_prior(reference)
    card = build_lite_predictive_prior_card(
        compiled, reference, probability_mode="literature"
    )
    card["properties"][0]["property"] = "Should a random forest be used?"
    card["property_text_sha256"] = canonical_sha256(
        [
            {
                key: value
                for key, value in card["properties"][0].items()
                if key
                not in {
                    "probability_true",
                    "probability_false",
                    "credible_interval",
                }
            }
        ]
    )
    assert "EGAB-Lite property must not prescribe an algorithm" in (
        validate_lite_predictive_prior_card(card)
    )


def test_lite_evidence_arms_share_complete_sources_without_case_labels(
    tmp_path: Path,
) -> None:
    package, evidence = _package(tmp_path / "package")
    reference = _reference_cases()
    reference["evidence_snapshot_sha256"] = canonical_sha256(evidence)
    compiled = compile_reference_class_predictive_prior(reference)

    manifests = generate_egab_lite_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compiled,
        output_root=tmp_path / "arms",
    )

    assert tuple(manifests) == (
        "NATIVE",
        "EVIDENCE_ONLY",
        "UNIFORM_PRIOR",
        "LITERATURE_PRIOR",
    )
    assert all(
        manifest["contract_version"] == LITE_ARM_CONTRACT
        and validate_egab_lite_arm_manifest(manifest) == []
        for manifest in manifests.values()
    )
    assert not (tmp_path / "arms" / "NATIVE" / "evidence_store.json").exists()
    store_hashes = set()
    packet_hashes = set()
    for arm in ("EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR"):
        root = tmp_path / "arms" / arm
        store = json.loads((root / "evidence_store.json").read_text())
        packet = json.loads((root / "evidence_packet.json").read_text())
        assert validate_local_evidence_store(store, root=root) == []
        assert store["source_count"] == 7
        assert store["document_count"] == 7
        assert {row["source_id"] for row in store["sources"]} == {
            f"S{index:03d}" for index in range(1, 8)
        }
        assert {row["source_id"] for row in store["documents"]} == {
            f"S{index:03d}" for index in range(1, 8)
        }
        assert {
            hit["source_id"]
            for result in packet["results"]
            for hit in result["hits"]
        } == {"S001", "S002", "S003", "S004", "S005"}
        assert packet["top_k"] == 5
        assert all(
            "Does this task have local structure?" not in result["query"]
            for result in packet["results"]
        )
        assert all(
            (root / "evidence_store" / "sources" / f"S{i:03d}").is_dir()
            for i in range(1, 8)
        )
        assert "context_match" not in json.dumps(packet)
        assert '"state"' not in json.dumps(packet)
        store_hashes.add(canonical_sha256(store))
        packet_hashes.add(canonical_sha256(packet))
    assert len(store_hashes) == 1
    assert len(packet_hashes) == 1
    assert not (
        tmp_path / "arms" / "EVIDENCE_ONLY" / "task_start_prior.json"
    ).exists()
    uniform = json.loads(
        (tmp_path / "arms" / "UNIFORM_PRIOR" / "task_start_prior.json").read_text()
    )
    literature = json.loads(
        (tmp_path / "arms" / "LITERATURE_PRIOR" / "task_start_prior.json").read_text()
    )
    assert uniform["property_text_sha256"] == literature["property_text_sha256"]
    assert uniform["properties"][0]["probability_true"] == 0.5
    assert literature["properties"][0]["probability_true"] == pytest.approx(5 / 7)


def test_lite_initial_packet_depends_only_on_public_task_context(
    tmp_path: Path,
) -> None:
    package, evidence = _package(tmp_path / "package")
    reference_a = _reference_cases()
    reference_a["evidence_snapshot_sha256"] = canonical_sha256(evidence)
    reference_b = copy.deepcopy(reference_a)
    for case in reference_b["factors"][0]["cases"]:
        case["state"] = "false" if case["state"] == "true" else "true"
    factor = reference_b["factors"][0]
    factor["question"] = "Does the alternate scientific property hold?"
    factor["state_true"] = "The alternate property is active."
    factor["state_false"] = "The alternate property is inactive."
    factor["observable_if_true"] = "The alternate positive signal appears."
    factor["observable_if_false"] = "The alternate positive signal does not appear."

    generate_egab_lite_arms(
        package_root=package,
        reference_cases=reference_a,
        compiled_prior=compile_reference_class_predictive_prior(reference_a),
        output_root=tmp_path / "arms-a",
    )
    generate_egab_lite_arms(
        package_root=package,
        reference_cases=reference_b,
        compiled_prior=compile_reference_class_predictive_prior(reference_b),
        output_root=tmp_path / "arms-b",
    )

    packet_a = json.loads(
        (tmp_path / "arms-a" / "LITERATURE_PRIOR" / "evidence_packet.json").read_text()
    )
    packet_b = json.loads(
        (tmp_path / "arms-b" / "LITERATURE_PRIOR" / "evidence_packet.json").read_text()
    )
    assert canonical_sha256(packet_a) == canonical_sha256(packet_b)
    assert "alternate scientific property" not in json.dumps(packet_b).casefold()


def test_lite_calibration_reports_leave_one_cluster_out_quality() -> None:
    reference = _reference_cases()

    report = build_lite_calibration_report(reference)

    assert report["contract_version"] == LITE_CALIBRATION_REPORT_CONTRACT
    assert report["estimator"] == "leave_one_source_cluster_out_beta_binomial"
    assert report["aggregate"]["observation_count"] == 5
    assert report["aggregate"]["brier_score"] < report["aggregate"][
        "uniform_brier_score"
    ]
    assert report["aggregate"]["log_loss"] < report["aggregate"][
        "uniform_log_loss"
    ]
    assert report["properties"][0]["leave_one_cluster_out_probability_range"] == {
        "minimum": pytest.approx(4 / 6),
        "maximum": pytest.approx(5 / 6),
    }
    assert validate_lite_calibration_report(report) == []


def test_fixed_prior_runner_mounts_lite_store_and_uses_measurement_only_trace(
    tmp_path: Path,
) -> None:
    package, evidence = _package(tmp_path / "package")
    reference = _reference_cases()
    reference["evidence_snapshot_sha256"] = canonical_sha256(evidence)
    compiled = compile_reference_class_predictive_prior(reference)
    generate_egab_lite_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compiled,
        output_root=tmp_path / "arms",
    )
    job = _lite_job(tmp_path, tmp_path / "arms" / "LITERATURE_PRIOR")

    manifest, packet, prior = _bundle_inputs(job)
    _install_agent_context(job, manifest, packet, prior)

    assert (job.workspace / "evidence_store.json").is_file()
    assert (
        job.workspace / "evidence_store" / "sources" / "S006" / "parsed.md"
    ).is_file()
    available = _available_context_files(job, manifest, packet, prior)
    mounted = _mounted_context_files(manifest, packet, prior)
    assert "evidence_store.json" in available
    assert "evidence_store/sources/S006/parsed.md" in mounted
    context = _proposal_context(job)
    assert "full_local_evidence_store" in context
    assert "operational_boundary" not in context
    trace = json.loads(_trace_example(job))
    assert trace["contract_version"] == "egab.evidence_use_trace.v7"
    assert trace["selected_expected_utility_at_supplied_prior"] == 0.6
    assert trace["neutral_expected_utility_at_supplied_prior"] == 0.5
    assert trace["neutral_prior_counterfactual"] is not None
    assert trace["would_choose_same_at_p_0_5"] is True
    prompt = render_fixed_prior_prompt(job)
    assert "neutral-prior optimum" in prompt
    assert "not a fixed candidate set or shortlist" in prompt
    assert "may use the same evidence, scientific property, or mechanism" in prompt
    assert "Never manufacture a weaker property-independent foil" in prompt
    assert "must be at least tied for best under the supplied prior" in prompt
    assert "Do not force a probability-driven flip" in prompt
    assert "derives `changed_argmax` only for a strict ordering reversal" in prompt
    assert "complete open hypothesis space" in prompt
    assert "use, modify, or reject" in prompt
    assert "not an implementation success rate" in prompt
    assert "orthogonal task-native opportunities" in prompt
    assert "EU(a) = p * U(a, true) + (1 - p) * U(a, false)" in prompt
    assert "Do not substitute p for implementation reliability" in prompt
    removed = _unmount_proposal_only_context(job.workspace)
    assert "evidence_store.json" in removed
    assert "evidence_store/" in removed


def test_lite_sampled_state_hides_probability_and_keeps_open_generation(
    tmp_path: Path,
) -> None:
    package, evidence = _package(tmp_path / "package")
    reference = _reference_cases()
    reference["evidence_snapshot_sha256"] = canonical_sha256(evidence)
    compiled = compile_reference_class_predictive_prior(reference)
    manifests = generate_egab_lite_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compiled,
        output_root=tmp_path / "arms",
        prior_delivery_mode="sampled_state",
    )
    assert manifests["LITERATURE_PRIOR"]["prompt_profile"] == LITE_STATE_PROMPT_PROFILE
    assert manifests["LITERATURE_PRIOR"]["common_random_numbers"] is True
    assert manifests["UNIFORM_PRIOR"]["common_random_numbers"] is True
    assert manifests["EVIDENCE_ONLY"]["common_random_numbers"] is False

    job = _lite_job(tmp_path, tmp_path / "arms" / "LITERATURE_PRIOR")
    context = json.loads(_proposal_context(job))
    card = context["predictive_state_card"]["content"]
    assert card["conditioning_mode"] == "prior_predictive_state_sample"
    assert "probability_true" not in json.dumps(card)
    assert "common_random_number" not in json.dumps(card)
    assert context["full_local_evidence_store"]["document_count"] == 7
    trace = json.loads(_trace_example(job))
    assert trace["contract_version"] == "egab.evidence_use_trace.v3"
    assert "neutral_prior_counterfactual" not in trace
    assert "selected_expected_utility_at_supplied_prior" not in trace
    prompt = render_fixed_prior_prompt(job)
    assert "controller-sampled advisory state" in prompt
    assert "complete open hypothesis space" in prompt
    assert "neutral-prior optimum" not in prompt


def test_lite_v6_legacy_and_v7_open_counterfactual_derivation(
    tmp_path: Path,
) -> None:
    package, evidence = _package(tmp_path / "package")
    reference = _reference_cases()
    reference["evidence_snapshot_sha256"] = canonical_sha256(evidence)
    compiled = compile_reference_class_predictive_prior(reference)
    generate_egab_lite_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compiled,
        output_root=tmp_path / "arms",
    )
    arm_root = tmp_path / "arms" / "LITERATURE_PRIOR"
    prior = json.loads((arm_root / "task_start_prior.json").read_text())
    packet = json.loads((arm_root / "evidence_packet.json").read_text())
    store = json.loads((arm_root / "evidence_store.json").read_text())
    hypothesis = {
        "contract_version": "egab.scientific_hypothesis.v2",
        "task_id": "lite-fixture",
        "round": 1,
        "hypothesis_id": "H001",
        "statement": "Use a prior-conditioned nonlinear representation.",
        "mechanism": "The representation exposes target-specific interactions.",
        "predicted_direction": "decrease",
        "metric_key": "validation_error",
        "falsification_threshold": 0.01,
        "normalization_scale": 0.1,
        "reference_kind": "incumbent",
        "allowed_edit_surface": ["method.py"],
        "isolation_reason": "Only the representation changes.",
        "operationalization": {
            "estimator_family": "nonlinear estimator",
            "source_attribution_operator": "interaction representation",
            "direction_mapping": "lower validation error is better",
            "implementation_invariants": ["preserve the public data split"],
        },
    }
    trace = {
        "contract_version": "egab.evidence_use_trace.v6",
        "task_id": "lite-fixture",
        "round": 1,
        "arm": "LITERATURE_PRIOR",
        "proposal_space": "open",
        "prior_available": True,
        "prior_read": True,
        "retrieval_available": True,
        "retrieval_read": True,
        "prior_decision": "modified",
        "retrieval_decision": "rejected",
        "property_ids_used": ["P001"],
        "citations": [],
        "generated_hypothesis_id": "H001",
        "predictive_rationale": "The supplied probability changes the action ordering.",
        "falsifying_observation": "No nonlinear gain on public validation.",
        "task_native_comparator": {
            "statement": "Use robust target scaling without nonlinear features.",
            "mechanism": "Scaling addresses task geometry independently of P001.",
            "prior_independence_rationale": "Its value does not rely on whether P001 is true.",
        },
        "selected_expected_utility_at_supplied_prior": 0.64,
        "comparator_expected_utility_at_supplied_prior": 0.58,
        "selected_expected_utility_at_p_0_5": 0.47,
        "comparator_expected_utility_at_p_0_5": 0.56,
        "would_choose_same_at_p_0_5": False,
        "utility_estimate_basis": "Task observables, correctness risk, runtime, and expected metric gain.",
    }

    assert validate_evidence_use_trace(
        trace,
        hypothesis=hypothesis,
        latent_prior=prior,
        retrieval_results=packet,
        task_id="lite-fixture",
        round_index=1,
        arm="LITERATURE_PRIOR",
        local_evidence_store=store,
    ) == []
    assert derive_lite_decision_leverage(trace, prior)["status"] == "changed_argmax"

    v7_trace = copy.deepcopy(trace)
    v7_trace["contract_version"] = "egab.evidence_use_trace.v7"
    comparator = v7_trace.pop("task_native_comparator")
    v7_trace["neutral_prior_counterfactual"] = {
        "statement": comparator["statement"],
        "mechanism": comparator["mechanism"],
        "neutral_optimality_rationale": (
            "This is the posterior-best route when every property probability is 0.5."
        ),
    }
    v7_trace["neutral_expected_utility_at_supplied_prior"] = v7_trace.pop(
        "comparator_expected_utility_at_supplied_prior"
    )
    v7_trace["neutral_expected_utility_at_p_0_5"] = v7_trace.pop(
        "comparator_expected_utility_at_p_0_5"
    )
    assert validate_evidence_use_trace(
        v7_trace,
        hypothesis=hypothesis,
        latent_prior=prior,
        retrieval_results=packet,
        task_id="lite-fixture",
        round_index=1,
        arm="LITERATURE_PRIOR",
        local_evidence_store=store,
    ) == []
    assert derive_lite_decision_leverage(v7_trace, prior)["status"] == "changed_argmax"

    same_optimum = copy.deepcopy(v7_trace)
    same_optimum["neutral_prior_counterfactual"]["statement"] = hypothesis["statement"]
    same_optimum["neutral_prior_counterfactual"]["mechanism"] = hypothesis["mechanism"]
    same_optimum["selected_expected_utility_at_supplied_prior"] = 0.64
    same_optimum["neutral_expected_utility_at_supplied_prior"] = 0.64
    same_optimum["selected_expected_utility_at_p_0_5"] = 0.60
    same_optimum["neutral_expected_utility_at_p_0_5"] = 0.60
    same_optimum["would_choose_same_at_p_0_5"] = True
    assert validate_evidence_use_trace(
        same_optimum,
        hypothesis=hypothesis,
        latent_prior=prior,
        retrieval_results=packet,
        task_id="lite-fixture",
        round_index=1,
        arm="LITERATURE_PRIOR",
        local_evidence_store=store,
    ) == []
    assert (
        derive_lite_decision_leverage(same_optimum, prior)["status"]
        == "no_decision_leverage"
    )

    false_claim = copy.deepcopy(trace)
    false_claim["would_choose_same_at_p_0_5"] = True
    errors = validate_evidence_use_trace(
        false_claim,
        hypothesis=hypothesis,
        latent_prior=prior,
        retrieval_results=packet,
        task_id="lite-fixture",
        round_index=1,
        arm="LITERATURE_PRIOR",
        local_evidence_store=store,
    )
    assert "EGAB-Lite neutral-prior choice claim contradicts utility ordering" in errors

    dominated = copy.deepcopy(trace)
    dominated["selected_expected_utility_at_supplied_prior"] = 0.57
    errors = validate_evidence_use_trace(
        dominated,
        hypothesis=hypothesis,
        latent_prior=prior,
        retrieval_results=packet,
        task_id="lite-fixture",
        round_index=1,
        arm="LITERATURE_PRIOR",
        local_evidence_store=store,
    )
    assert "EGAB-Lite selected hypothesis must beat its comparator under the supplied prior" in errors

    rejected_flip = copy.deepcopy(trace)
    rejected_flip["prior_decision"] = "rejected"
    rejected_flip["property_ids_used"] = []
    errors = validate_evidence_use_trace(
        rejected_flip,
        hypothesis=hypothesis,
        latent_prior=prior,
        retrieval_results=packet,
        task_id="lite-fixture",
        round_index=1,
        arm="LITERATURE_PRIOR",
        local_evidence_store=store,
    )
    assert "EGAB-Lite changed argmax requires material prior use" in errors


@pytest.mark.parametrize("arm", ["NATIVE", "EVIDENCE_ONLY"])
def test_lite_no_prior_prompt_requires_null_counterfactuals(
    tmp_path: Path,
    arm: str,
) -> None:
    package, evidence = _package(tmp_path / "package")
    reference = _reference_cases()
    reference["evidence_snapshot_sha256"] = canonical_sha256(evidence)
    compiled = compile_reference_class_predictive_prior(reference)
    generate_egab_lite_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compiled,
        output_root=tmp_path / "arms",
    )
    job = _lite_job(tmp_path, tmp_path / "arms" / arm)

    trace = json.loads(_trace_example(job))
    assert trace["neutral_prior_counterfactual"] is None
    assert trace["selected_expected_utility_at_supplied_prior"] is None
    assert trace["neutral_expected_utility_at_p_0_5"] is None
    assert trace["would_choose_same_at_p_0_5"] is None
    assert trace["utility_estimate_basis"] is None
    prompt = render_fixed_prior_prompt(job)
    assert (
        "Keep `neutral_prior_counterfactual`, all four expected-utility fields, "
        "`would_choose_same_at_p_0_5`, and `utility_estimate_basis` exactly `null`"
        in prompt
    )
    assert "neutral-prior optimum may use" not in prompt


@pytest.mark.parametrize("arm", ["NATIVE", "EVIDENCE_ONLY"])
def test_lite_no_prior_counterfactuals_are_normalized_before_validation(
    tmp_path: Path,
    arm: str,
) -> None:
    package, evidence = _package(tmp_path / "package")
    reference = _reference_cases()
    reference["evidence_snapshot_sha256"] = canonical_sha256(evidence)
    compiled = compile_reference_class_predictive_prior(reference)
    generate_egab_lite_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compiled,
        output_root=tmp_path / "arms",
    )
    job = _lite_job(tmp_path, tmp_path / "arms" / arm)
    manifest, _, prior = _bundle_inputs(job)
    assert prior is None
    trace = json.loads(_trace_example(job))
    trace.update(
        {
            "neutral_prior_counterfactual": {
                "statement": "A neutral-prior optimum.",
                "mechanism": "A neutral mechanism.",
                "neutral_optimality_rationale": "It is best at p=0.5.",
            },
            "selected_expected_utility_at_supplied_prior": 0.72,
            "neutral_expected_utility_at_supplied_prior": 0.34,
            "selected_expected_utility_at_p_0_5": 0.65,
            "neutral_expected_utility_at_p_0_5": 0.55,
            "would_choose_same_at_p_0_5": True,
            "utility_estimate_basis": "A nonempty basis.",
        }
    )
    atomic_write_json(job.workspace / "evidence_use_trace.json", trace)

    audit = _normalize_lite_no_prior_counterfactuals(
        job.workspace,
        manifest=manifest,
        prior=prior,
    )

    normalized = json.loads(
        (job.workspace / "evidence_use_trace.json").read_text(encoding="utf-8")
    )
    assert audit["applied"] is True
    assert audit["fields"] == list(
        (
            "neutral_prior_counterfactual",
            "selected_expected_utility_at_supplied_prior",
            "neutral_expected_utility_at_supplied_prior",
            "selected_expected_utility_at_p_0_5",
            "neutral_expected_utility_at_p_0_5",
            "would_choose_same_at_p_0_5",
            "utility_estimate_basis",
        )
    )
    assert audit["raw_sha256"] is not None
    assert all(
        normalized[field] is None
        for field in (
            "neutral_prior_counterfactual",
            "selected_expected_utility_at_supplied_prior",
            "neutral_expected_utility_at_supplied_prior",
            "selected_expected_utility_at_p_0_5",
            "neutral_expected_utility_at_p_0_5",
            "would_choose_same_at_p_0_5",
            "utility_estimate_basis",
        )
    )


def test_lite_trace_can_reject_the_prior_without_becoming_a_gate(
    tmp_path: Path,
) -> None:
    package, evidence = _package(tmp_path / "package")
    reference = _reference_cases()
    reference["evidence_snapshot_sha256"] = canonical_sha256(evidence)
    compiled = compile_reference_class_predictive_prior(reference)
    generate_egab_lite_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compiled,
        output_root=tmp_path / "arms",
    )
    arm_root = tmp_path / "arms" / "LITERATURE_PRIOR"
    prior = json.loads((arm_root / "task_start_prior.json").read_text())
    packet = json.loads((arm_root / "evidence_packet.json").read_text())
    store = json.loads((arm_root / "evidence_store.json").read_text())
    hypothesis = {
        "contract_version": "egab.scientific_hypothesis.v2",
        "task_id": "lite-fixture",
        "round": 1,
        "hypothesis_id": "H001",
        "statement": "Test one task-native intervention.",
        "mechanism": "The intervention changes one measurable mechanism.",
        "predicted_direction": "decrease",
        "metric_key": "validation_error",
        "falsification_threshold": 0.01,
        "normalization_scale": 0.1,
        "reference_kind": "incumbent",
        "allowed_edit_surface": ["method.py"],
        "isolation_reason": "Only one mechanism changes.",
        "operationalization": {
            "estimator_family": "task-native estimator",
            "source_attribution_operator": "task-native operator",
            "direction_mapping": "lower validation error is better",
            "implementation_invariants": ["preserve the public data split"],
        },
    }
    trace = {
        "contract_version": "egab.evidence_use_trace.v5",
        "task_id": "lite-fixture",
        "round": 1,
        "arm": "LITERATURE_PRIOR",
        "proposal_space": "open",
        "prior_available": True,
        "prior_read": True,
        "retrieval_available": True,
        "retrieval_read": True,
        "prior_decision": "rejected",
        "retrieval_decision": "rejected",
        "property_ids_used": [],
        "citations": [],
        "generated_hypothesis_id": "H001",
        "predictive_rationale": "The property did not change the task-native decision.",
        "falsifying_observation": "A positive held-out gain would reverse this judgment.",
        "expected_utility_if_true": 0.55,
        "expected_utility_if_false": 0.50,
        "would_choose_same_at_p_0_5": True,
    }

    assert validate_evidence_use_trace(
        trace,
        hypothesis=hypothesis,
        latent_prior=prior,
        retrieval_results=packet,
        task_id="lite-fixture",
        round_index=1,
        arm="LITERATURE_PRIOR",
        local_evidence_store=store,
    ) == []
    invalid = copy.deepcopy(trace)
    invalid["expected_utility_if_true"] = 1.1
    assert any(
        "normalized utility" in error
        for error in validate_evidence_use_trace(
            invalid,
            hypothesis=hypothesis,
            latent_prior=prior,
            retrieval_results=packet,
            task_id="lite-fixture",
            round_index=1,
            arm="LITERATURE_PRIOR",
            local_evidence_store=store,
        )
    )


def test_lite_finalizer_builds_the_three_arm_paper_profile(tmp_path: Path) -> None:
    package, evidence = _package(tmp_path / "package")
    reference = _reference_cases()
    reference["evidence_snapshot_sha256"] = canonical_sha256(evidence)
    reference_path = tmp_path / "reference_cases.json"
    _, audit = _freeze_conditioned_prior(package, reference, reference_path)

    decision = finalize_egab_lite(
        package_root=package,
        reference_cases_path=reference_path,
        output_root=tmp_path / "finalized",
    )

    assert decision["status"] == "admitted"
    assert decision["contract_version"] == "egab.egab_lite_finalization.v2"
    assert decision["prior_delivery_mode"] == "direct_probability"
    assert decision["task_conditioning_audit_sha256"] == canonical_sha256(audit)
    frozen_reference = json.loads(reference_path.read_text(encoding="utf-8"))
    assert decision["reference_cases_sha256"] == canonical_sha256(frozen_reference)
    assert decision["arms"] == list((
        "NATIVE",
        "EVIDENCE_ONLY",
        "LITERATURE_PRIOR",
    ))
    assert (tmp_path / "finalized" / "arms" / "LITERATURE_PRIOR" / "arm_manifest.json").is_file()
    manifest = json.loads(
        (
            tmp_path
            / "finalized"
            / "arms"
            / "LITERATURE_PRIOR"
            / "arm_manifest.json"
        ).read_text(encoding="utf-8")
    )
    assert manifest["prompt_profile"] == LITE_DIRECT_PROMPT_PROFILE
    assert manifest["common_random_numbers"] is False
    assert (tmp_path / "finalized" / "arms" / "_controller" / "prior_calibration_report.json").is_file()
    cli_text = (Path(__file__).resolve().parents[1] / "egab.py").read_text(
        encoding="utf-8"
    )
    assert '"predictive-prior-lite": "scripts/finalize_egab_lite.py"' in cli_text
    assert '"egab-lite-source-audit": "scripts/egab_lite_source_independence.py"' in cli_text
    assert '"egab-lite-admit": "scripts/egab_lite_task_admission.py"' in cli_text
    assert '"egab-lite-analyze": "scripts/analyze_egab_lite_experiment.py"' in cli_text


def test_lite_finalizer_rejects_one_sided_reference_outcomes(
    tmp_path: Path,
) -> None:
    package, evidence = _package(tmp_path / "package")
    reference = _reference_cases()
    reference["evidence_snapshot_sha256"] = canonical_sha256(evidence)
    for case in reference["factors"][0]["cases"]:
        case["state"] = "true"
    reference_path = tmp_path / "reference_cases.json"
    _freeze_conditioned_prior(package, reference, reference_path)

    decision = finalize_egab_lite(
        package_root=package,
        reference_cases_path=reference_path,
        output_root=tmp_path / "finalized",
    )

    assert decision["status"] == "rejected"
    assert "reference_outcomes_lack_state_coverage" in decision["reason_codes"]
    assert decision["treatment_arms_generated"] is False


def test_lite_cohort_finalizer_requires_the_package_task_binding(
    tmp_path: Path,
) -> None:
    package, _ = _package(tmp_path / "package")
    cohort = tmp_path / "cohort"
    cohort.mkdir()
    atomic_write_json(
        cohort / "REFERENCE_BRIDGE_DECISION.json",
        {"status": "admitted", "task_contract_sha256": "0" * 64},
    )

    with pytest.raises(ValueError, match="does not bind the package task contract"):
        finalize_egab_lite(
            package_root=package,
            reference_cases_path=None,
            cohort_root=cohort,
            output_root=tmp_path / "finalized",
        )


def test_lite_cohort_finalizer_recomputes_source_independence(
    tmp_path: Path,
) -> None:
    package, evidence = _package(tmp_path / "package")
    reference = _reference_cases()
    reference["evidence_snapshot_sha256"] = canonical_sha256(evidence)
    reference_path = tmp_path / "reference_cases.json"
    prior, conditioning = _freeze_conditioned_prior(
        package, reference, reference_path
    )
    matched = json.loads(reference_path.read_text(encoding="utf-8"))
    source_manifest = {
        "contract_version": "egab.source_family_manifest.v1",
        "task_id": "lite-fixture",
        "evidence_scope": "external_task_relevant",
        "target_source_ids": ["TARGET"],
        "sources": [
            {
                "source_id": f"S{index:03d}",
                "source_cluster_id": f"cluster-{index}",
                "source_family_id": f"family-{index}",
                "external_task_relevant": True,
            }
            for index in range(1, 6)
        ],
    }
    source_audit = build_lite_source_independence_audit(
        reference_cases=matched,
        source_family_manifest=source_manifest,
    )
    source_audit["independent_source_family_count"] = 999
    cohort = tmp_path / "cohort"
    cohort.mkdir()
    atomic_write_json(cohort / "reference_class_cases.json", matched)
    atomic_write_json(cohort / "predictive_prior.json", prior)
    atomic_write_json(cohort / "task_conditioning_audit.json", conditioning)
    atomic_write_json(cohort / "source_family_manifest.json", source_manifest)
    atomic_write_json(cohort / "source_independence_audit.json", source_audit)
    task_contract = json.loads(
        (package / "task_contract.json").read_text(encoding="utf-8")
    )
    atomic_write_json(
        cohort / "REFERENCE_BRIDGE_DECISION.json",
        {
            "status": "admitted",
            "task_contract_sha256": canonical_sha256(task_contract),
            "reference_cases_sha256": canonical_sha256(matched),
            "predictive_prior_sha256": canonical_sha256(prior),
            "source_independence_audit_sha256": canonical_sha256(source_audit),
        },
    )

    with pytest.raises(ValueError, match="does not recompute"):
        finalize_egab_lite(
            package_root=package,
            reference_cases_path=None,
            cohort_root=cohort,
            output_root=tmp_path / "finalized",
        )


def test_lite_finalizer_rejects_prior_that_is_worse_than_uniform_out_of_sample(
    tmp_path: Path,
) -> None:
    package, evidence = _package(tmp_path / "package")
    reference = _reference_cases()
    reference["factors"][0]["cases"].append(
        {
            "case_id": "C006",
            "state": "false",
            "source_id": "S006",
            "source_cluster_id": "cluster-6",
            "evidence_id": "E006",
            "context_match": True,
            "explicit_support": True,
            "locator": {"artifact": "parsed.md"},
        }
    )
    reference["evidence_snapshot_sha256"] = canonical_sha256(evidence)
    reference_path = tmp_path / "reference_cases.json"
    _freeze_conditioned_prior(package, reference, reference_path)

    decision = finalize_egab_lite(
        package_root=package,
        reference_cases_path=reference_path,
        output_root=tmp_path / "finalized",
    )

    assert decision["status"] == "rejected"
    assert "task_conditioned_prior_abstained" in decision["reason_codes"]
    assert "loo_brier_not_better_than_uniform" in decision["reason_codes"]
    assert "loo_log_loss_not_better_than_uniform" in decision["reason_codes"]
    assert decision["treatment_arms_generated"] is False
    assert not (tmp_path / "finalized" / "arms").exists()


def test_lite_finalizer_rejects_missing_task_conditioning_audit(
    tmp_path: Path,
) -> None:
    package, evidence = _package(tmp_path / "package")
    reference = _reference_cases()
    reference["evidence_snapshot_sha256"] = canonical_sha256(evidence)
    reference_path = tmp_path / "reference_cases.json"
    atomic_write_json(reference_path, reference)
    atomic_write_json(
        package / "predictive_prior.json",
        compile_reference_class_predictive_prior(reference),
    )

    with pytest.raises(FileNotFoundError):
        finalize_egab_lite(
            package_root=package,
            reference_cases_path=reference_path,
            output_root=tmp_path / "finalized",
        )


def test_lite_finalizer_writes_rejection_for_zero_matched_cases(
    tmp_path: Path,
) -> None:
    package, evidence = _package(tmp_path / "package")
    reference = _reference_cases()
    reference["evidence_snapshot_sha256"] = canonical_sha256(evidence)
    case_ids = {
        str(case["case_id"])
        for factor in reference["factors"]
        for case in factor["cases"]
    }
    matched, prior, audit = compile_task_conditioned_prior(
        reference,
        case_contexts={case_id: {"domain": "different"} for case_id in case_ids},
        required_context_fields=["domain"],
        factor_scope_context_fields={"P001": ["domain"]},
        target_context_public_only=True,
        matching_rule_frozen_before_target_outcomes=True,
        target_outcomes_seen=False,
        treatment_outcomes_seen=False,
    )
    reference_path = tmp_path / "reference_cases.json"
    atomic_write_json(reference_path, matched)
    atomic_write_json(package / "predictive_prior.json", prior)
    atomic_write_json(package / "task_conditioning_audit.json", audit)

    decision = finalize_egab_lite(
        package_root=package,
        reference_cases_path=reference_path,
        output_root=tmp_path / "finalized",
    )

    assert decision["status"] == "rejected"
    assert "task_conditioned_prior_abstained" in decision["reason_codes"]
    assert decision["treatment_arms_generated"] is False
    assert (tmp_path / "finalized" / "FINALIZATION_DECISION.json").is_file()


def test_lite_canary_freezes_nine_independent_audited_cells(
    tmp_path: Path,
) -> None:
    package, evidence = _package(tmp_path / "package")
    reference = _reference_cases()
    reference["evidence_snapshot_sha256"] = canonical_sha256(evidence)
    compiled = compile_reference_class_predictive_prior(reference)
    generate_egab_lite_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compiled,
        output_root=tmp_path / "arms",
    )
    reference_sha256 = canonical_sha256(reference)
    admission = build_egab_lite_task_admission(
        prior_finalization={
            "task_id": "lite-fixture",
            "status": "admitted",
            "reference_cases_sha256": reference_sha256,
            "proposal_space": "open",
            "prior_timing": "task_start_frozen",
            "online_prior_update": False,
        },
        source_independence_audit={
            "task_id": "lite-fixture",
            "reference_cases_sha256": reference_sha256,
            "target_leakage_detected": False,
            "independent_source_family_count": 5,
            "evidence_scope": "external_task_relevant",
            "positive_efficacy_eligible": True,
        },
        native_screen={
            "task_id": "lite-fixture",
            "status": "passed",
            "native_headroom_valid": True,
            "round1_meaningful_progress": True,
            "saturated_by_round1": False,
            "round1_runtime_within_budget": True,
            "round1_owner_endpoint_valid": True,
            "round1_hidden_feedback_revealed_to_agent": False,
            "treatment_outcomes_seen": False,
        },
    )
    admission_path = tmp_path / "TASK_ADMISSION.json"
    atomic_write_json(admission_path, admission)

    protocol = build_egab_lite_canary(
        arms_root=tmp_path / "arms",
        task_admission_path=admission_path,
        framework="deepscientist",
        randomization_seed=20260731,
        output_path=tmp_path / "CANARY_PROTOCOL.json",
    )

    assert protocol["status"] == "ready"
    assert protocol["treatment_separation_audit"]["status"] == "passed"
    assert protocol["design"]["arm_count"] == 3
    assert protocol["design"]["replicate_count"] == 3
    assert protocol["design"]["round_count"] == 1
    assert protocol["design"]["scheduled_model_calls_per_cell"] == 2
    assert protocol["design"]["metric_blind_repair_calls_per_cell_max"] == 0
    assert protocol["design"]["maximum_model_calls_per_cell"] == 2
    assert protocol["design"]["realized_model_calls_reported"] is True
    assert protocol["design"]["invalid_public_candidate_policy"] == (
        "restore_frozen_incumbent_zero_public_utility_without_repair"
    )
    assert protocol["design"]["agent_or_evaluator_failure_policy"] == (
        "abort_complete_block_without_selective_omission"
    )
    assert protocol["execution_binding"]["protocol_is_directly_executable"] is False
    assert protocol["task_admission_audit"]["status"] == "passed"
    assert protocol["design"]["model_calls"] == "independent"
    assert protocol["design"]["paired_model_seeds"] is False
    assert protocol["design"]["common_random_numbers"] is False
    assert len(protocol["cells"]) == 9
    for replicate_id in ("r01", "r02", "r03"):
        cells = [
            row for row in protocol["cells"] if row["replicate_id"] == replicate_id
        ]
        assert {row["arm"] for row in cells} == set(protocol["arms"])
        assert all(row["task_id"] == "lite-fixture" for row in cells)
        assert all(row["round"] == 1 for row in cells)
        assert all(row["round_budget"] == 1 for row in cells)
        assert all(row["model_sampling_seed"] is None for row in cells)
        assert len({row["startup_seed"] for row in cells}) == 1
        assert all(row["phase"] == "development" for row in cells)
        assert not any(row["counted"] for row in cells)
    assert (tmp_path / "CANARY_PROTOCOL.json").is_file()


def test_lite_canary_blocks_an_admission_for_different_reference_cases(
    tmp_path: Path,
) -> None:
    package, evidence = _package(tmp_path / "package")
    reference = _reference_cases()
    reference["evidence_snapshot_sha256"] = canonical_sha256(evidence)
    generate_egab_lite_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compile_reference_class_predictive_prior(reference),
        output_root=tmp_path / "arms",
    )
    admission_path = tmp_path / "TASK_ADMISSION.json"
    atomic_write_json(
        admission_path,
        {
            "contract_version": "egab.egab_lite_task_admission.v4",
            "task_id": "lite-fixture",
            "reference_cases_sha256": "f" * 64,
            "input_artifact_sha256": {
                "prior_finalization": "a" * 64,
                "source_independence_audit": "b" * 64,
                "native_screen": "c" * 64,
                "open_action_audit": None,
            },
            "status": "admitted",
            "selection_basis": "treatment_blind_pre_endpoint",
            "open_action_audit_used_for_selection": False,
            "positive_efficacy_campaign_permitted": True,
        },
    )

    protocol = build_egab_lite_canary(
        arms_root=tmp_path / "arms",
        task_admission_path=admission_path,
        framework="deepscientist",
        randomization_seed=20260731,
        output_path=tmp_path / "CANARY_PROTOCOL.json",
    )

    assert protocol["status"] == "blocked"
    assert protocol["task_admission_audit"]["findings"] == [
        "task_admission_arm_reference_cases_mismatch"
    ]
    assert all(row["status"] == "blocked" for row in protocol["cells"])


def test_lite_validators_report_malformed_payloads_without_raising() -> None:
    incomplete_manifest = {"contract_version": LITE_ARM_CONTRACT}
    assert validate_egab_lite_arm_manifest(incomplete_manifest)

    reference = _reference_cases()
    card = build_lite_predictive_prior_card(
        compile_reference_class_predictive_prior(reference),
        reference,
        probability_mode="literature",
    )
    card["properties"][0]["scope_conditions"] = 1
    assert validate_lite_predictive_prior_card(card)
    card["probability_mode"] = {}
    assert validate_lite_predictive_prior_card(card)

    report = build_lite_calibration_report(reference)
    report["properties"][0]["true_count"] = "invalid"
    assert validate_lite_calibration_report(report)

    report = build_lite_calibration_report(reference)
    report["properties"][0]["source_cluster_count"] = True
    report["aggregate"]["observation_count"] = "invalid"
    assert validate_lite_calibration_report(report)

    report = build_lite_calibration_report(reference)
    del report["aggregate"]["log_loss"]
    assert validate_lite_calibration_report(report)


def test_lite_calibration_validator_checks_internal_count_consistency() -> None:
    report = build_lite_calibration_report(_reference_cases())
    report["aggregate"]["observation_count"] += 1

    errors = validate_lite_calibration_report(report)

    assert "EGAB-Lite calibration aggregate observation count mismatch" in errors


def test_lite_arm_validator_binds_roles_components_and_file_rows(
    tmp_path: Path,
) -> None:
    package, evidence = _package(tmp_path / "package")
    reference = _reference_cases()
    reference["evidence_snapshot_sha256"] = canonical_sha256(evidence)
    manifests = generate_egab_lite_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compile_reference_class_predictive_prior(reference),
        output_root=tmp_path / "arms",
    )
    manifest = copy.deepcopy(manifests["LITERATURE_PRIOR"])
    manifest["control_role"] = "native_agent_reference"
    manifest["intervention_components"]["probability"] = False
    manifest["files"][0]["path"] = "../outside.json"

    errors = validate_egab_lite_arm_manifest(manifest)

    assert "EGAB-Lite control role is inconsistent" in errors
    assert "EGAB-Lite intervention components are inconsistent" in errors
    assert "EGAB-Lite file manifest path must be relative POSIX" in errors
