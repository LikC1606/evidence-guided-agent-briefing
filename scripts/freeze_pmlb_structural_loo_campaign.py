#!/usr/bin/env python3
"""Freeze the source-group-held-out PMLB structural-prior campaign."""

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

from scripts.prepare_pmlb_structural_loo_gate import (
    PREPARATION_CONTRACT,
    PROTOCOL_CONTRACT,
    SUITE_CONTRACT,
)
from scripts.run_fixed_prior_campaign import _execution_codex_config_sha256
from scripts.task_prior_contracts import atomic_write_json


DESIGN_CONTRACT = "egab.pmlb_structural_loo_design.v1"
BASELINE_CONTRACT = "egab.pmlb_structural_loo_baselines.v1"
CAMPAIGN_CONTRACT = "egab.pmlb_structural_loo_campaign.v1"
ANALYSIS_PLAN_CONTRACT = "egab.pmlb_structural_loo_analysis_plan.v1"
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


def build_blueprint(suite: dict[str, Any]) -> list[dict[str, object]]:
    tasks = suite.get("tasks")
    if not isinstance(tasks, list) or not tasks:
        raise ValueError("PMLB structural LOO suite has no tasks")
    rows: list[dict[str, object]] = []
    for task in tasks:
        if not isinstance(task, dict):
            raise ValueError("PMLB structural LOO task must be an object")
        task_id = str(task.get("task_id") or "")
        source_group = str(task.get("target_source_group") or "")
        if not task_id or not source_group:
            raise ValueError("PMLB structural LOO task identity is incomplete")
        for arm in MAIN_ARMS:
            for replicate_id in range(1, REPLICATES + 1):
                identity = f"{task_id}|{FRAMEWORK}|{arm}|{replicate_id}"
                rows.append(
                    {
                        "cell_id": f"pmlb-loo-{_key(identity)[:16]}",
                        "task_id": task_id,
                        "source_group": source_group,
                        "framework": FRAMEWORK,
                        "arm": arm,
                        "replicate_id": replicate_id,
                        "rounds": ROUNDS,
                        "phase": "confirmatory",
                        "counted": True,
                        "model": MODEL,
                        "reasoning_effort": REASONING_EFFORT,
                        "execution_key": _key("pmlb-loo-execution", identity),
                    }
                )
    rows.sort(key=lambda row: str(row["execution_key"]))
    for index, row in enumerate(rows, start=1):
        row["execution_order"] = index
    return rows


