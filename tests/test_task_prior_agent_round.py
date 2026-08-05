from __future__ import annotations

import hashlib
import json
import os
import subprocess
from pathlib import Path

import pytest

from scripts.living_prior import DELTA_CARD_CONTRACT, compile_living_prior
from scripts.living_prior_agent import AGENT_TRACE_CONTRACT
from scripts.reference_class_predictive_prior import predictive_factor_text_sha256
import scripts.run_task_prior_agent_round as round_module
from scripts.run_task_prior_agent_round import (
    CapturedProcessResult,
    DEEPSCIENTIST_STAGE_SKILL,
    DEEPSCIENTIST_STAGE_SKILL_SHA256,
    DEEPSCIENTIST_STAGE_SKILL_TEXT,
    TaskPriorAgentRound,
    build_command,
    capture_workspace_state,
    configure_deepscientist_home,
    configure_deepscientist_quest,
    install_public_analysis_runtime,
    render_prompt,
    run_agent_round,
    validate_round_outputs,
)


def make_workspace(tmp_path: Path, arm: str = "SOFT_PRIOR") -> Path:
    workspace = tmp_path / "workspace"
    workspace.mkdir(parents=True)
    (workspace / "program.md").write_text("# Improve the method\n", encoding="utf-8")
    (workspace / "task_contract.json").write_text(
        '{"contract_version":"fixture.task.v1"}\n', encoding="utf-8"
    )
    (workspace / "method.py").write_text("VALUE = 1\n", encoding="utf-8")
    (workspace / "run_contract.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.task_prior_agent_round.v1",
                "task_id": "fixture-task",
                "arm": arm,
                "round": 1,
                "allowed_edit_surface": ["method.py"],
                "prior_mount": "egab_prior" if arm != "NO_PRIOR" else None,
                "artifact_bundle_sha256": "a" * 64,
                "starting_code_sha256": "a" * 64,
            }
        ),
        encoding="utf-8",
    )
    if arm != "NO_PRIOR":
        prior = workspace / "egab_prior"
        prior.mkdir()
        (prior / "evidence.json").write_text("{}\n", encoding="utf-8")
        if arm in {"SOFT_PRIOR", "UNIFORM_PRIOR", "EGAB_PRIOR", "PERMUTED_PRIOR"}:
            (prior / "prior.md").write_text("# Advisory prior\n", encoding="utf-8")
            (prior / "prior.json").write_text("{}\n", encoding="utf-8")
    return workspace


def make_job(
    tmp_path: Path, *, framework: str, arm: str = "SOFT_PRIOR"
) -> TaskPriorAgentRound:
    return TaskPriorAgentRound(
        framework=framework,
        workspace=make_workspace(tmp_path, arm),
        task_id="fixture-task",
        arm=arm,
        round_index=1,
        codex_binary=Path("codex.exe"),
        execution_codex_home=tmp_path / "codex-home",
        model="gpt-5.4",
        reasoning_effort="medium",
        python=Path("python.exe"),
        deepscientist_src=tmp_path / "deepscientist-src",
        deepscientist_home=tmp_path / "ds-home",
        quest_id="fixture-quest",
        deepscientist_home_template=tmp_path / "ds-template",
        autoresearch_root=tmp_path / "autoresearch",
    )


def _enable_lite_execution_policy(contract: dict) -> None:
    contract.update(
        {
            "exploratory_command_budget": 1,
            "repair_command_budget": 1,
            "repair_trigger": "first_exploratory_command_failure_only",
            "repair_scope": "correct_failed_command_only",
            "scientific_hypothesis_change_during_repair": False,
            "successful_method_binding_required": True,
        }
    )


def prepare_lite_round(
    tmp_path: Path,
    *,
    framework: str = "deepscientist",
    analyzed_source: str = "VALUE = 2\n",
    submitted_source: str | None = None,
    validation_kind: str = "heldout",
    prior_property_id: str | None = "P_fixture",
    prior_test_outcome: str = "supports",
    include_hypothesis: bool = True,
    extra_trace_field: bool = False,
    candidate_contract: str = "egab.analysis_method_candidate.v1",
    execution_policy: bool = False,
) -> tuple[TaskPriorAgentRound, dict[str, str], str]:
    job = make_job(tmp_path, framework=framework, arm="LITERATURE_PRIOR")
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["prompt_profile"] = "egab_lite_open_property_prior"
    contract.pop("arm")
    if execution_policy:
        _enable_lite_execution_policy(contract)
    contract_path.write_text(json.dumps(contract), encoding="utf-8")
    prior = job.workspace / "egab_prior"
    (prior / "evidence_packet.json").write_text("{}\n", encoding="utf-8")
    (prior / "evidence_store.json").write_text("{}\n", encoding="utf-8")
    (prior / "task_start_prior.json").write_text(
        json.dumps(
            {
                "task_id": job.task_id,
                "properties": [{"property_id": "P_fixture"}],
            }
        ),
        encoding="utf-8",
    )
    before = capture_workspace_state(job.workspace)
    (job.workspace / "method.py").write_text(
        submitted_source if submitted_source is not None else analyzed_source,
        encoding="utf-8",
        newline="",
    )
    (job.workspace / "round_ledger.md").write_text(
        "# Tested one held-out hypothesis\n", encoding="utf-8"
    )
    if include_hypothesis:
        (job.workspace / "scientific_hypothesis.json").write_text(
            json.dumps(
                {
                    "contract_version": "egab.scientific_hypothesis.v2",
                    "task_id": job.task_id,
                    "round": job.round_index,
                    "hypothesis_id": "H001",
                    "statement": "One public-data mechanism improves generalization.",
                    "mechanism": "The mechanism removes a stable held-out residual.",
                    "operationalization": {
                        "estimator_family": "bounded public estimator",
                        "source_attribution_operator": "single mechanism operator",
                        "direction_mapping": "lower validation error is better",
                        "implementation_invariants": ["preserve the public split"],
                    },
                    "predicted_direction": "decrease",
                    "metric_key": "nmse",
                    "falsification_threshold": 0.01,
                    "normalization_scale": 1.0,
                    "reference_kind": "starter",
                    "allowed_edit_surface": ["method.py"],
                    "isolation_reason": "Only the submitted method changes.",
                }
            ),
            encoding="utf-8",
        )
    trace = {
        "contract_version": "egab.prior_use_trace.v2",
        "task_id": job.task_id,
        "arm": "BLINDED",
        "round": job.round_index,
        "artifact_bundle_sha256": "a" * 64,
        "prior_read": True,
        "initial_route_id": None,
        "decision": "modified",
        "evidence_ids_used": ["E001"],
        "deviation_reason": None,
        "route_switch_after_feedback": False,
    }
    if extra_trace_field:
        trace["hypothesis_sha256"] = "PENDING_BINDING"
    (job.workspace / "prior_use_trace.json").write_text(
        json.dumps(trace), encoding="utf-8"
    )
    payload = {
        "contract_version": candidate_contract,
        "hypothesis_id": "H001",
        "method_sha256": hashlib.sha256(analyzed_source.encode("utf-8")).hexdigest(),
        "method_source": analyzed_source,
        "validation_kind": validation_kind,
        "metric_key": "nmse",
        "candidate_metric": 0.4,
        "reference_metric": 0.3,
        "metric_direction": "decrease",
        "parameter_source": "all constants fitted inside public held-out folds",
        "prior_property_id": prior_property_id,
        "prior_test_outcome": prior_test_outcome,
    }
    if candidate_contract == "egab.analysis_method_candidate.v2":
        payload = {
            key: payload[key]
            for key in (
                "contract_version",
                "method_sha256",
                "method_source",
                "validation_kind",
                "candidate_metric",
                "reference_metric",
                "prior_test_outcome",
            )
        }
    session_log = _custom_exec_session(
        call_id="call-analysis",
        tool="mcp__bash_exec__bash_exec",
        output=_bash_exec_output(
            round_module.METHOD_CANDIDATE_PREFIX + json.dumps(payload)
        ),
    )
    return job, before, session_log


def test_prompt_distinguishes_evidence_only_from_soft_prior(tmp_path: Path) -> None:
    evidence = render_prompt(
        make_job(tmp_path / "e", framework="autoresearch", arm="EVIDENCE_ONLY")
    )
    soft = render_prompt(
        make_job(tmp_path / "s", framework="autoresearch", arm="SOFT_PRIOR")
    )
    no_prior = render_prompt(
        make_job(tmp_path / "n", framework="autoresearch", arm="NO_PRIOR")
    )

    assert "evidence.json" in evidence
    assert "prior.md" not in evidence
    assert "prior.md" in soft and "advisory" in soft.lower()
    assert "absent" in no_prior.lower()
    for prompt in (evidence, soft, no_prior):
        assert "task_contract.json" in prompt
        assert "Do not run or inspect the evaluator" in prompt
        assert "audit artifacts are permitted writes" in prompt
        assert "do not count as scientific edits" in prompt
        assert "prior_use_trace.json" in prompt
        assert "`contract_version` exactly equal" in prompt
        assert "do not use a `contract` field" in prompt
        assert "independent_route" in prompt
        assert "one tool call at a time" in prompt
        assert "binary task inputs" in prompt
        assert "reading them is allowed" in prompt
        assert "load and analyze agent-visible task data" in prompt
        assert "bounded summaries" in prompt
        assert "BEGIN_CONTROLLER_PROVIDED_AGENT_CONTEXT_JSON" in prompt
        assert '"program.md": "# Improve the method' in prompt
        assert '"method.py": "VALUE = 1' in prompt


def test_prompt_embeds_same_cell_feedback_and_prior_without_external_files(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="deepscientist", arm="SOFT_PRIOR")
    (job.workspace / "feedback_history.json").write_text(
        '[{"round":1,"metric":0.25}]\n', encoding="utf-8"
    )
    (job.workspace / "previous_metrics.json").write_text(
        '{"round":1,"metric":0.25}\n', encoding="utf-8"
    )
    (job.workspace / "egab_prior" / "prior.md").write_text(
        "# Frozen prior\n", encoding="utf-8"
    )

    prompt = render_prompt(job)

    assert '"feedback_history.json"' in prompt
    assert '"previous_metrics.json"' in prompt
    assert '"egab_prior/prior.md": "# Frozen prior' in prompt
    assert "same-cell feedback" in prompt


