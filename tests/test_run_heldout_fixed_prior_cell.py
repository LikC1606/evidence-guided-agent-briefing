import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

import scripts.run_fixed_prior_campaign as fixed_campaign
import scripts.run_fixed_prior_agent_round as fixed_runner
from scripts.run_heldout_fixed_prior_cell import (
    _deepscientist_prompt_contract_sha256,
    build_cell_and_resources,
)


ROOT = Path(__file__).resolve().parents[1]


def test_fixed_launcher_reads_frozen_contract_values(tmp_path: Path) -> None:
    root = tmp_path / "experiment"
    workspace = root / "tasks" / "task-a" / "workspace_seed"
    arm = root / "arms" / "task-a" / "LITERATURE_PRIOR"
    workspace.mkdir(parents=True)
    arm.mkdir(parents=True)
    skill = tmp_path / "ds-src" / "skills" / "experiment" / "SKILL.md"
    skill.parent.mkdir(parents=True)
    skill.write_text("# Experiment\n", encoding="utf-8")
    science_skill = tmp_path / "ds-src" / "skills" / "science" / "SKILL.md"
    science_skill.parent.mkdir(parents=True)
    science_skill.write_text("# Science\n", encoding="utf-8")
    prompt_builder = tmp_path / "ds-src" / "deepscientist" / "prompts" / "builder.py"
    prompt_builder.parent.mkdir(parents=True)
    prompt_builder.write_text("# builder\n", encoding="utf-8")
    system_prompt = tmp_path / "ds-src" / "prompts" / "system_copilot.md"
    system_prompt.parent.mkdir(parents=True)
    system_prompt.write_text("# Copilot\n", encoding="utf-8")
    (workspace / "task_contract.json").write_text(
        json.dumps({"allowed_edit_surface": ["method.py"], "metric_key": "rmse"}),
        encoding="utf-8",
    )
    (workspace / "method.py").write_text("", encoding="utf-8")
    (root / "execution_manifest.json").write_text(
        json.dumps(
            {
                "protocol_id": "fixture-v8",
                "task_ids": ["task-a"],
                "arms": [
                    "NATIVE",
                    "EVIDENCE_ONLY",
                    "UNIFORM_PRIOR",
                    "LITERATURE_PRIOR",
                ],
                "baseline_rmse": {"task-a": 2.5},
                "evaluator_sha256": {"task-a": "a" * 64},
                "execution_model": "gpt-5.6-terra",
                "execution_reasoning_effort": "medium",
                "runner_code_sha256": fixed_campaign._runner_code_sha256(),
                "prompt_template_sha256": fixed_campaign._prompt_template_sha256(),
                "deepscientist_experiment_skill_sha256": hashlib.sha256(
                    skill.read_bytes()
                ).hexdigest(),
                "deepscientist_science_skill_sha256": hashlib.sha256(
                    science_skill.read_bytes()
                ).hexdigest(),
                "deepscientist_prompt_contract_sha256": (
                    _deepscientist_prompt_contract_sha256(tmp_path / "ds-src")
                ),
                "controller_public_validation": True,
                "agent_public_evaluation_budget": 0,
                "remote_experiment_root": "/remote/experiment",
            }
        ),
        encoding="utf-8",
    )

    cell, resources = build_cell_and_resources(
        experiment_root=root,
        task_id="task-a",
        framework="deepscientist",
        arm="LITERATURE_PRIOR",
        seed=7,
        rounds=3,
        phase="development",
        counted=False,
        codex_binary=tmp_path / "codex.exe",
        execution_codex_home=tmp_path / "codex-home",
        python=tmp_path / "python.exe",
        deepscientist_src=tmp_path / "ds-src",
        deepscientist_home_root=tmp_path / "ds-runtime",
        deepscientist_home_template=tmp_path / "ds-home",
        autoresearch_root=tmp_path / "autoresearch",
        remote_experiment_root=None,
        agent_timeout_seconds=90,
        remote_timeout_seconds=30,
        attempt=2,
        stage_cooldown_seconds=12,
        round_cooldown_seconds=34,
    )

    assert cell.arm == "LITERATURE_PRIOR"
    assert cell.phase == "development"
    assert cell.metric_key == "rmse"
    assert cell.baseline_metric == 2.5
    assert cell.model == "gpt-5.6-terra"
    assert cell.reasoning_effort == "medium"
    assert resources.arm_bundle == arm.resolve()
    assert resources.remote_experiment_root == "/remote/experiment"
    assert resources.controller_public_validation is True
    assert resources.agent_public_evaluation_budget == 0
    assert resources.stage_cooldown_seconds == 12
    assert resources.round_cooldown_seconds == 34
    assert cell.cell_id.startswith("fixture-v8|")
    assert "replicate_id=7" in cell.cell_id
    assert cell.cell_id.endswith("attempt=2")


