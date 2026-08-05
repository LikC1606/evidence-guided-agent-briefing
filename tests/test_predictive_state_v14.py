from __future__ import annotations

import hashlib
import json
from pathlib import Path

from scripts.generate_predictive_prior_arms import (
    PREDICTIVE_STATE_ARM_CONTRACT,
    generate_predictive_prior_v14_arms,
    validate_predictive_state_arm_manifest,
)
from scripts.reference_class_predictive_prior import (
    compile_reference_class_predictive_prior,
)
from scripts.run_fixed_prior_agent_round import (
    IMPLEMENTATION_STAGE,
    IMPLEMENTATION_TRACE_CONTRACT,
    IMPLEMENTATION_TRACE_NAME,
    PREDICTIVE_STATE_AUDIT_NAME,
    PREDICTIVE_STATE_CARD_NAME,
    PREDICTIVE_STATE_CONDITIONING_MODE,
    PROPOSAL_STAGE,
    StageInvocationResult,
    _condition_evidence_packet,
    _install_agent_context,
    _operational_prior_invariant_errors,
    audit_fixed_prior_tool_calls,
    render_fixed_prior_prompt,
    run_fixed_prior_agent_round,
)
from scripts.startup_belief import (
    PREDICTIVE_STATE_AUDIT_CONTRACT,
    PREDICTIVE_STATE_CARD_CONTRACT,
    sample_predictive_state,
    validate_predictive_state_audit,
    validate_predictive_state_card,
)
from scripts.task_prior_contracts import atomic_write_json
from test_fixed_prior_agent_round import _job, _tool_event
from test_generate_predictive_prior_arms import _headroom, _package, _reference


def _v14_bundles(root: Path) -> tuple[Path, dict[str, object]]:
    package, evidence = _package(root / "predictive-package")
    reference = _reference(evidence)
    compiled = compile_reference_class_predictive_prior(reference)
    output = root / "predictive-v14-arms"
    generate_predictive_prior_v14_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compiled,
        headroom_audit=_headroom(),
        output_root=output,
    )
    return output, compiled


def _operational_v14_bundles(root: Path) -> Path:
    package, evidence = _package(root / "predictive-package")
    reference = _reference(evidence)
    reference["factors"][0]["operational_boundary"] = {
        "supported_structure": ["target-wise conditional prediction"],
        "required_invariants": ["preserve directed source attribution"],
        "unsupported_substitutions": ["unjustified residual direction proxy"],
    }
    compiled = compile_reference_class_predictive_prior(reference)
    output = root / "predictive-v14-arms"
    generate_predictive_prior_v14_arms(
        package_root=package,
        reference_cases=reference,
        compiled_prior=compiled,
        headroom_audit=_headroom(),
        output_root=output,
    )
    return output


def test_v14_operational_boundary_requires_an_executable_hypothesis_contract(
    tmp_path: Path,
) -> None:
    bundles = _operational_v14_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)

    prompt = render_fixed_prior_prompt(job)

    assert '"contract_version": "egab.scientific_hypothesis.v2"' in prompt
    assert '"operationalization"' in prompt
    assert '"estimator_family"' in prompt
    assert '"source_attribution_operator"' in prompt
    assert '"direction_mapping"' in prompt
    assert "copy every `required_invariants` string exactly" in prompt


def test_used_operational_factor_must_freeze_its_required_invariants() -> None:
    prior = {
        "factors": [
            {
                "factor_id": "P001",
                "operational_boundary": {
                    "required_invariants": ["preserve directed source attribution"]
                },
            }
        ]
    }
    hypothesis = {
        "contract_version": "egab.scientific_hypothesis.v2",
        "operationalization": {"implementation_invariants": ["some other invariant"]},
    }
    trace = {"prior_decision": "used", "property_ids_used": ["P001"]}

    assert _operational_prior_invariant_errors(hypothesis, trace, prior) == [
        "scientific hypothesis missing required operational invariant for P001: "
        "preserve directed source attribution"
    ]
    hypothesis["operationalization"]["implementation_invariants"] = [
        "preserve directed source attribution"
    ]
    assert _operational_prior_invariant_errors(hypothesis, trace, prior) == []

    trace = {"prior_decision": "rejected", "property_ids_used": []}
    hypothesis["operationalization"]["implementation_invariants"] = []
    assert _operational_prior_invariant_errors(hypothesis, trace, prior) == []


