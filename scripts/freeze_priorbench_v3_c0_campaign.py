#!/usr/bin/env python3
"""Freeze, baseline, and finalize the PriorBench-C0 AutoResearch pilot."""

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

from scripts.generate_predictive_prior_arms import MAIN_ARMS
from scripts.run_fixed_prior_campaign import _execution_codex_config_sha256
from scripts.task_prior_contracts import atomic_write_json


DESIGN_CONTRACT = "egab.priorbench_v3_c0_design.v1"
BASELINE_CONTRACT = "egab.priorbench_v3_c0_baselines.v1"
CAMPAIGN_CONTRACT = "egab.priorbench_v3_c0_campaign.v1"
PREPARATION_CONTRACT = "egab.priorbench_v3_c0_preparation.v1"
ARM_SUITE_CONTRACT = "egab.priorbench_v3_c0_arm_suite.v1"
REPLICATES = 3
FRAMEWORK = "autoresearch"
MODEL = "gpt-5.6-terra"
REASONING_EFFORT = "medium"
ROUNDS = 1


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _key(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()


def build_cell_blueprint(task_ids: list[str]) -> list[dict[str, object]]:
    cells: list[dict[str, object]] = []
    for task_id in sorted(task_ids):
        for arm in MAIN_ARMS:
            for replicate_id in range(1, REPLICATES + 1):
                identity = f"{task_id}|{FRAMEWORK}|{arm}|{replicate_id}"
                cells.append(
                    {
                        "cell_id": f"pb3-{_key(identity)[:16]}",
                        "task_id": task_id,
                        "framework": FRAMEWORK,
                        "arm": arm,
                        "replicate_id": replicate_id,
                        "rounds": ROUNDS,
                        "phase": "confirmatory",
                        "counted": True,
                        "model": MODEL,
                        "reasoning_effort": REASONING_EFFORT,
                        "execution_key": _key(
                            "priorbench-v3-c0-execution-order", identity
                        ),
                    }
                )
    ordered = sorted(cells, key=lambda row: str(row["execution_key"]))
    for index, row in enumerate(ordered, start=1):
        row["execution_order"] = index
    return ordered


def freeze_design(*, package_root: Path, output: Path) -> dict[str, object]:
    root = package_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    preparation_path = root / "PRIORBENCH_V3_C0_PREPARATION.json"
    owner_path = root / "OWNER_PACKAGE_SUITE.json"
    arm_path = root / "ARM_SUITE_V3.json"
    preparation = _load(preparation_path)
    owner = _load(owner_path)
    arms = _load(arm_path)
    if preparation.get("contract_version") != PREPARATION_CONTRACT:
        raise ValueError("invalid PriorBench-C0 preparation contract")
    if arms.get("contract_version") != ARM_SUITE_CONTRACT:
        raise ValueError("invalid PriorBench-C0 arm suite contract")
    if any(
        payload.get(field) is not False
        for payload in (preparation, owner, arms)
        for field in ("target_agent_calls_seen", "target_metrics_computed")
    ):
        raise ValueError("PriorBench-C0 design must precede target calls and metrics")
    task_ids = [str(value) for value in preparation["task_ids"]]
    if set(task_ids) != set(str(value) for value in owner["task_ids"]):
        raise ValueError("PriorBench-C0 owner task set mismatch")
    arm_rows = {str(row["task_id"]): row for row in arms["tasks"]}
    cells = build_cell_blueprint(task_ids)
    for cell in cells:
        task_id = str(cell["task_id"])
        arm = str(cell["arm"])
        task_root = root / task_id
        build = _load(task_root / "build_manifest.json")
        cell.update(
            {
                "agent_seed_path": f"{task_id}/agent_seed",
                "owner_eval_path": f"{task_id}/owner_eval",
                "arm_bundle_path": f"{task_id}/arms_v3/{arm}",
                "task_build_manifest_sha256": _sha256(
                    task_root / "build_manifest.json"
                ),
                "evaluator_sha256": build["evaluator_sha256"],
                "arm_manifest_sha256": arm_rows[task_id]["arms"][arm][
                    "manifest_sha256"
                ],
                "task_conditioning_audit_sha256": arm_rows[task_id][
                    "task_conditioning_audit_sha256"
                ],
            }
        )
    report = {
        "contract_version": DESIGN_CONTRACT,
        "status": "frozen_before_starter_baselines_or_agent_calls",
        "package_root": str(root),
        "preparation_sha256": _sha256(preparation_path),
        "owner_package_suite_sha256": _sha256(owner_path),
        "arm_suite_sha256": _sha256(arm_path),
        "framework": FRAMEWORK,
        "arms": list(MAIN_ARMS),
        "replicates_per_task_arm": REPLICATES,
        "rounds": ROUNDS,
        "cell_count": len(cells),
        "expected_model_call_count": len(cells) * 2,
        "primary_comparison": "LITERATURE_PRIOR_minus_UNIFORM_PRIOR",
        "secondary_comparisons": [
            "LITERATURE_PRIOR_minus_NATIVE",
            "EVIDENCE_ONLY_minus_NATIVE",
        ],
        "primary_endpoint": "raw_first_hypothesis_hidden_roc_auc",
        "invalid_candidate_policy": "frozen_incumbent_hidden_utility",
        "task_ids": task_ids,
        "cells": cells,
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
        "task_or_arm_selection_after_baseline_allowed": False,
    }
    if len(cells) != len(task_ids) * len(MAIN_ARMS) * REPLICATES:
        raise ValueError("PriorBench-C0 cell count mismatch")
    atomic_write_json(destination, report)
    return report


def score_baselines(
    *, package_root: Path, design_path: Path, python: Path, output: Path
) -> dict[str, object]:
    root = package_root.expanduser().resolve()
    design_file = design_path.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    design = _load(design_file)
    if design.get("contract_version") != DESIGN_CONTRACT:
        raise ValueError("invalid PriorBench-C0 design contract")
    if design.get("status") != "frozen_before_starter_baselines_or_agent_calls":
        raise ValueError("PriorBench-C0 design is not frozen")
    evaluation_root = destination.parent / "pb3_c0_baseline_evaluations"
    if evaluation_root.exists():
        raise FileExistsError(evaluation_root)
    evaluation_root.mkdir(parents=True)
    rows: list[dict[str, object]] = []
    for task_id in design["task_ids"]:
        task_root = root / str(task_id)
        owner = task_root / "owner_eval"
        output_dir = evaluation_root / str(task_id)
        command = [
            str(python.expanduser().resolve()),
            str(owner / "launcher.py"),
            "--task-id",
            str(task_id),
            "--phase",
            "confirmatory",
            "--experiment-root",
            "priorbench-v3-c0-starter-baseline",
            "--owner-evaluator-root",
            str(owner),
            "--workspace",
            str(task_root / "agent_seed"),
            "--output-dir",
            str(output_dir),
        ]
        completed = subprocess.run(
            command, capture_output=True, text=True, check=False, timeout=180
        )
        if completed.returncode != 0:
            raise RuntimeError(
                f"starter baseline failed for {task_id}: {completed.stderr[-1000:]}"
            )
        metrics_path = output_dir / "metrics.json"
        metrics = _load(metrics_path)
        build = _load(task_root / "build_manifest.json")
        if metrics.get("status") != "ok" or metrics.get("submission_valid") is not True:
            raise ValueError(f"starter baseline is invalid: {task_id}")
        if metrics.get("evaluator_sha256") != build.get("evaluator_sha256"):
            raise ValueError(f"starter evaluator hash mismatch: {task_id}")
        rows.append(
            {
                "task_id": task_id,
                "roc_auc": metrics["roc_auc"],
                "average_precision": metrics["average_precision"],
                "evaluator_sha256": metrics["evaluator_sha256"],
                "metrics_sha256": _sha256(metrics_path),
            }
        )
    report = {
        "contract_version": BASELINE_CONTRACT,
        "status": "scored_after_design_freeze_before_agent_calls",
        "design_sha256": _sha256(design_file),
        "task_count": len(rows),
        "tasks": rows,
        "target_agent_calls_seen": False,
        "baseline_used_for_task_or_arm_selection": False,
    }
    atomic_write_json(destination, report)
    return report


def freeze_campaign(
    *,
    package_root: Path,
    design_path: Path,
    baseline_path: Path,
    codex_binary: Path,
    execution_codex_home: Path,
    python: Path,
    autoresearch_root: Path,
    output: Path,
) -> dict[str, object]:
    root = package_root.expanduser().resolve()
    design_file = design_path.expanduser().resolve()
    baseline_file = baseline_path.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    design = _load(design_file)
    baselines = _load(baseline_file)
    if design.get("contract_version") != DESIGN_CONTRACT:
        raise ValueError("invalid PriorBench-C0 design contract")
    if baselines.get("contract_version") != BASELINE_CONTRACT:
        raise ValueError("invalid PriorBench-C0 baseline contract")
    if baselines.get("design_sha256") != _sha256(design_file):
        raise ValueError("PriorBench-C0 baselines are not bound to the design")
    baseline_by_task = {str(row["task_id"]): row for row in baselines["tasks"]}
    if set(baseline_by_task) != set(str(value) for value in design["task_ids"]):
        raise ValueError("PriorBench-C0 baseline task set mismatch")
    cells = []
    for source in design["cells"]:
        row = dict(source)
        row["baseline_metric"] = baseline_by_task[str(row["task_id"])]["roc_auc"]
        cells.append(row)
    code_root = Path(__file__).resolve().parent
    code_files = (
        "condition_task_prior.py",
        "task_conditioned_reference_class.py",
        "run_fixed_prior_agent_round.py",
        "run_fixed_prior_campaign.py",
        "run_task_belief_agent_round.py",
        "freeze_priorbench_v3_c0_campaign.py",
    )
    codex = codex_binary.expanduser().resolve()
    home = execution_codex_home.expanduser().resolve()
    report = {
        "contract_version": CAMPAIGN_CONTRACT,
        "status": "frozen_before_first_target_agent_call",
        "package_root": str(root),
        "design_sha256": _sha256(design_file),
        "baseline_sha256": _sha256(baseline_file),
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "framework": FRAMEWORK,
        "rounds": ROUNDS,
        "arms": list(MAIN_ARMS),
        "replicates_per_task_arm": REPLICATES,
        "cell_count": len(cells),
        "expected_model_call_count": len(cells) * 2,
        "primary_comparison": design["primary_comparison"],
        "secondary_comparisons": design["secondary_comparisons"],
        "primary_endpoint": design["primary_endpoint"],
        "analysis_rule": (
            "Equal-weight task mean of arm means; report each task, invalid rates, "
            "and all raw candidates without post-hoc task exclusion."
        ),
        "pilot_gate": {
            "literature_minus_uniform_mean_positive": True,
            "literature_minus_native_mean_positive": True,
            "positive_task_count_for_literature_minus_uniform": 2,
            "literature_invalid_rate_minus_uniform_at_most": 0.15,
        },
        "codex_binary": str(codex),
        "codex_binary_sha256": _sha256(codex),
        "execution_codex_home": str(home),
        "execution_codex_config_sha256": _execution_codex_config_sha256(
            home / "config.toml"
        ),
        "python": str(python.expanduser().resolve()),
        "autoresearch_root": str(autoresearch_root.expanduser().resolve()),
        "source_code_sha256": {
            name: _sha256(code_root / name) for name in code_files
        },
        "cells": cells,
        "target_agent_calls_seen": False,
        "target_metrics_computed": False,
        "reranking_used": False,
        "candidate_set_used": False,
        "online_prior_update": False,
    }
    atomic_write_json(destination, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    design = subparsers.add_parser("design")
    design.add_argument("--package-root", type=Path, required=True)
    design.add_argument("--output", type=Path, required=True)
    baseline = subparsers.add_parser("score-baselines")
    baseline.add_argument("--package-root", type=Path, required=True)
    baseline.add_argument("--design", type=Path, required=True)
    baseline.add_argument("--python", type=Path, required=True)
    baseline.add_argument("--output", type=Path, required=True)
    campaign = subparsers.add_parser("campaign")
    campaign.add_argument("--package-root", type=Path, required=True)
    campaign.add_argument("--design", type=Path, required=True)
    campaign.add_argument("--baselines", type=Path, required=True)
    campaign.add_argument("--codex-binary", type=Path, required=True)
    campaign.add_argument("--execution-codex-home", type=Path, required=True)
    campaign.add_argument("--python", type=Path, required=True)
    campaign.add_argument("--autoresearch-root", type=Path, required=True)
    campaign.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.command == "design":
        report = freeze_design(package_root=args.package_root, output=args.output)
    elif args.command == "score-baselines":
        report = score_baselines(
            package_root=args.package_root,
            design_path=args.design,
            python=args.python,
            output=args.output,
        )
    else:
        report = freeze_campaign(
            package_root=args.package_root,
            design_path=args.design,
            baseline_path=args.baselines,
            codex_binary=args.codex_binary,
            execution_codex_home=args.execution_codex_home,
            python=args.python,
            autoresearch_root=args.autoresearch_root,
            output=args.output,
        )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
