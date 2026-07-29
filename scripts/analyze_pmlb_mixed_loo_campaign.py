#!/usr/bin/env python3
"""Analyze the mixed-PMLB LOO campaign at source-family level."""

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

from scripts.analyze_pmlb_structural_loo_campaign import (
    _cell_artifacts,
    exact_one_sided_sign_flip_p_value,
)
from scripts.freeze_pmlb_mixed_loo_campaign import (
    ANALYSIS_PLAN_CONTRACT,
    CAMPAIGN_CONTRACT,
)
from scripts.run_pmlb_mixed_loo_campaign import LEDGER_CONTRACT
from scripts.task_prior_contracts import atomic_write_json


ANALYSIS_CONTRACT = "egab.pmlb_mixed_loo_analysis.v1"


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def analyze(
    *,
    campaign_path: Path,
    analysis_plan_path: Path,
    ledger_path: Path,
    output: Path,
) -> dict[str, Any]:
    campaign_file = campaign_path.expanduser().resolve()
    plan_file = analysis_plan_path.expanduser().resolve()
    ledger_file = ledger_path.expanduser().resolve()
    campaign = _load(campaign_file)
    plan = _load(plan_file)
    ledger = _load(ledger_file)
    run_root = ledger_file.parent
    if campaign.get("contract_version") != CAMPAIGN_CONTRACT:
        raise ValueError("invalid mixed PMLB campaign")
    if plan.get("contract_version") != ANALYSIS_PLAN_CONTRACT or plan.get(
        "campaign_sha256"
    ) != _sha256(campaign_file):
        raise ValueError("invalid mixed PMLB analysis plan")
    if ledger.get("contract_version") != LEDGER_CONTRACT or ledger.get(
        "status"
    ) != "terminal":
        raise ValueError("mixed PMLB ledger is not terminal")
    if ledger.get("campaign_sha256") != _sha256(campaign_file):
        raise ValueError("mixed PMLB ledger campaign hash mismatch")
    frozen = {str(row["cell_id"]): row for row in campaign["cells"]}
    observed = {str(row["cell_id"]): row for row in ledger["cells"]}
    if set(frozen) != set(observed):
        raise ValueError("mixed PMLB ledger cell set differs from campaign")

    cells: list[dict[str, Any]] = []
    for cell_id, spec in frozen.items():
        result = observed[cell_id]
        validation = result.get("validation")
        valid = isinstance(validation, dict) and validation.get("status") == "valid"
        metric = (
            float(validation["metric_value"])
            if valid
            else float(spec["baseline_metric"])
        )
        if not math.isfinite(metric):
            raise ValueError("mixed PMLB analysis found a non-finite metric")
        cells.append(
            {
                "cell_id": cell_id,
                "task_id": str(spec["task_id"]),
                "source_family": str(spec["source_family"]),
                "arm": str(spec["arm"]),
                "replicate_id": int(spec["replicate_id"]),
                "target_p001_state_owner_only": str(
                    spec["target_p001_state_owner_only"]
                ),
                "valid": valid,
                "itt_fallback": not valid,
                "roc_auc": metric,
                **_cell_artifacts(run_root, cell_id),
            }
        )
    task_ids = sorted({str(row["task_id"]) for row in cells})
    replicate_ids = sorted({int(row["replicate_id"]) for row in cells})
    source_families = sorted({str(row["source_family"]) for row in cells})
    if len(task_ids) != 22 or replicate_ids != [1, 2] or len(source_families) != 19:
        raise ValueError("mixed PMLB analysis dimensions changed")
    by_key = {
        (str(row["task_id"]), int(row["replicate_id"]), str(row["arm"])): row
        for row in cells
    }
    replicate_pairs: list[dict[str, Any]] = []
    for task_id in task_ids:
        for replicate_id in replicate_ids:
            literature = by_key[(task_id, replicate_id, "LITERATURE_PRIOR")]
            uniform = by_key[(task_id, replicate_id, "UNIFORM_PRIOR")]
            delta = float(literature["roc_auc"]) - float(uniform["roc_auc"])
            replicate_pairs.append(
                {
                    "task_id": task_id,
                    "source_family": literature["source_family"],
                    "replicate_id": replicate_id,
                    "target_p001_state_owner_only": literature[
                        "target_p001_state_owner_only"
                    ],
                    "literature_roc_auc": literature["roc_auc"],
                    "uniform_roc_auc": uniform["roc_auc"],
                    "delta": delta,
                    "literature_wins": delta > 0,
                    "literature_mechanism_family": literature["mechanism_family"],
                    "uniform_mechanism_family": uniform["mechanism_family"],
                    "semantic_family_separated": literature["mechanism_family"]
                    != uniform["mechanism_family"],
                    "hypotheses_distinct": literature["hypothesis_sha256"]
                    != uniform["hypothesis_sha256"],
                    "literature_prior_decision": literature["prior_decision"],
                    "uniform_prior_decision": uniform["prior_decision"],
                    "literature_valid": literature["valid"],
                    "uniform_valid": uniform["valid"],
                }
            )
    tasks: list[dict[str, Any]] = []
    for task_id in task_ids:
        selected = [row for row in cells if row["task_id"] == task_id]
        literature_values = [
            float(row["roc_auc"])
            for row in selected
            if row["arm"] == "LITERATURE_PRIOR"
        ]
        uniform_values = [
            float(row["roc_auc"]) for row in selected if row["arm"] == "UNIFORM_PRIOR"
        ]
        if len(literature_values) != 2 or len(uniform_values) != 2:
            raise ValueError("mixed PMLB task lacks two arm replicates")
        literature_mean = statistics.fmean(literature_values)
        uniform_mean = statistics.fmean(uniform_values)
        tasks.append(
            {
                "task_id": task_id,
                "source_family": str(selected[0]["source_family"]),
                "target_p001_state_owner_only": str(
                    selected[0]["target_p001_state_owner_only"]
                ),
                "literature_values": literature_values,
                "uniform_values": uniform_values,
                "literature_mean": literature_mean,
                "uniform_mean": uniform_mean,
                "delta": literature_mean - uniform_mean,
                "literature_wins": literature_mean > uniform_mean,
            }
        )
    families: list[dict[str, Any]] = []
    for source_family in source_families:
        selected = [row for row in tasks if row["source_family"] == source_family]
        delta = statistics.fmean(float(row["delta"]) for row in selected)
        families.append(
            {
                "source_family": source_family,
                "task_count": len(selected),
                "task_ids": [row["task_id"] for row in selected],
                "delta": delta,
                "literature_wins": delta > 0,
            }
        )
    family_deltas = [float(row["delta"]) for row in families]
    primary = statistics.fmean(family_deltas)
    p_value = exact_one_sided_sign_flip_p_value(family_deltas)
    positive_families = sum(bool(row["literature_wins"]) for row in families)
    task_level_mean = statistics.fmean(float(row["delta"]) for row in tasks)
    positive_tasks = sum(bool(row["literature_wins"]) for row in tasks)
    semantic_separations = sum(
        bool(row["semantic_family_separated"]) for row in replicate_pairs
    )
    literature_prior_used = sum(
        row["arm"] == "LITERATURE_PRIOR" and row["prior_decision"] == "used"
        for row in cells
    )
    invalid = {
        arm: sum(row["arm"] == arm and not row["valid"] for row in cells)
        for arm in campaign["arms"]
    }
    by_state = {}
    for state in ("true", "false"):
        selected = [row for row in tasks if row["target_p001_state_owner_only"] == state]
        by_state[state] = {
            "task_count": len(selected),
            "mean_delta": (
                statistics.fmean(float(row["delta"]) for row in selected)
                if selected
                else None
            ),
            "positive_task_count": sum(bool(row["literature_wins"]) for row in selected),
        }
    gate = campaign["success_gate"]
    gates = {
        "minimum_mean_roc_auc_delta": primary
        >= float(gate["minimum_mean_roc_auc_delta"]),
        "maximum_one_sided_p_value": p_value
        <= float(gate["maximum_one_sided_p_value"]),
        "minimum_positive_source_family_count": positive_families
        >= int(gate["minimum_positive_source_family_count"]),
    }
    report = {
        "contract_version": ANALYSIS_CONTRACT,
        "status": "complete",
        "decision": "pass" if all(gates.values()) else "fail",
        "campaign_sha256": _sha256(campaign_file),
        "analysis_plan_sha256": _sha256(plan_file),
        "ledger_sha256": _sha256(ledger_file),
        "primary_endpoint": campaign["primary_endpoint"],
        "primary_comparison": campaign["primary_comparison"],
        "experimental_unit": "source_family",
        "source_family_weighted_mean_delta": primary,
        "one_sided_exact_sign_flip_p_value": p_value,
        "positive_source_family_count": positive_families,
        "source_family_count": len(families),
        "task_level_mean_delta_secondary": task_level_mean,
        "positive_task_count_secondary": positive_tasks,
        "semantic_family_separation_count": semantic_separations,
        "literature_prior_used_count": literature_prior_used,
        "literature_prior_use_rate": literature_prior_used / 44,
        "effect_by_owner_only_p001_state": by_state,
        "invalid_count_by_arm": invalid,
        "gates": gates,
        "source_families": families,
        "tasks": tasks,
        "replicate_pairs": replicate_pairs,
        "cells": cells,
        "inferential_claim_allowed": all(gates.values()),
    }
    destination = output.expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    atomic_write_json(destination / "PMLB_MIXED_LOO_ANALYSIS.json", report)
    lines = [
        "# PMLB Mixed LOO Replication Result",
        "",
        f"Decision: **{report['decision'].upper()}**",
        "",
        f"- Source-family weighted Literature - Uniform: `{primary:+.6f}` ROC-AUC",
        f"- One-sided exact sign-flip p-value: `{p_value:.6f}`",
        f"- Positive source families: `{positive_families}/19`",
        f"- Task-level mean delta (secondary): `{task_level_mean:+.6f}`",
        f"- Positive tasks (secondary): `{positive_tasks}/22`",
        f"- Invalid cells: `{json.dumps(invalid, sort_keys=True)}`",
        "",
        "## Source Families",
        "",
        "| Source family | Tasks | Delta |",
        "|---|---:|---:|",
    ]
    for row in families:
        lines.append(
            f"| {row['source_family']} | {row['task_count']} | {row['delta']:+.6f} |"
        )
    (destination / "PMLB_MIXED_LOO_RESULT.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--analysis-plan", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = analyze(
        campaign_path=args.campaign,
        analysis_plan_path=args.analysis_plan,
        ledger_path=args.ledger,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
