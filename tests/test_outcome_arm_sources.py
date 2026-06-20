#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"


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


def make_lm_task(task_root: Path) -> None:
    task_root.mkdir(parents=True)
    write_json(
        task_root / "task_context.json",
        {
            "task_slug": "synthetic_lm",
            "task": "Synthetic LM training",
            "task_objective": "Improve a small language model training benchmark under equal budget.",
            "benchmark": "SyntheticTrain",
            "metric": "validation loss",
            "metric_direction": "min",
            "budget": "20 rounds",
            "task_regime": "language model training",
            "domain_pack": "lm_static_pack",
            "allowed_edits": ["train.py", "config.py"],
            "forbidden_edits": ["evaluator.py", "data split", "metric parser"],
            "resource_limits": "one GPU, fixed wall-clock budget",
            "success_rule": "Minimize validation loss under the same data, seed, evaluator, and budget.",
        },
    )
    (task_root / "README.md").write_text(
        "Transformer language model training benchmark. Candidate routes may adjust optimizer schedule, "
        "warmup, batch size, gradient accumulation, and memory-safe throughput while preserving validation loss evaluation.\n",
        encoding="utf-8",
    )
    (task_root / "train.py").write_text(
        "optimizer = 'adamw'\nlearning_rate = 3e-4\nwarmup_steps = 100\nbatch_size = 64\n",
        encoding="utf-8",
    )
    (task_root / "config.py").write_text("max_steps = 1000\n", encoding="utf-8")
    write_json(task_root / "json" / "metric_contract.json", {"metric": "validation_loss", "direction": "min"})


def test_outcome_arm_sources_builds_verified_source_bundle(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    workspace = tmp_path / "runs" / "verified"
    workspace.mkdir(parents=True)
    make_lm_task(task_root)
    matrix_path = tmp_path / "matrix.json"
    write_json(
        matrix_path,
        {
            "contract_version": "egab.outcome_bound_benchmark_run_matrix.v1",
            "status": "ok",
            "runs": [
                {
                    "run_id": "verified",
                    "arm": "VERIFIED_POLICY_BRIEF",
                    "task_root": str(task_root),
                    "workspace": str(workspace),
                    "must_mount": ["agent_brief.md", "policy_ir.json"],
                    "must_not_mount": [],
                }
            ],
        },
    )

    completed = run_cli(
        "outcome-arm-sources",
        "--matrix-json",
        str(matrix_path),
        "--output-dir",
        str(tmp_path / "sources"),
        "--overwrite",
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    assert payload["task_count"] == 1
    assert payload["ready_source_count"] == 1
    source_map = Path(payload["artifact_source_map"])
    assert source_map.is_file()
    source_root = tmp_path / "sources" / "sources" / "task"
    assert (source_root / "agent_brief.md").is_file()
    assert (source_root / "policy_ir.json").is_file()
    assert (source_root / "arm_artifacts" / "FREE_TEXT_BRIEF" / "free_text_brief.md").is_file()
    assert (source_root / "arm_artifacts" / "VERIFIED_POLICY_BRIEF" / "agent_brief.md").is_file()
    report = json.loads((tmp_path / "sources" / "outcome_arm_sources.json").read_text(encoding="utf-8"))
    assert report["sources"][0]["evidence_count"] >= 5


def test_outcome_arm_sources_rejects_polluted_task_root(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    workspace = tmp_path / "runs" / "verified"
    workspace.mkdir(parents=True)
    make_lm_task(task_root)
    (task_root / "agent_brief.md").write_text("# stale\n", encoding="utf-8")
    matrix_path = tmp_path / "matrix.json"
    write_json(
        matrix_path,
        {
            "contract_version": "egab.outcome_bound_benchmark_run_matrix.v1",
            "status": "ok",
            "runs": [
                {
                    "run_id": "verified",
                    "arm": "VERIFIED_POLICY_BRIEF",
                    "task_root": str(task_root),
                    "workspace": str(workspace),
                    "must_mount": ["agent_brief.md", "policy_ir.json"],
                    "must_not_mount": [],
                }
            ],
        },
    )

    completed = run_cli(
        "outcome-arm-sources",
        "--matrix-json",
        str(matrix_path),
        "--output-dir",
        str(tmp_path / "sources"),
        "--overwrite",
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "failed"
    report = json.loads((tmp_path / "sources" / "outcome_arm_sources.json").read_text(encoding="utf-8"))
    assert any("task_root contains forbidden EGAB artifact: agent_brief.md" in error for error in report["sources"][0]["errors"])
