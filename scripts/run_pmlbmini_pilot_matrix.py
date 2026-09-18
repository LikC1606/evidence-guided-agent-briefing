#!/usr/bin/env python3
"""Prepare and execute the preregistered PMLBmini DeepScientist pilot matrix."""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import math
import shutil
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

try:
    from scripts.pmlbmini_deepscientist_adapter import (
        PAPER_SOURCE_COMMIT,
        load_source_dataset,
        materialize,
    )
    from scripts.score_pmlbmini_matched_endpoints import score_matched_endpoints
except ModuleNotFoundError:
    from pmlbmini_deepscientist_adapter import PAPER_SOURCE_COMMIT, load_source_dataset, materialize
    from score_pmlbmini_matched_endpoints import score_matched_endpoints


MATRIX_VERSION = "egab.pmlbmini_pilot_matrix.v2"
CORE_ARMS = ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"]
ARTICLE_ORDER_ARMS = ["NO_TEXT", "ARTICLE", "REVERSE_TEXT", "RANDOM_TEXT", "VERIFIED_POLICY_BRIEF"]
DEFAULT_AGENT_SEEDS = [230824, 230825, 230826]
REQUIRED_ARM_FILES = {
    "NO_BRIEF": [],
    "NO_TEXT": [],
    "ARTICLE": ["article.txt"],
    "REVERSE_TEXT": ["route_brief.md"],
    "RANDOM_TEXT": ["route_brief.md"],
    "FREE_TEXT_BRIEF": ["free_text_brief.md"],
    "VERIFIED_POLICY_BRIEF": ["agent_brief.md", "policy_ir.json"],
    "NATIVE": [],
    "STATIC": ["egab_brief.md"],
    "GENERIC_MEMORY": ["egab_brief.md"],
    "EGAB_MEMORY": ["egab_brief.md"],
}
OPTIONAL_ARM_FILES = {
    "NO_BRIEF": [],
    "NO_TEXT": [],
    "ARTICLE": [],
    "REVERSE_TEXT": [],
    "RANDOM_TEXT": [],
    "FREE_TEXT_BRIEF": ["evidence_provenance.json"],
    "VERIFIED_POLICY_BRIEF": [],
    "NATIVE": [],
    "STATIC": [],
    "GENERIC_MEMORY": ["memory_context.md"],
    "EGAB_MEMORY": ["memory_context.md"],
}


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def git_dataset_ids(repo: Path, commit: str) -> list[str]:
    result = subprocess.run(
        ["git", "-C", str(repo), "ls-tree", "-r", "--name-only", commit],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "failed to list PMLBmini source tree")
    return sorted(
        {
            path.split("/")[-2]
            for path in result.stdout.splitlines()
            if path.startswith("plotting/data/") and path.endswith("/X.csv")
        }
    )


