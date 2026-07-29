#!/usr/bin/env python3
"""Audit Matbench steels hidden results and compare official folds."""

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


def analyze(
    *,
    root: Path,
    snapshot: Path,
    fold0_result: Path | None,
    expected_hidden_rows: int = 62,
) -> dict[str, Any]:
    if isinstance(expected_hidden_rows, bool) or expected_hidden_rows < 1:
        raise ValueError("expected_hidden_rows must be positive")
    hidden = root.expanduser().resolve()
    plan = _load(hidden / "HIDDEN_CONFIRMATORY_PLAN.json")
    audit = _load(hidden / "HIDDEN_EXECUTION_AUDIT.json")
    build = _load(snapshot.expanduser().resolve() / "build_manifest.json")
    evaluator_hash = str(plan.get("evaluator_sha256") or "")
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
        metrics_path = hidden / "results" / arm / f"replicate-{replicate}" / "metrics.json"
        metrics = _load(metrics_path)
        checks = {
            "arm": arm in ARMS,
            "status": metrics.get("status") == "ok" and metrics.get("submission_valid") is True,
            "split": metrics.get("split") == "hidden"
            and metrics.get("row_count") == expected_hidden_rows,
            "evaluator": metrics.get("evaluator_sha256") == evaluator_hash,
            "mae": isinstance(metrics.get("mae"), (int, float))
            and math.isfinite(float(metrics["mae"])),
            "rmse": isinstance(metrics.get("rmse"), (int, float))
            and math.isfinite(float(metrics["rmse"])),
        }
        violations.extend(
            f"{arm}:replicate-{replicate}:{name}"
            for name, passed in checks.items()
            if not passed
        )
        rows.append(
            {
                "arm": arm,
                "replicate_id": replicate,
                "mae": float(metrics["mae"]),
                "rmse": float(metrics["rmse"]),
                "method_sha256": frozen.get("method_sha256"),
                "candidate_promoted": frozen.get("candidate_promoted"),
            }
        )
    keys = {(row["arm"], row["replicate_id"]) for row in rows}
    expected = {(arm, replicate) for arm in ARMS for replicate in ("1", "2", "3")}
    if keys != expected:
        violations.append("hidden_rows_do_not_match_four_by_three_design")
    if violations:
        raise ValueError("hidden result audit failed: " + ", ".join(violations))

    baseline = float(build["baseline_metric"]["hidden"])
    by_key = {(row["arm"], row["replicate_id"]): row for row in rows}
    summary: dict[str, dict[str, Any]] = {}
    for arm in ARMS:
        values = [by_key[(arm, replicate)]["mae"] for replicate in ("1", "2", "3")]
        summary[arm] = {
            "values": values,
            "mean": statistics.mean(values),
            "stdev": statistics.stdev(values),
            "below_baseline": sum(value < baseline for value in values),
        }
    comparisons: dict[str, dict[str, Any]] = {}
    for control in ("EVIDENCE_ONLY", "UNIFORM_PRIOR", "PERMUTED_PRIOR"):
        differences = [
            by_key[("LITERATURE_PRIOR", replicate)]["mae"]
            - by_key[(control, replicate)]["mae"]
            for replicate in ("1", "2", "3")
        ]
        comparisons[control] = {
            "differences": differences,
            "mean_mae_difference": statistics.mean(differences),
            "wins": sum(value < 0.0 for value in differences),
            "ties": sum(value == 0.0 for value in differences),
            "losses": sum(value > 0.0 for value in differences),
        }

    fold_comparison = None
    if fold0_result is not None:
        previous = _load(fold0_result.expanduser().resolve())
        fold0_delta = float(
            previous["literature_paired_comparisons"]["UNIFORM_PRIOR"]
            ["mean_mae_difference"]
        )
        fold2_delta = float(comparisons["UNIFORM_PRIOR"]["mean_mae_difference"])
        fold_comparison = {
            "fold0_literature_minus_uniform": fold0_delta,
            "fold2_literature_minus_uniform": fold2_delta,
            "equal_fold_average_difference": statistics.mean([fold0_delta, fold2_delta]),
            "direction_consistent": (fold0_delta < 0.0) == (fold2_delta < 0.0),
        }
    literature_beats_uniform = summary["LITERATURE_PRIOR"]["mean"] < summary["UNIFORM_PRIOR"]["mean"]
    return {
        "contract_version": "egab.matbench_steels_hidden_result.v2",
        "status": "complete",
        "task_id": plan.get("task_id"),
        "hidden_fold": build.get("hidden_fold"),
        "public_fold": build.get("public_fold"),
        "metric_key": "mae",
        "metric_direction": "decrease",
        "baseline_hidden_mae": baseline,
        "hidden_row_count": expected_hidden_rows,
        "rows": rows,
        "arm_summary": summary,
        "literature_paired_comparisons": comparisons,
        "fold_comparison": fold_comparison,
        "claim_update": (
            "fold2_supports_literature_over_uniform"
            if literature_beats_uniform
            else "fold2_does_not_replicate_literature_over_uniform"
        ),
        "statistical_significance_claim": False,
        "automatic_retry": False,
        "model_calls_during_hidden_evaluation": 0,
    }


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Matbench Steels Fold-2 Hidden Robustness Result",
        "",
        "| Arm | Hidden MAE values | Mean | SD | Better than starter |",
        "|---|---|---:|---:|---:|",
    ]
    for arm in ARMS:
        row = report["arm_summary"][arm]
        values = ", ".join(f"{value:.2f}" for value in row["values"])
        lines.append(
            f"| {arm} | {values} | {row['mean']:.2f} | {row['stdev']:.2f} | "
            f"{row['below_baseline']}/3 |"
        )
    uniform = report["literature_paired_comparisons"]["UNIFORM_PRIOR"]
    evidence = report["literature_paired_comparisons"]["EVIDENCE_ONLY"]
    permuted = report["literature_paired_comparisons"]["PERMUTED_PRIOR"]
    lines.extend(
        [
            "",
            "## Conclusion",
            "",
            f"Literature - Uniform = {uniform['mean_mae_difference']:+.2f} MPa; "
            f"Literature - Evidence = {evidence['mean_mae_difference']:+.2f} MPa; "
            f"Literature - Permuted = {permuted['mean_mae_difference']:+.2f} MPa. "
            "Negative favors Literature.",
            "",
            "The pre-specified narrow robustness claim is not replicated because Literature "
            "does not beat Uniform on mean hidden fold-2 MAE. Literature does beat Evidence "
            "and Permuted, while Uniform has one stronger ExtraTrees route hit.",
        ]
    )
    fold = report.get("fold_comparison")
    if isinstance(fold, dict):
        lines.extend(
            [
                "",
                "## Cross-Fold Readout",
                "",
                f"Fold 0 Literature - Uniform: {fold['fold0_literature_minus_uniform']:+.2f} MPa. "
                f"Fold 2: {fold['fold2_literature_minus_uniform']:+.2f} MPa. "
                f"Equal-fold average: {fold['equal_fold_average_difference']:+.2f} MPa.",
                "",
                "The average remains favorable to Literature, but the direction is inconsistent "
                "across folds and n=3 cannot support significance or a general superiority claim.",
            ]
        )
    lines.extend(
        [
            "",
            "Audit: 12 hash-frozen methods, zero hidden model calls, no automatic retry, "
            "62 rows per evaluation, identical evaluator hash.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hidden-root", required=True, type=Path)
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--fold0-result", type=Path)
    args = parser.parse_args(argv)
    report = analyze(
        root=args.hidden_root,
        snapshot=args.snapshot,
        fold0_result=args.fold0_result,
    )
    root = args.hidden_root.expanduser().resolve()
    atomic_write_json(root / "HIDDEN_RESULT.json", report)
    (root / "HIDDEN_RESULT.md").write_text(
        _markdown(report), encoding="utf-8", newline="\n"
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
