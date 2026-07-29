#!/usr/bin/env python3
"""Owner-only evaluator for anonymous UCI HAR inertial tasks."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, average_precision_score, roc_auc_score
from sklearn.preprocessing import label_binarize


SUPPORTED_TASK_IDS = {"anon-inertial-acc-v0", "anon-inertial-gyro-v0"}
CLASS_IDS = tuple(range(6))
EVALUATOR_FILES = (
    "launcher.py",
    "starter.py",
    "source_identity.json",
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
    "random",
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
    "body_acc_",
    "body_gyro_",
    "human activity recognition using smartphones",
    "http://",
    "https://",
    "owner_eval",
    "source_identity",
    "subject_test",
    "subject_train",
    "test_labels",
    "uci har",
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
    mains = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "main"
    ]
    if len(mains) != 1:
        errors.add("exactly_one_main_function_required")
    return sorted(errors)


def score_submission(labels_path: Path, submission_path: Path) -> dict[str, Any]:
    labels = pd.read_csv(labels_path)
    submission = pd.read_csv(submission_path)
    probability_columns = [f"p{class_id}" for class_id in CLASS_IDS]
    if list(submission.columns) != ["row_id", *probability_columns]:
        raise ValueError("submission columns must be row_id,p0,p1,p2,p3,p4,p5")
    if submission["row_id"].duplicated().any():
        raise ValueError("submission row IDs must be unique")
    merged = labels.merge(submission, on="row_id", how="left", validate="one_to_one")
    if len(merged) != len(labels) or merged[probability_columns].isna().any().any():
        raise ValueError("submission row IDs do not match the endpoint")
    probability = merged[probability_columns].to_numpy(dtype=float)
    if not np.isfinite(probability).all():
        raise ValueError("class probabilities must be finite")
    if (probability < -1e-9).any() or (probability > 1.0 + 1e-9).any():
        raise ValueError("class probabilities must be in [0,1]")
    if not np.allclose(probability.sum(axis=1), 1.0, atol=1e-6):
        raise ValueError("class probabilities must sum to one")
    target = merged["target"].to_numpy(dtype=int)
    if sorted(np.unique(target).tolist()) != list(CLASS_IDS):
        raise ValueError("endpoint must contain all six classes")
    binary_target = label_binarize(target, classes=list(CLASS_IDS))
    prediction = probability.argmax(axis=1)
    return {
        "status": "ok",
        "submission_valid": True,
        "correctness_rate": 1.0,
        "macro_roc_auc": float(
            roc_auc_score(
                target,
                probability,
                labels=list(CLASS_IDS),
                multi_class="ovr",
                average="macro",
            )
        ),
        "macro_average_precision": float(
            average_precision_score(binary_target, probability, average="macro")
        ),
        "accuracy": float(accuracy_score(target, prediction)),
        "row_count": len(merged),
        "class_counts": {
            str(class_id): int((target == class_id).sum()) for class_id in CLASS_IDS
        },
        "error": None,
    }


def invalid_metrics(error: str) -> dict[str, Any]:
    return {
        "status": "invalid_submission",
        "submission_valid": False,
        "correctness_rate": 0.0,
        "macro_roc_auc": 0.0,
        "macro_average_precision": 0.0,
        "accuracy": 0.0,
        "row_count": 0,
        "class_counts": {},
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
    parser.add_argument("--phase", required=True, choices=["smoke", "confirmatory"])
    parser.add_argument("--experiment-root", required=True)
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
    source = (workspace / "method.py").read_text(encoding="utf-8")
    audit_errors = audit_candidate_source(source)
    if audit_errors:
        metrics = invalid_metrics(";".join(audit_errors))
        metrics["audit_error_count"] = len(audit_errors)
    else:
        prefix = "validation" if args.phase == "smoke" else "test"
        try:
            with tempfile.TemporaryDirectory(prefix="egab-anon-inertial-") as temporary:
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
                    timeout=120,
                    env=_sanitized_environment(),
                )
                if completed.returncode != 0:
                    metrics = invalid_metrics(
                        f"method exited {completed.returncode}: {completed.stderr[-300:]}"
                    )
                else:
                    metrics = score_submission(
                        owner / f"{prefix}_labels.csv", submission
                    )
        except Exception as exc:
            metrics = invalid_metrics(f"{type(exc).__name__}: {exc}")
        metrics["audit_error_count"] = 0
    metrics.update(
        {
            "task_id": args.task_id,
            "split": "public" if args.phase == "smoke" else "hidden",
            "evaluator_sha256": evaluator_sha256(owner),
        }
    )
    feedback = {**metrics, "phase": args.phase, "round": 1}
    (output / "metrics.json").write_text(
        json.dumps(metrics, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    (output / "feedback.json").write_text(
        json.dumps(feedback, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
