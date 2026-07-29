from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from scripts.run_open_prior_agent_round import (
    OPEN_STAGE,
    build_open_stage_command,
    render_open_proposal_prompt,
    run_open_prior_agent_round,
)
from scripts.run_task_belief_agent_round import (
    StageInvocationResult,
    TaskBeliefAgentRound,
)


def make_job(
    tmp_path: Path,
    *,
    arm: str = "STATIC_EGAB",
    framework: str = "autoresearch",
) -> TaskBeliefAgentRound:
    workspace = tmp_path / "workspace"
    workspace.mkdir(parents=True)
    (workspace / "program.md").write_text("# Improve the method\n", encoding="utf-8")
    (workspace / "task_contract.json").write_text(
        json.dumps({"task_id": "fixture-task", "metric_key": "validation_error"})
        + "\n",
        encoding="utf-8",
    )
    (workspace / "method.py").write_text("VALUE = 1\n", encoding="utf-8")
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    control = arm == "NATIVE"
    claims: list[dict[str, object]] = []
    if not control:
        claims.append(
            {
                "claim_id": "C001",
                "category": "supported",
                "statement": "CLAIM_TEXT residual normalization helps.",
                "scope_conditions": ["short budget"],
                "task_applicability": 0.7,
                "predicted_observation": "Validation error decreases.",
                "metric_direction": "decrease",
                "source_locators": [
                    {
                        "source_id": "S001",
                        "evidence_id": "E001",
                        "path": "sources/S001/parsed.md",
                        "locator": "Results",
                    }
                ],
            }
        )
        source = bundle / "sources" / "S001"
        source.mkdir(parents=True)
        (source / "parsed.md").write_text("Results support the mechanism.\n", encoding="utf-8")
    packet = {
        "contract_version": "egab.task_belief_packet.v1",
        "task_id": "fixture-task",
        "round": 1,
        "state_sha256": "a" * 64,
        "claims_sha256": "b" * 64,
        "maximum_claims": 2,
        "claims": claims,
        "control": control,
    }
    packet_name = "control_packet.json" if control else "belief_packet.json"
    (bundle / packet_name).write_text(json.dumps(packet) + "\n", encoding="utf-8")
    return TaskBeliefAgentRound(
        framework=framework,
        arm=arm,
        task_id="fixture-task",
        round_index=1,
        workspace=workspace,
        treatment_bundle=bundle,
        allowed_edit_surface=("method.py",),
        codex_binary=Path("codex.exe"),
        execution_codex_home=tmp_path / "codex-home",
        python=Path(sys.executable),
        deepscientist_src=tmp_path / "DeepScientist" / "src",
        deepscientist_home=tmp_path / "ds-home",
        deepscientist_home_template=tmp_path / "ds-template",
        quest_id="fixture-quest",
        autoresearch_root=tmp_path / "autoresearch",
    )


def write_open_result(workspace: Path, *, arm: str) -> None:
    treatment = arm != "NATIVE"
    hypothesis = {
        "contract_version": "egab.hypothesis_registration.v1",
        "task_id": "fixture-task",
        "round": 1,
        "hypothesis_id": "open-route-001",
        "origin": "claim_linked" if treatment else "native_unlinked",
        "statement": "Test one freely generated mechanism.",
        "family": "open-policy-family",
        "primary_claim_id": "C001" if treatment else None,
        "predicted_direction": "decrease",
        "metric_key": "validation_error",
        "falsification_threshold": 0.01,
        "normalization_scale": 0.1,
        "reference_kind": "incumbent",
        "allowed_edit_surface": ["method.py"],
        "isolation_reason": "One mechanism changes within the task contract.",
    }
    trace = {
        "contract_version": "egab.open_prior_policy_trace.v1",
        "task_id": "fixture-task",
        "round": 1,
        "arm": arm,
        "proposal_space": "open",
        "prior_available": treatment,
        "prior_read": treatment,
        "decision": "adopted" if treatment else "independent_route",
        "claim_ids_used": ["C001"] if treatment else [],
        "evidence_ids_used": ["E001"] if treatment else [],
        "deviation_reason": None,
    }
    (workspace / "hypothesis_registration.json").write_text(
        json.dumps(hypothesis) + "\n", encoding="utf-8"
    )
    (workspace / "open_prior_policy_trace.json").write_text(
        json.dumps(trace) + "\n", encoding="utf-8"
    )
    (workspace / "method.py").write_text("VALUE = 2\n", encoding="utf-8")
    (workspace / "round_ledger.md").write_text("# Open route\n", encoding="utf-8")


