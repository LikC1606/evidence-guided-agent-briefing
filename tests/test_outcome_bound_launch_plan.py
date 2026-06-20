#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from scripts.generate_outcome_bound_launch_plan import device_pool_validation_error, parse_devices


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


def test_outcome_bound_launch_device_pool_validation_helpers() -> None:
    assert parse_devices("auto", visible_device_count=2) == ["0", "1"]
    assert parse_devices("0,1", visible_device_count=2) == ["0", "1"]
    assert "not visible" in device_pool_validation_error(["0", "2"], 2)
    assert parse_devices("cuda:0", visible_device_count=2) == ["cuda:0"]


def test_outcome_bound_launch_writes_parallel_plan_and_workspace_manifests(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    task_root.mkdir()
    workspace_a = tmp_path / "runs" / "a"
    workspace_b = tmp_path / "runs" / "b"
    workspace_a.mkdir(parents=True)
    workspace_b.mkdir(parents=True)
    (workspace_b / "agent_brief.md").write_text("# Brief\n", encoding="utf-8")
    (workspace_b / "policy_ir.json").write_text("{}\n", encoding="utf-8")
    matrix_path = tmp_path / "outcome_bound_benchmark_run_matrix.json"
    write_json(
        matrix_path,
        {
            "contract_version": "egab.outcome_bound_benchmark_run_matrix.v1",
            "status": "ok",
            "binding_slot_count": 1,
            "run_count": 2,
            "matched_factors": {"budget": "50 rounds", "model_backend": "codex local key"},
            "runs": [
                {
                    "run_id": "run_a",
                    "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
                    "profile_slug": "prompt-profile",
                    "outcome_slot": "outcome_001",
                    "benchmark": "Bench",
                    "task": "Task",
                    "task_root": str(task_root),
                    "seed": 1,
                    "arm": "NO_BRIEF",
                    "budget": "50 rounds",
                    "model_backend": "codex local key",
                    "agent": "DeepScientist",
                    "workspace": str(workspace_a),
                    "must_mount": [],
                    "must_not_mount": ["agent_brief.md"],
                    "status": "planned",
                },
                {
                    "run_id": "run_b",
                    "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
                    "profile_slug": "prompt-profile",
                    "outcome_slot": "outcome_001",
                    "benchmark": "Bench",
                    "task": "Task",
                    "task_root": str(task_root),
                    "seed": 1,
                    "arm": "VERIFIED_POLICY_BRIEF",
                    "budget": "50 rounds",
                    "model_backend": "codex local key",
                    "agent": "DeepScientist",
                    "workspace": str(workspace_b),
                    "must_mount": ["agent_brief.md", "policy_ir.json"],
                    "must_not_mount": [],
                    "status": "planned",
                },
            ],
        },
    )
    launch_dir = tmp_path / "launch"

    completed = run_cli(
        "outcome-bound-launch",
        "--matrix-json",
        str(matrix_path),
        "--command-template",
        "python run_ds.py --task-root {task_root_sh} --workspace {workspace_sh} --arm {arm_sh} --seed {seed} --device {assigned_device}",
        "--devices",
        "cuda:0,cuda:1",
        "--max-parallel",
        "2",
        "--env",
        "EGAB_LOCAL_KEY=local-key",
        "--output-dir",
        str(launch_dir),
        "--overwrite",
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    assert payload["run_count"] == 2
    plan = json.loads((launch_dir / "outcome_bound_launch_plan.json").read_text(encoding="utf-8"))
    assert plan["contract_version"] == "egab.outcome_bound_launch_plan.v1"
    assert plan["device_pool"] == ["cuda:0", "cuda:1"]
    assert plan["max_parallel"] == 2
    assert plan["runs"][0]["assigned_device"] == "cuda:0"
    assert plan["runs"][1]["assigned_device"] == "cuda:1"
    assert "--task-root" in plan["runs"][0]["command"]
    assert "--device cuda:1" in plan["runs"][1]["command"]
    shell_text = (launch_dir / "outcome_bound_launch_plan.sh").read_text(encoding="utf-8")
    assert "Queueing run_a on device cuda:0" in shell_text
    assert "wait -n" in shell_text
    assert "export CUDA_VISIBLE_DEVICES=cuda:1" in shell_text
    assert "export EGAB_LOCAL_KEY=local-key" in shell_text
    manifest = json.loads((workspace_b / "launch_manifest.json").read_text(encoding="utf-8"))
    assert manifest["run_id"] == "run_b"
    assert manifest["assigned_device"] == "cuda:1"
    assert "run_ds.py" in manifest["command"]


def test_outcome_bound_launch_rejects_missing_required_mounts(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    task_root.mkdir()
    workspace = tmp_path / "runs" / "verified"
    workspace.mkdir(parents=True)
    matrix_path = tmp_path / "matrix.json"
    write_json(
        matrix_path,
        {
            "contract_version": "egab.outcome_bound_benchmark_run_matrix.v1",
            "status": "ok",
            "binding_slot_count": 1,
            "run_count": 1,
            "matched_factors": {},
            "runs": [
                {
                    "run_id": "verified_missing_mount",
                    "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
                    "profile_slug": "prompt-profile",
                    "outcome_slot": "outcome_001",
                    "benchmark": "Bench",
                    "task": "Task",
                    "task_root": str(task_root),
                    "seed": 1,
                    "arm": "VERIFIED_POLICY_BRIEF",
                    "budget": "50 rounds",
                    "model_backend": "codex local key",
                    "agent": "DeepScientist",
                    "workspace": str(workspace),
                    "must_mount": ["agent_brief.md", "policy_ir.json"],
                    "must_not_mount": [],
                    "status": "planned",
                }
            ],
        },
    )

    completed = run_cli(
        "outcome-bound-launch",
        "--matrix-json",
        str(matrix_path),
        "--command-template",
        "python run_ds.py --workspace {workspace_sh}",
        "--output-dir",
        str(tmp_path / "launch"),
        "--overwrite",
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "failed"
    assert "missing required mounted artifact" in payload["errors"][0]


def test_outcome_bound_launch_rejects_polluted_task_root(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    task_root.mkdir()
    (task_root / "policy_ir.json").write_text("{}\n", encoding="utf-8")
    workspace = tmp_path / "runs" / "no_brief"
    workspace.mkdir(parents=True)
    matrix_path = tmp_path / "matrix.json"
    write_json(
        matrix_path,
        {
            "contract_version": "egab.outcome_bound_benchmark_run_matrix.v1",
            "status": "ok",
            "binding_slot_count": 1,
            "run_count": 1,
            "matched_factors": {},
            "runs": [
                {
                    "run_id": "polluted_task_root",
                    "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
                    "profile_slug": "prompt-profile",
                    "outcome_slot": "outcome_001",
                    "benchmark": "Bench",
                    "task": "Task",
                    "task_root": str(task_root),
                    "seed": 1,
                    "arm": "NO_BRIEF",
                    "budget": "50 rounds",
                    "model_backend": "codex local key",
                    "agent": "DeepScientist",
                    "workspace": str(workspace),
                    "must_mount": [],
                    "must_not_mount": ["policy_ir.json"],
                    "status": "planned",
                }
            ],
        },
    )

    completed = run_cli(
        "outcome-bound-launch",
        "--matrix-json",
        str(matrix_path),
        "--command-template",
        "python run_ds.py --workspace {workspace_sh}",
        "--output-dir",
        str(tmp_path / "launch"),
        "--overwrite",
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert any("task_root contains forbidden EGAB artifact: policy_ir.json" in error for error in payload["errors"])


def test_outcome_bound_launch_rejects_no_brief_mount_audit_sidecar(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    task_root.mkdir()
    workspace = tmp_path / "runs" / "no_brief"
    workspace.mkdir(parents=True)
    write_json(workspace / "egab_mount_audit.json", {"selected_agent_brief_candidate": {"present": True}})
    matrix_path = tmp_path / "matrix.json"
    write_json(
        matrix_path,
        {
            "contract_version": "egab.outcome_bound_benchmark_run_matrix.v1",
            "status": "ok",
            "binding_slot_count": 1,
            "run_count": 1,
            "matched_factors": {},
            "runs": [
                {
                    "run_id": "no_brief_with_audit",
                    "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
                    "profile_slug": "prompt-profile",
                    "outcome_slot": "outcome_001",
                    "benchmark": "Bench",
                    "task": "Task",
                    "task_root": str(task_root),
                    "seed": 1,
                    "arm": "NO_BRIEF",
                    "budget": "50 rounds",
                    "model_backend": "codex local key",
                    "agent": "DeepScientist",
                    "workspace": str(workspace),
                    "must_mount": [],
                    "must_not_mount": [],
                    "status": "planned",
                }
            ],
        },
    )

    completed = run_cli(
        "outcome-bound-launch",
        "--matrix-json",
        str(matrix_path),
        "--command-template",
        "python run_ds.py --workspace {workspace_sh}",
        "--output-dir",
        str(tmp_path / "launch"),
        "--overwrite",
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert any("forbidden artifact present: egab_mount_audit.json" in error for error in payload["errors"])


def test_outcome_bound_launch_rejects_failed_verified_mount_audit(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    task_root.mkdir()
    workspace = tmp_path / "runs" / "verified"
    workspace.mkdir(parents=True)
    (workspace / "agent_brief.md").write_text("# Brief\n", encoding="utf-8")
    (workspace / "policy_ir.json").write_text("{}\n", encoding="utf-8")
    write_json(
        workspace / "egab_mount_audit.json",
        {
            "selected_agent_brief_candidate": {
                "present": True,
                "status": "failed",
                "errors": ["selected candidate future repair specs missing fields: artifact_targets"],
                "future_only_repair_spec_audit": {
                    "action_count": 1,
                    "spec_count": 1,
                    "required_fields_present": False,
                    "missing_fields": ["artifact_targets"],
                    "validation_gates": ["validate_policy_ir"],
                },
            }
        },
    )
    matrix_path = tmp_path / "matrix.json"
    write_json(
        matrix_path,
        {
            "contract_version": "egab.outcome_bound_benchmark_run_matrix.v1",
            "status": "ok",
            "binding_slot_count": 1,
            "run_count": 1,
            "matched_factors": {},
            "runs": [
                {
                    "run_id": "verified_bad_audit",
                    "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
                    "profile_slug": "prompt-profile",
                    "outcome_slot": "outcome_001",
                    "benchmark": "Bench",
                    "task": "Task",
                    "task_root": str(task_root),
                    "seed": 1,
                    "arm": "VERIFIED_POLICY_BRIEF",
                    "budget": "50 rounds",
                    "model_backend": "codex local key",
                    "agent": "DeepScientist",
                    "workspace": str(workspace),
                    "must_mount": ["agent_brief.md", "policy_ir.json"],
                    "must_not_mount": [],
                    "status": "planned",
                }
            ],
        },
    )

    completed = run_cli(
        "outcome-bound-launch",
        "--matrix-json",
        str(matrix_path),
        "--command-template",
        "python run_ds.py --workspace {workspace_sh}",
        "--output-dir",
        str(tmp_path / "launch"),
        "--overwrite",
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert any("selected_agent_brief_candidate audit failed" in error for error in payload["errors"])
