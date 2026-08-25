#!/usr/bin/env python3
"""Complete pending PMLBmini blocks with audited, sequential DeepScientist retries."""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
from pathlib import Path
from typing import Any

try:
    from scripts.run_pmlbmini_pilot_matrix import CORE_ARMS, score_matched_endpoints
except ModuleNotFoundError:
    from run_pmlbmini_pilot_matrix import CORE_ARMS, score_matched_endpoints


def read_json(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"expected object: {path}")
    return value


def history_rows(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            value = json.loads(line)
            if isinstance(value, dict):
                rows.append(value)
    return rows


def complete_history(path: Path, max_evaluations: int) -> bool:
    rows = history_rows(path)
    if len(rows) != max_evaluations:
        return False
    for row in rows:
        value = row.get("score", row.get("roc_auc"))
        if not isinstance(value, (int, float)) or not math.isfinite(float(value)):
            return False
    return True


def quest_roots(block: Path, arm: str, max_evaluations: int) -> list[Path]:
    roots: list[Path] = []
    for history in (block / "runs" / arm).rglob("evaluation_history.jsonl") if (block / "runs" / arm).exists() else []:
        if "normalized" in history.parts:
            continue
        if complete_history(history, max_evaluations):
            roots.append(history.parent.parent)
    for history in block.glob(f"protocol_failures/attempt*/runs/{arm}/**/evaluation_history.jsonl"):
        if complete_history(history, max_evaluations):
            roots.append(history.parent.parent)
    return sorted(set(roots), key=lambda path: path.as_posix())


def normalized_ok(block: Path, arm: str) -> bool:
    audit = block / "runs" / arm / "normalized" / "post_run_audit.json"
    outcome = block / "runs" / arm / "normalized" / "outcome_result.json"
    if not audit.is_file() or not outcome.is_file():
        return False
    try:
        return read_json(audit).get("status") == "ok" and read_json(outcome).get("valid") is True
    except (OSError, json.JSONDecodeError):
        return False


def recover_block(args: argparse.Namespace, block: Path, sequence: int) -> int:
    recovered = 0
    for arm in CORE_ARMS:
        if normalized_ok(block, arm):
            continue
        for quest in quest_roots(block, arm, args.max_evaluations):
            workspace = block / "runs" / arm
            dataset_id = block.parent.parent.name
            outer_fold = block.parent.name.removeprefix("fold")
            agent_seed = block.name.removeprefix("seed")
            run_id = (
                f"pmlbmini-pilot-v1__{dataset_id}-fold{outer_fold}__"
                f"deepscientist__{arm.lower()}__seed{agent_seed}__"
                f"auto-recovery-{sequence}"
            )
            recover = [
                str(args.venv_python),
                str(args.recover_script),
                "--quest-root",
                str(quest),
                "--workspace",
                str(workspace),
                "--arm",
                arm,
                "--seed",
                agent_seed,
                "--run-id",
                run_id,
                "--model",
                args.model,
                "--max-evaluations",
                str(args.max_evaluations),
            ]
            subprocess.run(recover, check=True)
            collect = [
                str(args.venv_python),
                str(args.collect_script),
                "--quest-root",
                str(quest),
                "--workspace",
                str(workspace),
                "--arm",
                arm,
                "--seed",
                agent_seed,
                "--model",
                args.model,
                "--max-evaluations",
                str(args.max_evaluations),
                "--benchmark-manifest",
                str(quest / "benchmark_manifest.json"),
                "--run-contract",
                str(quest / "egab_run_contract.json"),
            ]
            subprocess.run(collect, check=True)
            recovered += 1
            if normalized_ok(block, arm):
                break
    return recovered


def run(args: argparse.Namespace) -> int:
    matrix = read_json(args.output_root / "pilot_matrix.json")
    pending = [
        row
        for row in matrix["blocks"]
        if not (args.output_root / "blocks" / row["dataset_id"] / f"fold{row['outer_fold']}" / f"seed{row['agent_seed']}" / "matched_endpoint_summary.json").is_file()
    ]
    for row in pending:
        block = args.output_root / "blocks" / row["dataset_id"] / f"fold{row['outer_fold']}" / f"seed{row['agent_seed']}"
        block_key = f"{row['dataset_id']}/fold{row['outer_fold']}/seed{row['agent_seed']}"
        for attempt in range(1, args.max_attempts + 1):
            if (block / "matched_endpoint_summary.json").is_file():
                break
            sequence = args.start_sequence + attempt
            command = [
                str(args.venv_python),
                str(args.matrix_script),
                "--output-root",
                str(args.output_root),
                "--model",
                args.model,
                "--reasoning-effort",
                args.reasoning_effort,
                "--parallel-blocks",
                "1",
                "--no-parallel-arms",
                "--retry-failed",
                "--allow-runner-change",
                "--arm-timeout-seconds",
                str(args.arm_timeout_seconds),
                "--run-namespace",
                f"{args.namespace}-seq{sequence}",
                "--only-block",
                block_key,
                "--max-blocks",
                "1",
            ]
            print(json.dumps({"block": block_key, "attempt": attempt, "command": command}, ensure_ascii=False), flush=True)
            subprocess.run(command, env=os.environ.copy(), check=False)
            recover_block(args, block, sequence)
            if all(normalized_ok(block, arm) for arm in CORE_ARMS):
                score_matched_endpoints(block, CORE_ARMS)
                break
        if not (block / "matched_endpoint_summary.json").is_file():
            print(json.dumps({"status": "blocked", "block": block_key}, ensure_ascii=False), flush=True)
            return 1
    print(json.dumps({"status": "ok", "completed": len(pending)}, ensure_ascii=False), flush=True)
    return 0


def parse_args() -> argparse.Namespace:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path, default=root / "artifacts/five-paper-reuse/pmlbmini/pilot-matrix-v2")
    parser.add_argument("--venv-python", type=Path, default=root / "artifacts/pmlbmini-venv/bin/python")
    parser.add_argument("--matrix-script", type=Path, default=root / "scripts/run_pmlbmini_pilot_matrix.py")
    parser.add_argument("--recover-script", type=Path, default=root / "scripts/recover_deepscientist_outcome.py")
    parser.add_argument("--collect-script", type=Path, default=root / "scripts/collect_deepscientist_outcome.py")
    parser.add_argument("--model", default="gpt-5.6-luna")
    parser.add_argument("--reasoning-effort", default="low")
    parser.add_argument("--arm-timeout-seconds", type=float, default=1800)
    parser.add_argument("--max-evaluations", type=int, default=3)
    parser.add_argument("--max-attempts", type=int, default=12)
    parser.add_argument("--start-sequence", type=int, default=26)
    parser.add_argument("--namespace", default="new-api-luna-auto")
    return parser.parse_args()


if __name__ == "__main__":
    raise SystemExit(run(parse_args()))
