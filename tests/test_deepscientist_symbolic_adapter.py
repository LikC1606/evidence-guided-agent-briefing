import hashlib
import json
import os
import threading
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
import scripts.run_deepscientist_symbolic_round as adapter_module
from scripts.run_deepscientist_symbolic_round import (
    DeepScientistRound,
    configure_runner_home,
    build_command,
    install_skill,
    _prepare_quest,
    run_deepscientist_round,
    validate_round_outputs,
)
from scripts.symbolic_strategy_contract import fallback_strategy
from scripts.symbolic_action_binding import extract_action_bindings
from tests.test_decision_protocol import minimal_policy_v3


ROOT = Path(__file__).resolve().parents[1]
SKILL_SOURCE = ROOT / "templates" / "deepscientist_skills" / "egab-symbolic-experiment" / "SKILL.md"
ROUTE_INSTRUCTIONS = [
    "Draft decision_trace.json with selected_route_id and any evidence-linked exception.",
    "Run the public helper command from route_action_contract after finalizing strategy.json.",
    "Resolve an incompatible action by changing the route or strategy before final submission.",
    "Do not invent tags, repair the trace after the framework exits, or use private feedback.",
]


def make_job(tmp_path: Path) -> DeepScientistRound:
    return DeepScientistRound(
        python=Path("python.exe"),
        deepscientist_src=Path("DeepScientist/src"),
        ds_home=tmp_path / "ds_home",
        quest_id="symbolic-ds-policy-seed0",
        execution_codex_home=tmp_path / "codex_gpt54",
        workspace=tmp_path / "workspace",
        arm="VERIFIED_POLICY_BRIEF",
        round_index=1,
    )


