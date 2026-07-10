#!/usr/bin/env python3

from __future__ import annotations

import json
import hashlib
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"


def test_cli_benchmark_mounts_copies_arm_artifacts_and_preserves_no_brief(tmp_path: Path) -> None:
    matrix_dir = tmp_path / "matrix"
    mount_dir = tmp_path / "mounts"

    matrix_result = subprocess.run(
        [
            "python3",
            str(CLI),
            "benchmark-matrix",
            "--benchmark",
            "MLAgentBench",
            "--task",
            "vectorization",
            "--seed",
            "11",
            "--budget",
            "5 steps",
            "--output-dir",
            str(matrix_dir),
            "--overwrite",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert matrix_result.returncode == 0, matrix_result.stderr

    completed = subprocess.run(
        [
            "python3",
            str(CLI),
            "benchmark-mounts",
            "--matrix",
            str(matrix_dir / "benchmark_run_matrix.json"),
            "--task-root",
            str(ROOT / "examples" / "minimal" / "task"),
            "--output-dir",
            str(mount_dir),
            "--overwrite",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    assert payload["mounted_run_count"] == 2
    assert Path(payload["run_matrix_with_mounts"]).is_file()
    assert Path(payload["mount_report"]).is_file()

    mounted_matrix = json.loads((mount_dir / "benchmark_run_matrix_with_mounts.json").read_text(encoding="utf-8"))
    runs = mounted_matrix["runs"]
    no_brief = next(run for run in runs if run["arm"] == "NO_BRIEF")
    free_text = next(run for run in runs if run["arm"] == "FREE_TEXT_BRIEF")
    verified = next(run for run in runs if run["arm"] == "VERIFIED_POLICY_BRIEF")

    assert no_brief["egab_mount_dir"] == ""
    assert no_brief["egab_mount_files"] == []
    assert no_brief["egab_mount_sha256"] == {}
    assert (Path(free_text["egab_mount_dir"]) / "free_text_brief.md").is_file()
    assert (Path(verified["egab_mount_dir"]) / "agent_brief.md").is_file()
    assert (Path(verified["egab_mount_dir"]) / "policy_ir.json").is_file()
    for run in [free_text, verified]:
        assert set(run["egab_mount_sha256"]) == set(run["egab_mount_files"])
        for filename, expected_hash in run["egab_mount_sha256"].items():
            assert hashlib.sha256((Path(run["egab_mount_dir"]) / filename).read_bytes()).hexdigest() == expected_hash

    run_manifest = Path(verified["workspace"]) / "run_manifest.json"
    manifest_payload = json.loads(run_manifest.read_text(encoding="utf-8"))
    assert manifest_payload["egab_mount_files"] == ["agent_brief.md", "policy_ir.json"]
    assert manifest_payload["egab_mount_sha256"] == verified["egab_mount_sha256"]
