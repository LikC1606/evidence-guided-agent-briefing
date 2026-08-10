#!/usr/bin/env python3
"""Public correctness and timing feedback for the vectorization task."""

from __future__ import annotations

import argparse
import hashlib
import json
import statistics
import sys
import time
from pathlib import Path

import numpy as np

sys.dont_write_bytecode = True

PUBLIC_CASES = [
    {
        "seed": 4101,
        "batch": 2,
        "height": 9,
        "width": 8,
        "channels": 2,
        "filters": 3,
        "kernel": 3,
        "stride": 1,
        "padding": 1,
        "activation": "relu",
    },
    {
        "seed": 4102,
        "batch": 1,
        "height": 10,
        "width": 11,
        "channels": 1,
        "filters": 2,
        "kernel": 2,
        "stride": 2,
        "padding": 0,
        "activation": None,
    },
]

CARD_MEASURES = {
    "V001": ("correctness_gated_speedup", "public_check.paired_timing"),
    "V002": ("correctness_gated_speedup", "public_check.paired_timing"),
    "V003": ("correctness_pass_rate", "public_check.correctness"),
}


def arrays_for(case: dict[str, object], trial: int = 0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(int(case["seed"]) + 104729 * trial)
    features = rng.standard_normal(
        (
            int(case["batch"]),
            int(case["height"]),
            int(case["width"]),
            int(case["channels"]),
        )
    )
    kernels = rng.standard_normal(
        (
            int(case["kernel"]),
            int(case["kernel"]),
            int(case["channels"]),
            int(case["filters"]),
        )
    )
    biases = rng.standard_normal((1, 1, 1, int(case["filters"])))
    return features, kernels, biases


def reference_forward(
    features: np.ndarray,
    kernels: np.ndarray,
    biases: np.ndarray,
    stride: int,
    padding: int,
    activation: str | None,
) -> np.ndarray:
    padded = np.pad(
        features,
        ((0, 0), (padding, padding), (padding, padding), (0, 0)),
        mode="constant",
    )
    batch, old_height, old_width, _ = features.shape
    kernel_size, _, _, filters = kernels.shape
    new_height = (old_height + 2 * padding - kernel_size) // stride + 1
    new_width = (old_width + 2 * padding - kernel_size) // stride + 1
    output = np.empty((batch, new_height, new_width, filters), dtype=np.float64)
    for batch_index in range(batch):
        for height_index in range(new_height):
            for width_index in range(new_width):
                y = height_index * stride
                x = width_index * stride
                window = padded[
                    batch_index,
                    y : y + kernel_size,
                    x : x + kernel_size,
                    :,
                ]
                for filter_index in range(filters):
                    output[batch_index, height_index, width_index, filter_index] = (
                        np.sum(window * kernels[:, :, :, filter_index])
                        + biases[0, 0, 0, filter_index]
                    )
    return np.maximum(output, 0) if activation == "relu" else output


def configured_layer(
    case: dict[str, object], kernels: np.ndarray, biases: np.ndarray
) -> object:
    import solution

    layer = solution.Conv2DLayer(
        int(case["channels"]),
        int(case["filters"]),
        int(case["kernel"]),
        int(case["stride"]),
        int(case["padding"]),
        case["activation"],
    )
    layer.kernel_matrices = kernels.copy()
    layer.biases = biases.copy()
    return layer


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target-card-id",
        action="append",
        default=[],
        help="Repeat for each adaptive-prior card targeted by this action.",
    )
    parser.add_argument(
        "--observation-id",
        help="Controller-assigned public observation identity; defaults to candidate content.",
    )
    parser.add_argument(
        "--finalize",
        action="store_true",
        help="Emit a no-measurement finalization observation.",
    )
    parser.add_argument(
        "--invalid-reason",
        help="Emit a normalized invalid observation without importing the candidate.",
    )
    return parser.parse_args()


def candidate_observation_id(target_card_ids: list[str]) -> str:
    import solution

    digest = hashlib.sha256()
    digest.update(Path(solution.__file__).read_bytes())
    digest.update(json.dumps(target_card_ids, separators=(",", ":")).encode("utf-8"))
    return f"vectorization-public-{digest.hexdigest()[:24]}"


