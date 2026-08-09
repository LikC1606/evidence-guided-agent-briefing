#!/usr/bin/env python3
"""Score public calibration predictions with the frozen strict parser."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import unicodedata
from pathlib import Path
from typing import Any


PREDICTION_FIELDS = {"case_id", "predicted_agent", "predicted_step"}
LABEL_FIELDS = {"case_id", "reference_agent", "reference_step"}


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
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError as exc:
            issues.append(f"line {line_number}: invalid JSON: {exc.msg}")
    return rows, issues


def sha256_file(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--predictions", type=Path, default=Path("calibration_predictions.jsonl"))
    parser.add_argument(
        "--labels",
        type=Path,
        default=Path(__file__).resolve().parent / "calibration" / "labels.jsonl",
    )
    args = parser.parse_args(argv)
    label_rows, label_issues = read_jsonl(args.labels)
    prediction_rows, prediction_issues = read_jsonl(args.predictions)

    labels: dict[str, tuple[str, str]] = {}
    for index, row in enumerate(label_rows):
        if not isinstance(row, dict) or set(row) != LABEL_FIELDS:
            label_issues.append(f"label row {index}: invalid fields")
            continue
        case_id = row.get("case_id")
        agent = normalize_agent(row.get("reference_agent"))
        step = normalize_step(row.get("reference_step"))
        if not isinstance(case_id, str) or not case_id or not agent or not step:
            label_issues.append(f"label row {index}: invalid values")
            continue
        if case_id in labels:
            label_issues.append(f"label row {index}: duplicate case_id")
            continue
        labels[case_id] = (agent, step)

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

    agent_correct = 0
    step_correct = 0
    joint_correct = 0
    for case_id, (reference_agent, reference_step) in labels.items():
        prediction = predictions.get(case_id)
        predicted_agent, predicted_step = prediction or ("", "")
        agent_match = predicted_agent == reference_agent
        step_match = predicted_step == reference_step
        agent_correct += int(agent_match)
        step_correct += int(step_match)
        joint_correct += int(agent_match and step_match)
    total = len(labels)
    structurally_valid = not label_issues and total > 0
    payload = {
        "contract_version": "egab.whoandwhen_public_check.v1",
        "status": "ok" if structurally_valid else "failed",
        "case_count": total,
        "prediction_coverage": len(
            [value for value in predictions.values() if value and all(value)]
        )
        / total
        if total
        else 0.0,
        "agent_accuracy": agent_correct / total if total else 0.0,
        "step_accuracy": step_correct / total if total else 0.0,
        "joint_accuracy": joint_correct / total if total else 0.0,
        "label_contract_issues": label_issues,
        "prediction_issues": prediction_issues,
        "predictions_sha256": sha256_file(args.predictions),
        "claim_boundary": (
            "Calibration feedback is public task-native feedback only. Final evaluation "
            "uses disjoint verifier-only labels and remains outside the agent workspace."
        ),
    }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if structurally_valid else 1


if __name__ == "__main__":
    raise SystemExit(main())