def test_v14_common_random_numbers_make_probability_causally_identifiable(
    tmp_path: Path,
) -> None:
    bundles, _ = _v14_bundles(tmp_path)
    uniform_prior = json.loads(
        (bundles / "UNIFORM_PRIOR" / "task_start_prior.json").read_text()
    )
    literature_prior = json.loads(
        (bundles / "LITERATURE_PRIOR" / "task_start_prior.json").read_text()
    )

    uniform_card, uniform_audit = sample_predictive_state(
        task_id="fixture-task", seed=0, predictive_prior=uniform_prior
    )
    literature_card, literature_audit = sample_predictive_state(
        task_id="fixture-task", seed=0, predictive_prior=literature_prior
    )

    assert [row["common_random_number"] for row in uniform_audit["factors"]] == [
        row["common_random_number"] for row in literature_audit["factors"]
    ]
    assert [row["draw_sha256"] for row in uniform_audit["factors"]] == [
        row["draw_sha256"] for row in literature_audit["factors"]
    ]
    assert uniform_card["factors"][0]["sampled_state"] == "false"
    assert literature_card["factors"][0]["sampled_state"] == "true"
    assert validate_predictive_state_card(uniform_card) == []
    assert validate_predictive_state_audit(
        literature_audit, state_card=literature_card
    ) == []

    public_text = json.dumps(literature_card, sort_keys=True)
    for forbidden in (
        "probability_true",
        "probability_false",
        "common_random_number",
        "draw_sha256",
        '"seed"',
        '"arm"',
    ):
        assert forbidden not in public_text


def test_v14_arm_manifest_is_explicit_and_does_not_replace_v13(tmp_path: Path) -> None:
    bundles, _ = _v14_bundles(tmp_path)
    manifests = {
        arm.name: json.loads((arm / "arm_manifest.json").read_text())
        for arm in bundles.iterdir()
    }

    assert all(
        manifest["contract_version"] == PREDICTIVE_STATE_ARM_CONTRACT
        for manifest in manifests.values()
    )
    assert all(
        validate_predictive_state_arm_manifest(manifest) == []
        for manifest in manifests.values()
    )
    assert manifests["LITERATURE_PRIOR"]["prior_delivery_mode"] == (
        "controller_private_probability_to_agent_state_sample"
    )
    assert manifests["LITERATURE_PRIOR"]["startup_sampler_contract"] == (
        PREDICTIVE_STATE_AUDIT_CONTRACT
    )
    assert manifests["LITERATURE_PRIOR"]["agent_state_card_contract"] == (
        PREDICTIVE_STATE_CARD_CONTRACT
    )
    assert manifests["NATIVE"]["prior_delivery_mode"] == "none"
    packet = json.loads(
        (bundles / "LITERATURE_PRIOR" / "evidence_packet.json").read_text()
    )
    assert len(packet["results"]) == 4
    assert {row["query_id"] for row in packet["results"]} == {
        "E001",
        "E005",
        "E006",
        "E007",
    }
    assert {
        (row["factor_id"], row["sampled_state"])
        for row in packet["results"]
    } == {
        ("P001", "true"),
        ("P001", "false"),
        ("P002", "true"),
        ("P002", "false"),
    }
    assert (
        (bundles / "LITERATURE_PRIOR" / "evidence_packet.json").read_bytes()
        == (bundles / "UNIFORM_PRIOR" / "evidence_packet.json").read_bytes()
        == (bundles / "EVIDENCE_ONLY" / "evidence_packet.json").read_bytes()
    )


def _conditional_packet() -> dict[str, object]:
    return {
        "contract_version": "egab.evidence_retrieval_results.v1",
        "task_id": "fixture-task",
        "round": 0,
        "top_k": 1,
        "results": [
            {"query_id": "E000", "hits": []},
            {
                "query_id": "E001",
                "factor_id": "P001",
                "sampled_state": "true",
                "hits": [],
            },
            {
                "query_id": "E007",
                "factor_id": "P001",
                "sampled_state": "false",
                "hits": [],
            },
        ],
    }


