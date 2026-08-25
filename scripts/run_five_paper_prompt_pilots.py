#!/usr/bin/env python3
"""Run experiments B-E sequentially with matched DeepScientist core arms."""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import math
import os
import shutil
import signal
import subprocess
import sys
from pathlib import Path
from typing import Any

try:
    from scripts.five_paper_prompt_adapter import canonical_json, write_json
except ModuleNotFoundError:
    from five_paper_prompt_adapter import canonical_json, write_json


CONTRACT_VERSION = "egab.five_paper_prompt_pilot_runner.v1"
CORE_ARMS = ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"]
EXPERIMENT_TASKS = [
    ("B", "reflexion_hotpotqa"),
    ("C", "protegi_liar"),
    ("D", "agentoptimizer_tabmwp"),
    ("E", "mipro_iris"),
    ("E", "mipro_hotpotqa"),
]
REQUIRED_ARM_FILES = {
    "NO_BRIEF": [],
    "FREE_TEXT_BRIEF": ["free_text_brief.md"],
    "VERIFIED_POLICY_BRIEF": ["agent_brief.md", "policy_ir.json"],
}


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def normalized_arm_ok(workspace: Path) -> bool:
    audit_path = workspace / "normalized" / "post_run_audit.json"
    outcome_path = workspace / "normalized" / "outcome_result.json"
    if not audit_path.is_file() or not outcome_path.is_file():
        return False
    audit = read_json(audit_path)
    outcome = read_json(outcome_path)
    return isinstance(audit, dict) and audit.get("status") == "ok" and isinstance(outcome, dict) and outcome.get("valid") is True


def recover_complete_arm(args: argparse.Namespace, task_instance: Path, task_id: str, seed: int, arm: str) -> bool:
    """Recover a completed evaluator budget when DeepScientist stalls in control-stage reporting."""
    workspace = task_instance / "runs" / arm
    if normalized_arm_ok(workspace):
        return False
    candidates: list[tuple[float, Path]] = []
    for history in workspace.rglob("evaluation_history.jsonl") if workspace.is_dir() else []:
        if "normalized" in history.parts:
            continue
        try:
            rows = [json.loads(line) for line in history.read_text(encoding="utf-8").splitlines() if line.strip()]
            if len(rows) != 3:
                continue
            contract = read_json(history.parent.parent / "egab_run_contract.json")
            task_context = contract.get("task_context") if isinstance(contract.get("task_context"), dict) else {}
            metric = str(task_context.get("metric") or "roc_auc")
            for row in rows:
                values = [row.get(metric), row.get("score")]
                metrics = row.get("metrics")
                if isinstance(metrics, dict):
                    values.append(metrics.get(metric))
                if not any(value is not None and math.isfinite(float(value)) for value in values):
                    raise ValueError
            candidates.append((history.stat().st_mtime, history.parent.parent))
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            continue
    if not candidates:
        return False
    quest_root = max(candidates, key=lambda item: item[0])[1]
    recover = [
        str(args.recover_script.resolve()),
        "--quest-root", str(quest_root),
        "--workspace", str(workspace),
        "--arm", arm,
        "--seed", str(seed),
        "--run-id", f"five-paper-pilot-v1__{task_id}__deepscientist__{arm.lower()}__seed{seed}__recovered",
        "--model", args.model,
        "--max-evaluations", "3",
    ]
    subprocess.run([str(args.benchmark_python.resolve()), *recover], check=True)
    return normalized_arm_ok(workspace)


def archive_incomplete_task_attempt(task_instance: Path) -> Path | None:
    """Preserve invalid arm workspaces before an explicit task retry."""
    incomplete = [
        arm
        for arm in CORE_ARMS
        if (task_instance / "runs" / arm).is_dir()
        and any((task_instance / "runs" / arm).iterdir())
        and not normalized_arm_ok(task_instance / "runs" / arm)
    ]
    if not incomplete:
        return None

    failures_root = task_instance / "protocol_failures"
    indices = [
        int(path.name.removeprefix("attempt"))
        for path in failures_root.glob("attempt*")
        if path.is_dir() and path.name.removeprefix("attempt").isdigit()
    ]
    attempt_root = failures_root / f"attempt{max(indices, default=0) + 1}"
    (attempt_root / "runs").mkdir(parents=True, exist_ok=False)
    for arm in incomplete:
        shutil.move(str(task_instance / "runs" / arm), str(attempt_root / "runs" / arm))

    execution_path = task_instance / "arm_execution_results.json"
    if execution_path.is_file():
        shutil.move(str(execution_path), str(attempt_root / execution_path.name))
    write_json(
        attempt_root / "retry_manifest.json",
        {
            "archived_incomplete_arms": incomplete,
            "preserved_valid_arms": [
                arm for arm in CORE_ARMS if normalized_arm_ok(task_instance / "runs" / arm)
            ],
            "reason": "explicit retry after failed normalized audit or incomplete prior attempt",
        },
    )
    return attempt_root


