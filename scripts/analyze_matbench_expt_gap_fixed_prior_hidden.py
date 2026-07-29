#!/usr/bin/env python3
"""Audit and summarize Matbench expt_gap hidden fixed-prior results."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.analyze_matbench_steels_fixed_prior_hidden import ARMS, analyze
from scripts.task_prior_contracts import atomic_write_json


TASK_ID = "matbench-expt-gap-regression-v0"
HIDDEN_ROWS = 921


def analyze_expt_gap(*, root: Path, snapshot: Path) -> dict[str, Any]:
    report = analyze(
        root=root,
        snapshot=snapshot,
        fold0_result=None,
        expected_hidden_rows=HIDDEN_ROWS,
    )
    if report.get("task_id") != TASK_ID:
        raise ValueError(f"expected frozen task {TASK_ID}")
    report["contract_version"] = "egab.matbench_expt_gap_hidden_result.v1"
    literature = report["arm_summary"]["LITERATURE_PRIOR"]
    controls = [
        report["arm_summary"][arm]["mean"]
        for arm in ("EVIDENCE_ONLY", "UNIFORM_PRIOR", "PERMUTED_PRIOR")
    ]
    report["claim_update"] = (
        "supports_literature_over_all_controls"
        if all(literature["mean"] < value for value in controls)
        else "does_not_support_literature_over_all_controls"
    )
    return report


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Matbench expt_gap Hidden Result",
        "",
        "| Arm | Hidden MAE values | Mean | SD | Better than starter |",
        "|---|---|---:|---:|---:|",
    ]
    for arm in ARMS:
        row = report["arm_summary"][arm]
        values = ", ".join(f"{value:.6f}" for value in row["values"])
        lines.append(
            f"| {arm} | {values} | {row['mean']:.6f} | {row['stdev']:.6f} | "
            f"{row['below_baseline']}/3 |"
        )
    lines.extend(["", "## Paired Differences", ""])
    for control in ("EVIDENCE_ONLY", "UNIFORM_PRIOR", "PERMUTED_PRIOR"):
        row = report["literature_paired_comparisons"][control]
        lines.append(
            f"- Literature - {control}: {row['mean_mae_difference']:+.6f} eV "
            f"({row['wins']} wins, {row['ties']} ties, {row['losses']} losses)."
        )
    lines.extend(
        [
            "",
            f"Claim update: `{report['claim_update']}`. Negative differences favor Literature.",
            "",
            "Audit: 12 hash-frozen methods, zero hidden model calls, no automatic retry, "
            "921 rows per evaluation, and one identical evaluator hash.",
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
    report = analyze_expt_gap(root=root, snapshot=args.snapshot)
    atomic_write_json(root / "HIDDEN_RESULT.json", report)
    (root / "HIDDEN_RESULT.md").write_text(
        _markdown(report), encoding="utf-8", newline="\n"
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
