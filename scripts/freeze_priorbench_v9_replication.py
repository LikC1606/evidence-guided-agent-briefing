#!/usr/bin/env python3
"""Freeze the PriorBench-v9 fresh-task replicated AutoResearch campaign."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.prepare_priorbench_v9_replication import (
    ARM_SUITE_CONTRACT,
    PREPARATION_CONTRACT,
)
from scripts.run_fixed_prior_campaign import _execution_codex_config_sha256
from scripts.task_prior_contracts import atomic_write_json


DESIGN_CONTRACT = "egab.priorbench_v9_design.v1"
BASELINE_CONTRACT = "egab.priorbench_v9_baselines.v1"
CAMPAIGN_CONTRACT = "egab.priorbench_v9_campaign.v1"
ANALYSIS_PLAN_CONTRACT = "egab.priorbench_v9_analysis_plan.v1"
MAIN_ARMS = ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
MODEL = "gpt-5.6-terra"
REASONING_EFFORT = "medium"
FRAMEWORK = "autoresearch"
ROUNDS = 1
REPLICATES = 2


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _key(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def build_cell_blueprint(task_ids: list[str]) -> list[dict[str, object]]:
    blueprint: list[dict[str, object]] = []
    for task_id in task_ids:
        for arm in MAIN_ARMS:
            for replicate_id in range(1, REPLICATES + 1):
                identity = f"{task_id}|{FRAMEWORK}|{arm}|{replicate_id}"
                blueprint.append(
                    {
                        "cell_id": f"pb9-{_key(identity)[:16]}",
                        "task_id": task_id,
                        "framework": FRAMEWORK,
                        "arm": arm,
                        "replicate_id": replicate_id,
                        "rounds": ROUNDS,
                        "phase": "fresh_task_replicated_base_prior_pilot",
                        "counted": True,
                        "model": MODEL,
                        "reasoning_effort": REASONING_EFFORT,
                        "execution_key": _key("pb9-execution", identity),
                    }
                )
    blueprint.sort(key=lambda row: str(row["execution_key"]))
    for index, row in enumerate(blueprint, start=1):
        row["execution_order"] = index
    return blueprint


def freeze(
    *,
    package_root: Path,
    codex_binary: Path,
    execution_codex_home: Path,
    python: Path,
    autoresearch_root: Path,
) -> dict[str, Any]:
    root = package_root.expanduser().resolve()
    preparation = _load(root / "PRIORBENCH_V9_PREPARATION.json")
    arms = _load(root / "ARM_SUITE_V9.json")
    if preparation.get("contract_version") != PREPARATION_CONTRACT:
        raise ValueError("invalid PriorBench-v9 preparation")
    if arms.get("contract_version") != ARM_SUITE_CONTRACT:
        raise ValueError("invalid PriorBench-v9 arm suite")
    task_ids = [str(value) for value in preparation["pilot_task_ids"]]
    if len(task_ids) != 4 or len(set(task_ids)) != 4:
        raise ValueError("PriorBench-v9 requires four fresh tasks")
    if arms.get("probability_arms_receive_evidence_packet") is not False:
        raise ValueError("PriorBench-v9 probability arms leak result evidence")
    if arms.get("candidate_set_supplied") is not False or arms.get(
        "utility_bridge_supplied"
    ) is not False:
        raise ValueError("PriorBench-v9 contains a forbidden controller")
    for task in arms["tasks"]:
        for arm in MAIN_ARMS:
            row = task["arms"][arm]
            if row.get("evidence_enabled") is not False or row.get(
                "prior_enabled"
            ) is not True:
                raise ValueError("V9 primary arm isolation failed")

    paths = {
        "design": root / "PRIORBENCH_V9_DESIGN.json",
        "baselines": root / "PRIORBENCH_V9_BASELINES.json",
        "campaign": root / "PRIORBENCH_V9_CAMPAIGN.json",
        "analysis": root / "PRIORBENCH_V9_ANALYSIS_PLAN.json",
    }
    if any(path.exists() for path in paths.values()):
        raise FileExistsError("PriorBench-v9 campaign outputs already exist")

    blueprint = build_cell_blueprint(task_ids)
    design = {
        "contract_version": DESIGN_CONTRACT,
        "status": "frozen_before_baseline_scoring_or_agent_calls",
        "task_ids": task_ids,
        "arms": list(MAIN_ARMS),
        "replicates_per_task_arm": REPLICATES,
        "cell_count": len(blueprint),
        "primary_endpoint": "raw_first_hypothesis_hidden_roc_auc",
        "primary_comparison": "LITERATURE_PRIOR_minus_UNIFORM_PRIOR",
        "estimator": "equal_weight_mean_of_four_task_level_arm_mean_differences",
        "replicate_pairing": "within_task_by_frozen_replicate_id",
        "task_selection": "one_fresh_task_per_preexisting_generator_family",
        "cells": blueprint,
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
    }
    atomic_write_json(paths["design"], design)

    evaluation_root = root / "pb9_starter_baseline_evaluations"
    evaluation_root.mkdir()
    launcher = Path(__file__).with_name("priorbench_v5_owner_launcher.py")
    baseline_rows: list[dict[str, object]] = []
    for task_id in task_ids:
        task_root = root / task_id
        output_dir = evaluation_root / task_id
        completed = subprocess.run(
            [
                str(python.expanduser().resolve()),
                str(launcher),
                "--task-id",
                task_id,
                "--phase",
                "confirmatory",
                "--experiment-root",
                "priorbench-v9-starter-baseline",
                "--owner-evaluator-root",
                str(task_root / "owner_eval"),
                "--workspace",
                str(task_root / "agent_seed"),
                "--output-dir",
                str(output_dir),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=180,
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"PriorBench-v9 baseline failed: {task_id}: {completed.stderr[-1000:]}"
            )
        metrics_path = output_dir / "metrics.json"
        metrics = _load(metrics_path)
        build = _load(task_root / "build_manifest.json")
        if metrics.get("status") != "ok" or metrics.get("submission_valid") is not True:
            raise ValueError(f"PriorBench-v9 baseline is invalid: {task_id}")
        if metrics.get("evaluator_sha256") != build.get("evaluator_sha256"):
            raise ValueError(f"PriorBench-v9 evaluator hash mismatch: {task_id}")
        baseline_rows.append(
            {
                "task_id": task_id,
                "roc_auc": metrics["roc_auc"],
                "average_precision": metrics["average_precision"],
                "evaluator_sha256": metrics["evaluator_sha256"],
                "metrics_sha256": _sha256(metrics_path),
            }
        )
    baselines = {
        "contract_version": BASELINE_CONTRACT,
        "status": "scored_after_design_freeze_before_agent_calls",
        "design_sha256": _sha256(paths["design"]),
        "task_count": len(baseline_rows),
        "tasks": baseline_rows,
        "target_agent_calls_seen": False,
        "baseline_used_for_task_or_arm_selection": False,
    }
    atomic_write_json(paths["baselines"], baselines)

    by_task = {str(row["task_id"]): row for row in baseline_rows}
    arm_rows = {str(row["task_id"]): row for row in arms["tasks"]}
    cells: list[dict[str, object]] = []
    for source in blueprint:
        row = dict(source)
        task_id = str(row["task_id"])
        arm = str(row["arm"])
        task_root = root / task_id
        row.update(
            {
                "agent_seed_path": f"{task_id}/agent_seed",
                "owner_eval_path": f"{task_id}/owner_eval",
                "arm_bundle_path": f"{task_id}/arms_v9/{arm}",
                "task_build_manifest_sha256": _sha256(
                    task_root / "build_manifest.json"
                ),
                "arm_manifest_sha256": arm_rows[task_id]["arms"][arm][
                    "manifest_sha256"
                ],
                "baseline_metric": by_task[task_id]["roc_auc"],
                "evaluator_sha256": by_task[task_id]["evaluator_sha256"],
            }
        )
        cells.append(row)

    code_root = Path(__file__).resolve().parent
    code_files = (
        "generate_predictive_prior_arms.py",
        "run_fixed_prior_agent_round.py",
        "run_fixed_prior_campaign.py",
        "run_task_belief_agent_round.py",
        "run_priorbench_v1_campaign.py",
        "priorbench_v5_owner_launcher.py",
        "prepare_priorbench_v9_replication.py",
        "freeze_priorbench_v9_replication.py",
        "run_priorbench_v9_replication.py",
        "analyze_priorbench_v9_replication.py",
    )
    codex = codex_binary.expanduser().resolve()
    home = execution_codex_home.expanduser().resolve()
    campaign = {
        "contract_version": CAMPAIGN_CONTRACT,
        "status": "frozen_before_first_target_agent_call",
        "package_root": str(root),
        "design_sha256": _sha256(paths["design"]),
        "baseline_sha256": _sha256(paths["baselines"]),
        "selection_sha256": preparation["selection_sha256"],
        "property_freeze_sha256": preparation["property_freeze_sha256"],
        "property_result_sha256": preparation["property_result_sha256"],
        "predictive_prior_sha256": preparation["predictive_prior_sha256"],
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "framework": FRAMEWORK,
        "rounds": ROUNDS,
        "arms": list(MAIN_ARMS),
        "replicates_per_task_arm": REPLICATES,
        "cell_count": len(cells),
        "expected_model_call_count": len(cells) * 2,
        "primary_comparison": design["primary_comparison"],
        "primary_endpoint": design["primary_endpoint"],
        "pilot_gate": {
            "literature_minus_uniform_task_mean_positive": True,
            "minimum_positive_task_count": 3,
            "minimum_positive_replicate_pair_count": 6,
            "literature_invalid_rate_not_higher": True,
            "minimum_semantic_family_separations": 4,
            "minimum_literature_prior_used_count": 6,
        },
        "codex_binary": str(codex),
        "codex_binary_sha256": _sha256(codex),
        "execution_codex_home": str(home),
        "execution_codex_config_sha256": _execution_codex_config_sha256(
            home / "config.toml"
        ),
        "python": str(python.expanduser().resolve()),
        "autoresearch_root": str(autoresearch_root.expanduser().resolve()),
        "source_code_sha256": {name: _sha256(code_root / name) for name in code_files},
        "cells": cells,
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
        "literature_probability_true": preparation["literature_probability_true"],
        "uniform_probability_true": preparation["uniform_probability_true"],
        "probability_arms_receive_evidence_packet": False,
        "reranking_used": False,
        "candidate_set_used": False,
        "utility_bridge_used": False,
        "online_prior_update": False,
    }
    atomic_write_json(paths["campaign"], campaign)
    analysis = {
        "contract_version": ANALYSIS_PLAN_CONTRACT,
        "status": "frozen_before_first_target_agent_call",
        "campaign_sha256": _sha256(paths["campaign"]),
        "primary_endpoint": design["primary_endpoint"],
        "primary_comparison": design["primary_comparison"],
        "primary_estimator": design["estimator"],
        "secondary_estimator": "eight_within_task_replicate_pair_differences",
        "failure_policy": "starter_metric_intention_to_treat_no_automatic_retry",
        "manipulation_checks": [
            "posthoc_keyword_semantic_family_pair_difference",
            "frozen_prior_use_trace_decision",
        ],
        "pilot_gate": campaign["pilot_gate"],
        "task_cell_or_replicate_exclusion_after_freeze": False,
        "inferential_claim_allowed": False,
    }
    atomic_write_json(paths["analysis"], analysis)
    return campaign


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package-root", type=Path, required=True)
    parser.add_argument("--codex-binary", type=Path, required=True)
    parser.add_argument("--execution-codex-home", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--autoresearch-root", type=Path, required=True)
    args = parser.parse_args(argv)
    report = freeze(
        package_root=args.package_root,
        codex_binary=args.codex_binary,
        execution_codex_home=args.execution_codex_home,
        python=args.python,
        autoresearch_root=args.autoresearch_root,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
