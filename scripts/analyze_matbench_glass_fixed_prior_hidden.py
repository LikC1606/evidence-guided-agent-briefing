#!/usr/bin/env python3
"""Audit and summarize Matbench glass hidden fixed-prior results."""

from __future__ import annotations

import argparse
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
HIDDEN_ROWS = 1136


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
            float(by_key[("LITERATURE_PRIOR", replicate)]["roc_auc"])
            - float(by_key[(control, replicate)]["roc_auc"])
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


def analyze(*, root: Path, snapshot: Path) -> dict[str, Any]:
    hidden = root.expanduser().resolve()
    plan = _load(hidden / "HIDDEN_CONFIRMATORY_PLAN.json")
    audit = _load(hidden / "HIDDEN_EXECUTION_AUDIT.json")
    build = _load(snapshot.expanduser().resolve() / "build_manifest.json")
    evaluator_hash = str(plan.get("evaluator_sha256") or "")
    if plan.get("task_id") != TASK_ID or build.get("task_id") != TASK_ID:
        raise ValueError("Glass task identity mismatch")
    if build.get("hidden_fold") != 4 or build.get("public_fold") != 3:
        raise ValueError("hidden analysis requires the formal fold 4/3 snapshot")
    if audit.get("status") != "complete" or audit.get("model_calls") != 0:
        raise ValueError("hidden execution is not complete with zero model calls")
    if audit.get("row_count") != 12 or plan.get("row_count") != 12:
        raise ValueError("hidden execution requires exactly 12 methods")
    if audit.get("evaluator_sha256") != evaluator_hash:
        raise ValueError("hidden execution evaluator mismatch")

    rows: list[dict[str, Any]] = []
    violations: list[str] = []
    for frozen in plan.get("rows", []):
        arm = str(frozen.get("arm"))
        replicate = str(frozen.get("replicate_id"))
        metrics = _load(
            hidden / "results" / arm / f"replicate-{replicate}" / "metrics.json"
        )
        checks = {
            "arm": arm in ARMS,
            "status": metrics.get("status") == "ok"
            and metrics.get("submission_valid") is True,
            "split": metrics.get("split") == "hidden"
            and metrics.get("row_count") == HIDDEN_ROWS,
            "evaluator": metrics.get("evaluator_sha256") == evaluator_hash,
            "roc_auc": _finite(metrics.get("roc_auc")),
            "average_precision": _finite(metrics.get("average_precision")),
        }
        violations.extend(
            f"{arm}:replicate-{replicate}:{name}"
            for name, passed in checks.items()
            if not passed
        )
        if checks["roc_auc"] and checks["average_precision"]:
            rows.append(
                {
                    "arm": arm,
                    "replicate_id": replicate,
                    "roc_auc": float(metrics["roc_auc"]),
                    "average_precision": float(metrics["average_precision"]),
                    "method_sha256": frozen.get("method_sha256"),
                    "candidate_promoted": frozen.get("candidate_promoted"),
                }
            )
    expected = {(arm, replicate) for arm in ARMS for replicate in REPLICATES}
    if {(row["arm"], row["replicate_id"]) for row in rows} != expected:
        violations.append("hidden_rows_do_not_match_four_by_three_design")
    if violations:
        raise ValueError("hidden result audit failed: " + ", ".join(violations))

    baseline = float(build["baseline_metric"]["hidden"])
    by_key = {(row["arm"], row["replicate_id"]): row for row in rows}
    summary: dict[str, dict[str, Any]] = {}
    for arm in ARMS:
        roc_auc = [
            float(by_key[(arm, replicate)]["roc_auc"]) for replicate in REPLICATES
        ]
        average_precision = [
            float(by_key[(arm, replicate)]["average_precision"])
            for replicate in REPLICATES
        ]
        summary[arm] = {
            "roc_auc_values": roc_auc,
            "mean_roc_auc": statistics.mean(roc_auc),
            "stdev_roc_auc": statistics.stdev(roc_auc),
            "average_precision_values": average_precision,
            "mean_average_precision": statistics.mean(average_precision),
            "stdev_average_precision": statistics.stdev(average_precision),
            "above_baseline": sum(value > baseline for value in roc_auc),
        }
    comparisons = _paired_comparisons(by_key)
    literature = summary["LITERATURE_PRIOR"]["mean_roc_auc"]
    supports_all = all(
        literature > summary[arm]["mean_roc_auc"]
        for arm in ("EVIDENCE_ONLY", "UNIFORM_PRIOR", "PERMUTED_PRIOR")
    )
    return {
        "contract_version": "egab.matbench_glass_hidden_result.v1",
        "status": "complete",
        "task_id": TASK_ID,
        "hidden_fold": 4,
        "public_fold": 3,
        "metric_key": "roc_auc",
        "metric_direction": "increase",
        "baseline_hidden_roc_auc": baseline,
        "baseline_hidden_average_precision": float(
            build["baseline_secondary"]["hidden"]["average_precision"]
        ),
        "hidden_row_count": HIDDEN_ROWS,
        "rows": rows,
        "arm_summary": summary,
        "literature_paired_comparisons": comparisons,
        "claim_update": (
            "supports_literature_over_all_controls"
            if supports_all
            else "does_not_support_literature_over_all_controls"
        ),
        "statistical_significance_claim": False,
        "automatic_retry": False,
        "model_calls_during_hidden_evaluation": 0,
    }


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Matbench Glass Hidden Result",
        "",
        "| Arm | Hidden ROC-AUC values | Mean | SD | Mean AP | Above starter |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for arm in ARMS:
        row = report["arm_summary"][arm]
        values = ", ".join(f"{value:.6f}" for value in row["roc_auc_values"])
        lines.append(
            f"| {arm} | {values} | {row['mean_roc_auc']:.6f} | "
            f"{row['stdev_roc_auc']:.6f} | {row['mean_average_precision']:.6f} | "
            f"{row['above_baseline']}/3 |"
        )
    lines.extend(["", "## Paired Differences", ""])
    for control in ("EVIDENCE_ONLY", "UNIFORM_PRIOR", "PERMUTED_PRIOR"):
        row = report["literature_paired_comparisons"][control]
        lines.append(
            f"- Literature - {control}: {row['mean_roc_auc_difference']:+.6f} "
            f"({row['wins']} wins, {row['ties']} ties, {row['losses']} losses)."
        )
    lines.extend(
        [
            "",
            f"Claim update: `{report['claim_update']}`. Positive differences favor Literature.",
            "",
            "Audit: 12 hash-frozen methods, zero hidden model calls, no automatic "
            "retry, 1,136 rows per evaluation, and one evaluator hash.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hidden-root", required=True, type=Path)
    parser.add_argument("--snapshot", required=True, type=Path)
    args = parser.parse_args(argv)
    root = args.hidden_root.expanduser().resolve()
    report = analyze(root=root, snapshot=args.snapshot)
    atomic_write_json(root / "HIDDEN_RESULT.json", report)
    (root / "HIDDEN_RESULT.md").write_text(
        _markdown(report), encoding="utf-8", newline="\n"
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
