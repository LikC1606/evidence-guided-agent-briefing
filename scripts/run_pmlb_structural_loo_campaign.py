#!/usr/bin/env python3
"""Run the frozen PMLB structural LOO campaign with local Codex."""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import math
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.freeze_pmlb_structural_loo_campaign import (
    ANALYSIS_PLAN_CONTRACT,
    CAMPAIGN_CONTRACT,
    MAIN_ARMS,
)
from scripts.run_fixed_prior_agent_round import run_fixed_prior_agent_round
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    _execution_codex_config_sha256,
    run_fixed_cell,
)
from scripts.run_priorbench_v1_campaign import (
    EVALUATION_CONTRACT,
    _hidden_evaluator,
    _public_validator,
)
from scripts.task_prior_contracts import atomic_write_json


EXECUTION_CONTRACT = "egab.pmlb_structural_loo_execution.v1"
LEDGER_CONTRACT = "egab.pmlb_structural_loo_run_ledger.v1"


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _cell(row: dict[str, Any]) -> FixedPriorCell:
    return FixedPriorCell(
        cell_id=str(row["cell_id"]),
        task_id=str(row["task_id"]),
        framework=str(row["framework"]),
        arm=str(row["arm"]),
        seed=int(row["replicate_id"]),
        rounds=int(row["rounds"]),
        phase="confirmatory",
        allowed_edit_surface=("method.py",),
        metric_key="roc_auc",
        baseline_metric=float(row["baseline_metric"]),
        evaluator_sha256=str(row["evaluator_sha256"]),
        counted=bool(row["counted"]),
        model=str(row["model"]),
        reasoning_effort=str(row["reasoning_effort"]),
    )


def _resources(
    *, campaign: dict[str, Any], row: dict[str, Any], output: Path
) -> FixedPriorCampaignResources:
    package = Path(str(campaign["package_root"])).resolve()
    return FixedPriorCampaignResources(
        campaign_root=output / "cells",
        workspace_seed=package / str(row["agent_seed_path"]),
        arm_bundle=package / str(row["arm_bundle_path"]),
        codex_binary=Path(str(campaign["codex_binary"])),
        execution_codex_home=Path(str(campaign["execution_codex_home"])),
        python=Path(str(campaign["python"])),
        deepscientist_src=Path("D:/My work/DeepScientist-current/src"),
        deepscientist_home_root=output / "unused_deepscientist_homes",
        deepscientist_home_template=Path("D:/My work/ds_local_codex_home"),
        autoresearch_root=Path(str(campaign["autoresearch_root"])),
        remote_experiment_root="local-owner-only-pmlb-structural-loo",
        remote_job_namespace="pmlb-structural-loo-autoresearch",
        agent_timeout_seconds=900,
        remote_timeout_seconds=180,
        controller_public_validation=False,
        agent_public_evaluation_budget=0,
        stage_cooldown_seconds=1.0,
    )


