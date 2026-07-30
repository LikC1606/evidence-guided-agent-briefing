from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from scripts.generate_fixed_prior_arms import generate_fixed_prior_arms
from scripts.generate_fixed_prior_arms import generate_fixed_prior_v12_arms
from scripts.run_latent_prior_agent_round import _powershell_argv
from scripts.evidence_use_contracts import PRIOR_DECISIONS, RETRIEVAL_DECISIONS
from scripts.run_fixed_prior_agent_round import (
    AUTORESEARCH_SANDBOX_MODE,
    CAPACITY_FAILURE_MARKER,
    EVIDENCE_TRACE_CORRECTION_CONTRACT,
    EVIDENCE_TRACE_CORRECTION_NAME,
    IMPLEMENTATION_STAGE,
    IMPLEMENTATION_TRACE_CONTRACT,
    IMPLEMENTATION_TRACE_NAME,
    LEGACY_STARTUP_DRAW_NAME,
    PROPOSAL_STAGE,
    REPAIR_PROMPT_NAME,
    REPAIR_STAGE,
    PRIOR_CONDITIONING_MODE,
    RETAIN_INCUMBENT_REFERENCE,
    _agent_prior_context,
    _default_prior_decision,
    _install_workspace_open_proposal_skill,
    _normalize_known_packet_locator_encoding,
    _predictive_trace_policy_errors,
    _promotion_threshold,
    _scientific_workspace_state,
    audit_fixed_prior_tool_calls,
    build_fixed_stage_command,
    render_fixed_prior_prompt,
    _trace_example,
    run_fixed_prior_agent_round,
)
from scripts.run_task_belief_agent_round import (
    StageInvocationResult,
    TaskBeliefAgentRound,
    _public_validation_command,
)
from scripts.task_prior_contracts import atomic_write_json
from test_task_prior_freeze import make_latent_task_prior
from test_generate_fixed_prior_arms import _package, _v12_inputs


def _arm_bundles(root: Path) -> Path:
    package = make_latent_task_prior(root / "package")
    prior_path = package / "latent_prior.json"
    prior = json.loads(prior_path.read_text(encoding="utf-8"))
    for row, probability in zip(
        prior["properties"], [0.7, 0.35, 0.52, 0.68], strict=True
    ):
        row["prior_probability"] = probability
        row["uncapped_prior_probability"] = probability
        row["uncertainty"] = 1.0 - abs(2.0 * probability - 1.0)
    atomic_write_json(prior_path, prior)
    output = root / "arms"
    generate_fixed_prior_arms(package, output, include_permuted=True)
    return output


def test_uncertain_predictive_factor_requires_modified_or_rejected_use() -> None:
    prior = {
        "contract_version": "egab.predictive_prior_card.v1",
        "factors": [
            {
                "factor_id": "P001",
                "credible_interval": {"lower": 0.3, "upper": 0.7},
            }
        ],
    }
    trace = {"prior_decision": "used", "property_ids_used": ["P001"]}

    assert _default_prior_decision(prior) == "modified"
    assert _predictive_trace_policy_errors(trace, prior) == [
        "uncertain predictive factors require prior_decision=modified or rejected: P001"
    ]
    trace["prior_decision"] = "modified"
    assert _predictive_trace_policy_errors(trace, prior) == []


def test_known_packet_locator_encoding_is_normalized_without_semantic_change(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    locator = '{"artifact":"parsed.md","character_end":416,"character_start":225}'
    raw = (
        '{\n  "citations": [\n    {\n      "locator": "'
        + locator
        + '"\n    }\n  ]\n}\n'
    )
    path = workspace / "evidence_use_trace.json"
    path.write_text(raw, encoding="utf-8")
    packet = {"results": [{"hits": [{"locator": locator}]}]}

    audit = _normalize_known_packet_locator_encoding(workspace, packet)

    trace = json.loads(path.read_text(encoding="utf-8"))
    assert trace["citations"][0]["locator"] == locator
    assert audit == {
        "applied": True,
        "kind": "known_packet_locator_json_string_escape",
        "replacement_count": 1,
        "raw_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest(),
    }


def test_unknown_invalid_locator_encoding_is_not_rewritten(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    raw = '{"citations":[{"locator":"{"unknown":true}"}]}\n'
    path = workspace / "evidence_use_trace.json"
    path.write_text(raw, encoding="utf-8")

    audit = _normalize_known_packet_locator_encoding(
        workspace,
        {"results": [{"hits": [{"locator": "full_document"}]}]},
    )

    assert path.read_text(encoding="utf-8") == raw
    assert audit == {
        "applied": False,
        "kind": None,
        "replacement_count": 0,
        "raw_sha256": None,
    }


def test_mechanism_predictive_factor_requires_scoped_translation() -> None:
    prior = {
        "contract_version": "egab.predictive_prior_card.v1",
        "factors": [
            {
                "factor_id": "P001",
                "factor_type": "mechanism",
                "credible_interval": {"lower": 0.1, "upper": 0.4},
            }
        ],
    }
    trace = {"prior_decision": "used", "property_ids_used": ["P001"]}

    assert _default_prior_decision(prior) == "modified"
    assert _predictive_trace_policy_errors(trace, prior) == [
        "mechanism predictive factors require scoped translation with "
        "prior_decision=modified or rejected: P001"
    ]
    trace["prior_decision"] = "modified"
    assert _predictive_trace_policy_errors(trace, prior) == []


def _v12_arm_bundles(root: Path) -> Path:
    package = _package(root / "package-v12")
    native, audit = _v12_inputs(package)
    output = root / "arms-v12"
    generate_fixed_prior_v12_arms(package, audit, native, output)
    return output


def test_v12_agent_context_exposes_property_beliefs_not_controller_utilities(
    tmp_path: Path,
) -> None:
    bundles = _v12_arm_bundles(tmp_path)
    prior = json.loads(
        (bundles / "LITERATURE_PRIOR" / "task_start_prior.json").read_text()
    )

    context = _agent_prior_context(prior)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    trace = json.loads(_trace_example(job))
    prompt = render_fixed_prior_prompt(job)

    assert context["contract_version"] == "egab.agent_task_start_prior.v5"
    assert context["proposal_space"] == "open"
    assert context["factors"][0]["scope_conditions"]
    assert context["factors"][0]["observable_implications"]
    assert "utility_if_true" not in context["factors"][0]
    assert "utility_if_false" not in context["factors"][0]
    assert "discriminating_observation" not in context["factors"][0]
    assert "candidate" not in context
    assert trace["contract_version"] == "egab.evidence_use_trace.v2"
    assert trace["expected_utility_rationale"]
    assert trace["native_default_contrast"]
    assert "material mechanism-level contrast with the Native default" in prompt
    assert "audit the bounded task context" in prompt
    assert f"reference_kind` to exactly `{RETAIN_INCUMBENT_REFERENCE}" in prompt
    assert '"v12_task_start_context": {' in prompt
    assert '"content": {' in prompt
    assert "task_start_context.json" not in prompt
    assert '"read_count": 1' not in prompt
    assert '"v12_task_start_context"' in prompt
    assert '"frozen_evidence_packet": null' not in prompt
    assert '"fixed_task_start_prior": null' not in prompt
    assert (
        "Selecting `retain_incumbent` does not make an available prior or evidence "
        "packet unavailable"
    ) in prompt
    assert "never replace that state with `not_available`" in prompt


def _job(root: Path, arm: str, bundle: Path) -> TaskBeliefAgentRound:
    workspace = root / f"workspace-{arm.lower()}"
    workspace.mkdir(parents=True)
    (workspace / "program.md").write_text("# Fixture\n", encoding="utf-8")
    (workspace / "task_contract.json").write_text(
        json.dumps(
            {
                "task_id": "fixture-task",
                "metric_key": "validation_error",
                "primary_metrics": ["validation_error"],
            }
        ),
        encoding="utf-8",
    )
    (workspace / "method.py").write_text("VALUE = 1\n", encoding="utf-8")
    codex_home = root / "codex-home"
    codex_home.mkdir(parents=True, exist_ok=True)
    (codex_home / "config.toml").write_text(
        'model = "gpt-5.6-terra"\nmodel_reasoning_effort = "medium"\n'
        "[features]\nshell_tool = true\n",
        encoding="utf-8",
    )
    return TaskBeliefAgentRound(
        framework="autoresearch",
        arm=arm,
        task_id="fixture-task",
        round_index=1,
        workspace=workspace,
        treatment_bundle=bundle / arm,
        allowed_edit_surface=("method.py",),
        codex_binary=Path("codex"),
        execution_codex_home=codex_home,
        model="gpt-5.6-terra",
        reasoning_effort="medium",
        python=Path(sys.executable),
    )


def _require_proposal_action(job: TaskBeliefAgentRound) -> None:
    contract_path = job.workspace / "task_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["proposal_action_required"] = True
    atomic_write_json(contract_path, contract)


def test_public_promotion_threshold_is_task_metric_specific(tmp_path: Path) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "UNIFORM_PRIOR", bundles)
    contract_path = job.workspace / "task_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["public_promotion_threshold"] = 1.0
    contract_path.write_text(json.dumps(contract), encoding="utf-8")

    assert _promotion_threshold(job) == 1.0


def _write_research(
    workspace: Path,
    arm: str,
    *,
    prior_decision: str = "used",
    factor_indices: tuple[int, ...] = (0,),
) -> None:
    if (workspace / IMPLEMENTATION_TRACE_NAME).is_file():
        hypothesis_path = workspace / "scientific_hypothesis.json"
        hypothesis = json.loads(hypothesis_path.read_text(encoding="utf-8"))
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
                "implementation_summary": "Implemented the frozen scale-sensitive mechanism.",
            },
        )
        (workspace / "method.py").write_text("VALUE = 2\n", encoding="utf-8")
        (workspace / "round_ledger.md").write_text(
            "# Frozen hypothesis execution\n", encoding="utf-8"
        )
        return
    prior_available = (workspace / "task_start_prior.json").is_file()
    evidence_available = (workspace / "evidence_packet.json").is_file()
    round_index = json.loads(
        (workspace / "public_feedback.json").read_text(encoding="utf-8")
    )["round"]
    citations = []
    if evidence_available:
        packet = json.loads(
            (workspace / "evidence_packet.json").read_text(encoding="utf-8")
        )
        result = packet["results"][0]
        hit = result["hits"][0]
        citations = [
            {
                "query_id": result["query_id"],
                "document_id": hit["document_id"],
                "source_id": hit["source_id"],
                "path": hit["path"],
                "locator": hit["locator"],
                "usage": "supported",
                "influence": "The frozen excerpt informed the hypothesis.",
            }
        ]
    factor_ids = []
    prior = None
    if prior_available:
        prior = json.loads(
            (workspace / "task_start_prior.json").read_text(encoding="utf-8")
        )
        if prior_decision in {"used", "modified"}:
            factor_ids = [
                prior["factors"][index]["factor_id"] for index in factor_indices
            ]
    hypothesis = {
        "contract_version": "egab.scientific_hypothesis.v1",
        "task_id": "fixture-task",
        "round": round_index,
        "hypothesis_id": "H001",
        "statement": "A scale-sensitive method reduces validation error.",
        "mechanism": "It reduces residual imbalance.",
        "predicted_direction": "decrease",
        "metric_key": "validation_error",
        "falsification_threshold": 0.01,
        "normalization_scale": 0.1,
        "reference_kind": "incumbent",
        "allowed_edit_surface": ["method.py"],
        "isolation_reason": "Only one mechanism changes.",
    }
    trace = {
        "contract_version": "egab.evidence_use_trace.v1",
        "task_id": "fixture-task",
        "round": round_index,
        "arm": arm,
        "proposal_space": "open",
        "prior_available": prior_available,
        "prior_read": prior_available,
        "retrieval_available": evidence_available,
        "retrieval_read": evidence_available,
        "prior_decision": (prior_decision if prior_available else "not_available"),
        "retrieval_decision": "used" if evidence_available else "not_available",
        "property_ids_used": factor_ids,
        "citations": citations,
        "generated_hypothesis_id": "H001",
    }
    atomic_write_json(workspace / "scientific_hypothesis.json", hypothesis)
    atomic_write_json(workspace / "evidence_use_trace.json", trace)


