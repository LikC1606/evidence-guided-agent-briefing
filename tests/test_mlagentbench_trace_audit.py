#!/usr/bin/env python3

from __future__ import annotations

import sys
import csv
import json
import subprocess
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"


def write_trace(path: Path, actions: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "steps": actions,
                "low_level_steps": actions,
                "action_infos": [],
                "task_description": "Synthetic task.",
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def action(name: str, file_name: str = "", observation: str = "") -> dict[str, object]:
    args = {"file_name": file_name} if file_name else {}
    return {"action": {"name": name, "args": args}, "observation": observation, "timestamp": 1.0}


def write_matrix(matrix_path: Path, runs: list[dict[str, object]]) -> None:
    matrix_path.write_text(
        json.dumps(
            {
                "contract_version": "egab.benchmark_run_matrix.v1",
                "status": "ok",
                "runs": runs,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def run_audit(matrix_path: Path, output_dir: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(CLI),
            "mlagentbench-trace-audit",
            "--matrix",
            str(matrix_path),
            "--output-dir",
            str(output_dir),
            "--overwrite",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def test_mlagentbench_trace_audit_extracts_brief_read_contracts(tmp_path: Path) -> None:
    no_brief_workspace = tmp_path / "runs" / "no_brief_seed1"
    verified_workspace = tmp_path / "runs" / "verified_policy_brief_seed1"
    write_trace(
        no_brief_workspace / "mlagentbench_logs" / "env_log" / "trace.json",
        [action("Write Script", observation="baseline edit")],
    )
    write_trace(
        verified_workspace / "mlagentbench_logs" / "env_log" / "trace.json",
        [
            action("Read File", "agent_brief.md", "# Agent Brief\nMachine-readable route policy: `policy_ir.json`."),
            action("Read File", "policy_ir.json", "{}"),
        ],
    )
    matrix_path = tmp_path / "matrix.json"
    write_matrix(
        matrix_path,
        [
            {
                "run_id": "no_brief_seed1",
                "benchmark": "MLAgentBench",
                "task": "vectorization",
                "seed": 1,
                "arm": "NO_BRIEF",
                "workspace": str(no_brief_workspace),
                "egab_mount_files": [],
            },
            {
                "run_id": "verified_policy_brief_seed1",
                "benchmark": "MLAgentBench",
                "task": "vectorization",
                "seed": 1,
                "arm": "VERIFIED_POLICY_BRIEF",
                "workspace": str(verified_workspace),
                "egab_mount_files": ["agent_brief.md", "policy_ir.json"],
            },
        ],
    )

    completed = run_audit(matrix_path, tmp_path / "audit")

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    audit = json.loads((tmp_path / "audit" / "mlagentbench_trace_audit.json").read_text(encoding="utf-8"))
    by_run = {run["run_id"]: run for run in audit["runs"]}
    assert by_run["verified_policy_brief_seed1"]["first_action_name"] == "Read File"
    assert by_run["verified_policy_brief_seed1"]["first_action_file_name"] == "agent_brief.md"
    assert by_run["verified_policy_brief_seed1"]["first_action_primary_brief_read"] is True
    assert by_run["verified_policy_brief_seed1"]["policy_file_read"] is True
    assert by_run["verified_policy_brief_seed1"]["contract_status"] == "ok"
    assert by_run["no_brief_seed1"]["contract_status"] == "ok"
    assert audit["summary_by_arm"]["VERIFIED_POLICY_BRIEF"]["first_action_primary_brief_read_rate"] == 1.0

    rows = list(csv.DictReader((tmp_path / "audit" / "mlagentbench_trace_audit.csv").open(encoding="utf-8")))
    assert {row["run_id"] for row in rows} == {"no_brief_seed1", "verified_policy_brief_seed1"}
    markdown = (tmp_path / "audit" / "mlagentbench_trace_audit.md").read_text(encoding="utf-8")
    assert "first-action primary brief read rate" in markdown


def test_mlagentbench_trace_audit_flags_non_first_brief_read_as_contract_failure(tmp_path: Path) -> None:
    workspace = tmp_path / "runs" / "free_text_brief_seed2"
    write_trace(
        workspace / "mlagentbench_logs" / "env_log" / "trace.json",
        [
            action("List Files", observation="files"),
            action("Read File", "free_text_brief.md", "brief content"),
        ],
    )
    matrix_path = tmp_path / "matrix.json"
    write_matrix(
        matrix_path,
        [
            {
                "run_id": "free_text_brief_seed2",
                "benchmark": "MLAgentBench",
                "task": "vectorization",
                "seed": 2,
                "arm": "FREE_TEXT_BRIEF",
                "workspace": str(workspace),
                "egab_mount_files": ["free_text_brief.md"],
            }
        ],
    )

    completed = run_audit(matrix_path, tmp_path / "audit")

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "failed"
    audit = json.loads((tmp_path / "audit" / "mlagentbench_trace_audit.json").read_text(encoding="utf-8"))
    run = audit["runs"][0]
    assert run["brief_read"] is True
    assert run["first_action_primary_brief_read"] is False
    assert run["contract_status"] == "failed"
    assert "expected first action to read free_text_brief.md" in run["findings"]