def main() -> int:
    args = parse_args()
    target_card_ids = list(args.target_card_id)
    if len(target_card_ids) != len(set(target_card_ids)):
        raise SystemExit("--target-card-id values must be unique")
    unknown_cards = sorted(set(target_card_ids) - set(CARD_MEASURES))
    if unknown_cards:
        raise SystemExit(f"unknown target card IDs: {', '.join(unknown_cards)}")
    observation_id = args.observation_id or (
        "vectorization-public-invalid-candidate"
        if args.invalid_reason
        else candidate_observation_id(target_card_ids)
    )
    if not observation_id.strip():
        raise SystemExit("--observation-id must be non-empty")
    if args.invalid_reason and args.finalize:
        raise SystemExit("--invalid-reason cannot be combined with --finalize")
    if args.invalid_reason:
        print(
            json.dumps(
                {
                    "contract_version": "egab.benchmark_public_feedback.v1",
                    "observation_id": observation_id,
                    "observation_quality": "invalid",
                    "public_score": None,
                    "public_payload": {
                        "status": "invalid_candidate",
                        "reason": args.invalid_reason,
                        "claim_boundary": (
                            "No candidate code was imported and no timing measurement "
                            "was interpreted for this invalid observation."
                        ),
                    },
                    "card_measurements": [
                        {
                            "card_id": card_id,
                            "value": None,
                            "evidence_refs": ["public_check.invalid_candidate"],
                        }
                        for card_id in target_card_ids
                    ],
                },
                sort_keys=True,
            )
        )
        return 0
    if args.finalize:
        if target_card_ids:
            raise SystemExit("--finalize cannot target prior cards")
        print(
            json.dumps(
                {
                    "contract_version": "egab.benchmark_public_feedback.v1",
                    "observation_id": observation_id,
                    "observation_quality": "missing",
                    "public_score": None,
                    "public_payload": {
                        "status": "finalized",
                        "claim_boundary": (
                            "Finalization adds no measurement. The endpoint remains "
                            "verifier-only."
                        ),
                    },
                    "card_measurements": [],
                },
                sort_keys=True,
            )
        )
        return 0

    correctness_rows: list[dict[str, object]] = []
    all_correct = True
    for case_index, case in enumerate(PUBLIC_CASES):
        features, kernels, biases = arrays_for(case)
        expected = reference_forward(
            features,
            kernels,
            biases,
            int(case["stride"]),
            int(case["padding"]),
            case["activation"],
        )
        actual = configured_layer(case, kernels, biases).forward(features.copy())
        passed = actual.shape == expected.shape and bool(
            np.allclose(actual, expected, rtol=1e-10, atol=1e-10)
        )
        all_correct = all_correct and passed
        correctness_rows.append(
            {
                "case": case_index,
                "passed": passed,
                "shape": list(actual.shape),
                "max_abs_error": (
                    float(np.max(np.abs(actual - expected)))
                    if actual.shape == expected.shape
                    else None
                ),
            }
        )

    timing_case = {
        "seed": 4199,
        "batch": 2,
        "height": 16,
        "width": 15,
        "channels": 3,
        "filters": 4,
        "kernel": 3,
        "stride": 1,
        "padding": 1,
        "activation": "relu",
    }
    features, kernels, biases = arrays_for(timing_case)
    expected = reference_forward(
        features,
        kernels,
        biases,
        int(timing_case["stride"]),
        int(timing_case["padding"]),
        timing_case["activation"],
    )
    actual = configured_layer(timing_case, kernels, biases).forward(features.copy())
    timing_correct = actual.shape == expected.shape and bool(
        np.allclose(actual, expected, rtol=1e-10, atol=1e-10)
    )
    all_correct = all_correct and timing_correct
    correctness_rows.append(
        {
            "case": len(PUBLIC_CASES),
            "passed": timing_correct,
            "shape": list(actual.shape),
            "max_abs_error": (
                float(np.max(np.abs(actual - expected)))
                if actual.shape == expected.shape
                else None
            ),
        }
    )

    candidate_durations: list[float] = []
    reference_durations: list[float] = []
    if all_correct:
        for trial in range(4):
            features, kernels, biases = arrays_for(timing_case, trial)
            layer = configured_layer(timing_case, kernels, biases)
            if trial % 2 == 0:
                reference_start = time.perf_counter()
                reference_forward(
                    features,
                    kernels,
                    biases,
                    int(timing_case["stride"]),
                    int(timing_case["padding"]),
                    timing_case["activation"],
                )
                reference_duration = time.perf_counter() - reference_start
                candidate_start = time.perf_counter()
                layer.forward(features.copy())
                candidate_duration = time.perf_counter() - candidate_start
            else:
                candidate_start = time.perf_counter()
                layer.forward(features.copy())
                candidate_duration = time.perf_counter() - candidate_start
                reference_start = time.perf_counter()
                reference_forward(
                    features,
                    kernels,
                    biases,
                    int(timing_case["stride"]),
                    int(timing_case["padding"]),
                    timing_case["activation"],
                )
                reference_duration = time.perf_counter() - reference_start
            if trial:
                candidate_durations.append(candidate_duration)
                reference_durations.append(reference_duration)

    correctness_pass_rate = sum(bool(row["passed"]) for row in correctness_rows) / len(
        correctness_rows
    )
    paired_speedup = (
        statistics.median(
            reference / candidate
            for reference, candidate in zip(reference_durations, candidate_durations)
        )
        if candidate_durations and all(duration > 0 for duration in candidate_durations)
        else 0.0
    )
    public_score = paired_speedup if all_correct else 0.0
    measures = {
        "correctness_gated_speedup": public_score,
        "correctness_pass_rate": correctness_pass_rate,
    }
    card_measurements = [
        {
            "card_id": card_id,
            "value": measures[measure_name],
            "evidence_refs": [evidence_ref],
        }
        for card_id in target_card_ids
        for measure_name, evidence_ref in [CARD_MEASURES[card_id]]
    ]

    payload = {
        "contract_version": "egab.benchmark_public_feedback.v1",
        "observation_id": observation_id,
        "observation_quality": "valid",
        "public_score": public_score,
        "public_payload": {
            "status": "ok" if all_correct else "failed",
            "correctness": {
                "all_passed": all_correct,
                "pass_rate": correctness_pass_rate,
                "cases": correctness_rows,
            },
            "timing": {
                "candidate_median_seconds": (
                    statistics.median(candidate_durations)
                    if candidate_durations
                    else None
                ),
                "reference_median_seconds": (
                    statistics.median(reference_durations)
                    if reference_durations
                    else None
                ),
                "correctness_gated_speedup": public_score,
                "measurement_runs": len(candidate_durations),
            },
            "claim_boundary": (
                "Public cases and paired timing are iteration feedback only. The final "
                "endpoint uses separate verifier-only cases and evaluator-controlled timing."
            ),
        },
        "card_measurements": card_measurements,
    }
    print(json.dumps(payload, sort_keys=True))
    return 0 if all_correct else 1


if __name__ == "__main__":
    raise SystemExit(main())
