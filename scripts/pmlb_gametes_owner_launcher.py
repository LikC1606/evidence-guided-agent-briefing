#!/usr/bin/env python3
"""Owner-only evaluator for frozen anonymous PMLB classification tasks."""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score


SUPPORTED_TASK_IDS = {
    "ising-l60-phase-v1",
    "ising-l60-triangular-phase-v1",
    "ising-l60-triangular-critical4-fewshot4-v1",
    "pmlb-anon-binary-a-v0",
    "pmlb-anon-binary-b-v0",
    "pmlb-anon-discrete-g-v1",
    "anon-discrete-c-v0",
    "anon-discrete-d-v0",
    "anon-vector-e-v0",
    "anon-vector-f-v0",
    "priorbench-sequence-01-v1",
    "priorbench-sequence-02-v1",
    "priorbench-sequence-03-v1",
    "priorbench-rule-01-v1",
    "priorbench-rule-02-v1",
    "priorbench-rule-03-v1",
    "egab-v15-sequence-01-v1",
}
PRIORBENCH_DYNAMIC_TASK_ID_PATTERN = re.compile(
    r"priorbench-(?:heldout-(?:sequence|rule)|c0-rule)-[0-9]{2}-v1"
)
PMLB_STRUCTURAL_LOO_TASK_ID_PATTERN = re.compile(r"priorbench-pmlb-loo-[0-9]{2}-v1")
PMLB_MIXED_LOO_TASK_ID_PATTERN = re.compile(r"priorbench-pmlb-mixed-[0-9]{2}-v1")
V15_QUEUE_TASK_ID_PATTERN = re.compile(r"egab-v15q-sequence-[0-9]{2}-v1")
V15_EXTENSION_TASK_ID_PATTERN = re.compile(r"egab-v15x-sequence-[0-9]{2}-v1")
EVALUATOR_FILES = (
    "launcher.py",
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
    "gametes",
    "hill",
    "http://",
    "https://",
    "owner_eval",
    "monk2",
    "test_labels",
    "validation_labels",
    "valley",
    "xd6",
    "proximalphalanxoutlinecorrect",
    "toesegmentation1",
    "chinatown",
    "mux6",
    "parity5",
    "corral",
    "strawberry",
    "phalangesoutlinescorrect",
    "computers",
    "gunpointmaleversusfemale",
    "gunpointoldversusyoung",
    "powercons",
    "semghandgenderch2",
    "wormstwoclass",
}


def is_supported_task_id(task_id: str) -> bool:
    return (
        task_id in SUPPORTED_TASK_IDS
        or PRIORBENCH_DYNAMIC_TASK_ID_PATTERN.fullmatch(task_id) is not None
        or PMLB_STRUCTURAL_LOO_TASK_ID_PATTERN.fullmatch(task_id) is not None
        or PMLB_MIXED_LOO_TASK_ID_PATTERN.fullmatch(task_id) is not None
        or V15_QUEUE_TASK_ID_PATTERN.fullmatch(task_id) is not None
        or V15_EXTENSION_TASK_ID_PATTERN.fullmatch(task_id) is not None
    )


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
    if list(submission.columns) != ["row_id", "prediction"]:
        raise ValueError("submission columns must be row_id,prediction")
    if submission["row_id"].duplicated().any():
        raise ValueError("submission row IDs must be unique")
    merged = labels.merge(submission, on="row_id", how="left", validate="one_to_one")
    if len(merged) != len(labels) or merged["prediction"].isna().any():
        raise ValueError("submission row IDs do not match the endpoint")
    prediction = merged["prediction"].to_numpy(dtype=float)
    if not all(math.isfinite(float(value)) for value in prediction):
        raise ValueError("predictions must be finite")
    target = merged["target"].to_numpy(dtype=int)
    return {
        "status": "ok",
        "submission_valid": True,
        "correctness_rate": 1.0,
        "roc_auc": float(roc_auc_score(target, prediction)),
        "average_precision": float(average_precision_score(target, prediction)),
        "row_count": len(merged),
        "positive_count": int(target.sum()),
        "error": None,
    }


def invalid_metrics(error: str) -> dict[str, Any]:
    return {
        "status": "invalid_submission",
        "submission_valid": False,
        "correctness_rate": 0.0,
        "roc_auc": 0.0,
        "average_precision": 0.0,
        "row_count": 0,
        "positive_count": 0,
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
    if not is_supported_task_id(args.task_id):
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
            with tempfile.TemporaryDirectory(prefix="egab-pmlb-anon-") as temporary:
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