def copy_arm_inputs(arm_source: Path, workspace: Path, arm: str) -> None:
    workspace.mkdir(parents=True, exist_ok=False)
    source_root = arm_source / arm
    for name in REQUIRED_ARM_FILES[arm]:
        source = source_root / name
        if not source.is_file():
            raise FileNotFoundError(f"missing frozen arm artifact: {source}")
        shutil.copy2(source, workspace / name)


def launch_arm(args: argparse.Namespace, task_instance: Path, task_id: str, seed: int, arm: str) -> dict[str, Any]:
    workspace = task_instance / "runs" / arm
    if normalized_arm_ok(workspace):
        return {"arm": arm, "status": "ok", "resumed": True}
    if workspace.exists():
        if not any(workspace.iterdir()):
            workspace.rmdir()
        else:
            return {
                "arm": arm,
                "status": "failed",
                "error": "incomplete prior attempt exists; preserve/archive it before retrying",
            }
    copy_arm_inputs(task_instance / "egab_source" / "arm_artifacts", workspace, arm)
    failure_attempts = list(task_instance.glob("protocol_failures/attempt*"))
    attempt_suffix = f"__retry{len(failure_attempts) + 1}" if failure_attempts else ""
    command = [
        # Keep the environment launcher path instead of resolving its symlink
        # to DeepScientist's bare embedded interpreter (which lacks PyYAML).
        str(args.ds_python.expanduser().absolute()),
        str(args.runner_script.resolve()),
        "--task-root",
        str((task_instance / "search_task").resolve()),
        "--workspace",
        str(workspace.resolve()),
        "--arm",
        arm,
        "--seed",
        str(seed),
        "--device",
        "cpu",
        "--budget",
        "one frozen baseline plus two atomic candidate evaluations",
        "--run-id",
        f"five-paper-pilot-v1__{task_id}__deepscientist__{arm.lower()}__seed{seed}{attempt_suffix}",
        "--ds-repo",
        str(args.ds_repo.resolve()),
        "--model",
        args.model,
        "--reasoning-effort",
        args.reasoning_effort,
        "--benchmark-python",
        str(args.benchmark_python.resolve()),
        "--max-evaluations",
        "3",
        "--post-outcome-grace-seconds",
        str(args.post_outcome_grace_seconds),
        "--skill",
        "optimize",
    ]
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    timeout_error = None
    try:
        stdout, stderr = process.communicate(timeout=args.arm_timeout_seconds)
        returncode = process.returncode
    except subprocess.TimeoutExpired:
        try:
            os.killpg(process.pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        # Descendants can retain the pipes after the launcher exits. Reap
        # briefly, then force-kill the whole process group and close pipes.
        try:
            stdout, stderr = process.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            try:
                stdout, stderr = process.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                stdout, stderr = "", "runner process group did not close pipes"
        returncode = -signal.SIGTERM
        timeout_error = f"arm exceeded timeout of {args.arm_timeout_seconds} seconds"
    recovered = False
    if not normalized_arm_ok(workspace):
        recovered = recover_complete_arm(args, task_instance, task_id, seed, arm)
    result = {
        "arm": arm,
        "command": command,
        "returncode": returncode,
        "stdout_tail": stdout[-6000:],
        "stderr_tail": stderr[-6000:],
        "status": "ok" if normalized_arm_ok(workspace) else "failed",
    }
    if recovered:
        result["recovered"] = True
    if timeout_error:
        result["error"] = timeout_error
    write_json(workspace / "pilot_launch_result.json", result)
    return result


def normalized_history(workspace: Path) -> list[dict[str, Any]]:
    path = workspace / "normalized" / "evaluation_history.jsonl"
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            if isinstance(row, dict):
                rows.append(row)
    return rows


def freeze_incumbent(task_instance: Path, arm: str) -> Path:
    workspace = task_instance / "runs" / arm
    outcome = read_json(workspace / "normalized" / "outcome_result.json")
    history = normalized_history(workspace)
    direction = str(outcome.get("metric_direction") or "higher_is_better")
    valid = [row for row in history if isinstance(row.get("candidate"), dict) and isinstance(row.get("score"), (int, float))]
    if not valid:
        raise ValueError(f"no scored candidate available for {arm}")
    best = sorted(valid, key=lambda row: float(row["score"]), reverse=direction != "lower_is_better")[0]
    target = task_instance / "frozen_incumbents" / f"{arm}.json"
    if target.exists():
        existing = read_json(target)
        if existing != best["candidate"]:
            raise FileExistsError(f"frozen incumbent changed for {arm}: {target}")
    else:
        write_json(target, best["candidate"])
    write_json(
        task_instance / "frozen_incumbents" / f"{arm}.manifest.json",
        {
            "contract_version": CONTRACT_VERSION,
            "arm": arm,
            "public_score": best["score"],
            "evaluation_index": best.get("evaluation_index"),
            "candidate_hash": hashlib.sha256(canonical_json(best["candidate"]).encode("utf-8")).hexdigest(),
            "normalized_outcome": str((workspace / "normalized" / "outcome_result.json").resolve()),
        },
    )
    return target


def score_endpoints(args: argparse.Namespace, task_instance: Path, task_id: str) -> dict[str, Any]:
    endpoint_file = task_instance / "sealed_endpoint" / "examples.json"
    endpoint_results: dict[str, dict[str, Any]] = {}
    for arm in CORE_ARMS:
        candidate_file = freeze_incumbent(task_instance, arm)
        output_file = task_instance / "endpoint_results" / f"{arm}.json"
        if output_file.is_file():
            endpoint_results[arm] = read_json(output_file)
            continue
        command = [
            str(args.benchmark_python.resolve()),
            str(args.adapter_script.resolve()),
            "endpoint",
            "--task-root",
            str((task_instance / "search_task").resolve()),
            "--endpoint-file",
            str(endpoint_file.resolve()),
            "--candidate-file",
            str(candidate_file.resolve()),
            "--output-file",
            str(output_file.resolve()),
        ]
        completed = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if completed.returncode != 0 or not output_file.is_file():
            raise RuntimeError(f"endpoint failed for {task_id}/{arm}: {completed.stderr[-2000:]}")
        endpoint_results[arm] = read_json(output_file)
    summary = {
        "contract_version": CONTRACT_VERSION,
        "task_id": task_id,
        "arms": {
            arm: {
                "public_best": read_json(task_instance / "frozen_incumbents" / f"{arm}.manifest.json")["public_score"],
                "endpoint": endpoint_results[arm]["score"],
                "candidate_hash": endpoint_results[arm]["candidate_hash"],
            }
            for arm in CORE_ARMS
        },
        "paired_deltas": {
            "VERIFIED_POLICY_BRIEF_minus_NO_BRIEF": endpoint_results["VERIFIED_POLICY_BRIEF"]["score"]
            - endpoint_results["NO_BRIEF"]["score"],
            "VERIFIED_POLICY_BRIEF_minus_FREE_TEXT_BRIEF": endpoint_results["VERIFIED_POLICY_BRIEF"]["score"]
            - endpoint_results["FREE_TEXT_BRIEF"]["score"],
        },
        "status": "ok",
        "claim_boundary": "Single-seed adapter pilot; not a confirmatory treatment-effect estimate.",
    }
    write_json(task_instance / "matched_endpoint_summary.json", summary)
    endpoint_manifest_path = task_instance / "sealed_endpoint" / "endpoint_manifest.json"
    endpoint_manifest = read_json(endpoint_manifest_path)
    endpoint_manifest["opened"] = True
    endpoint_manifest["opened_after_all_core_arm_audits"] = True
    write_json(endpoint_manifest_path, endpoint_manifest)
    return summary


def run_task(args: argparse.Namespace, experiment: str, task_id: str, seed: int) -> dict[str, Any]:
    task_instance = args.input_root.resolve() / task_id / f"seed{seed}"
    materialization = read_json(task_instance / "materialization_result.json")
    if materialization.get("status") != "ok":
        raise ValueError(f"materialization is not ready: {task_instance}")
    summary_path = task_instance / "matched_endpoint_summary.json"
    if summary_path.is_file():
        summary = read_json(summary_path)
        return {"experiment": experiment, "task_id": task_id, "seed": seed, "status": "ok", "resumed": True, "summary": summary}
    if args.retry_failed:
        archive_incomplete_task_attempt(task_instance)
    if args.parallel_arms:
        with concurrent.futures.ThreadPoolExecutor(max_workers=3) as executor:
            futures = {
                executor.submit(launch_arm, args, task_instance, task_id, seed, arm): arm for arm in CORE_ARMS
            }
            arm_results = [future.result() for future in concurrent.futures.as_completed(futures)]
    else:
        arm_results = [launch_arm(args, task_instance, task_id, seed, arm) for arm in CORE_ARMS]
    write_json(task_instance / "arm_execution_results.json", arm_results)
    if any(row["status"] != "ok" for row in arm_results):
        return {"experiment": experiment, "task_id": task_id, "seed": seed, "status": "failed", "arm_results": arm_results}
    summary = score_endpoints(args, task_instance, task_id)
    return {"experiment": experiment, "task_id": task_id, "seed": seed, "status": "ok", "summary": summary}


def execute(args: argparse.Namespace) -> dict[str, Any]:
    if args.parallel_seeds < 1:
        raise ValueError("--parallel-seeds must be at least 1")
    requested = set(args.experiments)
    rows: list[dict[str, Any]] = []
    for experiment, task_id in EXPERIMENT_TASKS:
        if experiment not in requested:
            continue
        if args.parallel_seeds > 1:
            with concurrent.futures.ThreadPoolExecutor(max_workers=args.parallel_seeds) as executor:
                task_rows = list(executor.map(lambda seed: run_task(args, experiment, task_id, seed), args.seeds))
        else:
            task_rows = [run_task(args, experiment, task_id, seed) for seed in args.seeds]
        rows.extend(task_rows)
        write_json(args.input_root.resolve() / "execution_status.json", {"contract_version": CONTRACT_VERSION, "rows": rows})
        if any(row["status"] != "ok" for row in task_rows) and args.fail_fast:
            return {"contract_version": CONTRACT_VERSION, "status": "failed", "rows": rows}
    return {
        "contract_version": CONTRACT_VERSION,
        "status": "ok" if rows and all(row["status"] == "ok" for row in rows) else "failed",
        "rows": rows,
    }


def parse_csv(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]


def parse_seeds(value: str) -> list[int]:
    seeds = [int(item) for item in parse_csv(value)]
    if not seeds or len(seeds) != len(set(seeds)):
        raise argparse.ArgumentTypeError("seeds must be unique and non-empty")
    return seeds


def parse_experiments(value: str) -> list[str]:
    experiments = [item.upper() for item in parse_csv(value)]
    if not experiments or any(item not in {"B", "C", "D", "E"} for item in experiments):
        raise argparse.ArgumentTypeError("experiments must be selected from B,C,D,E")
    return experiments


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-root", type=Path, default=root / "artifacts" / "five-paper-reuse" / "prompt-pilots-v1")
    parser.add_argument("--experiments", type=parse_experiments, default=["B", "C", "D", "E"])
    parser.add_argument("--seeds", type=parse_seeds, default=[230824])
    parser.add_argument("--model", default="gpt-5.6-luna")
    parser.add_argument("--reasoning-effort", choices=["low", "medium", "high", "xhigh"], default="low")
    parser.add_argument("--parallel-arms", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--parallel-seeds", type=int, default=2)
    parser.add_argument("--post-outcome-grace-seconds", type=float, default=120.0)
    parser.add_argument(
        "--arm-timeout-seconds",
        type=float,
        default=None,
        help="optional wall-clock limit for one DeepScientist arm; timed-out arms are recorded as failures",
    )
    parser.add_argument("--fail-fast", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument(
        "--retry-failed",
        action="store_true",
        help="archive invalid/incomplete arm workspaces and rerun them; use only after other pilot processes stop",
    )
    parser.add_argument("--ds-python", type=Path, default=Path("/run/determined/workdir/DeepScientist/runtime/python-env/bin/python"))
    parser.add_argument("--benchmark-python", type=Path, default=root / "artifacts" / "pmlbmini-venv" / "bin" / "python")
    parser.add_argument("--runner-script", type=Path, default=root / "scripts" / "run_deepscientist_outcome_run.py")
    parser.add_argument("--recover-script", type=Path, default=root / "scripts" / "recover_deepscientist_outcome.py")
    parser.add_argument("--adapter-script", type=Path, default=root / "scripts" / "five_paper_prompt_adapter.py")
    parser.add_argument(
        "--ds-repo",
        type=Path,
        default=Path("/run/determined/workdir/.nvm/versions/node/v24.19.0/lib/node_modules/@researai/deepscientist"),
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        result = execute(args)
    except (FileExistsError, FileNotFoundError, OSError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        result = {"contract_version": CONTRACT_VERSION, "status": "failed", "error": str(error)}
    write_json(args.input_root.resolve() / "execution_status.json", result)
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
