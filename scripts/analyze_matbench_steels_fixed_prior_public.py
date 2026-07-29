#!/usr/bin/env python3
"""Audit and summarize a Matbench steels fixed-prior public gate."""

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


ARMS = (
    "EVIDENCE_ONLY",
    "UNIFORM_PRIOR",
    "LITERATURE_PRIOR",
    "PERMUTED_PRIOR",
)


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _finite(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _expected_public_rows(
    execution: dict[str, Any], *, legacy_default: int | None = None
) -> int:
    value = execution.get("public_row_count")
    if value is None and legacy_default is not None:
        value = legacy_default
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError("execution manifest requires a positive public_row_count")
    return value


def analyze(root: Path) -> dict[str, Any]:
    experiment = root.expanduser().resolve()
    execution = _load(experiment / "execution_manifest.json")
    block_plan = _load(experiment / "PUBLIC_DEVELOPMENT_PLAN.json")
    protocol = str(execution.get("protocol_id") or "")
    task_ids = execution.get("task_ids")
    if not isinstance(task_ids, list) or len(task_ids) != 1:
        raise ValueError("one frozen task is required")
    task_id = str(task_ids[0])
    evaluator_map = execution.get("evaluator_sha256")
    if not isinstance(evaluator_map, dict) or task_id not in evaluator_map:
        raise ValueError("frozen evaluator hash is missing")
    evaluator_hash = str(evaluator_map[task_id])
    expected_public_rows = _expected_public_rows(execution, legacy_default=62)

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

    rows: list[dict[str, Any]] = []
    violations: list[str] = []
    expected_keys: list[tuple[str, str]] = []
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
            experiment / "arms" / task_id / key[0] / "arm_manifest.json"
        )
        selection = agent.get("public_selection")
        tool_audit = agent.get("tool_audit")
        metrics = evaluation.get("metrics")
        method_path = round_root / "method.py"
        actual_method_hash = (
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
            "agent": agent.get("status") == "ok" and agent.get("model_invocations") == 1,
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
            and selection.get("final_edit_sha256", {}).get("method.py")
            == actual_method_hash,
            "public_split": isinstance(metrics, dict)
            and metrics.get("split") == "public"
            and metrics.get("row_count") == expected_public_rows,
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
                "candidate_mae": float(candidate),
                "final_mae": float(final),
                "candidate_promoted": selection.get("candidate_promoted") is True,
                "method_sha256": selection.get("final_edit_sha256", {}).get("method.py"),
            }
        )

    if len(expected_keys) != 12 or len(set(expected_keys)) != 12:
        violations.append("block_plan_requires_12_unique_cells")
    if set(cells) != set(expected_keys):
        violations.append("campaign_cells_do_not_match_block_plan")
    if violations:
        raise ValueError("public gate audit failed: " + ", ".join(violations))

    summary: dict[str, dict[str, Any]] = {}
    by_key = {(row["arm"], row["replicate_id"]): row for row in rows}
    for arm in ARMS:
        arm_rows = [row for row in rows if row["arm"] == arm]
        candidates = [float(row["candidate_mae"]) for row in arm_rows]
        finals = [float(row["final_mae"]) for row in arm_rows]
        summary[arm] = {
            "mean_candidate_mae": statistics.mean(candidates),
            "stdev_candidate_mae": statistics.stdev(candidates),
            "mean_final_mae": statistics.mean(finals),
            "stdev_final_mae": statistics.stdev(finals),
            "promotion_count": sum(bool(row["candidate_promoted"]) for row in arm_rows),
            "replicate_count": len(arm_rows),
        }
    comparisons: dict[str, dict[str, Any]] = {}
    for control in ("EVIDENCE_ONLY", "UNIFORM_PRIOR", "PERMUTED_PRIOR"):
        differences = [
            by_key[("LITERATURE_PRIOR", replicate)]["final_mae"]
            - by_key[(control, replicate)]["final_mae"]
            for replicate in ("1", "2", "3")
        ]
        comparisons[control] = {
            "mean_mae_difference": statistics.mean(differences),
            "differences": differences,
            "wins": sum(value < 0.0 for value in differences),
            "ties": sum(value == 0.0 for value in differences),
            "losses": sum(value > 0.0 for value in differences),
        }
    return {
        "contract_version": "egab.matbench_steels_public_gate_analysis.v2",
        "status": "complete",
        "decision": "pass_to_frozen_owner_only_hidden_evaluation",
        "protocol_id": protocol,
        "task_id": task_id,
        "hidden_fold": execution.get("hidden_fold"),
        "public_fold": execution.get("public_fold"),
        "metric_key": "mae",
        "metric_direction": "decrease",
        "baseline_public_mae": execution["baseline_metric"][task_id],
        "public_row_count": expected_public_rows,
        "replicate_count": 3,
        "rows": rows,
        "arm_summary": summary,
        "literature_final_paired_comparisons": comparisons,
        "hidden_model_calls_allowed": False,
        "automatic_retry": False,
        "claim_boundary": (
            "Public development is a per-cell selection endpoint. Frozen owner-only hidden "
            "evaluation is required; no efficacy claim follows from public MAE."
        ),
    }


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Matbench Steels Fold-2 Public Gate",
        "",
        f"Protocol: `{report['protocol_id']}`. Public fold: {report['public_fold']}; "
        f"hidden fold: {report['hidden_fold']}.",
        "",
        "| Arm | Mean candidate MAE | Mean final MAE | Promotions |",
        "|---|---:|---:|---:|",
    ]
    for arm in ARMS:
        row = report["arm_summary"][arm]
        lines.append(
            f"| {arm} | {row['mean_candidate_mae']:.3f} | "
            f"{row['mean_final_mae']:.3f} | {row['promotion_count']}/3 |"
        )
    lines.extend(
        [
            "",
            "All 12 cells completed once with matching evaluator, runner, prompt, model, "
            "and tool-audit contracts. Agent-side public evaluation calls were zero.",
            "",
            "Public MAE is a selection endpoint only. Selected methods may now be hash-frozen "
            "for one zero-model-call hidden fold-2 evaluation; no public result is treated as "
            "efficacy evidence.",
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
