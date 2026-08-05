#!/usr/bin/env python3
"""Calibrate mass-action-law insufficiency on frozen LSR-Synth CRK tasks."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

import h5py
import numpy as np

if __package__ in {None, ""}:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_prior_contracts import atomic_write_json


PROPERTY_ID = "P_standard_mass_action_is_ood_insufficient"
DATASET_GROUP = "lsr_synth/chem_react"
OOD_NMSE_THRESHOLD = 0.05


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _nmse(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    denominator = float(np.var(y_true))
    if denominator <= 0.0:
        raise ValueError("target variance must be positive")
    return float(np.mean((y_true - y_pred) ** 2) / denominator)


def _fit_mass_action(train: np.ndarray) -> np.ndarray:
    if train.ndim != 2 or train.shape[1] != 3:
        raise ValueError("CRK arrays must have columns [dA_dt, t, A]")
    target = np.asarray(train[:, 0], dtype=np.float64)
    concentration = np.asarray(train[:, 2], dtype=np.float64)
    design = np.column_stack((concentration, concentration**2))
    coefficients, _, _, _ = np.linalg.lstsq(design, target, rcond=None)
    return coefficients


def _evaluate(coefficients: np.ndarray, data: np.ndarray) -> float:
    target = np.asarray(data[:, 0], dtype=np.float64)
    concentration = np.asarray(data[:, 2], dtype=np.float64)
    prediction = coefficients[0] * concentration + coefficients[1] * concentration**2
    return _nmse(target, prediction)


def calibrate(*, split_contract: Path, samples: Path) -> dict[str, Any]:
    split_contract = split_contract.expanduser().resolve()
    samples = samples.expanduser().resolve()
    contract = json.loads(split_contract.read_text(encoding="utf-8"))
    if contract.get("status") != "frozen_before_formula_inspection":
        raise ValueError("domain split was not frozen before formula inspection")
    split = contract.get("split", {}).get("chem_react", {})
    calibration_ids = list(split.get("calibration", []))
    development_ids = set(split.get("development", []))
    confirmatory_ids = set(split.get("confirmatory", []))
    if len(calibration_ids) < 5 or len(set(calibration_ids)) != len(calibration_ids):
        raise ValueError("at least five unique calibration tasks are required")
    if set(calibration_ids) & (development_ids | confirmatory_ids):
        raise ValueError("calibration and target task IDs overlap")

    expected_sha = str(contract.get("benchmark", {}).get("dataset_sha256", "")).lower()
    actual_sha = _sha256(samples)
    if expected_sha and actual_sha != expected_sha:
        raise ValueError("dataset hash differs from the frozen split contract")

    cases: list[dict[str, Any]] = []
    with h5py.File(samples, "r") as archive:
        group = archive[DATASET_GROUP]
        for task_id in calibration_ids:
            if task_id not in group:
                raise KeyError(f"missing frozen calibration task: {task_id}")
            task = group[task_id]
            coefficients = _fit_mass_action(np.asarray(task["train"]))
            train_nmse = _evaluate(coefficients, np.asarray(task["train"]))
            id_nmse = _evaluate(coefficients, np.asarray(task["test"]))
            ood_nmse = _evaluate(coefficients, np.asarray(task["ood_test"]))
            cases.append(
                {
                    "case_index": len(cases) + 1,
                    "task_id_sha256": hashlib.sha256(task_id.encode("ascii")).hexdigest(),
                    "train_nmse": train_nmse,
                    "id_nmse": id_nmse,
                    "ood_nmse": ood_nmse,
                    "state": "true" if ood_nmse > OOD_NMSE_THRESHOLD else "false",
                }
            )

    successes = sum(case["state"] == "true" for case in cases)
    failures = len(cases) - successes
    alpha = 1 + successes
    beta = 1 + failures
    mean = alpha / (alpha + beta)
    loo = []
    for case in cases:
        removed_true = int(case["state"] == "true")
        loo_alpha = alpha - removed_true
        loo_beta = beta - (1 - removed_true)
        loo.append(loo_alpha / (loo_alpha + loo_beta))
    checks = {
        "target_disjoint": not bool(set(calibration_ids) & (development_ids | confirmatory_ids)),
        "positive_and_negative_cases_present": successes > 0 and failures > 0,
        "posterior_at_least_0_65": mean >= 0.65,
        "leave_one_task_out_direction_positive": all(value > 0.5 for value in loo),
    }
    admitted = all(checks.values())
    return {
        "contract_version": "egab.llm_srbench_crk_calibration.v1",
        "status": "admitted" if admitted else "abstain",
        "property_id": PROPERTY_ID,
        "property": (
            "A single autonomous first/second-order concentration law "
            "a*A + b*A^2 is insufficient for OOD prediction; at least one "
            "additional kinetic mechanism materially contributes."
        ),
        "true_rule": f"fixed mass-action OOD NMSE > {OOD_NMSE_THRESHOLD}",
        "false_rule": f"fixed mass-action OOD NMSE <= {OOD_NMSE_THRESHOLD}",
        "diagnostic": {
            "fit": "unregularized least squares on official train split",
            "features": ["A", "A^2"],
            "evaluation": "official ood_test NMSE",
            "threshold": OOD_NMSE_THRESHOLD,
        },
        "exchangeability_scope": (
            "new chem_react tasks drawn from the same official LSR-Synth "
            "generation process and frozen before formula inspection"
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
        "split_contract_sha256": _sha256(split_contract),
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
