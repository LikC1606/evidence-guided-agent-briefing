#!/usr/bin/env python3
"""Score the frozen PriorBench-v7 property-prior mechanism pilot."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_budget_matched_pmlb_reference import (
    DIAGNOSTIC_SEEDS,
    GAIN_THRESHOLD,
    TEST_ROWS,
    TRAIN_ROWS,
)
from scripts.freeze_priorbench_v7_property_pilot import (
    FREEZE_CONTRACT,
    MIN_BRIER_IMPROVEMENT,
)
from scripts.task_prior_contracts import atomic_write_json


RESULT_CONTRACT = "egab.priorbench_v7_property_result.v1"


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _verify_task_files(package: Path, task: dict[str, Any]) -> None:
    task_root = package / str(task["task_id"])
    observed = {
        path.relative_to(task_root).as_posix(): {
            "bytes": path.stat().st_size,
            "sha256": _sha256(path),
        }
        for path in task_root.rglob("*")
        if path.is_file()
    }
    expected = {
        str(row["path"]): {"bytes": row["bytes"], "sha256": row["sha256"]}
        for row in task["file_manifest"]
    }
    if observed != expected:
        raise ValueError(f"frozen task files changed: {task['task_id']}")


def _diagnose(frame: pd.DataFrame) -> dict[str, Any]:
    features = frame.drop(columns=["row_id", "target"])
    target = frame["target"].to_numpy(dtype=int)
    gains: list[float] = []
    additive_values: list[float] = []
    joint_values: list[float] = []
    for index, seed in enumerate(DIAGNOSTIC_SEEDS):
        train_index, test_index = train_test_split(
            np.arange(len(frame)),
            train_size=TRAIN_ROWS,
            test_size=TEST_ROWS,
            stratify=target,
            random_state=seed,
        )
        additive = make_pipeline(
            OneHotEncoder(handle_unknown="ignore"),
            LogisticRegression(max_iter=5000, C=1.0, random_state=0),
        )
        joint = ExtraTreesClassifier(
            n_estimators=600,
            max_depth=6,
            min_samples_leaf=2,
            max_features=1.0,
            class_weight="balanced",
            random_state=index,
            n_jobs=1,
        )
        additive.fit(features.iloc[train_index], target[train_index])
        joint.fit(features.iloc[train_index], target[train_index])
        additive_auc = float(
            roc_auc_score(
                target[test_index],
                additive.predict_proba(features.iloc[test_index])[:, 1],
            )
        )
        joint_auc = float(
            roc_auc_score(
                target[test_index],
                joint.predict_proba(features.iloc[test_index])[:, 1],
            )
        )
        additive_values.append(additive_auc)
        joint_values.append(joint_auc)
        gains.append(joint_auc - additive_auc)
    gain = statistics.mean(gains)
    return {
        "additive_auc_mean": statistics.mean(additive_values),
        "bounded_joint_auc_mean": statistics.mean(joint_values),
        "bounded_joint_gain_mean": gain,
        "bounded_joint_gain_standard_deviation": statistics.stdev(gains),
        "property_state": "true" if gain >= GAIN_THRESHOLD else "false",
        "gain_threshold": GAIN_THRESHOLD,
        "replicate_seeds": list(DIAGNOSTIC_SEEDS),
    }


def _proper_scores(probability: float, states: list[str]) -> dict[str, float]:
    brier: list[float] = []
    log_losses: list[float] = []
    for state in states:
        truth = 1.0 if state == "true" else 0.0
        brier.append((probability - truth) ** 2)
        log_losses.append(
            -(
                truth * math.log(probability)
                + (1.0 - truth) * math.log(1.0 - probability)
            )
        )
    return {
        "mean_brier": statistics.mean(brier),
        "mean_log_loss": statistics.mean(log_losses),
    }


def summarize(
    *, rows: list[dict[str, Any]], literature_probability: float
) -> dict[str, Any]:
    states = [str(row["property_state"]) for row in rows]
    literature = _proper_scores(literature_probability, states)
    uniform = _proper_scores(0.5, states)
    brier_improvement = uniform["mean_brier"] - literature["mean_brier"]
    log_loss_improvement = uniform["mean_log_loss"] - literature["mean_log_loss"]
    true_count = states.count("true")
    false_count = states.count("false")
    gates = {
        "all_tasks_valid": len(rows) > 0,
        "both_property_states_observed": true_count > 0 and false_count > 0,
        "minimum_literature_brier_improvement": brier_improvement
        >= MIN_BRIER_IMPROVEMENT,
        "literature_log_loss_improvement_positive": log_loss_improvement > 0,
    }
    log_predictive_bayes_factor = sum(
        math.log(literature_probability / 0.5)
        if state == "true"
        else math.log((1.0 - literature_probability) / 0.5)
        for state in states
    )
    return {
        "task_count": len(rows),
        "true_count": true_count,
        "false_count": false_count,
        "empirical_true_rate": true_count / len(rows),
        "literature_probability_true": literature_probability,
        "uniform_probability_true": 0.5,
        "literature_mean_brier": literature["mean_brier"],
        "uniform_mean_brier": uniform["mean_brier"],
        "literature_brier_improvement": brier_improvement,
        "literature_mean_log_loss": literature["mean_log_loss"],
        "uniform_mean_log_loss": uniform["mean_log_loss"],
        "literature_log_loss_improvement": log_loss_improvement,
        "log_predictive_bayes_factor_vs_uniform": log_predictive_bayes_factor,
        "predictive_bayes_factor_vs_uniform": math.exp(log_predictive_bayes_factor),
        "gates": gates,
        "decision": "pass" if all(gates.values()) else "fail",
    }


def score(*, package_root: Path, output: Path) -> dict[str, Any]:
    package = package_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    freeze_path = package / "PRIORBENCH_V7_FREEZE.json"
    frozen = _load(freeze_path)
    if frozen.get("contract_version") != FREEZE_CONTRACT or frozen.get(
        "status"
    ) != "frozen_before_property_scoring":
        raise ValueError("invalid V7 freeze artifact")
    if frozen.get("property_state_computed") is not False or frozen.get(
        "target_metrics_computed"
    ) is not False:
        raise ValueError("V7 task outcomes were inspected before scoring")

    rows: list[dict[str, Any]] = []
    for task in frozen["tasks"]:
        _verify_task_files(package, task)
        task_root = package / str(task["task_id"])
        diagnostic = _diagnose(pd.read_csv(task_root / "owner_data.csv"))
        rows.append(
            {
                "task_id": task["task_id"],
                "generator_family": task["generator_family"],
                "generator_replicate": task["generator_replicate"],
                **diagnostic,
            }
        )

    summary = summarize(
        rows=rows,
        literature_probability=float(
            frozen["literature_prior"]["probability_true"]
        ),
    )
    by_generator: dict[str, dict[str, Any]] = {}
    for generator in frozen["generator_families"]:
        family_rows = [row for row in rows if row["generator_family"] == generator]
        by_generator[generator] = {
            "task_count": len(family_rows),
            "true_count": sum(row["property_state"] == "true" for row in family_rows),
            "mean_joint_gain": statistics.mean(
                float(row["bounded_joint_gain_mean"]) for row in family_rows
            ),
        }
    report = {
        "contract_version": RESULT_CONTRACT,
        "status": "complete",
        "purpose": frozen["purpose"],
        "freeze_sha256": _sha256(freeze_path),
        "primary_endpoint": frozen["primary_endpoint"],
        "secondary_endpoint": frozen["secondary_endpoint"],
        **summary,
        "by_generator": by_generator,
        "tasks": rows,
        "next_action": (
            "design_small_open_agent_secondary_pilot"
            if summary["decision"] == "pass"
            else "stop_and_revise_prior_reference_class"
        ),
        "claim_limit": (
            "This controlled mechanism pilot tests property-prior validity, not "
            "external benchmark generalization or downstream agent utility."
        ),
    }
    destination.mkdir(parents=True)
    atomic_write_json(destination / "PRIORBENCH_V7_RESULT.json", report)
    lines = [
        "# PriorBench V7 Property-Prior Result",
        "",
        f"Decision: **{summary['decision'].upper()}**",
        "",
        f"- Tasks: `{summary['task_count']}` (`{summary['true_count']}` true, "
        f"`{summary['false_count']}` false)",
        f"- Literature Brier: `{summary['literature_mean_brier']:.6f}`",
        f"- Uniform Brier: `{summary['uniform_mean_brier']:.6f}`",
        f"- Literature Brier improvement: "
        f"`{summary['literature_brier_improvement']:+.6f}`",
        f"- Literature log-loss improvement: "
        f"`{summary['literature_log_loss_improvement']:+.6f}`",
        f"- Predictive Bayes factor vs Uniform: "
        f"`{summary['predictive_bayes_factor_vs_uniform']:.3f}`",
        "",
        "## Generator Strata",
        "",
        "| Generator | True/Total | Mean joint gain |",
        "|---|---:|---:|",
    ]
    for generator, values in by_generator.items():
        lines.append(
            f"| {generator} | {values['true_count']}/{values['task_count']} | "
            f"{values['mean_joint_gain']:+.6f} |"
        )
    lines.extend(
        [
            "",
            "## Scope",
            "",
            report["claim_limit"],
        ]
    )
    (destination / "PRIORBENCH_V7_RESULT.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = score(package_root=args.package_root, output=args.output)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
