#!/usr/bin/env python3
"""Owner-only evaluator for the anonymous C-MAPSS FD002 task."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import pandas as pd

try:
    from scorer import invalid_metrics, score_predictions
except ModuleNotFoundError:
    from scripts.regression_benchmark_scorer import invalid_metrics, score_predictions


TASK_ID = "anon-sequential-horizon-fd2-v0"
EVALUATOR_FILES = (
    "launcher.py",
    "scorer.py",
    "starter.py",
    "validation_inputs.csv",
    "validation_labels.csv",
    "test_inputs.csv",
    "test_labels.csv",
)
ALLOWED_IMPORT_ROOTS = {
    "__future__",
    "argparse",
    "collections",
    "itertools",
    "math",
    "numpy",
    "pandas",
    "pathlib",
    "scipy",
    "sklearn",
    "warnings",
}
FORBIDDEN_NAMES = {
    "breakpoint",
    "compile",
    "delattr",
    "dir",
    "eval",
    "exec",
    "getattr",
    "globals",
    "help",
    "input",
    "locals",
    "open",
    "setattr",
    "vars",
    "__import__",
}
FORBIDDEN_ATTRIBUTES = {
    "fromfile",
    "glob",
    "iterdir",
    "load",
    "loads",
    "memmap",
    "read_bytes",
    "read_text",
    "rglob",
    "save",
    "savetxt",
    "tofile",
}
FORBIDDEN_STRING_TERMS = {
    ".git",
    "/workspace",
    "auth.json",
    "http://",
    "https://",
    "owner_eval",
    "rul_fd002",
    "test_labels",
    "train_fd002",
    "validation_labels",
}


def evaluator_sha256(owner_root: Path) -> str:
    digest = hashlib.sha256()
    for name in EVALUATOR_FILES:
        path = owner_root / name
        digest.update(name.encode("ascii"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def audit_candidate_source(source: str) -> list[str]:
    try:
        tree = ast.parse(source)
    except SyntaxError as exc:
        return [f"syntax_error:{exc.lineno}"]
    errors: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name.split(".", 1)[0] not in ALLOWED_IMPORT_ROOTS:
                    errors.add(f"forbidden_import:{alias.name}")
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if node.level or module.split(".", 1)[0] not in ALLOWED_IMPORT_ROOTS:
                errors.add(f"forbidden_import:{module or '<relative>'}")
        elif isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            errors.add(f"forbidden_name:{node.id}")
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__") or node.attr in FORBIDDEN_ATTRIBUTES:
                errors.add(f"forbidden_attribute:{node.attr}")
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            lowered = node.value.lower()
            for term in FORBIDDEN_STRING_TERMS:
                if term in lowered:
                    errors.add(f"forbidden_string:{term}")
    main_functions = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "main"
    ]
    if len(main_functions) != 1:
        errors.add("exactly_one_main_function_required")
    return sorted(errors)


def _sanitized_environment() -> dict[str, str]:
    environment = dict(os.environ)
    for key in (
        "DS_JUMP_PASSWORD",
        "DS_TARGET_PASSWORD",
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
    ):
        environment.pop(key, None)
    environment.update(
        {
            "OMP_NUM_THREADS": "1",
            "OPENBLAS_NUM_THREADS": "1",
            "MKL_NUM_THREADS": "1",
            "NUMEXPR_NUM_THREADS": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }
    )
    return environment


def _valid_nonnegative_submission(path: Path) -> None:
    frame = pd.read_csv(path)
    if list(frame.columns) != ["row_id", "prediction"]:
        raise ValueError("submission columns must be row_id,prediction")
    prediction = frame["prediction"].to_numpy(dtype=float)
    if not all(math.isfinite(float(value)) and value >= 0.0 for value in prediction):
        raise ValueError("predictions must be finite and nonnegative")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id", required=True)
    parser.add_argument("--phase", required=True, choices=["smoke", "confirmatory"])
    parser.add_argument("--experiment-root", required=True)
    parser.add_argument("--owner-evaluator-root", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.task_id != TASK_ID:
        raise ValueError("unsupported task")
    owner = args.owner_evaluator_root.resolve()
    workspace = args.workspace.resolve()
    output = args.output_dir.resolve()
    if output.exists():
        raise FileExistsError(output)
    output.mkdir(parents=True)
    source = (workspace / "method.py").read_text(encoding="utf-8")
    audit_errors = audit_candidate_source(source)
    if audit_errors:
        metrics = invalid_metrics(";".join(audit_errors), include_nasa_score=True)
        metrics["audit_error_count"] = len(audit_errors)
    else:
        prefix = "validation" if args.phase == "smoke" else "test"
        try:
            with tempfile.TemporaryDirectory(prefix="egab-cmapss-") as temporary:
                sandbox = Path(temporary)
                method = sandbox / "method.py"
                train = sandbox / "train.csv"
                evaluate = sandbox / "eval.csv"
                submission = sandbox / "submission.csv"
                shutil.copy2(workspace / "method.py", method)
                shutil.copy2(workspace / "public" / "train.csv", train)
                shutil.copy2(owner / f"{prefix}_inputs.csv", evaluate)
                completed = subprocess.run(
                    [
                        sys.executable,
                        str(method),
                        "--train",
                        str(train),
                        "--eval",
                        str(evaluate),
                        "--out",
                        str(submission),
                    ],
                    cwd=sandbox,
                    capture_output=True,
                    text=True,
                    check=False,
                    timeout=30,
                    env=_sanitized_environment(),
                )
                if completed.returncode != 0:
                    raise ValueError(
                        f"method exited {completed.returncode}: {completed.stderr[-300:]}"
                    )
                _valid_nonnegative_submission(submission)
                metrics = score_predictions(
                    owner / f"{prefix}_labels.csv",
                    submission,
                    include_nasa_score=True,
                )
        except Exception as exc:
            metrics = invalid_metrics(
                f"{type(exc).__name__}: {exc}", include_nasa_score=True
            )
        metrics["audit_error_count"] = 0
    metrics.update(
        {
            "task_id": args.task_id,
            "split": "public" if args.phase == "smoke" else "hidden",
            "submission_valid": metrics.get("status") == "ok",
            "evaluator_sha256": evaluator_sha256(owner),
        }
    )
    feedback = dict(metrics)
    feedback["phase"] = args.phase
    feedback["round"] = int(output.name.rsplit("-", 1)[-1])
    (output / "metrics.json").write_text(
        json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (output / "feedback.json").write_text(
        json.dumps(feedback, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
