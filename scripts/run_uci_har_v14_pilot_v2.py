#!/usr/bin/env python3
"""Restart all UCI HAR V14 pilot cells after the V1 audit false positive."""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import scripts.run_uci_har_v14_pilot as v1
from scripts.run_fixed_prior_campaign import FixedPriorCampaignResources, run_fixed_cell
from scripts.task_prior_contracts import atomic_write_json


def prepare(
    *,
    suite_root: Path,
    arm_root: Path,
    predecessor_root: Path,
    output_root: Path,
) -> dict[str, object]:
    predecessor = predecessor_root.expanduser().resolve()
    previous_contract_path = predecessor / "PILOT_CONTRACT.json"
    incident_path = predecessor / "PILOT_V1_AUDIT_INCIDENT.md"
    previous = v1._load(previous_contract_path)
    if not incident_path.is_file():
        raise FileNotFoundError(incident_path)
    rows = previous.get("rows")
    if not isinstance(rows, list) or len(rows) != 4:
        raise ValueError("Pilot V1 contract is incomplete")
    statuses = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("Pilot V1 row is invalid")
        status = v1._load(v1._cell_root(predecessor, v1._cell(row, previous)) / "cell_status.json")
        statuses.append(status)
    failed = [row for row in statuses if row.get("status") == "failed"]
    completed = [row for row in statuses if row.get("status") == "complete"]
    if len(failed) != 1 or len(completed) != 3:
        raise ValueError("Pilot V1 does not match the documented 3/1 incident")
    stage = failed[0].get("stage_report")
    if (
        not isinstance(stage, dict)
        or stage.get("errors") != ["undeclared_shell_command"]
        or stage.get("model_invocations") != 1
        or failed[0].get("completed_rounds") != []
    ):
        raise ValueError("Pilot V1 failure is not the documented audit incident")

    contract = v1.prepare(
        suite_root=suite_root,
        arm_root=arm_root,
        output_root=output_root,
    )
    contract.update(
        {
            "contract_version": "egab.uci_har_v14_discordant_pilot.v2",
            "protocol_id": "uci-har-v14-discordant-pilot-v2-20260725",
            "runner_script_sha256": v1._sha256(Path(__file__)),
            "predecessor_pilot_contract_sha256": v1._sha256(previous_contract_path),
            "predecessor_incident_sha256": v1._sha256(incident_path),
            "predecessor_outcomes_excluded": True,
            "audit_fix_sha256": v1._sha256(
                Path(__file__).with_name("run_fixed_prior_agent_round.py")
            ),
        }
    )
    atomic_write_json(output_root.expanduser().resolve() / "PILOT_CONTRACT.json", contract)
    return contract


def run_order(*, pilot_root: Path, order: int) -> dict[str, Any]:
    root = pilot_root.expanduser().resolve()
    contract = v1._load(root / "PILOT_CONTRACT.json")
    if contract.get("status") != "frozen_before_pilot_execution":
        raise ValueError("pilot contract is not frozen")
    if contract.get("hidden_evaluation_allowed") is not False:
        raise ValueError("discordant pilot must remain public-only")
    if contract.get("predecessor_outcomes_excluded") is not True:
        raise ValueError("Pilot V1 outcomes were not excluded")
    if contract.get("runner_script_sha256") != v1._sha256(Path(__file__)):
        raise ValueError("Pilot V2 runner changed after freeze")
    if contract.get("audit_fix_sha256") != v1._sha256(
        Path(__file__).with_name("run_fixed_prior_agent_round.py")
    ):
        raise ValueError("tool-audit implementation changed after freeze")
    if contract.get("execution_codex_home_config_sha256") != v1._runtime_hash():
        raise ValueError("Codex runtime changed after freeze")
    rows = contract.get("rows")
    if not isinstance(rows, list):
        raise ValueError("pilot rows are missing")
    selected = next(
        (row for row in rows if isinstance(row, dict) and row.get("order") == order),
        None,
    )
    if selected is None:
        raise ValueError(f"unknown pilot order: {order}")
    codex = shutil.which("codex")
    if codex is None or v1._sha256(Path(codex)) != contract["codex_binary_sha256"]:
        raise ValueError("local Codex binary changed after freeze")
    cell = v1._cell(selected, contract)
    resources = FixedPriorCampaignResources(
        campaign_root=root / "campaigns" / "development",
        workspace_seed=root / "tasks" / cell.task_id / "workspace_seed",
        arm_bundle=root / "arms" / cell.task_id / cell.arm,
        codex_binary=Path(codex),
        execution_codex_home=v1.EXECUTION_CODEX_HOME,
        python=v1.CONTROLLER_PYTHON,
        deepscientist_src=v1.DS_ROOT,
        deepscientist_home_root=Path(r"D:\My work\.ds_ls_v14_uci_har_pilot_v2"),
        deepscientist_home_template=Path(r"D:\My work\ds_local_codex_home"),
        autoresearch_root=Path(r"D:\My work\external_benchmarks\autoresearch"),
        remote_experiment_root=v1.REMOTE_EXPERIMENT_ROOT,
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
    prepare_parser.add_argument("--suite-root", type=Path, required=True)
    prepare_parser.add_argument("--arm-root", type=Path, required=True)
    prepare_parser.add_argument("--predecessor-root", type=Path, required=True)
    prepare_parser.add_argument("--output-root", type=Path, required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--pilot-root", type=Path, required=True)
    run_parser.add_argument("--order", type=int, required=True)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        report = prepare(
            suite_root=args.suite_root,
            arm_root=args.arm_root,
            predecessor_root=args.predecessor_root,
            output_root=args.output_root,
        )
    else:
        report = run_order(pilot_root=args.pilot_root, order=args.order)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if args.command == "prepare" or report.get("status") == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
