#!/usr/bin/env python3
"""Freeze complete V15 UCR trajectories before owner-only hidden evaluation."""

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

from scripts.analyze_predictive_prior_v15_campaign import INPUT_CONTRACT
from scripts.generate_predictive_prior_v15_arms import V15_ARMS
from scripts.task_prior_contracts import atomic_write_json


CAMPAIGN_CONTRACT = "egab.ucr_predictive_v15_main_campaign.v5"
FREEZE_CONTRACT = "egab.ucr_predictive_v15_trajectory_freeze.v1"
HIDDEN_PLAN_CONTRACT = "egab.ucr_predictive_v15_hidden_plan.v1"
ROUND_FILES = (
    "agent_report.json",
    "evaluation.json",
    "evidence_use_trace.json",
    "implementation_trace.json",
    "method.py",
    "round_manifest.json",
    "scientific_hypothesis.json",
)


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _canonical_sha256(payload: object) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _cell_root(campaign: Path, cell_id: str) -> Path:
    digest = hashlib.sha256(cell_id.encode("utf-8")).hexdigest()[:16]
    return campaign / "campaigns" / f"cell-{digest}"


def _factors_by_task(contract: dict[str, Any]) -> dict[str, list[str]]:
    factors: dict[str, list[str]] = {}
    for task_id in contract["task_ids"]:
        row = next(
            cell
            for cell in contract["cells"]
            if cell["task_id"] == task_id and cell["arm"] == "LITERATURE_PRIOR"
        )
        prior = _load(Path(str(row["arm_bundle_path"])) / "task_start_prior.json")
        ids = [str(factor["factor_id"]) for factor in prior["factors"]]
        if not ids or len(ids) != len(set(ids)):
            raise ValueError(f"invalid V15 factor IDs: {task_id}")
        factors[str(task_id)] = ids
    return factors


