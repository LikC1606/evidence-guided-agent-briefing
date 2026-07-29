#!/usr/bin/env python3
"""Run the frozen mixed-PMLB LOO campaign with local Codex."""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.freeze_pmlb_mixed_loo_campaign import (
    ANALYSIS_PLAN_CONTRACT,
    CAMPAIGN_CONTRACT,
    MAIN_ARMS,
)
from scripts.run_fixed_prior_agent_round import run_fixed_prior_agent_round
from scripts.run_fixed_prior_campaign import (
    _execution_codex_config_sha256,
    run_fixed_cell,
)
from scripts.run_pmlb_structural_loo_campaign import (
    _cell,
    _resources,
    _validate_cell,
)
from scripts.run_priorbench_v1_campaign import _hidden_evaluator, _public_validator
from scripts.task_prior_contracts import atomic_write_json


EXECUTION_CONTRACT = "egab.pmlb_mixed_loo_execution.v1"
LEDGER_CONTRACT = "egab.pmlb_mixed_loo_run_ledger.v1"


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _verify_campaign(path: Path, campaign: dict[str, Any]) -> None:
    if campaign.get("contract_version") != CAMPAIGN_CONTRACT or campaign.get(
        "status"
    ) != "frozen_before_first_target_agent_call":
        raise ValueError("invalid or unfrozen mixed PMLB campaign")
    if campaign.get("cell_count") != 88 or len(campaign.get("cells", [])) != 88:
        raise ValueError("mixed PMLB campaign must contain 88 cells")
    if campaign.get("task_count") != 22 or campaign.get("source_family_count") != 19:
        raise ValueError("mixed PMLB campaign dimensions changed")
    if tuple(campaign.get("arms", [])) != MAIN_ARMS:
        raise ValueError("mixed PMLB probability arms changed")
    if campaign.get("replicates_per_task_arm") != 2 or campaign.get("rounds") != 1:
        raise ValueError("mixed PMLB replicate or round count changed")
    if campaign.get("experimental_unit") != "source_family":
        raise ValueError("mixed PMLB primary unit changed")
    if any(
        campaign.get(field) is not False
        for field in (
            "candidate_set_used",
            "reranking_used",
            "utility_bridge_used",
            "online_prior_update",
        )
    ):
        raise ValueError("mixed PMLB campaign contains a forbidden controller")
    codex = Path(str(campaign["codex_binary"])).resolve()
    if _sha256(codex) != campaign.get("codex_binary_sha256"):
        raise ValueError("frozen Codex binary changed")
    home = Path(str(campaign["execution_codex_home"])).resolve()
    if _execution_codex_config_sha256(home / "config.toml") != campaign.get(
        "execution_codex_config_sha256"
    ):
        raise ValueError("frozen Codex configuration changed")
    code_root = Path(__file__).resolve().parent
    for name, expected in campaign.get("source_code_sha256", {}).items():
        if _sha256(code_root / str(name)) != expected:
            raise ValueError(f"frozen mixed PMLB source changed: {name}")
    package = Path(str(campaign["package_root"])).resolve()
    package_hashes = {
        "package_preparation_sha256": "PMLB_MIXED_LOO_PREPARATION.json",
        "package_protocol_sha256": "PMLB_MIXED_LOO_PROTOCOL.json",
        "package_suite_sha256": "PMLB_MIXED_LOO_SUITE.json",
    }
    for field, name in package_hashes.items():
        if _sha256(package / name) != campaign.get(field):
            raise ValueError(f"frozen mixed PMLB package changed: {name}")
    evidence_by_task: dict[str, set[str]] = {}
    for row in campaign["cells"]:
        task_id = str(row["task_id"])
        task = package / task_id
        if _sha256(task / "build_manifest.json") != row["task_build_manifest_sha256"]:
            raise ValueError("mixed PMLB task build changed")
        arm = package / str(row["arm_bundle_path"])
        if _sha256(arm / "arm_manifest.json") != row["arm_manifest_sha256"]:
            raise ValueError("mixed PMLB arm changed")
        manifest = _load(arm / "arm_manifest.json")
        if manifest.get("evidence_packet_sha256") != row["evidence_packet_sha256"]:
            raise ValueError("mixed PMLB evidence packet changed")
        evidence_by_task.setdefault(task_id, set()).add(
            str(row["evidence_packet_sha256"])
        )
    if any(len(values) != 1 for values in evidence_by_task.values()):
        raise ValueError("mixed PMLB arms do not share evidence within task")
    if not path.is_file():
        raise FileNotFoundError(path)


