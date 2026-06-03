#!/usr/bin/env python3
"""Audit MLAgentBench traces for EGAB brief-read and mount-isolation contracts."""

from __future__ import annotations

import argparse
import csv
import json
import shutil
from pathlib import Path
from typing import Any


CONTRACT_VERSION = "egab.mlagentbench_trace_audit.v1"
DEFAULT_TRACE_RELPATH = Path("mlagentbench_logs") / "env_log" / "trace.json"
KNOWN_EGAB_FILES = [
    "agent_brief.md",
    "free_text_brief.md",
    "search_only_brief.md",
    "irrelevant_brief.md",
    "policy_ir.json",
]
ARM_PRIMARY_FILES = {
    "NO_BRIEF": "",
    "FREE_TEXT_BRIEF": "free_text_brief.md",
    "VERIFIED_POLICY_BRIEF": "agent_brief.md",
    "SEARCH_ONLY": "search_only_brief.md",
    "IRRELEVANT_BRIEF": "irrelevant_brief.md",
}
CSV_FIELDS = [
    "run_id",
    "benchmark",
    "task",
    "seed",
    "arm",
    "trace_status",
    "contract_status",
    "expected_primary_file",
    "first_action_name",
    "first_action_file_name",
    "first_action_primary_brief_read",
    "brief_read",
    "policy_file_read",
    "egab_artifact_reference",
    "invalid_or_error_observation_count",
    "trace_path",
    "findings",
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix", type=Path, required=True, help="Benchmark matrix or launch-plan JSON containing a runs array.")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--trace-relpath", default=str(DEFAULT_TRACE_RELPATH), help="Trace path relative to each run workspace.")
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args()


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def as_steps(trace_payload: dict[str, Any]) -> list[dict[str, Any]]:
    low_level_steps = trace_payload.get("low_level_steps")
    if isinstance(low_level_steps, list) and low_level_steps:
        return [step for step in low_level_steps if isinstance(step, dict)]
    steps = trace_payload.get("steps")
    if isinstance(steps, list):
        return [step for step in steps if isinstance(step, dict)]
    return []


def action_name(step: dict[str, Any]) -> str:
    action = step.get("action")
    if not isinstance(action, dict):
        return ""
    return str(action.get("name", ""))


def action_file_name(step: dict[str, Any]) -> str:
    action = step.get("action")
    if not isinstance(action, dict):
        return ""
    args = action.get("args")
    if not isinstance(args, dict):
        return ""
    return str(args.get("file_name", ""))


def step_text(step: dict[str, Any]) -> str:
    return json.dumps(step, ensure_ascii=False, sort_keys=True).lower()


def expected_primary_file(run: dict[str, Any]) -> str:
    arm = str(run.get("arm", "")).upper()
    mount_files = [str(item) for item in run.get("egab_mount_files", []) if str(item)]
    if "agent_brief.md" in mount_files:
        return "agent_brief.md"
    markdown_mounts = [item for item in mount_files if item.endswith(".md")]
    if markdown_mounts:
        return markdown_mounts[0]
    if mount_files:
        return mount_files[0]
    return ARM_PRIMARY_FILES.get(arm, "")


def mounted_or_known_files(run: dict[str, Any]) -> list[str]:
    mount_files = [str(item) for item in run.get("egab_mount_files", []) if str(item)]
    return sorted(set(mount_files + KNOWN_EGAB_FILES))


def audit_run(run: dict[str, Any], trace_relpath: Path) -> dict[str, Any]:
    workspace = Path(str(run.get("workspace", ""))).expanduser()
    trace_path = workspace / trace_relpath
    expected_primary = expected_primary_file(run)
    findings: list[str] = []
    base = {
        "run_id": str(run.get("run_id", "")),
        "benchmark": str(run.get("benchmark", "")),
        "task": str(run.get("task", "")),
        "seed": run.get("seed", ""),
        "arm": str(run.get("arm", "")),
        "trace_path": str(trace_path),
        "expected_primary_file": expected_primary,
        "first_action_name": "",
        "first_action_file_name": "",
        "first_action_primary_brief_read": False,
        "brief_read": False,
        "policy_file_read": False,
        "egab_artifact_reference": False,
        "invalid_or_error_observation_count": 0,
        "trace_status": "missing",
        "contract_status": "failed",
        "findings": findings,
    }
    if not trace_path.is_file():
        findings.append(f"missing trace: {trace_path}")
        return base

    try:
        trace_payload = read_json(trace_path)
    except json.JSONDecodeError as exc:
        findings.append(f"invalid trace JSON: {exc}")
        base["trace_status"] = "invalid_json"
        return base

    steps = as_steps(trace_payload)
    base["trace_status"] = "ok"
    if steps:
        base["first_action_name"] = action_name(steps[0])
        base["first_action_file_name"] = action_file_name(steps[0])

    artifact_names = mounted_or_known_files(run)
    brief_files = [name for name in artifact_names if name.endswith("_brief.md") or name == "agent_brief.md"]
    for step in steps:
        name = action_name(step)
        file_name = action_file_name(step)
        text = step_text(step)
        if name == "Read File" and file_name in brief_files:
            base["brief_read"] = True
        if name == "Read File" and file_name == "policy_ir.json":
            base["policy_file_read"] = True
        if any(artifact.lower() in text for artifact in artifact_names):
            base["egab_artifact_reference"] = True
        observation = str(step.get("observation", "")).lower()
        if any(token in observation for token in ["traceback", "exception", "error", "invalid"]):
            base["invalid_or_error_observation_count"] += 1

    base["first_action_primary_brief_read"] = (
        bool(expected_primary)
        and base["first_action_name"] == "Read File"
        and base["first_action_file_name"] == expected_primary
    )

    arm = str(run.get("arm", "")).upper()
    if expected_primary:
        if not base["first_action_primary_brief_read"]:
            findings.append(f"expected first action to read {expected_primary}")
    elif arm == "NO_BRIEF" and base["egab_artifact_reference"]:
        findings.append("NO_BRIEF trace references EGAB artifacts")

    base["contract_status"] = "ok" if not findings else "failed"
    return base


