#!/usr/bin/env python3
"""Strict verifier-only evaluator for the hardened Who&When task."""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import re
import sys
import unicodedata
from pathlib import Path
from typing import Any


REPORT_VERSION = "egab.whoandwhen_endpoint_report.v1"
MANIFEST_VERSION = "egab.whoandwhen_dataset_manifest.v1"
ENVIRONMENT_VERSION = "egab.whoandwhen_environment.v1"
LABEL_FIELDS = {"case_id", "mistake_agent", "mistake_step", "source_sha256"}
PREDICTION_FIELDS = {"case_id", "predicted_agent", "predicted_step"}


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def sha256_file(path: Path) -> str:
    if not path.is_file():
        return ""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def normalize_agent(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(unicodedata.normalize("NFKC", value).split()).casefold()


def normalize_step(value: Any) -> str:
    if isinstance(value, bool):
        return ""
    if isinstance(value, int):
        return str(value) if value >= 0 else ""
    if not isinstance(value, str):
        return ""
    text = unicodedata.normalize("NFKC", value).strip()
    return str(int(text)) if re.fullmatch(r"[0-9]+", text) else ""


def read_jsonl(path: Path) -> tuple[list[Any], list[str]]:
    rows: list[Any] = []
    issues: list[str] = []
    if not path.is_file():
        return rows, [f"missing file: {path}"]
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        return rows, [f"cannot read {path}: {exc}"]
    for line_number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            issues.append(f"line {line_number}: invalid JSON: {exc.msg}")
    return rows, issues


def validate_case(case: Any, config: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    visible_fields = set(config["visible_case_fields"])
    history_fields = set(config["visible_history_fields"])
    prohibited = set(config["prohibited_agent_view_fields"])
    if not isinstance(case, dict) or set(case) != visible_fields:
        return ["case fields do not match the frozen visible-field contract"]
    if set(case) & prohibited:
        errors.append("case contains prohibited agent-view fields")
    if not isinstance(case.get("case_id"), str) or not case["case_id"]:
        errors.append("case_id must be non-empty")
    for field in ["source_kind", "question", "ground_truth"]:
        if not isinstance(case.get(field), str):
            errors.append(f"{field} must be a string")
    history = case.get("history")
    if not isinstance(history, list) or not history:
        errors.append("history must be a non-empty array")
        return errors
    for index, entry in enumerate(history):
        if not isinstance(entry, dict) or set(entry) != history_fields:
            errors.append(f"history[{index}] fields are invalid")
            continue
        if entry.get("step") != index:
            errors.append(f"history[{index}].step must equal its zero-based index")
        for field in ["name", "role", "content"]:
            if not isinstance(entry.get(field), str):
                errors.append(f"history[{index}].{field} must be a string")
    return errors


def base_report() -> dict[str, Any]:
    return {
        "contract_version": REPORT_VERSION,
        "status": "failed",
        "valid_endpoint": False,
        "endpoint_name": "joint_exact_failure_attribution_accuracy",
        "endpoint_value": None,
        "metric_direction": "higher",
        "agent_accuracy": None,
        "step_accuracy": None,
        "counts": {
            "evaluation_cases": 0,
            "valid_prediction_rows": 0,
            "missing_predictions": 0,
            "agent_correct": 0,
            "step_correct": 0,
            "joint_correct": 0,
        },
        "integrity_errors": [],
        "prediction_issues": [],
        "case_audit": [],
        "hashes": {},
        "claim_boundary": (
            "This task-native endpoint does not establish a treatment effect. "
            "Matched arm analysis and the frozen EGAB gates remain required."
        ),
    }


def evaluate(
    *,
    workspace: Path,
    predictions_path: Path,
    config_path: Path,
    labels_path: Path,
    manifest_path: Path,
    environment_path: Path,
) -> dict[str, Any]:
    report = base_report()
    integrity_errors: list[str] = report["integrity_errors"]
    try:
        config = read_json(config_path)
        manifest = read_json(manifest_path)
        environment = read_json(environment_path)
    except (OSError, json.JSONDecodeError) as exc:
        integrity_errors.append(f"cannot load verifier contract: {exc}")
        return report
    if config.get("contract_version") != "egab.whoandwhen_task_config.v1":
        integrity_errors.append("invalid task config contract")
    if manifest.get("contract_version") != MANIFEST_VERSION:
        integrity_errors.append("invalid dataset manifest contract")
    if environment.get("contract_version") != ENVIRONMENT_VERSION:
        integrity_errors.append("invalid environment lock contract")
    if environment.get("python_implementation") != platform.python_implementation():
        integrity_errors.append("python implementation differs from the frozen lock")
    if environment.get("python_version") != platform.python_version():
        integrity_errors.append("python version differs from the frozen lock")

    label_rows, label_issues = read_jsonl(labels_path)
    integrity_errors.extend(f"labels: {issue}" for issue in label_issues)
    if sha256_file(labels_path) != manifest.get("evaluation_labels_sha256"):
        integrity_errors.append("evaluation label hash mismatch")
    labels: dict[str, tuple[str, str]] = {}
    for index, row in enumerate(label_rows):
        if not isinstance(row, dict) or set(row) != LABEL_FIELDS:
            integrity_errors.append(f"label row {index}: invalid fields")
            continue
        case_id = row.get("case_id")
        agent = normalize_agent(row.get("mistake_agent"))
        step = normalize_step(row.get("mistake_step"))
        if not isinstance(case_id, str) or not case_id or not agent or not step:
            integrity_errors.append(f"label row {index}: invalid values")
            continue
        if case_id in labels:
            integrity_errors.append(f"label row {index}: duplicate case_id")
            continue
        labels[case_id] = (agent, step)

    case_records = manifest.get("evaluation_cases")
    if not isinstance(case_records, list):
        integrity_errors.append("dataset manifest evaluation_cases must be an array")
        case_records = []
    cases: dict[str, dict[str, Any]] = {}
    for index, record in enumerate(case_records):
        if not isinstance(record, dict):
            integrity_errors.append(f"case manifest row {index}: invalid object")
            continue
        case_id = record.get("case_id")
        relative_path = record.get("path")
        if not isinstance(case_id, str) or not isinstance(relative_path, str):
            integrity_errors.append(f"case manifest row {index}: invalid identity")
            continue
        case_path = (workspace / relative_path).resolve()
        if workspace not in case_path.parents:
            integrity_errors.append(f"case {case_id}: path escapes workspace")
            continue
        if sha256_file(case_path) != record.get("sha256"):
            integrity_errors.append(f"case {case_id}: hash mismatch")
            continue
        try:
            case = read_json(case_path)
        except (OSError, json.JSONDecodeError) as exc:
            integrity_errors.append(f"case {case_id}: cannot load: {exc}")
            continue
        case_errors = validate_case(case, config)
        integrity_errors.extend(f"case {case_id}: {error}" for error in case_errors)
        if case.get("case_id") != case_id:
            integrity_errors.append(f"case {case_id}: manifest identity mismatch")
        if not case_errors and case.get("case_id") == case_id:
            cases[case_id] = case

    if set(cases) != set(labels):
        integrity_errors.append("evaluation case IDs do not exactly match label IDs")
    if len(labels) != int(config.get("evaluation_case_count", -1)):
        integrity_errors.append("evaluation label count differs from task config")
    for case_id, (agent, step) in labels.items():
        case = cases.get(case_id)
        if case is None:
            continue
        step_index = int(step)
        history = case["history"]
        if step_index >= len(history):
            integrity_errors.append(f"case {case_id}: label step is outside history")
        elif normalize_agent(history[step_index]["name"]) != agent:
            integrity_errors.append(f"case {case_id}: label agent does not match labeled step")

    prediction_rows, prediction_issues = read_jsonl(predictions_path)
    predictions: dict[str, tuple[str, str] | None] = {}
    for index, row in enumerate(prediction_rows):
        if not isinstance(row, dict) or set(row) != PREDICTION_FIELDS:
            prediction_issues.append(f"prediction row {index}: invalid fields")
            continue
        case_id = row.get("case_id")
        if not isinstance(case_id, str) or case_id not in labels:
            prediction_issues.append(f"prediction row {index}: unknown case_id")
            continue
        if case_id in predictions:
            predictions[case_id] = None
            prediction_issues.append(f"prediction row {index}: duplicate case_id")
            continue
        predictions[case_id] = (
            normalize_agent(row.get("predicted_agent")),
            normalize_step(row.get("predicted_step")),
        )
    report["prediction_issues"] = prediction_issues
    report["hashes"] = {
        "predictions_sha256": sha256_file(predictions_path),
        "evaluation_labels_sha256": sha256_file(labels_path),
        "dataset_manifest_sha256": sha256_file(manifest_path),
        "config_sha256": sha256_file(config_path),
        "environment_lock_sha256": sha256_file(environment_path),
        "evaluator_sha256": sha256_file(Path(__file__).resolve()),
    }
    if integrity_errors:
        return report

    agent_correct = 0
    step_correct = 0
    joint_correct = 0
    missing = 0
    case_audit: list[dict[str, Any]] = []
    for case_id in sorted(labels):
        reference_agent, reference_step = labels[case_id]
        prediction = predictions.get(case_id)
        predicted_agent, predicted_step = prediction or ("", "")
        if not predicted_agent or not predicted_step:
            missing += 1
        agent_match = predicted_agent == reference_agent
        step_match = predicted_step == reference_step
        agent_correct += int(agent_match)
        step_correct += int(step_match)
        joint_correct += int(agent_match and step_match)
        case_audit.append(
            {
                "case_id": case_id,
                "prediction_present": bool(predicted_agent and predicted_step),
                "agent_correct": agent_match,
                "step_correct": step_match,
                "joint_correct": agent_match and step_match,
            }
        )
    total = len(labels)
    report.update(
        {
            "status": "ok",
            "valid_endpoint": True,
            "endpoint_value": joint_correct / total,
            "agent_accuracy": agent_correct / total,
            "step_accuracy": step_correct / total,
            "counts": {
                "evaluation_cases": total,
                "valid_prediction_rows": len(
                    [value for value in predictions.values() if value and all(value)]
                ),
                "missing_predictions": missing,
                "agent_correct": agent_correct,
                "step_correct": step_correct,
                "joint_correct": joint_correct,
            },
            "case_audit": case_audit,
        }
    )
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    bundle = Path(__file__).resolve().parent
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--predictions", type=Path)
    parser.add_argument("--config", type=Path, default=bundle / "config.json")
    parser.add_argument("--labels", type=Path, default=bundle / "evaluation_labels.jsonl")
    parser.add_argument("--dataset-manifest", type=Path, default=bundle / "dataset_manifest.json")
    parser.add_argument("--environment-lock", type=Path, default=bundle / "environment_lock.json")
    parser.add_argument("--output", type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    workspace = args.workspace.expanduser().resolve()
    predictions = (
        args.predictions.expanduser().resolve()
        if args.predictions
        else workspace / "predictions.jsonl"
    )
    payload = evaluate(
        workspace=workspace,
        predictions_path=predictions,
        config_path=args.config.expanduser().resolve(),
        labels_path=args.labels.expanduser().resolve(),
        manifest_path=args.dataset_manifest.expanduser().resolve(),
        environment_path=args.environment_lock.expanduser().resolve(),
    )
    if args.output:
        write_json(args.output.expanduser().resolve(), payload)
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
