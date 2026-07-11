import json
import subprocess
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
import scripts.run_autoresearch_symbolic_round as adapter_module

from scripts.run_autoresearch_symbolic_round import (
    AutoResearchRound,
    build_codex_command,
    inspect_autoresearch_checkout,
    render_prompt,
    run_autoresearch_round,
    validate_round_outputs,
)
from scripts.symbolic_strategy_contract import fallback_strategy
from scripts.symbolic_action_binding import extract_action_bindings
from tests.test_decision_protocol import minimal_policy_v3


ROUTE_INSTRUCTIONS = [
    "Draft decision_trace.json with selected_route_id and any evidence-linked exception.",
    "Run the public helper command from route_action_contract after finalizing strategy.json.",
    "Resolve an incompatible action by changing the route or strategy before final submission.",
    "Do not invent tags, repair the trace after the framework exits, or use private feedback.",
]


def make_job(tmp_path: Path) -> AutoResearchRound:
    return AutoResearchRound(
        codex_binary=Path("codex.exe"),
        execution_codex_home=tmp_path / "codex_gpt54",
        autoresearch_root=tmp_path / "autoresearch",
        workspace=tmp_path / "workspace",
        arm="NO_BRIEF",
        round_index=1,
    )


def write_v4_workspace(job: AutoResearchRound, *, family: str) -> None:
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


def test_autoresearch_prompt_limits_agent_to_strategy() -> None:
    prompt = render_prompt(Path("workspace"), "FREE_TEXT_BRIEF", 2)

    assert "program.md" in prompt
    assert "strategy.json" in prompt
    assert "Do not run the hidden scorer" in prompt
    assert "private/answer_key.json" in prompt
    assert "do not read" in prompt.lower()
    assert "one bounded round" in prompt.lower()


def test_autoresearch_v2_prompt_requires_shared_decision_trace(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "run_contract.json").write_text(
        json.dumps(
            {
                "decision_unit_ids": ["unit-001"],
                "decision_trace_contract": {
                    "contract_version": "egab.decision_trace.v1",
                    "schema": "decision_trace.schema.json",
                    "output": "decision_trace.json",
                },
            }
        ),
        encoding="utf-8",
    )

    prompt = render_prompt(workspace, "FREE_TEXT_BRIEF", 1)

    assert "decision_trace.json" in prompt
    assert "decision_unit_ids" in prompt
    assert "local rule IDs" in prompt
    assert "private metrics" in prompt
    assert "three allowed outputs" in prompt