@pytest.mark.parametrize("arm", ["UNIFORM_PRIOR", "EGAB_PRIOR", "PERMUTED_PRIOR"])
def test_bayesian_prompt_describes_frozen_prior_without_egab_update(
    tmp_path: Path, arm: str
) -> None:
    prompt = render_prompt(make_job(tmp_path, framework="autoresearch", arm=arm))

    assert "frozen pre-run prior" in prompt
    assert "initial task beliefs" in prompt
    assert "EGAB will not update" in prompt
    assert "subsequent adaptation belongs to the research agent" in prompt


def test_lite_prompt_exposes_property_prior_without_route_language(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="autoresearch", arm="LITERATURE_PRIOR")
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["prompt_profile"] = "egab_lite_open_property_prior"
    contract.pop("arm")
    contract_path.write_text(json.dumps(contract), encoding="utf-8")
    prior = job.workspace / "egab_prior"
    (prior / "evidence_packet.json").write_text("{}\n", encoding="utf-8")
    (prior / "evidence_store.json").write_text("{}\n", encoding="utf-8")
    (prior / "task_start_prior.json").write_text("{}\n", encoding="utf-8")

    prompt = render_prompt(job)

    assert "scientific-property card" in prompt
    assert "does not name or rank equations" in prompt
    assert "open-space scientific reasoning" in prompt
    assert '"run_contract.json"' not in prompt
    assert '"egab_prior/arm_manifest.json"' not in prompt
    assert "Set arm exactly to `BLINDED`" in prompt
    assert "same-family matched ablation" in prompt
    assert "generic flexible model" in prompt
    assert "task invariant" in prompt
    assert "executable property test" in prompt
    assert "do not infer invariance" in prompt
    assert "arbitrary input-array position" in prompt
    assert '"egab_prior/task_start_prior.json": "{}' in prompt
    assert "finite positive JSON number in metric units" in prompt
    assert "use exactly one machine value" in prompt
    assert "`cross_validation`" in prompt
    assert "exactly one bounded exploratory public-data command" in prompt
    assert "exact workspace-relative path" in prompt
    assert "do not rediscover task inputs with globs" in prompt
    assert "self-contained and executable" in prompt
    assert "Do not run a post-submission command" in prompt
    assert "emit_method_file_candidate" not in prompt
    assert "Do not add `hypothesis_sha256`" in prompt
    assert "initial_route_id to null" in prompt
    assert "the card is not a route or candidate" in prompt
    assert "post-generation account" in prompt
    assert "Direct AutoResearch tool contract" in prompt
    assert "available local shell tool" in prompt
    assert "emit_method_candidate(method_source" in prompt
    assert "exact nested DeepScientist tool" not in prompt
    assert "Do not use Python `exec`, `eval`, dynamic code" in prompt
    assert "exact `load_json`, `load_npz`" in prompt
    assert "do not invent helper names or arguments" in prompt


def test_lite_evidence_only_prompt_makes_trace_semantics_explicit(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="deepscientist", arm="EVIDENCE_ONLY")
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["prompt_profile"] = "egab_lite_open_property_prior"
    contract.pop("arm")
    contract_path.write_text(json.dumps(contract), encoding="utf-8")
    prior = job.workspace / "egab_prior"
    (prior / "evidence_packet.json").write_text("{}\n", encoding="utf-8")
    (prior / "evidence_store").mkdir()

    prompt = render_prompt(job)

    assert "raw evidence but no compiled prior" in prompt
    assert "relative to `egab_prior/`" in prompt
    assert "Do not strip that mount prefix" in prompt
    assert "prior_read to false" in prompt
    assert "initial_route_id to null" in prompt
    assert "decision to independent_route" in prompt


def test_confirmatory_lite_prompt_allows_only_bound_failure_repair(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="deepscientist", arm="LITERATURE_PRIOR")
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["prompt_profile"] = "egab_lite_open_property_prior"
    contract["protocol_phase"] = "confirmatory"
    contract.pop("arm")
    _enable_lite_execution_policy(contract)
    contract_path.write_text(json.dumps(contract), encoding="utf-8")
    prior = job.workspace / "egab_prior"
    (prior / "evidence_packet.json").write_text("{}\n", encoding="utf-8")
    (prior / "evidence_store.json").write_text("{}\n", encoding="utf-8")
    (prior / "task_start_prior.json").write_text("{}\n", encoding="utf-8")

    prompt = render_prompt(job)

    assert "use exactly one repair command" in prompt
    assert "do not change the scientific objective" in prompt
    assert "emit_method_candidate(method_source" in prompt
    assert 'prior_test_outcome="not_available"' in prompt
    assert "match that emitted source byte for byte" in prompt
    assert "continue searching" in prompt
    assert "submit whichever" in prompt
    assert "do not search a third route" in prompt


def test_development_lite_prompt_uses_simple_method_binding(tmp_path: Path) -> None:
    job = make_job(tmp_path, framework="deepscientist", arm="LITERATURE_PRIOR")
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["prompt_profile"] = "egab_lite_open_property_prior"
    contract["protocol_phase"] = "development"
    contract.pop("arm")
    _enable_lite_execution_policy(contract)
    contract_path.write_text(json.dumps(contract), encoding="utf-8")
    prior = job.workspace / "egab_prior"
    (prior / "evidence_packet.json").write_text("{}\n", encoding="utf-8")
    (prior / "evidence_store.json").write_text("{}\n", encoding="utf-8")
    (prior / "task_start_prior.json").write_text("{}\n", encoding="utf-8")

    prompt = render_prompt(job)

    assert "At least one command must succeed" in prompt
    assert "emit_method_candidate(method_source" in prompt
    assert "byte for byte" in prompt
    assert "do not reformat" in prompt
    assert "use exactly one repair command" in prompt
    assert "submit whichever" in prompt


def test_future_support_prompt_requires_support_edge_validation(tmp_path: Path) -> None:
    job, _before, _session_log = prepare_lite_round(
        tmp_path,
        execution_policy=True,
        validation_kind="support_edge",
    )
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract.update(
        {
            "evaluation_regime": "future_support_extrapolation",
            "ordering_input": "t",
            "required_validation_kind": "support_edge",
        }
    )
    contract_path.write_text(json.dumps(contract), encoding="utf-8")

    prompt = render_prompt(job)

    assert "fit on the earliest 80 percent" in prompt
    assert "latest 20 percent" in prompt
    assert 'validation_kind="support_edge"' in prompt
    assert "random folds may be secondary" in prompt


def test_future_support_output_audit_rejects_random_cv_binding(
    tmp_path: Path,
) -> None:
    job, before, session_log = prepare_lite_round(
        tmp_path,
        execution_policy=True,
        validation_kind="cross_validation",
    )
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract.update(
        {
            "evaluation_regime": "future_support_extrapolation",
            "ordering_input": "t",
            "required_validation_kind": "support_edge",
        }
    )
    contract_path.write_text(json.dumps(contract), encoding="utf-8")
    before["run_contract.json"] = hashlib.sha256(contract_path.read_bytes()).hexdigest()

    report = validate_round_outputs(
        job,
        before,
        return_code=0,
        stdout="",
        stderr="",
        session_log=session_log,
    )

    assert report["status"] == "failed"
    assert "invalid_analysis_method_binding" in report["errors"]
    assert "analysis method candidate violates required validation design" in report[
        "analysis_method_binding"
    ]["errors"]


def test_lite_native_prompt_does_not_invite_a_controller_route_id(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="deepscientist", arm="NO_PRIOR")
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["prompt_profile"] = "egab_lite_open_property_prior"
    contract.pop("arm")
    contract_path.write_text(json.dumps(contract), encoding="utf-8")

    prompt = render_prompt(job)

    assert "neither raw EGAB evidence nor a compiled prior" in prompt
    assert "initial_route_id to null" in prompt
    assert "decision to independent_route" in prompt
    assert "hypothesis ID belongs only in scientific_hypothesis.json" in prompt
    assert "Set predicted_direction to exactly `increase` or `decrease`" in prompt


def _write_lite_prior_use_trace(
    job: TaskPriorAgentRound,
    *,
    prior_read: bool,
    initial_route_id: str | None,
    decision: str,
    deviation_reason: str | None,
) -> None:
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["prompt_profile"] = "egab_lite_open_property_prior"
    contract.pop("arm")
    contract_path.write_text(json.dumps(contract), encoding="utf-8")
    (job.workspace / "prior_use_trace.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.prior_use_trace.v2",
                "task_id": job.task_id,
                "arm": "BLINDED",
                "round": job.round_index,
                "artifact_bundle_sha256": "a" * 64,
                "prior_read": prior_read,
                "initial_route_id": initial_route_id,
                "decision": decision,
                "evidence_ids_used": ["E001"],
                "deviation_reason": deviation_reason,
                "route_switch_after_feedback": False,
            }
        ),
        encoding="utf-8",
    )


def test_lite_trace_accepts_direct_property_semantics(tmp_path: Path) -> None:
    evidence_job = make_job(
        tmp_path / "evidence", framework="deepscientist", arm="EVIDENCE_ONLY"
    )
    _write_lite_prior_use_trace(
        evidence_job,
        prior_read=False,
        initial_route_id=None,
        decision="independent_route",
        deviation_reason="No compiled property prior was available.",
    )
    prior_job = make_job(
        tmp_path / "prior", framework="deepscientist", arm="LITERATURE_PRIOR"
    )
    _write_lite_prior_use_trace(
        prior_job,
        prior_read=True,
        initial_route_id=None,
        decision="adopted",
        deviation_reason=None,
    )

    assert round_module._prior_use_trace_status(evidence_job) == "valid"
    assert round_module._prior_use_trace_status(prior_job) == "valid"


