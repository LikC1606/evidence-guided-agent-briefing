#!/usr/bin/env python3

from __future__ import annotations

import sys
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"


def test_cli_benchmark_launch_writes_shell_and_json_plan(tmp_path: Path) -> None:
    matrix_dir = tmp_path / "matrix"
    launch_dir = tmp_path / "launch"

    matrix_result = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "benchmark-matrix",
            "--benchmark",
            "MLAgentBench",
            "--task",
            "demo task",
            "--seed",
            "11",
            "--seed",
            "13",
            "--budget",
            "100 rounds",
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
            sys.executable,
            str(CLI),
            "benchmark-launch",
            "--matrix",
            str(matrix_dir / "benchmark_run_matrix.json"),
            "--command-template",
            "python run.py --workspace {workspace} --arm {arm} --seed {seed}",
            "--output-dir",
            str(launch_dir),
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
    assert payload["launch_plan_json"].endswith("benchmark_launch_plan.json")
    assert payload["launch_plan_sh"].endswith("benchmark_launch_plan.sh")
    assert Path(payload["launch_plan_json"]).is_file()
    assert Path(payload["launch_plan_sh"]).is_file()

    plan = json.loads((launch_dir / "benchmark_launch_plan.json").read_text(encoding="utf-8"))
    assert plan["contract_version"] == "egab.benchmark_launch_plan.v1"
    assert plan["run_count"] == 6
    assert plan["command_template"] == "python run.py --workspace {workspace} --arm {arm} --seed {seed}"
    assert plan["matrix_path"].endswith("benchmark_run_matrix.json")
    assert plan["runs"][0]["command"].startswith("python run.py --workspace ")

    shell_text = (launch_dir / "benchmark_launch_plan.sh").read_text(encoding="utf-8")
    assert "#!/usr/bin/env bash" in shell_text
    assert "python run.py --workspace" in shell_text


def test_cli_benchmark_launch_supports_mlagentbench_preset(tmp_path: Path) -> None:
    matrix_dir = tmp_path / "matrix"
    mount_dir = tmp_path / "mounts"
    launch_dir = tmp_path / "launch"
    repo_root = tmp_path / "MLAgentBench"
    repo_root.mkdir()

    matrix_result = subprocess.run(
        [
            sys.executable,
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

    mount_result = subprocess.run(
        [
            sys.executable,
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
    assert mount_result.returncode == 0, mount_result.stderr

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "benchmark-launch",
            "--matrix",
            str(mount_dir / "benchmark_run_matrix_with_mounts.json"),
            "--preset",
            "mlagentbench",
            "--repo-root",
            str(repo_root),
            "--python",
            "/usr/bin/python",
            "--device",
            "0",
            "--agent-type",
            "Agent",
            "--agent-max-steps",
            "1",
            "--llm-name",
            "gpt-4-0125-preview",
            "--fast-llm-name",
            "gpt-3.5-turbo",
            "--output-dir",
            str(launch_dir),
            "--overwrite",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    plan = json.loads((launch_dir / "benchmark_launch_plan.json").read_text(encoding="utf-8"))
    assert plan["preset"] == "mlagentbench"
    assert plan["repo_root"] == str(repo_root.resolve())
    command = plan["runs"][0]["command"]
    assert "python -u -m MLAgentBench.runner" in command
    assert "--task vectorization" in command
    assert "--agent-type Agent" in command
    assert "--agent-max-steps 1" in command
    assert "mlagentbench_runner.log" in command
    no_brief_command = next(run for run in plan["runs"] if run["arm"] == "NO_BRIEF")["command"]
    verified_command = next(run for run in plan["runs"] if run["arm"] == "VERIFIED_POLICY_BRIEF")["command"]
    assert "--egab-mount-dir" not in no_brief_command
    assert "--egab-mount-dir" in verified_command


def test_cli_benchmark_launch_assigns_devices_and_parallel_shell(tmp_path: Path) -> None:
    matrix_dir = tmp_path / "matrix"
    launch_dir = tmp_path / "launch"

    matrix_result = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "benchmark-matrix",
            "--benchmark",
            "DeepScientist",
            "--task",
            "agent_failure_attribution",
            "--seed",
            "11",
            "--seed",
            "13",
            "--budget",
            "50 rounds",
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
            sys.executable,
            str(CLI),
            "benchmark-launch",
            "--matrix",
            str(matrix_dir / "benchmark_run_matrix.json"),
            "--command-template",
            "python run.py --device {device} --workspace {workspace_sh} --arm {arm_sh}",
            "--devices",
            "0,1",
            "--max-parallel",
            "2",
            "--output-dir",
            str(launch_dir),
            "--overwrite",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    plan = json.loads((launch_dir / "benchmark_launch_plan.json").read_text(encoding="utf-8"))
    assert plan["device_pool"] == ["0", "1"]
    assert plan["max_parallel"] == 2
    assert plan["launch_mode"] == "parallel"
    assert [run["assigned_device"] for run in plan["runs"]] == ["0", "1", "0", "1", "0", "1"]
    assert "--device 0" in plan["runs"][0]["command"]
    assert "--device 1" in plan["runs"][1]["command"]

    shell_text = (launch_dir / "benchmark_launch_plan.sh").read_text(encoding="utf-8")
    assert "Queueing" in shell_text
    assert "wait -n" in shell_text
    assert "export CUDA_VISIBLE_DEVICES=0" in shell_text
    assert "export CUDA_VISIBLE_DEVICES=1" in shell_text