def test_autoresearch_v3_prompt_requires_public_action_fingerprints(
    tmp_path: Path,
) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "run_contract.json").write_text(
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

    prompt = render_prompt(workspace, "FREE_TEXT_BRIEF", 1)

    assert "action_binding_contract" in prompt
    assert "symbolic_action_binding.py" in prompt
    assert "selected_action_id" in prompt
    assert "Do not invent or manually edit action fingerprints" in prompt


def test_autoresearch_v4_prompt_requires_route_action_preflight(
    tmp_path: Path,
) -> None:
    job = replace(make_job(tmp_path), arm="VERIFIED_POLICY_BRIEF")
    write_v4_workspace(job, family="polynomial")

    prompt = render_prompt(job.workspace, job.arm, job.round_index)

    for instruction in ROUTE_INSTRUCTIONS:
        assert instruction in prompt
    assert "symbolic_route_action.py --strategy strategy.json" in prompt


@pytest.mark.parametrize(
    ("family", "expected_status"),
    [("polynomial", "compatible"), ("rational", "exception_required")],
)
def test_autoresearch_v4_preflight_reports_route_action_status(
    tmp_path: Path, family: str, expected_status: str
) -> None:
    job = replace(make_job(tmp_path), arm="VERIFIED_POLICY_BRIEF")
    write_v4_workspace(job, family=family)

    report = validate_round_outputs(job, return_code=0, stdout="{}", stderr="")

    assert report["status"] == "ok"
    assert report["route_action_status"] == expected_status
    if expected_status == "exception_required":
        assert any(
            row["code"] == "route_action_exception_required"
            for row in report["route_action_errors"]
        )
    assert not (job.workspace.parent / "private_results" / "metrics.json").exists()


def test_autoresearch_v3_preflight_reports_action_mismatch_without_blocking(
    tmp_path: Path,
) -> None:
    job = make_job(tmp_path)
    job.workspace.mkdir(parents=True)
    public = job.workspace / "public"
    public.mkdir()
    (public / "manifest.json").write_text(
        json.dumps({"problems": [{"formula_id": "p000"}]}), encoding="utf-8"
    )
    contract = {
        "arm": job.arm,
        "round": job.round_index,
        "public_manifest": "public/manifest.json",
        "decision_unit_ids": ["p000"],
        "decision_trace_contract": {
            "contract_version": "egab.decision_trace.v2"
        },
        "action_binding_contract": {
            "contract_version": "egab.action_binding.v1",
            "adapter_id": "external_symbolic.strategy-row.v1",
            "source_artifact": "strategy.json",
        },
    }
    (job.workspace / "run_contract.json").write_text(
        json.dumps(contract), encoding="utf-8"
    )
    (job.workspace / "strategy.json").write_text(
        json.dumps(fallback_strategy(["p000"], 1)), encoding="utf-8"
    )
    (job.workspace / "round_ledger.md").write_text("complete\n", encoding="utf-8")
    (job.workspace / "decision_trace.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.decision_trace.v2",
                "arm": job.arm,
                "round": 1,
                "decisions": [
                    {
                        "unit_id": "p000",
                        "incumbent_route_id": None,
                        "candidate_route_ids": ["local-route"],
                        "guard_checks": [],
                        "selected_route_id": "local-route",
                        "selected_action_id": "sha256:" + "0" * 64,
                        "action": "select",
                        "action_observation": "Selected from public data.",
                        "evidence_ids": [],
                        "exception": None,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    report = validate_round_outputs(job, return_code=0, stdout="{}", stderr="")

    assert report["status"] == "ok"
    assert report["action_binding_status"] == "mismatch"
    assert any(
        row["code"] == "submitted_action_mismatch"
        for row in report["trace_errors"]
    )


def test_autoresearch_smoke_uses_trivial_fixed_starter_strategy() -> None:
    prompt = render_prompt(Path("workspace"), "NO_BRIEF", 1, mode="smoke")

    assert "infrastructure smoke" in prompt
    assert "copy starter_strategy.json to strategy.json" in prompt
    assert "Do not run family search" in prompt
    assert "exactly one shell tool call" in prompt
    assert "already prevalidated" in prompt
    assert "Do not parse or revalidate JSON" in prompt
    assert "Do not inspect or parse run_contract.json" in prompt
    assert "Copy-Item -LiteralPath 'starter_strategy.json'" in prompt
    assert "Set-Content -LiteralPath 'round_ledger.md'" in prompt
    assert "Read run_contract.json and program.md first" not in prompt


def test_autoresearch_v2_smoke_copies_starter_trace_in_same_tool_call(tmp_path: Path) -> None:
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    (workspace / "run_contract.json").write_text(
        json.dumps(
            {
                "decision_trace_contract": {
                    "contract_version": "egab.decision_trace.v1"
                }
            }
        ),
        encoding="utf-8",
    )

    prompt = render_prompt(workspace, "NO_BRIEF", 1, mode="smoke")

    assert "starter_decision_trace.json" in prompt
    assert "decision_trace.json" in prompt
    assert "exactly one shell tool call" in prompt


def test_autoresearch_uses_gpt54_execution_home(tmp_path: Path) -> None:
    job = make_job(tmp_path)

    command, env = build_codex_command(job)

    assert "exec" in command
    assert "--ephemeral" in command
    assert "--ignore-rules" in command
    assert "--skip-git-repo-check" in command
    assert "--model" in command and "gpt-5.4" in command
    assert "-c" in command
    assert 'model_reasoning_effort="medium"' in command
    assert env["CODEX_HOME"] == str(job.execution_codex_home)
    assert str(job.workspace) in command


def test_autoresearch_smoke_uses_low_reasoning_effort(tmp_path: Path) -> None:
    job = AutoResearchRound(**{**make_job(tmp_path).__dict__, "mode": "smoke"})

    command, _ = build_codex_command(job)

    assert 'model_reasoning_effort="low"' in command


def test_checkout_provenance_requires_official_clean_git_checkout(tmp_path: Path) -> None:
    root = tmp_path / "autoresearch"
    root.mkdir()
    subprocess.run(["git", "init"], cwd=root, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=root, check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=root, check=True)
    subprocess.run(
        ["git", "remote", "add", "origin", "https://github.com/karpathy/autoresearch.git"],
        cwd=root,
        check=True,
    )
    (root / "program.md").write_text("test\n", encoding="utf-8")
    subprocess.run(["git", "add", "program.md"], cwd=root, check=True)
    subprocess.run(["git", "commit", "-m", "test"], cwd=root, check=True, capture_output=True)

    report = inspect_autoresearch_checkout(root)

    assert report["status"] == "ok"
    assert report["remote"] == "https://github.com/karpathy/autoresearch.git"
    assert len(report["commit_sha"]) == 40
    (root / "dirty.txt").write_text("dirty\n", encoding="utf-8")
    with pytest.raises(ValueError, match="dirty"):
        inspect_autoresearch_checkout(root)


def test_validate_outputs_requires_complete_strategy_and_no_model_warning(tmp_path: Path) -> None:
    job = make_job(tmp_path)
    job.workspace.mkdir(parents=True)
    public = job.workspace / "public"
    public.mkdir()
    (public / "manifest.json").write_text(
        json.dumps({"problems": [{"formula_id": "p000"}]}), encoding="utf-8"
    )
    (job.workspace / "run_contract.json").write_text(
        json.dumps({"arm": "NO_BRIEF", "round": 1, "public_manifest": "public/manifest.json"}),
        encoding="utf-8",
    )
    (job.workspace / "strategy.json").write_text(
        json.dumps(fallback_strategy(["p000"], 1)), encoding="utf-8"
    )
    (job.workspace / "round_ledger.md").write_text("Round complete.\n", encoding="utf-8")

    report = validate_round_outputs(job, return_code=0, stdout="{}", stderr="")

    assert report["status"] == "ok"
    assert report["strategy_errors"] == []
    blocked = validate_round_outputs(
        job, return_code=0, stdout="{}", stderr="Defaulting to fallback metadata"
    )
    assert blocked["status"] == "failed"
    assert blocked["model_violations"] == ["fallback_model_metadata"]


def test_validate_outputs_reports_missing_trace_without_blocking_submission(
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

    report = validate_round_outputs(job, return_code=0, stdout="{}", stderr="")

    assert report["status"] == "ok"
    assert report["decision_trace_status"] == "missing"
    assert report["trace_errors"][0]["code"] == "missing_decision_trace"


def test_captured_process_timeout_terminates_tree_and_keeps_output(monkeypatch) -> None:
    terminated = []
    process_options = {}

    class FakeProcess:
        pid = 321
        returncode = None

        def __init__(self, *args, **kwargs):
            process_options.update(kwargs)
            self.communicate_calls = 0

        def communicate(self, timeout=None):
            self.communicate_calls += 1
            if self.communicate_calls == 1:
                raise adapter_module.subprocess.TimeoutExpired(
                    cmd=["codex"], timeout=10, output="partial", stderr="warning"
                )
            self.returncode = 1
            return "partial final", "warning final"

    monkeypatch.setattr(adapter_module.subprocess, "Popen", FakeProcess)
    monkeypatch.setattr(
        adapter_module,
        "_terminate_process_tree",
        lambda process: terminated.append(process.pid),
        raising=False,
    )

    result = adapter_module._run_captured(["codex"], cwd=Path("."), env={}, timeout=10)

    assert terminated == [321]
    assert result.return_code == 124
    assert result.stdout == "partial final"
    assert result.stderr == "warning final"
    assert result.timed_out is True
    assert process_options["encoding"] == "utf-8"
    assert process_options["errors"] == "replace"


def test_run_records_wall_time_and_token_usage(tmp_path: Path, monkeypatch) -> None:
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
    monkeypatch.setattr(
        adapter_module,
        "inspect_autoresearch_checkout",
        lambda root: {"status": "ok", "remote": "https://github.com/karpathy/autoresearch.git", "commit_sha": "a" * 40},
    )
    monkeypatch.setattr(
        adapter_module,
        "inspect_model_home",
        lambda home, model, reasoning: {"status": "ok", "config_sha256": "b" * 64},
    )

    captured_options = {}

    def fake_run_captured(*args, **kwargs):
        captured_options.update(kwargs)
        (job.workspace / "strategy.json").write_text(
            json.dumps(fallback_strategy(["p000"], 1)), encoding="utf-8"
        )
        (job.workspace / "round_ledger.md").write_text("complete\n", encoding="utf-8")
        stdout = json.dumps(
            {"type": "turn.completed", "usage": {"input_tokens": 120, "output_tokens": 30}}
        )
        return SimpleNamespace(return_code=0, stdout=stdout, stderr="", timed_out=False)

    monkeypatch.setattr(adapter_module, "_run_captured", fake_run_captured)
    ticks = iter([10.0, 12.5])
    monkeypatch.setattr(adapter_module.time, "perf_counter", lambda: next(ticks))

    report = run_autoresearch_round(job)

    assert report["status"] == "ok"
    assert report["wall_time_seconds"] == 2.5
    assert report["usage"] == {"input_tokens": 120, "output_tokens": 30}
    assert captured_options["timeout"] == job.timeout_seconds
