#!/usr/bin/env python3
"""Run the frozen 18-cell task-prior smoke campaign without retries."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import traceback
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from scripts.generate_prior_arm_artifacts import artifact_bundle_sha256
from scripts.run_task_prior_agent_round import TaskPriorAgentRound, run_agent_round
from scripts.task_prior_experiment import _canonical_sha256, verify_agent_snapshot
from scripts.task_prior_remote_controller import RemoteRoundPlan, run_remote_round
from scripts.task_prior_smoke_orchestrator import (
    freeze_round_outputs,
    prepare_cell_workspace,
    prepare_round,
)


PACKAGE_DIR_BY_TASK = {
    "opt-for-pinns-optimizer-selection": "opt_for_pinns",
    "miro-multishape-clustering": "miro",
    "walt-tool-routing": "walt",
}
TASK_ORDER = tuple(PACKAGE_DIR_BY_TASK)
FRAMEWORK_ORDER = ("deepscientist", "autoresearch")
ARMS = {"NO_PRIOR", "EVIDENCE_ONLY", "SOFT_PRIOR"}


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _cell_directory_name(row: dict[str, Any]) -> str:
    job_id = str(row["job_id"])
    return f"cell-{hashlib.sha256(job_id.encode('utf-8')).hexdigest()[:16]}"


@dataclass(frozen=True)
class CampaignResources:
    run_root: Path
    campaign_root: Path
    remote_experiment_root: str
    codex_binary: Path
    execution_codex_home: Path
    python: Path
    deepscientist_src: Path
    deepscientist_home_root: Path
    deepscientist_home_template: Path
    autoresearch_root: Path
    remote_job_prefix: str = ""
    agent_timeout_seconds: int = 420
    remote_timeout_seconds: int = 120


def _validate_smoke_matrix(matrix: dict[str, Any]) -> list[dict[str, Any]]:
    jobs = matrix.get("jobs")
    if (
        matrix.get("contract_version") != "egab.task_prior_run_matrix.v1"
        or matrix.get("phase") != "smoke"
        or matrix.get("cell_count") != 18
        or matrix.get("agent_round_count") != 36
        or not isinstance(jobs, list)
        or len(jobs) != 18
        or not all(isinstance(row, dict) for row in jobs)
    ):
        raise ValueError("the frozen 18-cell smoke matrix is invalid")
    if any(row.get("rounds") != 2 for row in jobs):
        raise ValueError("every smoke cell must have exactly two rounds")
    job_ids = [row.get("job_id") for row in jobs]
    if not all(isinstance(item, str) and item for item in job_ids) or len(set(job_ids)) != 18:
        raise ValueError("smoke job IDs must be unique")
    cursor = 0
    for task_id in TASK_ORDER:
        for framework in FRAMEWORK_ORDER:
            block = jobs[cursor : cursor + 3]
            cursor += 3
            if any(
                row.get("task_id") != task_id
                or row.get("framework") != framework
                or row.get("phase") != "smoke"
                or row.get("seed") != 101
                or row.get("automatic_retry") is not False
                for row in block
            ):
                raise ValueError("smoke matrix order or matched block contract is invalid")
            if {row.get("arm") for row in block} != ARMS:
                raise ValueError("smoke block does not contain the three canonical arms")
            if [row.get("order_index") for row in block] != [0, 1, 2]:
                raise ValueError("smoke arm order indices are invalid")
            for row in block:
                expected_id = (
                    f"smoke__{task_id}__{framework}__seed101__"
                    f"{str(row['arm']).lower()}"
                )
                if row["job_id"] != expected_id:
                    raise ValueError("smoke job ID does not match its row contract")
    return jobs


def _verify_campaign_inputs(
    jobs: list[dict[str, Any]], resources: CampaignResources
) -> dict[str, Any]:
    verified: dict[str, Any] = {}
    for task_id in TASK_ORDER:
        spec_path = resources.run_root / "design" / "snapshot_specs" / f"{task_id.split('-')[0]}.json"
        manifest_name = PACKAGE_DIR_BY_TASK[task_id]
        if task_id == "opt-for-pinns-optimizer-selection":
            spec_path = resources.run_root / "design" / "snapshot_specs" / "opt-for-pinns.json"
        elif task_id == "miro-multishape-clustering":
            spec_path = resources.run_root / "design" / "snapshot_specs" / "miro.json"
        else:
            spec_path = resources.run_root / "design" / "snapshot_specs" / "walt.json"
        manifest_path = resources.run_root / "design" / "snapshot_manifests" / f"{manifest_name}.json"
        if task_id == "opt-for-pinns-optimizer-selection":
            manifest_path = resources.run_root / "design" / "snapshot_manifests" / "opt-for-pinns.json"
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        snapshot_report = verify_agent_snapshot(
            spec,
            resources.run_root / "local_snapshots" / task_id / "agent_seed",
            manifest,
        )
        expected_manifest_hashes = {
            row["snapshot_manifest_sha256"] for row in jobs if row["task_id"] == task_id
        }
        if expected_manifest_hashes != {_canonical_sha256(manifest)}:
            raise ValueError(f"snapshot manifest hash mismatch for {task_id}")
        package_reports: dict[str, str] = {}
        for arm in ("EVIDENCE_ONLY", "SOFT_PRIOR"):
            root = (
                resources.run_root
                / "packages"
                / PACKAGE_DIR_BY_TASK[task_id]
                / "arm_artifacts"
                / arm
            )
            package_manifest = json.loads(
                (root / "mount_manifest.json").read_text(encoding="utf-8")
            )
            actual = artifact_bundle_sha256(root, package_manifest["mount_files"])
            row_hashes = {
                row["artifact_bundle_sha256"]
                for row in jobs
                if row["task_id"] == task_id and row["arm"] == arm
            }
            if actual != package_manifest.get("artifact_bundle_sha256") or row_hashes != {actual}:
                raise ValueError(f"arm artifact bundle hash mismatch for {task_id} {arm}")
            package_reports[arm] = actual
        verified[task_id] = {"snapshot": snapshot_report, "packages": package_reports}
    return verified


def _agent_job(
    row: dict[str, Any], workspace: Path, resources: CampaignResources, round_index: int
) -> TaskPriorAgentRound:
    short_id = hashlib.sha256(str(row["job_id"]).encode("utf-8")).hexdigest()[:16]
    return TaskPriorAgentRound(
        framework=str(row["framework"]),
        workspace=workspace,
        task_id=str(row["task_id"]),
        arm=str(row["arm"]),
        round_index=round_index,
        codex_binary=resources.codex_binary,
        execution_codex_home=resources.execution_codex_home,
        model=str(row["model"]),
        reasoning_effort=str(row["reasoning_effort"]),
        timeout_seconds=resources.agent_timeout_seconds,
        python=resources.python,
        deepscientist_src=resources.deepscientist_src,
        deepscientist_home=resources.deepscientist_home_root / short_id,
        deepscientist_home_template=resources.deepscientist_home_template,
        quest_id=f"egab-smoke-{short_id}",
        autoresearch_root=resources.autoresearch_root,
    )


def run_smoke_cell(
    row: dict[str, Any],
    resources: CampaignResources,
    *,
    agent_runner: Callable[..., dict[str, Any]] = run_agent_round,
    remote_runner: Callable[..., dict[str, Any]] = run_remote_round,
) -> dict[str, Any]:
    cell_directory = _cell_directory_name(row)
    cell_root = resources.campaign_root / cell_directory
    task_id = str(row["task_id"])
    seed = resources.run_root / "local_snapshots" / task_id / "agent_seed"
    arm = str(row["arm"])
    arm_root = None
    if arm != "NO_PRIOR":
        arm_root = (
            resources.run_root
            / "packages"
            / PACKAGE_DIR_BY_TASK[task_id]
            / "arm_artifacts"
            / arm
        )
    workspace = prepare_cell_workspace(row, seed, arm_root, cell_root)
    round_reports: list[dict[str, Any]] = []
    previous_metrics: Path | None = None
    rounds = int(row["rounds"])
    for round_index in range(1, rounds + 1):
        if round_index > 1:
            prepare_round(
                workspace,
                row,
                round_index,
                previous_metrics=previous_metrics,
            )
        agent_report = agent_runner(_agent_job(row, workspace, resources, round_index))
        if agent_report.get("status") != "ok":
            report = {
                "status": "failed",
                "job_id": row["job_id"],
                "cell_directory": cell_directory,
                "failure_stage": "agent",
                "round": round_index,
                "agent": agent_report,
                "rounds": round_reports,
            }
            _write_json(cell_root / "cell_status.json", report)
            return report

        local_results = cell_root / "evaluations" / f"round_{round_index:03d}"
        remote_job_id = str(row["job_id"])
        if resources.remote_job_prefix:
            remote_job_id = f"{resources.remote_job_prefix}__{remote_job_id}"
        remote_plan = RemoteRoundPlan(
            experiment_root=resources.remote_experiment_root,
            task_id=task_id,
            job_id=remote_job_id,
            phase=str(row["phase"]),
            round_index=round_index,
            local_workspace=workspace,
            local_results=local_results,
            allowed_edit_surface=tuple(str(item) for item in row["allowed_edit_surface"]),
        )
        remote_report = remote_runner(
            remote_plan,
            timeout=resources.remote_timeout_seconds,
            reuse_workspace=round_index > 1,
        )
        if remote_report.get("status") != "ok":
            report = {
                "status": "failed",
                "job_id": row["job_id"],
                "cell_directory": cell_directory,
                "failure_stage": "evaluation",
                "round": round_index,
                "agent": agent_report,
                "remote": remote_report,
                "rounds": round_reports,
            }
            _write_json(cell_root / "cell_status.json", report)
            return report

        frozen = freeze_round_outputs(
            workspace,
            cell_root,
            round_index,
            [str(item) for item in row["allowed_edit_surface"]],
        )
        shutil.copytree(local_results, frozen / "evaluation")
        round_report = {
            "round": round_index,
            "agent_status": "ok",
            "remote_status": "ok",
            "metrics": remote_report["metrics"],
            "frozen": str(frozen),
        }
        round_reports.append(round_report)
        _write_json(cell_root / "cell_status.json", {"status": "running", "rounds": round_reports})
        previous_metrics = local_results / "metrics.json"

    report = {
        "status": "complete",
        "job_id": row["job_id"],
        "cell_directory": cell_directory,
        "automatic_retry": False,
        "rounds": round_reports,
    }
    _write_json(cell_root / "cell_status.json", report)
    return report


def run_campaign(matrix_path: Path, resources: CampaignResources) -> dict[str, Any]:
    matrix_path = matrix_path.expanduser().resolve()
    matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
    jobs = _validate_smoke_matrix(matrix)
    input_verification = _verify_campaign_inputs(jobs, resources)
    if resources.campaign_root.exists():
        raise FileExistsError(f"campaign root already exists: {resources.campaign_root}")
    resources.campaign_root.mkdir(parents=True)
    frozen_matrix = resources.campaign_root / "smoke_matrix.json"
    shutil.copy2(matrix_path, frozen_matrix)
    manifest = {
        "contract_version": "egab.task_prior_smoke_campaign.v1",
        "status": "running",
        "matrix_sha256": _sha256(frozen_matrix),
        "cell_count": 18,
        "agent_round_count": 36,
        "automatic_retry": False,
        "remote_experiment_root": resources.remote_experiment_root,
        "remote_job_prefix": resources.remote_job_prefix,
        "agent_timeout_seconds": resources.agent_timeout_seconds,
        "remote_timeout_seconds": resources.remote_timeout_seconds,
        "input_verification": input_verification,
    }
    _write_json(resources.campaign_root / "campaign_manifest.json", manifest)
    reports: list[dict[str, Any]] = []
    events = resources.campaign_root / "campaign_events.jsonl"
    for row in jobs:
        try:
            result = run_smoke_cell(row, resources)
        except Exception as exc:
            result = {
                "status": "failed",
                "job_id": row.get("job_id"),
                "cell_directory": _cell_directory_name(row),
                "failure_stage": "controller_exception",
                "error_type": type(exc).__name__,
                "error": str(exc),
                "traceback": traceback.format_exc(),
            }
        reports.append(result)
        with events.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(result, sort_keys=True) + "\n")
    completed = sum(report.get("status") == "complete" for report in reports)
    summary = {
        **manifest,
        "status": "complete" if completed == 18 else "partial",
        "completed_cells": completed,
        "failed_cells": 18 - completed,
        "reports": reports,
    }
    _write_json(resources.campaign_root / "campaign_summary.json", summary)
    return summary


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--campaign-root", type=Path, required=True)
    parser.add_argument("--matrix", type=Path, required=True)
    parser.add_argument("--remote-experiment-root", required=True)
    parser.add_argument("--codex", type=Path, required=True)
    parser.add_argument("--execution-codex-home", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--deepscientist-src", type=Path, required=True)
    parser.add_argument("--deepscientist-home-root", type=Path, required=True)
    parser.add_argument("--deepscientist-home-template", type=Path, required=True)
    parser.add_argument("--autoresearch-root", type=Path, required=True)
    parser.add_argument("--agent-timeout", type=int, default=420)
    parser.add_argument("--remote-timeout", type=int, default=120)
    parser.add_argument("--remote-job-prefix", default="")
    args = parser.parse_args(argv)
    resources = CampaignResources(
        run_root=args.run_root.resolve(),
        campaign_root=args.campaign_root.resolve(),
        remote_experiment_root=args.remote_experiment_root,
        codex_binary=args.codex.resolve(),
        execution_codex_home=args.execution_codex_home.resolve(),
        python=args.python.resolve(),
        deepscientist_src=args.deepscientist_src.resolve(),
        deepscientist_home_root=args.deepscientist_home_root.resolve(),
        deepscientist_home_template=args.deepscientist_home_template.resolve(),
        autoresearch_root=args.autoresearch_root.resolve(),
        remote_job_prefix=args.remote_job_prefix,
        agent_timeout_seconds=args.agent_timeout,
        remote_timeout_seconds=args.remote_timeout,
    )
    summary = run_campaign(args.matrix, resources)
    print(
        json.dumps(
            {
                "status": summary["status"],
                "completed_cells": summary["completed_cells"],
                "failed_cells": summary["failed_cells"],
            },
            sort_keys=True,
        )
    )
    return 0 if summary["status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