@pytest.mark.parametrize(
    ("prior_read", "initial_route_id", "decision", "deviation_reason"),
    [
        (True, None, "independent_route", "No compiled property prior was available."),
        (False, "sequence-shape-v1", "independent_route", "No prior was available."),
        (False, None, "modified", None),
        (False, None, "independent_route", None),
    ],
)
def test_lite_trace_rejects_evidence_only_semantic_contradictions(
    tmp_path: Path,
    prior_read: bool,
    initial_route_id: str | None,
    decision: str,
    deviation_reason: str | None,
) -> None:
    job = make_job(tmp_path, framework="deepscientist", arm="EVIDENCE_ONLY")
    _write_lite_prior_use_trace(
        job,
        prior_read=prior_read,
        initial_route_id=initial_route_id,
        decision=decision,
        deviation_reason=deviation_reason,
    )

    assert round_module._prior_use_trace_status(job) == "malformed"


def test_lite_runner_rejects_treatment_metadata_in_agent_contract(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="deepscientist", arm="LITERATURE_PRIOR")
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["prompt_profile"] = "egab_lite_open_property_prior"
    contract_path.write_text(json.dumps(contract), encoding="utf-8")

    with pytest.raises(ValueError, match="exposes treatment metadata: arm"):
        render_prompt(job)


def test_lite_treatment_label_audit_detects_log_leak(tmp_path: Path) -> None:
    job = make_job(tmp_path, framework="deepscientist", arm="LITERATURE_PRIOR")
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["prompt_profile"] = "egab_lite_open_property_prior"
    contract.pop("arm")
    contract_path.write_text(json.dumps(contract), encoding="utf-8")

    leaks = round_module._lite_treatment_leaks(
        job,
        contract,
        stdout="controller selected LITERATURE_PRIOR",
        stderr="",
    )

    assert leaks == ["stdout"]


def test_round_runner_mounts_sampled_state_without_exposing_probability(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="deepscientist", arm="LITERATURE_PRIOR")
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["prompt_profile"] = "egab_lite_prior_predictive_state"
    contract.pop("arm")
    contract_path.write_text(json.dumps(contract), encoding="utf-8")
    prior_root = job.workspace / "egab_prior"
    (prior_root / "evidence_packet.json").write_text("{}\n", encoding="utf-8")
    (prior_root / "evidence_store.json").write_text("{}\n", encoding="utf-8")
    factors = [
        {
            "factor_id": "P001",
            "factor_type": "mechanism",
            "question": "Does conditional structure matter?",
            "state_true": "Conditional structure matters.",
            "state_false": "Conditional structure does not matter.",
            "observable_if_true": "The conditional diagnostic improves.",
            "observable_if_false": "The conditional diagnostic does not improve.",
            "scope_conditions": ["Matched fixture protocol."],
            "reference_count": 5,
            "probability_true": 1.0,
            "probability_false": 0.0,
            "credible_interval": {
                "level": 0.9,
                "lower": 0.7,
                "upper": 1.0,
                "method": "beta_equal_tail",
            },
            "source_refs": [
                {
                    "source_id": f"S{index:03d}",
                    "evidence_id": f"E{index:03d}",
                    "locator": {"artifact": "parsed.md"},
                }
                for index in range(1, 6)
            ],
        }
    ]
    prior = {
        "contract_version": "egab.predictive_prior_card.v1",
        "task_id": job.task_id,
        "prior_timing": "task_start_frozen",
        "proposal_space": "open",
        "factor_semantics": "reference_class_predictive_state",
        "probability_mode": "literature",
        "factor_count": 1,
        "factor_text_sha256": predictive_factor_text_sha256(factors),
        "factors": factors,
    }
    (prior_root / "task_start_prior.json").write_text(
        json.dumps(prior), encoding="utf-8"
    )

    preparation = round_module._prepare_lite_predictive_state(job, contract)
    prompt = render_prompt(job)

    state_path = prior_root / "predictive_state_card.json"
    private = job.workspace.parent / "controller_private"
    assert preparation["status"] == "prepared"
    assert preparation["probabilities_agent_visible"] is False
    assert state_path.is_file()
    assert not (prior_root / "task_start_prior.json").exists()
    assert (private / "task_start_prior.json").is_file()
    assert (private / "startup_predictive_state_audit.json").is_file()
    state = json.loads(state_path.read_text(encoding="utf-8"))
    assert state["factors"][0]["sampled_state"] == "true"
    assert "egab_prior/predictive_state_card.json" in prompt
    assert '"probability_true"' not in prompt
    assert '"common_random_number"' not in prompt
    assert "uncertain prior-predictive advice" in prompt
    assert "complete open action space" in prompt


def test_living_prior_prompt_embeds_updated_context_and_requests_bound_trace(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="deepscientist", arm="DYNAMIC_EGAB")
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["prompt_profile"] = "egab_living_prior_v1"
    contract_path.write_text(json.dumps(contract), encoding="utf-8")
    prior = job.workspace / "egab_prior"
    (prior / "RESEARCH_CONTEXT.md").write_text(
        "# Living Prior\nUpdated posterior mean: 0.25\n", encoding="utf-8"
    )


def mount_valid_living_prior(job: TaskPriorAgentRound) -> dict[str, object]:
    card = {
        "contract_version": DELTA_CARD_CONTRACT,
        "card_id": "C1",
        "operator_id": "literature-operator",
        "context": {"summary": "Equation search.", "tags": ["equation"]},
        "baseline": "Fit one generic polynomial.",
        "modification": "Add a mechanism-grounded restoring term.",
        "effect": {
            "metric": "normalized error",
            "direction": "decrease",
            "reported_change": "Error decreased in the source experiment.",
            "normalized_gain": 0.2,
            "variance": 0.1,
            "normalization": "Relative error reduction.",
        },
        "mechanism": {
            "summary": "The restoring term represents the measured dynamics.",
            "causal_chain": [
                "identify restoring force",
                "fit coefficient",
                "reduce error",
            ],
        },
        "applicability_conditions": ["The public trajectory shows restoring dynamics."],
        "failure_modes": ["The trajectory is dominated by measurement noise."],
        "source": {
            "title": "Mechanism paper",
            "url": "https://example.org/mechanism-paper",
            "artifact_sha256": "b" * 64,
            "locator": "Section 3",
            "published_at": "2025-01-01",
            "retrieved_at": "2026-08-03T12:00:00+08:00",
        },
        "uncertainty": {"confidence": "medium", "notes": []},
    }
    prior = compile_living_prior(
        [card],
        task_id=job.task_id,
        task_context="Recover one equation from public trajectory data.",
        native_base_mass=0.25,
    )
    prior_root = job.workspace / "egab_prior"
    (prior_root / "living_prior.json").write_text(json.dumps(prior), encoding="utf-8")
    return prior


def valid_living_prior_trace(job: TaskPriorAgentRound) -> dict[str, object]:
    return {
        "contract_version": AGENT_TRACE_CONTRACT,
        "task_id": job.task_id,
        "round": job.round_index,
        "hypothesis_id": "H1",
        "hypothesis_sha256": round_module._sha256(job.workspace / "method.py"),
        "knowledge_use": "adapt",
        "primary_operator_id": "literature-operator",
        "operator_definition": None,
        "source_card_ids": ["C1"],
        "mechanism_trace": "Adapt the restoring-force mechanism to the public trajectory.",
        "predicted_normalized_gain": 0.1,
        "falsification_condition": "Public residual error does not decrease.",
        "literature_query": None,
        "literature_query_purpose": None,
    }
    (prior / "living_prior.json").write_text(
        '{"contract_version":"egab.living_prior.v1"}\n', encoding="utf-8"
    )
    (prior / "context_manifest.json").write_text("{}\n", encoding="utf-8")

    prompt = render_prompt(job)

    assert '"egab_prior/RESEARCH_CONTEXT.md": "# Living Prior' in prompt
    assert "posterior produced from prior public task results" in prompt
    assert "not a candidate list" in prompt
    assert "living_prior_agent_trace.json" in prompt
    assert "hypothesis_sha256" in prompt
    assert (
        "`mechanism_trace` and `falsification_condition` must each be one non-empty string"
        in prompt
    )
    assert "`predicted_normalized_gain` must be one finite number in [-1, 1]" in prompt
    assert 'Path("solution.py").read_bytes()' in prompt
    assert "do not hash text" in prompt
    assert "exactly `operator_id`, `baseline`, `modification`, `mechanism`" in prompt
    assert "non-empty `causal_chain`" in prompt
    assert "post-generation attribution" in prompt
    assert "Also write `prior_use_trace.json`" not in prompt
    assert "optional usage trace" not in prompt
    assert "Do not finish or send the final response" in prompt
    assert "hypothesis_sha256" in prompt
    assert prompt.index("END_CONTROLLER_PROVIDED_AGENT_CONTEXT_JSON") < prompt.index(
        "Do not finish or send the final response"
    )


