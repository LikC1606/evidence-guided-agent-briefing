#!/usr/bin/env python3
"""Analyze the frozen V14 DeepScientist Native supplementary baseline."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
from statistics import fmean
from typing import Any

from scripts.run_egab_v14_deepscientist_native_followup import (
    ARM,
    CONTRACT_NAME,
    CONTRACT_VERSION,
    PARENTS,
    _cell,
    _cell_root,
)
from scripts.task_prior_contracts import atomic_write_json


OUTPUT_JSON = "DEEPSCIENTIST_NATIVE_FOLLOWUP_ANALYSIS.json"
OUTPUT_MD = "DEEPSCIENTIST_NATIVE_FOLLOWUP_ANALYSIS.md"
STRATA = ("shared_true", "literature_only_true", "shared_false")


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _finite(value: object, *, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"numeric value required for {label}")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"finite value required for {label}")
    return number


def _candidate_metric(selection: dict[str, Any], *, label: str) -> tuple[float, bool]:
    if bool(selection.get("candidate_valid")):
        return _finite(selection.get("candidate_metric"), label=label), False
    return _finite(selection.get("incumbent_metric"), label=f"{label} incumbent"), True


def _literature_absolute(
    *,
    parent_analysis: dict[str, Any],
    parent_contract: dict[str, Any],
    task_id: str,
    metric_key: str,
    stage: str,
) -> float:
    metric_suffix = "roc_auc" if metric_key == "roc_auc" else "auprc"
    field = f"literature_{stage}_public_{metric_suffix}"
    probabilities = parent_contract.get("estimator", {}).get(
        "stratum_probabilities"
    )
    pairs = parent_analysis.get("pairs")
    if not isinstance(probabilities, dict) or not isinstance(pairs, list):
        raise ValueError("parent estimator inputs are missing")
    estimate = 0.0
    for stratum in STRATA:
        values = [
            _finite(row[field], label=f"{task_id}:{field}")
            for row in pairs
            if isinstance(row, dict)
            and row.get("task_id") == task_id
            and row.get("stratum") == stratum
        ]
        if not values:
            raise ValueError(f"parent stratum is missing: {task_id}:{stratum}")
        estimate += _finite(
            probabilities[stratum], label=f"probability:{stratum}"
        ) * fmean(values)
    return estimate


def analyze(experiment_root: Path) -> dict[str, Any]:
    root = experiment_root.expanduser().resolve()
    contract = _load(root / CONTRACT_NAME)
    if contract.get("contract_version") != CONTRACT_VERSION:
        raise ValueError("unsupported DeepScientist Native contract")
    if contract.get("hidden_evaluation_allowed") is not False:
        raise ValueError("DeepScientist Native analysis must remain public-only")
    if _sha256(Path(__file__)) != contract["analyzer_script_sha256"]:
        raise ValueError("DeepScientist Native analyzer changed after freeze")
    runner = Path(__file__).with_name(
        "run_egab_v14_deepscientist_native_followup.py"
    )
    if _sha256(runner) != contract["runner_script_sha256"]:
        raise ValueError("DeepScientist Native runner changed after freeze")
    rows = contract.get("rows")
    if not isinstance(rows, list) or len(rows) != 24:
        raise ValueError("DeepScientist Native analysis requires 24 rows")

    cells: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("DeepScientist Native row must be an object")
        order = int(row["order"])
        cell = _cell(row, contract)
        cell_root = _cell_root(root, cell)
        status = _load(cell_root / "cell_status.json")
        if (
            status.get("status") != "complete"
            or status.get("completed_rounds") != [1]
            or status.get("counted") is not True
        ):
            raise ValueError(f"DeepScientist Native cell is incomplete: order {order}")
        round_root = cell_root / "rounds" / "round_001"
        report = _load(round_root / "agent_report.json")
        round_manifest = _load(round_root / "round_manifest.json")
        evaluation = _load(round_root / "evaluation.json")
        hypothesis = _load(round_root / "scientific_hypothesis.json")
        trace = _load(round_root / "evidence_use_trace.json")
        implementation = _load(round_root / "implementation_trace.json")
        selection = report.get("public_selection")
        model_home = report.get("model_home")
        setup = report.get("deepscientist_setup")
        stages = report.get("stages")
        metrics = evaluation.get("metrics")
        if not all(
            isinstance(value, expected)
            for value, expected in (
                (selection, dict),
                (model_home, dict),
                (setup, dict),
                (stages, list),
                (metrics, dict),
            )
        ):
            raise ValueError(f"DeepScientist Native report is incomplete: order {order}")
        if (
            evaluation.get("phase") != "development"
            or metrics.get("split") != "public"
            or metrics.get("evaluator_sha256") != row["evaluator_sha256"]
        ):
            raise ValueError(f"DeepScientist Native evaluator mismatch: order {order}")
        if (
            report.get("framework") != "deepscientist"
            or report.get("arm") != ARM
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
            raise ValueError(f"DeepScientist Native isolation failed: order {order}")
        if (
            setup.get("status") != "ok"
            or setup.get("profile") != contract["deepscientist_profile"]
            or setup.get("workspace_mode")
            != contract["deepscientist_workspace_mode"]
            or len(stages) != 2
            or any(
                not isinstance(stage, dict)
                or stage.get("return_code") != 0
                or stage.get("timed_out") is not False
                for stage in stages
            )
            or report.get("frozen_implementation_skill_sha256")
            != contract["frozen_implementation_skill_sha256"]
        ):
            raise ValueError(f"DeepScientist Native setup failed: order {order}")
        if (
            report.get("model") != contract["model"]
            or report.get("reasoning_effort") != contract["reasoning_effort"]
            or model_home.get("status") != "ok"
            or model_home.get("errors")
        ):
            raise ValueError(f"DeepScientist Native model mismatch: order {order}")
        if hypothesis.get("hypothesis_id") != implementation.get("hypothesis_id"):
            raise ValueError(f"hypothesis/implementation mismatch: order {order}")
        environment_hash = round_manifest.get("environment_contract_sha256")
        if not isinstance(environment_hash, str) or len(environment_hash) != 64:
            raise ValueError(f"environment contract missing: order {order}")
        candidate, imputed = _candidate_metric(
            selection, label=f"candidate:{row['metric_key']}"
        )
        cells.append(
            {
                "order": order,
                "parent_id": row["parent_id"],
                "domain": row["domain"],
                "task_id": row["task_id"],
                "replicate_id": row["replicate_id"],
                "arm": ARM,
                "metric_key": row["metric_key"],
                "hypothesis_id": hypothesis["hypothesis_id"],
                "hypothesis_statement": hypothesis["statement"],
                "implementation_summary": implementation.get(
                    "implementation_summary"
                ),
                "candidate_valid": bool(selection["candidate_valid"]),
                "candidate_metric": candidate,
                "candidate_metric_imputed_from_incumbent": imputed,
                "candidate_promoted": bool(selection["candidate_promoted"]),
                "final_metric": _finite(
                    selection["final_metric"], label="final metric"
                ),
                "baseline_metric": float(row["baseline_metric"]),
                "deepscientist_profile": setup["profile"],
                "deepscientist_workspace_mode": setup["workspace_mode"],
                "deepscientist_stage_count": len(stages),
                "model": report["model"],
                "reasoning_effort": report["reasoning_effort"],
                "model_config_sha256": model_home["config_sha256"],
                "environment_contract_sha256": environment_hash,
                "input_tokens": int(report["usage"]["input_tokens"]),
                "output_tokens": int(report["usage"]["output_tokens"]),
                "hidden_metric_used": False,
                "evaluation_split": metrics["split"],
                "fresh_execution": True,
            }
        )

    parent_definitions = {item.parent_id: item for item in PARENTS}
    domain_results: list[dict[str, Any]] = []
    for parent_id in ("hill", "dream4"):
        definition = parent_definitions[parent_id]
        parent_root = root / "parents" / parent_id
        parent_contract_path = parent_root / "contract.json"
        parent_analysis_path = parent_root / "analysis.json"
        parent_contract = _load(parent_contract_path)
        parent_analysis = _load(parent_analysis_path)
        record = contract["parent_records"][parent_id]
        if (
            _sha256(parent_contract_path) != record["contract_sha256"]
            or _sha256(parent_analysis_path) != record["analysis_sha256"]
        ):
            raise ValueError(f"copied parent hash mismatch: {parent_id}")
        task_results: list[dict[str, Any]] = []
        for task_id in [str(value) for value in parent_contract["task_ids"]]:
            native_cells = [cell for cell in cells if cell["task_id"] == task_id]
            if len(native_cells) != 6:
                raise ValueError(f"six Native cells required: {task_id}")
            native_candidate = fmean(
                float(cell["candidate_metric"]) for cell in native_cells
            )
            native_final = fmean(float(cell["final_metric"]) for cell in native_cells)
            literature_candidate = _literature_absolute(
                parent_analysis=parent_analysis,
                parent_contract=parent_contract,
                task_id=task_id,
                metric_key=definition.metric_key,
                stage="candidate",
            )
            literature_final = _literature_absolute(
                parent_analysis=parent_analysis,
                parent_contract=parent_contract,
                task_id=task_id,
                metric_key=definition.metric_key,
                stage="final",
            )
            literature_cells = [
                cell
                for cell in parent_analysis["cells"]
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

    environment_hashes = sorted(
        {str(cell["environment_contract_sha256"]) for cell in cells}
    )
    setup_integrity = (
        len(cells) == 24
        and all(cell["deepscientist_workspace_mode"] == "copilot" for cell in cells)
        and all(cell["deepscientist_stage_count"] == 2 for cell in cells)
        and all(cell["evaluation_split"] == "public" for cell in cells)
        and all(cell["hidden_metric_used"] is False for cell in cells)
        and all(cell["fresh_execution"] is True for cell in cells)
        and len(environment_hashes) == 1
    )
    support_gate_passed = setup_integrity and all(
        float(row["literature_minus_native_candidate_delta"]) > 0.0
        and int(row["native_invalid_count"]) == 0
        for row in domain_results
    )
    return {
        "contract_version": "egab.v14_deepscientist_native_followup_analysis.v1",
        "status": "deepscientist_native_followup_complete",
        "analysis_type": "supplementary_postoutcome_native_baseline",
        "cell_count": len(cells),
        "task_count": 4,
        "domain_count": 2,
        "cells": cells,
        "domains": domain_results,
        "native_invalid_count": sum(
            int(row["native_invalid_count"]) for row in domain_results
        ),
        "real_deepscientist_cells": len(cells),
        "deepscientist_setup_integrity_passed": setup_integrity,
        "environment_contract_sha256_values": environment_hashes,
        "complete_system_support_gate_passed": support_gate_passed,
        "model": contract["model"],
        "reasoning_effort": contract["reasoning_effort"],
        "hidden_metrics_used": False,
        "formal_significance_claim_made": False,
        "claim_boundary": contract["claim_boundary"],
        "next_action": (
            "expand_independent_tasks"
            if support_gate_passed
            else "diagnose_deepscientist_native_gap"
        ),
    }


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# EGAB V14 DeepScientist Native Follow-Up",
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
            "Complete-system support gate: "
            f"`{str(report['complete_system_support_gate_passed']).lower()}`.",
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
