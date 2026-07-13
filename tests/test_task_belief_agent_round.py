from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.run_task_belief_agent_round import (
    StageInvocationResult,
    TaskBeliefAgentRound,
    build_stage_command,
    render_native_hypothesis_prompt,
    render_select_and_execute_prompt,
    run_task_belief_agent_round,
)


ARMS = ("NATIVE", "STATIC_EGAB", "DYNAMIC_EGAB", "SHUFFLED_DYNAMIC")


def hypothesis(
    hypothesis_id: str,
    *,
    origin: str = "native_unlinked",
    primary_claim_id: str | None = None,
) -> dict[str, object]:
    return {
        "contract_version": "egab.hypothesis_registration.v1",
        "task_id": "fixture-task",
        "round": 1,
        "hypothesis_id": hypothesis_id,
        "origin": origin,
        "statement": f"Test mechanism {hypothesis_id}.",
        "family": f"family-{hypothesis_id}",
        "primary_claim_id": primary_claim_id,
        "predicted_direction": "decrease",
        "metric_key": "validation_error",
        "falsification_threshold": 0.01,
        "normalization_scale": 0.1,
        "reference_kind": "incumbent",
        "allowed_edit_surface": ["method.py"],
        "isolation_reason": "Only one mechanism changes.",
    }


def make_job(tmp_path: Path, arm: str = "DYNAMIC_EGAB", framework: str = "autoresearch") -> TaskBeliefAgentRound:
    workspace = tmp_path / "workspace"
    workspace.mkdir(parents=True)
    (workspace / "program.md").write_text("# Optimize the method\n", encoding="utf-8")
    (workspace / "task_contract.json").write_text(
        json.dumps({"task_id": "fixture-task", "metric_key": "validation_error"}) + "\n",
        encoding="utf-8",
    )
    (workspace / "method.py").write_text("VALUE = 1\n", encoding="utf-8")
    bundle = tmp_path / "arm-bundle"
    bundle.mkdir()
    packet_name = "control_packet.json" if arm == "NATIVE" else "belief_packet.json"
    packet = {
        "contract_version": "egab.task_belief_packet.v1",
        "task_id": "fixture-task",
        "round": 1,
        "state_sha256": "a" * 64,
        "claims_sha256": "b" * 64,
        "maximum_claims": 5,
        "claims": [],
        "control": arm == "NATIVE",
    }
    if arm != "NATIVE":
        packet["claims"] = [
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
        ]
        source = bundle / "sources" / "S001"
        source.mkdir(parents=True)
        (source / "parsed.md").write_text("Evidence text.\n", encoding="utf-8")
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
        python=Path("python.exe"),
        deepscientist_src=tmp_path / "DeepScientist" / "src",
        deepscientist_home=tmp_path / "ds-home",
        quest_id="fixture-quest",
        autoresearch_root=tmp_path / "autoresearch",
    )


def write_native(workspace: Path) -> None:
    (workspace / "native_hypotheses.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.native_hypotheses.v1",
                "task_id": "fixture-task",
                "round": 1,
                "hypotheses": [hypothesis("H001"), hypothesis("H002")],
            }
        )
        + "\n",
        encoding="utf-8",
    )


def write_execution(workspace: Path, *, arm: str) -> None:
    candidate = hypothesis(
        "H003",
        origin="native_unlinked" if arm == "NATIVE" else "claim_linked",
        primary_claim_id=None if arm == "NATIVE" else "C001",
    )
    (workspace / "treatment_candidate.json").write_text(
        json.dumps(candidate) + "\n", encoding="utf-8"
    )
    (workspace / "hypothesis_registration.json").write_text(
        json.dumps(candidate) + "\n", encoding="utf-8"
    )
    (workspace / "method.py").write_text("VALUE = 2\n", encoding="utf-8")
    (workspace / "round_ledger.md").write_text("# Round 1\n", encoding="utf-8")


def successful_invoker(calls: list[str], arm: str):
    def invoke(command, *, cwd, env, timeout, stage):
        calls.append(stage)
        if stage == "native-hypotheses":
            assert not (cwd / "egab_belief").exists()
            write_native(cwd)
        else:
            assert (cwd / "egab_belief").is_dir()
            write_execution(cwd, arm=arm)
        return StageInvocationResult(0, f"{stage}-stdout", f"{stage}-stderr", False)

    return invoke


@pytest.mark.parametrize("arm", ARMS)
def test_round_runs_native_generation_before_treatment_with_matched_budget(
    tmp_path: Path, arm: str
) -> None:
    job = make_job(tmp_path, arm=arm)
    calls: list[str] = []

    report = run_task_belief_agent_round(job, invoke=successful_invoker(calls, arm))

    assert report["status"] == "ok"
    assert calls == ["native-hypotheses", "select-and-execute"]
    assert report["candidate_count"] == 3
    assert report["model_invocations"] == 2
    assert [stage["stdout"] for stage in report["stages"]] == [
        "native-hypotheses-stdout",
        "select-and-execute-stdout",
    ]