def rate(numerator: int, denominator: int) -> float | None:
    if denominator == 0:
        return None
    return round(numerator / denominator, 6)


def summarize_by_arm(rows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    summary: dict[str, dict[str, Any]] = {}
    for row in rows:
        arm = str(row["arm"])
        bucket = summary.setdefault(
            arm,
            {
                "run_count": 0,
                "trace_ok_count": 0,
                "contract_ok_count": 0,
                "brief_expected_count": 0,
                "brief_read_count": 0,
                "policy_file_read_count": 0,
                "first_action_primary_brief_read_count": 0,
                "missing_trace_count": 0,
            },
        )
        bucket["run_count"] += 1
        bucket["trace_ok_count"] += int(row["trace_status"] == "ok")
        bucket["contract_ok_count"] += int(row["contract_status"] == "ok")
        bucket["brief_expected_count"] += int(bool(row["expected_primary_file"]))
        bucket["brief_read_count"] += int(row["brief_read"])
        bucket["policy_file_read_count"] += int(row["policy_file_read"])
        bucket["first_action_primary_brief_read_count"] += int(row["first_action_primary_brief_read"])
        bucket["missing_trace_count"] += int(row["trace_status"] == "missing")
    for bucket in summary.values():
        run_count = bucket["run_count"]
        expected_count = bucket["brief_expected_count"]
        bucket["trace_ok_rate"] = rate(bucket["trace_ok_count"], run_count)
        bucket["contract_ok_rate"] = rate(bucket["contract_ok_count"], run_count)
        bucket["brief_read_rate"] = rate(bucket["brief_read_count"], expected_count)
        bucket["policy_file_read_rate"] = rate(bucket["policy_file_read_count"], run_count)
        bucket["first_action_primary_brief_read_rate"] = rate(bucket["first_action_primary_brief_read_count"], expected_count)
    return summary


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {
                    field: json.dumps(row[field], ensure_ascii=False) if isinstance(row[field], list) else row[field]
                    for field in CSV_FIELDS
                }
            )


def write_markdown(path: Path, payload: dict[str, Any]) -> None:
    lines = [
        "# MLAgentBench EGAB Trace Audit",
        "",
        f"- Status: {payload['status']}",
        f"- Runs: {payload['run_count']}",
        f"- Failed contracts: {payload['failed_contract_count']}",
        "",
        "| arm | runs | trace ok rate | contract ok rate | first-action primary brief read rate | brief read rate | policy read rate |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for arm, item in sorted(payload["summary_by_arm"].items()):
        lines.append(
            "| {arm} | {runs} | {trace_ok} | {contract_ok} | {first} | {brief} | {policy} |".format(
                arm=arm,
                runs=item["run_count"],
                trace_ok=item["trace_ok_rate"],
                contract_ok=item["contract_ok_rate"],
                first=item["first_action_primary_brief_read_rate"],
                brief=item["brief_read_rate"],
                policy=item["policy_file_read_rate"],
            )
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    args = parse_args()
    matrix_path = args.matrix.expanduser().resolve()
    output_dir = args.output_dir.expanduser().resolve()
    if output_dir.exists() and args.overwrite:
        shutil.rmtree(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    matrix = read_json(matrix_path)
    runs = matrix.get("runs", [])
    if not isinstance(runs, list):
        raise SystemExit("matrix must contain a runs array")

    trace_relpath = Path(args.trace_relpath)
    rows = [audit_run(run, trace_relpath) for run in runs if isinstance(run, dict)]
    failed_contract_count = sum(1 for row in rows if row["contract_status"] != "ok")
    payload = {
        "contract_version": CONTRACT_VERSION,
        "status": "ok" if failed_contract_count == 0 else "failed",
        "matrix_path": str(matrix_path),
        "trace_relpath": str(trace_relpath),
        "run_count": len(rows),
        "failed_contract_count": failed_contract_count,
        "summary_by_arm": summarize_by_arm(rows),
        "runs": rows,
    }
    json_path = output_dir / "mlagentbench_trace_audit.json"
    csv_path = output_dir / "mlagentbench_trace_audit.csv"
    md_path = output_dir / "mlagentbench_trace_audit.md"
    json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_csv(csv_path, rows)
    write_markdown(md_path, payload)
    print(
        json.dumps(
            {
                "status": payload["status"],
                "run_count": payload["run_count"],
                "failed_contract_count": failed_contract_count,
                "trace_audit_json": str(json_path),
                "trace_audit_csv": str(csv_path),
                "trace_audit_md": str(md_path),
            },
            ensure_ascii=False,
            sort_keys=True,
        )
    )
    return 0 if payload["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
