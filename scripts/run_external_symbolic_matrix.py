#!/usr/bin/env python3
"""Plan and execute the external symbolic matrix without automatic retries."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
from dataclasses import asdict, dataclass, replace
from pathlib import Path, PurePosixPath
from typing import Any, Callable

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_symbolic_public_feedback import build_public_feedback
from scripts.external_symbolic_executor import execute_strategy
from scripts.external_symbolic_scorer import score_submission
from scripts.symbolic_strategy_contract import fallback_strategy, validate_strategy


PLANNED = "planned"
RUNNING = "running"
COMPLETE = "complete"
TIMEOUT_BEFORE_SUBMISSION = "timeout_before_submission"
INVALID_STRATEGY_FALLBACK_SCORED = "invalid_strategy_fallback_scored"
MISSING_METRICS = "missing_metrics"
MODEL_CONTRACT_VIOLATION = "model_contract_violation"
HIDDEN_ACCESS_VIOLATION = "hidden_access_violation"
INFRASTRUCTURE_FAILURE = "infrastructure_failure"

TERMINAL_STATUSES = {
    COMPLETE,
    TIMEOUT_BEFORE_SUBMISSION,
    INVALID_STRATEGY_FALLBACK_SCORED,
    MISSING_METRICS,
    MODEL_CONTRACT_VIOLATION,
    HIDDEN_ACCESS_VIOLATION,
    INFRASTRUCTURE_FAILURE,
}
MODE_CONTRACTS = {
    "smoke": {
        "frameworks": ["deepscientist", "autoresearch"],
        "arms": ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"],
        "repetitions": 2,
        "rounds": 1,
    },
    "pilot": {
        "frameworks": ["deepscientist", "autoresearch"],
        "arms": ["NO_BRIEF", "VERIFIED_POLICY_BRIEF"],
        "repetitions": 1,
        "rounds": 2,
    },
    "paper": {
        "frameworks": ["deepscientist", "autoresearch"],
        "arms": ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"],
        "repetitions": 3,
        "rounds": 4,
    },
}


@dataclass(frozen=True)
class SymbolicJob:
    mode: str
    framework: str
    arm: str
    repetition: int
    round_index: int
    sequence_index: int

    @property
    def job_id(self) -> str:
        return (
            f"{self.framework}__{self.arm.lower()}__rep{self.repetition:03d}__"
            f"r{self.round_index:03d}"
        )

    def with_round(self, round_index: int) -> "SymbolicJob":
        return replace(self, round_index=round_index)


def planned_jobs(mode: str) -> list[SymbolicJob]:
    if mode not in MODE_CONTRACTS:
        raise ValueError(f"unknown matrix mode: {mode}")
    contract = MODE_CONTRACTS[mode]
    jobs: list[SymbolicJob] = []
    for repetition in range(contract["repetitions"]):
        for framework_index, framework in enumerate(contract["frameworks"]):
            arms = list(contract["arms"])
            offset = (repetition + framework_index) % len(arms)
            rotated_arms = [*arms[offset:], *arms[:offset]]
            for round_index in range(1, contract["rounds"] + 1):
                for arm in rotated_arms:
                    jobs.append(
                        SymbolicJob(
                            mode=mode,
                            framework=framework,
                            arm=arm,
                            repetition=repetition,
                            round_index=round_index,
                            sequence_index=len(jobs),
                        )
                    )
    return jobs


def should_launch_next(status: str, retry_count: int) -> bool:
    return status == PLANNED and retry_count == 0


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def _initial_state(jobs: list[SymbolicJob]) -> dict[str, Any]:
    mode = jobs[0].mode if jobs else "unknown"
    return {
        "contract_version": "egab.external_symbolic_matrix_state.v1",
        "mode": mode,
        "status": "planned",
        "jobs": [
            {
                **asdict(job),
                "job_id": job.job_id,
                "status": PLANNED,
                "retry_count": 0,
            }
            for job in jobs
        ],
    }


def _load_or_initialize_state(jobs: list[SymbolicJob], state_path: Path) -> dict[str, Any]:
    expected_ids = [job.job_id for job in jobs]
    if state_path.is_file():
        state = json.loads(state_path.read_text(encoding="utf-8"))
        if [row.get("job_id") for row in state.get("jobs", [])] != expected_ids:
            raise ValueError("existing campaign state does not match planned jobs")
        return state
    state = _initial_state(jobs)
    _atomic_write_json(state_path, state)
    return state


def run_sequential(
    jobs: list[SymbolicJob],
    state_path: Path,
    execute: Callable[[SymbolicJob], dict[str, Any]],
) -> dict[str, Any]:
    state = _load_or_initialize_state(jobs, state_path)
    rows_by_id = {row["job_id"]: row for row in state["jobs"]}
    for job in jobs:
        row = rows_by_id[job.job_id]
        if not should_launch_next(str(row["status"]), int(row.get("retry_count", 0))):
            continue
        row["status"] = RUNNING
        state["status"] = RUNNING
        _atomic_write_json(state_path, state)
        try:
            result = execute(job)
        except Exception as error:
            result = {"status": INFRASTRUCTURE_FAILURE, "error_type": type(error).__name__}
        terminal_status = str(result.get("status") or INFRASTRUCTURE_FAILURE)
        if terminal_status not in TERMINAL_STATUSES:
            terminal_status = INFRASTRUCTURE_FAILURE
        protected = {"job_id", "mode", "framework", "arm", "repetition", "round_index", "sequence_index"}
        row.update({key: value for key, value in result.items() if key not in protected})
        row["status"] = terminal_status
        row["retry_count"] = 0
        _atomic_write_json(state_path, state)
    state["status"] = "complete" if all(row["status"] in TERMINAL_STATUSES for row in state["jobs"]) else RUNNING
    _atomic_write_json(state_path, state)
    return state


def _job_artifacts(job: SymbolicJob, local_run_root: Path) -> dict[str, str]:
    root = local_run_root / job.job_id
    return {
        "workspace": str(root / "workspace"),
        "run_contract": str(root / "workspace" / "run_contract.json"),
        "strategy": str(root / "workspace" / "strategy.json"),
        "submission": str(root / "frozen" / "submission.json"),
        "public_feedback": str(root / "workspace" / "public_feedback.json"),
        "metrics": str(root / "private_results" / "metrics.json"),
        "status": str(root / "job_status.json"),
    }


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _copy_public_suite(job: SymbolicJob, task_root: Path, workspace: Path) -> None:
    suite = "paper" if job.mode == "paper" else "pilot"
    source = task_root / "suites" / suite / "public"
    target = workspace / "public"
    if not (source / "manifest.json").is_file():
        raise FileNotFoundError(f"missing public suite: {source}")
    shutil.copytree(source, target)
    if job.mode != "smoke":
        return
    manifest_path = target / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    retained = manifest["problems"][:1]
    retained_ids = {str(row["formula_id"]) for row in retained}
    for problem_dir in (target / "problems").iterdir():
        if problem_dir.name not in retained_ids:
            shutil.rmtree(problem_dir)
    manifest["problems"] = retained
    manifest["problem_count"] = 1
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _copy_arm_mount(job: SymbolicJob, task_root: Path, workspace: Path) -> dict[str, Any]:
    arm_root = task_root / "arm_artifacts" / job.arm
    if job.arm == "NO_BRIEF":
        declaration = arm_root / "empty_artifact_declaration.json"
        if not declaration.is_file():
            raise FileNotFoundError("NO_BRIEF empty artifact declaration is missing")
        return {"mount_dir": "", "mount_files": [], "mount_sha256": {}}
    manifest_path = arm_root / "mount_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    mount_files = manifest.get("mount_files")
    if not isinstance(mount_files, list) or not all(isinstance(name, str) for name in mount_files):
        raise ValueError(f"invalid mount manifest for {job.arm}")
    target = workspace / "egab_mount"
    target.mkdir()
    hashes: dict[str, str] = {}
    for name in mount_files:
        source = arm_root / name
        if not source.is_file():
            raise FileNotFoundError(f"missing arm artifact: {source}")
        shutil.copy2(source, target / name)
        hashes[name] = _sha256_file(target / name)
    shutil.copy2(manifest_path, target / "mount_manifest.json")
    return {
        "mount_dir": "egab_mount",
        "mount_files": mount_files,
        "mount_sha256": hashes,
        "mount_manifest": "egab_mount/mount_manifest.json",
    }


def prepare_job_workspace(
    job: SymbolicJob, task_root: Path, local_run_root: Path
) -> Path:
    task_root = task_root.expanduser().resolve()
    local_run_root = local_run_root.expanduser().resolve()
    job_root = local_run_root / job.job_id
    workspace = job_root / "workspace"
    if workspace.exists():
        raise FileExistsError(f"job workspace already exists: {workspace}")
    workspace.mkdir(parents=True)
    _copy_public_suite(job, task_root, workspace)
    for name in ["program.md", "task_context.json"]:
        shutil.copy2(task_root / name, workspace / name)
    starter_name = "starter_strategy_paper.json" if job.mode == "paper" else "starter_strategy.json"
    shutil.copy2(task_root / starter_name, workspace / "starter_strategy.json")
    mount = _copy_arm_mount(job, task_root, workspace)

    previous_files: dict[str, str] = {}
    if job.round_index > 1:
        previous_workspace = local_run_root / job.with_round(job.round_index - 1).job_id / "workspace"
        previous_feedback = previous_workspace / "public_feedback.json"
        previous_ledger = previous_workspace / "round_ledger.md"
        if not previous_feedback.is_file() or not previous_ledger.is_file():
            raise FileNotFoundError("previous same-arm public feedback or ledger is missing")
        shutil.copy2(previous_feedback, workspace / "previous_public_feedback.json")
        shutil.copy2(previous_ledger, workspace / "previous_round_ledger.md")
        previous_files = {
            "public_feedback": "previous_public_feedback.json",
            "round_ledger": "previous_round_ledger.md",
        }

    run_contract = {
        "contract_version": "egab.external_symbolic_run_contract.v1",
        "job_id": job.job_id,
        "mode": job.mode,
        "framework": job.framework,
        "arm": job.arm,
        "repetition": job.repetition,
        "round": job.round_index,
        "public_manifest": "public/manifest.json",
        "program": "program.md",
        "starter_strategy": "starter_strategy.json",
        "arm_mount": mount,
        "previous_round_public_files": previous_files,
        "allowed_outputs": ["strategy.json", "round_ledger.md"],
        "execution_model": "gpt-5.4",
    }
    (workspace / "run_contract.json").write_text(
        json.dumps(run_contract, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return workspace


def _answer_key_for_job(job: SymbolicJob, task_root: Path, workspace: Path) -> Path:
    suite = "paper" if job.mode == "paper" else "pilot"
    private_root = task_root / "suites" / suite / "private"
    source_key = private_root / "answer_key.json"
    if job.mode != "smoke":
        return source_key

    public_manifest = json.loads(
        (workspace / "public" / "manifest.json").read_text(encoding="utf-8")
    )
    retained_ids = {str(row["formula_id"]) for row in public_manifest["problems"]}
    source_payload = json.loads(source_key.read_text(encoding="utf-8"))
    retained_rows = [
        row for row in source_payload["problems"] if str(row.get("formula_id")) in retained_ids
    ]
    if {str(row["formula_id"]) for row in retained_rows} != retained_ids:
        raise ValueError("smoke public manifest and private answer key do not match")

    target_root = workspace.parent / "private_input"
    for formula_id in sorted(retained_ids):
        shutil.copytree(
            private_root / "problems" / formula_id,
            target_root / "problems" / formula_id,
        )
    target_key = target_root / "answer_key.json"
    _atomic_write_json(
        target_key,
        {
            "contract_version": "egab.symbolic_answer_key.v1",
            "problems": retained_rows,
        },
    )
    return target_key


def execute_counted_job(
    job: SymbolicJob,
    task_root: Path,
    local_run_root: Path,
    framework_runner: Callable[[SymbolicJob, Path], dict[str, Any]],
) -> dict[str, Any]:
    """Run one counted cell while keeping hidden scoring outside the workspace."""
    workspace = prepare_job_workspace(job, task_root, local_run_root)
    job_root = workspace.parent
    framework_result = framework_runner(job, workspace)

    model_violations = framework_result.get("model_violations", [])
    if model_violations:
        result = {"status": MODEL_CONTRACT_VIOLATION}
        _atomic_write_json(job_root / "job_status.json", result)
        return result
    hidden_violations = framework_result.get("hidden_access_violations", [])
    if hidden_violations:
        result = {"status": HIDDEN_ACCESS_VIOLATION}
        _atomic_write_json(job_root / "job_status.json", result)
        return result

    strategy_path = workspace / "strategy.json"
    if not strategy_path.is_file():
        status = (
            TIMEOUT_BEFORE_SUBMISSION
            if framework_result.get("return_code") == 124
            else MISSING_METRICS
        )
        result = {"status": status}
        _atomic_write_json(job_root / "job_status.json", result)
        return result

    manifest = json.loads((workspace / "public" / "manifest.json").read_text(encoding="utf-8"))
    formula_ids = [str(row["formula_id"]) for row in manifest["problems"]]
    strategy_errors: list[str] = []
    try:
        loaded_strategy = json.loads(strategy_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        loaded_strategy = fallback_strategy(formula_ids, job.round_index)
        strategy_errors.append("invalid strategy.json")
    if not isinstance(loaded_strategy, dict):
        loaded_strategy = fallback_strategy(formula_ids, job.round_index)
        strategy_errors.append("strategy must be an object")
    if not strategy_errors:
        strategy_errors.extend(validate_strategy(loaded_strategy, formula_ids))

    submission = execute_strategy(workspace / "public", loaded_strategy)
    feedback = build_public_feedback(workspace / "public", loaded_strategy, submission)
    _atomic_write_json(workspace / "public_feedback.json", feedback)

    frozen_submission = job_root / "frozen" / "submission.json"
    _atomic_write_json(frozen_submission, submission)
    metrics = score_submission(
        workspace / "public",
        _answer_key_for_job(job, task_root, workspace),
        submission,
    )
    metrics_path = job_root / "private_results" / "metrics.json"
    _atomic_write_json(metrics_path, metrics)

    status = INVALID_STRATEGY_FALLBACK_SCORED if strategy_errors else COMPLETE
    result = {
        "status": status,
        "submission_sha256": _sha256_file(frozen_submission),
        "metrics_path": str(metrics_path),
    }
    _atomic_write_json(job_root / "job_status.json", result)
    return result


def write_dry_run(
    jobs: list[SymbolicJob],
    output_path: Path,
    *,
    local_run_root: Path,
    remote_run_root: str,
) -> dict[str, Any]:
    payload = {
        "contract_version": "egab.external_symbolic_dry_run.v1",
        "mode": jobs[0].mode if jobs else "unknown",
        "job_count": len(jobs),
        "jobs": [
            {
                **asdict(job),
                "job_id": job.job_id,
                "expected_artifacts": _job_artifacts(job, local_run_root),
                "remote_workspace": str(PurePosixPath(remote_run_root) / job.job_id),
            }
            for job in jobs
        ],
    }
    _atomic_write_json(output_path, payload)
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=sorted(MODE_CONTRACTS), required=True)
    parser.add_argument("--local-run-root", type=Path, required=True)
    parser.add_argument("--remote-run-root", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--dry-run", action="store_true", required=True)
    args = parser.parse_args(argv)
    payload = write_dry_run(
        planned_jobs(args.mode),
        args.output,
        local_run_root=args.local_run_root,
        remote_run_root=args.remote_run_root,
    )
    print(json.dumps({"status": "ok", "job_count": payload["job_count"], "output": str(args.output)}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