def test_fixed_launcher_rejects_frozen_runner_hash_mismatch(tmp_path: Path) -> None:
    root = tmp_path / "experiment"
    root.mkdir()
    (root / "execution_manifest.json").write_text(
        json.dumps(
            {
                "runner_code_sha256": "0" * 64,
                "prompt_template_sha256": fixed_campaign._prompt_template_sha256(),
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="runner code hash mismatch"):
        build_cell_and_resources(
            experiment_root=root,
            task_id="task-a",
            framework="deepscientist",
            arm="NATIVE",
            seed=1,
            rounds=1,
            phase="smoke",
            counted=False,
            codex_binary=tmp_path / "codex.exe",
            execution_codex_home=tmp_path / "codex-home",
            python=tmp_path / "python.exe",
            deepscientist_src=tmp_path / "ds-src",
            deepscientist_home_root=tmp_path / "ds-runtime",
            deepscientist_home_template=tmp_path / "ds-home",
            autoresearch_root=tmp_path / "autoresearch",
            remote_experiment_root="/remote/experiment",
            agent_timeout_seconds=90,
            remote_timeout_seconds=30,
            attempt=1,
        )


def test_v12_launcher_rejects_invalid_candidate_policy_mismatch(tmp_path: Path) -> None:
    root = tmp_path / "experiment"
    root.mkdir()
    (root / "execution_manifest.json").write_text(
        json.dumps(
            {
                "protocol_id": "fixture-v12",
                "invalid_candidate_policy": "fatal_cell_failure",
                "agent_process_failure_policy": (
                    fixed_runner.AGENT_PROCESS_FAILURE_POLICY
                ),
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="invalid candidate policy mismatch"):
        build_cell_and_resources(
            experiment_root=root,
            task_id="task-a",
            framework="autoresearch",
            arm="NATIVE",
            seed=1,
            rounds=3,
            phase="confirmatory",
            counted=True,
            codex_binary=tmp_path / "codex.exe",
            execution_codex_home=tmp_path / "codex-home",
            python=tmp_path / "python.exe",
            deepscientist_src=tmp_path / "ds-src",
            deepscientist_home_root=tmp_path / "ds-runtime",
            deepscientist_home_template=tmp_path / "ds-home",
            autoresearch_root=tmp_path / "autoresearch",
            remote_experiment_root="/remote/experiment",
            agent_timeout_seconds=90,
            remote_timeout_seconds=30,
            attempt=1,
        )


def test_fixed_launcher_reads_baseline_metric(tmp_path: Path) -> None:
    root = tmp_path / "experiment"
    workspace = root / "tasks" / "task-a" / "workspace_seed"
    arm = root / "arms" / "task-a" / "NATIVE"
    workspace.mkdir(parents=True)
    arm.mkdir(parents=True)
    (workspace / "task_contract.json").write_text(
        json.dumps({"allowed_edit_surface": ["method.py"], "metric_key": "score"}),
        encoding="utf-8",
    )
    (workspace / "method.py").write_text("", encoding="utf-8")
    (root / "execution_manifest.json").write_text(
        json.dumps(
            {
                "task_ids": ["task-a"],
                "arms": ["NATIVE"],
                "baseline_metric": {"task-a": 1.0},
                "evaluator_sha256": {"task-a": "a" * 64},
                "remote_experiment_root": "/remote/experiment",
            }
        ),
        encoding="utf-8",
    )

    cell, _ = build_cell_and_resources(
        experiment_root=root,
        task_id="task-a",
        framework="autoresearch",
        arm="NATIVE",
        seed=1,
        rounds=1,
        phase="smoke",
        counted=False,
        codex_binary=tmp_path / "codex.exe",
        execution_codex_home=tmp_path / "codex-home",
        python=tmp_path / "python.exe",
        deepscientist_src=tmp_path / "ds-src",
        deepscientist_home_root=tmp_path / "ds-runtime",
        deepscientist_home_template=tmp_path / "ds-home",
        autoresearch_root=tmp_path / "autoresearch",
        remote_experiment_root=None,
        agent_timeout_seconds=90,
        remote_timeout_seconds=30,
        attempt=1,
    )

    assert cell.baseline_metric == 1.0


def test_fixed_launcher_is_directly_executable() -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "run_heldout_fixed_prior_cell.py"),
            "--help",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "--experiment-root" in result.stdout
    assert "--replicate-id" in result.stdout
    assert "--seed" in result.stdout
    assert "--stage-cooldown-seconds" in result.stdout
    assert "--round-cooldown-seconds" in result.stdout
