#!/usr/bin/env python3
"""Prepare and run the excluded DREAM4 V14 discordant development pilot."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    fixed_startup_seed,
    run_fixed_cell,
)
from scripts.startup_belief import sample_predictive_state
from scripts.task_prior_contracts import atomic_write_json


MODEL = "gpt-5.6-terra"
REASONING_EFFORT = "medium"
FRAMEWORK = "autoresearch"
ARMS = ("UNIFORM_PRIOR", "LITERATURE_PRIOR")
REMOTE_EXPERIMENT_ROOT = "/workspace/air/egab_runs/dream4_predictive_v14_v4_20260724"
DS_ROOT = Path(r"D:\My work\DeepScientist-current")
EXECUTION_CODEX_HOME = Path(r"D:\My work\ds_runtime_codex_home_v14_fallback")
CONTRACT_NAME = "PILOT_CONTRACT.json"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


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
        metric_key="auprc",
        baseline_metric=float(contract["baseline_public_auprc"]),
        evaluator_sha256=str(contract["evaluator_sha256"]),
        counted=False,
        model=MODEL,
        reasoning_effort=REASONING_EFFORT,
    )


def prepare(
    *, suite_root: Path, arm_root: Path, frozen_crn_protocol: Path, output_root: Path
) -> dict[str, Any]:
    suite = suite_root.expanduser().resolve()
    arms = arm_root.expanduser().resolve()
    crn_path = frozen_crn_protocol.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    suite_manifest_path = suite / "SUITE_MANIFEST.json"
    arm_manifest_path = arms / "ARM_BUILD_MANIFEST.json"
    suite_manifest = _load(suite_manifest_path)
    arm_manifest = _load(arm_manifest_path)
    crn = _load(crn_path)
    if suite_manifest.get("status") != "ready_for_crn_freeze":
        raise ValueError("DREAM4 V14 suite is not frozen")
    if arm_manifest.get("status") != "ready_for_discordant_pilot":
        raise ValueError("DREAM4 V14 arms are not ready")
    if crn.get("status") != "frozen_before_treatment":
        raise ValueError("DREAM4 V14 CRNs are not frozen")
    if arm_manifest.get("source_crn_protocol_sha256") != _sha256(crn_path):
        raise ValueError("arm bundle is not bound to the selected CRN protocol")
    task_id = str(suite_manifest["development_task_id"])
    if task_id != str(crn["development_task_id"]):
        raise ValueError("development task identity mismatch")
    discordant = next(
        (
            row
            for row in crn["rows"]
            if row["task_id"] == task_id
            and row["stratum"] == "literature_only_true"
            and row["stratum_rank"] == 1
        ),
        None,
    )
    if discordant is None:
        raise ValueError("development task has no frozen discordant replicate")
    target_seed = output / "tasks" / task_id / "workspace_seed"
    shutil.copytree(suite / task_id / "agent_seed", target_seed)
    for arm in ARMS:
        shutil.copytree(arms / task_id / arm, output / "arms" / task_id / arm)
    replicate_id = int(discordant["replicate_id"])
    startup_seed = fixed_startup_seed(task_id, FRAMEWORK, replicate_id)
    if startup_seed != int(discordant["startup_seed"]):
        raise ValueError("frozen DREAM4 startup seed mismatch")
    expected_states: dict[str, str] = {}
    for arm in ARMS:
        prior = _load(output / "arms" / task_id / arm / "task_start_prior.json")
        card, _ = sample_predictive_state(
            task_id=task_id, seed=startup_seed, predictive_prior=prior
        )
        expected_states[arm] = str(card["factors"][0]["sampled_state"])
    if expected_states != {
        "UNIFORM_PRIOR": "false",
        "LITERATURE_PRIOR": "true",
    }:
        raise ValueError("selected DREAM4 replicate is not state-discordant")
    build_manifest = _load(suite / task_id / "build_manifest.json")
    rows = [
        {
            "order": order,
            "task_id": task_id,
            "framework": FRAMEWORK,
            "arm": arm,
            "replicate_id": replicate_id,
            "startup_seed": startup_seed,
            "common_random_number": discordant["common_random_number"],
            "draw_sha256": discordant["draw_sha256"],
            "stratum": discordant["stratum"],
            "expected_sampled_state": expected_states[arm],
            "rounds": 1,
            "counted": False,
        }
        for order, arm in enumerate(ARMS, 1)
    ]
    analyzer = Path(__file__).with_name("analyze_dream4_predictive_v14_pilot.py")
    contract = {
        "contract_version": "egab.dream4_predictive_v14_pilot.v1",
        "protocol_id": "dream4-predictive-v14-discordant-pilot-v1-20260724",
        "status": "frozen_before_development_execution",
        "tier": "auxiliary_development_mechanism_pilot",
        "research_question": (
            "Under one shared discordant draw, does the source-conditioned true state "
            "improve the first open directed-network hypothesis?"
        ),
        "null_hypothesis": (
            "The sampled nonlinear-structure state does not improve candidate public AUPRC."
        ),
        "alternative_hypothesis": (
            "The true state changes the open hypothesis and yields higher candidate public AUPRC."
        ),
        "task_id": task_id,
        "source_network_role": "permanently_excluded_development_case",
        "framework": FRAMEWORK,
        "arms": list(ARMS),
        "model": MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "rounds": 1,
        "primary_endpoint": "paired_first_round_candidate_public_auprc_delta",
        "go_gate": (
            "Both candidates are valid, use the frozen state card, generate distinct "
            "hypotheses, and Literature candidate AUPRC exceeds Uniform."
        ),
        "hidden_evaluation_allowed": False,
        "automatic_retry": False,
        "baseline_public_auprc": build_manifest["baseline_metric"]["public"],
        "evaluator_sha256": build_manifest["evaluator_sha256"],
        "source_suite_manifest_sha256": _sha256(suite_manifest_path),
        "source_arm_manifest_sha256": _sha256(arm_manifest_path),
        "source_crn_protocol_sha256": _sha256(crn_path),
        "runner_script_sha256": _sha256(Path(__file__)),
        "analyzer_script_sha256": _sha256(analyzer),
        "remote_experiment_root": REMOTE_EXPERIMENT_ROOT,
        "rows": rows,
        "treatment_outcomes_seen": False,
    }
    atomic_write_json(output / CONTRACT_NAME, contract)
    return contract


def run_order(*, pilot_root: Path, order: int) -> dict[str, Any]:
    root = pilot_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    if contract.get("status") != "frozen_before_development_execution":
        raise ValueError("DREAM4 pilot contract is not frozen")
    if contract.get("hidden_evaluation_allowed") is not False:
        raise ValueError("DREAM4 pilot must remain public-only")
    if _sha256(Path(__file__)) != contract["runner_script_sha256"]:
        raise ValueError("DREAM4 pilot runner changed after protocol freeze")
    analyzer = Path(__file__).with_name("analyze_dream4_predictive_v14_pilot.py")
    if _sha256(analyzer) != contract["analyzer_script_sha256"]:
        raise ValueError("DREAM4 pilot analyzer changed after protocol freeze")
    selected = next((row for row in contract["rows"] if row["order"] == order), None)
    if selected is None:
        raise ValueError(f"unknown DREAM4 pilot order: {order}")
    for row in contract["rows"]:
        if int(row["order"]) >= order:
            continue
        previous = _cell(row, contract)
        status_path = _cell_root(root, previous) / "cell_status.json"
        status = _load(status_path) if status_path.is_file() else {}
        if status.get("status") != "complete":
            raise RuntimeError(f"prior DREAM4 pilot cell is incomplete: {row['order']}")
    cell = _cell(selected, contract)
    codex = shutil.which("codex")
    if codex is None:
        raise FileNotFoundError("local Codex executable was not found")
    resources = FixedPriorCampaignResources(
        campaign_root=root / "campaigns" / "development",
        workspace_seed=root / "tasks" / cell.task_id / "workspace_seed",
        arm_bundle=root / "arms" / cell.task_id / cell.arm,
        codex_binary=Path(codex),
        execution_codex_home=EXECUTION_CODEX_HOME,
        python=DS_ROOT / ".venv" / "Scripts" / "python.exe",
        deepscientist_src=DS_ROOT,
        deepscientist_home_root=Path(r"D:\My work\.ds_ls_dream4_v14_pilot"),
        deepscientist_home_template=Path(r"D:\My work\ds_local_codex_home"),
        autoresearch_root=Path(r"D:\My work\external_benchmarks\autoresearch"),
        remote_experiment_root=REMOTE_EXPERIMENT_ROOT,
        remote_job_namespace=root.name,
        agent_timeout_seconds=900,
        remote_timeout_seconds=300,
        controller_public_validation=True,
        agent_public_evaluation_budget=0,
    )
    report = run_fixed_cell(cell, resources, max_new_rounds=1)
    report["pilot_order"] = order
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--suite-root", required=True, type=Path)
    prepare_parser.add_argument("--arm-root", required=True, type=Path)
    prepare_parser.add_argument("--frozen-crn-protocol", required=True, type=Path)
    prepare_parser.add_argument("--output-root", required=True, type=Path)
    run_parser = commands.add_parser("run-order")
    run_parser.add_argument("--pilot-root", required=True, type=Path)
    run_parser.add_argument("--order", required=True, type=int)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        result = prepare(
            suite_root=args.suite_root,
            arm_root=args.arm_root,
            frozen_crn_protocol=args.frozen_crn_protocol,
            output_root=args.output_root,
        )
    else:
        result = run_order(pilot_root=args.pilot_root, order=args.order)
    print(json.dumps(result, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
