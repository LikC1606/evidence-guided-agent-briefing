#!/usr/bin/env python3
"""Score public calibration predictions with the frozen NPZ parser."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any
from zipfile import BadZipFile, ZipFile

import numpy as np


CLASS_COUNT = 10
MAX_ARCHIVE_BYTES = 8 * 1024 * 1024
MAX_MEMBER_BYTES = 4 * 1024 * 1024


def sha256_file(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""


def read_predictions(path: Path, expected: set[str]) -> tuple[dict[str, int | None], list[str]]:
    issues: list[str] = []
    predictions: dict[str, int | None] = {}
    if not path.is_file():
        return predictions, [f"missing file: {path}"]
    if path.stat().st_size > MAX_ARCHIVE_BYTES:
        return predictions, ["prediction archive exceeds the public size limit"]
    try:
        with ZipFile(path) as archive:
            names = archive.namelist()
            if set(names) != {"case_ids.npy", "probabilities.npy"} or len(names) != 2:
                return predictions, ["prediction archive must contain exactly case_ids and probabilities"]
            headers: dict[str, tuple[tuple[int, ...], np.dtype[Any]]] = {}
            for name in names:
                info = archive.getinfo(name)
                if info.file_size > MAX_MEMBER_BYTES:
                    return predictions, [f"{name} exceeds the public uncompressed size limit"]
                with archive.open(name) as handle:
                    version = np.lib.format.read_magic(handle)
                    shape, _fortran, dtype = np.lib.format._read_array_header(
                        handle, version
                    )
                headers[name] = (shape, dtype)
            case_shape, case_dtype = headers["case_ids.npy"]
            probability_shape, probability_dtype = headers["probabilities.npy"]
            if len(case_shape) != 1 or case_shape[0] > len(expected):
                return predictions, ["case_ids header has an invalid shape"]
            if case_dtype.kind not in {"U", "S"} or case_dtype.itemsize > 256:
                return predictions, ["case_ids header has an invalid dtype"]
            if probability_shape != (case_shape[0], CLASS_COUNT):
                return predictions, ["probabilities header has an invalid shape"]
            if probability_dtype.kind not in {"f", "i", "u"} or probability_dtype.itemsize > 8:
                return predictions, ["probabilities header has an invalid dtype"]
        with np.load(path, allow_pickle=False) as archive:
            case_ids = archive["case_ids"]
            probabilities = archive["probabilities"]
    except (BadZipFile, EOFError, KeyError, OSError, ValueError) as exc:
        return predictions, [f"cannot parse prediction archive: {type(exc).__name__}"]
    if case_ids.ndim != 1 or case_ids.dtype.kind not in {"U", "S"}:
        return predictions, ["case_ids must be a one-dimensional string array"]
    if probabilities.ndim != 2 or probabilities.shape != (len(case_ids), CLASS_COUNT):
        return predictions, ["probabilities must have shape (len(case_ids), 10)"]
    if probabilities.dtype.kind not in {"f", "i", "u"}:
        return predictions, ["probabilities must be numeric"]
    for index, raw_case_id in enumerate(case_ids.tolist()):
        case_id = raw_case_id.decode("utf-8") if isinstance(raw_case_id, bytes) else str(raw_case_id)
        if case_id not in expected:
            issues.append(f"row {index}: unknown case_id")
            continue
        if case_id in predictions:
            predictions[case_id] = None
            issues.append(f"row {index}: duplicate case_id")
            continue
        row = np.asarray(probabilities[index], dtype=np.float64)
        if (
            not np.all(np.isfinite(row))
            or np.any(row < 0.0)
            or np.any(row > 1.0)
            or not np.isclose(float(row.sum()), 1.0, atol=1e-4, rtol=0.0)
        ):
            predictions[case_id] = None
            issues.append(f"row {index}: invalid probability vector")
            continue
        predictions[case_id] = int(np.argmax(row))
    return predictions, issues


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    root = Path(__file__).resolve().parent
    parser.add_argument("--predictions", type=Path, default=root / "calibration_predictions.npz")
    parser.add_argument("--data", type=Path, default=root / "data" / "calibration.npz")
    args = parser.parse_args(argv)
    with np.load(args.data, allow_pickle=False) as archive:
        case_ids = [str(value) for value in archive["case_ids"].tolist()]
        labels = np.asarray(archive["labels"], dtype=np.int64)
    predictions, issues = read_predictions(args.predictions, set(case_ids))
    correct = sum(
        int(predictions.get(case_id) == int(label))
        for case_id, label in zip(case_ids, labels, strict=True)
    )
    valid = sum(value is not None for value in predictions.values())
    total = len(case_ids)
    payload: dict[str, Any] = {
        "contract_version": "egab.cifar10_public_check.v1",
        "status": "ok",
        "case_count": total,
        "valid_prediction_rows": valid,
        "missing_or_invalid_predictions": total - valid,
        "top1_accuracy": correct / total if total else 0.0,
        "prediction_issues": issues,
        "predictions_sha256": sha256_file(args.predictions),
        "claim_boundary": (
            "Calibration feedback is public task-native feedback only. Final evaluation "
            "uses disjoint verifier-only labels and remains outside the agent workspace."
        ),
    }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
