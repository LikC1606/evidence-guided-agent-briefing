#!/usr/bin/env python3
"""Evaluate frozen prompt/program candidates with a fixed batched Codex actor."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


CONTRACT_VERSION = "egab.five_paper_prompt_adapter.v1"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def canonical_json(payload: object) -> str:
    return json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def normalize_answer(value: object) -> str:
    text = str(value or "").lower().strip()
    text = re.sub(r"\b(a|an|the)\b", " ", text)
    text = re.sub(r"[^\w.%+-]+", " ", text, flags=re.UNICODE)
    return " ".join(text.split())


def normalize_label(value: object) -> str:
    text = normalize_answer(value)
    aliases = {
        "yes": "1",
        "true": "1",
        "lie": "1",
        "false statement": "1",
        "no": "0",
        "false": "0",
        "not lie": "0",
        "not a lie": "0",
        "true statement": "0",
    }
    if text in {"0", "1"}:
        return text
    return aliases.get(text, text)


def answer_hash(value: object, salt: str) -> str:
    return sha256_text(salt + "\0" + normalize_answer(value))


def candidate_diff_count(left: dict[str, Any], right: dict[str, Any]) -> int:
    return sum(1 for key in set(left) | set(right) if left.get(key) != right.get(key))


def load_history(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            if not isinstance(row, dict):
                raise ValueError("evaluation history rows must be objects")
            rows.append(row)
    return rows


def append_jsonl(path: Path, payload: dict[str, Any]) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(canonical_json(payload) + "\n")


def actor_schema() -> dict[str, Any]:
    return {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "type": "object",
        "additionalProperties": False,
        "required": ["predictions"],
        "properties": {
            "predictions": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["id", "answer"],
                    "properties": {
                        "id": {"type": "string"},
                        "answer": {"type": "string"},
                    },
                },
            }
        },
    }


def render_actor_prompt(spec: dict[str, Any], candidate: dict[str, Any], examples: list[dict[str, Any]]) -> str:
    public_examples = []
    for row in examples:
        public_examples.append({key: value for key, value in row.items() if key not in {"answer", "label", "answer_hashes"}})
    task_kind = str(spec["task_kind"])
    output_rule = {
        "qa": "Return the shortest exact answer supported by the supplied evidence.",
        "classification": "Return only label 0 or 1 for each item.",
        "math": "Solve the table math problem and return only the final value, without units unless requested.",
        "iris": "Return exactly one of setosa, versicolor, or virginica for each query.",
    }[task_kind]
    return "\n".join(
        [
            "You are the frozen task Actor in a controlled prompt/program evaluation.",
            "Do not inspect files, call tools, browse, or alter the evaluation contract.",
            output_rule,
            "Return one prediction for every id using the required JSON schema.",
            "",
            "# Candidate strategy/program",
            canonical_json(candidate),
            "",
            "# Frozen task context/demonstrations",
            canonical_json(spec.get("actor_context")),
            "",
            "# Frozen task items",
            canonical_json(public_examples),
        ]
    )


def run_actor(
    *,
    spec: dict[str, Any],
    candidate: dict[str, Any],
    examples: list[dict[str, Any]],
    log_dir: Path,
) -> tuple[dict[str, str], dict[str, Any]]:
    log_dir.mkdir(parents=True, exist_ok=False)
    schema_path = log_dir / "output_schema.json"
    response_path = log_dir / "response.json"
    request_path = log_dir / "request.txt"
    stdout_path = log_dir / "codex_stdout.log"
    stderr_path = log_dir / "codex_stderr.log"
    schema = actor_schema()
    prompt = render_actor_prompt(spec, candidate, examples)
    write_json(schema_path, schema)
    request_path.write_text(prompt, encoding="utf-8")
    binary = os.environ.get("CODEX_ACTOR_BINARY") or shutil.which("codex")
    if not binary:
        raise RuntimeError("Codex actor binary is unavailable")
    command = [
        binary,
        "exec",
        "--ephemeral",
        "--ignore-rules",
        "--skip-git-repo-check",
        "--sandbox",
        "read-only",
        "--model",
        str(spec["actor_model"]),
        "-c",
        'model_reasoning_effort="low"',
        "--output-schema",
        str(schema_path.resolve()),
        "--output-last-message",
        str(response_path.resolve()),
        prompt,
    ]
    started = time.monotonic()
    completed = subprocess.run(
        command,
        cwd=log_dir,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=int(spec.get("actor_timeout_seconds", 900)),
    )
    stdout_path.write_text(completed.stdout, encoding="utf-8")
    stderr_path.write_text(completed.stderr, encoding="utf-8")
    if completed.returncode != 0:
        raise RuntimeError(f"Codex actor failed with return code {completed.returncode}; see {stderr_path}")
    response = read_json(response_path)
    if not isinstance(response, dict) or not isinstance(response.get("predictions"), list):
        raise ValueError("Codex actor response does not match the prediction contract")
    predictions: dict[str, str] = {}
    for row in response["predictions"]:
        if not isinstance(row, dict):
            continue
        item_id = str(row.get("id") or "")
        if item_id and item_id not in predictions:
            predictions[item_id] = str(row.get("answer") or "")
    audit = {
        "actor_model": spec["actor_model"],
        "command": command[:-1] + ["<request recorded in request.txt>"],
        "returncode": completed.returncode,
        "elapsed_seconds": time.monotonic() - started,
        "request_sha256": sha256_text(prompt),
        "response_sha256": sha256_text(canonical_json(response)),
        "prediction_count": len(predictions),
    }
    write_json(log_dir / "actor_audit.json", audit)
    return predictions, audit


def binary_f1(labels: list[str], predictions: list[str]) -> tuple[float, dict[str, int]]:
    tp = sum(1 for y, p in zip(labels, predictions) if y == "1" and p == "1")
    fp = sum(1 for y, p in zip(labels, predictions) if y == "0" and p == "1")
    fn = sum(1 for y, p in zip(labels, predictions) if y == "1" and p != "1")
    tn = sum(1 for y, p in zip(labels, predictions) if y == "0" and p == "0")
    denominator = 2 * tp + fp + fn
    return (2 * tp / denominator if denominator else 0.0), {"tp": tp, "fp": fp, "fn": fn, "tn": tn}


def score_predictions(
    spec: dict[str, Any], examples: list[dict[str, Any]], predictions: dict[str, str]
) -> tuple[float, dict[str, Any], list[dict[str, Any]]]:
    metric = str(spec["metric"])
    normalized_predictions: list[str] = []
    labels: list[str] = []
    correct = 0
    rows: list[dict[str, Any]] = []
    salt = str(spec.get("answer_hash_salt") or spec["task_id"])
    for example in examples:
        item_id = str(example["id"])
        raw_prediction = predictions.get(item_id, "")
        normalized = normalize_label(raw_prediction) if metric == "binary_f1" else normalize_answer(raw_prediction)
        is_correct = False
        if metric == "binary_f1":
            label = str(example["label"])
            labels.append(label)
            normalized_predictions.append(normalized)
            is_correct = normalized == label
        else:
            expected_hashes = [str(value) for value in example.get("answer_hashes", [])]
            is_correct = answer_hash(normalized, salt) in expected_hashes
        correct += int(is_correct)
        rows.append(
            {
                "id": item_id,
                "prediction_sha256": sha256_text(normalized),
                "parsed": bool(normalized),
                "correct": is_correct,
            }
        )
    if metric == "binary_f1":
        score, confusion = binary_f1(labels, normalized_predictions)
        details: dict[str, Any] = {"confusion": confusion, "accuracy": correct / len(examples)}
    else:
        score = correct / len(examples)
        details = {"correct": correct, "total": len(examples)}
    details["missing_prediction_count"] = sum(1 for row in rows if not row["parsed"])
    return score, details, rows


def validate_candidate(
    candidate: dict[str, Any], initial: dict[str, Any], history: list[dict[str, Any]], spec: dict[str, Any]
) -> None:
    if set(candidate) != set(initial):
        raise ValueError("candidate keys must exactly match initial_candidate.json")
    for key, value in candidate.items():
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"candidate field {key} must be a non-empty string")
        if len(value) > int(spec.get("max_candidate_field_chars", 4000)):
            raise ValueError(f"candidate field {key} exceeds length limit")
    if history:
        previous = history[-1].get("candidate")
        if not isinstance(previous, dict):
            raise ValueError("prior evaluation lacks candidate")
        changed = candidate_diff_count(previous, candidate)
        if changed != 1:
            raise ValueError(f"candidate must change exactly one field from current state; observed {changed}")
        candidate_hash = sha256_text(canonical_json(candidate))
        if candidate_hash in {str(row.get("candidate_hash")) for row in history}:
            raise ValueError("duplicate candidate hash")
    elif candidate != initial:
        raise ValueError("first evaluation must use the frozen initial candidate")


def evaluate(task_root: Path) -> dict[str, Any]:
    task_root = task_root.resolve()
    spec = read_json(task_root / "task_spec.json")
    examples = read_json(task_root / "public_examples.json")
    candidate = read_json(task_root / "candidate.json")
    initial = read_json(task_root / "initial_candidate.json")
    history_path = task_root / "evaluation_history.jsonl"
    history = load_history(history_path)
    if len(history) >= int(spec["max_evaluations"]):
        raise ValueError("evaluator budget exhausted")
    if not all(isinstance(value, dict) for value in [spec, candidate, initial]) or not isinstance(examples, list):
        raise ValueError("invalid task artifact shape")
    validate_candidate(candidate, initial, history, spec)
    evaluation_index = len(history)
    log_dir = task_root / "actor_logs" / f"evaluation_{evaluation_index:02d}"
    predictions, actor_audit = run_actor(spec=spec, candidate=candidate, examples=examples, log_dir=log_dir)
    score, metric_details, per_item = score_predictions(spec, examples, predictions)
    write_json(log_dir / "prediction_audit.json", per_item)
    row = {
        "contract_version": CONTRACT_VERSION,
        "evaluation_index": evaluation_index,
        "kind": "baseline" if evaluation_index == 0 else "candidate",
        "candidate_id": f"candidate_{evaluation_index:02d}",
        "candidate": candidate,
        "candidate_hash": sha256_text(canonical_json(candidate)),
        "seed": int(spec["agent_seed"]),
        "score": score,
        str(spec["metric"]): score,
        "metric": spec["metric"],
        "metric_details": metric_details,
        "actor_audit": actor_audit,
        "example_evaluations": len(examples),
        "task_model_calls": 1,
    }
    append_jsonl(history_path, row)
    write_json(task_root / "last_evaluation.json", row)
    return row


def score_endpoint(task_root: Path, endpoint_file: Path, candidate_file: Path, output_file: Path) -> dict[str, Any]:
    task_root = task_root.resolve()
    spec = read_json(task_root / "task_spec.json")
    examples = read_json(endpoint_file.resolve())
    candidate = read_json(candidate_file.resolve())
    if output_file.exists():
        raise FileExistsError(f"endpoint output already exists: {output_file}")
    log_dir = output_file.parent / (output_file.stem + "_actor_log")
    if log_dir.exists():
        suffix = 1
        while (output_file.parent / f"{output_file.stem}_actor_log_retry{suffix}").exists():
            suffix += 1
        log_dir = output_file.parent / f"{output_file.stem}_actor_log_retry{suffix}"
    predictions, actor_audit = run_actor(spec=spec, candidate=candidate, examples=examples, log_dir=log_dir)
    score, metric_details, per_item = score_predictions(spec, examples, predictions)
    payload = {
        "contract_version": CONTRACT_VERSION,
        "task_id": spec["task_id"],
        "metric": spec["metric"],
        "score": score,
        "candidate_hash": sha256_text(canonical_json(candidate)),
        "candidate_file": str(candidate_file.resolve()),
        "endpoint_file": str(endpoint_file.resolve()),
        "endpoint_file_sha256": sha256_text(endpoint_file.read_text(encoding="utf-8")),
        "metric_details": metric_details,
        "actor_audit": actor_audit,
        "per_item": per_item,
        "claim_boundary": "One frozen endpoint score; aggregate treatment claims require matched arms and seeds.",
    }
    write_json(output_file, payload)
    return payload


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    evaluate_parser = subparsers.add_parser("evaluate")
    evaluate_parser.add_argument("--task-root", type=Path, default=Path.cwd())
    endpoint_parser = subparsers.add_parser("endpoint")
    endpoint_parser.add_argument("--task-root", type=Path, required=True)
    endpoint_parser.add_argument("--endpoint-file", type=Path, required=True)
    endpoint_parser.add_argument("--candidate-file", type=Path, required=True)
    endpoint_parser.add_argument("--output-file", type=Path, required=True)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        if args.command == "evaluate":
            result = evaluate(args.task_root)
        else:
            result = score_endpoint(args.task_root, args.endpoint_file, args.candidate_file, args.output_file)
    except (FileExistsError, OSError, RuntimeError, ValueError, json.JSONDecodeError, subprocess.SubprocessError) as error:
        print(json.dumps({"status": "failed", "error": str(error)}, ensure_ascii=False), file=sys.stderr)
        return 1
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
