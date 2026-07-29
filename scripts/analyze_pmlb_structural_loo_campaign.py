#!/usr/bin/env python3
"""Analyze the PMLB structural LOO campaign at the source-group level."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import statistics
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.freeze_pmlb_structural_loo_campaign import (
    ANALYSIS_PLAN_CONTRACT,
    CAMPAIGN_CONTRACT,
)
from scripts.run_pmlb_structural_loo_campaign import LEDGER_CONTRACT
from scripts.task_prior_contracts import atomic_write_json


ANALYSIS_CONTRACT = "egab.pmlb_structural_loo_analysis.v1"


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def exact_one_sided_sign_flip_p_value(values: list[float]) -> float:
    if not values or any(not math.isfinite(value) for value in values):
        raise ValueError("sign-flip values must be finite and non-empty")
    observed = sum(values)
    extreme = 0
    assignments = 1 << len(values)
    for mask in range(assignments):
        signed = sum(
            value if mask & (1 << index) else -value
            for index, value in enumerate(values)
        )
        if signed >= observed - 1e-12:
            extreme += 1
    return extreme / assignments


def _round_root(run_root: Path, cell_id: str) -> Path:
    digest = hashlib.sha256(cell_id.encode("utf-8")).hexdigest()[:16]
    return run_root / "cells" / f"cell-{digest}" / "rounds" / "round_001"


def _cell_artifacts(run_root: Path, cell_id: str) -> dict[str, str | None]:
    root = _round_root(run_root, cell_id)
    hypothesis_path = root / "scientific_hypothesis.json"
    trace_path = root / "evidence_use_trace.json"
    if not hypothesis_path.is_file():
        return {
            "hypothesis_sha256": None,
            "mechanism_family": "missing",
            "statement": None,
            "prior_decision": "missing",
        }
    hypothesis = _load(hypothesis_path)
    text = " ".join(
        str(hypothesis.get(field) or "") for field in ("statement", "mechanism")
    )
    normalized = re.sub(r"\s+", " ", text).strip().casefold()
    if hypothesis.get("reference_kind") == "retain_incumbent":
        family = "retain_incumbent"
    elif re.search(r"\b(tree|trees|forest|boost|boosted|extra.?trees)\b", normalized):
        family = "joint_tree"
    elif re.search(
        r"\b(pairwise|interaction|interactions|conjunction|xor|polynomial|product terms?)\b",
        normalized,
    ):
        family = "joint_expansion"
    elif re.search(r"\b(additive|linear|logistic|naive bayes)\b", normalized):
        family = "marginal_additive"
    else:
        family = "other"
    trace = _load(trace_path) if trace_path.is_file() else {}
    return {
        "hypothesis_sha256": (
            hashlib.sha256(normalized.encode("utf-8")).hexdigest()
            if normalized
            else None
        ),
        "mechanism_family": family,
        "statement": str(hypothesis.get("statement") or "") or None,
        "prior_decision": str(trace.get("prior_decision") or "missing"),
    }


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
        raise ValueError("invalid PMLB structural LOO campaign")
    if plan.get("contract_version") != ANALYSIS_PLAN_CONTRACT or plan.get(
        "campaign_sha256"
    ) != _sha256(campaign_file):
        raise ValueError("invalid PMLB structural LOO analysis plan")
    if (
        ledger.get("contract_version") != LEDGER_CONTRACT
        or ledger.get("status") != "terminal"
    ):
        raise ValueError("PMLB structural LOO ledger is not terminal")
    if ledger.get("campaign_sha256") != _sha256(campaign_file):
        raise ValueError("PMLB structural LOO ledger campaign hash mismatch")
    frozen = {str(row["cell_id"]): row for row in campaign["cells"]}
    observed = {str(row["cell_id"]): row for row in ledger["cells"]}
    if set(frozen) != set(observed):
        raise ValueError("PMLB structural LOO ledger cell set differs from campaign")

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
            raise ValueError("PMLB structural LOO analysis found a non-finite metric")
        cells.append(
            {
                "cell_id": cell_id,
                "task_id": str(spec["task_id"]),
                "source_group": str(spec["source_group"]),
                "arm": str(spec["arm"]),
                "replicate_id": int(spec["replicate_id"]),
                "valid": valid,
                "itt_fallback": not valid,
                "roc_auc": metric,
                **_cell_artifacts(run_root, cell_id),
            }
        )

    task_ids = sorted({str(row["task_id"]) for row in cells})
    replicate_ids = sorted({int(row["replicate_id"]) for row in cells})
    source_groups = sorted({str(row["source_group"]) for row in cells})
    if len(task_ids) != 13 or replicate_ids != [1, 2] or len(source_groups) != 7:
        raise ValueError("PMLB structural LOO analysis dimensions changed")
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
                    "source_group": literature["source_group"],
                    "replicate_id": replicate_id,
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
            raise ValueError("PMLB structural LOO task lacks two arm replicates")
        literature_mean = statistics.fmean(literature_values)
        uniform_mean = statistics.fmean(uniform_values)
        tasks.append(
            {
                "task_id": task_id,
                "source_group": str(selected[0]["source_group"]),
                "literature_values": literature_values,
                "uniform_values": uniform_values,
                "literature_mean": literature_mean,
                "uniform_mean": uniform_mean,
                "delta": literature_mean - uniform_mean,
                "literature_wins": literature_mean > uniform_mean,
            }
        )

    groups: list[dict[str, Any]] = []
    for source_group in source_groups:
        selected = [row for row in tasks if row["source_group"] == source_group]
        delta = statistics.fmean(float(row["delta"]) for row in selected)
        groups.append(
            {
                "source_group": source_group,
                "task_count": len(selected),
                "task_ids": [row["task_id"] for row in selected],
                "delta": delta,
                "literature_wins": delta > 0,
            }
        )

    group_deltas = [float(row["delta"]) for row in groups]
    primary = statistics.fmean(group_deltas)
    p_value = exact_one_sided_sign_flip_p_value(group_deltas)
    positive_groups = sum(bool(row["literature_wins"]) for row in groups)
    task_level_mean = statistics.fmean(float(row["delta"]) for row in tasks)
    positive_tasks = sum(bool(row["literature_wins"]) for row in tasks)
    positive_replicate_pairs = sum(
        bool(row["literature_wins"]) for row in replicate_pairs
    )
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
    gate = campaign["success_gate"]
    gates = {
        "minimum_mean_roc_auc_delta": primary
        >= float(gate["minimum_mean_roc_auc_delta"]),
        "maximum_one_sided_p_value": p_value
        <= float(gate["maximum_one_sided_p_value"]),
        "minimum_positive_source_group_count": positive_groups
        >= int(gate["minimum_positive_source_group_count"]),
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
        "experimental_unit": "source_group",
        "source_group_weighted_mean_delta": primary,
        "one_sided_exact_sign_flip_p_value": p_value,
        "positive_source_group_count": positive_groups,
        "source_group_count": len(groups),
        "task_level_mean_delta_secondary": task_level_mean,
        "positive_task_count_secondary": positive_tasks,
        "positive_replicate_pair_count_secondary": positive_replicate_pairs,
        "semantic_family_separation_count": semantic_separations,
        "literature_prior_used_count": literature_prior_used,
        "literature_prior_use_rate": literature_prior_used / 26,
        "invalid_count_by_arm": invalid,
        "gates": gates,
        "source_groups": groups,
        "tasks": tasks,
        "replicate_pairs": replicate_pairs,
        "cells": cells,
        "inferential_claim_allowed": all(gates.values()),
    }
    destination = output.expanduser().resolve()
    destination.mkdir(parents=True, exist_ok=True)
    atomic_write_json(destination / "PMLB_STRUCTURAL_LOO_ANALYSIS.json", report)
    lines = [
        "# PMLB Structural LOO Main Result",
        "",
        f"Decision: **{report['decision'].upper()}**",
        "",
        f"- Source-group weighted Literature - Uniform: `{primary:+.6f}` ROC-AUC",
        f"- One-sided exact sign-flip p-value: `{p_value:.6f}`",
        f"- Positive source groups: `{positive_groups}/7`",
        f"- Task-level mean delta (secondary): `{task_level_mean:+.6f}`",
        f"- Positive tasks (secondary): `{positive_tasks}/13`",
        f"- Invalid cells: `{json.dumps(invalid, sort_keys=True)}`",
        "",
        "## Source Groups",
        "",
        "| Source group | Tasks | Delta |",
        "|---|---:|---:|",
    ]
    for row in groups:
        lines.append(
            f"| {row['source_group']} | {row['task_count']} | {row['delta']:+.6f} |"
        )
    (destination / "PMLB_STRUCTURAL_LOO_RESULT.md").write_text(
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
