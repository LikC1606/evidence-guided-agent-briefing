#!/usr/bin/env python3
"""Freeze two Yelp v4 confirmation samples without opening the endpoint."""

from __future__ import annotations

import argparse
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any

try:
    from scripts.materialize_prior_yelp_task import (
        read_json,
        read_jsonl,
        record_file,
        sha256_file,
        sha256_payload,
        write_json,
        write_jsonl,
    )
except ModuleNotFoundError:
    from materialize_prior_yelp_task import (
        read_json,
        read_jsonl,
        record_file,
        sha256_file,
        sha256_payload,
        write_json,
        write_jsonl,
    )


TASK_ID = "yelp-review-full-hardened-v4"
CONTRACT_VERSION = "egab.yelp_review_full_freeze.v4"
SAMPLE_VERSION = "egab.yelp_review_full_confirmation_sample.v1"
CONFIRMATION_EVALUATOR_VERSION = "egab.yelp_review_full_public_feedback.v2"
TRAIN_RANK_OFFSET = 52_500
TEST_RANK_OFFSET = 30_000


def _agent_file_hash(dataset_manifest: dict[str, Any], relative: str) -> str:
    matches = [
        row.get("sha256")
        for row in dataset_manifest.get("agent_data_files", [])
        if isinstance(row, dict) and row.get("path") == relative
    ]
    if len(matches) != 1 or not isinstance(matches[0], str):
        raise ValueError(f"dataset manifest lacks a unique hash for {relative}")
    return matches[0]


def _validate_reserve_rows(rows: list[dict[str, Any]], *, expected_count: int) -> None:
    if len(rows) != expected_count or expected_count < 10 or expected_count % 2:
        raise ValueError("Yelp v4 reserve must contain an even count of at least 10 rows")
    if any(set(row) != {"case_id", "text", "label", "source_index"} for row in rows):
        raise ValueError("Yelp v4 reserve row fields are invalid")
    case_ids = [row["case_id"] for row in rows]
    source_indices = [row["source_index"] for row in rows]
    if len(set(case_ids)) != len(case_ids) or len(set(source_indices)) != len(source_indices):
        raise ValueError("Yelp v4 reserve identities must be unique")


