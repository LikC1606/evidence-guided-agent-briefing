#!/usr/bin/env python3
"""Analyze the fully completed PriorBench v2 held-out probability experiment."""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import numpy as np

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_prior_contracts import atomic_write_json


CAMPAIGN_NAME = "PRIORBENCH_192_CELL_MANIFEST.json"
BASELINE_PATH = Path("baseline_evaluations") / "PRIORBENCH_BASELINES.json"
OUTPUT_NAME = "PRIORBENCH_HELDOUT_ANALYSIS.json"
CONTRACT = "egab.priorbench_v2_heldout_analysis.v1"
EXPECTED_CAMPAIGN_CONTRACT = "egab.priorbench_v2_heldout_campaign.v1"
ARMS = ("LITERATURE_PRIOR", "UNIFORM_PRIOR")
RANDOMIZATION_ITERATIONS = 100_000
BOOTSTRAP_ITERATIONS = 20_000
ANALYSIS_SEED = 20260726


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _cell_root(root: Path, cell_id: str) -> Path:
    digest = hashlib.sha256(cell_id.encode("utf-8")).hexdigest()[:16]
    return root / "counted_campaign" / f"cell-{digest}"


def _finite(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    result = float(value)
    return result if math.isfinite(result) else None


def _mean(values: list[float]) -> float:
    if not values:
        raise ValueError("mean requires observations")
    return float(sum(values) / len(values))


def summarize_strata(cells: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in cells:
        grouped[(str(row["task_id"]), str(row["framework"]))].append(row)
    strata: list[dict[str, Any]] = []
    for (task_id, framework), rows in sorted(grouped.items()):
        by_arm = {
            arm: [float(row["metric"]) for row in rows if row["arm"] == arm]
            for arm in ARMS
        }
        if any(len(by_arm[arm]) != 4 for arm in ARMS):
            raise ValueError(f"incomplete held-out stratum: {task_id}/{framework}")
        literature_mean = _mean(by_arm["LITERATURE_PRIOR"])
        uniform_mean = _mean(by_arm["UNIFORM_PRIOR"])
        strata.append(
            {
                "task_id": task_id,
                "framework": framework,
                "literature_mean": literature_mean,
                "uniform_mean": uniform_mean,
                "delta": literature_mean - uniform_mean,
                "literature_values": by_arm["LITERATURE_PRIOR"],
                "uniform_values": by_arm["UNIFORM_PRIOR"],
            }
        )
    return strata


def _randomization_p_value(strata: list[dict[str, Any]], observed: float) -> float:
    rng = np.random.default_rng(ANALYSIS_SEED)
    assignments = list(itertools.combinations(range(8), 4))
    exceedances = 0
    for _ in range(RANDOMIZATION_ITERATIONS):
        deltas: list[float] = []
        for row in strata:
            values = np.asarray(
                [*row["literature_values"], *row["uniform_values"]], dtype=float
            )
            literature_indices = assignments[int(rng.integers(0, len(assignments)))]
            mask = np.zeros(8, dtype=bool)
            mask[list(literature_indices)] = True
            deltas.append(float(values[mask].mean() - values[~mask].mean()))
        if float(np.mean(deltas)) >= observed - 1e-15:
            exceedances += 1
    return (exceedances + 1) / (RANDOMIZATION_ITERATIONS + 1)


def _bootstrap_interval(strata: list[dict[str, Any]]) -> list[float]:
    rng = np.random.default_rng(ANALYSIS_SEED + 1)
    estimates = np.empty(BOOTSTRAP_ITERATIONS, dtype=float)
    for index in range(BOOTSTRAP_ITERATIONS):
        deltas: list[float] = []
        for row in strata:
            literature = np.asarray(row["literature_values"], dtype=float)
            uniform = np.asarray(row["uniform_values"], dtype=float)
            deltas.append(
                float(
                    rng.choice(literature, size=len(literature), replace=True).mean()
                    - rng.choice(uniform, size=len(uniform), replace=True).mean()
                )
            )
        estimates[index] = float(np.mean(deltas))
    return [
        float(np.quantile(estimates, 0.025)),
        float(np.quantile(estimates, 0.975)),
    ]


def analyze(*, root: Path) -> dict[str, Any]:
    experiment_root = root.expanduser().resolve()
    campaign_path = experiment_root / CAMPAIGN_NAME
    baseline_path = experiment_root / BASELINE_PATH
    campaign = _load(campaign_path)
    baselines = _load(baseline_path)
    if campaign.get("contract_version") != EXPECTED_CAMPAIGN_CONTRACT:
        raise ValueError("not a held-out PriorBench v2 campaign")
    if campaign.get("analysis_script_sha256") != _sha256(Path(__file__)):
        raise ValueError("held-out analysis script changed after campaign freeze")
    if len(campaign.get("cells", [])) != int(campaign.get("cell_count", -1)):
        raise ValueError("held-out campaign cell count changed")
    baseline_rows = {str(row["task_id"]): row for row in baselines["tasks"]}
    cells: list[dict[str, Any]] = []
    for row in campaign["cells"]:
        cell_root = _cell_root(experiment_root, str(row["cell_id"]))
        status_path = cell_root / "cell_status.json"
        if not status_path.is_file():
            raise RuntimeError(f"held-out cell has not terminated: {row['execution_order']}")
        status = _load(status_path)
        state = str(status.get("status"))
        if state not in {"complete", "failed"}:
            raise RuntimeError(f"held-out cell has not terminated: {row['execution_order']}")
        baseline_metric = float(baseline_rows[str(row["task_id"])]["hidden"]["roc_auc"])
        evaluation_path = cell_root / "rounds" / "round_001" / "evaluation.json"
        metric = baseline_metric
        candidate_invalid = True
        infrastructure_failure = state == "failed" or not evaluation_path.is_file()
        if not infrastructure_failure:
            evaluation = _load(evaluation_path)
            candidate_metric = _finite(evaluation.get("metric_value"))
            if candidate_metric is not None:
                metric = candidate_metric
            metrics = evaluation.get("metrics")
            if isinstance(metrics, dict):
                candidate_invalid = bool(metrics.get("raw_candidate_invalid", True))
        hypothesis_path = (
            cell_root / "rounds" / "round_001" / "scientific_hypothesis.json"
        )
        trace_path = cell_root / "rounds" / "round_001" / "evidence_use_trace.json"
        trace = _load(trace_path) if trace_path.is_file() else {}
        cells.append(
            {
                "execution_order": int(row["execution_order"]),
                "cell_id": row["cell_id"],
                "task_id": row["task_id"],
                "family": row["family"],
                "framework": row["framework"],
                "arm": row["arm"],
                "replicate_id": int(row["replicate_id"]),
                "metric": metric,
                "baseline_metric": baseline_metric,
                "candidate_invalid": candidate_invalid,
                "infrastructure_failure": infrastructure_failure,
                "hypothesis_sha256": (
                    _sha256(hypothesis_path) if hypothesis_path.is_file() else None
                ),
                "prior_decision": trace.get("prior_decision"),
                "property_ids_used": trace.get("property_ids_used", []),
            }
        )
    strata = summarize_strata(cells)
    mean_delta = _mean([float(row["delta"]) for row in strata])
    randomization_p = _randomization_p_value(strata, mean_delta)
    confidence_interval = _bootstrap_interval(strata)
    task_rows: list[dict[str, Any]] = []
    for task_id in campaign["task_ids"]:
        selected = [row for row in strata if row["task_id"] == task_id]
        task_rows.append(
            {"task_id": task_id, "delta": _mean([float(row["delta"]) for row in selected])}
        )
    framework_rows = [
        {
            "framework": framework,
            "delta": _mean(
                [float(row["delta"]) for row in strata if row["framework"] == framework]
            ),
        }
        for framework in campaign["frameworks"]
    ]
    pair_keys = {
        (row["task_id"], row["framework"], row["replicate_id"])
        for row in cells
    }
    divergent = 0
    comparable = 0
    for key in pair_keys:
        pair = [
            row
            for row in cells
            if (row["task_id"], row["framework"], row["replicate_id"]) == key
        ]
        hashes = [row["hypothesis_sha256"] for row in pair]
        if len(hashes) == 2 and all(hashes):
            comparable += 1
            divergent += hashes[0] != hashes[1]
    arm_quality: dict[str, dict[str, float | int]] = {}
    for arm in ARMS:
        selected = [row for row in cells if row["arm"] == arm]
        arm_quality[arm] = {
            "cell_count": len(selected),
            "candidate_invalid_rate": _mean(
                [float(row["candidate_invalid"]) for row in selected]
            ),
            "infrastructure_failure_rate": _mean(
                [float(row["infrastructure_failure"]) for row in selected]
            ),
            "prior_used_rate": _mean(
                [float(row["prior_decision"] == "used") for row in selected]
            ),
            "prior_modified_or_rejected_rate": _mean(
                [
                    float(row["prior_decision"] in {"modified", "rejected"})
                    for row in selected
                ]
            ),
        }
    failure_imbalance = abs(
        float(arm_quality["LITERATURE_PRIOR"]["infrastructure_failure_rate"])
        - float(arm_quality["UNIFORM_PRIOR"]["infrastructure_failure_rate"])
    )
    positive_task_count = sum(float(row["delta"]) > 0.0 for row in task_rows)
    divergence_rate = divergent / comparable if comparable else 0.0
    gate_checks = {
        "mean_delta_positive": mean_delta > 0.0,
        "one_sided_randomization_p_below_0_05": randomization_p < 0.05,
        "positive_task_count_at_least_4": positive_task_count >= 4,
        "framework_mean_deltas_nonnegative": all(
            float(row["delta"]) >= 0.0 for row in framework_rows
        ),
        "failure_rate_absolute_difference_at_most_0_10": failure_imbalance <= 0.10,
        "hypothesis_divergence_rate_at_least_0_50": divergence_rate >= 0.50,
    }
    claim_supported = all(gate_checks.values())
    report = {
        "contract_version": CONTRACT,
        "status": "claim_gate_passed" if claim_supported else "claim_gate_failed",
        "campaign_manifest_sha256": _sha256(campaign_path),
        "baseline_manifest_sha256": _sha256(baseline_path),
        "cell_count": len(cells),
        "primary_endpoint": campaign["primary_endpoint"],
        "mean_stratified_delta": mean_delta,
        "confidence_interval_95": confidence_interval,
        "one_sided_stratified_randomization_p": randomization_p,
        "randomization_iterations": RANDOMIZATION_ITERATIONS,
        "bootstrap_iterations": BOOTSTRAP_ITERATIONS,
        "analysis_seed": ANALYSIS_SEED,
        "positive_task_count": positive_task_count,
        "hypothesis_divergence_rate": divergence_rate,
        "failure_rate_absolute_difference": failure_imbalance,
        "claim_supported": claim_supported,
        "gate_checks": gate_checks,
        "tasks": task_rows,
        "frameworks": framework_rows,
        "strata": strata,
        "arm_quality": arm_quality,
        "cells": cells,
    }
    atomic_write_json(experiment_root / OUTPUT_NAME, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    args = parser.parse_args(argv)
    report = analyze(root=args.root)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
