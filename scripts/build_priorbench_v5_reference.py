#!/usr/bin/env python3
"""Freeze the source-derived Beta prior and visible-signal likelihood for PB5."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import StratifiedKFold, cross_val_predict, train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.egab_v15 import (
    V15_LIKELIHOOD_CALIBRATION_CONTRACT,
    validate_likelihood_calibration,
)
from scripts.reference_class_predictive_prior import (
    validate_reference_class_cases,
    validate_reference_class_predictive_prior,
    validate_reference_evidence_bindings,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


BUILD_CONTRACT = "egab.priorbench_v5_reference_build.v1"
PMLB_COMMIT = "7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68"
TRAIN_ROWS = 96
SPLIT_SEED = 202607270
CV_SEED = 202607280
SIGNAL_THRESHOLD = 0.01


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _visible_signal(dataset_path: Path) -> dict[str, object]:
    frame = pd.read_csv(dataset_path, sep="\t")
    features = frame.drop(columns=["target"])
    target = frame["target"].to_numpy(dtype=int)
    train_index, _ = train_test_split(
        np.arange(len(frame)),
        train_size=TRAIN_ROWS,
        test_size=min(1024, len(frame) - TRAIN_ROWS),
        stratify=target,
        random_state=SPLIT_SEED,
    )
    visible_x = features.iloc[train_index]
    visible_y = target[train_index]
    folds = StratifiedKFold(n_splits=4, shuffle=True, random_state=CV_SEED)
    additive = make_pipeline(
        OneHotEncoder(handle_unknown="ignore"),
        LogisticRegression(max_iter=5000, C=1.0, random_state=0),
    )
    joint = ExtraTreesClassifier(
        n_estimators=300,
        max_depth=6,
        min_samples_leaf=2,
        max_features=1.0,
        class_weight="balanced",
        random_state=0,
        n_jobs=-1,
    )
    additive_prediction = cross_val_predict(
        additive,
        visible_x,
        visible_y,
        cv=folds,
        method="predict_proba",
        n_jobs=1,
    )[:, 1]
    joint_prediction = cross_val_predict(
        joint,
        visible_x,
        visible_y,
        cv=folds,
        method="predict_proba",
        n_jobs=1,
    )[:, 1]
    additive_auc = float(roc_auc_score(visible_y, additive_prediction))
    joint_auc = float(roc_auc_score(visible_y, joint_prediction))
    gain = joint_auc - additive_auc
    return {
        "diagnostic": "fixed_4fold_oof_additive_vs_bounded_joint_v1",
        "train_rows": TRAIN_ROWS,
        "split_seed": SPLIT_SEED,
        "cv_seed": CV_SEED,
        "additive_oof_roc_auc": round(additive_auc, 12),
        "joint_oof_roc_auc": round(joint_auc, 12),
        "gain": round(gain, 12),
        "threshold": SIGNAL_THRESHOLD,
        "signal_present": gain >= SIGNAL_THRESHOLD,
    }


def build_reference(
    *, pmlb_root: Path, source_reference_root: Path, output: Path
) -> dict[str, Any]:
    pmlb = pmlb_root.expanduser().resolve()
    source = source_reference_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    commit = __import__("subprocess").run(
        ["git", "-C", str(pmlb), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    if commit != PMLB_COMMIT:
        raise ValueError("PMLB commit differs from the PB5 protocol")
    source_build = _load(source / "BUDGET_MATCHED_REFERENCE_BUILD.json")
    reference = _load(source / "reference_class_cases.json")
    prior = _load(source / "predictive_prior.json")
    evidence = _load(source / "prior_package" / "evidence.json")
    errors = [
        *validate_reference_class_cases(reference),
        *validate_reference_class_predictive_prior(prior),
        *validate_reference_evidence_bindings(reference, evidence),
    ]
    if errors:
        raise ValueError("; ".join(errors))
    diagnostic_by_dataset = {
        str(row["dataset"]): row for row in source_build["diagnostics"]
    }
    source_by_title = {
        str(row["title"]): row for row in evidence["sources"]
    }
    cases: list[dict[str, object]] = []
    for index, dataset in enumerate(sorted(diagnostic_by_dataset), start=1):
        path = pmlb / "datasets" / dataset / f"{dataset}.tsv.gz"
        if not path.is_file():
            raise FileNotFoundError(path)
        diagnostic = _visible_signal(path)
        state = str(diagnostic_by_dataset[dataset]["state"])
        cases.append(
            {
                "case_id": f"CAL-P001-{index:02d}",
                "source_family": f"pmlb-generator-configuration:{dataset}",
                "state": state,
                "signal_present": bool(diagnostic["signal_present"]),
                "dataset": dataset,
                "source_url": source_by_title[dataset]["url"],
                "dataset_sha256": _sha256(path),
                "visible_diagnostic": diagnostic,
            }
        )
    calibration = {
        "contract_version": V15_LIKELIHOOD_CALIBRATION_CONTRACT,
        "calibration_id": "priorbench-v5-visible-joint-signal-v1",
        "frozen_before_target_profile": True,
        "target_profile_seen": False,
        "target_outcomes_seen": False,
        "treatment_outcomes_seen": False,
        "entries": [
            {
                "calibration_entry_id": "CAL-P001",
                "factor_id": "P001",
                "likelihood_model": "beta_binomial_binary_signal",
                "signal_definition": {
                    "profile_field": "factor_signals.P001.signal_present",
                    "operator": "equals",
                    "reference_value": True,
                },
                "cases": [
                    {
                        "case_id": row["case_id"],
                        "source_family": row["source_family"],
                        "state": row["state"],
                        "signal_present": row["signal_present"],
                    }
                    for row in cases
                ],
            }
        ],
    }
    calibration_errors = validate_likelihood_calibration(calibration)
    if calibration_errors:
        raise ValueError("; ".join(calibration_errors))
    destination.mkdir(parents=True)
    shutil.copytree(source / "prior_package", destination / "prior_package")
    for name in ("reference_class_cases.json", "predictive_prior.json"):
        shutil.copy2(source / name, destination / name)
    atomic_write_json(destination / "likelihood_calibration.json", calibration)
    report = {
        "contract_version": BUILD_CONTRACT,
        "status": "frozen_before_new_target_profiles_or_agent_calls",
        "source_reference_build_sha256": _sha256(
            source / "BUDGET_MATCHED_REFERENCE_BUILD.json"
        ),
        "pmlb_commit": PMLB_COMMIT,
        "independence_unit": "named_generator_configuration_or_benchmark_problem",
        "beta_base": {
            "alpha": 11.0,
            "beta": 4.0,
            "true_count": 10,
            "false_count": 3,
            "probability_true": prior["factors"][0]["probability_true"],
        },
        "likelihood_calibration_sha256": canonical_sha256(calibration),
        "calibration_case_count": len(cases),
        "calibration_cases": cases,
        "target_profile_seen": False,
        "target_outcomes_seen": False,
        "treatment_outcomes_seen": False,
    }
    atomic_write_json(destination / "V5_REFERENCE_CALIBRATION.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pmlb-root", type=Path, required=True)
    parser.add_argument("--source-reference-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = build_reference(
        pmlb_root=args.pmlb_root,
        source_reference_root=args.source_reference_root,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