def freeze_confirmation_bundles(task_root: Path) -> dict[str, Any]:
    task_root = task_root.expanduser().resolve()
    base_manifest_path = task_root / "materialization_manifest.json"
    dataset_manifest_path = task_root / "verifier_bundle" / "dataset_manifest.json"
    reserve_path = task_root / "verifier_bundle" / "replication_reserve.jsonl"
    scorer_path = task_root / "calibration_bundle" / "public_check.py"
    freeze_path = task_root / "v4_freeze_manifest.json"
    confirmation_root = task_root / "confirmation_bundle"
    for path in (base_manifest_path, dataset_manifest_path, reserve_path, scorer_path):
        if not path.is_file():
            raise FileNotFoundError(f"required Yelp v4 freeze input not found: {path}")
    if freeze_path.exists() or confirmation_root.exists():
        raise FileExistsError("refusing to overwrite an existing Yelp v4 freeze")

    base_manifest = read_json(base_manifest_path)
    dataset_manifest = read_json(dataset_manifest_path)
    identity = base_manifest.get("task_identity", {})
    partition = base_manifest.get("partition", {})
    if base_manifest.get("status") != "ready" or identity.get("task_slug") != TASK_ID:
        raise ValueError("Yelp base materialization is not the requested ready v4 task")
    if (
        partition.get("train_rank_offset") != TRAIN_RANK_OFFSET
        or partition.get("test_rank_offset") != TEST_RANK_OFFSET
    ):
        raise ValueError("Yelp v4 rank offsets do not match the frozen fresh window")
    if base_manifest.get("source_provenance", {}).get("historical_outcomes_used") is not False:
        raise ValueError("Yelp v4 materialization must be outcome-blind")
    if sha256_file(reserve_path) != dataset_manifest.get("replication_reserve_sha256"):
        raise ValueError("Yelp v4 reserve hash does not match the dataset manifest")

    reserve_rows = read_jsonl(reserve_path)
    _validate_reserve_rows(
        reserve_rows, expected_count=int(partition.get("reserve_count") or 0)
    )
    half = len(reserve_rows) // 2
    sample_rows = (reserve_rows[:half], reserve_rows[half:])
    if set(row["source_index"] for row in sample_rows[0]) & set(
        row["source_index"] for row in sample_rows[1]
    ):
        raise ValueError("Yelp v4 confirmation samples overlap")

    staging = Path(
        tempfile.mkdtemp(prefix=".confirmation_bundle.staging-", dir=task_root)
    )
    samples: list[dict[str, Any]] = []
    try:
        for number, rows in enumerate(sample_rows, start=1):
            sample = staging / f"sample-{number}"
            data = sample / "data"
            data.mkdir(parents=True)
            cases_path = data / "calibration.jsonl"
            labels_path = sample / "calibration_labels.jsonl"
            predictions_path = sample / "calibration_predictions.jsonl"
            sample_scorer = sample / "public_check.py"
            cases = [{"case_id": row["case_id"], "text": row["text"]} for row in rows]
            labels = [
                {
                    "case_id": row["case_id"],
                    "label": row["label"],
                    "source_index": row["source_index"],
                }
                for row in rows
            ]
            write_jsonl(cases_path, cases)
            write_jsonl(labels_path, labels)
            predictions_path.write_text("", encoding="utf-8")
            shutil.copy2(scorer_path, sample_scorer)
            sample_scorer.chmod(sample_scorer.stat().st_mode | 0o111)
            scorer_manifest = {
                "contract_version": "egab.yelp_review_full_calibration_manifest.v1",
                "calibration_count": len(rows),
                "class_count": int(dataset_manifest["class_count"]),
                "max_prediction_bytes": 2_097_152,
                "max_prediction_line_bytes": 2_048,
                "agent_calibration_sha256": sha256_file(cases_path),
                "labels_sha256": sha256_file(labels_path),
                "scorer_sha256": sha256_file(sample_scorer),
                "feedback_boundary": "Harness-only paired confirmation feedback.",
            }
            write_json(sample / "manifest.json", scorer_manifest)
            identity_payload = {
                "contract_version": SAMPLE_VERSION,
                "task_id": TASK_ID,
                "evaluator_version": CONFIRMATION_EVALUATOR_VERSION,
                "sample_role": f"confirmation_{number}",
                "row_count": len(rows),
                "cases_sha256": sha256_file(cases_path),
                "labels_sha256": sha256_file(labels_path),
                "source_indices_hash": sha256_payload(
                    [row["source_index"] for row in rows]
                ),
            }
            split_manifest = {
                **identity_payload,
                "independent_sample_hash": sha256_payload(identity_payload),
                "class_counts": {
                    str(label): count
                    for label, count in sorted(Counter(row["label"] for row in rows).items())
                },
                "contains_endpoint_rows": False,
                "official_benchmark_result": False,
                "endpoint_opened": False,
            }
            if len(split_manifest["class_counts"]) != int(dataset_manifest["class_count"]):
                raise ValueError("Yelp v4 confirmation sample lacks class coverage")
            write_json(sample / "split_manifest.json", split_manifest)
            samples.append(
                {
                    **split_manifest,
                    "root": f"confirmation_bundle/sample-{number}",
                }
            )
        os.replace(staging, confirmation_root)
    finally:
        if staging.exists():
            shutil.rmtree(staging)

    endpoint_cases_hash = _agent_file_hash(
        dataset_manifest, "data/evaluation.jsonl"
    )
    freeze = {
        "contract_version": CONTRACT_VERSION,
        "status": "frozen_before_model_outcomes",
        "task_id": TASK_ID,
        "base_materialization_manifest_hash": sha256_file(base_manifest_path),
        "dataset_manifest_hash": sha256_file(dataset_manifest_path),
        "rank_offsets": {
            "train": TRAIN_RANK_OFFSET,
            "test": TEST_RANK_OFFSET,
        },
        "public_exploration": {
            "row_count": int(partition["calibration_count"]),
            "cases_sha256": _agent_file_hash(
                dataset_manifest, "data/calibration.jsonl"
            ),
        },
        "confirmation_samples": samples,
        "sealed_endpoint_reference": {
            "row_count": int(partition["evaluation_count"]),
            "cases_sha256": endpoint_cases_hash,
            "labels_sha256": dataset_manifest["evaluation_labels_sha256"],
            "endpoint_opened": False,
        },
        "confirmation_agent_visible": False,
        "model_evaluations": 0,
        "endpoint_opened": False,
    }
    write_json(freeze_path, freeze)
    return freeze


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-root", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        payload = freeze_confirmation_bundles(args.task_root)
    except (FileExistsError, FileNotFoundError, OSError, ValueError) as exc:
        print(json.dumps({"status": "failed", "errors": [str(exc)]}, sort_keys=True))
        return 1
    print(
        json.dumps(
            {
                "status": payload["status"],
                "task_id": payload["task_id"],
                "confirmation_rows": [
                    row["row_count"] for row in payload["confirmation_samples"]
                ],
                "model_evaluations": payload["model_evaluations"],
                "endpoint_opened": payload["endpoint_opened"],
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