def freeze(*, campaign_root: Path, output_root: Path) -> dict[str, Any]:
    campaign = campaign_root.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    contract_path = campaign / "CAMPAIGN_CONTRACT.json"
    contract = _load(contract_path)
    if (
        contract.get("contract_version") != CAMPAIGN_CONTRACT
        or contract.get("status") != "frozen_before_agent_calls"
        or contract.get("hidden_evaluation_allowed") is not False
        or contract.get("hidden_metrics_computed") is not False
        or contract.get("online_prior_update") is not False
        or contract.get("proposal_space") != "open"
        or contract.get("automatic_retry") is not False
    ):
        raise ValueError("V15 campaign is not eligible for trajectory freeze")
    cells = contract.get("cells")
    rounds = int(contract.get("rounds_per_cell", 0))
    expected_cells = len(contract.get("task_ids", [])) * len(
        contract.get("frameworks", [])
    ) * len(V15_ARMS)
    if (
        not isinstance(cells, list)
        or len(cells) != expected_cells
        or int(contract.get("cell_count", 0)) != expected_cells
        or rounds != 3
    ):
        raise ValueError("V15 campaign design is incomplete")
    factors = _factors_by_task(contract)
    task_rows = {str(row["task_id"]): row for row in contract["tasks"]}
    frozen_rows: list[dict[str, Any]] = []
    analysis_rows: list[dict[str, Any]] = []
    total_model_calls = 0
    repair_calls = 0
    for cell in sorted(cells, key=lambda row: int(row["execution_order"])):
        cell_id = str(cell["cell_id"])
        root = _cell_root(campaign, cell_id)
        status_path = root / "cell_status.json"
        status = _load(status_path)
        if (
            status.get("status") != "complete"
            or status.get("cell_id") != cell_id
            or status.get("task_id") != cell["task_id"]
            or status.get("framework") != cell["framework"]
            or status.get("arm") != cell["arm"]
            or status.get("completed_rounds") != list(range(1, rounds + 1))
            or status.get("automatic_retry") is not False
        ):
            raise ValueError(f"incomplete or mismatched V15 cell: {cell_id}")
        cumulative_tokens = 0
        round_hashes: list[dict[str, Any]] = []
        final_report: dict[str, Any] | None = None
        for round_index in range(1, rounds + 1):
            round_root = root / "rounds" / f"round_{round_index:03d}"
            hashes = {name: _sha256(round_root / name) for name in ROUND_FILES}
            report = _load(round_root / "agent_report.json")
            evaluation = _load(round_root / "evaluation.json")
            if (
                report.get("status") != "ok"
                or report.get("round") != round_index
                or report.get("online_prior_update") is not False
                or report.get("proposal_trace_invalid_after_correction") is not False
                or report.get("open-proposal_tool_audit", {}).get("status") != "ok"
                or report.get("open-proposal_tool_audit", {}).get("violations") != []
                or report.get("frozen-hypothesis-execution_tool_audit", {}).get("status")
                != "ok"
                or report.get("frozen-hypothesis-execution_tool_audit", {}).get(
                    "violations"
                )
                != []
                or evaluation.get("status") != "ok"
                or evaluation.get("round") != round_index
                or evaluation.get("metrics", {}).get("split") != "public"
                or evaluation.get("evaluator_sha256") != cell["evaluator_sha256"]
            ):
                raise ValueError(
                    f"invalid V15 round: {cell_id}/round-{round_index}"
                )
            calls = int(report["model_invocations"])
            repaired = bool(report.get("metric_blind_repair_attempted"))
            if calls != 2 + int(repaired) or (
                repaired
                and report.get("metric_blind_repair_resolved_failure") is not True
            ):
                raise ValueError(f"invalid V15 model-call accounting: {cell_id}")
            total_model_calls += calls
            repair_calls += int(repaired)
            cumulative_tokens += int(report["model_tokens"])
            baseline = float(cell["baseline_metric"])
            metric = float(evaluation["metric_value"])
            headroom = 1.0 - baseline
            normalized = (metric - baseline) / headroom
            analysis_rows.append(
                {
                    "task_id": str(cell["task_id"]),
                    "framework": str(cell["framework"]),
                    "replicate_id": str(cell["replicate_id"]),
                    "arm": str(cell["arm"]),
                    "round": round_index,
                    "normalized_utility": normalized,
                    "cumulative_cost": float(cumulative_tokens),
                    "proposal_valid": True,
                    "prior_available": bool(report["prior_available"]),
                    "prior_decision": str(report["prior_decision"]),
                    "factor_ids_used": list(report["prior_factor_ids_used"]),
                }
            )
            round_hashes.append(
                {
                    "round": round_index,
                    "model_invocations": calls,
                    "model_tokens": int(report["model_tokens"]),
                    "public_metric": metric,
                    "files": hashes,
                }
            )
            final_report = report
        if final_report is None:
            raise AssertionError("V15 cell has no final report")
        method = root / "workspace" / "method.py"
        train = root / "workspace" / "public" / "train.csv"
        method_sha256 = _sha256(method)
        expected_method = final_report.get("public_selection", {}).get(
            "final_edit_sha256", {}
        ).get("method.py")
        if method_sha256 != expected_method:
            raise ValueError(f"V15 final method hash mismatch: {cell_id}")
        task = task_rows[str(cell["task_id"])]
        frozen_rows.append(
            {
                "execution_order": int(cell["execution_order"]),
                "cell_id": cell_id,
                "task_id": str(cell["task_id"]),
                "framework": str(cell["framework"]),
                "arm": str(cell["arm"]),
                "replicate_id": int(cell["replicate_id"]),
                "source_cell_root": str(root),
                "source_status_sha256": _sha256(status_path),
                "trajectory_sha256": _canonical_sha256(round_hashes),
                "rounds": round_hashes,
                "method_sha256": method_sha256,
                "train_sha256": _sha256(train),
                "owner_eval_path": str(Path(str(task["owner_eval_path"])).resolve()),
                "evaluator_sha256": str(cell["evaluator_sha256"]),
            }
        )
    if total_model_calls != expected_cells * rounds * 2 + repair_calls:
        raise ValueError("V15 total model-call accounting mismatch")

    output.mkdir(parents=True)
    for row in frozen_rows:
        source = Path(str(row["source_cell_root"])) / "workspace"
        target = (
            output
            / "methods"
            / str(row["task_id"])
            / str(row["framework"])
            / str(row["arm"])
            / f"replicate-{row['replicate_id']}"
        )
        (target / "public").mkdir(parents=True)
        shutil.copy2(source / "method.py", target / "method.py")
        shutil.copy2(source / "public" / "train.csv", target / "public" / "train.csv")
        row["local_workspace"] = str(target)
    analysis_input = {
        "contract_version": INPUT_CONTRACT,
        "round_budget": rounds,
        "target_normalized_utility": 0.5,
        "bootstrap_seed": 150027,
        "bootstrap_samples": 10000,
        "known_factor_ids_by_task": factors,
        "rows": analysis_rows,
    }
    atomic_write_json(output / "PUBLIC_ANALYSIS_INPUT.json", analysis_input)
    plan = {
        "contract_version": HIDDEN_PLAN_CONTRACT,
        "status": "frozen_after_all_public_trajectories",
        "source_campaign_root": str(campaign),
        "source_campaign_contract_sha256": _sha256(contract_path),
        "trajectory_count": expected_cells,
        "public_round_count": expected_cells * rounds,
        "model_calls_observed": total_model_calls,
        "metric_blind_repair_calls": repair_calls,
        "model_calls_allowed": False,
        "automatic_retry": False,
        "hidden_evaluation_authorized": True,
        "hidden_metrics_computed": False,
        "analysis_input_path": str(output / "PUBLIC_ANALYSIS_INPUT.json"),
        "analysis_input_sha256": _sha256(output / "PUBLIC_ANALYSIS_INPUT.json"),
        "rows": frozen_rows,
    }
    atomic_write_json(output / "HIDDEN_CONFIRMATORY_PLAN.json", plan)
    freeze_report = {
        "contract_version": FREEZE_CONTRACT,
        "status": "frozen",
        "campaign_contract_sha256": _sha256(contract_path),
        "hidden_plan_sha256": _sha256(output / "HIDDEN_CONFIRMATORY_PLAN.json"),
        "analysis_input_sha256": _sha256(output / "PUBLIC_ANALYSIS_INPUT.json"),
        "trajectory_count": expected_cells,
        "public_round_count": expected_cells * rounds,
        "model_calls_observed": total_model_calls,
        "metric_blind_repair_calls": repair_calls,
        "hidden_metrics_computed": False,
    }
    atomic_write_json(output / "TRAJECTORY_FREEZE_AUDIT.json", freeze_report)
    return freeze_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    args = parser.parse_args(argv)
    report = freeze(
        campaign_root=args.campaign_root,
        output_root=args.output_root,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