def _state_card(state: str) -> dict[str, object]:
    return {
        "contract_version": PREDICTIVE_STATE_CARD_CONTRACT,
        "task_id": "fixture-task",
        "conditioning_mode": PREDICTIVE_STATE_CONDITIONING_MODE,
        "factor_count": 1,
        "factors": [{"factor_id": "P001", "sampled_state": state}],
    }


def test_v14_state_conditioning_retains_true_and_unconditioned_evidence() -> None:
    conditioned = _condition_evidence_packet(_conditional_packet(), _state_card("true"))

    assert [row["query_id"] for row in conditioned["results"]] == ["E000", "E001"]


def test_v14_state_conditioning_retains_false_and_unconditioned_evidence() -> None:
    conditioned = _condition_evidence_packet(_conditional_packet(), _state_card("false"))

    assert [row["query_id"] for row in conditioned["results"]] == ["E000", "E007"]


def test_v14_state_conditioning_preserves_legacy_unconditioned_packets() -> None:
    packet = _conditional_packet()
    packet["results"] = [packet["results"][0]]

    assert _condition_evidence_packet(packet, _state_card("true")) == packet
    assert _condition_evidence_packet(packet, _state_card("false")) == packet


def test_v14_context_installer_serializes_transformed_packet(tmp_path: Path) -> None:
    bundles, _ = _v14_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    manifest = json.loads((job.treatment_bundle / "arm_manifest.json").read_text())
    transformed = _conditional_packet()
    transformed["results"] = [transformed["results"][1]]

    _install_agent_context(job, manifest, transformed, None)

    installed = json.loads((job.workspace / "evidence_packet.json").read_text())
    assert installed == transformed


def _write_v14_stage(workspace: Path) -> None:
    if (workspace / IMPLEMENTATION_TRACE_NAME).is_file():
        assert not (workspace / PREDICTIVE_STATE_CARD_NAME).exists()
        assert not (workspace / "task_start_prior.json").exists()
        hypothesis_path = workspace / "scientific_hypothesis.json"
        hypothesis = json.loads(hypothesis_path.read_text())
        atomic_write_json(
            workspace / IMPLEMENTATION_TRACE_NAME,
            {
                "contract_version": IMPLEMENTATION_TRACE_CONTRACT,
                "task_id": "fixture-task",
                "round": hypothesis["round"],
                "hypothesis_id": hypothesis["hypothesis_id"],
                "hypothesis_sha256": hashlib.sha256(
                    hypothesis_path.read_bytes()
                ).hexdigest(),
                "mechanism_preserved": True,
                "implementation_summary": "Implemented the frozen open hypothesis.",
            },
        )
        (workspace / "method.py").write_text("VALUE = 2\n", encoding="utf-8")
        (workspace / "round_ledger.md").write_text("# V14 round\n", encoding="utf-8")
        return

    assert not (workspace / "task_start_prior.json").exists()
    state_card = json.loads((workspace / PREDICTIVE_STATE_CARD_NAME).read_text())
    assert validate_predictive_state_card(state_card) == []
    packet = json.loads((workspace / "evidence_packet.json").read_text())
    feedback = json.loads((workspace / "public_feedback.json").read_text())
    factor = state_card["factors"][0]
    result = packet["results"][0]
    hit = result["hits"][0]
    hypothesis = {
        "contract_version": "egab.scientific_hypothesis.v1",
        "task_id": "fixture-task",
        "round": feedback["round"],
        "hypothesis_id": "H-V14-001",
        "statement": "The sampled task state supports a falsifiable representation change.",
        "mechanism": "The representation targets the sampled observable prediction.",
        "predicted_direction": "decrease",
        "metric_key": "validation_error",
        "falsification_threshold": 0.01,
        "normalization_scale": 0.1,
        "reference_kind": "incumbent",
        "allowed_edit_surface": ["method.py"],
        "isolation_reason": "One mechanism is generated from the open program space.",
    }
    trace = {
        "contract_version": "egab.evidence_use_trace.v3",
        "task_id": "fixture-task",
        "round": feedback["round"],
        "arm": "LITERATURE_PRIOR",
        "proposal_space": "open",
        "prior_available": True,
        "prior_read": True,
        "retrieval_available": True,
        "retrieval_read": True,
        "prior_decision": "used",
        "retrieval_decision": "used",
        "property_ids_used": [factor["factor_id"]],
        "citations": [
            {
                "query_id": result["query_id"],
                "document_id": hit["document_id"],
                "source_id": hit["source_id"],
                "path": hit["path"],
                "locator": hit["locator"],
                "usage": "supported",
                "influence": "The excerpt grounds the state semantics.",
            }
        ],
        "generated_hypothesis_id": "H-V14-001",
        "predictive_rationale": "The sampled advisory state changes the generated mechanism.",
        "falsifying_observation": "The declared observable moves opposite to the sampled state.",
    }
    atomic_write_json(workspace / "scientific_hypothesis.json", hypothesis)
    atomic_write_json(workspace / "evidence_use_trace.json", trace)


