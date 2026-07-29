#!/usr/bin/env python3
"""Owner-only evaluator for the frozen V2 hidden fresh-GNW cases."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True

try:
    from scorer import invalid_metrics, score_submission
except ModuleNotFoundError:
    from scripts.directed_network_scorer import invalid_metrics, score_submission


TASK_ID = "anon-directed-network-gnw-fresh-v1"
HIDDEN_CASE_IDS = ("case-v2-001", "case-v2-002", "case-v2-003")
TIMEOUT_SECONDS_PER_CASE = 60


def _sanitized_environment() -> dict[str, str]:
    blocked = re.compile(r"PASSWORD|TOKEN|SECRET|API_KEY|AUTH|CREDENTIAL", re.I)
    return {key: value for key, value in os.environ.items() if not blocked.search(key)}


def evaluator_sha256(root: Path) -> str:
    """Hash all immutable evaluator code and hidden case files."""
    digest = hashlib.sha256()
    files = [
        path
        for path in sorted(root.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    ]
    if not files:
        raise ValueError("owner evaluator is empty")
    for path in files:
        relative = path.relative_to(root).as_posix()
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def _evaluate_case(
    *, owner: Path, workspace: Path, output: Path, case_id: str
) -> dict[str, Any]:
    case_root = owner / "hidden" / case_id
    expression_source = case_root / "expression.tsv"
    gold = case_root / "gold.tsv"
    submission = output / f"{case_id}.tsv"
    try:
        if not expression_source.is_file() or not gold.is_file():
            raise FileNotFoundError(f"owner case is incomplete: {case_id}")
        with tempfile.TemporaryDirectory(dir=output) as temporary:
            sandbox = Path(temporary)
            method = sandbox / "method.py"
            expression = sandbox / "expression.tsv"
            shutil.copy2(workspace / "method.py", method)
            shutil.copy2(expression_source, expression)
            completed = subprocess.run(
                [
                    sys.executable,
                    str(method),
                    "--expression",
                    str(expression),
                    "--out",
                    str(submission),
                ],
                cwd=sandbox,
                check=False,
                timeout=TIMEOUT_SECONDS_PER_CASE,
                env=_sanitized_environment(),
            )
        if completed.returncode != 0:
            metrics = invalid_metrics(f"method exited with code {completed.returncode}")
        else:
            metrics = score_submission(gold, submission)
    except Exception as exc:
        metrics = invalid_metrics(f"{type(exc).__name__}: {exc}")
    metrics.update({"case_id": case_id, "split": "hidden"})
    return metrics


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--phase", required=True)
    parser.add_argument("--experiment-root", required=True)
    parser.add_argument("--owner-evaluator-root", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.task_id != TASK_ID or args.phase != "confirmatory":
        raise SystemExit(2)

    owner = args.owner_evaluator_root.expanduser().resolve()
    workspace = args.workspace.expanduser().resolve()
    output = args.output_dir.expanduser().resolve()
    output.mkdir(parents=True, exist_ok=False)
    case_metrics = [
        _evaluate_case(
            owner=owner, workspace=workspace, output=output, case_id=case_id
        )
        for case_id in HIDDEN_CASE_IDS
    ]
    all_valid = all(row.get("status") == "ok" for row in case_metrics)
    metrics: dict[str, Any] = {
        "status": "ok" if all_valid else "invalid_submission",
        "task_id": TASK_ID,
        "split": "hidden",
        "case_ids": list(HIDDEN_CASE_IDS),
        "case_count": len(case_metrics),
        "invalid_case_count": sum(row.get("status") != "ok" for row in case_metrics),
        "auprc": statistics.fmean(float(row["auprc"]) for row in case_metrics),
        "auroc": statistics.fmean(float(row["auroc"]) for row in case_metrics),
        "case_metrics": case_metrics,
        "evaluator_sha256": evaluator_sha256(owner),
    }
    (output / "metrics.json").write_text(
        json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(metrics, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
