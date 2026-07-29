#!/usr/bin/env python3
"""Freeze and run the sandbox-repaired V14 DeepScientist Native baseline."""

from __future__ import annotations

import argparse
import copy
import json
import os
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import scripts.run_egab_v14_deepscientist_native_followup as v1
from scripts.task_prior_contracts import atomic_write_json


CONTRACT_NAME = "DEEPSCIENTIST_NATIVE_FOLLOWUP_V2_CONTRACT.json"
CONTRACT_VERSION = "egab.v14_deepscientist_native_followup.v2"
COMPATIBILITY_CONTRACT_NAME = v1.CONTRACT_NAME
CODEX_SANDBOX_MODE = "danger-full-access"
V2_DEEPSCIENTIST_HOME_ROOT = Path(r"D:\.egabds\egab-v14-ds-native-v2")
V1_INCIDENT_ROOT = Path(
    r"D:\My work\egab_runs\egab_v14_deepscientist_native_followup_v1_20260725"
)
V1_INCIDENT_NAME = "V1_PARTIAL_INCIDENT.md"


def _load(path: Path) -> dict[str, Any]:
    return v1._load(path)


def _sha256(path: Path) -> str:
    return v1._sha256(path)


def prepare(
    *,
    hill_parent_root: Path,
    dream4_parent_root: Path,
    native_asset_root: Path,
    autoresearch_native_analysis: Path,
    output_root: Path,
) -> dict[str, Any]:
    output = output_root.expanduser().resolve()
    v1_contract = v1.prepare(
        hill_parent_root=hill_parent_root,
        dream4_parent_root=dream4_parent_root,
        native_asset_root=native_asset_root,
        autoresearch_native_analysis=autoresearch_native_analysis,
        output_root=output,
    )
    analyzer = Path(__file__).with_name(
        "analyze_egab_v14_deepscientist_native_followup_v2.py"
    )
    if not analyzer.is_file():
        raise FileNotFoundError(analyzer)
    incident = V1_INCIDENT_ROOT / V1_INCIDENT_NAME
    if not incident.is_file():
        raise FileNotFoundError(incident)

    protocol_id = "egab-v14-deepscientist-native-followup-v2-20260725"
    compatibility = copy.deepcopy(v1_contract)
    compatibility["protocol_id"] = protocol_id
    compatibility["analysis_timing"] = (
        "frozen_after_v1_technical_failure_before_any_v2_native_outcomes"
    )
    compatibility["native_outcomes_seen_before_freeze"] = False
    compatibility["claim_boundary"] = (
        "Compatibility contract for the fresh V2 DeepScientist Native repair. "
        "V1 outcomes and its order-14 proposal were known before V2 freeze, but "
        "no V1 cell is reused and no V2 Native outcome was observed."
    )
    atomic_write_json(output / COMPATIBILITY_CONTRACT_NAME, compatibility)

    contract = copy.deepcopy(compatibility)
    contract.update(
        {
            "contract_version": CONTRACT_VERSION,
            "protocol_id": protocol_id,
            "status": "frozen_before_fresh_v2_deepscientist_native_execution",
            "tier": "supplementary_postoutcome_native_baseline_technical_repair",
            "analysis_timing": (
                "frozen_after_v1_technical_failure_before_any_v2_native_outcomes"
            ),
            "runner_script_sha256": _sha256(Path(__file__)),
            "analyzer_script_sha256": _sha256(analyzer),
            "compatibility_contract_name": COMPATIBILITY_CONTRACT_NAME,
            "compatibility_contract_sha256": _sha256(
                output / COMPATIBILITY_CONTRACT_NAME
            ),
            "compatibility_runner_script_sha256": v1_contract[
                "runner_script_sha256"
            ],
            "compatibility_analyzer_script_sha256": v1_contract[
                "analyzer_script_sha256"
            ],
            "asset_builder_script_sha256": v1_contract["runner_script_sha256"],
            "codex_sandbox_mode": CODEX_SANDBOX_MODE,
            "codex_sandbox_mode_reason": (
                "Avoid the documented Windows unelevated split-writable-root "
                "failure while retaining prompt, file-diff, and tool-call audits."
            ),
            "deepscientist_home_root": str(V2_DEEPSCIENTIST_HOME_ROOT),
            "fresh_execution_required_for_all_cells": True,
            "v1_outputs_reused": False,
            "v1_outcomes_seen_before_v2_freeze": True,
            "v1_order_14_proposal_seen_before_v2_freeze": True,
            "v1_order_14_candidate_outcome_seen": False,
            "supersedes_partial_v1": {
                "root": str(V1_INCIDENT_ROOT),
                "incident_path": str(incident),
                "incident_sha256": _sha256(incident),
                "contract_sha256": _sha256(
                    V1_INCIDENT_ROOT / v1.CONTRACT_NAME
                ),
                "completed_orders": list(range(1, 14)),
                "failed_order": 14,
                "failure_stage": "frozen_hypothesis_implementation",
                "failure_type": "windows_unelevated_split_writable_root_sandbox",
                "candidate_outcome_observed": False,
                "automatic_retry_used": False,
            },
            "claim_boundary": (
                "This is a fresh post-outcome supplementary Native repair on four "
                "already selected tasks. V1 outcomes were known before freeze, but "
                "V2 reuses no V1 cells. It tests complete-system competitiveness in "
                "DeepScientist, is not blind confirmation, does not remove task-"
                "selection limits, and supports no cross-domain significance claim."
            ),
        }
    )
    atomic_write_json(output / CONTRACT_NAME, contract)
    return contract


