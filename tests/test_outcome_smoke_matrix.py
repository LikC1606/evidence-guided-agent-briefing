#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"
REQUIRED_ARMS = ("NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF")


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def make_run(tmp_path: Path, *, outcome_slot: str, task: str, arm: str, seed: int = 1) -> dict[str, object]:
    task_slug = task.lower().replace(" ", "-")
    workspace = tmp_path / "runs" / outcome_slot / task_slug / arm.lower()
    workspace.mkdir(parents=True)
    task_root = tmp_path / "tasks" / task_slug
    task_root.mkdir(parents=True, exist_ok=True)
    return {
        "run_id": f"profile__{outcome_slot}__bench__{task_slug}__{arm.lower()}__seed{seed}",
        "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
        "profile_slug": "prompt-profile",
        "outcome_slot": outcome_slot,
        "benchmark": "Bench",
        "task": task,
        "task_root": str(task_root),
        "seed": seed,
        "arm": arm,
        "budget": "50 rounds",
        "model_backend": "codex local key",
        "agent": "DeepScientist",
        "workspace": str(workspace),
        "must_mount": ["agent_brief.md", "policy_ir.json"] if arm == "VERIFIED_POLICY_BRIEF" else [],
        "must_not_mount": ["agent_brief.md"] if arm == "NO_BRIEF" else [],
        "status": "planned",
    }


def make_matrix(tmp_path: Path, runs: list[dict[str, object]]) -> Path:
    matrix_path = tmp_path / "matrix.json"
    write_json(
        matrix_path,
        {
            "contract_version": "egab.outcome_bound_benchmark_run_matrix.v1",
            "status": "ok",
            "binding_slot_count": 1,
            "run_count": len(runs),
            "arms": list(REQUIRED_ARMS),
            "matched_factors": {"budget": "50 rounds", "model_backend": "codex local key"},
            "validity_controls": ["source matrix validation"],
            "runs": runs,
        },
    )
    return matrix_path


def test_outcome_smoke_matrix_selects_complete_matched_triple(tmp_path: Path) -> None:
    runs = [make_run(tmp_path, outcome_slot="outcome_001", task="Task A", arm=arm) for arm in REQUIRED_ARMS]
    matrix_path = make_matrix(tmp_path, runs)
    output_dir = tmp_path / "smoke"

    completed = run_cli(
        "outcome-smoke-matrix",
        "--matrix-json",
        str(matrix_path),
        "--output-dir",
        str(output_dir),
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    smoke = json.loads((output_dir / "outcome_smoke_matrix.json").read_text(encoding="utf-8"))
    assert smoke["contract_version"] == "egab.outcome_smoke_matrix.v1"
    assert smoke["run_count"] == 3
    assert smoke["binding_slot_count"] == 1
    assert [run["arm"] for run in smoke["runs"]] == list(REQUIRED_ARMS)
    assert smoke["smoke_selection"]["task"] == "Task A"
    assert smoke["matched_factors"]["smoke_outcome_slot"] == "outcome_001"
    assert (output_dir / "outcome_smoke_matrix.csv").is_file()
    assert (output_dir / "outcome_smoke_matrix.md").is_file()


def test_outcome_smoke_matrix_rejects_incomplete_group(tmp_path: Path) -> None:
    runs = [
        make_run(tmp_path, outcome_slot="outcome_001", task="Task A", arm="NO_BRIEF"),
        make_run(tmp_path, outcome_slot="outcome_001", task="Task A", arm="FREE_TEXT_BRIEF"),
    ]
    matrix_path = make_matrix(tmp_path, runs)
    output_dir = tmp_path / "smoke"

    completed = run_cli(
        "outcome-smoke-matrix",
        "--matrix-json",
        str(matrix_path),
        "--output-dir",
        str(output_dir),
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "failed"
    smoke = json.loads((output_dir / "outcome_smoke_matrix.json").read_text(encoding="utf-8"))
    assert smoke["status"] == "failed"
    assert "no matched group contains exactly one run" in smoke["errors"][0]
    assert "VERIFIED_POLICY_BRIEF" in smoke["incomplete_groups"][0]["errors"][0]
    assert not (output_dir / "outcome_smoke_matrix.csv").exists()


def test_outcome_smoke_matrix_filters_and_skips_started_workspaces(tmp_path: Path) -> None:
    task_a_runs = [make_run(tmp_path, outcome_slot="outcome_001", task="Task A", arm=arm) for arm in REQUIRED_ARMS]
    task_b_runs = [make_run(tmp_path, outcome_slot="outcome_002", task="Task B", arm=arm) for arm in REQUIRED_ARMS]
    Path(str(task_a_runs[2]["workspace"]), "deepscientist_input").mkdir()
    matrix_path = make_matrix(tmp_path, [*task_a_runs, *task_b_runs])

    completed = run_cli(
        "outcome-smoke-matrix",
        "--matrix-json",
        str(matrix_path),
        "--output-dir",
        str(tmp_path / "smoke_clean"),
    )

    assert completed.returncode == 0, completed.stderr
    clean_smoke = json.loads((tmp_path / "smoke_clean" / "outcome_smoke_matrix.json").read_text(encoding="utf-8"))
    assert clean_smoke["smoke_selection"]["task"] == "Task B"

    completed_started = run_cli(
        "outcome-smoke-matrix",
        "--matrix-json",
        str(matrix_path),
        "--output-dir",
        str(tmp_path / "smoke_started"),
        "--outcome-slot",
        "outcome_001",
        "--allow-started-workspaces",
    )

    assert completed_started.returncode == 0, completed_started.stderr
    started_smoke = json.loads((tmp_path / "smoke_started" / "outcome_smoke_matrix.json").read_text(encoding="utf-8"))
    assert started_smoke["smoke_selection"]["task"] == "Task A"
    assert started_smoke["smoke_selection"]["allow_started_workspaces"] is True
