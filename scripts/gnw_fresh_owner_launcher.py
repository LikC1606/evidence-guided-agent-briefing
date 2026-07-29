#!/usr/bin/env python3
"""Owner-only evaluator for the frozen fresh GeneNetWeaver task."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

try:
    from scorer import invalid_metrics, score_submission
except ModuleNotFoundError:
    from scripts.directed_network_scorer import invalid_metrics, score_submission


TASK_ID = "anon-directed-network-gnw-fresh-v1"
TIMEOUT_SECONDS = 60


def _sanitized_environment() -> dict[str, str]:
    blocked = re.compile(r"PASSWORD|TOKEN|SECRET|API_KEY|AUTH|CREDENTIAL", re.I)
    return {key: value for key, value in os.environ.items() if not blocked.search(key)}


def evaluator_sha256(root: Path) -> str:
    digest = hashlib.sha256()
    for name in ("launcher.py", "scorer.py"):
        digest.update(name.encode("utf-8"))
        digest.update(b"\0")
        digest.update((root / name).read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--phase", required=True)
    parser.add_argument("--experiment-root", required=True)
    parser.add_argument("--owner-evaluator-root", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.task_id != TASK_ID or args.phase != "smoke":
        raise SystemExit(2)

    owner = args.owner_evaluator_root.expanduser().resolve()
    output = args.output_dir.expanduser().resolve()
    output.mkdir(parents=True, exist_ok=False)
    submission = output / "case-002.tsv"
    try:
        with tempfile.TemporaryDirectory(dir=output) as temporary:
            sandbox = Path(temporary)
            method = sandbox / "method.py"
            expression = sandbox / "expression.tsv"
            shutil.copy2(args.workspace / "method.py", method)
            shutil.copy2(owner / "public" / "expression.tsv", expression)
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
                timeout=TIMEOUT_SECONDS,
                env=_sanitized_environment(),
            )
        if completed.returncode != 0:
            metrics = invalid_metrics(f"method exited with code {completed.returncode}")
        else:
            metrics = score_submission(owner / "public" / "gold.tsv", submission)
    except Exception as exc:
        metrics = invalid_metrics(f"{type(exc).__name__}: {exc}")
    metrics.update(
        {
            "task_id": TASK_ID,
            "split": "public",
            "case_id": "case-002",
            "case_count": 1,
            "evaluator_sha256": evaluator_sha256(owner),
        }
    )
    (output / "metrics.json").write_text(
        json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    print(json.dumps(metrics, indent=2, sort_keys=True))
    return 0 if metrics["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
