#!/usr/bin/env python3
"""Calibrate a non-affine stress-response prior on frozen MatSci tasks."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from typing import Any

import h5py
import numpy as np

if __package__ in {None, ""}:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.prior_usability_gate import calibrate_binary_visible_proxy
from scripts.task_prior_contracts import atomic_write_json


PROPERTY_ID = "P_stress_response_is_ood_nonaffine"
CALIBRATION_CONTRACT = "egab.llm_srbench_matsci_calibration.v2"
DATASET_GROUP = "lsr_synth/matsci"
OOD_NMSE_THRESHOLD = 0.05
VISIBLE_GAIN_THRESHOLD = 0.25
SPLIT_SEED = 1606
AGENT_TRAIN_LIMIT = 384
PUBLIC_VALIDATION_LIMIT = 128


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _affine_interaction_nmse(train: np.ndarray, ood: np.ndarray) -> float:
    """Fit span{1, epsilon, T, epsilon*T} and score official OOD NMSE."""

    if train.ndim != 2 or ood.ndim != 2 or train.shape[1] != 3 or ood.shape[1] != 3:
        raise ValueError("MatSci arrays must have columns [sigma, epsilon, T]")
    if len(train) < 5 or len(ood) < 2:
        raise ValueError("MatSci calibration requires non-empty train and OOD support")
    train_x = np.asarray(train[:, 1:], dtype=np.float64)
    ood_x = np.asarray(ood[:, 1:], dtype=np.float64)
    center = np.mean(train_x, axis=0)
    scale = np.std(train_x, axis=0)
    if not np.all(np.isfinite(scale)) or np.any(scale <= 0.0):
        raise ValueError("MatSci calibration inputs must have finite nonzero scale")
    train_z = (train_x - center) / scale
    ood_z = (ood_x - center) / scale

    def design(values: np.ndarray) -> np.ndarray:
        return np.column_stack(
            [
                np.ones(len(values), dtype=np.float64),
                values[:, 0],
                values[:, 1],
                values[:, 0] * values[:, 1],
            ]
        )

    coefficients, *_ = np.linalg.lstsq(
        design(train_z), np.asarray(train[:, 0], dtype=np.float64), rcond=None
    )
    expected = np.asarray(ood[:, 0], dtype=np.float64)
    predicted = design(ood_z) @ coefficients
    denominator = float(np.sum((expected - float(np.mean(expected))) ** 2))
    if denominator <= 0.0 or not math.isfinite(denominator):
        raise ValueError("MatSci OOD target variance must be finite and positive")
    nmse = float(np.sum((expected - predicted) ** 2) / denominator)
    if not math.isfinite(nmse):
        raise ValueError("MatSci OOD NMSE must be finite")
    return nmse


def _response_surface_design(values: np.ndarray, degree: int) -> np.ndarray:
    epsilon = values[:, 0]
    temperature = values[:, 1]
    columns = [
        np.ones(len(values), dtype=np.float64),
        epsilon,
        temperature,
        epsilon * temperature,
    ]
    if degree >= 2:
        columns.extend([epsilon**2, temperature**2])
    if degree >= 3:
        columns.extend(
            [
                epsilon**3,
                temperature**3,
                epsilon**2 * temperature,
                epsilon * temperature**2,
            ]
        )
    return np.column_stack(columns)


def _nmse(expected: np.ndarray, predicted: np.ndarray) -> float:
    denominator = float(np.sum((expected - float(np.mean(expected))) ** 2))
    if denominator <= 0.0 or not math.isfinite(denominator):
        raise ValueError("MatSci visible validation variance must be finite and positive")
    value = float(np.sum((expected - predicted) ** 2) / denominator)
    if not math.isfinite(value):
        raise ValueError("MatSci visible validation NMSE must be finite")
    return value


def _agent_visible_support_edge_gain(train: np.ndarray) -> dict[str, float]:
    """Replay the task-start rows and score an agent-visible non-affinity proxy."""

    if train.ndim != 2 or train.shape[1] != 3:
        raise ValueError("MatSci arrays must have columns [sigma, epsilon, T]")
    row_count = len(train)
    validation_count = min(PUBLIC_VALIDATION_LIMIT, max(1, row_count // 5))
    train_count = min(AGENT_TRAIN_LIMIT, row_count - validation_count)
    order = np.argsort(train[:, 1], kind="stable")
    eligible = order[:-validation_count]
    rng = np.random.default_rng(SPLIT_SEED)
    visible = np.asarray(
        train[rng.permutation(eligible)[:train_count]], dtype=np.float64
    )

    visible_order = np.argsort(visible[:, 1], kind="stable")
    edge_count = max(1, len(visible_order) // 5)
    fit_indices = visible_order[:-edge_count]
    validation_indices = visible_order[-edge_count:]
    fit_x = visible[fit_indices, 1:]
    validation_x = visible[validation_indices, 1:]
    center = np.mean(fit_x, axis=0)
    scale = np.std(fit_x, axis=0)
    if not np.all(np.isfinite(scale)) or np.any(scale <= 0.0):
        raise ValueError("MatSci visible inputs must have finite nonzero scale")
    fit_z = (fit_x - center) / scale
    validation_z = (validation_x - center) / scale
    fit_y = visible[fit_indices, 0]
    validation_y = visible[validation_indices, 0]

    scores: dict[int, float] = {}
    for degree in (1, 2, 3):
        coefficients, *_ = np.linalg.lstsq(
            _response_surface_design(fit_z, degree), fit_y, rcond=None
        )
        prediction = _response_surface_design(validation_z, degree) @ coefficients
        scores[degree] = _nmse(validation_y, prediction)
    best_nonaffine = min(scores[2], scores[3])
    gain = math.log10(max(scores[1], 1.0e-300)) - math.log10(
        max(best_nonaffine, 1.0e-300)
    )
    return {
        "affine_interaction_nmse": scores[1],
        "quadratic_response_surface_nmse": scores[2],
        "cubic_response_surface_nmse": scores[3],
        "best_nonaffine_log10_nmse_gain": gain,
    }


def calibrate(*, split_contract: Path, samples: Path) -> dict[str, Any]:
    split_path = split_contract.expanduser().resolve()
    samples_path = samples.expanduser().resolve()
    contract = json.loads(split_path.read_text(encoding="utf-8"))
    if contract.get("status") != "frozen_before_formula_inspection":
        raise ValueError("domain split was not frozen before formula inspection")
    split = contract.get("split", {}).get("matsci", {})
    calibration_ids = list(split.get("calibration", []))
    development_ids = set(split.get("development", []))
    confirmatory_ids = set(split.get("confirmatory", []))
    if len(calibration_ids) < 5 or len(set(calibration_ids)) != len(calibration_ids):
        raise ValueError("at least five unique calibration tasks are required")
    if set(calibration_ids) & (development_ids | confirmatory_ids):
        raise ValueError("calibration and target task IDs overlap")

    expected_sha = str(contract.get("benchmark", {}).get("dataset_sha256", "")).lower()
    actual_sha = _sha256(samples_path)
    if expected_sha and actual_sha != expected_sha:
        raise ValueError("dataset hash differs from the frozen split contract")

    cases: list[dict[str, Any]] = []
    with h5py.File(samples_path, "r") as archive:
        group = archive[DATASET_GROUP]
        for task_id in calibration_ids:
            if task_id not in group:
                raise KeyError(f"missing frozen calibration task: {task_id}")
            task = group[task_id]
            nmse = _affine_interaction_nmse(
                np.asarray(task["train"]), np.asarray(task["ood_test"])
            )
            visible = _agent_visible_support_edge_gain(np.asarray(task["train"]))
            cases.append(
                {
                    "case_index": len(cases) + 1,
                    "task_id_sha256": hashlib.sha256(task_id.encode("ascii")).hexdigest(),
                    "affine_interaction_ood_nmse": nmse,
                    "state": "true" if nmse > OOD_NMSE_THRESHOLD else "false",
                    "visible_proxy": visible,
                    "visible_proxy_state": (
                        "true"
                        if visible["best_nonaffine_log10_nmse_gain"]
                        > VISIBLE_GAIN_THRESHOLD
                        else "false"
                    ),
                }
            )

    successes = sum(row["state"] == "true" for row in cases)
    failures = len(cases) - successes
    alpha = 1 + successes
    beta = 1 + failures
    mean = alpha / (alpha + beta)
    loo = [
        (alpha - int(row["state"] == "true"))
        / (alpha + beta - 1)
        for row in cases
    ]
    usability = calibrate_binary_visible_proxy(
        hidden_states=[row["state"] == "true" for row in cases],
        proxy_states=[row["visible_proxy_state"] == "true" for row in cases],
    )
    checks = {
        "target_disjoint": not bool(
            set(calibration_ids) & (development_ids | confirmatory_ids)
        ),
        "positive_and_negative_cases_present": successes > 0 and failures > 0,
        "posterior_at_least_0_65": mean >= 0.65,
        "leave_one_task_out_direction_positive": all(value > 0.5 for value in loo),
        "agent_visible_proxy_predictive": usability["status"] == "admitted",
    }
    return {
        "contract_version": CALIBRATION_CONTRACT,
        "status": "admitted" if all(checks.values()) else "abstain",
        "property_id": PROPERTY_ID,
        "property": (
            "The stress response has consequential non-affine strain-temperature "
            "dependence under official OOD extrapolation."
        ),
        "true_rule": f"affine_interaction_ood_nmse > {OOD_NMSE_THRESHOLD}",
        "false_rule": f"affine_interaction_ood_nmse <= {OOD_NMSE_THRESHOLD}",
        "diagnostic": {
            "baseline_span": ["1", "epsilon", "T", "epsilon*T"],
            "fit_split": "official train",
            "evaluation_split": "official ood_test",
            "metric": "NMSE",
            "threshold": OOD_NMSE_THRESHOLD,
        },
        "agent_visible_proxy": {
            "task_start_replay": {
                "split_seed": SPLIT_SEED,
                "agent_train_limit": AGENT_TRAIN_LIMIT,
                "public_validation_limit": PUBLIC_VALIDATION_LIMIT,
                "visible_validation": (
                    "stable epsilon order; earliest 80 percent fit; "
                    "latest 20 percent validate"
                ),
            },
            "baseline": "affine interaction response surface",
            "alternatives": [
                "generic quadratic response surface",
                "generic cubic response surface",
            ],
            "state_true_rule": (
                f"best_nonaffine_log10_nmse_gain > {VISIBLE_GAIN_THRESHOLD}"
            ),
            "state_false_rule": (
                f"best_nonaffine_log10_nmse_gain <= {VISIBLE_GAIN_THRESHOLD}"
            ),
            "target_data_used": "official train only",
        },
        "prior_usability": usability,
        "exchangeability_scope": (
            "two-input stress-law tasks drawn from the same frozen official "
            "LSR-Synth matsci generation process"
        ),
        "base_prior": {"alpha": 1, "beta": 1},
        "successes": successes,
        "failures": failures,
        "posterior": {"alpha": alpha, "beta": beta, "mean": mean},
        "leave_one_task_out_means": loo,
        "checks": checks,
        "cases_controller_private": cases,
        "calibration_task_count": len(calibration_ids),
        "development_task_count": len(development_ids),
        "confirmatory_task_count": len(confirmatory_ids),
        "development_or_confirmatory_data_read": False,
        "split_contract_sha256": _sha256(split_path),
        "samples_sha256": actual_sha,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split-contract", type=Path, required=True)
    parser.add_argument("--samples", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    result = calibrate(split_contract=args.split_contract, samples=args.samples)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(args.output, result)
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
