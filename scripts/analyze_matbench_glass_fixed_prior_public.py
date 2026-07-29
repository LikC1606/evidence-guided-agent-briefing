#!/usr/bin/env python3
"""Audit and summarize the Matbench glass V8 public gate."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import statistics
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_prior_contracts import atomic_write_json


TASK_ID = "matbench-glass-classification-v0"
ARMS = (
    "EVIDENCE_ONLY",
    "UNIFORM_PRIOR",
    "LITERATURE_PRIOR",
    "PERMUTED_PRIOR",
)
REPLICATES = ("1", "2", "3")


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _finite(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _paired_comparisons(
    by_key: dict[tuple[str, str], dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    comparisons: dict[str, dict[str, Any]] = {}
    for control in ("EVIDENCE_ONLY", "UNIFORM_PRIOR", "PERMUTED_PRIOR"):
        differences = [
            float(by_key[("LITERATURE_PRIOR", replicate)]["final_roc_auc"])
            - float(by_key[(control, replicate)]["final_roc_auc"])
            for replicate in REPLICATES
        ]
        comparisons[control] = {
            "differences": differences,
            "mean_roc_auc_difference": statistics.mean(differences),
            "wins": sum(value > 0.0 for value in differences),
            "ties": sum(value == 0.0 for value in differences),
            "losses": sum(value < 0.0 for value in differences),
        }
    return comparisons


def analyze(root: Path) -> dict[str, Any]:
    experiment = root.expanduser().resolve()
    execution = _load(experiment / "execution_manifest.json")
    block_plan = _load(experiment / "PUBLIC_DEVELOPMENT_PLAN.json")
    protocol = str(execution.get("protocol_id") or "")
    if execution.get("task_ids") != [TASK_ID]:
        raise ValueError("Glass task is not the only frozen task")
    evaluator_map = execution.get("evaluator_sha256")
    if not isinstance(evaluator_map, dict) or TASK_ID not in evaluator_map:
        raise ValueError("frozen evaluator hash is missing")
    evaluator_hash = str(evaluator_map[TASK_ID])
    expected_rows = execution.get("public_row_count")
    if isinstance(expected_rows, bool) or not isinstance(expected_rows, int) or expected_rows < 1:
        raise ValueError("execution manifest requires a positive public_row_count")

    cells: dict[tuple[str, str], Path] = {}
    for status_path in (experiment / "campaigns" / "development").glob(
        "cell-*/cell_status.json"
    ):
        status = _load(status_path)
        if not str(status.get("cell_id") or "").startswith(protocol + "|"):
            continue
        key = (str(status.get("arm")), str(status.get("replicate_id")))
        if key in cells:
            raise ValueError(f"duplicate public cell: {key}")
        cells[key] = status_path.parent

    expected_keys: list[tuple[str, str]] = []
    rows: list[dict[str, Any]] = []
    violations: list[str] = []
    for block in block_plan.get("rows", []):
        if not isinstance(block, dict):
            raise ValueError("public block rows must be objects")
        key = (str(block.get("arm")), str(block.get("replicate_id")))
        expected_keys.append(key)
        cell = cells.get(key)
        if cell is None:
            violations.append(f"missing_cell:{key}")
            continue
        status = _load(cell / "cell_status.json")
        round_root = cell / "rounds" / "round_001"
        agent = _load(round_root / "agent_report.json")
        manifest = _load(round_root / "round_manifest.json")
        evaluation = _load(round_root / "evaluation.json")
        arm_manifest = _load(
            experiment / "arms" / TASK_ID / key[0] / "arm_manifest.json"
        )
        selection = agent.get("public_selection")
        tool_audit = agent.get("tool_audit")
        metrics = evaluation.get("metrics")
        method_path = round_root / "method.py"
        method_hash = (
            hashlib.sha256(method_path.read_bytes()).hexdigest()
            if method_path.is_file()
            else None
        )
        prefix = f"{key[0]}:replicate-{key[1]}"
        checks = {
            "complete": status.get("status") == "complete"
            and status.get("completed_rounds") == [1],
            "counted_once": status.get("counted") is True
            and status.get("automatic_retry") is False,
            "agent": agent.get("status") == "ok"
            and agent.get("model_invocations") == 1,
            "agent_contract": agent.get("automatic_retry") is False
            and agent.get("online_prior_update") is False
            and agent.get("proposal_space") == "open",
            "deepscientist": isinstance(agent.get("deepscientist_setup"), dict)
            and agent["deepscientist_setup"].get("status") == "ok",
            "selection": isinstance(selection, dict),
            "tool_audit": isinstance(tool_audit, dict)
            and tool_audit.get("status") == "ok"
            and not tool_audit.get("violations"),
            "agent_public_calls": isinstance(tool_audit, dict)
            and tool_audit.get("public_validation_calls") == 0,
            "model": agent.get("model") == execution.get("execution_model"),
            "reasoning": agent.get("reasoning_effort")
            == execution.get("execution_reasoning_effort"),
            "runner": manifest.get("runner_code_sha256")
            == execution.get("runner_code_sha256"),
            "prompt": manifest.get("prompt_template_sha256")
            == execution.get("prompt_template_sha256"),
            "evaluator": manifest.get("evaluator_sha256") == evaluator_hash
            and isinstance(metrics, dict)
            and metrics.get("evaluator_sha256") == evaluator_hash,
            "arm_identity": manifest.get("arm") == key[0]
            and manifest.get("evidence_packet_sha256")
            == arm_manifest.get("evidence_packet_sha256")
            and manifest.get("task_start_prior_sha256")
            == next(
                (
                    row.get("sha256")
                    for row in arm_manifest.get("files", [])
                    if isinstance(row, dict)
                    and row.get("path") == "task_start_prior.json"
                ),
                None,
            )
            and manifest.get("factor_text_sha256")
            == arm_manifest.get("factor_text_sha256"),
            "method_hash": isinstance(selection, dict)
            and selection.get("final_edit_sha256", {}).get("method.py") == method_hash,
            "public_split": isinstance(metrics, dict)
            and metrics.get("split") == "public"
            and metrics.get("row_count") == expected_rows,
            "valid_submission": isinstance(metrics, dict)
            and metrics.get("status") == "ok"
            and metrics.get("submission_valid") is True,
        }
        violations.extend(
            f"{prefix}:{name}" for name, passed in checks.items() if not passed
        )
        if not isinstance(selection, dict):
            continue
        candidate = selection.get("candidate_metric")
        final = selection.get("final_metric")
        if not _finite(candidate) or not _finite(final):
            violations.append(f"{prefix}:non_finite_metric")
            continue
        rows.append(
            {
                "arm": key[0],
                "replicate_id": key[1],
                "cell": cell.name,
                "candidate_roc_auc": float(candidate),
                "final_roc_auc": float(final),
                "candidate_promoted": selection.get("candidate_promoted") is True,
                "method_sha256": method_hash,
            }
        )

    expected_set = {(arm, replicate) for arm in ARMS for replicate in REPLICATES}
    if len(expected_keys) != 12 or set(expected_keys) != expected_set:
        violations.append("block_plan_requires_four_by_three_design")
    if set(cells) != expected_set:
        violations.append("campaign_cells_do_not_match_block_plan")
    if violations:
        raise ValueError("public gate audit failed: " + ", ".join(violations))

    by_key = {(row["arm"], row["replicate_id"]): row for row in rows}
    summary: dict[str, dict[str, Any]] = {}
    for arm in ARMS:
        arm_rows = [by_key[(arm, replicate)] for replicate in REPLICATES]
        candidates = [float(row["candidate_roc_auc"]) for row in arm_rows]
        finals = [float(row["final_roc_auc"]) for row in arm_rows]
        summary[arm] = {
            "mean_candidate_roc_auc": statistics.mean(candidates),
            "stdev_candidate_roc_auc": statistics.stdev(candidates),
            "mean_final_roc_auc": statistics.mean(finals),
            "stdev_final_roc_auc": statistics.stdev(finals),
            "promotion_count": sum(bool(row["candidate_promoted"]) for row in arm_rows),
            "replicate_count": len(arm_rows),
        }
    return {
        "contract_version": "egab.matbench_glass_public_gate_analysis.v1",
        "status": "complete",
        "decision": "pass_to_frozen_owner_only_hidden_evaluation",
        "protocol_id": protocol,
        "task_id": TASK_ID,
        "hidden_fold": execution.get("hidden_fold"),
        "public_fold": execution.get("public_fold"),
        "metric_key": "roc_auc",
        "metric_direction": "increase",
        "baseline_public_roc_auc": execution["baseline_metric"][TASK_ID],
        "public_row_count": expected_rows,
        "replicate_count": 3,
        "rows": rows,
        "arm_summary": summary,
        "literature_final_paired_comparisons": _paired_comparisons(by_key),
        "hidden_model_calls_allowed": False,
        "automatic_retry": False,
        "claim_boundary": (
            "Public fold 3 selects each cell's method only. It is not efficacy evidence; "
            "all methods must be frozen before zero-model-call hidden fold-4 evaluation."
        ),
    }


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Matbench Glass Public Gate",
        "",
        "| Arm | Mean candidate ROC-AUC | Mean final ROC-AUC | Promotions |",
        "|---|---:|---:|---:|",
    ]
    for arm in ARMS:
        row = report["arm_summary"][arm]
        lines.append(
            f"| {arm} | {row['mean_candidate_roc_auc']:.6f} | "
            f"{row['mean_final_roc_auc']:.6f} | {row['promotion_count']}/3 |"
        )
    lines.extend(
        [
            "",
            "All 12 cells passed the frozen runner, evaluator, arm, method-hash, and "
            "tool-audit contracts. Agent-side public evaluation calls were zero.",
            "",
            "Public fold 3 is a selection endpoint only. The selected methods may now "
            "be hash-frozen for owner-only hidden fold 4 evaluation.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", required=True, type=Path)
    args = parser.parse_args(argv)
    root = args.experiment_root.expanduser().resolve()
    report = analyze(root)
    atomic_write_json(root / "PUBLIC_GATE_ANALYSIS.json", report)
    (root / "PUBLIC_GATE_ANALYSIS.md").write_text(
        _markdown(report), encoding="utf-8", newline="\n"
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
