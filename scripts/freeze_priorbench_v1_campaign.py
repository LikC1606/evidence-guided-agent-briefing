#!/usr/bin/env python3
"""Freeze the 192-cell PriorBench v1 campaign before any agent call."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_fixed_prior_campaign import fixed_startup_seed
from scripts.startup_belief import _predictive_draw
from scripts.task_prior_contracts import atomic_write_json


CONTRACT = "egab.priorbench_v1_campaign.v1"
OWNER_SUITE_CONTRACT = "egab.priorbench_v1_owner_packages.v1"
ARM_SUITE_CONTRACT = "egab.priorbench_v1_arm_suite.v1"
FRAMEWORKS = ("autoresearch", "deepscientist")
PRIOR_ARMS = ("LITERATURE_PRIOR", "UNIFORM_PRIOR")
CONTROL_ARMS = ("NATIVE", "EVIDENCE_ONLY")
FACTOR_ID = "P001"
UNIFORM_PROBABILITY = 0.5
STRATUM_QUOTAS = {"discordant": 3, "shared_true": 2, "shared_false": 1}
CONTROL_REPLICATES = 2
MAXIMUM_REPLICATE_ID = 100_000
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


def _stratum(draw: float, literature_probability: float) -> str:
    lower = min(UNIFORM_PROBABILITY, literature_probability)
    upper = max(UNIFORM_PROBABILITY, literature_probability)
    if draw < lower:
        return "shared_true"
    if draw < upper:
        return "discordant"
    return "shared_false"


def _stratum_probability(stratum: str, literature_probability: float) -> float:
    weights = {
        "shared_true": min(UNIFORM_PROBABILITY, literature_probability),
        "discordant": abs(UNIFORM_PROBABILITY - literature_probability),
        "shared_false": 1.0 - max(UNIFORM_PROBABILITY, literature_probability),
    }
    return weights[stratum]


def select_crn_pairs(
    *, task_id: str, framework: str, literature_probability: float
) -> list[dict[str, object]]:
    if framework not in FRAMEWORKS:
        raise ValueError("unsupported PriorBench framework")
    if not 0.0 < literature_probability < 1.0:
        raise ValueError("literature probability must be interior")
    if math.isclose(literature_probability, UNIFORM_PROBABILITY, abs_tol=1e-12):
        raise ValueError("PriorBench literature prior must be non-neutral")
    selected: list[dict[str, object]] = []
    counts = {name: 0 for name in STRATUM_QUOTAS}
    for replicate_id in range(1, MAXIMUM_REPLICATE_ID + 1):
        startup_seed = fixed_startup_seed(task_id, framework, replicate_id)
        draw, draw_sha256 = _predictive_draw(
            task_id=task_id, seed=startup_seed, factor_id=FACTOR_ID
        )
        stratum = _stratum(draw, literature_probability)
        if counts[stratum] >= STRATUM_QUOTAS[stratum]:
            continue
        counts[stratum] += 1
        literature_state = "true" if draw < literature_probability else "false"
        uniform_state = "true" if draw < UNIFORM_PROBABILITY else "false"
        selected.append(
            {
                "replicate_id": replicate_id,
                "startup_seed": startup_seed,
                "common_random_number": draw,
                "draw_sha256": draw_sha256,
                "stratum": stratum,
                "stratum_rank": counts[stratum],
                "natural_stratum_probability": _stratum_probability(
                    stratum, literature_probability
                ),
                "literature_sampled_state": literature_state,
                "uniform_sampled_state": uniform_state,
            }
        )
        if counts == STRATUM_QUOTAS:
            return sorted(selected, key=lambda row: int(row["replicate_id"]))
    raise ValueError("unable to fill PriorBench CRN strata")


def _cell_id(payload: dict[str, Any]) -> str:
    return f"cell-{_canonical_sha256(payload)[:16]}"


def build_cells(
    *, package_root: Path, owner_suite: dict[str, Any], arm_suite: dict[str, Any]
) -> list[dict[str, Any]]:
    arm_rows = {str(row["task_id"]): row for row in arm_suite["tasks"]}
    cells: list[dict[str, Any]] = []
    for build in owner_suite["tasks"]:
        task_id = str(build["task_id"])
        family = str(build["family"])
        arm_row = arm_rows.get(task_id)
        if arm_row is None:
            raise ValueError(f"PriorBench arm suite lacks task: {task_id}")
        prior = _load_json(package_root / task_id / "predictive_prior.json")
        factors = prior.get("factors")
        if not isinstance(factors, list) or len(factors) != 1:
            raise ValueError(f"PriorBench task must have one factor: {task_id}")
        probability = float(factors[0]["probability_true"])
        for framework in FRAMEWORKS:
            pairs = select_crn_pairs(
                task_id=task_id,
                framework=framework,
                literature_probability=probability,
            )
            for pair in pairs:
                pair_id = (
                    f"{task_id}:{framework}:prior:{int(pair['replicate_id']):05d}"
                )
                for arm in PRIOR_ARMS:
                    sampled_state = (
                        pair["literature_sampled_state"]
                        if arm == "LITERATURE_PRIOR"
                        else pair["uniform_sampled_state"]
                    )
                    payload: dict[str, Any] = {
                        "task_id": task_id,
                        "family": family,
                        "framework": framework,
                        "arm": arm,
                        "comparison": "literature_vs_uniform",
                        "pair_id": pair_id,
                        "replicate_id": int(pair["replicate_id"]),
                        "rounds": 1,
                        "startup_seed": int(pair["startup_seed"]),
                        "factor_id": FACTOR_ID,
                        "common_random_number": pair["common_random_number"],
                        "draw_sha256": pair["draw_sha256"],
                        "stratum": pair["stratum"],
                        "stratum_rank": pair["stratum_rank"],
                        "natural_stratum_probability": pair[
                            "natural_stratum_probability"
                        ],
                        "literature_probability_true": probability,
                        "uniform_probability_true": UNIFORM_PROBABILITY,
                        "expected_sampled_state": sampled_state,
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
                        "stratum": "control",
                        "stratum_rank": replicate_id,
                        "natural_stratum_probability": None,
                        "literature_probability_true": probability,
                        "uniform_probability_true": UNIFORM_PROBABILITY,
                        "expected_sampled_state": None,
                        "model": MODEL,
                        "reasoning_effort": REASONING_EFFORT,
                    }
                    payload["cell_id"] = _cell_id(payload)
                    cells.append(payload)
    if len(cells) != 192 or len({row["cell_id"] for row in cells}) != 192:
        raise ValueError("PriorBench campaign must contain 192 unique cells")
    ordered = sorted(
        cells,
        key=lambda row: _canonical_sha256(
            {"namespace": "priorbench-v1-execution-order", "cell_id": row["cell_id"]}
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
        row["arm_bundle_path"] = f"{task_id}/arms/{arm}"
    return ordered


def freeze_campaign(*, package_root: Path, output: Path) -> dict[str, Any]:
    root = package_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    owner_path = root / "OWNER_PACKAGE_SUITE.json"
    arm_path = root / "ARM_SUITE.json"
    owner = _load_json(owner_path)
    arms = _load_json(arm_path)
    if owner.get("contract_version") != OWNER_SUITE_CONTRACT:
        raise ValueError("invalid PriorBench owner package suite")
    if arms.get("contract_version") != ARM_SUITE_CONTRACT:
        raise ValueError("invalid PriorBench arm suite")
    for payload in (owner, arms):
        if payload.get("target_agent_calls_seen") is not False:
            raise ValueError("campaign freeze must precede target agent calls")
        if payload.get("target_metrics_computed") is not False:
            raise ValueError("campaign freeze must precede target metrics")
        if payload.get("agent_mount_allowed") is not False:
            raise ValueError("agent mount must remain blocked before campaign freeze")
    if set(owner["task_ids"]) != {
        str(row["task_id"]) for row in arms["tasks"]
    }:
        raise ValueError("PriorBench owner and arm task sets differ")
    for row in arms["tasks"]:
        for arm, declared in row["arms"].items():
            actual = _sha256(
                root / str(row["task_id"]) / "arms" / arm / "arm_manifest.json"
            )
            if actual != declared["manifest_sha256"]:
                raise ValueError("PriorBench arm manifest hash mismatch")
    cells = build_cells(package_root=root, owner_suite=owner, arm_suite=arms)
    counts = Counter(
        (str(row["family"]), str(row["framework"]), str(row["arm"]))
        for row in cells
    )
    report = {
        "contract_version": CONTRACT,
        "status": "frozen_before_first_priorbench_agent_call",
        "package_root": str(root),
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
        ],
        "invalid_candidate_primary_policy": "frozen_incumbent_utility",
        "stratum_quotas_per_task_framework": STRATUM_QUOTAS,
        "stratum_weighting": "natural_probabilities_not_sample_quotas",
        "control_replicates_per_task_framework_arm": CONTROL_REPLICATES,
        "cells_per_task_framework": 16,
        "cell_count": len(cells),
        "expected_model_call_count": len(cells) * 2,
        "cell_counts": [
            {
                "family": key[0],
                "framework": key[1],
                "arm": key[2],
                "count": value,
            }
            for key, value in sorted(counts.items())
        ],
        "common_random_number_function": "egab.predictive_state.v1_sha256_uint64",
        "startup_seed_function": "sha256(task_id|framework|replicate_id)_uint64_mod_2^31",
        "execution_order_function": "sha256(priorbench-v1-execution-order|cell_id)",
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