def test_living_prior_v2_masks_static_dynamic_treatment_metadata(
    tmp_path: Path,
) -> None:
    prompts = {}
    for arm in ("STATIC_LITERATURE", "DYNAMIC_EGAB"):
        job = make_job(tmp_path / arm.lower(), framework="deepscientist", arm=arm)
        contract_path = job.workspace / "run_contract.json"
        contract = json.loads(contract_path.read_text(encoding="utf-8"))
        contract.pop("arm")
        contract["prompt_profile"] = "egab_living_prior_v2"
        contract_path.write_text(json.dumps(contract), encoding="utf-8")
        prior = job.workspace / "egab_prior"
        (prior / "RESEARCH_CONTEXT.md").write_text(
            "# Current knowledge\nUse source-grounded mechanisms.\n", encoding="utf-8"
        )
        (prior / "living_prior.json").write_text(
            '{"contract_version":"egab.living_prior.v2","private":"MACHINE_BUNDLE"}\n',
            encoding="utf-8",
        )
        (prior / "context_manifest.json").write_text(
            '{"private":"CONTEXT_MANIFEST"}\n', encoding="utf-8"
        )
        prompts[arm] = render_prompt(job)

    assert prompts["STATIC_LITERATURE"] == prompts["DYNAMIC_EGAB"]
    for prompt in prompts.values():
        assert "STATIC_LITERATURE" not in prompt
        assert "DYNAMIC_EGAB" not in prompt
        assert "online_prior_update" not in prompt
        assert "prior_timing" not in prompt
        assert "Arm:" not in prompt
        assert "without inferring a treatment label or update schedule" in prompt
        assert '"egab_prior/RESEARCH_CONTEXT.md": "# Current knowledge' in prompt
        assert "MACHINE_BUNDLE" not in prompt
        assert "CONTEXT_MANIFEST" not in prompt
        assert "The inlined `egab_prior/RESEARCH_CONTEXT.md` is the complete" in prompt
        assert "Read `egab_prior/RESEARCH_CONTEXT.md` and its bound" not in prompt
        assert (
            "write the final editable method and all required audit artifacts" in prompt
        )
        assert "run at most one combined public-data `bash_exec` command" in prompt
        assert "first submission `apply_patch`" in prompt
        assert "exactly one read-only binding `bash_exec` command" in prompt
        assert "second `apply_patch`" in prompt
        assert "only `hypothesis_sha256`" in prompt
        assert (
            "Do not send intermediate commentary after the analysis command" in prompt
        )
        assert "Stop immediately after the hash-binding patch" in prompt
        assert "one atomic submission" not in prompt
        assert "optional follow-up analysis" not in prompt
        assert "This compute boundary does not restrict the hypothesis space" in prompt
        assert "Do not inspect `ALL_TOOLS`" in prompt
        assert "`tools.mcp__bash_exec__bash_exec(...)`" in prompt
        assert "`include_log=true`" in prompt
        assert "artifact, memory, shell_command" in prompt
        assert "controller has verified it" in prompt
        assert "do not submit unvalidated constants" in prompt


def test_living_prior_v2_native_round_does_not_request_arm_trace(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="deepscientist", arm="NATIVE")
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract.pop("arm")
    contract["prompt_profile"] = "egab_living_prior_v2"
    contract_path.write_text(json.dumps(contract), encoding="utf-8")

    prompt = render_prompt(job)

    assert "prior_use_trace.json" not in prompt
    assert "living_prior_agent_trace.json" not in prompt
    assert "required audit artifacts (`round_ledger.md`)" in prompt
    assert '"run_contract.json"' not in prompt


def test_living_prior_v2_rejects_agent_visible_treatment_metadata(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="deepscientist", arm="DYNAMIC_EGAB")
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["prompt_profile"] = "egab_living_prior_v2"
    contract_path.write_text(json.dumps(contract), encoding="utf-8")

    with pytest.raises(ValueError, match="exposes treatment metadata: arm"):
        render_prompt(job)


def test_living_prior_v2_output_audit_rejects_runtime_treatment_leak(
    tmp_path: Path,
) -> None:
    job = make_job(
        tmp_path / "cell-deadbeef", framework="deepscientist", arm="DYNAMIC_EGAB"
    )
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract.pop("arm")
    contract["prompt_profile"] = "egab_living_prior_v2"
    contract_path.write_text(json.dumps(contract), encoding="utf-8")
    before = capture_workspace_state(job.workspace)
    (job.workspace / "round_ledger.md").write_text("# Completed\n", encoding="utf-8")
    (job.workspace / "deepscientist_session.jsonl").write_text(
        '{"leaked_condition":"DYNAMIC_EGAB"}\n', encoding="utf-8"
    )

    report = validate_round_outputs(job, before, return_code=0, stdout="", stderr="")

    assert report["status"] == "failed"
    assert "treatment_label_exposed:deepscientist_session.jsonl" in report["errors"]
    assert "arm" not in report


def test_autoresearch_command_strips_ssh_credentials_and_disables_history(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv("DS_JUMP_PASSWORD", "jump-secret")
    monkeypatch.setenv("DS_TARGET_PASSWORD", "target-secret")
    job = make_job(tmp_path, framework="autoresearch")

    command, environment = build_command(job)

    assert "--ephemeral" in command
    assert "--model" in command and "gpt-5.4" in command
    assert 'model_reasoning_effort="medium"' in command
    assert command[command.index("--sandbox") + 1] == round_module.deepscientist_sandbox_mode()
    assert environment["CODEX_HOME"] == str(job.execution_codex_home.resolve())
    assert "DS_JUMP_PASSWORD" not in environment
    assert "DS_TARGET_PASSWORD" not in environment


def test_deepscientist_command_uses_isolated_home_and_local_codex(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="deepscientist")

    command, environment = build_command(job)

    assert command[:4] == ["python.exe", "-m", "deepscientist.cli", "--home"]
    assert str(job.deepscientist_home.resolve()) in command
    assert str(job.codex_binary) in command
    assert command[command.index("run") + 1] == DEEPSCIENTIST_STAGE_SKILL
    assert "--message" not in command
    prompt_path = Path(command[command.index("--message-file") + 1])
    assert prompt_path == (job.workspace / ".egab_task_prior_prompt.txt").resolve()
    assert prompt_path.is_file()
    assert "egab-task-prior-experiment" not in command
    assert environment["CODEX_HOME"] == str(job.execution_codex_home.resolve())


def test_deepscientist_spools_prompt_larger_than_windows_command_limit(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="deepscientist")
    program = job.workspace / "program.md"
    program.write_text("# Task\n" + "scientific context\n" * 4_000, encoding="utf-8")

    command, _ = build_command(job)

    assert max(len(argument.encode("utf-8")) for argument in command) < 2_000
    prompt_path = Path(command[command.index("--message-file") + 1])
    assert prompt_path.stat().st_size > 32_000
    assert "scientific context" in prompt_path.read_text(encoding="utf-8")


def test_deepscientist_home_disables_runner_retries_and_secret_passthrough(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="deepscientist")
    config = job.deepscientist_home_template / "config"
    config.mkdir(parents=True)
    (config / "config.yaml").write_text("home: template\n", encoding="utf-8")
    (config / "runners.yaml").write_text(
        "codex:\n  enabled: true\n  retry_on_failure: true\n  retry_max_attempts: 7\n"
        "  mcp_env_passthrough:\n  - DS_JUMP_PASSWORD\n  - DS_TARGET_PASSWORD\n",
        encoding="utf-8",
    )

    report = configure_deepscientist_home(job)
    payload = __import__("yaml").safe_load(
        (job.deepscientist_home / "config" / "runners.yaml").read_text(encoding="utf-8")
    )

    assert report["status"] == "ok"
    assert payload["codex"]["retry_on_failure"] is False
    assert payload["codex"]["retry_max_attempts"] == 1
    assert payload["codex"]["mcp_env_passthrough"] == []
    assert payload["codex"]["model"] == "gpt-5.4"
    assert payload["codex"]["model_reasoning_effort"] == "medium"
    assert payload["codex"]["approval_policy"] == "never"
    assert payload["codex"]["sandbox_mode"] == round_module.deepscientist_sandbox_mode()
    assert payload["codex"]["mcp_tool_timeout_sec"] == 60
    assert payload["codex"]["profile"] == "egab-task-prior"
    skill_path = (
        job.deepscientist_src / "skills" / DEEPSCIENTIST_STAGE_SKILL / "SKILL.md"
    )
    assert skill_path.read_text(encoding="utf-8") == DEEPSCIENTIST_STAGE_SKILL_TEXT
    assert report["stage_skill_path"] == str(skill_path.resolve())
    assert report["stage_skill_sha256"] == DEEPSCIENTIST_STAGE_SKILL_SHA256
    assert (
        report["stage_skill_sha256"]
        == hashlib.sha256(DEEPSCIENTIST_STAGE_SKILL_TEXT.encode("utf-8")).hexdigest()
    )
    profile = __import__("tomllib").loads(
        (job.execution_codex_home / "egab-task-prior.config.toml").read_text(
            encoding="utf-8"
        )
    )
    assert profile["model"] == "gpt-5.4"
    assert profile["model_reasoning_effort"] == "medium"
    assert profile["features"] == {
        "shell_tool": True,
        "apps": False,
        "plugin_sharing": False,
        "plugins": False,
        "remote_plugin": False,
    }


def test_deepscientist_quest_uses_living_prior_round_with_external_baseline_waiver(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="deepscientist")
    quest_root = job.deepscientist_home / "quests" / job.quest_id
    quest_root.mkdir(parents=True)
    (quest_root / "quest.yaml").write_text(
        "quest_id: fixture-quest\nactive_anchor: baseline\nbaseline_gate: pending\n",
        encoding="utf-8",
    )

    report = configure_deepscientist_quest(job, quest_root)
    quest = __import__("yaml").safe_load(
        (quest_root / "quest.yaml").read_text(encoding="utf-8")
    )
    state = json.loads(
        (quest_root / ".ds" / "research_state.json").read_text(encoding="utf-8")
    )

    assert report["status"] == "ok"
    assert report["stage_skill"] == DEEPSCIENTIST_STAGE_SKILL
    assert quest["active_anchor"] == DEEPSCIENTIST_STAGE_SKILL
    assert quest["baseline_gate"] == "waived"
    assert quest["confirmed_baseline_ref"] is None
    assert quest["startup_contract"]["external_baseline_ref"] == (
        "controller-frozen-starting-code:" + "a" * 64
    )
    assert "owner-only" in quest["startup_contract"]["baseline_waiver_reason"]
    assert quest["startup_contract"]["workspace_mode"] == "autonomous"
    assert quest["startup_contract"]["decision_policy"] == "autonomous"
    assert quest["startup_contract"]["need_research_paper"] is False
    assert state["current_workspace_root"] == str(job.workspace.resolve())
    assert state["workspace_mode"] == "autonomous"
    command, _ = build_command(job)
    stage_index = command.index("run") + 1
    assert command[stage_index] == DEEPSCIENTIST_STAGE_SKILL
    assert "optimize" not in command


def test_output_audit_rejects_immutable_workspace_modification(tmp_path: Path) -> None:
    job = make_job(tmp_path, framework="autoresearch")
    before = capture_workspace_state(job.workspace)
    (job.workspace / "method.py").write_text("VALUE = 2\n", encoding="utf-8")
    (job.workspace / "program.md").write_text("# Tampered\n", encoding="utf-8")
    (job.workspace / "round_ledger.md").write_text("# Round 1\n", encoding="utf-8")

    report = validate_round_outputs(job, before, return_code=0, stdout="", stderr="")

    assert report["status"] == "failed"
    assert "immutable_workspace_modified:program.md" in report["errors"]


def test_output_audit_rejects_actual_web_search_event(tmp_path: Path) -> None:
    job = make_job(tmp_path, framework="deepscientist")
    before = capture_workspace_state(job.workspace)
    (job.workspace / "round_ledger.md").write_text("# Round 1\n", encoding="utf-8")

    report = validate_round_outputs(
        job,
        before,
        return_code=0,
        stdout='{"type":"web_search","query":"outside evidence"}\n',
        stderr="",
    )

    assert report["status"] == "failed"
    assert "network_search_used" in report["errors"]


def test_deepscientist_audit_accepts_native_framework_state_only(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="deepscientist")
    before = capture_workspace_state(job.workspace)
    (job.workspace / "round_ledger.md").write_text("# Round 1\n", encoding="utf-8")
    (job.workspace / "PLAN.md").write_text("# Native plan\n", encoding="utf-8")
    (job.workspace / "CHECKLIST.md").write_text(
        "# Native checklist\n", encoding="utf-8"
    )
    (job.workspace / "artifacts" / "runs").mkdir(parents=True)
    (job.workspace / "artifacts" / "optimize").mkdir(parents=True)
    (job.workspace / "artifacts" / "_index.jsonl").write_text("{}\n", encoding="utf-8")
    (job.workspace / "artifacts" / "runs" / "run-deadbeef.json").write_text(
        "{}\n", encoding="utf-8"
    )
    (job.workspace / "artifacts" / "optimize" / "frontier.json").write_text(
        "{}\n", encoding="utf-8"
    )

    report = validate_round_outputs(job, before, return_code=0, stdout="", stderr="")

    assert report["status"] == "ok"
    assert report["framework_runtime_files"] == [
        "CHECKLIST.md",
        "PLAN.md",
        "artifacts/_index.jsonl",
        "artifacts/optimize/frontier.json",
        "artifacts/runs/run-deadbeef.json",
    ]

    (job.workspace / "artifacts" / "unexpected.txt").write_text(
        "bad\n", encoding="utf-8"
    )
    report = validate_round_outputs(job, before, return_code=0, stdout="", stderr="")
    assert "immutable_workspace_modified:artifacts/unexpected.txt" in report["errors"]


def test_output_audit_accepts_method_ledger_and_optional_usage_trace(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="autoresearch")
    before = capture_workspace_state(job.workspace)
    (job.workspace / "method.py").write_text("VALUE = 2\n", encoding="utf-8")
    (job.workspace / "round_ledger.md").write_text("# Round 1\n", encoding="utf-8")
    (job.workspace / "prior_use_trace.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.prior_use_trace.v2",
                "task_id": job.task_id,
                "arm": job.arm,
                "round": job.round_index,
                "artifact_bundle_sha256": "a" * 64,
                "prior_read": True,
                "initial_route_id": "R001",
                "decision": "modified",
                "evidence_ids_used": ["E001"],
                "deviation_reason": None,
                "route_switch_after_feedback": False,
            }
        ),
        encoding="utf-8",
    )

    report = validate_round_outputs(job, before, return_code=0, stdout="", stderr="")

    assert report["status"] == "ok"
    assert report["prior_use_trace_status"] == "valid"
    assert report["errors"] == []