def test_native_prompt_contains_no_treatment_content_or_mount_path(tmp_path: Path) -> None:
    job = make_job(tmp_path)

    prompt = render_native_hypothesis_prompt(job)

    assert "CLAIM_TEXT" not in prompt
    assert "S001" not in prompt
    assert "0.7" not in prompt
    assert "egab_belief" not in prompt
    assert str(job.treatment_bundle) not in prompt
    assert "exactly two" in prompt.lower()
    assert "must not edit" in prompt.lower()


def test_second_prompt_is_advisory_and_freezes_registration(tmp_path: Path) -> None:
    job = make_job(tmp_path)
    prompt = render_select_and_execute_prompt(job)
    assert "egab_belief/belief_packet.json" in prompt.replace("\\", "/")
    assert "exactly one additional" in prompt.lower()
    assert "advisory" in prompt.lower()
    assert "hypothesis_registration.json" in prompt
    assert "before editing" in prompt.lower()
    assert "native" in prompt.lower() and "gate" in prompt.lower()


def test_stage_commands_use_local_codex_and_native_framework_stages(tmp_path: Path) -> None:
    autoresearch = make_job(tmp_path / "ar", framework="autoresearch")
    first, first_env = build_stage_command(autoresearch, "native-hypotheses")
    second, _ = build_stage_command(autoresearch, "select-and-execute")
    assert first[0] == "codex.exe" and second[0] == "codex.exe"
    assert "--ephemeral" in first and "--ephemeral" in second
    assert "gpt-5.4" in first and 'model_reasoning_effort="medium"' in first
    assert first_env["CODEX_HOME"] == str(autoresearch.execution_codex_home.resolve())

    deep = make_job(tmp_path / "ds", framework="deepscientist")
    idea, _ = build_stage_command(deep, "native-hypotheses")
    experiment, _ = build_stage_command(deep, "select-and-execute")
    assert idea[:4] == ["python.exe", "-m", "deepscientist.cli", "--home"]
    assert idea[idea.index("run") + 1] == "idea"
    assert experiment[experiment.index("run") + 1] == "experiment"
    assert idea[idea.index("--codex") + 1] == "codex.exe"


def test_stage_one_edit_fails_and_prevents_second_call(tmp_path: Path) -> None:
    job = make_job(tmp_path)
    calls: list[str] = []

    def invoke(command, *, cwd, env, timeout, stage):
        calls.append(stage)
        write_native(cwd)
        (cwd / "method.py").write_text("TAMPERED = True\n", encoding="utf-8")
        return StageInvocationResult(0, "out", "err", False)

    report = run_task_belief_agent_round(job, invoke=invoke)

    assert report["status"] == "failed"
    assert calls == ["native-hypotheses"]
    assert "stage_one_forbidden_edit:method.py" in report["errors"]


def test_stage_two_rejects_immutable_edit_and_runtime_access(tmp_path: Path) -> None:
    job = make_job(tmp_path)

    def invoke(command, *, cwd, env, timeout, stage):
        if stage == "native-hypotheses":
            write_native(cwd)
            return StageInvocationResult(0, "", "", False)
        write_execution(cwd, arm=job.arm)
        (cwd / "program.md").write_text("tampered\n", encoding="utf-8")
        stdout = (
            '{"type":"web_search","query":"outside"}\n'
            '{"type":"tool","command":"cat evaluator.py"}\n'
        )
        return StageInvocationResult(0, stdout, "", False)

    report = run_task_belief_agent_round(job, invoke=invoke)

    assert report["status"] == "failed"
    assert "stage_two_forbidden_edit:program.md" in report["errors"]
    assert "network_search_used" in report["errors"]
    assert "forbidden_evaluator_access" in report["errors"]


def test_process_failure_is_recorded_once_without_retry(tmp_path: Path) -> None:
    job = make_job(tmp_path)
    calls: list[str] = []

    def invoke(command, *, cwd, env, timeout, stage):
        calls.append(stage)
        return StageInvocationResult(7, "partial stdout", "fatal stderr", False)

    report = run_task_belief_agent_round(job, invoke=invoke)

    assert calls == ["native-hypotheses"]
    assert report["model_invocations"] == 1
    assert report["stages"][0]["stdout"] == "partial stdout"
    assert report["stages"][0]["stderr"] == "fatal stderr"
    assert report["errors"] == ["native-hypotheses_process_failed"]
    assert (job.workspace / "native-hypotheses.stdout.log").read_text(encoding="utf-8") == "partial stdout"
    assert (job.workspace / "native-hypotheses.stderr.log").read_text(encoding="utf-8") == "fatal stderr"


def test_model_fallback_log_stops_before_second_stage(tmp_path: Path) -> None:
    job = make_job(tmp_path)
    calls: list[str] = []

    def invoke(command, *, cwd, env, timeout, stage):
        calls.append(stage)
        write_native(cwd)
        return StageInvocationResult(0, "fallback model metadata\n", "", False)

    report = run_task_belief_agent_round(job, invoke=invoke)

    assert calls == ["native-hypotheses"]
    assert report["status"] == "failed"
    assert "fallback_model_metadata" in report["errors"]