def test_fixed_prior_round_rejects_previous_execution_model(tmp_path: Path) -> None:
    bundles = _arm_bundles(tmp_path)
    job = replace(
        _job(tmp_path, "NATIVE", bundles),
        model="gpt-5.4",
    )

    with pytest.raises(ValueError, match="gpt-5.6-terra medium"):
        run_fixed_prior_agent_round(job)


def test_fixed_prior_round_rejects_disabled_shell_before_agent_call(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    (job.execution_codex_home / "config.toml").write_text(
        'model = "gpt-5.6-terra"\nmodel_reasoning_effort = "medium"\n'
        "[features]\nshell_tool = false\n",
        encoding="utf-8",
    )

    report = run_fixed_prior_agent_round(job)

    assert report["status"] == "failed"
    assert report["model_invocations"] == 0
    assert report["model_home"]["errors"] == ["shell_tool_disabled"]


def test_fixed_prior_round_applies_cooldown_between_model_stages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    events: list[tuple[str, object]] = []

    def fake_sleep(seconds: float) -> None:
        events.append(("sleep", seconds))

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        events.append(("invoke", stage))
        _write_research(cwd, "NATIVE")
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout, stage
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    monkeypatch.setattr("scripts.run_fixed_prior_agent_round.time.sleep", fake_sleep)
    report = run_fixed_prior_agent_round(
        job,
        invoke=invoke,
        validate=validate,
        stage_cooldown_seconds=2.5,
    )

    assert report["status"] == "ok", report
    assert events == [
        ("invoke", PROPOSAL_STAGE),
        ("sleep", 2.5),
        ("invoke", IMPLEMENTATION_STAGE),
    ]
    assert report["stage_cooldown_seconds"] == 2.5
    assert report["stage_cooldown_applied"] is True


def test_incumbent_fallback_forbids_edit_surface_changes(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        _write_research(cwd, "NATIVE")
        if stage == PROPOSAL_STAGE:
            hypothesis_path = cwd / "scientific_hypothesis.json"
            hypothesis = json.loads(hypothesis_path.read_text(encoding="utf-8"))
            hypothesis["reference_kind"] = RETAIN_INCUMBENT_REFERENCE
            atomic_write_json(hypothesis_path, hypothesis)
        else:
            assert stage == IMPLEMENTATION_STAGE
            prompt = (cwd / ".egab_fixed_prior_implementation_prompt.txt").read_text(
                encoding="utf-8"
            )
            assert "Do not modify any allowed edit-surface file" in prompt
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout, stage
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "failed"
    assert report["incumbent_fallback_selected"] is True
    assert "incumbent_fallback_modified_edit_surface" in report["errors"]


def test_incumbent_fallback_accepts_unchanged_edit_surface(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    incumbent = (job.workspace / "method.py").read_bytes()

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        if stage == PROPOSAL_STAGE:
            _write_research(cwd, "NATIVE")
            hypothesis_path = cwd / "scientific_hypothesis.json"
            hypothesis = json.loads(hypothesis_path.read_text(encoding="utf-8"))
            hypothesis["reference_kind"] = RETAIN_INCUMBENT_REFERENCE
            atomic_write_json(hypothesis_path, hypothesis)
        else:
            assert stage == IMPLEMENTATION_STAGE
            hypothesis_path = cwd / "scientific_hypothesis.json"
            hypothesis = json.loads(hypothesis_path.read_text(encoding="utf-8"))
            atomic_write_json(
                cwd / IMPLEMENTATION_TRACE_NAME,
                {
                    "contract_version": IMPLEMENTATION_TRACE_CONTRACT,
                    "task_id": "fixture-task",
                    "round": hypothesis["round"],
                    "hypothesis_id": hypothesis["hypothesis_id"],
                    "hypothesis_sha256": hashlib.sha256(
                        hypothesis_path.read_bytes()
                    ).hexdigest(),
                    "mechanism_preserved": True,
                    "implementation_summary": "Retained the frozen incumbent unchanged.",
                },
            )
            (cwd / "round_ledger.md").write_text(
                "# Frozen incumbent retained\n", encoding="utf-8"
            )
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout, stage
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "ok", report
    assert report["incumbent_fallback_selected"] is True
    assert report["public_selection"]["candidate_promoted"] is False
    assert (job.workspace / "method.py").read_bytes() == incumbent


def test_action_required_contract_rejects_incumbent_fallback(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    _require_proposal_action(job)
    prompt = render_fixed_prior_prompt(job)

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        assert stage == PROPOSAL_STAGE
        _write_research(cwd, "NATIVE")
        hypothesis_path = cwd / "scientific_hypothesis.json"
        hypothesis = json.loads(hypothesis_path.read_text(encoding="utf-8"))
        hypothesis["reference_kind"] = RETAIN_INCUMBENT_REFERENCE
        atomic_write_json(hypothesis_path, hypothesis)
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout, stage
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert (
        "requires the first research experiment to produce a real intervention"
        in prompt
    )
    assert "Do not select `retain_incumbent`" in prompt
    assert report["status"] == "failed"
    assert report["proposal_action_required"] is True
    assert "proposal_action_required_retain_incumbent" in report["errors"]


def test_action_required_contract_rejects_unchanged_implementation(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    _require_proposal_action(job)

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        if stage == PROPOSAL_STAGE:
            _write_research(cwd, "NATIVE")
        else:
            hypothesis_path = cwd / "scientific_hypothesis.json"
            hypothesis = json.loads(hypothesis_path.read_text(encoding="utf-8"))
            atomic_write_json(
                cwd / IMPLEMENTATION_TRACE_NAME,
                {
                    "contract_version": IMPLEMENTATION_TRACE_CONTRACT,
                    "task_id": "fixture-task",
                    "round": hypothesis["round"],
                    "hypothesis_id": hypothesis["hypothesis_id"],
                    "hypothesis_sha256": hashlib.sha256(
                        hypothesis_path.read_bytes()
                    ).hexdigest(),
                    "mechanism_preserved": True,
                    "implementation_summary": "Claimed an implementation without editing it.",
                },
            )
            (cwd / "round_ledger.md").write_text(
                "# No implementation change\n", encoding="utf-8"
            )
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout, stage
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "failed"
    assert "proposal_action_required_edit_surface_unchanged" in report["errors"]


@pytest.mark.parametrize(
    "arm",
    [
        "NATIVE",
        "EVIDENCE_ONLY",
        "UNIFORM_PRIOR",
        "LITERATURE_PRIOR",
        "PERMUTED_PRIOR",
    ],
)
def test_fixed_prior_round_uses_equal_proposal_and_implementation_calls(
    tmp_path: Path, arm: str
) -> None:
    bundles = _arm_bundles(tmp_path / arm.lower())
    job = _job(tmp_path / arm.lower(), arm, bundles)
    calls: list[str] = []
    validation_calls: list[str] = []

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        calls.append(stage)
        if stage == PROPOSAL_STAGE:
            for name in ("scientific_hypothesis.json", "evidence_use_trace.json"):
                assert (cwd / name).read_text(encoding="utf-8") == "{}\n"
            assert (cwd / "method.py").read_text(encoding="utf-8") == "VALUE = 1\n"
        else:
            assert stage == IMPLEMENTATION_STAGE
            for name in (IMPLEMENTATION_TRACE_NAME, "round_ledger.md"):
                assert (cwd / name).read_text(encoding="utf-8") == ""
            prompt = (cwd / ".egab_fixed_prior_implementation_prompt.txt").read_text(
                encoding="utf-8"
            )
            assert "scientific edit surface" in prompt
            assert "required audit artifacts are permitted writes" in prompt
            assert not (cwd / "task_start_prior.json").exists()
            assert not (cwd / "evidence_packet.json").exists()
        _write_research(cwd, arm)
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout
        assert stage == "public-validation"
        validation_calls.append(stage)
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "ok", report
    assert calls == [PROPOSAL_STAGE, IMPLEMENTATION_STAGE]
    assert report["model_invocations"] == 2
    assert report["evidence_trace_syntax_normalization_applied"] is False
    assert report["evidence_trace_syntax_normalization_kind"] is None
    assert report["evidence_trace_syntax_normalization_replacement_count"] == 0
    assert report["evidence_trace_sha256_before_syntax_normalization"] is None
    assert all(
        row["model"] == "gpt-5.6-terra"
        and row["reasoning_effort"] == "medium"
        and row["timeout_seconds"] == job.execution_timeout_seconds
        for row in report["stages"]
    )
    assert report["public_selection"]["candidate_promoted"] is False
    assert report["public_selection"]["final_metric"] == 1.0
    assert validation_calls == ["public-validation"] * 3
    assert (job.workspace / "method.py").read_text(encoding="utf-8") == "VALUE = 1\n"
    assert (job.workspace / "candidate_edit_surface" / "method.py").read_text(
        encoding="utf-8"
    ) == "VALUE = 2\n"
    history = json.loads(
        (job.workspace / "public_history.json").read_text(encoding="utf-8")
    )
    assert history["hidden_metrics_included"] is False
    trace = json.loads(
        (job.workspace / "evidence_use_trace.json").read_text(encoding="utf-8")
    )
    assert history["entries"] == [
        {
            "round": 1,
            "hypothesis_id": "H001",
            "statement": "A scale-sensitive method reduces validation error.",
            "prior_decision": trace["prior_decision"],
            "property_ids_used": trace["property_ids_used"],
            "candidate_public_metric": 1.0,
            "candidate_promoted": False,
            "final_public_metric": 1.0,
        }
    ]
    assert report["proposal_space"] == "open"
    assert report["prior_timing"] in {"none", "task_start_frozen"}
    assert report["online_prior_update"] is False
    assert len(report["prompt_sha256"]) == 64
    prior_enabled = arm in {"UNIFORM_PRIOR", "LITERATURE_PRIOR", "PERMUTED_PRIOR"}
    assert report["startup_seed"] is None
    assert not (job.workspace / LEGACY_STARTUP_DRAW_NAME).exists()
    assert report["startup_draw_sha256"] is None
    assert bool(report["startup_prior_context_sha256"]) is prior_enabled
    assert report["prior_conditioning_mode"] == (
        PRIOR_CONDITIONING_MODE if prior_enabled else None
    )
    assert "active_property_ids" not in report
    assert not (job.workspace / "evidence_queries.json").exists()
    assert not (job.workspace / "startup_belief.json").exists()
    assert not (job.workspace / "startup_sampling_audit.json").exists()
    assert not (job.workspace / "evidence_packet.json").exists()
    assert not (job.workspace / "task_start_prior.json").exists()
    assert report["stage_model_budget_equal"] is True
    assert len(report["frozen_hypothesis_sha256"]) == 64
    assert not (job.workspace / "prior_action_rationale.json").exists()
    assert not (job.workspace / "egab_belief").exists()


def test_v15_trace_only_error_is_corrected_in_existing_implementation_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    calls: list[str] = []

    def validate_proposal_artifacts(job, packet, prior):
        del packet, prior
        trace = json.loads(
            (job.workspace / "evidence_use_trace.json").read_text(encoding="utf-8")
        )
        if trace.get("utility_bridge_decision") == "used":
            return [], ["used V15 utility bridge requires factor IDs"]
        return [], []

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        calls.append(stage)
        if stage == PROPOSAL_STAGE:
            _write_research(
                cwd,
                "LITERATURE_PRIOR",
                prior_decision="rejected",
                factor_indices=(),
            )
            trace_path = cwd / "evidence_use_trace.json"
            trace = json.loads(trace_path.read_text(encoding="utf-8"))
            trace.update(
                {
                    "contract_version": "egab.evidence_use_trace.v4",
                    "predictive_rationale": "The factor was rejected.",
                    "falsifying_observation": "A contrary public response.",
                    "utility_bridge_available": True,
                    "utility_bridge_read": True,
                    "utility_bridge_decision": "used",
                    "utility_bridge_factor_ids_used": [],
                }
            )
            atomic_write_json(trace_path, trace)
        else:
            assert stage == IMPLEMENTATION_STAGE
            prompt = (cwd / ".egab_fixed_prior_implementation_prompt.txt").read_text(
                encoding="utf-8"
            )
            assert EVIDENCE_TRACE_CORRECTION_NAME in prompt
            assert "used V15 utility bridge requires factor IDs" in prompt
            _write_research(cwd, "LITERATURE_PRIOR")
            trace_sha256 = hashlib.sha256(
                (cwd / "evidence_use_trace.json").read_bytes()
            ).hexdigest()
            atomic_write_json(
                cwd / EVIDENCE_TRACE_CORRECTION_NAME,
                {
                    "contract_version": EVIDENCE_TRACE_CORRECTION_CONTRACT,
                    "task_id": "fixture-task",
                    "round": 1,
                    "generated_hypothesis_id": "H001",
                    "original_trace_sha256": trace_sha256,
                    "utility_bridge_decision": "rejected",
                    "utility_bridge_factor_ids_used": [],
                    "hypothesis_preserved": True,
                    "correction_reason": "The prior and utility bridge were rejected.",
                },
            )
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout, stage
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    monkeypatch.setattr(
        "scripts.run_fixed_prior_agent_round._validate_proposal_artifacts",
        validate_proposal_artifacts,
    )
    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "ok", report
    assert calls == [PROPOSAL_STAGE, IMPLEMENTATION_STAGE]
    assert report["model_invocations"] == 2
    assert report["evidence_trace_correction_required"] is True
    assert report["evidence_trace_correction_applied"] is True
    assert report["errors"] == []
    trace = json.loads(
        (job.workspace / "evidence_use_trace.json").read_text(encoding="utf-8")
    )
    assert trace["prior_decision"] == "rejected"
    assert trace["utility_bridge_decision"] == "rejected"
    assert trace["utility_bridge_factor_ids_used"] == []


def test_unresolved_v15_trace_correction_counts_invalid_round_without_retry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    calls: list[str] = []
    validation_calls = 0

    def validate_proposal_artifacts(job, packet, prior):
        del job, packet, prior
        return [], ["used V15 utility bridge requires factor IDs"]

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        calls.append(stage)
        if stage == PROPOSAL_STAGE:
            _write_research(
                cwd,
                "LITERATURE_PRIOR",
                prior_decision="rejected",
                factor_indices=(),
            )
            trace_path = cwd / "evidence_use_trace.json"
            trace = json.loads(trace_path.read_text(encoding="utf-8"))
            trace.update(
                {
                    "contract_version": "egab.evidence_use_trace.v4",
                    "predictive_rationale": "The factor was rejected.",
                    "falsifying_observation": "A contrary public response.",
                    "utility_bridge_available": True,
                    "utility_bridge_read": True,
                    "utility_bridge_decision": "used",
                    "utility_bridge_factor_ids_used": [],
                }
            )
            atomic_write_json(trace_path, trace)
        else:
            _write_research(cwd, "LITERATURE_PRIOR")
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        nonlocal validation_calls
        del command, cwd, env, timeout, stage
        validation_calls += 1
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    monkeypatch.setattr(
        "scripts.run_fixed_prior_agent_round._validate_proposal_artifacts",
        validate_proposal_artifacts,
    )
    monkeypatch.setattr(
        "scripts.run_fixed_prior_agent_round._apply_evidence_trace_correction",
        lambda workspace, spec: (
            None,
            ["missing or invalid evidence-use trace correction"],
        ),
    )
    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "ok", report
    assert calls == [PROPOSAL_STAGE, IMPLEMENTATION_STAGE]
    assert report["model_invocations"] == 2
    assert report["automatic_retry"] is False
    assert report["proposal_trace_invalid_after_correction"] is True
    assert report["metric_blind_repair_attempted"] is False
    assert report["public_selection"]["candidate_valid"] is False
    assert report["public_selection"]["candidate_invalid_reason"] == (
        "proposal_trace_contract_invalid_after_scheduled_correction"
    )
    assert report["public_selection"]["public_round_utility"] == 0.0
    assert validation_calls == 2
    assert (job.workspace / "method.py").read_text(encoding="utf-8") == "VALUE = 1\n"


def test_fixed_prior_context_is_not_reinjected_in_later_rounds(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = replace(_job(tmp_path, "LITERATURE_PRIOR", bundles), round_index=2)

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        if stage == PROPOSAL_STAGE:
            assert not (cwd / "task_start_prior.json").exists()
            assert not (cwd / "evidence_packet.json").exists()
        else:
            assert stage == IMPLEMENTATION_STAGE
            assert not (cwd / "task_start_prior.json").exists()
            assert not (cwd / "evidence_packet.json").exists()
        _write_research(cwd, job.arm)
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout
        assert stage == "public-validation"
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "ok", report
    assert report["prior_available"] is False
    assert report["retrieval_available"] is False
    assert report["startup_context_injected"] is False
    assert report["task_start_prior_sha256"] is not None
    assert report["startup_prior_context_sha256"] is not None
    assert report["prior_conditioning_mode"] == PRIOR_CONDITIONING_MODE
    prompt = (job.workspace / ".egab_fixed_prior_proposal_prompt.txt").read_text(
        encoding="utf-8"
    )
    assert '"fixed_task_start_prior": null' in prompt
    assert '"frozen_evidence_packet": null' in prompt
    assert '"probability_true": 0.68' not in prompt
    assert "exposed only in round 1" in prompt


def test_proposal_stage_cannot_edit_the_method(tmp_path: Path) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    calls: list[str] = []

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        calls.append(stage)
        _write_research(cwd, "NATIVE")
        (cwd / "method.py").write_text("VALUE = 99\n", encoding="utf-8")
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout, stage
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "failed"
    assert calls == [PROPOSAL_STAGE]
    assert f"{PROPOSAL_STAGE}_forbidden_edit:method.py" in report["errors"]


def test_implementation_stage_cannot_replace_frozen_hypothesis(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        _write_research(cwd, "NATIVE")
        if stage == IMPLEMENTATION_STAGE:
            hypothesis = json.loads(
                (cwd / "scientific_hypothesis.json").read_text(encoding="utf-8")
            )
            hypothesis["mechanism"] = "A substituted mechanism."
            atomic_write_json(cwd / "scientific_hypothesis.json", hypothesis)
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout, stage
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "failed"
    assert "frozen_hypothesis_modified" in report["errors"]
    assert (
        f"{IMPLEMENTATION_STAGE}_forbidden_edit:scientific_hypothesis.json"
        in report["errors"]
    )


def test_fixed_prior_round_promotes_publicly_better_candidate(tmp_path: Path) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    validation_calls = 0

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        assert stage in {PROPOSAL_STAGE, IMPLEMENTATION_STAGE}
        _write_research(cwd, "NATIVE")
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        nonlocal validation_calls
        del command, env, timeout
        assert stage == "public-validation"
        validation_calls += 1
        value = (
            0.8
            if (cwd / "method.py").read_text(encoding="utf-8") == "VALUE = 2\n"
            else 1.0
        )
        return StageInvocationResult(
            0, json.dumps({"validation_error": value}), "", False
        )

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "ok"
    assert report["public_selection"]["candidate_promoted"] is True
    assert report["public_selection"]["incumbent_metric"] == 1.0
    assert report["public_selection"]["candidate_metric"] == 0.8
    assert report["public_selection"]["final_metric"] == 0.8
    assert validation_calls == 2
    assert (job.workspace / "method.py").read_text(encoding="utf-8") == "VALUE = 2\n"
    history = json.loads(
        (job.workspace / "public_history.json").read_text(encoding="utf-8")
    )
    assert history["entries"][0]["candidate_promoted"] is True


def test_fixed_prior_round_rejects_invalid_candidate_and_restores_incumbent(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    model_calls: list[str] = []
    validation_states: list[str] = []

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        model_calls.append(stage)
        _write_research(cwd, "NATIVE")
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        assert stage == "public-validation"
        candidate = (cwd / "method.py").read_text(encoding="utf-8") == "VALUE = 2\n"
        validation_states.append("candidate" if candidate else "incumbent")
        if candidate:
            return StageInvocationResult(1, "", "empty subgroup", False)
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "ok", report
    assert report["errors"] == []
    assert model_calls == [PROPOSAL_STAGE, IMPLEMENTATION_STAGE, REPAIR_STAGE]
    assert report["model_invocations"] == 3
    assert validation_states == [
        "incumbent",
        "candidate",
        "candidate",
        "incumbent",
    ]
    assert report["metric_blind_repair_attempted"] is True
    assert report["metric_blind_repair_resolved_failure"] is False
    assert (job.workspace / "method.py").read_text(encoding="utf-8") == "VALUE = 1\n"
    selection = report["public_selection"]
    assert selection["candidate_valid"] is False
    assert selection["candidate_invalid_reason"] == "candidate_public_validation_failed"
    assert selection["candidate_metric"] is None
    assert selection["candidate_promoted"] is False
    assert selection["public_round_utility"] == 0.0
    assert selection["final_metric"] == 1.0
    history = json.loads(
        (job.workspace / "public_history.json").read_text(encoding="utf-8")
    )
    assert history["entries"][0]["candidate_valid"] is False
    assert history["entries"][0]["candidate_invalid_reason"] == (
        "candidate_public_validation_failed"
    )
    ledger = (job.workspace / "round_ledger.md").read_text(encoding="utf-8")
    assert "Candidate valid: `false`" in ledger
    assert "Candidate invalid reason: `candidate_public_validation_failed`" in ledger


def test_metric_blind_repair_preserves_hypothesis_and_redacts_metric(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    (job.workspace / "previous_metrics.json").write_text(
        '{"validation_error":9.999}\n', encoding="utf-8"
    )
    stages: list[str] = []
    frozen_hypothesis_sha256: str | None = None

    def invoke(command, *, cwd, env, timeout, stage):
        nonlocal frozen_hypothesis_sha256
        del command, env, timeout
        stages.append(stage)
        _write_research(cwd, "NATIVE")
        if stage == IMPLEMENTATION_STAGE:
            frozen_hypothesis_sha256 = hashlib.sha256(
                (cwd / "scientific_hypothesis.json").read_bytes()
            ).hexdigest()
        if stage == REPAIR_STAGE:
            prompt = (cwd / REPAIR_PROMPT_NAME).read_text(encoding="utf-8")
            assert "roc_auc=[REDACTED]" in prompt
            assert "0.123" not in prompt
            assert "previous_metrics.json" not in prompt
            assert "9.999" not in prompt
            assert '"public_metric": null' in prompt
            (cwd / "method.py").write_text("VALUE = 3\n", encoding="utf-8")
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        assert stage == "public-validation"
        value = (cwd / "method.py").read_text(encoding="utf-8")
        if value == "VALUE = 2\n":
            return StageInvocationResult(
                1,
                "",
                "method crashed; roc_auc=0.123; line 8",
                False,
            )
        metric = 0.8 if value == "VALUE = 3\n" else 1.0
        return StageInvocationResult(
            0,
            json.dumps({"validation_error": metric}),
            "",
            False,
        )

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "ok", report
    assert stages == [PROPOSAL_STAGE, IMPLEMENTATION_STAGE, REPAIR_STAGE]
    assert report["metric_blind_repair_attempted"] is True
    assert report["metric_blind_repair_resolved_failure"] is True
    assert report["metric_blind_repair_trigger"] == {
        "category": "runtime_failure",
        "return_code": 1,
        "timed_out": False,
        "metrics_redacted": True,
        "error": "method crashed; roc_auc=[REDACTED]; line 8",
    }
    assert report["public_selection"]["candidate_promoted"] is True
    assert report["public_selection"]["candidate_metric"] == 0.8
    assert (
        hashlib.sha256(
            (job.workspace / "scientific_hypothesis.json").read_bytes()
        ).hexdigest()
        == frozen_hypothesis_sha256
    )
    assert (job.workspace / "initial_candidate_edit_surface" / "method.py").read_text(
        encoding="utf-8"
    ) == "VALUE = 2\n"
    assert (job.workspace / "candidate_edit_surface" / "method.py").read_text(
        encoding="utf-8"
    ) == "VALUE = 3\n"


def test_fixed_prior_round_rejects_payload_declared_invalid_candidate(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    validation_states: list[str] = []

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout, stage
        _write_research(cwd, "NATIVE")
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, env, timeout, stage
        candidate = (cwd / "method.py").read_text(encoding="utf-8") == "VALUE = 2\n"
        validation_states.append("candidate" if candidate else "incumbent")
        payload = (
            {
                "status": "invalid_submission",
                "submission_valid": False,
                "validation_error": 0.0,
                "error": "method exited 1",
            }
            if candidate
            else {
                "status": "ok",
                "submission_valid": True,
                "validation_error": 1.0,
            }
        )
        return StageInvocationResult(0, json.dumps(payload), "", False)

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "ok", report
    assert validation_states == [
        "incumbent",
        "candidate",
        "candidate",
        "incumbent",
    ]
    selection = report["public_selection"]
    assert selection["candidate_valid"] is False
    assert selection["candidate_invalid_reason"].startswith(
        "invalid_candidate_public_metric:"
    )
    assert selection["candidate_metric"] is None
    assert selection["candidate_promoted"] is False
    assert selection["final_metric"] == 1.0


def test_fixed_prior_round_rejects_candidate_with_invalid_public_metric(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    validation_states: list[str] = []

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout, stage
        _write_research(cwd, "NATIVE")
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, env, timeout, stage
        candidate = (cwd / "method.py").read_text(encoding="utf-8") == "VALUE = 2\n"
        validation_states.append("candidate" if candidate else "incumbent")
        payload = (
            {"validation_error": "not-a-number"}
            if candidate
            else {"validation_error": 1.0}
        )
        return StageInvocationResult(0, json.dumps(payload), "", False)

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "ok", report
    assert report["errors"] == []
    assert validation_states == [
        "incumbent",
        "candidate",
        "candidate",
        "incumbent",
    ]
    assert (job.workspace / "method.py").read_text(encoding="utf-8") == "VALUE = 1\n"
    selection = report["public_selection"]
    assert selection["candidate_valid"] is False
    assert selection["candidate_invalid_reason"].startswith(
        "invalid_candidate_public_metric:"
    )
    assert selection["candidate_metric"] is None
    assert selection["candidate_promoted"] is False
    assert selection["public_round_utility"] == 0.0
    assert selection["final_metric"] == 1.0


def test_fixed_prior_round_keeps_agent_process_failure_fatal(tmp_path: Path) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    model_calls: list[str] = []
    validation_calls = 0

    def invoke(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout
        model_calls.append(stage)
        return StageInvocationResult(1, "", "stream disconnected", False)

    def validate(command, *, cwd, env, timeout, stage):
        nonlocal validation_calls
        del command, cwd, env, timeout, stage
        validation_calls += 1
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(
        job,
        invoke=invoke,
        validate=validate,
        capacity_retry_budget=2,
    )

    assert report["status"] == "failed"
    assert report["automatic_retry"] is False
    assert report["scientific_automatic_retry"] is False
    assert report["capacity_retry_count"] == 0
    assert report["errors"] == [f"{PROPOSAL_STAGE}_process_failed"]
    assert model_calls == [PROPOSAL_STAGE]
    assert validation_calls == 1


def test_fixed_prior_round_retries_exact_zero_usage_capacity_failure(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    model_calls: list[str] = []

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        model_calls.append(stage)
        if len(model_calls) == 1:
            return StageInvocationResult(
                1,
                json.dumps(
                    {
                        "ok": False,
                        "output_text": CAPACITY_FAILURE_MARKER,
                        "usage": {},
                    }
                ),
                "",
                False,
            )
        _write_research(cwd, "NATIVE")
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout, stage
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(
        job,
        invoke=invoke,
        validate=validate,
        capacity_retry_budget=2,
    )

    assert report["status"] == "ok", report
    assert report["automatic_retry"] is False
    assert report["scientific_automatic_retry"] is False
    assert report["capacity_retry_count"] == 1
    assert model_calls == [
        PROPOSAL_STAGE,
        PROPOSAL_STAGE,
        IMPLEMENTATION_STAGE,
    ]
    first_attempt = report["stages"][0]
    assert first_attempt["capacity_marker_detected"] is True
    assert first_attempt["workspace_unchanged"] is True
    assert first_attempt["capacity_failure"] is True
    assert first_attempt["capacity_retry_scheduled"] is True


def test_fixed_prior_round_does_not_retry_capacity_after_workspace_mutation(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    model_calls: list[str] = []

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        model_calls.append(stage)
        (cwd / "method.py").write_text("VALUE = 99\n", encoding="utf-8")
        return StageInvocationResult(1, CAPACITY_FAILURE_MARKER, "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout, stage
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(
        job,
        invoke=invoke,
        validate=validate,
        capacity_retry_budget=2,
    )

    assert report["status"] == "failed"
    assert report["capacity_retry_count"] == 0
    assert model_calls == [PROPOSAL_STAGE]
    attempt = report["stages"][0]
    assert attempt["capacity_marker_detected"] is True
    assert attempt["workspace_unchanged"] is False
    assert attempt["capacity_failure"] is False
    assert attempt["capacity_retry_scheduled"] is False


def test_capacity_retry_state_ignores_only_deepscientist_runtime_files(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = replace(_job(tmp_path, "NATIVE", bundles), framework="deepscientist")
    before = _scientific_workspace_state(job, job.workspace)

    runtime = job.workspace / "artifacts" / "runs" / "run-capacity.json"
    runtime.parent.mkdir(parents=True)
    runtime.write_text('{"status": "failed"}\n', encoding="utf-8")
    (job.workspace / "artifacts" / "_index.jsonl").write_text(
        '{"artifact": "run-capacity"}\n', encoding="utf-8"
    )

    assert _scientific_workspace_state(job, job.workspace) == before

    (job.workspace / "method.py").write_text("VALUE = 99\n", encoding="utf-8")

    assert _scientific_workspace_state(job, job.workspace) != before


def test_fixed_prior_round_stops_when_total_capacity_retry_budget_is_exhausted(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    model_calls: list[str] = []

    def invoke(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout
        model_calls.append(stage)
        return StageInvocationResult(1, CAPACITY_FAILURE_MARKER, "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout, stage
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(
        job,
        invoke=invoke,
        validate=validate,
        capacity_retry_budget=2,
    )

    assert report["status"] == "failed"
    assert report["capacity_retry_count"] == 2
    assert model_calls == [PROPOSAL_STAGE, PROPOSAL_STAGE, PROPOSAL_STAGE]
    assert [row["capacity_retry_scheduled"] for row in report["stages"]] == [
        True,
        True,
        False,
    ]


def test_fixed_prior_round_accepts_complete_late_capacity_outputs_after_audit(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout, stage
        _write_research(cwd, "NATIVE")
        return StageInvocationResult(
            1,
            json.dumps(
                {
                    "ok": False,
                    "output_text": CAPACITY_FAILURE_MARKER,
                    "usage": {"input_tokens": 100, "output_tokens": 10},
                }
            ),
            "",
            False,
        )

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout, stage
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "ok", report
    assert report["capacity_retry_count"] == 0
    assert report["late_capacity_completion_count"] == 2
    assert report["model_invocations"] == 2
    assert all(
        row["late_capacity_completion_audit"] is True
        and row["late_capacity_completion_recovered"] is True
        for row in report["stages"]
    )


def test_fixed_prior_round_rejects_incomplete_late_capacity_outputs(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout, stage
        (cwd / "method.py").write_text("VALUE = 99\n", encoding="utf-8")
        return StageInvocationResult(
            1,
            json.dumps(
                {
                    "ok": False,
                    "output_text": CAPACITY_FAILURE_MARKER,
                    "usage": {"input_tokens": 100, "output_tokens": 10},
                }
            ),
            "",
            False,
        )

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout, stage
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "failed"
    assert report["capacity_retry_count"] == 0
    assert report["late_capacity_completion_count"] == 0
    assert report["stages"][0]["late_capacity_completion_audit"] is True
    assert report["stages"][0]["late_capacity_completion_recovered"] is False
    assert any(error.startswith("open-proposal_forbidden_edit:method.py") for error in report["errors"])


def test_fixed_prior_round_validates_capacity_retry_options(tmp_path: Path) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    invalid_options = [
        {"capacity_retry_budget": True},
        {"capacity_retry_budget": -1},
        {"capacity_retry_budget": 4},
        {"capacity_retry_budget": 1.5},
        {"capacity_retry_backoff_seconds": True},
        {"capacity_retry_backoff_seconds": -1},
        {"capacity_retry_backoff_seconds": float("inf")},
        {"capacity_retry_backoff_seconds": float("nan")},
    ]

    for options in invalid_options:
        with pytest.raises(ValueError, match="capacity retry"):
            run_fixed_prior_agent_round(job, **options)


def test_fixed_prior_round_keeps_failed_incumbent_restore_fatal(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    validation_calls = 0

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout, stage
        _write_research(cwd, "NATIVE")
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        nonlocal validation_calls
        del command, env, timeout, stage
        validation_calls += 1
        candidate = (cwd / "method.py").read_text(encoding="utf-8") == "VALUE = 2\n"
        if candidate or validation_calls == 4:
            return StageInvocationResult(1, "", "validation failed", False)
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "failed"
    assert report["errors"] == ["restored_incumbent_public_validation_failed"]
    assert report["model_invocations"] == 3
    assert validation_calls == 4


def test_fixed_prior_round_rejects_aggregate_gain_with_component_regression(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        assert stage in {PROPOSAL_STAGE, IMPLEMENTATION_STAGE}
        _write_research(cwd, "NATIVE")
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        assert stage == "public-validation"
        candidate = (cwd / "method.py").read_text(encoding="utf-8") == "VALUE = 2\n"
        payload = {
            "validation_error": 0.8 if candidate else 1.0,
            "per_equation": {
                "a": {"validation_error": 0.6 if candidate else 1.5},
                "b": {"validation_error": 1.0 if candidate else 0.5},
            },
        }
        return StageInvocationResult(0, json.dumps(payload), "", False)

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "ok", report
    selection = report["public_selection"]
    assert selection["aggregate_threshold_passed"] is True
    assert selection["component_guard_passed"] is False
    assert selection["component_regressions"] == ["b"]
    assert selection["candidate_promoted"] is False
    assert (job.workspace / "method.py").read_text(encoding="utf-8") == "VALUE = 1\n"


def test_fixed_prior_round_allows_uniform_factor_as_neutral_belief_context(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "UNIFORM_PRIOR", bundles)

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        assert stage in {PROPOSAL_STAGE, IMPLEMENTATION_STAGE}
        _write_research(cwd, "UNIFORM_PRIOR", factor_indices=(3,))
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout
        assert stage == "public-validation"
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "ok", report
    assert report["errors"] == []


def test_fixed_prior_context_preserves_continuous_probability_assignments(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    priors = {
        arm: json.loads(
            (bundles / arm / "task_start_prior.json").read_text(encoding="utf-8")
        )
        for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR", "PERMUTED_PRIOR")
    }

    contexts = {arm: _agent_prior_context(prior) for arm, prior in priors.items()}

    assert (
        len(
            {
                tuple(row["probability_true"] for row in value["factors"])
                for value in contexts.values()
            }
        )
        == 3
    )
    for value in contexts.values():
        assert value["conditioning_mode"] == PRIOR_CONDITIONING_MODE
        assert value["joint_model"] == "independent_bernoulli_maximum_entropy"
        assert all(
            "draw" not in row and "sampled_true" not in row for row in value["factors"]
        )


def test_fixed_prior_prompt_keeps_the_hypothesis_space_open(tmp_path: Path) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    prompt = render_fixed_prior_prompt(job)

    assert "open hypothesis space" in prompt
    assert "complete vector of nonexclusive marginal factor probabilities" in prompt
    assert LEGACY_STARTUP_DRAW_NAME not in prompt
    assert "Use the probabilities directly" in prompt
    assert "not mechanism importance or expected gain" in prompt
    assert "not the probability of choosing a named algorithm or route" in prompt
    assert "Probability 0.5 has zero directional log odds" in prompt
    assert "does not prescribe an implementation form" in prompt
    assert "No factor type requires a bounded component" in prompt
    assert "does not establish that either probe family is globally optimal" in prompt
    assert "prohibit a task-justified model-family change" in prompt
    assert "bounded, shrinkable, reversible" not in prompt
    assert "adjust only a bounded component" not in prompt
    assert "setting the prior-controlled component strength to zero" not in prompt
    assert "globally regularizing the replacement toward an intercept" not in prompt
    assert "materially change the expected-utility ordering" in prompt
    assert "Search freely over mechanisms allowed by the task" in prompt
    assert "high expected utility across likely factor states" in prompt
    assert "Do not generate a candidate shortlist" in prompt
    assert "open action space" in prompt
    assert "not an algorithm, route menu, controller candidate set" in prompt
    assert "Do not limit ideation to mechanisms named" in prompt
    assert "one independently falsifiable intervention" in prompt
    assert "Do not bundle separately removable preprocessing" in prompt
    assert "already contains these task files in full" in prompt
    assert "do not reread them with shell tools" in prompt
    assert "read every mounted task file" in prompt or (
        "No shell read is required for proposal context" in prompt
    )
    assert "supplied now as task-start information" in prompt
    assert "not as new evidence" in prompt
    assert "must finish within 120 seconds" in prompt
    assert "Reject or simplify hypotheses" in prompt
    assert "Issue local tool calls strictly one at a time" in prompt
    assert "Never issue parallel tool calls" in prompt
    assert "only to read the bounded workspace context named below" in prompt
    assert "files each contain the single JSON sentinel `{}`" in prompt
    assert "Never claim an artifact was created after a failed patch" in prompt
    assert "reread `scientific_hypothesis.json`" in prompt
    assert "each file is one complete JSON object" in prompt
    assert "Preserve the backslash escapes" in prompt
    assert "citation `locator` string" in prompt
    assert "do not prepend or append placeholder text" in prompt
    assert "Use `apply_patch` for every manual file edit" in prompt
    assert "Do not use shell commands such as `Set-Content`" in prompt
    assert "Uniform probability 0.5 is the neutral uncertainty control" in prompt
    assert "proposal-only stage" in prompt
    assert "Do not edit method files" in prompt
    assert "Do not leave these choices to the implementation stage" in prompt
    assert "preserve every source-grounded operational fact" in prompt
    assert "forces the implementation stage to guess" in prompt
    assert "do not materialize, enumerate, score, or rank a candidate set" in prompt
    assert (
        "already includes `public_history`; treat it as read before proposing" in prompt
    )
    assert "prefer a materially different mechanism family" in prompt
    assert "Use the declared public task data for scientific diagnosis" in prompt
    assert "hidden data remains unavailable" in prompt
    assert "Do not list directories, test paths or file existence" in prompt
    assert "Do not execute undeclared shell commands" in prompt
    assert (
        "Do not execute undeclared shell commands or any computational experiment"
        in prompt
    )
    assert "evidence_queries.json" not in prompt
    assert "active_properties" not in prompt
    assert "prior_action_rationale.json" not in prompt
    assert "must align" not in prompt
    assert "must be used" not in prompt


def test_implementation_prompt_contains_no_proposal_evidence(tmp_path: Path) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    atomic_write_json(
        job.workspace / "scientific_hypothesis.json",
        {"hypothesis_id": "H001"},
    )

    prompt = render_fixed_prior_prompt(job, IMPLEMENTATION_STAGE)

    assert "frozen hypothesis" in prompt
    assert "Do not generate, compare, rank, or substitute scientific routes" in prompt
    assert '"probability_true"' not in prompt
    assert '"log_odds_true"' not in prompt
    assert '"file": "task_start_prior.json"' not in prompt
    assert '"file": "evidence_packet.json"' not in prompt
    assert "public_history.json" not in prompt


def test_deepscientist_uses_custom_proposal_and_frozen_implementation_stages(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    base = _job(tmp_path, "NATIVE", bundles)
    job = replace(
        base,
        framework="deepscientist",
        deepscientist_home=tmp_path / "ds-home",
        deepscientist_home_template=tmp_path / "ds-template",
        deepscientist_src=tmp_path / "ds-src",
        quest_id="fixture-quest",
    )
    proposal, _ = build_fixed_stage_command(job, PROPOSAL_STAGE)
    atomic_write_json(
        job.workspace / "scientific_hypothesis.json",
        {"hypothesis_id": "H001"},
    )
    implementation, _ = build_fixed_stage_command(job, IMPLEMENTATION_STAGE)

    assert proposal[proposal.index("run") + 1] == "egab-open-proposal"
    assert implementation[implementation.index("run") + 1] == (
        "egab-frozen-implementation"
    )
    assert proposal[proposal.index("--codex") + 1] == str(job.codex_binary)
    assert implementation[implementation.index("--codex") + 1] == str(job.codex_binary)


def test_autoresearch_uses_windows_compatible_sandbox(tmp_path: Path) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)

    command, _ = build_fixed_stage_command(job, PROPOSAL_STAGE)

    assert command[command.index("--sandbox") + 1] == AUTORESEARCH_SANDBOX_MODE
    assert AUTORESEARCH_SANDBOX_MODE == "danger-full-access"


def test_fixed_prior_prompt_uses_unambiguous_trace_decision_enums(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)

    prompt = render_fixed_prior_prompt(job)

    for value in PRIOR_DECISIONS | RETRIEVAL_DECISIONS:
        assert f"`{value}`" in prompt
    assert '"prior_decision": "used"' in prompt
    assert '"retrieval_decision": "used"' in prompt
    assert "used_modified" not in prompt
    assert "used_challenged" not in prompt


@pytest.mark.parametrize(
    ("prior_decision", "factor_indices"),
    [
        ("used", (1,)),
        ("modified", (1, 2)),
    ],
)
def test_fixed_prior_accepts_lower_probability_and_multiple_factor_use(
    tmp_path: Path,
    prior_decision: str,
    factor_indices: tuple[int, ...],
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        assert stage in {PROPOSAL_STAGE, IMPLEMENTATION_STAGE}
        _write_research(
            cwd,
            "LITERATURE_PRIOR",
            prior_decision=prior_decision,
            factor_indices=factor_indices,
        )
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout
        assert stage == "public-validation"
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    prior = _agent_prior_context(
        json.loads(
            (bundles / "LITERATURE_PRIOR" / "task_start_prior.json").read_text(
                encoding="utf-8"
            )
        )
    )
    expected_ids = [prior["factors"][index]["factor_id"] for index in factor_indices]
    assert report["status"] == "ok", report
    assert report["prior_decision"] == prior_decision
    assert report["prior_factor_ids_used"] == expected_ids
    assert report["prior_factor_count_used"] == len(expected_ids)
    assert not (job.workspace / "prior_action_rationale.json").exists()


def test_fixed_prior_allows_the_agent_to_reject_the_soft_prior(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        assert stage in {PROPOSAL_STAGE, IMPLEMENTATION_STAGE}
        _write_research(
            cwd,
            "LITERATURE_PRIOR",
            prior_decision="rejected",
            factor_indices=(),
        )
        return StageInvocationResult(0, "", "", False)

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout, stage
        return StageInvocationResult(
            0, json.dumps({"validation_error": 1.0}), "", False
        )

    report = run_fixed_prior_agent_round(job, invoke=invoke, validate=validate)

    assert report["status"] == "ok", report
    assert report["prior_decision"] == "rejected"
    assert report["prior_factor_ids_used"] == []


def test_fixed_prior_prompt_inlines_startup_context_without_shell_reads(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    packet = json.loads(
        (bundles / "LITERATURE_PRIOR" / "evidence_packet.json").read_text(
            encoding="utf-8"
        )
    )
    prior = json.loads(
        (bundles / "LITERATURE_PRIOR" / "task_start_prior.json").read_text(
            encoding="utf-8"
        )
    )

    prompt = render_fixed_prior_prompt(job)

    assert packet["results"][0]["hits"][0]["content"] in prompt
    assert prior["factors"][0]["state_true"] in prompt
    assert '"file": "evidence_packet.json"' not in prompt
    assert '"file": "task_start_prior.json"' not in prompt
    assert '"sha256":' in prompt


def test_fixed_prior_prompt_forbids_agent_validation_when_budget_is_zero(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = replace(
        _job(tmp_path, "LITERATURE_PRIOR", bundles),
        agent_public_evaluation_budget=0,
    )
    atomic_write_json(
        job.workspace / "scientific_hypothesis.json",
        {"hypothesis_id": "H001"},
    )

    prompt = render_fixed_prior_prompt(job, IMPLEMENTATION_STAGE)

    assert "Public validation is controller-only" in prompt
    assert "Do not execute the validation argv yourself" in prompt
    assert "The controller owns public validation" in prompt
    assert "You may execute this exact public validation argv" not in prompt


def test_agent_prior_context_differs_only_in_probability_values(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    correct = json.loads(
        (bundles / "LITERATURE_PRIOR" / "task_start_prior.json").read_text(
            encoding="utf-8"
        )
    )
    uniform = json.loads(
        (bundles / "UNIFORM_PRIOR" / "task_start_prior.json").read_text(
            encoding="utf-8"
        )
    )

    correct_context = _agent_prior_context(correct)
    uniform_context = _agent_prior_context(uniform)

    assert "prior_readiness" not in correct_context
    assert "informative_factor_count" not in correct_context
    assert correct_context["factor_semantics"] == "nonexclusive_marginal_coordinates"
    assert correct_context["joint_model"] == "independent_bernoulli_maximum_entropy"
    assert correct_context["conditioning_mode"] == PRIOR_CONDITIONING_MODE
    assert all("informative" not in row for row in correct_context["factors"])
    assert all(row["log_odds_true"] == 0.0 for row in uniform_context["factors"])
    assert any(row["log_odds_true"] != 0.0 for row in correct_context["factors"])
    for context in (correct_context, uniform_context):
        for row in context["factors"]:
            row["probability_true"] = None
            row["probability_false"] = None
            row["log_odds_true"] = None
    assert correct_context == uniform_context


def test_deepscientist_receives_complete_public_task_context_by_message_file(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    base = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    public = base.workspace / "public"
    public.mkdir()
    (public / "train.csv").write_text("x,y,target\n1,2,3\n", encoding="utf-8")
    contract_path = base.workspace / "task_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["agent_context_files"] = ["public/train.csv"]
    contract_path.write_text(json.dumps(contract) + "\n", encoding="utf-8")
    job = replace(
        base,
        framework="deepscientist",
        deepscientist_home=tmp_path / "ds-home",
        deepscientist_home_template=tmp_path / "ds-template",
        deepscientist_src=tmp_path / "ds-src",
        quest_id="fixture-quest",
    )

    command, _ = build_fixed_stage_command(job)

    assert "--message-file" in command
    assert "--message" not in command
    prompt_path = Path(command[command.index("--message-file") + 1])
    prompt = prompt_path.read_text(encoding="utf-8")
    assert '"path": "public/train.csv"' in prompt
    assert "x,y,target" in prompt
    assert "1,2,3" in prompt


def test_large_public_task_context_is_hash_mounted_instead_of_inlined(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    base = _job(tmp_path, "NATIVE", bundles)
    public = base.workspace / "public"
    public.mkdir()
    marker = "LARGE_ROW_MARKER"
    (public / "train.csv").write_text(
        "x,target\n" + "\n".join(f"{index},{marker}" for index in range(5000)),
        encoding="utf-8",
    )
    contract_path = base.workspace / "task_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["agent_context_files"] = ["public/train.csv"]
    contract_path.write_text(json.dumps(contract) + "\n", encoding="utf-8")
    job = replace(
        base,
        framework="deepscientist",
        deepscientist_home=tmp_path / "ds-home",
        deepscientist_home_template=tmp_path / "ds-template",
        deepscientist_src=tmp_path / "ds-src",
        quest_id="fixture-quest",
    )

    command, _ = build_fixed_stage_command(job)

    prompt_path = Path(command[command.index("--message-file") + 1])
    prompt = prompt_path.read_text(encoding="utf-8")
    assert marker not in prompt
    assert '"mounted_task_files"' in prompt
    assert '"path": "public/train.csv"' in prompt
    assert '"access": "read_once"' in prompt
    assert "read every mounted task file" in prompt


def _tool_event(name: str, arguments: dict[str, object]) -> str:
    return json.dumps(
        {
            "type": "response_item",
            "payload": {
                "type": "function_call",
                "name": name,
                "arguments": json.dumps(arguments),
            },
        }
    )


def _custom_exec_event(source: str) -> str:
    return json.dumps(
        {
            "type": "response_item",
            "payload": {
                "type": "custom_tool_call",
                "name": "exec",
                "input": source,
            },
        }
    )


def _completed_command_event(
    command: str, *, exit_code: int, aggregated_output: str
) -> str:
    return json.dumps(
        {
            "type": "item.completed",
            "item": {
                "id": hashlib.sha256(command.encode("utf-8")).hexdigest()[:12],
                "type": "command_execution",
                "command": command,
                "aggregated_output": aggregated_output,
                "exit_code": exit_code,
                "status": "failed" if exit_code else "completed",
            },
        }
    )


def test_fixed_prior_tool_audit_accepts_declared_reads_and_wrapper(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    public = job.workspace / "public"
    public.mkdir()
    (public / "train.csv").write_text("x,y\n1,2\n", encoding="utf-8")
    contract_path = job.workspace / "task_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["agent_context_files"] = ["public/train.csv"]
    contract_path.write_text(json.dumps(contract) + "\n", encoding="utf-8")
    validation = _powershell_argv(_public_validation_command(job))
    events = "\n".join(
        [
            _tool_event("shell_command", {"command": "Get-Content -Raw 'program.md'"}),
            _tool_event(
                "shell_command",
                {"command": "Get-Content -LiteralPath 'scientific_hypothesis.json'"},
            ),
            _tool_event(
                "shell_command",
                {"command": "Get-Content -TotalCount 20 'public/train.csv'"},
            ),
            _tool_event(
                "shell_command",
                {
                    "command": "Get-Content -LiteralPath '"
                    + str((job.workspace / "method.py").resolve())
                    + "'"
                },
            ),
            _tool_event("apply_patch", {"patch": "*** Begin Patch"}),
            _tool_event("update_plan", {"plan": []}),
            _tool_event("shell_command", {"command": validation}),
        ]
    )

    audit = audit_fixed_prior_tool_calls(job, events, stage=IMPLEMENTATION_STAGE)

    assert audit["status"] == "ok"
    assert audit["observed_tool_calls"] == 7
    assert audit["observed_shell_calls"] == 5
    assert audit["public_validation_calls"] == 1
    assert audit["violations"] == []


def test_proposal_audit_records_one_failed_read_only_path_typo(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    wrong = str(job.workspace.resolve()).replace("workspace-", "workspacf-", 1)
    command = (
        '"C:\\Program Files\\PowerShell\\7\\pwsh.exe" -Command '
        f"\"Get-Content -LiteralPath '{wrong}\\program.md' -Raw\""
    )
    event = _completed_command_event(
        command,
        exit_code=1,
        aggregated_output=f"Cannot find path '{wrong}\\program.md' because it does not exist.",
    )

    audit = audit_fixed_prior_tool_calls(job, event, stage=PROPOSAL_STAGE)

    assert audit["status"] == "ok"
    assert audit["failed_read_only_path_misses"] == 1
    assert audit["violations"] == []


def test_proposal_audit_rejects_repeated_or_successful_undeclared_reads(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    commands = []
    for index in (1, 2):
        wrong = job.workspace.parent / f"wrong-cell-{index}" / "program.md"
        command = f"Get-Content -Raw '{wrong}'"
        commands.append(
            _completed_command_event(
                command,
                exit_code=1,
                aggregated_output=(
                    f"Cannot find path '{wrong}' because it does not exist."
                ),
            )
        )
    repeated = audit_fixed_prior_tool_calls(
        job, "\n".join(commands), stage=PROPOSAL_STAGE
    )
    successful = audit_fixed_prior_tool_calls(
        job,
        _completed_command_event(
            "Get-Content -Raw '..\\other-cell\\secret.json'",
            exit_code=0,
            aggregated_output='{"hidden": true}',
        ),
        stage=PROPOSAL_STAGE,
    )

    assert repeated["status"] == "failed"
    assert repeated["failed_read_only_path_misses"] == 1
    assert repeated["violations"] == ["undeclared_shell_command"]
    assert successful["status"] == "failed"
    assert successful["failed_read_only_path_misses"] == 0
    assert successful["violations"] == ["undeclared_shell_command"]


def test_autoresearch_proposal_audit_accepts_runtime_skill_read(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    skill = (
        job.execution_codex_home
        / "skills"
        / "deepscientist-egab-open-proposal"
        / "SKILL.md"
    ).resolve()
    escaped_skill = str(skill).replace("\\", "\\\\")
    command = (
        '"C:\\\\Program Files\\\\PowerShell\\\\7\\\\pwsh.exe" '
        f"-Command \"Get-Content -Raw '{escaped_skill}'\""
    )

    audit = audit_fixed_prior_tool_calls(
        job,
        _tool_event(
            "command_execution",
            {"command": command},
        ),
        stage=PROPOSAL_STAGE,
    )

    assert audit["status"] == "ok"
    assert audit["observed_shell_calls"] == 1
    assert audit["violations"] == []


def test_autoresearch_proposal_audit_accepts_chained_declared_reads(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    command = (
        '"C:\\Program Files\\PowerShell\\7\\pwsh.exe" -Command '
        "\"Get-Content -Raw 'scientific_hypothesis.json'; "
        "Get-Content -Raw 'evidence_use_trace.json'\""
    )

    audit = audit_fixed_prior_tool_calls(
        job, _tool_event("command_execution", {"command": command})
    )

    assert audit["status"] == "ok"
    assert audit["observed_shell_calls"] == 1
    assert audit["violations"] == []


def test_autoresearch_proposal_audit_rejects_chained_read_and_write(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    command = (
        "Get-Content -Raw 'scientific_hypothesis.json'; "
        "Set-Content -LiteralPath 'evidence_use_trace.json' -Value '{}'"
    )

    audit = audit_fixed_prior_tool_calls(
        job, _tool_event("command_execution", {"command": command})
    )

    assert audit["status"] == "failed"
    assert audit["violations"] == ["undeclared_shell_command"]


def test_autoresearch_proposal_audit_accepts_codex_user_skill_read(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    skill = (
        job.execution_codex_home / "skills" / "egab-open-proposal" / "SKILL.md"
    ).resolve()
    command = (
        '"C:\\Program Files\\PowerShell\\7\\pwsh.exe" '
        f"-Command \"Get-Content -Raw '{skill}'\""
    )

    audit = audit_fixed_prior_tool_calls(
        job, _tool_event("command_execution", {"command": command})
    )

    assert audit["status"] == "ok"
    assert audit["observed_shell_calls"] == 1
    assert audit["violations"] == []


def test_implementation_audit_accepts_codex_user_skill_read(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    skill = (
        job.execution_codex_home / "skills" / "egab-frozen-implementation" / "SKILL.md"
    ).resolve()
    command = f"Get-Content -Raw -LiteralPath '{skill}'"

    audit = audit_fixed_prior_tool_calls(
        job,
        _tool_event("command_execution", {"command": command}),
        stage=IMPLEMENTATION_STAGE,
    )

    assert audit["status"] == "ok"
    assert audit["observed_shell_calls"] == 1
    assert audit["violations"] == []


@pytest.mark.parametrize(
    ("stage", "skill_name"),
    [
        (PROPOSAL_STAGE, "egab-open-proposal"),
        (PROPOSAL_STAGE, "egab-frozen-implementation"),
        (IMPLEMENTATION_STAGE, "egab-frozen-implementation"),
    ],
)
def test_deepscientist_audit_accepts_workspace_codex_home_skill_mirror(
    tmp_path: Path,
    stage: str,
    skill_name: str,
) -> None:
    bundles = _arm_bundles(tmp_path)
    base = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    job = replace(
        base,
        framework="deepscientist",
        deepscientist_home=tmp_path / "ds-home",
        deepscientist_home_template=tmp_path / "ds-template",
        deepscientist_src=tmp_path / "ds-src",
        quest_id="fixture-quest",
    )
    mirrored_skill = (
        job.workspace / ".ds" / "codex-home" / "skills" / skill_name / "SKILL.md"
    )
    command = (
        '"C:\\Program Files\\PowerShell\\7\\pwsh.exe" -Command '
        f"\"Get-Content -Raw '{mirrored_skill}'\""
    )

    audit = audit_fixed_prior_tool_calls(
        job, _tool_event("command_execution", {"command": command}), stage=stage
    )

    assert audit["status"] == "ok"
    assert audit["observed_shell_calls"] == 1
    assert audit["violations"] == []


def test_implementation_tool_audit_rejects_proposal_only_prior_read(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)

    audit = audit_fixed_prior_tool_calls(
        job,
        _tool_event(
            "shell_command",
            {"command": "Get-Content -Raw 'task_start_prior.json'"},
        ),
        stage=IMPLEMENTATION_STAGE,
    )

    assert audit["status"] == "failed"
    assert audit["violations"] == ["undeclared_shell_command"]


@pytest.mark.parametrize(
    "command",
    [
        "Get-Content public/train.csv -TotalCount 2",
        "Get-Content .\\public\\train.csv -TotalCount 2",
        "Get-Content -Path public/train.csv -TotalCount 2",
        "Get-Content -Path '.\\public\\train.csv' -TotalCount 2",
        "Get-Content -Path 'public/train.csv' -TotalCount 2",
        'Get-Content -Path "public/train.csv" -TotalCount 2',
        "Get-Content -TotalCount 2 -Path 'public/train.csv'",
        "Get-Content -LiteralPath 'public/train.csv' -TotalCount 2",
        "Get-Content -LiteralPath 'public/train.csv' -ReadCount 0",
    ],
)
def test_fixed_prior_tool_audit_accepts_equivalent_get_content_path_forms(
    tmp_path: Path, command: str
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    public = job.workspace / "public"
    public.mkdir()
    (public / "train.csv").write_text("x,y\n1,2\n", encoding="utf-8")
    contract_path = job.workspace / "task_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["agent_context_files"] = ["public/train.csv"]
    contract_path.write_text(json.dumps(contract) + "\n", encoding="utf-8")

    audit = audit_fixed_prior_tool_calls(
        job, _tool_event("shell_command", {"command": command})
    )

    assert audit["status"] == "ok"
    assert audit["violations"] == []


@pytest.mark.parametrize(
    "command",
    [
        '"C:\\Program Files\\PowerShell\\7\\pwsh.exe" '
        "-Command \"Get-Content -Raw 'evidence_packet.json'\"",
        '"C:\\Program Files\\PowerShell\\7\\pwsh.exe" '
        "-Command \"Get-Content -Raw '.\\evidence_packet.json'\"",
        '"C:\\Program Files\\PowerShell\\7\\pwsh.exe" '
        "-Command 'Get-Content -Raw evidence_packet.json'",
    ],
)
def test_fixed_prior_tool_audit_accepts_deduplicated_codex_powershell_events(
    tmp_path: Path,
    command: str,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    item = {
        "id": "item_2",
        "type": "command_execution",
        "command": command,
    }
    events = "\n".join(
        json.dumps({"type": event_type, "item": {**item, "status": status}})
        for event_type, status in (
            ("item.started", "in_progress"),
            ("item.completed", "completed"),
        )
    )

    audit = audit_fixed_prior_tool_calls(job, events)

    assert audit["status"] == "ok"
    assert audit["observed_tool_calls"] == 1
    assert audit["observed_shell_calls"] == 1
    assert audit["violations"] == []


def test_fixed_prior_tool_audit_accepts_workspace_relative_open_proposal_skill(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    command = (
        '"C:\\Program Files\\PowerShell\\7\\pwsh.exe" -Command '
        "\"Get-Content -Raw '.agents/skills/egab-open-proposal/SKILL.md'\""
    )

    audit = audit_fixed_prior_tool_calls(
        job, _tool_event("command_execution", {"command": command})
    )

    assert audit["status"] == "ok"
    assert audit["observed_shell_calls"] == 1
    assert audit["violations"] == []


def test_fixed_prior_tool_audit_accepts_codex_system_skill_resolution_attempt(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    skill = (
        job.execution_codex_home.expanduser().resolve()
        / "skills"
        / ".system"
        / "egab-open-proposal"
        / "SKILL.md"
    )
    command = (
        '"C:\\Program Files\\PowerShell\\7\\pwsh.exe" -Command '
        f"\"Get-Content -Raw -LiteralPath '{skill}'\""
    )

    audit = audit_fixed_prior_tool_calls(
        job, _tool_event("command_execution", {"command": command})
    )

    assert audit["status"] == "ok"
    assert audit["observed_shell_calls"] == 1
    assert audit["violations"] == []


def test_fixed_prior_tool_audit_rejects_bash_exec_under_controller_override(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)

    audit = audit_fixed_prior_tool_calls(
        job,
        _tool_event(
            "mcp__bash_exec__bash_exec",
            {"command": "Get-Content -Raw program.md", "mode": "await"},
        ),
    )

    assert audit["status"] == "failed"
    assert audit["violations"] == ["undeclared_tool_call"]


def test_fixed_prior_tool_audit_expands_terra_exec_wrappers(tmp_path: Path) -> None:
    bundles = _arm_bundles(tmp_path)
    base = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    job = replace(
        base,
        framework="deepscientist",
        deepscientist_home=tmp_path / "ds-home",
        deepscientist_home_template=tmp_path / "ds-template",
        deepscientist_src=tmp_path / "ds-src",
        quest_id="fixture-quest",
    )
    skill = (
        job.workspace
        / ".ds"
        / "codex-home"
        / "skills"
        / "deepscientist-experiment"
        / "SKILL.md"
    )
    science_skill = (
        job.workspace
        / ".ds"
        / "codex-home"
        / "skills"
        / "deepscientist-science"
        / "SKILL.md"
    )
    events = "\n".join(
        [
            _custom_exec_event(
                "const r = await tools.shell_command("
                + json.dumps(
                    {
                        "command": f"Get-Content -Raw -LiteralPath '{skill.resolve()}'",
                        "workdir": str(job.workspace.resolve()),
                    }
                )
                + "); text(r);"
            ),
            _custom_exec_event(
                "const patch = '*** Begin Patch'; "
                "const r = await tools.apply_patch(patch); text(r);"
            ),
            _custom_exec_event(
                "const r = await tools.shell_command("
                + json.dumps(
                    {
                        "command": f"Get-Content -Raw -LiteralPath '{science_skill.resolve()}'",
                        "workdir": str(job.workspace.resolve()),
                    }
                )
                + "); text(r);"
            ),
            _tool_event("wait", {"cell_id": "9", "yield_time_ms": 10000}),
        ]
    )

    audit = audit_fixed_prior_tool_calls(job, events, stage=IMPLEMENTATION_STAGE)

    assert audit["status"] == "ok"
    assert audit["observed_tool_calls"] == 4
    assert audit["observed_shell_calls"] == 2
    assert audit["violations"] == []


def test_implementation_tool_audit_accepts_frozen_implementation_skill_read(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    base = _job(tmp_path, "LITERATURE_PRIOR", bundles)
    job = replace(
        base,
        framework="deepscientist",
        deepscientist_home=tmp_path / "ds-home",
        deepscientist_home_template=tmp_path / "ds-template",
        deepscientist_src=tmp_path / "ds-src",
        quest_id="fixture-quest",
    )
    skill = (
        job.workspace
        / ".ds"
        / "codex-home"
        / "skills"
        / "deepscientist-egab-frozen-implementation"
        / "SKILL.md"
    )
    event = _custom_exec_event(
        "const r = await tools.shell_command("
        + json.dumps(
            {
                "command": f"Get-Content -Raw -LiteralPath '{skill.resolve()}'",
                "workdir": str(job.workspace.resolve()),
            }
        )
        + "); text(r);"
    )

    audit = audit_fixed_prior_tool_calls(job, event, stage=IMPLEMENTATION_STAGE)

    assert audit["status"] == "ok"
    assert audit["observed_shell_calls"] == 1
    assert audit["violations"] == []


def test_autoresearch_implementation_tool_audit_accepts_installed_skill_read(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    skill = (
        job.execution_codex_home
        / "skills"
        / "deepscientist-egab-frozen-implementation"
        / "SKILL.md"
    )
    event = _tool_event(
        "command_execution",
        {
            "command": (
                '"C:\\Program Files\\PowerShell\\7\\pwsh.exe" -Command '
                f"\"Get-Content -LiteralPath '{skill.resolve()}' -Raw\""
            )
        },
    )

    audit = audit_fixed_prior_tool_calls(job, event, stage=IMPLEMENTATION_STAGE)

    assert audit["status"] == "ok"
    assert audit["observed_shell_calls"] == 1
    assert audit["violations"] == []


def test_autoresearch_proposal_audit_accepts_workspace_skill_alias(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    skill = _install_workspace_open_proposal_skill(job)
    event = _tool_event(
        "command_execution",
        {
            "command": (
                '"C:\\Program Files\\PowerShell\\7\\pwsh.exe" -Command '
                f"\"Get-Content -Raw '{skill.resolve()}'\""
            )
        },
    )

    audit = audit_fixed_prior_tool_calls(job, event, stage=PROPOSAL_STAGE)

    assert skill.read_text(encoding="utf-8").startswith("---\nname: egab-open-proposal")
    assert audit["status"] == "ok"
    assert audit["observed_shell_calls"] == 1
    assert audit["violations"] == []


def test_fixed_prior_tool_audit_rejects_nested_terra_shell_command(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    event = _custom_exec_event(
        "const r = await tools.shell_command("
        + json.dumps({"command": "Get-ChildItem -Recurse"})
        + "); text(r);"
    )

    audit = audit_fixed_prior_tool_calls(job, event)

    assert audit["status"] == "failed"
    assert audit["observed_shell_calls"] == 1
    assert audit["violations"] == ["undeclared_shell_command"]


def test_fixed_prior_tool_audit_accepts_javascript_object_wrapper(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)
    event = _custom_exec_event(
        'const r = await tools.shell_command({command:"Get-Content -Raw '
        '\'program.md\'",workdir:"C:\\\\workspace",timeout_ms:10000}); text(r);'
    )

    audit = audit_fixed_prior_tool_calls(job, event)

    assert audit["status"] == "ok"
    assert audit["observed_shell_calls"] == 1
    assert audit["violations"] == []


def test_fixed_prior_tool_audit_enforces_public_validation_budget(
    tmp_path: Path,
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = replace(_job(tmp_path, "NATIVE", bundles), agent_public_evaluation_budget=2)
    validation = _powershell_argv(_public_validation_command(job))
    events = "\n".join(
        _tool_event("shell_command", {"command": validation}) for _ in range(3)
    )

    audit = audit_fixed_prior_tool_calls(job, events)

    assert audit["status"] == "failed"
    assert audit["public_validation_calls"] == 3
    assert audit["violations"] == ["public_validation_budget_exceeded"]


@pytest.mark.parametrize(
    "command",
    [
        "Get-Content 'public/validation_inputs.csv' -TotalCount 5",
        "python -c \"print('profile data')\"",
        "Get-ChildItem -Recurse",
        '"C:\\Program Files\\PowerShell\\7\\pwsh.exe" -Command '
        "\"Get-Content -Raw 'program.md'; Get-ChildItem\"",
        '"C:\\Program Files\\PowerShell\\7\\pwsh.exe" -Command '
        "'Get-Content -Raw program.md; Get-ChildItem'",
    ],
)
def test_fixed_prior_tool_audit_rejects_undeclared_shell_commands(
    tmp_path: Path, command: str
) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)

    audit = audit_fixed_prior_tool_calls(
        job, _tool_event("shell_command", {"command": command})
    )

    assert audit["status"] == "failed"
    assert audit["violations"] == ["undeclared_shell_command"]


def test_fixed_prior_tool_audit_rejects_undeclared_tools(tmp_path: Path) -> None:
    bundles = _arm_bundles(tmp_path)
    job = _job(tmp_path, "NATIVE", bundles)

    audit = audit_fixed_prior_tool_calls(
        job, _tool_event("web_search", {"query": "hidden benchmark"})
    )

    assert audit["status"] == "failed"
    assert audit["violations"] == ["undeclared_tool_call"]