def run_order(*, experiment_root: Path, order: int) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    if contract.get("contract_version") != CONTRACT_VERSION:
        raise ValueError("unsupported DeepScientist Native V2 contract")
    if contract.get("status") != "frozen_before_fresh_v2_deepscientist_native_execution":
        raise ValueError("DeepScientist Native V2 contract is not frozen")
    if contract.get("codex_sandbox_mode") != CODEX_SANDBOX_MODE:
        raise ValueError("DeepScientist Native V2 sandbox repair is not frozen")
    analyzer = Path(__file__).with_name(
        "analyze_egab_v14_deepscientist_native_followup_v2.py"
    )
    if _sha256(Path(__file__)) != contract["runner_script_sha256"]:
        raise ValueError("DeepScientist Native V2 runner changed after freeze")
    if _sha256(analyzer) != contract["analyzer_script_sha256"]:
        raise ValueError("DeepScientist Native V2 analyzer changed after freeze")
    compatibility_path = root / COMPATIBILITY_CONTRACT_NAME
    if _sha256(compatibility_path) != contract["compatibility_contract_sha256"]:
        raise ValueError("DeepScientist Native V2 compatibility contract changed")

    previous = os.environ.get("DEEPSCIENTIST_CODEX_SANDBOX_MODE")
    old_home = v1.DEEPSCIENTIST_HOME_ROOT
    os.environ["DEEPSCIENTIST_CODEX_SANDBOX_MODE"] = CODEX_SANDBOX_MODE
    v1.DEEPSCIENTIST_HOME_ROOT = V2_DEEPSCIENTIST_HOME_ROOT
    try:
        report = v1.run_order(experiment_root=root, order=order)
    finally:
        v1.DEEPSCIENTIST_HOME_ROOT = old_home
        if previous is None:
            os.environ.pop("DEEPSCIENTIST_CODEX_SANDBOX_MODE", None)
        else:
            os.environ["DEEPSCIENTIST_CODEX_SANDBOX_MODE"] = previous
    report["deepscientist_native_v2_order"] = order
    report["codex_sandbox_mode"] = CODEX_SANDBOX_MODE
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare_parser = commands.add_parser("prepare")
    prepare_parser.add_argument("--hill-parent-root", type=Path, required=True)
    prepare_parser.add_argument("--dream4-parent-root", type=Path, required=True)
    prepare_parser.add_argument("--native-asset-root", type=Path, required=True)
    prepare_parser.add_argument(
        "--autoresearch-native-analysis", type=Path, required=True
    )
    prepare_parser.add_argument("--output-root", type=Path, required=True)
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--experiment-root", type=Path, required=True)
    run_parser.add_argument("--order", type=int, required=True)
    args = parser.parse_args(argv)
    if args.command == "prepare":
        report = prepare(
            hill_parent_root=args.hill_parent_root,
            dream4_parent_root=args.dream4_parent_root,
            native_asset_root=args.native_asset_root,
            autoresearch_native_analysis=args.autoresearch_native_analysis,
            output_root=args.output_root,
        )
    else:
        report = run_order(experiment_root=args.experiment_root, order=args.order)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if args.command == "prepare" or report.get("status") == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
