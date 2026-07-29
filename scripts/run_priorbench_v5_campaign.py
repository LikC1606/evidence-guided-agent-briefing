#!/usr/bin/env python3
"""Execute the frozen PriorBench-v5 AutoResearch gate locally."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.freeze_priorbench_v5_campaign import (
    ANALYSIS_PLAN_CONTRACT,
    CAMPAIGN_CONTRACT,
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
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


EXECUTION_CONTRACT = "egab.priorbench_v5_execution.v1"
LEDGER_CONTRACT = "egab.priorbench_v5_run_ledger.v1"
PRIMARY_ENDPOINT = "raw_first_hypothesis_hidden_roc_auc"
WORKERS = 2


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
        remote_experiment_root="local-owner-only-priorbench-v5",
        remote_job_namespace="pb5-autoresearch",
        agent_timeout_seconds=900,
        remote_timeout_seconds=180,
        controller_public_validation=False,
        agent_public_evaluation_budget=0,
    )


def _verify_campaign(path: Path, campaign: dict[str, Any]) -> None:
    if campaign.get("contract_version") != CAMPAIGN_CONTRACT:
        raise ValueError("invalid PriorBench-v5 campaign contract")
    if campaign.get("status") != "frozen_before_first_target_agent_call":
        raise ValueError("PriorBench-v5 campaign is not frozen")
    if campaign.get("cell_count") != 16 or len(campaign.get("cells", [])) != 16:
        raise ValueError("PriorBench-v5 campaign must contain 16 cells")
    if campaign.get("replicates_per_task_arm") != 2:
        raise ValueError("PriorBench-v5 must retain two replicates")
    if campaign.get("candidate_set_used") is not False or campaign.get(
        "utility_bridge_used"
    ) is not False:
        raise ValueError("PriorBench-v5 campaign contains a forbidden controller")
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
            raise ValueError(f"frozen PriorBench-v5 source changed: {name}")
    package = Path(str(campaign["package_root"])).resolve()
    for row in campaign["cells"]:
        task = package / str(row["task_id"])
        if _sha256(task / "build_manifest.json") != row["task_build_manifest_sha256"]:
            raise ValueError("PriorBench-v5 task build changed")
        arm = package / str(row["arm_bundle_path"]) / "arm_manifest.json"
        if _sha256(arm) != row["arm_manifest_sha256"]:
            raise ValueError("PriorBench-v5 arm changed")
        audit = task / "bayesian_update_audit.json"
        if canonical_sha256(_load(audit)) != row["bayesian_update_audit_sha256"]:
            raise ValueError("PriorBench-v5 Bayesian update audit changed")
    if not path.is_file():
        raise FileNotFoundError(path)


def _freeze_execution(
    *, campaign_path: Path, analysis_path: Path, output: Path
) -> dict[str, Any]:
    path = output / "PRIORBENCH_V5_EXECUTION_CONTRACT.json"
    analysis = _load(analysis_path)
    if analysis.get("contract_version") != ANALYSIS_PLAN_CONTRACT:
        raise ValueError("invalid PriorBench-v5 analysis plan")
    if analysis.get("campaign_sha256") != _sha256(campaign_path):
        raise ValueError("PriorBench-v5 analysis plan is not bound to campaign")
    expected = {
        "contract_version": EXECUTION_CONTRACT,
        "status": "frozen_before_thread_submission",
        "campaign_sha256": _sha256(campaign_path),
        "analysis_plan_sha256": _sha256(analysis_path),
        "runner_sha256": _sha256(Path(__file__).resolve()),
        "workers": WORKERS,
        "resume_policy": "reuse_terminal_cells_without_automatic_retry",
        "hidden_evaluator_location": "controller_only_local_owner_package",
    }
    if path.exists():
        if _load(path) != expected:
            raise ValueError("PriorBench-v5 execution contract changed")
    else:
        atomic_write_json(path, expected)
    return expected


def _validate_cell(output: Path, row: dict[str, Any], cell: FixedPriorCell) -> dict[str, Any]:
    digest = hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
    root = output / "cells" / f"cell-{digest}" / "rounds" / "round_001"
    evaluation = _load(root / "evaluation.json")
    status = _load(root / "fixed_prior_agent_round_status.json")
    errors: list[str] = []
    if evaluation.get("contract_version") != EVALUATION_CONTRACT:
        errors.append("evaluation_contract_mismatch")
    if evaluation.get("primary_endpoint") != PRIMARY_ENDPOINT:
        errors.append("primary_endpoint_mismatch")
    if evaluation.get("evaluator_sha256") != cell.evaluator_sha256:
        errors.append("evaluator_sha256_mismatch")
    if status.get("status") != "ok" or status.get("errors") != []:
        errors.append("agent_round_invalid")
    metric = evaluation.get("metric_value")
    if isinstance(metric, bool) or not isinstance(metric, (int, float)):
        errors.append("primary_metric_missing")
    hypothesis_path = root / "scientific_hypothesis.json"
    hypothesis_sha256 = _sha256(hypothesis_path) if hypothesis_path.is_file() else None
    return {
        "cell_id": cell.cell_id,
        "execution_order": row["execution_order"],
        "status": "valid" if not errors else "invalid",
        "errors": errors,
        "metric_value": metric,
        "hypothesis_sha256": hypothesis_sha256,
        "raw_candidate_invalid": evaluation.get("metrics", {}).get(
            "raw_candidate_invalid"
        ),
    }


def run_campaign(
    *, campaign_path: Path, analysis_plan_path: Path, output: Path
) -> dict[str, Any]:
    campaign_file = campaign_path.expanduser().resolve()
    campaign = _load(campaign_file)
    _verify_campaign(campaign_file, campaign)
    root = output.expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    execution = _freeze_execution(
        campaign_path=campaign_file,
        analysis_path=analysis_plan_path.expanduser().resolve(),
        output=root,
    )
    owner_contract = {
        "owner_python": campaign["python"],
        "owner_timeout_seconds": 180,
        "owner_launcher": str(Path(__file__).with_name("priorbench_v5_owner_launcher.py")),
    }
    rows = sorted(campaign["cells"], key=lambda row: int(row["execution_order"]))
    ledger_path = root / "PRIORBENCH_V5_RUN_LEDGER.json"
    statuses: list[dict[str, Any]] = []

    def execute(row: dict[str, Any]) -> tuple[dict[str, Any], FixedPriorCell]:
        cell = _cell(row)
        resources = _resources(campaign=campaign, row=row, output=root)
        controller_root = root / "controller" / cell.cell_id

        def agent(job: Any) -> dict[str, Any]:
            return run_fixed_prior_agent_round(
                job,
                validate=_public_validator(
                    contract=owner_contract,
                    package_root=Path(str(campaign["package_root"])),
                    cell=cell,
                    cell_root=controller_root,
                    round_index=1,
                ),
            )

        status = run_fixed_cell(
            cell,
            resources,
            agent=agent,
            evaluate=_hidden_evaluator(
                contract=owner_contract,
                package_root=Path(str(campaign["package_root"])),
                baseline_metric=cell.baseline_metric,
                primary_endpoint=PRIMARY_ENDPOINT,
            ),
        )
        return status, cell

    with ThreadPoolExecutor(max_workers=WORKERS) as executor:
        futures = {executor.submit(execute, row): row for row in rows}
        for future in as_completed(futures):
            row = futures[future]
            try:
                status, cell = future.result()
                validation = (
                    _validate_cell(root, row, cell)
                    if status.get("status") == "complete"
                    else None
                )
            except Exception as exc:
                status = {
                    "cell_id": row["cell_id"],
                    "status": "failed",
                    "error": f"{type(exc).__name__}: {exc}",
                }
                validation = None
            statuses.append(
                {
                    "execution_order": row["execution_order"],
                    "cell_id": row["cell_id"],
                    "task_id": row["task_id"],
                    "arm": row["arm"],
                    "replicate_id": row["replicate_id"],
                    "baseline_metric": row["baseline_metric"],
                    "status": status,
                    "validation": validation,
                }
            )
            atomic_write_json(
                ledger_path,
                {
                    "contract_version": LEDGER_CONTRACT,
                    "status": "running",
                    "campaign_sha256": execution["campaign_sha256"],
                    "cell_count": len(rows),
                    "terminal_count": len(statuses),
                    "cells": sorted(statuses, key=lambda item: int(item["execution_order"])),
                },
            )
            print(
                json.dumps(
                    {
                        "cell_id": row["cell_id"],
                        "status": status.get("status"),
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
        "cells": sorted(statuses, key=lambda item: int(item["execution_order"])),
    }
    atomic_write_json(ledger_path, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--analysis-plan", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = run_campaign(
        campaign_path=args.campaign,
        analysis_plan_path=args.analysis_plan,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
