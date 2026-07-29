#!/usr/bin/env python3
"""Freeze DeepScientist CRNs and run the V14 discordant transfer pilot."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.freeze_pmlb_predictive_v14_crn import STRATUM_QUOTAS
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    fixed_startup_seed,
    run_fixed_cell,
)
from scripts.run_pmlb_ordered_shape_v14_confirmatory import (
    ARMS,
    DS_ROOT,
    EXECUTION_CODEX_HOME,
    MODEL,
    REASONING_EFFORT,
    REMOTE_EXPERIMENT_ROOT,
    _stable_codex_config_sha256,
)
from scripts.startup_belief import _predictive_draw, sample_predictive_state
from scripts.task_prior_contracts import atomic_write_json


FRAMEWORK = "deepscientist"
FACTOR_ID = "P001"
UNIFORM_PROBABILITY = 0.5
CRN_NAME = "DEEPSCIENTIST_V14_CRN_PROTOCOL.json"
PILOT_NAME = "DEEPSCIENTIST_PILOT_CONTRACT.json"
CRN_VERSION = "egab.pmlb_ordered_shape_v14_deepscientist_crn.v1"
PILOT_VERSION = "egab.pmlb_ordered_shape_v14_deepscientist_pilot.v1"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _stratum(draw: float, literature_probability: float) -> str:
    if draw < UNIFORM_PROBABILITY:
        return "shared_true"
    if draw < literature_probability:
        return "literature_only_true"
    return "shared_false"


def select_deepscientist_crn_replicates(
    *, task_id: str, literature_probability: float
) -> tuple[list[dict[str, object]], int]:
    if not UNIFORM_PROBABILITY < literature_probability < 1.0:
        raise ValueError("literature probability must be strictly between 0.5 and 1")
    selected: list[dict[str, object]] = []
    counts = {name: 0 for name in STRATUM_QUOTAS}
    for replicate_id in range(1, 100_001):
        startup_seed = fixed_startup_seed(task_id, FRAMEWORK, replicate_id)
        draw, draw_sha256 = _predictive_draw(
            task_id=task_id, seed=startup_seed, factor_id=FACTOR_ID
        )
        stratum = _stratum(draw, literature_probability)
        if counts[stratum] >= STRATUM_QUOTAS[stratum]:
            continue
        counts[stratum] += 1
        selected.append(
            {
                "task_id": task_id,
                "framework": FRAMEWORK,
                "replicate_id": replicate_id,
                "startup_seed": startup_seed,
                "factor_id": FACTOR_ID,
                "common_random_number": draw,
                "draw_sha256": draw_sha256,
                "stratum": stratum,
                "stratum_rank": counts[stratum],
            }
        )
        if counts == STRATUM_QUOTAS:
            selected.sort(key=lambda row: int(row["replicate_id"]))
            return selected, replicate_id
    raise ValueError("unable to fill DeepScientist CRN strata")


def _cell_root(root: Path, cell: FixedPriorCell) -> Path:
    digest = hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
    return root / "campaigns" / "development" / f"cell-{digest}"


def _cell(row: dict[str, Any], contract: dict[str, Any]) -> FixedPriorCell:
    task_id = str(row["task_id"])
    arm = str(row["arm"])
    replicate_id = int(row["replicate_id"])
    return FixedPriorCell(
        cell_id=(
            f"{contract['protocol_id']}|development|counted=false|{task_id}|"
            f"{FRAMEWORK}|{arm}|replicate_id={replicate_id}|rounds=1|attempt=1"
        ),
        task_id=task_id,
        framework=FRAMEWORK,
        arm=arm,
        seed=replicate_id,
        rounds=1,
        phase="development",
        allowed_edit_surface=("method.py",),
        metric_key="roc_auc",
        baseline_metric=float(contract["baseline_public_roc_auc"][task_id]),
        evaluator_sha256=str(contract["evaluator_sha256"][task_id]),
        counted=False,
        model=MODEL,
        reasoning_effort=REASONING_EFFORT,
    )


def prepare(*, suite_root: Path, arm_root: Path, output_root: Path) -> dict[str, object]:
    suite = suite_root.expanduser().resolve()
    arms = arm_root.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    suite_manifest_path = suite / "SUITE_MANIFEST.json"
    conditioned_path = suite / "ORDERED_SOURCE_CONDITIONED_PRIOR_BUILD.json"
    arm_build_path = arms / "ARM_BUILD_MANIFEST.json"
    suite_manifest = _load(suite_manifest_path)
    conditioned = _load(conditioned_path)
    arm_build = _load(arm_build_path)
    task_ids = [str(value) for value in suite_manifest.get("task_ids", [])]
    if suite_manifest.get("status") != "ready_for_native_headroom":
        raise ValueError("ordered-shape suite is not frozen")
    if conditioned.get("status") != "ready":
        raise ValueError("source-conditioned prior is not ready")
    if arm_build.get("status") != "ready_for_paired_pilot":
        raise ValueError("V14 arm bundle is not ready")
    if task_ids != [str(value) for value in arm_build.get("task_ids", [])]:
        raise ValueError("suite and arm task identities disagree")
    probability = float(conditioned["conditioned_probability_true"])

    crn_rows: list[dict[str, object]] = []
    maximum_scanned: dict[str, int] = {}
    for task_id in task_ids:
        rows, scanned = select_deepscientist_crn_replicates(
            task_id=task_id, literature_probability=probability
        )
        crn_rows.extend(rows)
        maximum_scanned[task_id] = scanned
    for task_id in task_ids:
        counts = Counter(
            str(row["stratum"]) for row in crn_rows if row["task_id"] == task_id
        )
        if counts != Counter(STRATUM_QUOTAS):
            raise ValueError(f"DeepScientist CRN quota mismatch: {task_id}")

    crn: dict[str, object] = {
        "contract_version": CRN_VERSION,
        "status": "frozen_before_deepscientist_treatment",
        "task_ids": task_ids,
        "framework": FRAMEWORK,
        "factor_id": FACTOR_ID,
        "uniform_probability_true": UNIFORM_PROBABILITY,
        "literature_probability_true": probability,
        "stratum_quotas_per_task": STRATUM_QUOTAS,
        "replicates_per_task": sum(STRATUM_QUOTAS.values()),
        "maximum_replicate_id_scanned": maximum_scanned,
        "selection_rule": (
            "For each task, scan positive DeepScientist replicate IDs and retain "
            "the earliest draws that fill every predeclared causal stratum."
        ),
        "autoresearch_outcomes_seen": True,
        "deepscientist_outcomes_seen": False,
        "deepscientist_arms_executed": False,
        "rows": crn_rows,
    }

    build_manifests = {
        task_id: _load(suite / task_id / "build_manifest.json")
        for task_id in task_ids
    }
    for task_id in task_ids:
        target_seed = output / "tasks" / task_id / "workspace_seed"
        shutil.copytree(suite / task_id / "agent_seed", target_seed)
        task_contract_path = target_seed / "task_contract.json"
        task_contract = _load(task_contract_path)
        task_contract["round_budget"] = 1
        atomic_write_json(task_contract_path, task_contract)
        for arm in ARMS:
            shutil.copytree(arms / task_id / arm, output / "arms" / task_id / arm)

    discordant = {
        str(row["task_id"]): row
        for row in crn_rows
        if row["stratum"] == "literature_only_true" and row["stratum_rank"] == 1
    }
    if set(discordant) != set(task_ids):
        raise ValueError("each task requires one frozen discordant DeepScientist pair")
    rows: list[dict[str, object]] = []
    order = 0
    for task_index, task_id in enumerate(task_ids):
        frozen = discordant[task_id]
        replicate_id = int(frozen["replicate_id"])
        startup_seed = int(frozen["startup_seed"])
        states: dict[str, str] = {}
        for arm in ARMS:
            prior = _load(output / "arms" / task_id / arm / "task_start_prior.json")
            card, _ = sample_predictive_state(
                task_id=task_id, seed=startup_seed, predictive_prior=prior
            )
            states[arm] = str(card["factors"][0]["sampled_state"])
        if states != {"UNIFORM_PRIOR": "false", "LITERATURE_PRIOR": "true"}:
            raise ValueError("selected DeepScientist pilot pair is not discordant")
        arm_order = ARMS if task_index % 2 == 0 else tuple(reversed(ARMS))
        for arm in arm_order:
            order += 1
            rows.append(
                {
                    "order": order,
                    "task_id": task_id,
                    "framework": FRAMEWORK,
                    "arm": arm,
                    "replicate_id": replicate_id,
                    "startup_seed": startup_seed,
                    "common_random_number": frozen["common_random_number"],
                    "draw_sha256": frozen["draw_sha256"],
                    "stratum": frozen["stratum"],
                    "stratum_rank": frozen["stratum_rank"],
                    "expected_sampled_state": states[arm],
                    "rounds": 1,
                    "counted": False,
                }
            )
    codex = shutil.which("codex")
    if codex is None:
        raise FileNotFoundError("local Codex executable was not found")
    analyzer_path = Path(__file__).with_name(
        "analyze_pmlb_ordered_shape_v14_deepscientist_pilot.py"
    )
    contract: dict[str, object] = {
        "contract_version": PILOT_VERSION,
        "protocol_id": "pmlb-ordered-shape-v14-deepscientist-discordant-pilot-20260724",
        "status": "frozen_before_deepscientist_pilot",
        "tier": "auxiliary_framework_transfer_mechanism_pilot",
        "research_question": (
            "Does the V14 probability-to-state-to-open-hypothesis mechanism transfer "
            "from AutoResearch to a real local DeepScientist copilot quest?"
        ),
        "task_ids": task_ids,
        "framework": FRAMEWORK,
        "arms": list(ARMS),
        "rounds": 1,
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "execution_phase": "development",
        "remote_evaluator_phase": "smoke",
        "hidden_evaluation_allowed": False,
        "automatic_retry": False,
        "primary_endpoint": "paired_first_round_public_roc_auc",
        "go_gate": (
            "Both Literature true-state cells generate ordered-shape hypotheses and "
            "beat their paired Uniform false-state candidate AUC with no invalid cell."
        ),
        "full_crn_frozen_before_pilot": True,
        "full_crn_pair_count": len(crn_rows),
        "autoresearch_results_used_as_deepscientist_cells": False,
        "deepscientist_outcomes_seen": False,
        "baseline_public_roc_auc": {
            task_id: build_manifests[task_id]["baseline_metric"]["public"]
            for task_id in task_ids
        },
        "evaluator_sha256": {
            task_id: build_manifests[task_id]["evaluator_sha256"]
            for task_id in task_ids
        },
        "source_suite_manifest_sha256": _sha256(suite_manifest_path),
        "source_conditioned_prior_sha256": _sha256(conditioned_path),
        "source_arm_build_sha256": _sha256(arm_build_path),
        "codex_binary_sha256": _sha256(Path(codex)),
        "execution_codex_home_config_sha256": _stable_codex_config_sha256(
            EXECUTION_CODEX_HOME
        ),
        "runner_script_sha256": _sha256(Path(__file__)),
        "analyzer_script_sha256": _sha256(analyzer_path),
        "remote_experiment_root": REMOTE_EXPERIMENT_ROOT,
        "rows": rows,
    }
    atomic_write_json(output / CRN_NAME, crn)
    atomic_write_json(output / PILOT_NAME, contract)
    return contract


def run_order(*, pilot_root: Path, order: int) -> dict[str, Any]:
    root = pilot_root.expanduser().resolve()
    contract = _load(root / PILOT_NAME)
    if contract.get("status") != "frozen_before_deepscientist_pilot":
        raise ValueError("DeepScientist pilot contract is not frozen")
    if contract.get("hidden_evaluation_allowed") is not False:
        raise ValueError("DeepScientist transfer pilot must remain public-only")
    if _sha256(Path(__file__)) != contract["runner_script_sha256"]:
        raise ValueError("DeepScientist pilot runner changed after freeze")
    analyzer_path = Path(__file__).with_name(
        "analyze_pmlb_ordered_shape_v14_deepscientist_pilot.py"
    )
    if _sha256(analyzer_path) != contract["analyzer_script_sha256"]:
        raise ValueError("DeepScientist pilot analyzer changed after freeze")
    rows = contract.get("rows")
    if not isinstance(rows, list):
        raise ValueError("DeepScientist pilot rows are missing")
    selected = next(
        (row for row in rows if isinstance(row, dict) and row.get("order") == order),
        None,
    )
    if selected is None:
        raise ValueError(f"unknown DeepScientist pilot order: {order}")
    for row in rows:
        if not isinstance(row, dict) or int(row["order"]) >= order:
            continue
        previous = _cell(row, contract)
        status_path = _cell_root(root, previous) / "cell_status.json"
        status = _load(status_path) if status_path.is_file() else {}
        if status.get("status") != "complete":
            raise RuntimeError(f"prior DeepScientist cell is incomplete: {row['order']}")

    cell = _cell(selected, contract)
    codex = shutil.which("codex")
    if codex is None:
        raise FileNotFoundError("local Codex executable was not found")
    if _sha256(Path(codex)) != contract["codex_binary_sha256"]:
        raise ValueError("local Codex binary changed after DeepScientist freeze")
    if _stable_codex_config_sha256(EXECUTION_CODEX_HOME) != contract[
        "execution_codex_home_config_sha256"
    ]:
        raise ValueError("stable Codex config changed after DeepScientist freeze")
    resources = FixedPriorCampaignResources(
        campaign_root=root / "campaigns" / "development",
        workspace_seed=root / "tasks" / cell.task_id / "workspace_seed",
        arm_bundle=root / "arms" / cell.task_id / cell.arm,
        codex_binary=Path(codex),
        execution_codex_home=EXECUTION_CODEX_HOME,
        python=DS_ROOT / ".venv" / "Scripts" / "python.exe",
        deepscientist_src=DS_ROOT,
        deepscientist_home_root=Path(r"D:\.egabds\pmlb-v14-ds-pilot"),
        deepscientist_home_template=Path(r"D:\My work\ds_local_codex_home"),
        autoresearch_root=Path(r"D:\My work\external_benchmarks\autoresearch"),
        remote_experiment_root=REMOTE_EXPERIMENT_ROOT,
        remote_job_namespace=root.name,
        agent_timeout_seconds=1200,
        remote_timeout_seconds=300,
        controller_public_validation=True,
        agent_public_evaluation_budget=0,
    )
    report = run_fixed_cell(cell, resources, max_new_rounds=1)
    report["deepscientist_pilot_order"] = order
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--suite-root", type=Path, required=True)
    prepare_parser.add_argument("--arm-root", type=Path, required=True)
    prepare_parser.add_argument("--output-root", type=Path, required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--pilot-root", type=Path, required=True)
    run_parser.add_argument("--order", type=int, required=True)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        report = prepare(
            suite_root=args.suite_root,
            arm_root=args.arm_root,
            output_root=args.output_root,
        )
    else:
        report = run_order(pilot_root=args.pilot_root, order=args.order)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if args.command == "prepare" or report.get("status") == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