def _score_baseline(
    *, task_root: Path, task_id: str, python: Path, output: Path
) -> dict[str, Any]:
    build = _load(task_root / "build_manifest.json")
    launcher = task_root / "owner_eval" / "launcher.py"
    completed = subprocess.run(
        [
            str(python),
            str(launcher),
            "--task-id",
            task_id,
            "--phase",
            "confirmatory",
            "--experiment-root",
            "pmlb-structural-loo-starter-baseline",
            "--owner-evaluator-root",
            str(task_root / "owner_eval"),
            "--workspace",
            str(task_root / "agent_seed"),
            "--output-dir",
            str(output),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
        timeout=180,
    )
    if completed.returncode != 0:
        raise RuntimeError(
            f"PMLB structural LOO baseline failed: {task_id}: "
            f"{completed.stderr[-1000:]}"
        )
    metrics_path = output / "metrics.json"
    metrics = _load(metrics_path)
    if metrics.get("status") != "ok" or metrics.get("submission_valid") is not True:
        raise ValueError(f"PMLB structural LOO starter baseline is invalid: {task_id}")
    if metrics.get("evaluator_sha256") != build.get("evaluator_sha256"):
        raise ValueError(f"PMLB structural LOO evaluator hash mismatch: {task_id}")
    return {
        "task_id": task_id,
        "roc_auc": float(metrics["roc_auc"]),
        "average_precision": float(metrics["average_precision"]),
        "evaluator_sha256": str(metrics["evaluator_sha256"]),
        "metrics_sha256": _sha256(metrics_path),
    }


def _validate_package(
    root: Path,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    preparation = _load(root / "PMLB_STRUCTURAL_LOO_PREPARATION.json")
    protocol = _load(root / "PMLB_STRUCTURAL_LOO_PROTOCOL.json")
    suite = _load(root / "PMLB_STRUCTURAL_LOO_SUITE.json")
    if preparation.get("contract_version") != PREPARATION_CONTRACT:
        raise ValueError("invalid PMLB structural LOO preparation")
    if protocol.get("contract_version") != PROTOCOL_CONTRACT:
        raise ValueError("invalid PMLB structural LOO protocol")
    if suite.get("contract_version") != SUITE_CONTRACT:
        raise ValueError("invalid PMLB structural LOO suite")
    if (
        preparation.get("target_agent_calls_seen") is not False
        or preparation.get("target_metrics_computed") is not False
    ):
        raise ValueError("PMLB structural LOO package is not prospectively frozen")
    if protocol.get("experimental_unit") != "source_group":
        raise ValueError("PMLB structural LOO primary unit must be source_group")
    if suite.get("task_count") != 13 or suite.get("source_group_count") != 7:
        raise ValueError(
            "PMLB structural LOO package must contain 13 tasks and 7 groups"
        )
    if (
        suite.get("target_agent_calls_seen") is not False
        or suite.get("target_metrics_computed") is not False
    ):
        raise ValueError("PMLB structural LOO suite contains target outcomes")
    return preparation, protocol, suite


def freeze(
    *,
    package_root: Path,
    output: Path,
    codex_binary: Path,
    execution_codex_home: Path,
    python: Path,
    autoresearch_root: Path,
) -> dict[str, Any]:
    package = package_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    preparation, protocol, suite = _validate_package(package)
    codex = codex_binary.expanduser().resolve()
    home = execution_codex_home.expanduser().resolve()
    owner_python = python.expanduser().resolve()
    autoresearch = autoresearch_root.expanduser().resolve()
    for required in (codex, owner_python, home / "config.toml", autoresearch):
        if not required.exists():
            raise FileNotFoundError(required)

    blueprint = build_blueprint(suite)
    if len(blueprint) != 13 * len(MAIN_ARMS) * REPLICATES:
        raise ValueError("PMLB structural LOO campaign must contain 52 cells")
    destination.mkdir(parents=True)
    paths = {
        "design": destination / "PMLB_STRUCTURAL_LOO_DESIGN.json",
        "baselines": destination / "PMLB_STRUCTURAL_LOO_BASELINES.json",
        "campaign": destination / "PMLB_STRUCTURAL_LOO_CAMPAIGN.json",
        "analysis": destination / "PMLB_STRUCTURAL_LOO_ANALYSIS_PLAN.json",
    }
    design = {
        "contract_version": DESIGN_CONTRACT,
        "status": "frozen_before_baseline_scoring_or_agent_calls",
        "package_root": str(package),
        "package_preparation_sha256": _sha256(
            package / "PMLB_STRUCTURAL_LOO_PREPARATION.json"
        ),
        "package_protocol_sha256": _sha256(
            package / "PMLB_STRUCTURAL_LOO_PROTOCOL.json"
        ),
        "package_suite_sha256": _sha256(package / "PMLB_STRUCTURAL_LOO_SUITE.json"),
        "task_count": 13,
        "source_group_count": 7,
        "arms": list(MAIN_ARMS),
        "replicates_per_task_arm": REPLICATES,
        "cell_count": len(blueprint),
        "primary_endpoint": protocol["primary_endpoint"],
        "primary_comparison": protocol["primary_comparison"],
        "experimental_unit": protocol["experimental_unit"],
        "primary_aggregation": protocol["primary_aggregation"],
        "cells": blueprint,
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
    }
    atomic_write_json(paths["design"], design)

    baseline_root = destination / "baseline_evaluations"
    baseline_root.mkdir()
    baseline_rows = [
        _score_baseline(
            task_root=package / str(task["task_id"]),
            task_id=str(task["task_id"]),
            python=owner_python,
            output=baseline_root / str(task["task_id"]),
        )
        for task in suite["tasks"]
    ]
    baselines = {
        "contract_version": BASELINE_CONTRACT,
        "status": "scored_after_design_freeze_before_agent_calls",
        "design_sha256": _sha256(paths["design"]),
        "task_count": len(baseline_rows),
        "tasks": baseline_rows,
        "target_agent_calls_seen": False,
        "baseline_used_for_task_or_arm_selection": False,
        "baseline_role": "invalid_candidate_intention_to_treat_fallback_only",
    }
    atomic_write_json(paths["baselines"], baselines)

    baselines_by_task = {str(row["task_id"]): row for row in baseline_rows}
    suite_by_task = {str(row["task_id"]): row for row in suite["tasks"]}
    cells: list[dict[str, object]] = []
    for source in blueprint:
        row = dict(source)
        task_id = str(row["task_id"])
        arm = str(row["arm"])
        task_root = package / task_id
        arm_root = task_root / "arms_loo" / arm
        manifest = _load(arm_root / "arm_manifest.json")
        if (
            manifest.get("evidence_enabled") is not True
            or manifest.get("prior_enabled") is not True
        ):
            raise ValueError("PMLB structural LOO probability arm is incomplete")
        if manifest.get("model_calls_per_round") != 2:
            raise ValueError(
                "PMLB structural LOO arm changed its two-stage call budget"
            )
        if manifest.get("agent_startup_knowledge_bytes", 12_001) > 12_000:
            raise ValueError("PMLB structural LOO startup knowledge exceeds 12KB")
        suite_task = suite_by_task[task_id]
        baseline = baselines_by_task[task_id]
        row.update(
            {
                "agent_seed_path": f"{task_id}/agent_seed",
                "owner_eval_path": f"{task_id}/owner_eval",
                "arm_bundle_path": f"{task_id}/arms_loo/{arm}",
                "task_build_manifest_sha256": _sha256(
                    task_root / "build_manifest.json"
                ),
                "arm_manifest_sha256": _sha256(arm_root / "arm_manifest.json"),
                "evidence_packet_sha256": manifest["evidence_packet_sha256"],
                "baseline_metric": baseline["roc_auc"],
                "evaluator_sha256": baseline["evaluator_sha256"],
                "factor_probabilities": suite_task["factor_probabilities"],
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
        "pmlb_gametes_owner_launcher.py",
        "prepare_pmlb_structural_loo_gate.py",
        "freeze_pmlb_structural_loo_campaign.py",
        "run_pmlb_structural_loo_campaign.py",
        "analyze_pmlb_structural_loo_campaign.py",
    )
    missing_code = [name for name in code_files if not (code_root / name).is_file()]
    if missing_code:
        raise FileNotFoundError(f"campaign code is incomplete: {missing_code}")
    campaign = {
        "contract_version": CAMPAIGN_CONTRACT,
        "status": "frozen_before_first_target_agent_call",
        "package_root": str(package),
        "output_root": str(destination),
        "design_sha256": _sha256(paths["design"]),
        "baseline_sha256": _sha256(paths["baselines"]),
        "package_preparation_sha256": design["package_preparation_sha256"],
        "package_protocol_sha256": design["package_protocol_sha256"],
        "package_suite_sha256": design["package_suite_sha256"],
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "framework": FRAMEWORK,
        "rounds": ROUNDS,
        "arms": list(MAIN_ARMS),
        "replicates_per_task_arm": REPLICATES,
        "task_count": 13,
        "source_group_count": 7,
        "cell_count": len(cells),
        "expected_primary_model_call_count": len(cells) * 2,
        "contingent_metric_blind_repair_call_limit": len(cells),
        "primary_comparison": protocol["primary_comparison"],
        "primary_endpoint": protocol["primary_endpoint"],
        "experimental_unit": protocol["experimental_unit"],
        "primary_aggregation": protocol["primary_aggregation"],
        "success_gate": protocol["success_gate"],
        "codex_binary": str(codex),
        "codex_binary_sha256": _sha256(codex),
        "execution_codex_home": str(home),
        "execution_codex_config_sha256": _execution_codex_config_sha256(
            home / "config.toml"
        ),
        "python": str(owner_python),
        "autoresearch_root": str(autoresearch),
        "source_code_sha256": {name: _sha256(code_root / name) for name in code_files},
        "cells": cells,
        "target_agent_calls_seen": False,
        "target_metrics_computed_before_design_freeze": False,
        "baseline_used_for_selection": False,
        "probability_arms_receive_byte_identical_evidence_within_task": True,
        "candidate_set_used": False,
        "reranking_used": False,
        "utility_bridge_used": False,
        "online_prior_update": False,
        "invalid_candidate_primary_policy": "frozen_starter_baseline_intention_to_treat",
    }
    atomic_write_json(paths["campaign"], campaign)
    analysis = {
        "contract_version": ANALYSIS_PLAN_CONTRACT,
        "status": "frozen_before_first_target_agent_call",
        "campaign_sha256": _sha256(paths["campaign"]),
        "primary_endpoint": protocol["primary_endpoint"],
        "primary_comparison": protocol["primary_comparison"],
        "experimental_unit": "source_group",
        "aggregation": protocol["primary_aggregation"],
        "statistical_test": protocol["statistical_test"],
        "success_gate": protocol["success_gate"],
        "failure_policy": campaign["invalid_candidate_primary_policy"],
        "task_or_cell_exclusion_after_freeze": False,
        "task_level_analysis_is_secondary": True,
    }
    atomic_write_json(paths["analysis"], analysis)
    return campaign


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--package-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--codex-binary", type=Path, required=True)
    parser.add_argument("--execution-codex-home", type=Path, required=True)
    parser.add_argument("--python", type=Path, required=True)
    parser.add_argument("--autoresearch-root", type=Path, required=True)
    args = parser.parse_args(argv)
    report = freeze(
        package_root=args.package_root,
        output=args.output,
        codex_binary=args.codex_binary,
        execution_codex_home=args.execution_codex_home,
        python=args.python,
        autoresearch_root=args.autoresearch_root,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