def _execute_cell(
    *, campaign: dict[str, Any], row: dict[str, Any], output: Path
) -> dict[str, Any]:
    cell = _cell(row)
    resources = _resources(campaign=campaign, row=row, output=output)
    package = Path(str(campaign["package_root"])).resolve()
    controller_root = output / "controller" / cell.cell_id
    owner_contract = {
        "owner_python": campaign["python"],
        "owner_timeout_seconds": 180,
    }

    def agent(job: Any) -> dict[str, Any]:
        return run_fixed_prior_agent_round(
            job,
            validate=_public_validator(
                contract=owner_contract,
                package_root=package,
                cell=cell,
                cell_root=controller_root,
                round_index=1,
            ),
        )

    try:
        status = run_fixed_cell(
            cell,
            resources,
            agent=agent,
            evaluate=_hidden_evaluator(
                contract=owner_contract,
                package_root=package,
                baseline_metric=cell.baseline_metric,
                primary_endpoint="raw_first_hypothesis_hidden_roc_auc",
            ),
        )
        validation = (
            _validate_cell(output, cell) if status.get("status") == "complete" else None
        )
    except Exception as exc:
        status = {
            "cell_id": cell.cell_id,
            "status": "failed",
            "error": f"{type(exc).__name__}: {exc}",
        }
        validation = None
    return {
        "execution_order": row["execution_order"],
        "cell_id": cell.cell_id,
        "task_id": cell.task_id,
        "source_family": row["source_family"],
        "arm": cell.arm,
        "replicate_id": row["replicate_id"],
        "baseline_metric": row["baseline_metric"],
        "status": status,
        "validation": validation,
    }


def run_campaign(
    *,
    campaign_path: Path,
    analysis_plan_path: Path,
    output: Path,
    workers: int = 4,
) -> dict[str, Any]:
    if workers < 1 or workers > 4:
        raise ValueError("workers must be between 1 and 4")
    campaign_file = campaign_path.expanduser().resolve()
    campaign = _load(campaign_file)
    _verify_campaign(campaign_file, campaign)
    analysis_file = analysis_plan_path.expanduser().resolve()
    analysis = _load(analysis_file)
    if analysis.get("contract_version") != ANALYSIS_PLAN_CONTRACT or analysis.get(
        "campaign_sha256"
    ) != _sha256(campaign_file):
        raise ValueError("invalid mixed PMLB analysis plan")
    root = output.expanduser().resolve()
    expected_parent = Path(str(campaign["output_root"])).resolve()
    if root.parent != expected_parent:
        raise ValueError("run output must be a direct child of the campaign root")
    root.mkdir(parents=True, exist_ok=True)
    execution_path = root / "PMLB_MIXED_LOO_EXECUTION_CONTRACT.json"
    execution = {
        "contract_version": EXECUTION_CONTRACT,
        "status": "frozen_before_parallel_submission",
        "campaign_sha256": _sha256(campaign_file),
        "analysis_plan_sha256": _sha256(analysis_file),
        "runner_sha256": _sha256(Path(__file__).resolve()),
        "workers": workers,
        "resume_policy": "reuse_terminal_cells_without_automatic_retry",
    }
    if execution_path.is_file():
        if _load(execution_path) != execution:
            raise ValueError("mixed PMLB execution contract changed on resume")
    else:
        atomic_write_json(execution_path, execution)

    rows = sorted(campaign["cells"], key=lambda row: int(row["execution_order"]))
    ledger_path = root / "PMLB_MIXED_LOO_RUN_LEDGER.json"
    statuses: list[dict[str, Any]] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(_execute_cell, campaign=campaign, row=row, output=root): row
            for row in rows
        }
        for future in concurrent.futures.as_completed(futures):
            result = future.result()
            statuses.append(result)
            statuses.sort(key=lambda row: int(row["execution_order"]))
            atomic_write_json(
                ledger_path,
                {
                    "contract_version": LEDGER_CONTRACT,
                    "status": "running",
                    "campaign_sha256": execution["campaign_sha256"],
                    "cell_count": len(rows),
                    "terminal_count": len(statuses),
                    "cells": statuses,
                },
            )
            print(
                json.dumps(
                    {
                        "cell_id": result["cell_id"],
                        "status": result["status"].get("status"),
                        "completed": len(statuses),
                        "total": len(rows),
                    },
                    sort_keys=True,
                ),
                flush=True,
            )
    valid_count = sum(
        isinstance(item.get("validation"), dict)
        and item["validation"].get("status") == "valid"
        for item in statuses
    )
    report = {
        "contract_version": LEDGER_CONTRACT,
        "status": "terminal",
        "campaign_sha256": execution["campaign_sha256"],
        "cell_count": len(rows),
        "complete_count": sum(
            item["status"].get("status") == "complete" for item in statuses
        ),
        "failed_count": sum(
            item["status"].get("status") != "complete" for item in statuses
        ),
        "valid_count": valid_count,
        "invalid_count": len(rows) - valid_count,
        "cells": statuses,
    }
    atomic_write_json(ledger_path, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--analysis-plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args(argv)
    report = run_campaign(
        campaign_path=args.campaign,
        analysis_plan_path=args.analysis_plan,
        output=args.output,
        workers=args.workers,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
