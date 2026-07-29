#!/usr/bin/env python3
"""Analyze the recovered 24-cell V14 AutoResearch Native baseline."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from statistics import fmean
from typing import Any

from scripts.analyze_egab_v14_autoresearch_native_followup import (
    _candidate_metric,
    _finite,
    _literature_absolute,
    _load,
    _sha256,
)
from scripts.run_egab_v14_autoresearch_native_followup import (
    ARM,
    PARENTS,
    _cell as parent_cell,
    _cell_root as parent_cell_root,
)
from scripts.run_egab_v14_autoresearch_native_recovery import (
    CONTRACT_NAME,
    CONTRACT_VERSION,
    PARENT_ACCEPTED_ORDERS,
    RECOVERY_ORDERS,
    _cell,
)
from scripts.task_prior_contracts import atomic_write_json


OUTPUT_JSON = "AUTORESEARCH_NATIVE_RECOVERY_ANALYSIS.json"
OUTPUT_MD = "AUTORESEARCH_NATIVE_RECOVERY_ANALYSIS.md"


def _extract_cell(
    *,
    row: dict[str, Any],
    cell_root: Path,
    source: str,
) -> dict[str, Any]:
    order = int(row["order"])
    status = _load(cell_root / "cell_status.json")
    if (
        status.get("status") != "complete"
        or status.get("completed_rounds") != [1]
        or status.get("counted") is not True
    ):
        raise ValueError(f"Native cell is incomplete: order {order}")
    round_root = cell_root / "rounds" / "round_001"
    report = _load(round_root / "agent_report.json")
    evaluation = _load(round_root / "evaluation.json")
    round_manifest = _load(round_root / "round_manifest.json")
    hypothesis = _load(round_root / "scientific_hypothesis.json")
    trace = _load(round_root / "evidence_use_trace.json")
    selection = report.get("public_selection")
    model_home = report.get("model_home")
    metrics = evaluation.get("metrics")
    if not isinstance(selection, dict) or not isinstance(model_home, dict):
        raise ValueError(f"Native agent report is incomplete: order {order}")
    if (
        evaluation.get("phase") != "development"
        or not isinstance(metrics, dict)
        or metrics.get("split") != "public"
        or metrics.get("evaluator_sha256") != row["evaluator_sha256"]
    ):
        raise ValueError(f"Native evaluator mismatch: order {order}")
    if (
        report.get("arm") != ARM
        or report.get("proposal_space") != "open"
        or report.get("proposal_mechanism")
        != "single_open_generation_without_controller_candidates"
        or report.get("prior_available") is not False
        or report.get("retrieval_available") is not False
        or report.get("startup_context_injected") is not False
        or report.get("online_prior_update") is not False
        or trace.get("prior_decision") != "not_available"
        or trace.get("retrieval_decision") != "not_available"
    ):
        raise ValueError(f"Native isolation contract failed: order {order}")
    candidate, imputed = _candidate_metric(
        selection, label=f"candidate:{row['metric_key']}"
    )
    return {
        "order": order,
        "source": source,
        "parent_id": row["parent_id"],
        "domain": row["domain"],
        "task_id": row["task_id"],
        "replicate_id": row["replicate_id"],
        "arm": ARM,
        "metric_key": row["metric_key"],
        "hypothesis_id": hypothesis["hypothesis_id"],
        "hypothesis_statement": hypothesis["statement"],
        "candidate_valid": bool(selection["candidate_valid"]),
        "candidate_metric": candidate,
        "candidate_metric_imputed_from_incumbent": imputed,
        "candidate_promoted": bool(selection["candidate_promoted"]),
        "final_metric": _finite(selection["final_metric"], label="final metric"),
        "baseline_metric": float(row["baseline_metric"]),
        "model": report["model"],
        "reasoning_effort": report["reasoning_effort"],
        "model_config_sha256": model_home["config_sha256"],
        "environment_contract_sha256": round_manifest[
            "environment_contract_sha256"
        ],
        "input_tokens": int(report["usage"]["input_tokens"]),
        "output_tokens": int(report["usage"]["output_tokens"]),
        "hidden_metric_used": False,
        "evaluation_split": metrics["split"],
        "technical_recovery": report.get("recovery"),
    }


def analyze(experiment_root: Path) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    if contract.get("contract_version") != CONTRACT_VERSION:
        raise ValueError("unsupported Native recovery contract")
    if contract.get("hidden_evaluation_allowed") is not False:
        raise ValueError("Native recovery must remain public-only")
    if _sha256(Path(__file__)) != contract["analyzer_script_sha256"]:
        raise ValueError("Native recovery analyzer changed after freeze")
    runner = Path(__file__).with_name("run_egab_v14_autoresearch_native_recovery.py")
    if _sha256(runner) != contract["runner_script_sha256"]:
        raise ValueError("Native recovery runner changed after freeze")
    code_checks = {
        "fixed_prior_agent_round_sha256": Path(__file__).with_name(
            "run_fixed_prior_agent_round.py"
        ),
        "fixed_prior_campaign_sha256": Path(__file__).with_name(
            "run_fixed_prior_campaign.py"
        ),
    }
    for field, path in code_checks.items():
        if _sha256(path) != contract[field]:
            raise ValueError(f"Native recovery dependency changed: {field}")

    parent_root = Path(contract["parent_root"])
    parent_contract = _load(root / "parent" / "contract.json")
    if (
        _sha256(root / "parent" / "contract.json")
        != contract["copied_parent_contract_sha256"]
    ):
        raise ValueError("copied V2 parent contract changed")
    parent_records = {
        int(record["order"]): record for record in contract["accepted_parent_cells"]
    }
    cells: list[dict[str, Any]] = []
    for row in parent_contract["rows"]:
        order = int(row["order"])
        if order not in PARENT_ACCEPTED_ORDERS:
            continue
        cell = parent_cell(row, parent_contract)
        cell_root = parent_cell_root(parent_root, cell)
        actual_hashes = {
            "cell_status": _sha256(cell_root / "cell_status.json"),
            "cell_manifest": _sha256(cell_root / "cell_manifest.json"),
            "round_manifest": _sha256(
                cell_root / "rounds" / "round_001" / "round_manifest.json"
            ),
            "agent_report": _sha256(
                cell_root / "rounds" / "round_001" / "agent_report.json"
            ),
            "evaluation": _sha256(
                cell_root / "rounds" / "round_001" / "evaluation.json"
            ),
            "scientific_hypothesis": _sha256(
                cell_root / "rounds" / "round_001" / "scientific_hypothesis.json"
            ),
            "evidence_use_trace": _sha256(
                cell_root / "rounds" / "round_001" / "evidence_use_trace.json"
            ),
        }
        if actual_hashes != parent_records[order]["artifact_sha256"]:
            raise ValueError(f"accepted V2 cell changed: order {order}")
        cells.append(_extract_cell(row=row, cell_root=cell_root, source="v2_parent"))

    recovery_rows = {int(row["order"]): row for row in contract["rows"]}
    for order in RECOVERY_ORDERS:
        row = recovery_rows[order]
        cell = _cell(row, contract)
        resources_root = root / "campaigns" / "native"
        cell_root = resources_root / (
            "cell-"
            + hashlib.sha256(cell.cell_id.encode("utf-8")).hexdigest()[:16]
        )
        recovered = _extract_cell(
            row=row, cell_root=cell_root, source="technical_recovery"
        )
        if order == 22:
            recovery = recovered.get("technical_recovery")
            if (
                not isinstance(recovery, dict)
                or recovery.get("proposal_regenerated") is not False
                or recovery.get("implementation_regenerated") is not False
                or recovery.get("candidate_revalidated") is not False
                or recovery.get("scientific_hypothesis_sha256")
                != contract["order_22_recovery"]["scientific_hypothesis_sha256"]
            ):
                raise ValueError("order 22 did not preserve the frozen proposal")
        cells.append(recovered)
    cells.sort(key=lambda item: int(item["order"]))
    if [item["order"] for item in cells] != list(range(1, 25)):
        raise ValueError("recovered Native cells are incomplete")

    parent_definitions = {item.parent_id: item for item in PARENTS}
    domain_results: list[dict[str, Any]] = []
    for parent_id in ("hill", "dream4"):
        definition = parent_definitions[parent_id]
        parent_dir = root / "parents" / parent_id
        source_contract = _load(parent_dir / "contract.json")
        source_analysis = _load(parent_dir / "analysis.json")
        parent_record = parent_contract["parent_records"][parent_id]
        if (
            _sha256(parent_dir / "contract.json")
            != parent_record["contract_sha256"]
            or _sha256(parent_dir / "analysis.json")
            != parent_record["analysis_sha256"]
        ):
            raise ValueError(f"copied comparator parent changed: {parent_id}")
        task_results: list[dict[str, Any]] = []
        for task_id in [str(value) for value in source_contract["task_ids"]]:
            native_cells = [cell for cell in cells if cell["task_id"] == task_id]
            if len(native_cells) != 6:
                raise ValueError(f"six Native cells required: {task_id}")
            native_candidate = fmean(
                float(cell["candidate_metric"]) for cell in native_cells
            )
            native_final = fmean(float(cell["final_metric"]) for cell in native_cells)
            literature_candidate = _literature_absolute(
                parent_analysis=source_analysis,
                parent_contract=source_contract,
                task_id=task_id,
                metric_key=definition.metric_key,
                stage="candidate",
            )
            literature_final = _literature_absolute(
                parent_analysis=source_analysis,
                parent_contract=source_contract,
                task_id=task_id,
                metric_key=definition.metric_key,
                stage="final",
            )
            literature_cells = [
                cell
                for cell in source_analysis["cells"]
                if cell.get("task_id") == task_id
                and cell.get("arm") == "LITERATURE_PRIOR"
            ]
            task_results.append(
                {
                    "task_id": task_id,
                    "metric_key": definition.metric_key,
                    "literature_weighted_candidate_metric": literature_candidate,
                    "native_mean_candidate_metric": native_candidate,
                    "literature_minus_native_candidate_delta": (
                        literature_candidate - native_candidate
                    ),
                    "literature_weighted_final_metric": literature_final,
                    "native_mean_final_metric": native_final,
                    "literature_minus_native_final_delta": (
                        literature_final - native_final
                    ),
                    "native_invalid_count": sum(
                        cell["candidate_valid"] is False for cell in native_cells
                    ),
                    "native_mean_total_tokens": fmean(
                        int(cell["input_tokens"]) + int(cell["output_tokens"])
                        for cell in native_cells
                    ),
                    "literature_mean_total_tokens": fmean(
                        int(cell["input_tokens"]) + int(cell["output_tokens"])
                        for cell in literature_cells
                    ),
                }
            )
        domain_results.append(
            {
                "parent_id": parent_id,
                "domain": definition.domain,
                "metric_key": definition.metric_key,
                "tasks": task_results,
                "literature_minus_native_candidate_delta": fmean(
                    float(row["literature_minus_native_candidate_delta"])
                    for row in task_results
                ),
                "literature_minus_native_final_delta": fmean(
                    float(row["literature_minus_native_final_delta"])
                    for row in task_results
                ),
                "native_invalid_count": sum(
                    int(row["native_invalid_count"]) for row in task_results
                ),
            }
        )
    continue_to_deepscientist = all(
        float(row["literature_minus_native_candidate_delta"]) > 0.0
        and int(row["native_invalid_count"]) == 0
        for row in domain_results
    )
    return {
        "contract_version": "egab.v14_autoresearch_native_recovery_analysis.v1",
        "status": "autoresearch_native_recovery_complete",
        "analysis_type": "supplementary_postoutcome_native_baseline_with_technical_recovery",
        "cell_count": len(cells),
        "task_count": 4,
        "domain_count": 2,
        "cells": cells,
        "domains": domain_results,
        "native_invalid_count": sum(
            int(row["native_invalid_count"]) for row in domain_results
        ),
        "continue_to_deepscientist_native": continue_to_deepscientist,
        "model": contract["model"],
        "reasoning_effort": contract["reasoning_effort"],
        "hidden_metrics_used": False,
        "formal_significance_claim_made": False,
        "technical_recovery": {
            "accepted_v2_orders": list(PARENT_ACCEPTED_ORDERS),
            "recovery_orders": list(RECOVERY_ORDERS),
            "order_22_proposal_regenerated": False,
            "order_22_implementation_regenerated": False,
            "order_22_candidate_revalidated": False,
            "failure": contract["order_22_recovery"]["failure"],
        },
        "claim_boundary": contract["claim_boundary"],
        "next_action": (
            "freeze_deepscientist_native_followup"
            if continue_to_deepscientist
            else "diagnose_complete_system_native_gap"
        ),
    }


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# EGAB V14 AutoResearch Native Recovery",
        "",
        f"Status: **{report['status']}**",
        "",
        "| Domain | Metric | Literature - Native candidate | Literature - Native final | Native invalid |",
        "|---|---|---:|---:|---:|",
    ]
    for row in report["domains"]:
        lines.append(
            f"| {row['domain']} | {row['metric_key']} | "
            f"{row['literature_minus_native_candidate_delta']:+.6f} | "
            f"{row['literature_minus_native_final_delta']:+.6f} | "
            f"{row['native_invalid_count']} |"
        )
    lines.extend(
        [
            "",
            "Technical recovery: V2 orders 1-21 were preserved; order 22 adopted its frozen completed agent round without new model calls or candidate revalidation; orders 23-24 were fresh.",
            "",
            f"Continue to DeepScientist Native: `{str(report['continue_to_deepscientist_native']).lower()}`.",
            "",
            str(report["claim_boundary"]),
            "",
            f"Next action: `{report['next_action']}`.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", type=Path, required=True)
    args = parser.parse_args(argv)
    root = args.experiment_root.expanduser().resolve()
    output_json = root / OUTPUT_JSON
    output_md = root / OUTPUT_MD
    if output_json.exists() or output_md.exists():
        raise FileExistsError(output_json if output_json.exists() else output_md)
    report = analyze(root)
    atomic_write_json(output_json, report)
    output_md.write_text(_markdown(report), encoding="utf-8", newline="\n")
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
