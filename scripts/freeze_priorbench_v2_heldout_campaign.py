#!/usr/bin/env python3
"""Freeze the 96-cell PriorBench v2 held-out probability experiment."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.generate_priorbench_v2_arms import (
    ARM_DIRECTORY,
    ARM_SUITE_CONTRACT,
    ARM_SUITE_NAME,
    OWNER_SUITE_CONTRACT,
)
from scripts.task_prior_contracts import atomic_write_json


CONTRACT = "egab.priorbench_v2_heldout_campaign.v1"
FRAMEWORKS = ("autoresearch", "deepscientist")
ARMS = ("LITERATURE_PRIOR", "UNIFORM_PRIOR")
PRIOR_REPLICATES = 4
EXPECTED_TASK_COUNT = 6
EXPECTED_CELL_COUNT = 96
MODEL = "gpt-5.6-terra"
REASONING_EFFORT = "medium"
PRIMARY_ENDPOINT = "stratified_raw_first_hypothesis_hidden_roc_auc_delta"
ANALYSIS_SCRIPT = Path(__file__).with_name("analyze_priorbench_v2_heldout.py")


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _canonical_sha256(payload: object) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def build_cells(
    *, package_root: Path, owner_suite: dict[str, Any], arm_suite: dict[str, Any]
) -> list[dict[str, Any]]:
    if len(owner_suite.get("tasks", [])) != EXPECTED_TASK_COUNT:
        raise ValueError("held-out campaign requires six owner tasks")
    arm_rows = {str(row["task_id"]): row for row in arm_suite["tasks"]}
    cells: list[dict[str, Any]] = []
    for build in owner_suite["tasks"]:
        task_id = str(build["task_id"])
        family = str(build["family"])
        arm_row = arm_rows.get(task_id)
        if arm_row is None:
            raise ValueError(f"held-out arm suite lacks task: {task_id}")
        prior = _load(package_root / task_id / "predictive_prior.json")
        factors = prior.get("factors")
        if not isinstance(factors, list) or len(factors) != 1:
            raise ValueError(f"held-out task must expose one factor: {task_id}")
        probability = float(factors[0]["probability_true"])
        if probability == 0.5:
            raise ValueError(f"held-out literature prior is neutral: {task_id}")
        for framework in FRAMEWORKS:
            for replicate_id in range(1, PRIOR_REPLICATES + 1):
                for arm in ARMS:
                    payload: dict[str, Any] = {
                        "task_id": task_id,
                        "family": family,
                        "framework": framework,
                        "arm": arm,
                        "comparison": "literature_vs_uniform_full_distribution",
                        "replicate_id": replicate_id,
                        "rounds": 1,
                        "startup_seed": None,
                        "common_random_number": None,
                        "factor_id": "P001",
                        "expected_sampled_state": None,
                        "literature_probability_true": probability,
                        "uniform_probability_true": 0.5,
                        "prior_delivery_mode": "full_probability_distribution",
                        "model": MODEL,
                        "reasoning_effort": REASONING_EFFORT,
                    }
                    payload["cell_id"] = "cell-" + _canonical_sha256(payload)[:16]
                    cells.append(payload)
    if len(cells) != EXPECTED_CELL_COUNT or len(
        {str(row["cell_id"]) for row in cells}
    ) != EXPECTED_CELL_COUNT:
        raise ValueError("held-out campaign must contain 96 unique cells")
    ordered = sorted(
        cells,
        key=lambda row: _canonical_sha256(
            {"namespace": "priorbench-v2-heldout-order", "cell_id": row["cell_id"]}
        ),
    )
    for execution_order, row in enumerate(ordered, start=1):
        row["execution_order"] = execution_order
        task_id = str(row["task_id"])
        arm = str(row["arm"])
        row["task_build_manifest_sha256"] = _sha256(
            package_root / task_id / "build_manifest.json"
        )
        row["arm_manifest_sha256"] = str(
            arm_rows[task_id]["arms"][arm]["manifest_sha256"]
        )
        row["agent_seed_path"] = f"{task_id}/agent_seed"
        row["owner_eval_path"] = f"{task_id}/owner_eval"
        row["arm_bundle_path"] = f"{task_id}/{ARM_DIRECTORY}/{arm}"
    return ordered


def freeze_campaign(*, package_root: Path, output: Path) -> dict[str, Any]:
    root = package_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    owner_path = root / "OWNER_PACKAGE_SUITE.json"
    arm_path = root / ARM_SUITE_NAME
    owner = _load(owner_path)
    arms = _load(arm_path)
    if owner.get("contract_version") != OWNER_SUITE_CONTRACT:
        raise ValueError("invalid held-out owner suite")
    if owner.get("heldout_from_development") is not True:
        raise ValueError("owner suite is not marked held-out")
    if arms.get("contract_version") != ARM_SUITE_CONTRACT:
        raise ValueError("invalid held-out arm suite")
    if arms.get("probabilities_visible_to_agent") is not True:
        raise ValueError("held-out priors must be agent-visible")
    if arms.get("sampled_predictive_states_used") is not False:
        raise ValueError("held-out campaign cannot sample factor states")
    if arms.get("matched_probability_arm_evidence") is not True:
        raise ValueError("held-out probability arms require matched evidence")
    if any(
        payload.get(field) is not False
        for payload in (owner, arms)
        for field in ("target_agent_calls_seen", "target_metrics_computed")
    ):
        raise ValueError("held-out campaign freeze follows target outcomes")
    cells = build_cells(package_root=root, owner_suite=owner, arm_suite=arms)
    counts = Counter((row["family"], row["framework"], row["arm"]) for row in cells)
    report = {
        "contract_version": CONTRACT,
        "status": "frozen_before_first_priorbench_agent_call",
        "package_root": str(root),
        "arm_suite_name": ARM_SUITE_NAME,
        "owner_package_suite_sha256": _sha256(owner_path),
        "arm_suite_sha256": _sha256(arm_path),
        "task_ids": list(owner["task_ids"]),
        "frameworks": list(FRAMEWORKS),
        "arms": list(ARMS),
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "design_control_profile": {
            "model": "gpt-5.6",
            "reasoning_effort": "xhigh",
        },
        "rounds": 1,
        "primary_endpoint": PRIMARY_ENDPOINT,
        "secondary_endpoints": [
            "public_selected_final_hidden_roc_auc",
            "public_roc_auc",
            "invalid_candidate_rate",
            "infrastructure_failure_rate",
            "hypothesis_divergence_rate",
            "prior_use_modified_or_rejected_rate",
            "tokens",
            "wall_time_seconds",
        ],
        "analysis_unit": "independent_agent_invocation",
        "analysis_strata": ["task_id", "framework"],
        "replicate_pairing_allowed": False,
        "primary_estimator": "equal_weight_mean_of_task_framework_arm_mean_differences",
        "primary_test": "frozen_seed_stratified_randomization_test_one_sided",
        "confidence_interval": "frozen_seed_stratified_bootstrap_percentile_95",
        "claim_gate": {
            "mean_delta_positive": True,
            "one_sided_randomization_p_below": 0.05,
            "positive_task_count_at_least": 4,
            "framework_mean_deltas_nonnegative": True,
            "failure_rate_absolute_difference_at_most": 0.10,
            "hypothesis_divergence_rate_at_least": 0.50,
        },
        "analysis_script_sha256": _sha256(ANALYSIS_SCRIPT),
        "analysis_seed": 20260726,
        "randomization_iterations": 100000,
        "bootstrap_iterations": 20000,
        "invalid_candidate_primary_policy": "frozen_incumbent_utility",
        "infrastructure_failure_primary_policy": "frozen_incumbent_utility_with_failure_reported",
        "prior_delivery_mode": "full_probability_distribution",
        "probabilities_visible_to_agent": True,
        "sampled_predictive_states_used": False,
        "candidate_slate_used": False,
        "reranking_used": False,
        "prior_replicates_per_task_framework": PRIOR_REPLICATES,
        "cell_count": len(cells),
        "expected_model_call_count": len(cells) * 2,
        "cell_counts": [
            {"family": key[0], "framework": key[1], "arm": key[2], "count": value}
            for key, value in sorted(counts.items())
        ],
        "common_random_number_function": None,
        "startup_seed_function": None,
        "execution_order_function": "sha256(priorbench-v2-heldout-order|cell_id)",
        "continue_after_cell_failure": True,
        "automatic_retry": False,
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
        "agent_mount_allowed_after_this_freeze": True,
        "cells": cells,
        "next_gate": "score_starter_baselines_then_freeze_execution_contract",
    }
    atomic_write_json(destination, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = freeze_campaign(package_root=args.package_root, output=args.output)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
