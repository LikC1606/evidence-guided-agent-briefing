#!/usr/bin/env python3
"""Owner-only evaluator for the frozen UCI physical-regression block."""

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

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score


SUPPORTED_TASK_IDS = {
    "uci-yacht-hydrodynamics-v1",
    "uci-concrete-strength-v1",
    "uci-energy-efficiency-v1",
}
EVALUATOR_FILES = (
    "launcher.py",
    "starter.py",
    "metric_contract.json",
    "public_inputs.csv",
    "public_labels.csv",
    "screen_inputs.csv",
    "screen_labels.csv",
    "hidden_inputs.csv",
    "hidden_labels.csv",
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
    "hidden_labels",
    "http://",
    "https://",
    "owner_eval",
    "screen_labels",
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


def score_submission(
    labels_path: Path, submission_path: Path, *, target_scale: float
) -> dict[str, Any]:
    labels = pd.read_csv(labels_path)
    submission = pd.read_csv(submission_path)
    if list(submission.columns) != ["row_id", "prediction"]:
        raise ValueError("submission columns must be row_id,prediction")
    if submission["row_id"].duplicated().any():
        raise ValueError("submission row IDs must be unique")
    merged = labels.merge(submission, on="row_id", how="left", validate="one_to_one")
    if len(merged) != len(labels) or merged["prediction"].isna().any():
        raise ValueError("submission row IDs do not match the endpoint")
    prediction = merged["prediction"].to_numpy(dtype=float)
    if not np.isfinite(prediction).all():
        raise ValueError("submission predictions must be finite")
    target = merged["target"].to_numpy(dtype=float)
    rmse = float(mean_squared_error(target, prediction) ** 0.5)
    mae = float(mean_absolute_error(target, prediction))
    return {
        "status": "ok",
        "submission_valid": True,
        "correctness_rate": 1.0,
        "nrmse": rmse / target_scale,
        "normalized_mae": mae / target_scale,
        "rmse": rmse,
        "mae": mae,
        "r2": float(r2_score(target, prediction)),
        "row_count": len(merged),
        "error": None,
    }


def invalid_metrics(error: str) -> dict[str, Any]:
    return {
        "status": "invalid_submission",
        "submission_valid": False,
        "correctness_rate": 0.0,
        "nrmse": 1.0e9,
        "normalized_mae": 1.0e9,
        "rmse": 1.0e9,
        "mae": 1.0e9,
        "r2": -1.0e9,
        "row_count": 0,
        "error": error[:500],
    }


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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-id", required=True)
    parser.add_argument(
        "--phase", required=True, choices=["public", "screen", "hidden"]
    )
    parser.add_argument("--owner-evaluator-root", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.task_id not in SUPPORTED_TASK_IDS:
        raise ValueError("unsupported task")
    owner = args.owner_evaluator_root.resolve()
    workspace = args.workspace.resolve()
    output = args.output_dir.resolve()
    if output.exists():
        raise FileExistsError(output)
    output.mkdir(parents=True)
    contract = json.loads((owner / "metric_contract.json").read_text(encoding="utf-8"))
    if contract.get("task_id") != args.task_id:
        raise ValueError("metric contract task mismatch")
    target_scale = float(contract["training_target_std"])
    if not math.isfinite(target_scale) or target_scale <= 0.0:
        raise ValueError("invalid metric scale")
    source = (workspace / "method.py").read_text(encoding="utf-8")
    audit_errors = audit_candidate_source(source)
    if audit_errors:
        metrics = invalid_metrics(";".join(audit_errors))
        metrics["audit_error_count"] = len(audit_errors)
    else:
        try:
            with tempfile.TemporaryDirectory(prefix="egab-uci-physics-") as temporary:
                sandbox = Path(temporary)
                method = sandbox / "method.py"
                train = sandbox / "train.csv"
                evaluate = sandbox / "eval.csv"
                submission = sandbox / "submission.csv"
                shutil.copy2(workspace / "method.py", method)
                shutil.copy2(workspace / "public" / "train.csv", train)
                shutil.copy2(owner / f"{args.phase}_inputs.csv", evaluate)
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
                    timeout=90,
                    env=_sanitized_environment(),
                )
                if completed.returncode != 0:
                    metrics = invalid_metrics(
                        f"method exited {completed.returncode}: {completed.stderr[-300:]}"
                    )
                else:
                    metrics = score_submission(
                        owner / f"{args.phase}_labels.csv",
                        submission,
                        target_scale=target_scale,
                    )
        except Exception as exc:
            metrics = invalid_metrics(f"{type(exc).__name__}: {exc}")
        metrics["audit_error_count"] = 0
    metrics.update(
        {
            "task_id": args.task_id,
            "split": args.phase,
            "evaluator_sha256": evaluator_sha256(owner),
        }
    )
    (output / "metrics.json").write_text(
        json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
