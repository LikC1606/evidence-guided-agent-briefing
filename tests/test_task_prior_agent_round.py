from __future__ import annotations

import json
from pathlib import Path

import pytest

import scripts.run_task_prior_agent_round as round_module
from scripts.run_task_prior_agent_round import (
    CapturedProcessResult,
    TaskPriorAgentRound,
    build_command,
    capture_workspace_state,
    configure_deepscientist_home,
    configure_deepscientist_quest,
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
        assert "prior_use_trace.json" in prompt
        assert "one tool call at a time" in prompt
        assert "bounded previews" in prompt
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
    assert command[command.index("run") + 1] == "optimize"
    assert "egab-task-prior-experiment" not in command
    assert environment["CODEX_HOME"] == str(job.execution_codex_home.resolve())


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
    assert payload["codex"]["sandbox_mode"] == "workspace-write"
    assert payload["codex"]["mcp_tool_timeout_sec"] == 60
    assert payload["codex"]["profile"] == "egab-task-prior"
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


def test_deepscientist_quest_uses_native_optimize_with_external_baseline_waiver(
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
    assert report["stage_skill"] == "optimize"
    assert quest["active_anchor"] == "optimize"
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
    assert not (
        job.deepscientist_src / "skills" / "egab-task-prior-experiment" / "SKILL.md"
    ).exists()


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


def test_output_audit_rejects_unchanged_pending_ledger(tmp_path: Path) -> None:
    job = make_job(tmp_path, framework="deepscientist")
    (job.workspace / "round_ledger.md").write_text("# Round pending\n", encoding="utf-8")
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
