#!/usr/bin/env python3
"""Build the frozen two-task PMLB GAMETES V13 AutoResearch pilot."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path, PurePosixPath
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_pmlb_gametes_v13_benchmarks import TASKS
from scripts.generate_predictive_prior_arms import (
    MAIN_ARMS,
    PREDICTIVE_ARM_CONTRACT,
    validate_predictive_prior_arm_manifest,
)
from scripts.plan_fixed_prior_blocks import build_randomized_replicate_blocks
from scripts.run_fixed_prior_agent_round import (
    AGENT_PROCESS_FAILURE_POLICY,
    FIXED_PRIOR_EXECUTION_MODEL,
    FIXED_PRIOR_REASONING_EFFORT,
    INVALID_CANDIDATE_POLICY,
    OPEN_PROPOSAL_SKILL_SHA256,
)
from scripts.run_fixed_prior_campaign import (
    _campaign_code_sha256,
    _prompt_template_sha256,
    _runner_code_sha256,
)
from scripts.task_prior_contracts import atomic_write_json


PROTOCOL_ID = "egab-pmlb-gametes-predictive-prior-v13"
REPLICATE_IDS = (1, 2, 3)
ROUND_BUDGET = 3
RANDOMIZATION_SEED = 20260724
PUBLIC_PROMOTION_THRESHOLD = 0.01
FINALIZATION_DIRECTORY = "v13_finalized_twostage"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _tree_sha256(root: Path) -> str:
    rows = [
        {"path": path.relative_to(root).as_posix(), "sha256": _sha256(path)}
        for path in sorted(value for value in root.rglob("*") if value.is_file())
    ]
    encoded = json.dumps(
        rows, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _safe_remote_root(value: str) -> str:
    path = PurePosixPath(value)
    if not path.is_absolute() or ".." in path.parts or str(path) == "/":
        raise ValueError("remote experiment root must be an absolute safe path")
    return path.as_posix().rstrip("/")


def _plan_rows(task_ids: list[str]) -> list[dict[str, object]]:
    task_blocks: dict[str, list[dict[str, object]]] = {}
    for index, task_id in enumerate(task_ids):
        task_blocks[task_id] = build_randomized_replicate_blocks(
            arms=MAIN_ARMS,
            replicate_ids=tuple(str(value) for value in REPLICATE_IDS),
            randomization_seed=RANDOMIZATION_SEED + index,
        )
    rows: list[dict[str, object]] = []
    batch = 0
    for replicate_id in REPLICATE_IDS:
        for position in range(1, len(MAIN_ARMS) + 1):
            batch += 1
            for task_id in task_ids:
                selected = next(
                    row
                    for row in task_blocks[task_id]
                    if row["replicate_id"] == str(replicate_id)
                    and row["block_position"] == position
                )
                rows.append(
                    {
                        "order": len(rows) + 1,
                        "batch": batch,
                        "task_id": task_id,
                        "framework": "autoresearch",
                        **selected,
                    }
                )
    return rows


def build(
    *, output: Path, suite_root: Path, remote_experiment_root: str
) -> dict[str, object]:
    root = output.expanduser().resolve()
    suite = suite_root.expanduser().resolve()
    if root.exists():
        raise FileExistsError(root)
    remote_root = _safe_remote_root(remote_experiment_root)
    suite_manifest = _load(suite / "SUITE_MANIFEST.json")
    task_ids = [spec.task_id for spec in TASKS]
    if suite_manifest.get("task_ids") != task_ids:
        raise ValueError("PMLB GAMETES suite task identity mismatch")
    if suite_manifest.get("treatment_outcomes_seen") is not False:
        raise ValueError("V13 pilot must be frozen before treatment outcomes")

    baselines: dict[str, float] = {}
    evaluators: dict[str, str] = {}
    arm_hashes: dict[str, dict[str, str]] = {}
    workspace_hashes: dict[str, str] = {}
    for task_id in task_ids:
        snapshot = suite / task_id
        build_manifest = _load(snapshot / "build_manifest.json")
        finalization = snapshot / FINALIZATION_DIRECTORY
        decision = _load(finalization / "FINALIZATION_DECISION.json")
        if (
            decision.get("status") != "admitted"
            or decision.get("task_id") != task_id
            or decision.get("arms") != list(MAIN_ARMS)
            or decision.get("treatment_arms_generated") is not True
        ):
            raise ValueError(f"V13 finalization is incomplete: {task_id}")
        baseline = build_manifest.get("baseline_metric")
        evaluator = build_manifest.get("evaluator_sha256")
        if not isinstance(baseline, dict) or not isinstance(
            baseline.get("public"), (int, float)
        ):
            raise ValueError(f"public baseline is missing: {task_id}")
        if not isinstance(evaluator, str) or len(evaluator) != 64:
            raise ValueError(f"evaluator hash is invalid: {task_id}")

        workspace = root / "tasks" / task_id / "workspace_seed"
        shutil.copytree(snapshot / "agent_seed", workspace)
        contract = _load(workspace / "task_contract.json")
        if contract.get("task_id") != task_id:
            raise ValueError(f"task contract mismatch: {task_id}")
        contract["round_budget"] = ROUND_BUDGET
        contract["public_promotion_threshold"] = PUBLIC_PROMOTION_THRESHOLD
        atomic_write_json(workspace / "task_contract.json", contract)
        workspace_hashes[task_id] = _tree_sha256(workspace)

        arm_hashes[task_id] = {}
        for arm in MAIN_ARMS:
            source = finalization / "arms" / arm
            manifest = _load(source / "arm_manifest.json")
            errors = validate_predictive_prior_arm_manifest(manifest)
            if (
                errors
                or manifest.get("contract_version") != PREDICTIVE_ARM_CONTRACT
                or manifest.get("task_id") != task_id
                or manifest.get("arm") != arm
                or manifest.get("model_calls_per_round") != 2
            ):
                raise ValueError(f"invalid V13 arm {task_id}/{arm}: {errors}")
            destination = root / "arms" / task_id / arm
            shutil.copytree(source, destination)
            arm_hashes[task_id][arm] = _tree_sha256(destination)
        baselines[task_id] = float(baseline["public"])
        evaluators[task_id] = evaluator

    rows = _plan_rows(task_ids)
    plan = {
        "contract_version": "egab.pmlb_gametes_v13_pilot_plan.v1",
        "randomization_seed": RANDOMIZATION_SEED,
        "paired_within_task_and_replicate": True,
        "parallelism": "two_task_matched_batches",
        "max_parallel_cells": 2,
        "model_sampling_seed": None,
        "rows": rows,
    }
    atomic_write_json(root / "PUBLIC_PILOT_PLAN.json", plan)
    execution = {
        "contract_version": "egab.pmlb_gametes_v13_execution.v1",
        "protocol_id": PROTOCOL_ID,
        "task_ids": task_ids,
        "frameworks": ["autoresearch"],
        "arms": list(MAIN_ARMS),
        "baseline_metric": baselines,
        "evaluator_sha256": evaluators,
        "execution_model": FIXED_PRIOR_EXECUTION_MODEL,
        "execution_reasoning_effort": FIXED_PRIOR_REASONING_EFFORT,
        "model_calls_per_round": 2,
        "trajectory_replicates_per_arm": len(REPLICATE_IDS),
        "rounds_per_trajectory": ROUND_BUDGET,
        "runner_code_sha256": _runner_code_sha256(),
        "campaign_code_sha256": _campaign_code_sha256(),
        "prompt_template_sha256": _prompt_template_sha256(),
        "open_proposal_skill_sha256": OPEN_PROPOSAL_SKILL_SHA256,
        "controller_public_validation": True,
        "agent_public_evaluation_budget": 0,
        "invalid_candidate_policy": INVALID_CANDIDATE_POLICY,
        "agent_process_failure_policy": AGENT_PROCESS_FAILURE_POLICY,
        "remote_experiment_root": remote_root,
        "phase": "development",
        "counted": True,
        "automatic_retry": False,
        "hidden_evaluation_allowed": False,
        "treatment_outcomes_seen": False,
        "primary_metric": "paired_first_round_hidden_normalized_improvement",
        "hidden_evaluation_gate": "all_public_cells_complete_and_frozen",
    }
    atomic_write_json(root / "execution_manifest.json", execution)
    audit: dict[str, object] = {
        "contract_version": "egab.pmlb_gametes_v13_pilot_build.v1",
        "status": "ready",
        "task_ids": task_ids,
        "cell_count": len(rows),
        "batch_count": len({int(row["batch"]) for row in rows}),
        "arm_count": len(MAIN_ARMS),
        "replicate_count": len(REPLICATE_IDS),
        "round_budget": ROUND_BUDGET,
        "model_calls_per_round": 2,
        "workspace_sha256": workspace_hashes,
        "arm_sha256": arm_hashes,
        "plan_sha256": _sha256(root / "PUBLIC_PILOT_PLAN.json"),
        "execution_manifest_sha256": _sha256(root / "execution_manifest.json"),
        "hidden_evaluation_allowed": False,
        "treatment_outcomes_seen": False,
    }
    atomic_write_json(root / "BUILD_AUDIT.json", audit)
    return audit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--suite-root", type=Path, required=True)
    parser.add_argument("--remote-experiment-root", required=True)
    args = parser.parse_args(argv)
    report = build(
        output=args.output,
        suite_root=args.suite_root,
        remote_experiment_root=args.remote_experiment_root,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