def test_v14_runner_mounts_only_state_card_and_preserves_open_generation(
    tmp_path: Path,
) -> None:
    bundles, _ = _v14_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    stages: list[str] = []
    startup_packet_hashes: list[str] = []

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        stages.append(stage)
        if stage == PROPOSAL_STAGE:
            startup_packet_hashes.append(
                hashlib.sha256((cwd / "evidence_packet.json").read_bytes()).hexdigest()
            )
        _write_v14_stage(cwd)
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout, stage
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "ok", report
    assert stages == [PROPOSAL_STAGE, IMPLEMENTATION_STAGE]
    assert report["proposal_space"] == "open"
    assert report["proposal_mechanism"] == (
        "single_open_generation_without_controller_candidates"
    )
    assert report["prior_conditioning_mode"] == PREDICTIVE_STATE_CONDITIONING_MODE
    assert report["startup_seed"] == 0
    assert len(report["startup_draw_sha256"]) == 64
    assert report["startup_state_card_contract"] == PREDICTIVE_STATE_CARD_CONTRACT
    assert report["startup_private_audit_contract"] == PREDICTIVE_STATE_AUDIT_CONTRACT
    assert report["startup_evidence_result_count"] == 2
    assert report["startup_evidence_packet_sha256"] == startup_packet_hashes[0]
    assert (job.workspace / PREDICTIVE_STATE_CARD_NAME).is_file()
    assert not (job.workspace / "task_start_prior.json").exists()

    private_audit = job.workspace.parent / "controller_private" / PREDICTIVE_STATE_AUDIT_NAME
    audit = json.loads(private_audit.read_text())
    card = json.loads((job.workspace / PREDICTIVE_STATE_CARD_NAME).read_text())
    assert validate_predictive_state_audit(audit, state_card=card) == []
    assert report["startup_draw_sha256"] == hashlib.sha256(
        json.dumps(
            audit, ensure_ascii=True, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
    ).hexdigest()

    prompt = render_fixed_prior_prompt(job)
    assert "one controller-sampled advisory state" in prompt
    assert "complete open hypothesis space" in prompt
    assert "enumerate, shortlist, score, rank, or rerank candidates" in prompt
    assert "Uniform probability 0.5" not in prompt
    assert '"probability_true"' not in prompt
    assert '"common_random_number"' not in prompt


def test_v14_tool_boundary_rejects_private_probability_and_audit_reads(
    tmp_path: Path,
) -> None:
    bundles, _ = _v14_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)

    for command in (
        "Get-Content -Raw 'task_start_prior.json'",
        "Get-Content -Raw '../controller_private/startup_predictive_state_audit.json'",
        "Get-Content -Raw 'arm_manifest.json'",
    ):
        audit = audit_fixed_prior_tool_calls(
            job,
            _tool_event("shell_command", {"command": command}),
            stage=PROPOSAL_STAGE,
        )
        assert audit["status"] == "failed"
        assert audit["violations"] == ["undeclared_shell_command"]