def _verify_campaign(path: Path, campaign: dict[str, Any]) -> None:
    if (
        campaign.get("contract_version") != CAMPAIGN_CONTRACT
        or campaign.get("status") != "frozen_before_first_target_agent_call"
    ):
        raise ValueError("invalid or unfrozen PMLB structural LOO campaign")
    if campaign.get("cell_count") != 52 or len(campaign.get("cells", [])) != 52:
        raise ValueError("PMLB structural LOO campaign must contain 52 cells")
    if campaign.get("task_count") != 13 or campaign.get("source_group_count") != 7:
        raise ValueError("PMLB structural LOO campaign dimensions changed")
    if tuple(campaign.get("arms", [])) != MAIN_ARMS:
        raise ValueError("PMLB structural LOO primary arms changed")
    if campaign.get("replicates_per_task_arm") != 2 or campaign.get("rounds") != 1:
        raise ValueError("PMLB structural LOO replicate or round count changed")
    if campaign.get("experimental_unit") != "source_group":
        raise ValueError("PMLB structural LOO primary unit changed")
    if any(
        campaign.get(field) is not False
        for field in (
            "candidate_set_used",
            "reranking_used",
            "utility_bridge_used",
            "online_prior_update",
        )
    ):
        raise ValueError("PMLB structural LOO contains a forbidden controller")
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
            raise ValueError(f"frozen PMLB structural LOO source changed: {name}")
    package = Path(str(campaign["package_root"])).resolve()
    package_hashes = {
        "package_preparation_sha256": "PMLB_STRUCTURAL_LOO_PREPARATION.json",
        "package_protocol_sha256": "PMLB_STRUCTURAL_LOO_PROTOCOL.json",
        "package_suite_sha256": "PMLB_STRUCTURAL_LOO_SUITE.json",
    }
    for field, name in package_hashes.items():
        if _sha256(package / name) != campaign.get(field):
            raise ValueError(f"frozen PMLB structural LOO package changed: {name}")
    evidence_by_task: dict[str, set[str]] = {}
    for row in campaign["cells"]:
        task_id = str(row["task_id"])
        task = package / task_id
        if _sha256(task / "build_manifest.json") != row["task_build_manifest_sha256"]:
            raise ValueError("PMLB structural LOO task build changed")
        arm = package / str(row["arm_bundle_path"])
        if _sha256(arm / "arm_manifest.json") != row["arm_manifest_sha256"]:
            raise ValueError("PMLB structural LOO arm changed")
        manifest = _load(arm / "arm_manifest.json")
        if (
            manifest.get("evidence_enabled") is not True
            or manifest.get("prior_enabled") is not True
        ):
            raise ValueError("PMLB structural LOO probability arm is incomplete")
        if manifest.get("evidence_packet_sha256") != row["evidence_packet_sha256"]:
            raise ValueError("PMLB structural LOO evidence packet changed")
        evidence_by_task.setdefault(task_id, set()).add(
            str(row["evidence_packet_sha256"])
        )
    if any(len(values) != 1 for values in evidence_by_task.values()):
        raise ValueError("PMLB structural LOO arms do not share evidence within task")
    if not path.is_file():
        raise FileNotFoundError(path)


def _round_root(output: Path, cell_id: str) -> Path:
    digest = hashlib.sha256(cell_id.encode("utf-8")).hexdigest()[:16]
    return output / "cells" / f"cell-{digest}" / "rounds" / "round_001"


def _validate_cell(output: Path, cell: FixedPriorCell) -> dict[str, Any]:
    root = _round_root(output, cell.cell_id)
    evaluation = _load(root / "evaluation.json")
    status = _load(root / "fixed_prior_agent_round_status.json")
    errors: list[str] = []
    if evaluation.get("contract_version") != EVALUATION_CONTRACT:
        errors.append("evaluation_contract_mismatch")
    if evaluation.get("primary_endpoint") != "raw_first_hypothesis_hidden_roc_auc":
        errors.append("primary_endpoint_mismatch")
    if evaluation.get("evaluator_sha256") != cell.evaluator_sha256:
        errors.append("evaluator_sha256_mismatch")
    if status.get("status") != "ok" or status.get("errors") != []:
        errors.append("agent_round_invalid")
    metric = evaluation.get("metric_value")
    if (
        isinstance(metric, bool)
        or not isinstance(metric, (int, float))
        or not math.isfinite(float(metric))
    ):
        errors.append("primary_metric_missing")
    hypothesis_path = root / "scientific_hypothesis.json"
    return {
        "cell_id": cell.cell_id,
        "status": "valid" if not errors else "invalid",
        "errors": errors,
        "metric_value": metric,
        "hypothesis_sha256": (
            _sha256(hypothesis_path) if hypothesis_path.is_file() else None
        ),
        "raw_candidate_invalid": evaluation.get("metrics", {}).get(
            "raw_candidate_invalid"
        ),
    }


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
        "source_group": row["source_group"],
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
    workers: int = 2,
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
        raise ValueError("invalid PMLB structural LOO analysis plan")
    root = output.expanduser().resolve()
    expected_parent = Path(str(campaign["output_root"])).resolve()
    if root.parent != expected_parent:
        raise ValueError(
            "run output must be a direct child of the frozen campaign root"
        )
    root.mkdir(parents=True, exist_ok=True)
    execution_path = root / "PMLB_STRUCTURAL_LOO_EXECUTION_CONTRACT.json"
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
            raise ValueError("PMLB structural LOO execution contract changed on resume")
    else:
        atomic_write_json(execution_path, execution)

    rows = sorted(campaign["cells"], key=lambda row: int(row["execution_order"]))
    ledger_path = root / "PMLB_STRUCTURAL_LOO_RUN_LEDGER.json"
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
    parser.add_argument("--workers", type=int, default=2)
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