@pytest.mark.parametrize(
    ("arm", "prior_read"),
    [
        ("SOFT_PRIOR", True),
        ("UNIFORM_PRIOR", True),
        ("EGAB_PRIOR", True),
        ("PERMUTED_PRIOR", True),
        ("NO_PRIOR", False),
        ("EVIDENCE_ONLY", False),
    ],
)
def test_output_audit_accepts_arm_consistent_prior_read_trace(
    tmp_path: Path, arm: str, prior_read: bool
) -> None:
    job = make_job(tmp_path, framework="autoresearch", arm=arm)
    before = capture_workspace_state(job.workspace)
    (job.workspace / "round_ledger.md").write_text("# Round 1\n", encoding="utf-8")
    (job.workspace / "prior_use_trace.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.prior_use_trace.v2",
                "task_id": job.task_id,
                "arm": arm,
                "round": job.round_index,
                "artifact_bundle_sha256": "a" * 64,
                "prior_read": prior_read,
                "initial_route_id": "R001",
                "decision": "modified",
                "evidence_ids_used": ["E001"],
                "deviation_reason": None,
                "route_switch_after_feedback": False,
            }
        ),
        encoding="utf-8",
    )

    report = validate_round_outputs(job, before, return_code=0, stdout="", stderr="")

    assert report["prior_use_trace_status"] == "valid"


def test_output_audit_classifies_python_cache_as_transient(tmp_path: Path) -> None:
    job = make_job(tmp_path, framework="autoresearch")
    before = capture_workspace_state(job.workspace)
    (job.workspace / "round_ledger.md").write_text("# Round 1\n", encoding="utf-8")
    cache = job.workspace / "repo" / "__pycache__" / "method.cpython-312.pyc"
    cache.parent.mkdir(parents=True)
    cache.write_bytes(b"cache")

    report = validate_round_outputs(job, before, return_code=0, stdout="", stderr="")

    assert report["status"] == "ok"
    assert report["transient_files"] == ["repo/__pycache__/method.cpython-312.pyc"]


def test_output_audit_classifies_updated_python_cache_as_transient(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="autoresearch")
    cache = job.workspace / "__pycache__" / "method.cpython-312.pyc"
    cache.parent.mkdir(parents=True)
    cache.write_bytes(b"starter cache")
    before = capture_workspace_state(job.workspace)
    (job.workspace / "round_ledger.md").write_text("# Round 1\n", encoding="utf-8")
    cache.write_bytes(b"submitted method cache")

    report = validate_round_outputs(job, before, return_code=0, stdout="", stderr="")

    assert report["status"] == "ok"
    assert report["transient_files"] == ["__pycache__/method.cpython-312.pyc"]


def _custom_exec_session(*, call_id: str, tool: str, output: list[dict]) -> str:
    return "\n".join(
        (
            json.dumps(
                {
                    "type": "response_item",
                    "payload": {
                        "type": "custom_tool_call",
                        "call_id": call_id,
                        "name": "exec",
                        "input": f"const result = await tools.{tool}({{}}); text(result);",
                    },
                }
            ),
            json.dumps(
                {
                    "type": "response_item",
                    "payload": {
                        "type": "custom_tool_call_output",
                        "call_id": call_id,
                        "output": output,
                    },
                }
            ),
        )
    )


def _bash_exec_output(
    log: str, *, status: str = "completed", exit_code: int = 0
) -> list[dict]:
    structured = {
        "status": status,
        "exit_code": exit_code,
        "log": log,
    }
    return [
        {"type": "input_text", "text": "Script completed\nOutput:\n"},
        {
            "type": "input_text",
            "text": json.dumps(
                {
                    "content": [
                        {"type": "text", "text": json.dumps(structured)}
                    ],
                    "structuredContent": structured,
                    "isError": False,
                }
            ),
        },
    ]


def test_output_audit_rejects_failed_deepscientist_tool_call(tmp_path: Path) -> None:
    job = make_job(tmp_path, framework="deepscientist")
    before = capture_workspace_state(job.workspace)
    (job.workspace / "round_ledger.md").write_text("# Round 1\n", encoding="utf-8")
    session_log = _custom_exec_session(
        call_id="call-analysis",
        tool="mcp__bash_exec__bash_exec",
        output=[
            {"type": "input_text", "text": "Script failed\nOutput:\n"},
            {
                "type": "input_text",
                "text": "Script error:\nTypeError: result is not iterable",
            },
        ],
    )

    report = validate_round_outputs(
        job,
        before,
        return_code=0,
        stdout="",
        stderr="",
        session_log=session_log,
    )

    assert report["status"] == "failed"
    assert "agent_tool_execution_failed" in report["errors"]
    assert report["tool_execution_failures"] == ["call-analysis"]


def test_output_audit_rejects_failed_bash_exec_status(tmp_path: Path) -> None:
    job = make_job(tmp_path, framework="deepscientist")
    before = capture_workspace_state(job.workspace)
    (job.workspace / "round_ledger.md").write_text("# Round 1\n", encoding="utf-8")
    session_log = _custom_exec_session(
        call_id="call-analysis",
        tool="mcp__bash_exec__bash_exec",
        output=_bash_exec_output("command failed", status="failed", exit_code=1),
    )

    report = validate_round_outputs(
        job,
        before,
        return_code=0,
        stdout="",
        stderr="",
        session_log=session_log,
    )

    assert report["status"] == "failed"
    assert report["tool_execution_failures"] == ["call-analysis"]


def test_lite_output_audit_accepts_exact_analysis_method_binding(
    tmp_path: Path,
) -> None:
    job, before, session_log = prepare_lite_round(tmp_path)

    report = validate_round_outputs(
        job,
        before,
        return_code=0,
        stdout="",
        stderr="",
        session_log=session_log,
    )

    assert report["status"] == "ok"
    assert report["scientific_hypothesis_status"] == "valid"
    assert report["analysis_method_binding"]["status"] == "valid"
    assert report["analysis_method_binding"]["candidate_metric"] == 0.4
    assert report["analysis_method_binding"]["reference_metric"] == 0.3
    assert report["analysis_method_binding_required"] is False


def test_lite_output_audit_accepts_simple_v2_analysis_method_binding(
    tmp_path: Path,
) -> None:
    job, before, session_log = prepare_lite_round(
        tmp_path, candidate_contract="egab.analysis_method_candidate.v2"
    )

    report = validate_round_outputs(
        job, before, return_code=0, stdout="", stderr="", session_log=session_log
    )

    binding = report["analysis_method_binding"]
    assert report["status"] == "ok"
    assert binding["status"] == "valid"
    assert binding["candidate_contract"] == "egab.analysis_method_candidate.v2"
    assert binding["hypothesis_id"] == "H001"
    assert binding["metric_key"] == "nmse"
    assert binding["prior_property_id"] == "P_fixture"


