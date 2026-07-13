import subprocess
import sys
from pathlib import Path

import pytest

import egab
from scripts.freeze_task_prior import freeze_task_prior
from scripts.run_task_prior_pipeline import PIPELINE_STAGES, parse_args, run_staged_pipeline
from test_task_prior_freeze import make_task_prior


ROOT = Path(__file__).resolve().parents[1]


def test_pipeline_stops_at_first_failed_stage_and_persists_state(tmp_path: Path) -> None:
    calls: list[str] = []

    def succeed(stage: str) -> dict[str, object]:
        calls.append(stage)
        return {"status": "ok", "stage": stage}

    def fail(stage: str) -> dict[str, object]:
        calls.append(stage)
        raise ValueError("fixture acquisition failure")

    handlers = {stage: (lambda stage=stage: succeed(stage)) for stage in PIPELINE_STAGES}
    handlers["sources_acquired"] = lambda: fail("sources_acquired")
    state_path = tmp_path / "pipeline_state.json"

    state = run_staged_pipeline(state_path, handlers)

    assert calls == list(PIPELINE_STAGES[:5])
    assert state["status"] == "failed"
    assert state["failed_stage"] == "sources_acquired"
    assert state["automatic_retries"] == 0
    assert state["completed_stages"] == list(PIPELINE_STAGES[:4])
    assert state_path.is_file()


def test_pipeline_requires_one_handler_per_declared_stage(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="missing pipeline handlers"):
        run_staged_pipeline(tmp_path / "state.json", {})


def test_mutable_pipeline_state_is_not_part_of_frozen_package(tmp_path: Path) -> None:
    task_prior = make_task_prior(tmp_path / "task_prior")
    state = task_prior / ".pipeline" / "pipeline_state.json"
    state.parent.mkdir()
    state.write_text("{}\n", encoding="utf-8")

    manifest = freeze_task_prior(task_prior)

    assert all(not row["path"].startswith(".pipeline/") for row in manifest["files"])


def test_task_prior_commands_are_registered() -> None:
    expected = {
        "task-prior": "scripts/run_task_prior_pipeline.py",
        "task-prior-freeze": "scripts/freeze_task_prior.py",
        "task-prior-arms": "scripts/generate_prior_arm_artifacts.py",
        "task-prior-mount-deepscientist": "scripts/mount_deepscientist_prior.py",
        "task-prior-mount-autoresearch": "scripts/mount_autoresearch_prior.py",
    }
    assert {name: egab.COMMANDS.get(name) for name in expected} == expected


def test_default_pipeline_exposes_opt_in_task_prior_mode() -> None:
    completed = subprocess.run(
        [sys.executable, "scripts/run_default_briefing_pipeline.py", "--help"],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert completed.returncode == 0
    assert "--task-prior" in completed.stdout
    assert "--task-contract" in completed.stdout


def test_task_prior_pipeline_defaults_to_legacy_soft_prior() -> None:
    args = parse_args(["--task-contract", "task.json", "--output", "out"])

    assert args.prior_mode == "soft-prior"


def test_task_prior_pipeline_accepts_explicit_bayesian_prior_mode() -> None:
    args = parse_args(
        [
            "--task-contract",
            "task.json",
            "--output",
            "out",
            "--prior-mode",
            "bayesian-prior",
        ]
    )

    assert args.prior_mode == "bayesian-prior"


def test_task_prior_pipeline_accepts_explicit_theory_aligned_mode() -> None:
    args = parse_args(
        [
            "--task-contract",
            "task.json",
            "--output",
            "out",
            "--prior-mode",
            "theory-aligned-prior",
        ]
    )

    assert args.prior_mode == "theory-aligned-prior"


def test_task_prior_pipeline_accepts_dynamic_task_belief_mode() -> None:
    args = parse_args(
        [
            "--task-contract",
            "task.json",
            "--output",
            "out",
            "--prior-mode",
            "dynamic-task-belief",
        ]
    )

    assert args.prior_mode == "dynamic-task-belief"