def write_v4_workspace(job: DeepScientistRound, *, family: str) -> None:
    job.workspace.mkdir(parents=True)
    (job.workspace / "public").mkdir()
    (job.workspace / "egab_mount").mkdir()
    formula_ids = ["p000"]
    strategy = fallback_strategy(formula_ids, job.round_index)
    strategy["formula_strategies"][0]["family"] = family
    policy = minimal_policy_v3()
    policy["route_clusters"][1]["action_constraints"] = {
        "contract_version": "egab.route_action_constraints.v1",
        "adapter_id": "external_symbolic.strategy-tags.v1",
        "require_any": ["family:polynomial", "family:rational"],
        "require_all": ["terms:small"],
        "forbid": [],
        "exception_required_for_any": ["family:rational"],
    }
    contract = {
        "arm": job.arm,
        "round": job.round_index,
        "public_manifest": "public/manifest.json",
        "decision_unit_ids": formula_ids,
        "decision_trace_contract": {
            "contract_version": "egab.decision_trace.v2"
        },
        "action_binding_contract": {
            "contract_version": "egab.action_binding.v1",
            "helper": ["python", "symbolic_action_binding.py"],
        },
        "route_action_contract": {
            "contract_version": "egab.route_action_constraints.v1",
            "adapter_id": "external_symbolic.strategy-tags.v1",
            "source_artifact": "strategy.json",
            "policy_artifact": "egab_mount/policy_ir.json",
            "helper": [
                "python",
                "symbolic_route_action.py",
                "--strategy",
                "strategy.json",
            ],
        },
    }
    (job.workspace / "run_contract.json").write_text(
        json.dumps(contract), encoding="utf-8"
    )
    (job.workspace / "public" / "manifest.json").write_text(
        json.dumps({"problems": [{"formula_id": "p000"}]}), encoding="utf-8"
    )
    (job.workspace / "egab_mount" / "policy_ir.json").write_text(
        json.dumps(policy), encoding="utf-8"
    )
    (job.workspace / "strategy.json").write_text(
        json.dumps(strategy), encoding="utf-8"
    )
    (job.workspace / "round_ledger.md").write_text("complete\n", encoding="utf-8")
    (job.workspace / "decision_trace.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.decision_trace.v2",
                "arm": job.arm,
                "round": job.round_index,
                "decisions": [
                    {
                        "unit_id": "p000",
                        "incumbent_route_id": None,
                        "candidate_route_ids": ["route-b"],
                        "guard_checks": [
                            {
                                "rule_id": "guard-001",
                                "candidate_route_id": "route-b",
                                "outcome": "pass",
                                "observation": "The public prerequisite is present.",
                            }
                        ],
                        "selected_route_id": "route-b",
                        "selected_action_id": extract_action_bindings(
                            strategy, formula_ids
                        )["p000"],
                        "action": "select",
                        "action_observation": "Selected from public evidence.",
                        "evidence_ids": ["E001"],
                        "exception": None,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )


def test_skill_forbids_hidden_scoring_and_native_passthrough() -> None:
    skill = SKILL_SOURCE.read_text(encoding="utf-8")

    assert "skill_role: custom" in skill
    assert "strategy.json" in skill
    assert "Do not run the hidden scorer" in skill
    assert "Squares and cubes are family-generated features" in skill
    assert "identity`, `sqrt`, `log`, `exp`, `sin`, `cos`, `abs" in skill
    assert "native-command-passthrough" not in skill


def test_adapter_invokes_real_deepscientist_cli_with_gpt54_home(tmp_path: Path) -> None:
    job = make_job(tmp_path)

    command, env = build_command(job)

    assert command[1:4] == ["-m", "deepscientist.cli", "--home"]
    assert "egab-symbolic-experiment" in command
    assert "--runner" in command and "codex" in command
    assert "--model" in command and "gpt-5.4" in command
    assert env["CODEX_HOME"] == str(job.execution_codex_home)
    assert str(job.deepscientist_src) in env["PYTHONPATH"]
    assert env["GIT_AUTHOR_NAME"] == "EGAB Experiment"
    assert env["GIT_AUTHOR_EMAIL"] == "egab-experiment@localhost"
    assert env["GIT_COMMITTER_NAME"] == "EGAB Experiment"
    assert env["GIT_COMMITTER_EMAIL"] == "egab-experiment@localhost"
    assert env["DS_DISABLE_ARTIFACT_INTERACT"] == "1"
    assert all("native-command-passthrough" not in part for part in command)


def test_adapter_message_skips_interaction_for_bounded_inner_task(tmp_path: Path) -> None:
    job = replace(make_job(tmp_path), python=tmp_path / "python" / "python.exe")
    command, env = build_command(job)

    message = command[command.index("--message") + 1]

    assert "Do not call artifact.interact" in message
    assert "load bash_exec" in message
    assert "Do not call tool_search" in message
    assert "use PowerShell commands" in message
    assert "wait_timeout_seconds=30" in message
    assert "include_log=true" in message
    assert "Do not enumerate or read outside the workspace" in message
    assert "Do not inspect .ds" in message
    assert Path(env["PATH"].split(os.pathsep)[0]).resolve() == job.python.parent.resolve()


def test_deepscientist_v2_message_requires_shared_decision_trace(tmp_path: Path) -> None:
    job = make_job(tmp_path)
    job.workspace.mkdir(parents=True)
    (job.workspace / "run_contract.json").write_text(
        json.dumps(
            {
                "decision_unit_ids": ["unit-001"],
                "decision_trace_contract": {
                    "contract_version": "egab.decision_trace.v1"
                },
            }
        ),
        encoding="utf-8",
    )

    command, _ = build_command(job)
    message = command[command.index("--message") + 1]

    assert "decision_trace.json" in message
    assert "decision_unit_ids" in message
    assert "local rule IDs" in message
    assert "private metrics" in message


def test_deepscientist_v3_message_requires_public_action_fingerprints(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path)
    job.workspace.mkdir(parents=True)
    (job.workspace / "run_contract.json").write_text(
        json.dumps(
            {
                "decision_unit_ids": ["unit-001"],
                "decision_trace_contract": {
                    "contract_version": "egab.decision_trace.v2"
                },
                "action_binding_contract": {
                    "contract_version": "egab.action_binding.v1",
                    "helper": ["python", "symbolic_action_binding.py"],
                },
            }
        ),
        encoding="utf-8",
    )

    command, _ = build_command(job)
    message = command[command.index("--message") + 1]

    assert "action_binding_contract" in message
    assert "symbolic_action_binding.py" in message
    assert "selected_action_id" in message
    assert "Do not invent or manually edit action fingerprints" in message


def test_deepscientist_v4_message_requires_route_action_preflight(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path)
    write_v4_workspace(job, family="polynomial")

    command, _ = build_command(job)
    message = command[command.index("--message") + 1]

    for instruction in ROUTE_INSTRUCTIONS:
        assert instruction in message
    assert "symbolic_route_action.py --strategy strategy.json" in message


@pytest.mark.parametrize(
    ("family", "expected_status"),
    [("polynomial", "compatible"), ("rational", "exception_required")],
)
def test_deepscientist_v4_preflight_reports_route_action_status(
    tmp_path: Path, family: str, expected_status: str
) -> None:
    job = make_job(tmp_path)
    write_v4_workspace(job, family=family)
    stdout = json.dumps(
        {"ok": True, "runner": "codex", "model": "gpt-5.4", "exit_code": 0}
    )

    report = validate_round_outputs(job, return_code=0, stdout=stdout, stderr="")

    assert report["status"] == "ok"
    assert report["route_action_status"] == expected_status
    if expected_status == "exception_required":
        assert any(
            row["code"] == "route_action_exception_required"
            for row in report["route_action_errors"]
        )
    assert not (job.workspace.parent / "private_results" / "metrics.json").exists()


def test_smoke_message_uses_trivial_fixed_starter_strategy(tmp_path: Path) -> None:
    job = replace(make_job(tmp_path), mode="smoke")

    command, _ = build_command(job)
    message = command[command.index("--message") + 1]

    assert "infrastructure smoke" in message
    assert "copy starter_strategy.json to strategy.json" in message
    assert "Do not run family search" in message
    assert "exactly one bash_exec call" in message
    assert "already prevalidated" in message
    assert "Do not parse or revalidate JSON" in message


def test_deepscientist_v2_smoke_copies_starter_trace(tmp_path: Path) -> None:
    job = replace(make_job(tmp_path), mode="smoke")
    job.workspace.mkdir(parents=True)
    (job.workspace / "run_contract.json").write_text(
        json.dumps(
            {
                "decision_trace_contract": {
                    "contract_version": "egab.decision_trace.v1"
                }
            }
        ),
        encoding="utf-8",
    )

    command, _ = build_command(job)
    message = command[command.index("--message") + 1]

    assert "starter_decision_trace.json" in message
    assert "decision_trace.json" in message
    assert "exactly one bash_exec call" in message


def test_install_skill_hash_matches_versioned_template(tmp_path: Path) -> None:
    deepscientist_src = tmp_path / "DeepScientist" / "src"

    report = install_skill(deepscientist_src)

    installed = deepscientist_src / "skills" / "egab-symbolic-experiment" / "SKILL.md"
    expected_hash = hashlib.sha256(SKILL_SOURCE.read_bytes()).hexdigest()
    assert installed.is_file()
    assert report == {"path": str(installed), "sha256": expected_hash, "status": "ok"}


def test_configure_runner_home_uses_execution_codex_without_retries(tmp_path: Path) -> None:
    job = replace(make_job(tmp_path), codex_binary=Path("codex.exe"))
    config_path = job.ds_home / "config" / "runners.yaml"
    config_path.parent.mkdir(parents=True)
    config_path.write_text(
        yaml.safe_dump(
            {
                "codex": {
                    "config_dir": "~/.codex",
                    "model": "inherit",
                    "model_reasoning_effort": "xhigh",
                    "retry_on_failure": True,
                    "retry_max_attempts": 7,
                }
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )

    report = configure_runner_home(job)

    payload = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert payload["codex"]["config_dir"] == str(job.execution_codex_home.resolve())
    assert payload["codex"]["model"] == "gpt-5.4"
    assert payload["codex"]["model_reasoning_effort"] == "medium"
    assert payload["codex"]["binary"] == str(job.codex_binary)
    assert payload["codex"]["retry_on_failure"] is False
    assert payload["codex"]["retry_max_attempts"] == 1
    assert report["status"] == "ok"
    assert len(report["sha256"]) == 64


def test_prepare_quest_uses_official_copilot_workspace_mode(tmp_path: Path) -> None:
    job = make_job(tmp_path)
    quest_root = job.ds_home / "quests" / job.quest_id
    quest_root.mkdir(parents=True)
    (quest_root / "quest.yaml").write_text("{}\n", encoding="utf-8")
    config_path = job.ds_home / "config" / "runners.yaml"
    config_path.parent.mkdir(parents=True)
    config_path.write_text("codex: {}\n", encoding="utf-8")

    _prepare_quest(job, {})

    state = json.loads(
        (quest_root / ".ds" / "research_state.json").read_text(encoding="utf-8")
    )
    assert state["workspace_mode"] == "copilot"
    assert state["current_workspace_root"] == str(job.workspace.resolve())


def test_smoke_runner_uses_low_reasoning_effort(tmp_path: Path) -> None:
    job = replace(make_job(tmp_path), mode="smoke")
    config_path = job.ds_home / "config" / "runners.yaml"
    config_path.parent.mkdir(parents=True)
    config_path.write_text("codex: {}\n", encoding="utf-8")

    configure_runner_home(job)

    payload = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    assert payload["codex"]["model_reasoning_effort"] == "low"


def test_validate_round_outputs_requires_exact_model_and_complete_strategy(tmp_path: Path) -> None:
    job = make_job(tmp_path)
    job.workspace.mkdir(parents=True)
    public = job.workspace / "public"
    public.mkdir()
    (public / "manifest.json").write_text(
        json.dumps({"problems": [{"formula_id": "p000"}, {"formula_id": "p001"}]}),
        encoding="utf-8",
    )
    (job.workspace / "run_contract.json").write_text(
        json.dumps(
            {
                "arm": "VERIFIED_POLICY_BRIEF",
                "round": 1,
                "public_manifest": "public/manifest.json",
            }
        ),
        encoding="utf-8",
    )
    (job.workspace / "strategy.json").write_text(
        json.dumps(fallback_strategy(["p000", "p001"], 1)), encoding="utf-8"
    )
    (job.workspace / "round_ledger.md").write_text("Round 1 complete.\n", encoding="utf-8")
    stdout = json.dumps({"ok": True, "runner": "codex", "model": "gpt-5.4", "exit_code": 0})

    report = validate_round_outputs(job, return_code=0, stdout=stdout, stderr="")

    assert report["status"] == "ok"
    assert report["strategy_errors"] == []
    assert report["model"] == "gpt-5.4"


def test_deepscientist_missing_trace_is_reported_without_blocking_submission(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path)
    job.workspace.mkdir(parents=True)
    public = job.workspace / "public"
    public.mkdir()
    (public / "manifest.json").write_text(
        json.dumps({"problems": [{"formula_id": "unit-001"}]}), encoding="utf-8"
    )
    (job.workspace / "run_contract.json").write_text(
        json.dumps(
            {
                "arm": job.arm,
                "round": 1,
                "public_manifest": "public/manifest.json",
                "decision_unit_ids": ["unit-001"],
                "decision_trace_contract": {
                    "contract_version": "egab.decision_trace.v1"
                },
            }
        ),
        encoding="utf-8",
    )
    (job.workspace / "strategy.json").write_text(
        json.dumps(fallback_strategy(["unit-001"], 1)), encoding="utf-8"
    )
    (job.workspace / "round_ledger.md").write_text("complete\n", encoding="utf-8")
    stdout = json.dumps(
        {"ok": True, "runner": "codex", "model": "gpt-5.4", "exit_code": 0}
    )

    report = validate_round_outputs(job, return_code=0, stdout=stdout, stderr="")

    assert report["status"] == "ok"
    assert report["decision_trace_status"] == "missing"
    assert report["trace_errors"][0]["code"] == "missing_decision_trace"


def test_validate_round_outputs_blocks_fallback_metadata(tmp_path: Path) -> None:
    job = make_job(tmp_path)
    job.workspace.mkdir(parents=True)
    (job.workspace / "run_contract.json").write_text(
        json.dumps({"arm": job.arm, "round": 1, "public_manifest": "public/manifest.json"}),
        encoding="utf-8",
    )

    report = validate_round_outputs(
        job,
        return_code=0,
        stdout=json.dumps({"ok": True, "runner": "codex", "model": "gpt-5.4", "exit_code": 0}),
        stderr="Defaulting to fallback metadata",
    )

    assert report["status"] == "failed"
    assert report["model_violations"] == ["fallback_model_metadata"]


def test_validate_round_outputs_recovers_completion_and_model_from_codex_session(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path)
    job.workspace.mkdir(parents=True)
    public = job.workspace / "public"
    public.mkdir()
    (public / "manifest.json").write_text(
        json.dumps({"problems": [{"formula_id": "p000"}]}), encoding="utf-8"
    )
    (job.workspace / "run_contract.json").write_text(
        json.dumps({"arm": job.arm, "round": 1, "public_manifest": "public/manifest.json"}),
        encoding="utf-8",
    )
    (job.workspace / "strategy.json").write_text(
        json.dumps(fallback_strategy(["p000"], 1)), encoding="utf-8"
    )
    (job.workspace / "round_ledger.md").write_text("complete\n", encoding="utf-8")
    session = job.workspace / ".ds" / "codex-home" / "sessions" / "run.jsonl"
    session.parent.mkdir(parents=True)
    session.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "type": "turn_context",
                        "payload": {"model": "gpt-5.4"},
                    }
                ),
                json.dumps(
                    {
                        "type": "event_msg",
                        "payload": {
                            "type": "token_count",
                            "info": {
                                "total_token_usage": {
                                    "input_tokens": 125,
                                    "output_tokens": 25,
                                }
                            },
                        },
                    }
                ),
                json.dumps(
                    {
                        "type": "event_msg",
                        "payload": {"type": "task_complete"},
                    }
                ),
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    report = validate_round_outputs(
        job,
        return_code=0,
        stdout="",
        stderr="",
    )

    assert report["status"] == "ok"
    assert report["model"] == "gpt-5.4"
    assert report["model_violations"] == []
    assert report["session_runtime"]["task_complete"] is True
    assert report["session_runtime"]["usage"] == {
        "input_tokens": 125,
        "output_tokens": 25,
    }


def test_captured_process_timeout_terminates_tree_and_keeps_output(monkeypatch) -> None:
    terminated = []

    class FakeProcess:
        pid = 321
        returncode = None

        def __init__(self, *args, **kwargs):
            self.options = kwargs
            self.communicate_calls = 0

        def communicate(self, timeout=None):
            self.communicate_calls += 1
            if self.communicate_calls == 1:
                raise adapter_module.subprocess.TimeoutExpired(
                    cmd=["deepscientist"], timeout=10, output="partial", stderr="warning"
                )
            self.returncode = 1
            return "partial final", "warning final"

    monkeypatch.setattr(adapter_module.subprocess, "Popen", FakeProcess)
    monkeypatch.setattr(
        adapter_module,
        "_terminate_process_tree",
        lambda process: terminated.append(process.pid),
    )

    result = adapter_module._run_captured(
        ["deepscientist"], cwd=Path("."), env={}, timeout=10
    )

    assert terminated == [321]
    assert result.return_code == 124
    assert result.stdout == "partial final"
    assert result.stderr == "warning final"
    assert result.timed_out is True


def test_captured_process_stops_hung_cli_after_task_completion(monkeypatch) -> None:
    terminated = []
    process_stopped = threading.Event()

    class FakeProcess:
        pid = 654
        returncode = None

        def __init__(self, *args, **kwargs):
            pass

        def poll(self):
            return self.returncode

        def communicate(self, timeout=None):
            process_stopped.wait(timeout=1)
            return "final output", ""

    def fake_terminate(process):
        terminated.append(process.pid)
        process.returncode = 1
        process_stopped.set()

    monkeypatch.setattr(adapter_module.subprocess, "Popen", FakeProcess)
    monkeypatch.setattr(adapter_module, "_terminate_process_tree", fake_terminate)

    result = adapter_module._run_captured(
        ["deepscientist"],
        cwd=Path("."),
        env={},
        timeout=10,
        completion_probe=lambda: True,
        completion_grace_seconds=0,
    )

    assert terminated == [654]
    assert result.return_code == 0
    assert result.stdout == "final output"
    assert result.timed_out is False
    assert result.completion_detected is True


def test_run_records_wall_time_and_token_usage(tmp_path: Path, monkeypatch) -> None:
    job = make_job(tmp_path)
    job = DeepScientistRound(
        **{**job.__dict__, "deepscientist_src": tmp_path / "DeepScientist" / "src"}
    )
    (job.deepscientist_src / "deepscientist").mkdir(parents=True)
    (job.deepscientist_src / "deepscientist" / "cli.py").write_text("", encoding="utf-8")
    job.workspace.mkdir(parents=True)
    public = job.workspace / "public"
    public.mkdir()
    (public / "manifest.json").write_text(
        json.dumps({"problems": [{"formula_id": "p000"}]}), encoding="utf-8"
    )
    (job.workspace / "run_contract.json").write_text(
        json.dumps({"arm": job.arm, "round": 1, "public_manifest": "public/manifest.json"}),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        adapter_module,
        "inspect_model_home",
        lambda home, model, reasoning: {"status": "ok", "config_sha256": "b" * 64},
    )
    monkeypatch.setattr(adapter_module, "_prepare_quest", lambda current_job, env: None)

    def fake_run(*args, **kwargs):
        (job.workspace / "strategy.json").write_text(
            json.dumps(fallback_strategy(["p000"], 1)), encoding="utf-8"
        )
        (job.workspace / "round_ledger.md").write_text("complete\n", encoding="utf-8")
        stdout = json.dumps(
            {
                "ok": True,
                "model": "gpt-5.4",
                "exit_code": 0,
                "token_usage": {"input_tokens": 80, "output_tokens": 20},
            }
        )
        return SimpleNamespace(
            return_code=0,
            stdout=stdout,
            stderr="",
            timed_out=False,
            completion_detected=False,
        )

    monkeypatch.setattr(adapter_module, "_run_captured", fake_run)
    ticks = iter([20.0, 24.0])
    monkeypatch.setattr(adapter_module.time, "perf_counter", lambda: next(ticks))

    report = run_deepscientist_round(job)

    assert report["status"] == "ok"
    assert report["wall_time_seconds"] == 4.0
    assert report["usage"] == {"input_tokens": 80, "output_tokens": 20}