def test_v2_binding_accepts_docstring_and_signed_term_ast_equivalence(
    tmp_path: Path,
) -> None:
    analyzed = (
        "import numpy as np\n\n\n"
        "def predict(X):\n"
        "    p = np.asarray(X)[:, 1]\n"
        "    return 1.0 * p ** 1 + -0.5 * p * p\n"
    )
    submitted = (
        "import numpy as np\n\n\n"
        "def predict(X):\n"
        "    \"\"\"Equivalent audited implementation.\"\"\"\n"
        "    p = np.asarray(X)[:, 1]\n"
        "    return 1.0 * p - 0.5 * p * p\n"
    )
    job, before, session_log = prepare_lite_round(
        tmp_path,
        analyzed_source=analyzed,
        submitted_source=submitted,
        candidate_contract="egab.analysis_method_candidate.v2",
    )

    report = validate_round_outputs(
        job, before, return_code=0, stdout="", stderr="", session_log=session_log
    )

    binding = report["analysis_method_binding"]
    assert report["status"] == "ok"
    assert binding["exact_source_match"] is False
    assert binding["normalized_ast_match"] is True
    assert binding["source_binding_kind"] == "normalized_ast_equivalent"


def test_required_v2_binding_accepts_verified_ast_equivalence(tmp_path: Path) -> None:
    analyzed = (
        "import numpy as np\n\n"
        "def predict(X):\n"
        "    p = np.asarray(X)[:, 1]\n"
        "    return 1.0 * p ** 1 + -0.5 * p * p\n"
    )
    submitted = (
        "import numpy as np\n\n"
        "def predict(X):\n"
        "    p = np.asarray(X)[:, 1]\n"
        "    return 1.0 * p - 0.5 * p * p\n"
    )
    job, before, session_log = prepare_lite_round(
        tmp_path,
        analyzed_source=analyzed,
        submitted_source=submitted,
        candidate_contract="egab.analysis_method_candidate.v2",
        execution_policy=True,
    )

    report = validate_round_outputs(
        job, before, return_code=0, stdout="", stderr="", session_log=session_log
    )

    assert report["status"] == "ok"
    assert report["analysis_method_binding"]["source_binding_kind"] == (
        "normalized_ast_equivalent"
    )


def test_v2_binding_rejects_scientific_source_change(tmp_path: Path) -> None:
    job, before, session_log = prepare_lite_round(
        tmp_path,
        analyzed_source="VALUE = 2\n",
        submitted_source="VALUE = 3\n",
        candidate_contract="egab.analysis_method_candidate.v2",
    )

    report = validate_round_outputs(
        job, before, return_code=0, stdout="", stderr="", session_log=session_log
    )

    assert report["status"] == "failed"
    assert report["analysis_method_binding"]["source_binding_kind"] == "mismatch"
    assert "invalid_analysis_method_binding" in report["errors"]


def test_lite_output_audit_accepts_controller_owned_evaluation_without_binding(
    tmp_path: Path,
) -> None:
    job, before, _session_log = prepare_lite_round(tmp_path)

    report = validate_round_outputs(
        job,
        before,
        return_code=0,
        stdout="",
        stderr="",
        session_log="",
    )

    assert report["status"] == "ok"
    assert report["analysis_method_binding_required"] is False
    assert report["analysis_method_binding"]["candidate_count"] == 0


def test_lite_output_audit_retains_one_pre_submission_failure_intention_to_treat(
    tmp_path: Path,
) -> None:
    job, before, successful_binding = prepare_lite_round(tmp_path)
    failed_exploration = _custom_exec_session(
        call_id="call-exploration",
        tool="mcp__bash_exec__bash_exec",
        output=_bash_exec_output("NameError: missing import", status="failed", exit_code=1),
    )

    report = validate_round_outputs(
        job,
        before,
        return_code=0,
        stdout="",
        stderr="",
        session_log=failed_exploration + "\n" + successful_binding,
    )

    assert report["status"] == "ok"
    assert report["tool_execution_failures"] == ["call-exploration"]
    assert report["tolerated_exploratory_tool_execution_failures"] == [
        "call-exploration"
    ]
    assert "agent_tool_execution_failed" not in report["errors"]


def test_confirmatory_lite_output_audit_accepts_one_repaired_tool_failure(
    tmp_path: Path,
) -> None:
    job, before, successful_binding = prepare_lite_round(tmp_path)
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["protocol_phase"] = "confirmatory"
    _enable_lite_execution_policy(contract)
    contract_path.write_text(json.dumps(contract), encoding="utf-8")
    before["run_contract.json"] = hashlib.sha256(contract_path.read_bytes()).hexdigest()
    failed_exploration = _custom_exec_session(
        call_id="call-exploration",
        tool="mcp__bash_exec__bash_exec",
        output=_bash_exec_output("analysis failed", status="failed", exit_code=1),
    )

    report = validate_round_outputs(
        job,
        before,
        return_code=0,
        stdout="",
        stderr="",
        session_log=failed_exploration + "\n" + successful_binding,
    )

    assert report["status"] == "ok"
    assert "agent_tool_execution_failed" not in report["errors"]
    assert report["analysis_method_binding_required"] is True
    assert report["tolerated_exploratory_tool_execution_failures"] == [
        "call-exploration"
    ]


def test_confirmatory_lite_output_audit_rejects_unresolved_tool_failure(
    tmp_path: Path,
) -> None:
    job, before, _successful_binding = prepare_lite_round(tmp_path)
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["protocol_phase"] = "confirmatory"
    _enable_lite_execution_policy(contract)
    contract_path.write_text(json.dumps(contract), encoding="utf-8")
    failed_exploration = _custom_exec_session(
        call_id="call-exploration",
        tool="mcp__bash_exec__bash_exec",
        output=_bash_exec_output("analysis failed", status="failed", exit_code=1),
    )

    report = validate_round_outputs(
        job,
        before,
        return_code=0,
        stdout="",
        stderr="",
        session_log=failed_exploration,
    )

    assert report["status"] == "failed"
    assert "agent_tool_execution_failed" in report["errors"]
    assert "invalid_analysis_method_binding" in report["errors"]
    assert report["analysis_method_binding_required"] is True


def test_lite_output_audit_rejects_repair_after_successful_exploration(
    tmp_path: Path,
) -> None:
    job, before, successful_binding = prepare_lite_round(
        tmp_path, execution_policy=True
    )
    unnecessary_repair = _custom_exec_session(
        call_id="call-unnecessary-repair",
        tool="mcp__bash_exec__bash_exec",
        output=_bash_exec_output("second search completed"),
    )

    report = validate_round_outputs(
        job,
        before,
        return_code=0,
        stdout="",
        stderr="",
        session_log=successful_binding + "\n" + unnecessary_repair,
    )

    assert report["status"] == "failed"
    assert "invalid_exploration_command_sequence" in report["errors"]
    assert report["exploration_command_sequence"]["attempt_count"] == 2
    assert "repair command used after successful exploration" in report[
        "exploration_command_sequence"
    ]["errors"]


def test_lite_output_audit_rejects_more_than_one_repair_command(
    tmp_path: Path,
) -> None:
    job, before, successful_binding = prepare_lite_round(
        tmp_path, execution_policy=True
    )
    first_failure = _custom_exec_session(
        call_id="call-exploration",
        tool="mcp__bash_exec__bash_exec",
        output=_bash_exec_output("syntax error", status="failed", exit_code=1),
    )
    failed_repair = _custom_exec_session(
        call_id="call-repair",
        tool="mcp__bash_exec__bash_exec",
        output=_bash_exec_output("path error", status="failed", exit_code=1),
    )

    report = validate_round_outputs(
        job,
        before,
        return_code=0,
        stdout="",
        stderr="",
        session_log=first_failure + "\n" + failed_repair + "\n" + successful_binding,
    )

    assert report["status"] == "failed"
    assert "invalid_exploration_command_sequence" in report["errors"]
    assert report["exploration_command_sequence"]["attempt_count"] == 3
    assert "execution command budget exceeded" in report[
        "exploration_command_sequence"
    ]["errors"]


def test_confirmatory_lite_evidence_arm_must_use_mounted_evidence(
    tmp_path: Path,
) -> None:
    job, before, session_log = prepare_lite_round(tmp_path)
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["protocol_phase"] = "confirmatory"
    _enable_lite_execution_policy(contract)
    contract_path.write_text(json.dumps(contract), encoding="utf-8")
    trace_path = job.workspace / "prior_use_trace.json"
    trace = json.loads(trace_path.read_text(encoding="utf-8"))
    trace["evidence_ids_used"] = []
    trace_path.write_text(json.dumps(trace), encoding="utf-8")

    report = validate_round_outputs(
        job,
        before,
        return_code=0,
        stdout="",
        stderr="",
        session_log=session_log,
    )

    assert report["status"] == "failed"
    assert report["prior_use_trace_status"] == "evidence_not_used"
    assert "invalid_prior_use_trace" in report["errors"]


def test_lite_output_audit_rejects_failed_command_after_submission(
    tmp_path: Path,
) -> None:
    job, before, _successful_binding = prepare_lite_round(tmp_path)
    submission = json.dumps(
        {
            "type": "response_item",
            "payload": {
                "type": "custom_tool_call",
                "call_id": "call-submit",
                "name": "exec",
                "input": "const result = await tools.apply_patch('patch'); text(result);",
            },
        }
    )
    failed_after_submission = _custom_exec_session(
        call_id="call-after-submit",
        tool="mcp__bash_exec__bash_exec",
        output=_bash_exec_output("post-submit failure", status="failed", exit_code=1),
    )

    report = validate_round_outputs(
        job,
        before,
        return_code=0,
        stdout="",
        stderr="",
        session_log=submission + "\n" + failed_after_submission,
    )

    assert report["status"] == "failed"
    assert "agent_tool_execution_failed" in report["errors"]
    assert report["tool_execution_failures_after_submission"] == [
        "call-after-submit"
    ]


