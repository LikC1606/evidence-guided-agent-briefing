#!/usr/bin/env python3
"""Audit and summarize the Matbench expt_gap fixed-prior public gate."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.analyze_matbench_steels_fixed_prior_public import ARMS, analyze
from scripts.task_prior_contracts import atomic_write_json


TASK_ID = "matbench-expt-gap-regression-v0"


def analyze_expt_gap(root: Path) -> dict[str, Any]:
    report = analyze(root)
    if report.get("task_id") != TASK_ID:
        raise ValueError(f"expected frozen task {TASK_ID}")
    if report.get("public_row_count") != 921:
        raise ValueError("expt_gap public endpoint must contain 921 rows")
    report["contract_version"] = "egab.matbench_expt_gap_public_gate_analysis.v1"
    report["claim_boundary"] = (
        "Public fold 1 is a per-cell selection endpoint. The 12 selected methods may now "
        "be hash-frozen for zero-model-call evaluation on hidden fold 0; public MAE does "
        "not establish EGAB efficacy."
    )
    return report


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Matbench expt_gap Public Gate",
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
            f"| {arm} | {row['mean_candidate_mae']:.6f} | "
            f"{row['mean_final_mae']:.6f} | {row['promotion_count']}/3 |"
        )
    lines.extend(
        [
            "",
            "All 12 cells completed once with matching evaluator, runner, prompt, model, "
            "arm identity, selected-method hash, and tool-audit contracts. Agent-side "
            "public evaluation calls were zero.",
            "",
            "Public MAE is a selection endpoint only. The selected methods may now be "
            "hash-frozen for one zero-model-call hidden fold-0 evaluation.",
            "",
        ]
    )
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", required=True, type=Path)
    args = parser.parse_args(argv)
    root = args.experiment_root.expanduser().resolve()
    report = analyze_expt_gap(root)
    atomic_write_json(root / "PUBLIC_GATE_ANALYSIS.json", report)
    (root / "PUBLIC_GATE_ANALYSIS.md").write_text(
        _markdown(report), encoding="utf-8", newline="\n"
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