@pytest.mark.parametrize("arm", ["NATIVE", "STATIC_EGAB", "SHUFFLED_DYNAMIC"])
def test_open_round_mounts_startup_prior_and_calls_agent_once(
    tmp_path: Path, arm: str
) -> None:
    job = make_job(tmp_path, arm=arm)
    calls: list[str] = []

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        calls.append(stage)
        assert (cwd / "egab_belief").is_dir()
        write_open_result(cwd, arm=arm)
        return StageInvocationResult(0, "", "", False)

    report = run_open_prior_agent_round(job, invoke=invoke)

    assert report["status"] == "ok"
    assert calls == [OPEN_STAGE]
    assert report["model_invocations"] == 1
    assert report["proposal_space"] == "open"
    assert "candidate_count" not in report
    assert "candidate_set_sha256" not in report
    for forbidden in ("native_hypotheses.json", "prior_scores.json", "prior_selection.json"):
        assert not (job.workspace / forbidden).exists()


def test_open_prompt_exposes_beliefs_before_route_generation_without_a_menu(
    tmp_path: Path,
) -> None:
    prompt = render_open_proposal_prompt(make_job(tmp_path))

    assert "CLAIM_TEXT residual normalization helps" in prompt
    assert "Results support the mechanism" in prompt
    assert "hypothesis space is open" in prompt.lower()
    assert "not a route menu" in prompt.lower()
    assert "structural mechanism priors" in prompt.lower()
    assert "procedure guardrails" in prompt.lower()
    assert "must not be used as primary_claim_id" in prompt
    assert "never override any visible task or program constraint" in prompt
    assert "grammar, complexity, and output-contract limits" in prompt
    assert "before editing" in prompt.lower()
    assert "open_prior_policy_trace.json" in prompt
    assert "native_hypotheses.json" not in prompt
    assert "prior_scores.json" not in prompt
    assert "prior_selection.json" not in prompt
    assert "candidate_set_sha256" not in prompt
    assert "exactly one apply_patch" in prompt
    assert "Do not call bash" in prompt


def test_open_prompt_includes_declared_read_only_task_context(tmp_path: Path) -> None:
    job = make_job(tmp_path)
    public = job.workspace / "public"
    public.mkdir()
    (public / "train.csv").write_text("x,y,target\n1,2,3\n", encoding="utf-8")
    contract_path = job.workspace / "task_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["agent_context_files"] = ["public/train.csv"]
    contract_path.write_text(json.dumps(contract) + "\n", encoding="utf-8")

    prompt = render_open_proposal_prompt(job)

    assert '"path": "public/train.csv"' in prompt
    assert "x,y,target" in prompt
    assert "1,2,3" in prompt


def test_open_prompt_rejects_unsafe_task_context_path(tmp_path: Path) -> None:
    job = make_job(tmp_path)
    contract_path = job.workspace / "task_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["agent_context_files"] = ["../private/test_labels.csv"]
    contract_path.write_text(json.dumps(contract) + "\n", encoding="utf-8")

    with pytest.raises(ValueError, match="unsafe agent context path"):
        render_open_proposal_prompt(job)


def test_invalid_open_trace_fails_the_round(tmp_path: Path) -> None:
    job = make_job(tmp_path)

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout, stage
        write_open_result(cwd, arm=job.arm)
        path = cwd / "open_prior_policy_trace.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["proposal_space"] = "fixed_candidates"
        path.write_text(json.dumps(payload) + "\n", encoding="utf-8")
        return StageInvocationResult(0, "", "", False)

    report = run_open_prior_agent_round(job, invoke=invoke)

    assert report["status"] == "failed"
    assert "proposal space must remain open" in report["errors"]


def test_open_stage_commands_use_one_experiment_call(tmp_path: Path) -> None:
    autoresearch = make_job(tmp_path / "ar", framework="autoresearch")
    command, environment = build_open_stage_command(autoresearch)
    assert command[0] == "codex.exe"
    assert "--ephemeral" in command
    assert environment["CODEX_HOME"] == str(autoresearch.execution_codex_home.resolve())

    deep = make_job(tmp_path / "ds", framework="deepscientist")
    command, _ = build_open_stage_command(deep)
    assert command[command.index("run") + 1] == "experiment"
    assert command[command.index("--codex") + 1] == "codex.exe"
    assert "--message" not in command
    assert command[command.index("--message-file") + 1] == str(
        (deep.workspace / ".egab_open_stage_prompt.txt").resolve()
    )


def test_long_open_prompt_is_spooled_before_deepscientist_launch(tmp_path: Path) -> None:
    job = make_job(tmp_path, framework="deepscientist")
    public = job.workspace / "public"
    public.mkdir()
    context = public / "train.csv"
    context.write_text("x,y\n" + "1,2\n" * 5_000, encoding="utf-8")
    contract_path = job.workspace / "task_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["agent_context_files"] = ["public/train.csv"]
    contract_path.write_text(json.dumps(contract) + "\n", encoding="utf-8")

    command, _ = build_open_stage_command(job)

    message_file = command[command.index("--message-file") + 1]
    prompt_path = job.workspace / ".egab_open_stage_prompt.txt"
    assert message_file == str(prompt_path.resolve())
    assert max(len(argument.encode("utf-8")) for argument in command) < 2_000
    assert prompt_path.is_file()
    prompt = prompt_path.read_text(encoding="utf-8")
    assert '"path": "public/train.csv"' in prompt
    assert "Use one local file-read action" not in prompt