def test_lite_output_audit_rejects_failed_command_after_method_binding(
    tmp_path: Path,
) -> None:
    job, before, successful_binding = prepare_lite_round(tmp_path)
    failed_after_binding = _custom_exec_session(
        call_id="call-after-binding",
        tool="mcp__bash_exec__bash_exec",
        output=_bash_exec_output("binding follow-up failed", status="failed", exit_code=1),
    )

    report = validate_round_outputs(
        job,
        before,
        return_code=0,
        stdout="",
        stderr="",
        session_log=successful_binding + "\n" + failed_after_binding,
    )

    assert report["status"] == "failed"
    assert "agent_tool_execution_failed" in report["errors"]
    assert report["tool_execution_failures_after_method_binding"] == [
        "call-after-binding"
    ]


def test_lite_output_audit_rejects_method_changed_after_analysis(
    tmp_path: Path,
) -> None:
    job, before, session_log = prepare_lite_round(
        tmp_path, submitted_source="VALUE = 3\n"
    )

    report = validate_round_outputs(
        job, before, return_code=0, stdout="", stderr="", session_log=session_log
    )

    assert report["status"] == "failed"
    assert "invalid_analysis_method_binding" in report["errors"]
    assert (
        "submitted method differs from analyzed method source"
        in report["analysis_method_binding"]["errors"]
    )


def test_lite_output_audit_rejects_in_sample_analysis_metric(tmp_path: Path) -> None:
    job, before, session_log = prepare_lite_round(
        tmp_path, validation_kind="in_sample"
    )

    report = validate_round_outputs(
        job, before, return_code=0, stdout="", stderr="", session_log=session_log
    )

    assert report["status"] == "failed"
    assert (
        "analysis method candidate lacks public generalization validation"
        in report["analysis_method_binding"]["errors"]
    )


def test_lite_output_audit_rejects_wrong_prior_property_binding(
    tmp_path: Path,
) -> None:
    job, before, session_log = prepare_lite_round(
        tmp_path, prior_property_id="P_unmounted"
    )

    report = validate_round_outputs(
        job, before, return_code=0, stdout="", stderr="", session_log=session_log
    )

    assert report["status"] == "failed"
    assert (
        "analysis method candidate prior property mismatch"
        in report["analysis_method_binding"]["errors"]
    )


def test_lite_output_audit_rejects_missing_scientific_hypothesis(
    tmp_path: Path,
) -> None:
    job, before, session_log = prepare_lite_round(
        tmp_path, include_hypothesis=False
    )

    report = validate_round_outputs(
        job, before, return_code=0, stdout="", stderr="", session_log=session_log
    )

    assert report["status"] == "failed"
    assert report["scientific_hypothesis_status"] == "missing"
    assert "invalid_scientific_hypothesis" in report["errors"]


def test_lite_output_audit_rejects_malformed_scientific_hypothesis(
    tmp_path: Path,
) -> None:
    job, before, session_log = prepare_lite_round(tmp_path)
    (job.workspace / "scientific_hypothesis.json").write_text(
        "not json\n", encoding="utf-8"
    )

    report = validate_round_outputs(
        job, before, return_code=0, stdout="", stderr="", session_log=session_log
    )

    assert report["status"] == "failed"
    assert report["scientific_hypothesis_status"] == "malformed"
    assert "invalid_scientific_hypothesis" in report["errors"]


def test_lite_output_audit_rejects_extra_pending_trace_binding(
    tmp_path: Path,
) -> None:
    job, before, session_log = prepare_lite_round(tmp_path, extra_trace_field=True)

    report = validate_round_outputs(
        job, before, return_code=0, stdout="", stderr="", session_log=session_log
    )

    assert report["status"] == "failed"
    assert report["prior_use_trace_status"] == "malformed"
    assert "invalid_prior_use_trace" in report["errors"]


def test_output_audit_accepts_successful_deepscientist_tool_call(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="deepscientist")
    before = capture_workspace_state(job.workspace)
    (job.workspace / "round_ledger.md").write_text("# Round 1\n", encoding="utf-8")
    session_log = _custom_exec_session(
        call_id="call-analysis",
        tool="mcp__bash_exec__bash_exec",
        output=[
            {"type": "input_text", "text": "Script completed\nOutput:\n"},
            {"type": "input_text", "text": "Exit code: 0\nOutput:\nok"},
        ],
    )

    report = validate_round_outputs(
        job,
        before,
        return_code=0,
        stdout="",
        stderr="",
        session_log=session_log,
    )

    assert report["status"] == "ok"
    assert report["tool_execution_failures"] == []


def test_output_audit_rejects_declined_autoresearch_command(tmp_path: Path) -> None:
    job = make_job(tmp_path, framework="autoresearch")
    before = capture_workspace_state(job.workspace)
    (job.workspace / "round_ledger.md").write_text("# Round 1\n", encoding="utf-8")
    stdout = json.dumps(
        {
            "type": "item.completed",
            "item": {
                "id": "item-analysis",
                "type": "command_execution",
                "aggregated_output": "blocked by policy",
                "exit_code": -1,
                "status": "declined",
            },
        }
    )

    report = validate_round_outputs(
        job, before, return_code=0, stdout=stdout, stderr=""
    )

    assert report["status"] == "failed"
    assert "agent_tool_execution_failed" in report["errors"]
    assert report["tool_execution_failures"] == ["item-analysis"]


def test_lite_autoresearch_retains_single_failed_exploration_fallback(
    tmp_path: Path,
) -> None:
    job, before, _session_log = prepare_lite_round(
        tmp_path, framework="autoresearch"
    )
    stdout = "\n".join(
        [
            json.dumps(
                {
                    "type": "item.completed",
                    "item": {
                        "id": "item-analysis",
                        "type": "command_execution",
                        "aggregated_output": "analysis assertion failed",
                        "exit_code": 1,
                        "status": "failed",
                    },
                }
            ),
            json.dumps(
                {
                    "type": "item.completed",
                    "item": {
                        "id": "item-submission",
                        "type": "file_change",
                        "status": "completed",
                    },
                }
            ),
        ]
    )

    report = validate_round_outputs(
        job, before, return_code=0, stdout=stdout, stderr=""
    )

    assert report["status"] == "ok"
    assert report["failed_exploration_fallback_retained"] is True
    assert report["tolerated_exploratory_tool_execution_failures"] == [
        "item-analysis"
    ]


def test_lite_autoresearch_rejects_extra_read_before_failed_exploration(
    tmp_path: Path,
) -> None:
    job, before, _session_log = prepare_lite_round(
        tmp_path, framework="autoresearch"
    )
    stdout = "\n".join(
        [
            json.dumps(
                {
                    "type": "item.completed",
                    "item": {
                        "id": "item-read",
                        "type": "command_execution",
                        "aggregated_output": "{}",
                        "exit_code": 0,
                        "status": "completed",
                    },
                }
            ),
            json.dumps(
                {
                    "type": "item.completed",
                    "item": {
                        "id": "item-analysis",
                        "type": "command_execution",
                        "aggregated_output": "analysis type error",
                        "exit_code": 1,
                        "status": "failed",
                    },
                }
            ),
            json.dumps(
                {
                    "type": "item.completed",
                    "item": {
                        "id": "item-submission",
                        "type": "file_change",
                        "status": "completed",
                    },
                }
            ),
        ]
    )

    report = validate_round_outputs(
        job, before, return_code=0, stdout=stdout, stderr=""
    )

    assert report["status"] == "failed"
    assert report["failed_exploration_fallback_retained"] is False
    assert "agent_tool_execution_failed" in report["errors"]


def test_output_audit_ignores_wrapper_error_after_successful_patch(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="deepscientist")
    before = capture_workspace_state(job.workspace)
    (job.workspace / "round_ledger.md").write_text("# Round 1\n", encoding="utf-8")
    session_log = _custom_exec_session(
        call_id="call-patch",
        tool="apply_patch",
        output=[
            {
                "type": "input_text",
                "text": "Script error:\nTypeError: result is not iterable",
            }
        ],
    )

    report = validate_round_outputs(
        job,
        before,
        return_code=0,
        stdout="",
        stderr="",
        session_log=session_log,
    )

    assert report["status"] == "ok"
    assert report["tool_execution_failures"] == []


def test_deepscientist_prompt_freezes_stable_nested_tool_transport(
    tmp_path: Path,
) -> None:
    prompt = round_module.render_prompt(
        make_job(tmp_path, framework="deepscientist")
    )

    assert "same Python process" in prompt
    assert "`text(result)`" in prompt
    assert "never access or iterate `result.content`" in prompt
    assert "`_egab_public_analysis.py`" in prompt
    assert "`load_json`, `load_npz`, `array_summary`" in prompt
    assert "`np.ptp(x)`" in prompt
    assert "never use removed array methods such as `x.ptp()`" in prompt
    assert (
        "`.ds/codex-home/skills/deepscientist-egab-living-prior-round/SKILL.md`"
        in prompt
    )
    assert "do not guess, probe, or try an unprefixed path" in prompt


def test_autoresearch_prompt_freezes_single_command_helper_contract(
    tmp_path: Path,
) -> None:
    prompt = round_module.render_prompt(
        prepare_lite_round(tmp_path, framework="autoresearch")[0]
    )

    assert "first shell command must be the one combined" in prompt
    assert "`array_summary(values)`" in prompt
    assert "`array_span(values, axis=None)`" in prompt
    assert "returns a range, not a `(min, max)` pair" in prompt
    assert "`len(text.encode(\"utf-8\"))`" in prompt
    assert '`Path("egab_prior") / doc["path"]`' in prompt


