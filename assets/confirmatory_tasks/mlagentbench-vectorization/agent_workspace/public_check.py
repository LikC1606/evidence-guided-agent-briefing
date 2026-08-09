#!/usr/bin/env python3
"""Public correctness and timing feedback for the vectorization task."""

from __future__ import annotations

import json
import statistics
import sys
import time

import numpy as np

sys.dont_write_bytecode = True

import solution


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
) -> solution.Conv2DLayer:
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


def main() -> int:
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
    durations: list[float] = []
    if all_correct:
        for trial in range(4):
            features, kernels, biases = arrays_for(timing_case, trial)
            layer = configured_layer(timing_case, kernels, biases)
            start = time.perf_counter()
            layer.forward(features)
            duration = time.perf_counter() - start
            if trial:
                durations.append(duration)

    payload = {
        "status": "ok" if all_correct else "failed",
        "correctness": correctness_rows,
        "public_median_seconds": statistics.median(durations) if durations else None,
        "claim_boundary": (
            "Public cases are iteration feedback only. The final endpoint comes from "
            "separate verifier-only cases and evaluator-controlled timing."
        ),
    }
    print(json.dumps(payload, sort_keys=True))
    return 0 if all_correct else 1


if __name__ == "__main__":
    raise SystemExit(main())
