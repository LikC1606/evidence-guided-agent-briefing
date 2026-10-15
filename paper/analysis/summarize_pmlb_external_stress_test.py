#!/usr/bin/env python3
"""Summarize the saved PMLBmini external endpoint stress test.

This script is descriptive and zero-call: it reads the matched endpoint rows
from ``audit_pmlb_matched_blocks.py`` and keeps campaigns separate.  It does
not pool campaigns, refit models, open sealed endpoints, or impute missing
values.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any


ARMS = ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"]
PAIRS = [
    ("VERIFIED_POLICY_BRIEF", "NO_BRIEF"),
    ("VERIFIED_POLICY_BRIEF", "FREE_TEXT_BRIEF"),
]


def load_rows(path: Path) -> list[dict[str, Any]]:
    with path.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    required = {"campaign_id", "block", "dataset_id", "arm", "outer_test_roc_auc"}
    missing = required - set(rows[0]) if rows else required
    if missing:
        raise ValueError(f"missing CSV columns: {sorted(missing)}")
    for row in rows:
        if row["arm"] not in ARMS:
            raise ValueError(f"unexpected arm: {row['arm']}")
        row["outer_test_roc_auc"] = float(row["outer_test_roc_auc"])
    return rows


def stats(values: list[float]) -> dict[str, Any]:
    return {"n": len(values), "mean": sum(values) / len(values)}


def contrast(a: list[float], b: list[float]) -> dict[str, Any]:
    differences = [x - y for x, y in zip(a, b)]
    if not differences:
        raise ValueError("empty paired contrast")
    return {
        "n": len(differences),
        "mean_difference": sum(differences) / len(differences),
        "wins": sum(delta > 1e-12 for delta in differences),
        "ties": sum(abs(delta) <= 1e-12 for delta in differences),
        "losses": sum(delta < -1e-12 for delta in differences),
    }


def summarize(rows: list[dict[str, Any]]) -> dict[str, Any]:
    grouped: dict[tuple[str, str, str], dict[str, float]] = defaultdict(dict)
    for row in rows:
        key = (row["campaign_id"], row["dataset_id"], row["block"])
        arm = row["arm"]
        if arm in grouped[key]:
            raise ValueError(f"duplicate campaign/dataset/block/arm: {key} {arm}")
        grouped[key][arm] = row["outer_test_roc_auc"]
    for key, arms in grouped.items():
        if set(arms) != set(ARMS):
            raise ValueError(f"incomplete block {key}: {sorted(arms)}")

    campaigns: dict[str, Any] = {}
    for campaign in sorted({key[0] for key in grouped}):
        datasets: dict[str, Any] = {}
        for dataset in sorted({key[1] for key in grouped if key[0] == campaign}):
            keys = sorted(key for key in grouped if key[:2] == (campaign, dataset))
            values = {arm: [grouped[key][arm] for key in keys] for arm in ARMS}
            datasets[dataset] = {
                "blocks": len(keys),
                "endpoint_mean": {arm: stats(values[arm]) for arm in ARMS},
                "paired_contrasts": {
                    f"{left}_minus_{right}": contrast(values[left], values[right])
                    for left, right in PAIRS
                },
            }
        keys = sorted(key for key in grouped if key[0] == campaign)
        values = {arm: [grouped[key][arm] for key in keys] for arm in ARMS}
        datasets["ALL"] = {
            "blocks": len(keys),
            "endpoint_mean": {arm: stats(values[arm]) for arm in ARMS},
            "paired_contrasts": {
                f"{left}_minus_{right}": contrast(values[left], values[right])
                for left, right in PAIRS
            },
        }
        campaigns[campaign] = datasets
    return {"rows": len(rows), "campaigns": campaigns}


def fmt(value: float) -> str:
    return f"{value:+.6f}" if value < 0 else f"{value:.6f}"


def render_markdown(summary: dict[str, Any]) -> str:
    lines = [
        "# PMLBmini external endpoint stress-test summary",
        "",
        "This report is generated from `matched_arms.csv` by a zero-call script.",
        "Campaigns remain separate; endpoint values are not pooled as independent",
        "datasets. Means use every numeric sealed endpoint in the audit CSV, while",
        "protocol qualification is reported by `matched_block_audit.md`.",
        "",
        "| campaign | dataset | blocks | NO_BRIEF | FREE_TEXT_BRIEF | VERIFIED_POLICY_BRIEF | Verified−NO (W/T/L) | Verified−FREE (W/T/L) |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for campaign, datasets in summary["campaigns"].items():
        for dataset, result in datasets.items():
            means = result["endpoint_mean"]
            c_no = result["paired_contrasts"]["VERIFIED_POLICY_BRIEF_minus_NO_BRIEF"]
            c_free = result["paired_contrasts"]["VERIFIED_POLICY_BRIEF_minus_FREE_TEXT_BRIEF"]
            lines.append(
                f"| {campaign} | {dataset} | {result['blocks']} | "
                f"{means['NO_BRIEF']['mean']:.6f} | "
                f"{means['FREE_TEXT_BRIEF']['mean']:.6f} | "
                f"{means['VERIFIED_POLICY_BRIEF']['mean']:.6f} | "
                f"{fmt(c_no['mean_difference'])} ({c_no['wins']}/{c_no['ties']}/{c_no['losses']}) | "
                f"{fmt(c_free['mean_difference'])} ({c_free['wins']}/{c_free['ties']}/{c_free['losses']}) |"
            )
    lines += [
        "",
        "W/T/L counts compare the two arms within the same saved block using",
        "outer-test ROC-AUC; exact ties are counted at the stored numeric value.",
        "They are descriptive paired counts, not significance tests.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--audit-dir",
        type=Path,
        default=Path("paper/analysis/results/top_tier_existing_pmlb_audit"),
    )
    args = parser.parse_args()
    rows = load_rows(args.audit_dir / "matched_arms.csv")
    summary = summarize(rows)
    (args.audit_dir / "external_stress_summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8"
    )
    (args.audit_dir / "external_stress_summary.md").write_text(
        render_markdown(summary), encoding="utf-8"
    )
    print(json.dumps({"rows": len(rows), "campaigns": sorted(summary["campaigns"])}))


if __name__ == "__main__":
    main()