def test_public_analysis_runtime_is_installed_and_immutable(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()

    report = install_public_analysis_runtime(workspace)
    target = workspace / "_egab_public_analysis.py"

    assert report["path"] == target.name
    assert report["sha256"] == hashlib.sha256(target.read_bytes()).hexdigest()
    target.write_text("changed\n", encoding="utf-8")
    with pytest.raises(ValueError, match="runtime contract mismatch"):
        install_public_analysis_runtime(workspace)


def test_deepscientist_completion_probe_ignores_stale_session_marker(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    session = workspace / ".ds" / "codex-home" / "sessions" / "old.jsonl"
    session.parent.mkdir(parents=True)
    session.write_bytes(b'{"type":"task_complete"}\n')
    baseline = round_module._session_file_sizes(workspace)

    assert round_module._session_task_complete(workspace, baseline) is False

    session.write_bytes(session.read_bytes() + b'{"type":"task_complete"}\n')
    assert round_module._session_task_complete(workspace, baseline) is True
    assert (
        round_module._session_delta_bytes(workspace, baseline)
        == b'{"type":"task_complete"}\n'
    )


def test_deepscientist_completion_probe_rejects_failed_task_complete(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    session = workspace / ".ds" / "codex-home" / "sessions" / "failed.jsonl"
    session.parent.mkdir(parents=True)
    session.write_bytes(b"")
    baseline = round_module._session_file_sizes(workspace)
    session.write_text(
        json.dumps(
            {
                "type": "event_msg",
                "payload": {
                    "type": "task_complete",
                    "error": {"message": "401 Unauthorized"},
                },
            }
        )
        + "\n",
        encoding="utf-8",
    )

    assert round_module._session_task_complete(workspace, baseline) is False


@pytest.mark.skipif(os.name != "nt", reason="Windows long-path regression")
def test_deepscientist_session_helpers_support_long_windows_paths(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / ("workspace-" + "w" * 80)
    sessions = workspace / ".ds" / "codex-home" / "sessions"
    sessions.mkdir(parents=True)
    session = sessions / ("rollout-" + "r" * 120 + ".jsonl")
    assert len(str(session)) > 260
    session_io = round_module._session_io_path(session)
    started = b'{"type":"event_msg","payload":{"type":"task_started"}}\n'
    completed = (
        b'{"type":"event_msg","payload":' b'{"type":"task_complete","error":null}}\n'
    )
    session_io.write_bytes(started)
    baseline = round_module._session_file_sizes(workspace)

    with session_io.open("ab") as stream:
        stream.write(completed)

    assert list(baseline.values()) == [len(started)]
    assert round_module._session_task_complete(workspace, baseline) is True
    assert round_module._session_delta_bytes(workspace, baseline) == completed


def test_output_audit_rejects_unchanged_pending_ledger(tmp_path: Path) -> None:
    job = make_job(tmp_path, framework="deepscientist")
    (job.workspace / "round_ledger.md").write_text(
        "# Round pending\n", encoding="utf-8"
    )
    before = capture_workspace_state(job.workspace)

    report = validate_round_outputs(job, before, return_code=0, stdout="", stderr="")

    assert report["status"] == "failed"
    assert "round_ledger_not_updated" in report["errors"]


def test_round_output_probe_accepts_new_ledger_without_task_complete(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="deepscientist")
    before = capture_workspace_state(job.workspace)

    assert round_module._round_outputs_present(job, before) is False

    (job.workspace / "round_ledger.md").write_text("# Complete\n", encoding="utf-8")
    assert round_module._round_outputs_present(job, before) is True


def test_living_prior_completion_probe_waits_for_parseable_trace(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path, framework="deepscientist", arm="DYNAMIC_EGAB")
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract.pop("arm")
    contract["prompt_profile"] = "egab_living_prior_v2"
    contract_path.write_text(json.dumps(contract), encoding="utf-8")
    mount_valid_living_prior(job)
    before = capture_workspace_state(job.workspace)
    (job.workspace / "round_ledger.md").write_text("# Complete\n", encoding="utf-8")

    assert round_module._round_outputs_present(job, before) is False
    (job.workspace / "living_prior_agent_trace.json").write_text(
        "not json\n", encoding="utf-8"
    )
    assert round_module._round_outputs_present(job, before) is False
    (job.workspace / "living_prior_agent_trace.json").write_text(
        json.dumps({"hypothesis_sha256": "0" * 64}) + "\n", encoding="utf-8"
    )
    assert round_module._round_outputs_present(job, before) is False
    digest = round_module._sha256(job.workspace / "method.py")
    (job.workspace / "living_prior_agent_trace.json").write_text(
        json.dumps({"hypothesis_sha256": digest}) + "\n", encoding="utf-8"
    )
    assert round_module._round_outputs_present(job, before) is False

    trace = valid_living_prior_trace(job)
    (job.workspace / "living_prior_agent_trace.json").write_text(
        json.dumps(trace) + "\n", encoding="utf-8"
    )
    assert round_module._round_outputs_present(job, before) is True

    report = validate_round_outputs(job, before, return_code=0, stdout="", stderr="")
    assert report["status"] == "ok"
    assert report["living_prior_trace_status"] == "valid"
    assert report["living_prior_trace_errors"] == []


def test_living_prior_output_audit_rejects_wrong_source_binding(tmp_path: Path) -> None:
    job = make_job(tmp_path, framework="deepscientist", arm="DYNAMIC_EGAB")
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract.pop("arm")
    contract["prompt_profile"] = "egab_living_prior_v2"
    contract_path.write_text(json.dumps(contract), encoding="utf-8")
    mount_valid_living_prior(job)
    before = capture_workspace_state(job.workspace)
    (job.workspace / "round_ledger.md").write_text("# Complete\n", encoding="utf-8")
    trace = valid_living_prior_trace(job)
    trace["source_card_ids"] = ["C999"]
    (job.workspace / "living_prior_agent_trace.json").write_text(
        json.dumps(trace) + "\n", encoding="utf-8"
    )

    assert round_module._round_outputs_present(job, before) is False
    report = validate_round_outputs(job, before, return_code=0, stdout="", stderr="")
    assert report["status"] == "failed"
    assert report["living_prior_trace_status"] == "invalid"
    assert (
        "agent trace cites a source outside the primary operator"
        in report["living_prior_trace_errors"]
    )
    assert "invalid_living_prior_trace" in report["errors"]


def test_living_prior_completion_probe_does_not_bypass_trace_on_task_complete(
    tmp_path: Path, monkeypatch
) -> None:
    job = make_job(tmp_path, framework="deepscientist", arm="DYNAMIC_EGAB")
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["prompt_profile"] = "egab_living_prior_v1"
    contract_path.write_text(json.dumps(contract), encoding="utf-8")
    before = capture_workspace_state(job.workspace)
    (job.workspace / "round_ledger.md").write_text("# Complete\n", encoding="utf-8")
    monkeypatch.setattr(round_module, "_session_task_complete", lambda *args: True)

    assert (
        round_module._deepscientist_completion_ready(job, before, session_baseline={})
        is False
    )


def test_lite_completion_probe_accepts_complete_artifacts_without_method_binding(
    tmp_path: Path, monkeypatch
) -> None:
    job, before, session_log = prepare_lite_round(tmp_path)
    monkeypatch.setattr(round_module, "_session_delta_bytes", lambda *args: b"")

    assert round_module._deepscientist_completion_ready(
        job, before, session_baseline={}
    )

    monkeypatch.setattr(
        round_module,
        "_session_delta_bytes",
        lambda *args: session_log.encode("utf-8"),
    )
    assert (
        round_module._deepscientist_completion_ready(job, before, session_baseline={})
        is True
    )


def test_living_prior_completion_probe_accepts_valid_outputs(tmp_path: Path) -> None:
    job = make_job(tmp_path, framework="deepscientist", arm="DYNAMIC_EGAB")
    contract_path = job.workspace / "run_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract.pop("arm")
    contract["prompt_profile"] = "egab_living_prior_v2"
    contract_path.write_text(json.dumps(contract), encoding="utf-8")
    mount_valid_living_prior(job)
    before = capture_workspace_state(job.workspace)
    (job.workspace / "round_ledger.md").write_text("# Complete\n", encoding="utf-8")
    (job.workspace / "living_prior_agent_trace.json").write_text(
        json.dumps(valid_living_prior_trace(job)) + "\n", encoding="utf-8"
    )

    assert (
        round_module._deepscientist_completion_ready(job, before, session_baseline={})
        is True
    )


def test_timeout_boundary_accepts_artifacts_completed_during_termination(
    tmp_path: Path, monkeypatch
) -> None:
    completion_ready = False

    class FakeProcess:
        pid = 123
        returncode = None

        def poll(self):
            return None

        def communicate(self, timeout=None):
            if timeout is not None:
                raise subprocess.TimeoutExpired(["fake"], timeout)
            self.returncode = -1
            return "done", ""

    class InertThread:
        def __init__(self, *args, **kwargs):
            pass

        def start(self):
            pass

        def join(self, timeout=None):
            pass

    def terminate(process):
        nonlocal completion_ready
        completion_ready = True
        process.returncode = -1

    monkeypatch.setattr(
        round_module.subprocess, "Popen", lambda *args, **kwargs: FakeProcess()
    )
    monkeypatch.setattr(round_module.threading, "Thread", InertThread)
    monkeypatch.setattr(round_module, "_terminate_process_tree", terminate)

    result = round_module._run_captured(
        ["fake"],
        cwd=tmp_path,
        env={},
        timeout=1,
        completion_probe=lambda: completion_ready,
    )

    assert result.return_code == 0
    assert result.timed_out is False
    assert result.completion_detected is True


def test_run_autoresearch_round_records_logs_and_usage(
    tmp_path: Path, monkeypatch
) -> None:
    job = make_job(tmp_path, framework="autoresearch")
    monkeypatch.setattr(
        round_module,
        "inspect_model_home",
        lambda *args: {"status": "ok", "model": "gpt-5.4"},
    )
    monkeypatch.setattr(
        round_module,
        "inspect_autoresearch_checkout",
        lambda root: {"status": "ok", "commit_sha": "a" * 40, "remote": "official"},
    )

    def fake_run(command, *, cwd, env, timeout, completion_probe=None):
        (cwd / "method.py").write_text("VALUE = 3\n", encoding="utf-8")
        (cwd / "round_ledger.md").write_text("# Round\n", encoding="utf-8")
        return CapturedProcessResult(
            0, '{"usage":{"input_tokens":10,"output_tokens":4}}\n', "", False
        )

    monkeypatch.setattr(round_module, "_run_captured", fake_run)

    report = run_agent_round(job)

    assert report["status"] == "ok"
    assert report["usage"] == {"input_tokens": 10, "output_tokens": 4}
    assert (job.workspace / "autoresearch_stdout.jsonl").is_file()
    assert (job.workspace / "agent_round_status.json").is_file()
