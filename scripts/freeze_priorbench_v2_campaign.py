#!/usr/bin/env python3
"""Freeze the 192-cell full-distribution PriorBench v2 campaign."""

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


CONTRACT = "egab.priorbench_v2_campaign.v1"
FRAMEWORKS = ("autoresearch", "deepscientist")
PRIOR_ARMS = ("LITERATURE_PRIOR", "UNIFORM_PRIOR")
CONTROL_ARMS = ("NATIVE", "EVIDENCE_ONLY")
FACTOR_ID = "P001"
UNIFORM_PROBABILITY = 0.5
PRIOR_REPLICATES = 6
CONTROL_REPLICATES = 2
EXPECTED_TASK_COUNT = 6
EXPECTED_CELL_COUNT = 192
MODEL = "gpt-5.6-terra"
REASONING_EFFORT = "medium"


def _load_json(path: Path) -> dict[str, Any]:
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


def _cell_id(payload: dict[str, Any]) -> str:
    return f"cell-{_canonical_sha256(payload)[:16]}"


def build_cells(
    *, package_root: Path, owner_suite: dict[str, Any], arm_suite: dict[str, Any]
) -> list[dict[str, Any]]:
    if len(owner_suite.get("tasks", [])) != EXPECTED_TASK_COUNT:
        raise ValueError(f"PB2 requires exactly {EXPECTED_TASK_COUNT} frozen tasks")
    arm_rows = {str(row["task_id"]): row for row in arm_suite["tasks"]}
    cells: list[dict[str, Any]] = []
    for build in owner_suite["tasks"]:
        task_id = str(build["task_id"])
        family = str(build["family"])
        arm_row = arm_rows.get(task_id)
        if arm_row is None:
            raise ValueError(f"PB2 arm suite lacks task: {task_id}")
        prior = _load_json(package_root / task_id / "predictive_prior.json")
        factors = prior.get("factors")
        if not isinstance(factors, list) or len(factors) != 1:
            raise ValueError(f"PB2 task must have one predictive factor: {task_id}")
        if str(factors[0].get("factor_id")) != FACTOR_ID:
            raise ValueError(f"PB2 task factor must be {FACTOR_ID}: {task_id}")
        probability = float(factors[0]["probability_true"])
        if probability == UNIFORM_PROBABILITY:
            raise ValueError(f"PB2 literature prior must be non-neutral: {task_id}")
        for framework in FRAMEWORKS:
            for replicate_id in range(1, PRIOR_REPLICATES + 1):
                pair_id = f"{task_id}:{framework}:prior:{replicate_id:02d}"
                for arm in PRIOR_ARMS:
                    payload: dict[str, Any] = {
                        "task_id": task_id,
                        "family": family,
                        "framework": framework,
                        "arm": arm,
                        "comparison": "literature_vs_uniform_full_distribution",
                        "pair_id": pair_id,
                        "replicate_id": replicate_id,
                        "rounds": 1,
                        "startup_seed": None,
                        "factor_id": FACTOR_ID,
                        "common_random_number": None,
                        "draw_sha256": None,
                        "stratum": None,
                        "stratum_rank": None,
                        "natural_stratum_probability": None,
                        "literature_probability_true": probability,
                        "uniform_probability_true": UNIFORM_PROBABILITY,
                        "expected_sampled_state": None,
                        "prior_delivery_mode": "full_probability_distribution",
                        "model": MODEL,
                        "reasoning_effort": REASONING_EFFORT,
                    }
                    payload["cell_id"] = _cell_id(payload)
                    cells.append(payload)
            for replicate_id in range(1, CONTROL_REPLICATES + 1):
                pair_id = f"{task_id}:{framework}:control:{replicate_id:02d}"
                for arm in CONTROL_ARMS:
                    payload = {
                        "task_id": task_id,
                        "family": family,
                        "framework": framework,
                        "arm": arm,
                        "comparison": "native_vs_evidence_only",
                        "pair_id": pair_id,
                        "replicate_id": replicate_id,
                        "rounds": 1,
                        "startup_seed": None,
                        "factor_id": None,
                        "common_random_number": None,
                        "draw_sha256": None,
                        "stratum": None,
                        "stratum_rank": None,
                        "natural_stratum_probability": None,
                        "literature_probability_true": probability,
                        "uniform_probability_true": UNIFORM_PROBABILITY,
                        "expected_sampled_state": None,
                        "prior_delivery_mode": "none",
                        "model": MODEL,
                        "reasoning_effort": REASONING_EFFORT,
                    }
                    payload["cell_id"] = _cell_id(payload)
                    cells.append(payload)
    if len(cells) != EXPECTED_CELL_COUNT or len(
        {row["cell_id"] for row in cells}
    ) != EXPECTED_CELL_COUNT:
        raise ValueError("PB2 campaign must contain 192 unique cells")
    ordered = sorted(
        cells,
        key=lambda row: _canonical_sha256(
            {"namespace": "priorbench-v2-execution-order", "cell_id": row["cell_id"]}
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
    owner = _load_json(owner_path)
    arms = _load_json(arm_path)
    if owner.get("contract_version") != OWNER_SUITE_CONTRACT:
        raise ValueError("invalid PriorBench owner package suite")
    if arms.get("contract_version") != ARM_SUITE_CONTRACT:
        raise ValueError("invalid PB2 arm suite")
    if arms.get("probabilities_visible_to_agent") is not True:
        raise ValueError("PB2 requires agent-visible probabilities")
    if arms.get("sampled_predictive_states_used") is not False:
        raise ValueError("PB2 cannot sample predictive states")
    if arms.get("matched_probability_arm_evidence") is not True:
        raise ValueError("PB2 probability arms must have matched evidence")
    for payload in (owner, arms):
        if payload.get("target_agent_calls_seen") is not False:
            raise ValueError("PB2 freeze must precede target agent calls")
        if payload.get("target_metrics_computed") is not False:
            raise ValueError("PB2 freeze must precede target metrics")
        if payload.get("agent_mount_allowed") is not False:
            raise ValueError("agent mount must remain blocked before PB2 freeze")
    if set(owner["task_ids"]) != {str(row["task_id"]) for row in arms["tasks"]}:
        raise ValueError("PB2 owner and arm task sets differ")
    for row in arms["tasks"]:
        for arm, declared in row["arms"].items():
            actual = _sha256(
                root / str(row["task_id"]) / ARM_DIRECTORY / arm / "arm_manifest.json"
            )
            if actual != declared["manifest_sha256"]:
                raise ValueError("PB2 arm manifest hash mismatch")
    cells = build_cells(package_root=root, owner_suite=owner, arm_suite=arms)
    counts = Counter(
        (str(row["family"]), str(row["framework"]), str(row["arm"]))
        for row in cells
    )
    report = {
        "contract_version": CONTRACT,
        "status": "frozen_before_first_priorbench_agent_call",
        "package_root": str(root),
        "arm_suite_name": ARM_SUITE_NAME,
        "owner_package_suite_sha256": _sha256(owner_path),
        "arm_suite_sha256": _sha256(arm_path),
        "task_ids": list(owner["task_ids"]),
        "frameworks": list(FRAMEWORKS),
        "arms": [*CONTROL_ARMS, *PRIOR_ARMS],
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "design_control_profile": {"model": "gpt-5.6", "reasoning_effort": "xhigh"},
        "rounds": 1,
        "primary_endpoint": "paired_raw_first_hypothesis_hidden_roc_auc",
        "secondary_endpoints": [
            "public_selected_final_hidden_roc_auc",
            "public_roc_auc",
            "invalid_candidate_rate",
            "tokens",
            "wall_time_seconds",
            "source_to_trace_citation_coverage",
            "prior_use_modified_or_rejected_rate",
        ],
        "invalid_candidate_primary_policy": "frozen_incumbent_utility",
        "prior_delivery_mode": "full_probability_distribution",
        "probabilities_visible_to_agent": True,
        "sampled_predictive_states_used": False,
        "candidate_slate_used": False,
        "reranking_used": False,
        "prior_replicates_per_task_framework_pair": PRIOR_REPLICATES,
        "control_replicates_per_task_framework_pair": CONTROL_REPLICATES,
        "prior_pair_count": EXPECTED_TASK_COUNT * len(FRAMEWORKS) * PRIOR_REPLICATES,
        "control_pair_count": EXPECTED_TASK_COUNT * len(FRAMEWORKS) * CONTROL_REPLICATES,
        "cells_per_task_framework": 16,
        "cell_count": len(cells),
        "expected_model_call_count": len(cells) * 2,
        "cell_counts": [
            {"family": key[0], "framework": key[1], "arm": key[2], "count": value}
            for key, value in sorted(counts.items())
        ],
        "common_random_number_function": None,
        "startup_seed_function": None,
        "execution_order_function": "sha256(priorbench-v2-execution-order|cell_id)",
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
        "agent_mount_allowed_after_this_freeze": True,
        "cells": cells,
        "next_gate": "execute_cells_without_manifest_changes",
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
