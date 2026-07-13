from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

import scripts.run_task_belief_agent_round as round_module
from scripts.run_task_belief_agent_round import (
    StageInvocationResult,
    TaskBeliefAgentRound,
    build_stage_command,
    prepare_deepscientist,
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
    payload: dict[str, object] = {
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
    if origin == "claim_linked":
        payload["intervention_dimension"] = "loss_scaling"
        payload["forbidden_edit_markers"] = ["num_layers", "num_neurons"]
    return payload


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
        "maximum_claims": 2,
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
                "required_capabilities": ["loss:residual-normalization"],
                "intervention_dimension": "loss_scaling",
                "forbidden_edit_markers": ["num_layers", "num_neurons"],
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
        python=Path(sys.executable),
        deepscientist_src=tmp_path / "DeepScientist" / "src",
        deepscientist_home=tmp_path / "ds-home",
        deepscientist_home_template=tmp_path / "ds-template",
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
    assert report["public_validation"]["status"] == "ok"


def test_controller_validation_uses_explicit_python_and_records_result(
    tmp_path: Path, monkeypatch
) -> None:
    job = replace(
        make_job(tmp_path),
        python=tmp_path / "configured-python.exe",
    )
    calls: list[dict[str, object]] = []
    ticks = iter((1.0, 1.0, 2.0, 2.0, 10.0, 10.25))
    monkeypatch.setattr(round_module.time, "perf_counter", lambda: next(ticks))

    def validate(command, *, cwd, env, timeout, stage):
        calls.append(
            {
                "command": command,
                "cwd": cwd,
                "env": env,
                "timeout": timeout,
                "stage": stage,
            }
        )
        return StageInvocationResult(0, "compile stdout", "compile stderr", False)

    report = run_task_belief_agent_round(
        job,
        invoke=successful_invoker([], job.arm),
        validate=validate,
    )

    assert report["status"] == "ok"
    assert calls[0]["command"] == [
        str(job.python),
        "-m",
        "py_compile",
        "method.py",
    ]
    assert calls[0]["cwd"] == job.workspace.resolve()
    assert calls[0]["stage"] == "public-validation"
    assert report["public_validation"] == {
        "stage": "public-validation",
        "status": "ok",
        "delegated_to": "controller",
        "command": [str(job.python), "-m", "py_compile", "method.py"],
        "validated_paths": ["method.py"],
        "return_code": 0,
        "stdout": "compile stdout",
        "stderr": "compile stderr",
        "timed_out": False,
        "timeout_seconds": 120,
        "wall_time_seconds": 0.25,
    }
    saved = json.loads(
        (job.workspace / "task_belief_agent_round_status.json").read_text(
            encoding="utf-8"
        )
    )
    assert saved["public_validation"] == report["public_validation"]
    ledger = (job.workspace / "round_ledger.md").read_text(encoding="utf-8")
    assert "Controller-owned public validation" in ledger
    assert "compile stdout" in ledger


def test_failed_controller_validation_fails_round_and_is_durable(tmp_path: Path) -> None:
    job = make_job(tmp_path)

    def validate(command, *, cwd, env, timeout, stage):
        del command, cwd, env, timeout, stage
        return StageInvocationResult(1, "", "SyntaxError: invalid syntax", False)

    report = run_task_belief_agent_round(
        job,
        invoke=successful_invoker([], job.arm),
        validate=validate,
    )

    assert report["status"] == "failed"
    assert report["errors"] == ["public_validation_failed"]
    assert report["public_validation"]["return_code"] == 1
    assert report["public_validation"]["stderr"] == "SyntaxError: invalid syntax"
    saved = json.loads(
        (job.workspace / "task_belief_agent_round_status.json").read_text(
            encoding="utf-8"
        )
    )
    assert saved["status"] == "failed"
    assert saved["public_validation"]["status"] == "failed"


def test_round_aggregates_stage_wall_time_and_token_usage(
    tmp_path: Path, monkeypatch
) -> None:
    job = make_job(tmp_path)
    ticks = iter((10.0, 12.5, 20.0, 24.0, 30.0, 30.5))
    monkeypatch.setattr(round_module.time, "perf_counter", lambda: next(ticks))

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        if stage == "native-hypotheses":
            write_native(cwd)
            usage = {"input_tokens": 100, "output_tokens": 20}
        else:
            write_execution(cwd, arm=job.arm)
            usage = {"input_tokens": 150, "output_tokens": 30}
        return StageInvocationResult(
            0,
            json.dumps({"type": "turn.completed", "usage": usage}),
            "",
            False,
        )

    report = run_task_belief_agent_round(job, invoke=invoke)

    assert report["wall_time_seconds"] == 6.5
    assert report["usage"] == {"input_tokens": 250, "output_tokens": 50}
    assert report["model_tokens"] == 300
    assert report["usage_complete"] is True
    assert [stage["wall_time_seconds"] for stage in report["stages"]] == [2.5, 4.0]


def test_prepare_deepscientist_creates_isolated_home_and_quest(tmp_path: Path) -> None:
    job = make_job(tmp_path, framework="deepscientist")
    template_config = job.deepscientist_home_template / "config"
    template_config.mkdir(parents=True)
    (template_config / "config.yaml").write_text("home: template\n", encoding="utf-8")
    (template_config / "runners.yaml").write_text(
        "codex:\n  enabled: true\n  retry_on_failure: true\n"
        "  retry_max_attempts: 7\n  mcp_env_passthrough:\n  - DS_JUMP_PASSWORD\n",
        encoding="utf-8",
    )
    calls: list[list[str]] = []

    def fake_run(command, **kwargs):
        del kwargs
        calls.append(command)
        quest_root = job.deepscientist_home / "quests" / job.quest_id
        quest_root.mkdir(parents=True)
        (quest_root / "quest.yaml").write_text(
            "quest_id: fixture-quest\nactive_anchor: baseline\nbaseline_gate: pending\n",
            encoding="utf-8",
        )
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    report = prepare_deepscientist(job, {"PYTHONUTF8": "1"}, run=fake_run)

    runners = __import__("yaml").safe_load(
        (job.deepscientist_home / "config" / "runners.yaml").read_text(
            encoding="utf-8"
        )
    )
    quest = __import__("yaml").safe_load(
        (
            job.deepscientist_home / "quests" / job.quest_id / "quest.yaml"
        ).read_text(encoding="utf-8")
    )
    state = json.loads(
        (
            job.deepscientist_home
            / "quests"
            / job.quest_id
            / ".ds"
            / "research_state.json"
        ).read_text(encoding="utf-8")
    )
    assert report["status"] == "ok"
    assert len(calls) == 1 and "new" in calls[0]
    assert runners["codex"]["retry_on_failure"] is False
    assert runners["codex"]["retry_max_attempts"] == 1
    assert runners["codex"]["mcp_env_passthrough"] == []
    assert runners["codex"]["model"] == "gpt-5.4"
    assert runners["codex"]["model_reasoning_effort"] == "medium"
    assert runners["codex"]["profile"] == ""
    assert report["workspace_mode"] == "copilot"
    assert quest["baseline_gate"] == "waived"
    assert quest["startup_contract"]["workspace_mode"] == "copilot"
    assert state["current_workspace_root"] == str(job.workspace.resolve())
    assert state["workspace_mode"] == "copilot"


def test_deepscientist_usage_is_read_from_incremental_codex_sessions(
    tmp_path: Path, monkeypatch
) -> None:
    job = make_job(tmp_path, framework="deepscientist")
    monkeypatch.setattr(
        round_module,
        "prepare_deepscientist",
        lambda prepared_job, environment: {"status": "ok"},
    )
    ticks = iter((1.0, 2.0, 3.0, 4.0, 5.0, 5.5))
    monkeypatch.setattr(round_module.time, "perf_counter", lambda: next(ticks))
    session = job.workspace / ".ds" / "codex-home" / "sessions" / "run.jsonl"

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        if stage == "native-hypotheses":
            write_native(cwd)
            usage = {"input_tokens": 70, "output_tokens": 10}
        else:
            write_execution(cwd, arm=job.arm)
            usage = {"input_tokens": 90, "output_tokens": 20}
        session.parent.mkdir(parents=True, exist_ok=True)
        with session.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps({"type": "turn.completed", "usage": usage}) + "\n")
        return StageInvocationResult(0, "", "", False)

    report = run_task_belief_agent_round(job, invoke=invoke)

    assert report["usage"] == {"input_tokens": 160, "output_tokens": 30}
    assert report["model_tokens"] == 190
    assert report["usage_complete"] is True


def test_round_prepares_deepscientist_with_stage_environment(
    tmp_path: Path, monkeypatch
) -> None:
    job = make_job(tmp_path, framework="deepscientist")
    prepared: dict[str, str] = {}

    def prepare(prepared_job, environment):
        del prepared_job
        prepared.update(environment)
        return {"status": "ok"}

    monkeypatch.setattr(round_module, "prepare_deepscientist", prepare)

    report = run_task_belief_agent_round(
        job, invoke=successful_invoker([], job.arm)
    )

    assert report["status"] == "ok"
    assert prepared["PYTHONUTF8"] == "1"
    assert prepared["DS_DISABLE_ARTIFACT_INTERACT"] == "1"
    assert prepared["PYTHONPATH"].split(round_module.os.pathsep)[0] == str(
        job.deepscientist_src.resolve()
    )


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
    for field in (
        "task_id",
        "round",
        "hypothesis_id",
        "origin",
        "statement",
        "family",
        "primary_claim_id",
        "predicted_direction",
        "metric_key",
        "falsification_threshold",
        "normalization_scale",
        "reference_kind",
        "allowed_edit_surface",
        "isolation_reason",
    ):
        assert f'"{field}"' in prompt
    assert '"metric_key": "validation_error"' in prompt
    assert '"allowed_edit_surface": [\n    "method.py"\n  ]' in prompt
    assert "Do not add any other keys" in prompt
    assert "Do not emit intermediate progress" in prompt
    assert "Do not call artifact, memory" in prompt
    assert "All permitted input is quoted below" in prompt
    assert "VALUE = 1" in prompt
    assert "Do not call read, list, or search tools" in prompt


def test_second_prompt_is_advisory_and_freezes_registration(tmp_path: Path) -> None:
    job = make_job(tmp_path)
    write_native(job.workspace)
    prompt = render_select_and_execute_prompt(job)
    assert "egab_belief/belief_packet.json" in prompt.replace("\\", "/")
    assert "exactly one additional" in prompt.lower()
    assert "advisory" in prompt.lower()
    assert "hypothesis_registration.json" in prompt
    assert "before editing" in prompt.lower()
    assert "native" in prompt.lower() and "gate" in prompt.lower()
    assert '"origin": "claim_linked"' in prompt
    assert '"primary_claim_id": "CLAIM_ID_FROM_PACKET"' in prompt
    assert '"intervention_dimension": "COPY_FROM_SELECTED_CLAIM"' in prompt
    assert '"forbidden_edit_markers": [' in prompt
    assert '"metric_key": "validation_error"' in prompt
    assert "Do not add any other keys" in prompt
    assert "Do not emit intermediate progress" in prompt
    assert "Do not call artifact, memory" in prompt
    assert "All permitted input is quoted below" in prompt
    assert "CLAIM_TEXT residual normalization helps" in prompt
    assert "Evidence text." in prompt
    assert "The idea gate is the direct comparison" in prompt
    assert "validation is delegated to the controller" in prompt.lower()
    assert "do not run" in prompt.lower()
    assert "py_compile" in prompt


def test_claim_linked_candidate_guard_must_match_packet(tmp_path: Path) -> None:
    job = make_job(tmp_path)

    def invoke(command, *, cwd, env, timeout, stage):
        del command, env, timeout
        if stage == "native-hypotheses":
            write_native(cwd)
        else:
            write_execution(cwd, arm=job.arm)
            for name in ("treatment_candidate.json", "hypothesis_registration.json"):
                path = cwd / name
                row = json.loads(path.read_text(encoding="utf-8"))
                row["forbidden_edit_markers"] = ["different_marker"]
                path.write_text(json.dumps(row) + "\n", encoding="utf-8")
        return StageInvocationResult(0, "", "", False)

    report = run_task_belief_agent_round(job, invoke=invoke)

    assert report["status"] == "failed"
    assert "treatment_candidate_claim_guard_mismatch" in report["errors"]
    assert "selected_hypothesis_claim_guard_mismatch" in report["errors"]


def test_invalid_native_rows_do_not_report_false_duplicate_ids(tmp_path: Path) -> None:
    job = make_job(tmp_path)
    rows = [hypothesis("native-1"), hypothesis("native-2")]
    for row in rows:
        row["unexpected"] = "invalid"
    (job.workspace / "native_hypotheses.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.native_hypotheses.v1",
                "task_id": job.task_id,
                "round": job.round_index,
                "hypotheses": rows,
            }
        )
        + "\n",
        encoding="utf-8",
    )

    errors, normalized = round_module._native_hypothesis_errors(job)

    assert normalized == []
    assert errors == ["invalid_native_hypothesis", "invalid_native_hypothesis"]


def test_stage_commands_use_local_codex_and_native_framework_stages(tmp_path: Path) -> None:
    autoresearch = make_job(tmp_path / "ar", framework="autoresearch")
    first, first_env = build_stage_command(autoresearch, "native-hypotheses")
    write_native(autoresearch.workspace)
    second, _ = build_stage_command(autoresearch, "select-and-execute")
    assert first[0] == "codex.exe" and second[0] == "codex.exe"
    assert "--ephemeral" in first and "--ephemeral" in second
    assert "gpt-5.4" in first and 'model_reasoning_effort="medium"' in first
    assert first_env["CODEX_HOME"] == str(autoresearch.execution_codex_home.resolve())

    deep = make_job(tmp_path / "ds", framework="deepscientist")
    idea, _ = build_stage_command(deep, "native-hypotheses")
    write_native(deep.workspace)
    experiment, _ = build_stage_command(deep, "select-and-execute")
    assert idea[:4] == [str(deep.python), "-m", "deepscientist.cli", "--home"]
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