def dataset_metadata(repo: Path, commit: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for dataset_id in git_dataset_ids(repo, commit):
        x, y, source = load_source_dataset(repo, commit, dataset_id)
        counts = y.value_counts()
        rows.append(
            {
                "dataset_id": dataset_id,
                "rows": int(len(x)),
                "features": int(x.shape[1]),
                "minority_majority_ratio": float(counts.min() / counts.max()),
                "feature_sha256": source["feature_sha256"],
                "target_sha256": source["target_sha256"],
            }
        )
    return rows


def select_pilot_datasets(metadata: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if len(metadata) < 3:
        raise ValueError("at least three PMLBmini datasets are required")
    selectors = [
        ("minimum_sample_size", lambda row: (row["rows"], row["dataset_id"])),
        ("maximum_feature_count", lambda row: (-row["features"], row["dataset_id"])),
        ("minimum_minority_majority_ratio", lambda row: (row["minority_majority_ratio"], row["dataset_id"])),
    ]
    available = list(metadata)
    selected: list[dict[str, Any]] = []
    for stratum, key in selectors:
        row = min(available, key=key)
        selected.append({**row, "selection_stratum": stratum})
        available = [candidate for candidate in available if candidate["dataset_id"] != row["dataset_id"]]
    return selected


def arm_order(
    dataset_id: str,
    outer_fold: int,
    agent_seed: int,
    arms: list[str] | None = None,
) -> list[str]:
    return sorted(
        arms or CORE_ARMS,
        key=lambda arm: hashlib.sha256(
            f"{dataset_id}|{outer_fold}|{agent_seed}|{arm}".encode("utf-8")
        ).hexdigest(),
    )


def block_id(dataset_id: str, outer_fold: int, agent_seed: int) -> str:
    return f"{dataset_id}__fold{outer_fold}__seed{agent_seed}"


def build_matrix(
    selected: list[dict[str, Any]],
    seeds: list[int],
    arms: list[str] | None = None,
) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    for dataset in selected:
        dataset_id = str(dataset["dataset_id"])
        for outer_fold in range(3):
            for seed in seeds:
                blocks.append(
                    {
                        "block_id": block_id(dataset_id, outer_fold, seed),
                        "dataset_id": dataset_id,
                        "outer_fold": outer_fold,
                        "agent_seed": seed,
                        "arm_order": arm_order(dataset_id, outer_fold, seed, arms),
                        "status": "planned",
                    }
                )
    return blocks


def copy_arm_inputs(arm_source: Path, workspace: Path, arm: str) -> None:
    workspace.mkdir(parents=True, exist_ok=True)
    source_root = arm_source / arm
    required = REQUIRED_ARM_FILES[arm]
    optional = [name for name in OPTIONAL_ARM_FILES[arm] if (source_root / name).is_file()]
    for name in [*required, *optional]:
        source = source_root / name
        if not source.is_file():
            raise FileNotFoundError(f"missing frozen arm artifact: {source}")
        shutil.copy2(source, workspace / name)


def normalized_arm_ok(workspace: Path) -> bool:
    audit_path = workspace / "normalized" / "post_run_audit.json"
    outcome_path = workspace / "normalized" / "outcome_result.json"
    if not audit_path.is_file() or not outcome_path.is_file():
        return False
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    outcome = json.loads(outcome_path.read_text(encoding="utf-8"))
    return audit.get("status") == "ok" and outcome.get("valid") is True


def descendant_process_groups(root_pid: int) -> set[int]:
    """Snapshot descendant process groups before terminating a timed-out arm."""
    parent_to_children: dict[int, list[int]] = {}
    for status_path in Path("/proc").glob("[0-9]*/status"):
        try:
            pid = int(status_path.parent.name)
            ppid_line = next(
                line for line in status_path.read_text(encoding="utf-8", errors="replace").splitlines()
                if line.startswith("PPid:")
            )
            ppid = int(ppid_line.split()[1])
        except (OSError, StopIteration, ValueError):
            continue
        parent_to_children.setdefault(ppid, []).append(pid)

    descendants: list[int] = []
    pending = list(parent_to_children.get(root_pid, []))
    while pending:
        pid = pending.pop()
        descendants.append(pid)
        pending.extend(parent_to_children.get(pid, []))

    groups: set[int] = set()
    own_group = os.getpgrp()
    for pid in [root_pid, *descendants]:
        try:
            group = os.getpgid(pid)
        except ProcessLookupError:
            continue
        if group != own_group:
            groups.add(group)
    return groups


def terminate_process_groups(groups: set[int], grace_seconds: float = 5.0) -> None:
    for group in groups:
        try:
            os.killpg(group, signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + grace_seconds
    while time.monotonic() < deadline:
        remaining = []
        for group in groups:
            try:
                os.killpg(group, 0)
                remaining.append(group)
            except ProcessLookupError:
                pass
        if not remaining:
            return
        time.sleep(0.1)
    for group in groups:
        try:
            os.killpg(group, signal.SIGKILL)
        except ProcessLookupError:
            pass


def recover_complete_arm(
    args: argparse.Namespace,
    block_root: Path,
    row: dict[str, Any],
    arm: str,
    run_id: str,
) -> bool:
    """Recover only a complete, finite evaluator budget after control-stage failure."""
    workspace = block_root / "runs" / arm
    if normalized_arm_ok(workspace):
        return False
    candidates: list[tuple[float, Path]] = []
    for history in workspace.rglob("evaluation_history.jsonl") if workspace.is_dir() else []:
        if "normalized" in history.parts:
            continue
        try:
            rows = [json.loads(line) for line in history.read_text(encoding="utf-8").splitlines() if line.strip()]
            if len(rows) != args.max_evaluations:
                continue
            contract = json.loads((history.parent.parent / "egab_run_contract.json").read_text(encoding="utf-8"))
            task_context = contract.get("task_context") if isinstance(contract.get("task_context"), dict) else {}
            metric = str(task_context.get("metric") or "roc_auc")
            for history_row in rows:
                values = [history_row.get(metric), history_row.get("score")]
                metrics = history_row.get("metrics")
                if isinstance(metrics, dict):
                    values.append(metrics.get(metric))
                if not any(value is not None and math.isfinite(float(value)) for value in values):
                    raise ValueError
            candidates.append((history.stat().st_mtime, history.parent.parent))
        except (OSError, TypeError, ValueError, json.JSONDecodeError):
            continue
    if not candidates:
        return False

    quest_root = max(candidates, key=lambda item: item[0])[1]
    command = [
        str(args.benchmark_python.expanduser().absolute()),
        str(args.recover_script.expanduser().resolve()),
        "--quest-root",
        str(quest_root),
        "--workspace",
        str(workspace),
        "--arm",
        arm,
        "--seed",
        str(row["agent_seed"]),
        "--run-id",
        f"{run_id}__recovered",
        "--model",
        args.model,
        "--max-evaluations",
        str(args.max_evaluations),
    ]
    subprocess.run(command, check=True)
    return normalized_arm_ok(workspace)


def archive_incomplete_block_attempt(
    block_root: Path,
    arms: list[str] | None = None,
) -> Path | None:
    """Preserve invalid arm workspaces before an explicit retry."""
    incomplete = [
        arm
        for arm in (arms or CORE_ARMS)
        if (block_root / "runs" / arm).is_dir()
        and any((block_root / "runs" / arm).iterdir())
        and not normalized_arm_ok(block_root / "runs" / arm)
    ]
    if not incomplete:
        return None

    failures_root = block_root / "protocol_failures"
    indices = [
        int(path.name.removeprefix("attempt"))
        for path in failures_root.glob("attempt*")
        if path.is_dir() and path.name.removeprefix("attempt").isdigit()
    ]
    attempt_root = failures_root / f"attempt{max(indices, default=0) + 1}"
    (attempt_root / "runs").mkdir(parents=True, exist_ok=False)
    for arm in incomplete:
        shutil.move(str(block_root / "runs" / arm), str(attempt_root / "runs" / arm))

    failure_path = block_root / "block_failure.json"
    if failure_path.is_file():
        shutil.move(str(failure_path), str(attempt_root / failure_path.name))
    write_json(
        attempt_root / "retry_manifest.json",
        {
            "archived_incomplete_arms": incomplete,
            "preserved_valid_arms": [
                arm for arm in (arms or CORE_ARMS) if normalized_arm_ok(block_root / "runs" / arm)
            ],
            "reason": "explicit retry after failed normalized audit or incomplete prior attempt",
        },
    )
    return attempt_root


def prepare_matrix(args: argparse.Namespace) -> dict[str, Any]:
    output_root = args.output_root.expanduser().resolve()
    source_repo = args.source_repo.expanduser().resolve()
    metadata = dataset_metadata(source_repo, args.source_commit)
    if args.dataset_ids:
        requested = [item.strip() for item in args.dataset_ids.split(",") if item.strip()]
        if len(requested) != 3 or len(set(requested)) != 3:
            raise ValueError("--dataset-ids requires exactly three distinct dataset IDs")
        by_id = {row["dataset_id"]: row for row in metadata}
        missing = [dataset_id for dataset_id in requested if dataset_id not in by_id]
        if missing:
            raise ValueError(f"unknown PMLBmini dataset IDs: {', '.join(missing)}")
        selected = [{**by_id[dataset_id], "selection_stratum": "explicit_extension"} for dataset_id in requested]
        selection_rule = ["explicit dataset extension requested by user"]
    else:
        selected = select_pilot_datasets(metadata)
        selection_rule = [
            "minimum sample size",
            "maximum feature count among remaining datasets",
            "minimum minority/majority ratio among remaining datasets",
        ]
    blocks = build_matrix(selected, args.agent_seeds, args.arms)
    selection = {
        "contract_version": MATRIX_VERSION,
        "source_commit": args.source_commit,
        "selection_uses_arm_or_endpoint_outcomes": False,
        "selection_rule": selection_rule,
        "selected_datasets": selected,
        "all_dataset_metadata": metadata,
    }
    matrix = {
        "contract_version": MATRIX_VERSION,
        "source_commit": args.source_commit,
        "split_seed": args.split_seed,
        "agent_seeds": args.agent_seeds,
        "outer_folds": [0, 1, 2],
        "arms": args.arms,
        "max_evaluations": args.max_evaluations,
        "runner_model": args.model,
        "runner_reasoning_effort": args.reasoning_effort,
        "deepscientist_skill": args.skill,
        "blocks": blocks,
    }
    selection_path = output_root / "pilot_selection.json"
    matrix_path = output_root / "pilot_matrix.json"
    if not args.overwrite and (selection_path.exists() or matrix_path.exists()):
        existing_selection = json.loads(selection_path.read_text(encoding="utf-8"))
        existing_matrix = json.loads(matrix_path.read_text(encoding="utf-8"))
        matrix_compatible = existing_matrix == matrix
        if args.allow_runner_change and existing_matrix:
            comparable_existing = dict(existing_matrix)
            comparable_requested = dict(matrix)
            comparable_existing.pop("runner_model", None)
            comparable_existing.pop("runner_reasoning_effort", None)
            comparable_requested.pop("runner_model", None)
            comparable_requested.pop("runner_reasoning_effort", None)
            matrix_compatible = comparable_existing == comparable_requested
        if existing_selection != selection or not matrix_compatible:
            raise FileExistsError("existing PMLBmini preregistration differs; use a new output root")
        matrix = existing_matrix
    else:
        write_json(selection_path, selection)
        write_json(matrix_path, matrix)
    return matrix


def materialize_block(args: argparse.Namespace, row: dict[str, Any]) -> Path:
    root = (
        args.output_root.expanduser().resolve()
        / "blocks"
        / str(row["dataset_id"])
        / f"fold{row['outer_fold']}"
        / f"seed{row['agent_seed']}"
    )
    result_path = root / "materialization_result.json"
    if result_path.is_file():
        return root
    materialize(
        argparse.Namespace(
            source_repo=args.source_repo,
            source_commit=args.source_commit,
            dataset_id=row["dataset_id"],
            output_dir=root,
            outer_fold=row["outer_fold"],
            outer_folds=3,
            inner_folds=3,
            split_seed=args.split_seed,
            agent_seed=row["agent_seed"],
            max_evaluations=args.max_evaluations,
            max_decisions=max(
                args.max_decisions,
                args.max_evaluations * 2 if args.max_evaluations != 3 else 0,
            ),
            overwrite=False,
        )
    )
    return root


def launch_arm(args: argparse.Namespace, block_root: Path, row: dict[str, Any], arm: str) -> dict[str, Any]:
    workspace = block_root / "runs" / arm
    if normalized_arm_ok(workspace):
        return {"status": "ok", "resumed": True, "arm": arm}
    if workspace.exists() and any(workspace.iterdir()):
        return {
            "status": "failed",
            "arm": arm,
            "error": "incomplete prior attempt exists; preserve it and register a new attempt instead of overwriting",
        }
    copy_arm_inputs(args.arm_source.expanduser().resolve(), workspace, arm)
    run_id = (
        f"pmlbmini-pilot-v1__{row['dataset_id']}-fold{row['outer_fold']}__"
        f"deepscientist__{arm.lower()}__seed{row['agent_seed']}"
    )
    failure_attempts = list(block_root.glob("protocol_failures/attempt*"))
    if failure_attempts:
        run_id += f"__retry{len(failure_attempts) + 1}"
    if getattr(args, "run_namespace", ""):
        namespace = "-".join(
            part for part in str(getattr(args, "run_namespace", "")).lower().replace("_", "-").split("-") if part
        )
        run_id += f"__ns-{namespace}"
    command = [
        str(args.ds_python.expanduser().absolute()),
        str(args.runner_script.expanduser().resolve()),
        "--task-root",
        str(block_root / "search_task"),
        "--workspace",
        str(workspace),
        "--arm",
        arm,
        "--seed",
        str(row["agent_seed"]),
        "--device",
        "cpu",
        "--budget",
        f"one frozen paper baseline plus {args.max_evaluations - 1} atomic candidate evaluations",
        "--run-id",
        run_id,
        "--ds-repo",
        str(args.ds_repo.expanduser().resolve()),
        "--model",
        args.model,
        "--reasoning-effort",
        args.reasoning_effort,
        "--benchmark-python",
        str(args.benchmark_python.expanduser().absolute()),
        "--max-evaluations",
        str(args.max_evaluations),
        "--skill",
        args.skill,
    ]
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(timeout=args.arm_timeout_seconds)
        returncode = process.returncode
        timeout_error = None
    except subprocess.TimeoutExpired as error:
        # The runner can spawn a CLI and model subprocesses; terminate the
        # whole arm process group so a timed-out slot cannot leak work into a
        # later retry.
        process_groups = descendant_process_groups(process.pid)
        terminate_process_groups(process_groups)
        # Descendants can retain the pipes after the launcher exits.  Keep
        # the timeout path bounded instead of blocking forever while draining
        # those inherited descriptors.
        try:
            stdout, stderr = process.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            terminate_process_groups(process_groups, grace_seconds=0)
            try:
                stdout, stderr = process.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                stdout, stderr = "", "timed-out runner pipes did not close"
        returncode = -signal.SIGTERM
        timeout_error = f"arm exceeded timeout of {args.arm_timeout_seconds} seconds"
    recovered = False
    if not normalized_arm_ok(workspace):
        recovered = recover_complete_arm(args, block_root, row, arm, run_id)
    result: dict[str, Any] = {
        "arm": arm,
        "command": command,
        "returncode": returncode,
        "stdout": stdout,
        "stderr": stderr,
        "status": "ok" if normalized_arm_ok(workspace) else "failed",
    }
    if recovered:
        result["recovered"] = True
    if timeout_error:
        result["error"] = timeout_error
    write_json(workspace / "matrix_launch_result.json", result)
    return result


def execute_matrix(args: argparse.Namespace, matrix: dict[str, Any]) -> dict[str, Any]:
    completed_blocks = 0
    failed_blocks = 0
    attempted_blocks = 0
    pending_rows: list[dict[str, Any]] = []
    for row in matrix["blocks"]:
        block_root = materialize_block(args, row)
        summary_path = block_root / "matched_endpoint_summary.json"
        if summary_path.is_file():
            completed_blocks += 1
            continue
        if args.only_block and args.only_block != f"{row['dataset_id']}/fold{row['outer_fold']}/seed{row['agent_seed']}":
            continue
        if args.max_blocks is not None and len(pending_rows) >= args.max_blocks:
            break
        pending_rows.append(row)

    def run_block(row: dict[str, Any]) -> dict[str, Any]:
        block_root = materialize_block(args, row)
        if args.retry_failed:
            archive_incomplete_block_attempt(block_root, matrix["arms"])
        if args.parallel_arms:
            with concurrent.futures.ThreadPoolExecutor(max_workers=len(row["arm_order"])) as executor:
                arm_results = list(executor.map(lambda arm: launch_arm(args, block_root, row, arm), row["arm_order"]))
        else:
            arm_results = [launch_arm(args, block_root, row, arm) for arm in row["arm_order"]]
        if any(result["status"] != "ok" for result in arm_results):
            write_json(block_root / "block_failure.json", {"block": row, "arm_results": arm_results})
            return {"status": "failed", "block": row, "arm_results": arm_results}
        score_matched_endpoints(block_root, matrix["arms"])
        return {"status": "ok", "block": row, "arm_results": arm_results}

    if args.parallel_blocks > 1 and pending_rows:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.parallel_blocks) as executor:
            block_results = list(executor.map(run_block, pending_rows))
    else:
        block_results = []
        for row in pending_rows:
            result = run_block(row)
            block_results.append(result)
            if result["status"] != "ok" and args.fail_fast:
                break
    attempted_blocks = len(block_results)
    completed_blocks += sum(1 for row in block_results if row["status"] == "ok")
    failed_blocks += sum(1 for row in block_results if row["status"] != "ok")
    result = {
        "contract_version": MATRIX_VERSION,
        "status": "ok" if failed_blocks == 0 else "failed",
        "planned_blocks": len(matrix["blocks"]),
        "attempted_blocks": attempted_blocks,
        "completed_blocks": completed_blocks,
        "failed_blocks": failed_blocks,
    }
    write_json(args.output_root.expanduser().resolve() / "matrix_execution_status.json", result)
    return result


def parse_seeds(value: str) -> list[int]:
    seeds = [int(item.strip()) for item in value.split(",") if item.strip()]
    if len(seeds) != len(set(seeds)) or not seeds:
        raise argparse.ArgumentTypeError("agent seeds must be a non-empty unique comma-separated list")
    return seeds


def parse_arms(value: str) -> list[str]:
    arms = [item.strip().upper() for item in value.split(",") if item.strip()]
    unknown = [arm for arm in arms if arm not in REQUIRED_ARM_FILES]
    if len(arms) != len(set(arms)) or not arms or unknown:
        detail = f"; unknown arms: {', '.join(unknown)}" if unknown else ""
        raise argparse.ArgumentTypeError(f"arms must be a non-empty unique comma-separated list{detail}")
    return arms


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-repo", type=Path, default=root / "artifacts" / "external" / "TabMini")
    parser.add_argument("--source-commit", default=PAPER_SOURCE_COMMIT)
    parser.add_argument("--dataset-ids", default="", help="comma-separated explicit set of exactly three datasets")
    parser.add_argument("--output-root", type=Path, default=root / "artifacts" / "five-paper-reuse" / "pmlbmini" / "pilot-matrix-v1")
    parser.add_argument(
        "--arm-source",
        type=Path,
        default=root
        / "artifacts"
        / "five-paper-reuse"
        / "pmlbmini"
        / "pilot"
        / "molecular_biology_promoters"
        / "fold0-attempt2"
        / "arm_artifacts",
    )
    parser.add_argument("--split-seed", type=int, default=230823)
    parser.add_argument("--agent-seeds", type=parse_seeds, default=DEFAULT_AGENT_SEEDS)
    parser.add_argument("--arms", type=parse_arms, default=CORE_ARMS)
    parser.add_argument("--max-evaluations", type=int, default=3)
    parser.add_argument("--max-decisions", type=int, default=6)
    parser.add_argument("--model", default="gpt-5.6-sol")
    parser.add_argument("--reasoning-effort", choices=["low", "medium", "high", "xhigh"], default="xhigh")
    parser.add_argument("--skill", choices=["baseline", "idea", "optimize", "experiment"], default="optimize")
    parser.add_argument(
        "--arm-timeout-seconds",
        type=float,
        default=None,
        help="optional wall-clock limit for one DeepScientist arm; timed-out arms are recorded as failures",
    )
    parser.add_argument(
        "--run-namespace",
        default="",
        help="optional namespace included in run/quest IDs to isolate a new provider or API configuration",
    )
    parser.add_argument(
        "--ds-python",
        type=Path,
        default=Path("/run/determined/workdir/DeepScientist/runtime/python-env/bin/python"),
    )
    parser.add_argument("--benchmark-python", type=Path, default=root / "artifacts" / "pmlbmini-venv" / "bin" / "python")
    parser.add_argument("--runner-script", type=Path, default=root / "scripts" / "run_deepscientist_outcome_run.py")
    parser.add_argument(
        "--recover-script",
        type=Path,
        default=root / "scripts" / "recover_deepscientist_outcome.py",
    )
    parser.add_argument(
        "--ds-repo",
        type=Path,
        default=Path(
            "/run/determined/workdir/.nvm/versions/node/v24.19.0/lib/node_modules/@researai/deepscientist"
        ),
    )
    parser.add_argument("--prepare-only", action="store_true")
    parser.add_argument("--max-blocks", type=int)
    parser.add_argument(
        "--only-block",
        default=None,
        help="run exactly one preregistered block as DATASET/foldN/seedN; useful for audited sequential retries",
    )
    parser.add_argument("--parallel-blocks", type=int, default=1)
    parser.add_argument("--parallel-arms", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--fail-fast", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument(
        "--retry-failed",
        action="store_true",
        help="archive invalid/incomplete arm workspaces and rerun them; use only after other matrix processes stop",
    )
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument(
        "--allow-runner-change",
        action="store_true",
        help="resume an existing matrix with an explicit runtime model/effort override; original preregistration is preserved",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        matrix = prepare_matrix(args)
        result = {
            "contract_version": MATRIX_VERSION,
            "status": "prepared",
            "planned_blocks": len(matrix["blocks"]),
        }
        if not args.prepare_only:
            result = execute_matrix(args, matrix)
    except (FileExistsError, FileNotFoundError, RuntimeError, ValueError, json.JSONDecodeError) as error:
        print(json.dumps({"status": "failed", "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] in {"prepared", "ok"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
