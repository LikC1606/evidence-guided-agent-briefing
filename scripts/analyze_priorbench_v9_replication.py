#!/usr/bin/env python3
"""Analyze the frozen PriorBench-v9 replicated agent pilot by intention to treat."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import statistics
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.freeze_priorbench_v9_replication import CAMPAIGN_CONTRACT
from scripts.run_priorbench_v9_replication import LEDGER_CONTRACT
from scripts.task_prior_contracts import atomic_write_json


ANALYSIS_CONTRACT = "egab.priorbench_v9_analysis.v1"


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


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
    payload = _load(hypothesis_path)
    text = " ".join(
        str(payload.get(field) or "") for field in ("statement", "mechanism")
    )
    normalized = re.sub(r"\s+", " ", text).strip().casefold()
    if payload.get("reference_kind") == "retain_incumbent":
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
        "statement": str(payload.get("statement") or "") or None,
        "prior_decision": str(trace.get("prior_decision") or "missing"),
    }


def analyze(*, campaign_path: Path, ledger_path: Path, output: Path) -> dict[str, Any]:
    campaign = _load(campaign_path.expanduser().resolve())
    ledger_file = ledger_path.expanduser().resolve()
    ledger = _load(ledger_file)
    run_root = ledger_file.parent
    if campaign.get("contract_version") != CAMPAIGN_CONTRACT:
        raise ValueError("invalid PriorBench-v9 campaign")
    if ledger.get("contract_version") != LEDGER_CONTRACT or ledger.get(
        "status"
    ) != "terminal":
        raise ValueError("PriorBench-v9 ledger is not terminal")
    frozen = {str(row["cell_id"]): row for row in campaign["cells"]}
    observed = {str(row["cell_id"]): row for row in ledger["cells"]}
    if set(frozen) != set(observed):
        raise ValueError("PriorBench-v9 ledger cell set differs from campaign")

    rows: list[dict[str, Any]] = []
    for cell_id, spec in frozen.items():
        result = observed[cell_id]
        validation = result.get("validation")
        valid = isinstance(validation, dict) and validation.get("status") == "valid"
        metric = (
            float(validation["metric_value"])
            if valid
            else float(spec["baseline_metric"])
        )
        artifacts = _cell_artifacts(run_root, cell_id)
        rows.append(
            {
                "cell_id": cell_id,
                "task_id": str(spec["task_id"]),
                "arm": str(spec["arm"]),
                "replicate_id": int(spec["replicate_id"]),
                "valid": valid,
                "itt_fallback": not valid,
                "roc_auc": metric,
                **artifacts,
            }
        )

    by_key = {
        (str(row["task_id"]), int(row["replicate_id"]), str(row["arm"])): row
        for row in rows
    }
    task_ids = sorted({str(row["task_id"]) for row in rows})
    replicate_ids = sorted({int(row["replicate_id"]) for row in rows})
    if len(task_ids) != 4 or replicate_ids != [1, 2]:
        raise ValueError("PriorBench-v9 requires four tasks and two replicates")

    replicate_pairs: list[dict[str, Any]] = []
    for task_id in task_ids:
        for replicate_id in replicate_ids:
            literature = by_key[(task_id, replicate_id, "LITERATURE_PRIOR")]
            uniform = by_key[(task_id, replicate_id, "UNIFORM_PRIOR")]
            delta = float(literature["roc_auc"]) - float(uniform["roc_auc"])
            replicate_pairs.append(
                {
                    "task_id": task_id,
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
        task_rows = [row for row in rows if row["task_id"] == task_id]
        literature_values = [
            float(row["roc_auc"])
            for row in task_rows
            if row["arm"] == "LITERATURE_PRIOR"
        ]
        uniform_values = [
            float(row["roc_auc"])
            for row in task_rows
            if row["arm"] == "UNIFORM_PRIOR"
        ]
        literature_mean = statistics.fmean(literature_values)
        uniform_mean = statistics.fmean(uniform_values)
        tasks.append(
            {
                "task_id": task_id,
                "literature_values": literature_values,
                "uniform_values": uniform_values,
                "literature_mean": literature_mean,
                "uniform_mean": uniform_mean,
                "delta": literature_mean - uniform_mean,
                "literature_wins": literature_mean > uniform_mean,
            }
        )

    primary = statistics.fmean(float(row["delta"]) for row in tasks)
    positive_tasks = sum(bool(row["literature_wins"]) for row in tasks)
    positive_replicate_pairs = sum(
        bool(row["literature_wins"]) for row in replicate_pairs
    )
    family_separations = sum(
        bool(row["semantic_family_separated"]) for row in replicate_pairs
    )
    literature_prior_used = sum(
        row["arm"] == "LITERATURE_PRIOR" and row["prior_decision"] == "used"
        for row in rows
    )
    invalid = {
        arm: sum(row["arm"] == arm and not row["valid"] for row in rows)
        for arm in campaign["arms"]
    }
    gate = campaign["pilot_gate"]
    gates = {
        "literature_minus_uniform_task_mean_positive": primary > 0,
        "minimum_positive_task_count": positive_tasks
        >= int(gate["minimum_positive_task_count"]),
        "minimum_positive_replicate_pair_count": positive_replicate_pairs
        >= int(gate["minimum_positive_replicate_pair_count"]),
        "literature_invalid_rate_not_higher": invalid["LITERATURE_PRIOR"]
        <= invalid["UNIFORM_PRIOR"],
        "minimum_semantic_family_separations": family_separations
        >= int(gate["minimum_semantic_family_separations"]),
        "minimum_literature_prior_used_count": literature_prior_used
        >= int(gate["minimum_literature_prior_used_count"]),
    }
    report = {
        "contract_version": ANALYSIS_CONTRACT,
        "status": "complete",
        "decision": "pass" if all(gates.values()) else "fail",
        "primary_endpoint": campaign["primary_endpoint"],
        "primary_comparison": campaign["primary_comparison"],
        "literature_minus_uniform_task_mean": primary,
        "positive_task_count": positive_tasks,
        "positive_replicate_pair_count": positive_replicate_pairs,
        "semantic_family_separation_count": family_separations,
        "literature_prior_used_count": literature_prior_used,
        "invalid_count_by_arm": invalid,
        "gates": gates,
        "tasks": tasks,
        "replicate_pairs": replicate_pairs,
        "cells": rows,
        "inferential_claim_allowed": False,
    }
    output_root = output.expanduser().resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    atomic_write_json(output_root / "PRIORBENCH_V9_ANALYSIS.json", report)
    lines = [
        "# PriorBench V9 Replicated Agent Pilot Result",
        "",
        f"Decision: **{report['decision'].upper()}**",
        "",
        f"- Literature - Uniform: `{primary:+.6f}` ROC-AUC",
        f"- Positive tasks: `{positive_tasks}/4`",
        f"- Positive replicate pairs: `{positive_replicate_pairs}/8`",
        f"- Semantic family separations: `{family_separations}/8`",
        f"- Literature prior used: `{literature_prior_used}/8`",
        f"- Invalid cells: `{json.dumps(invalid, sort_keys=True)}`",
        "",
        "## Tasks",
        "",
        "| Task | Literature mean | Uniform mean | Delta |",
        "|---|---:|---:|---:|",
    ]
    for row in tasks:
        lines.append(
            f"| {row['task_id']} | {row['literature_mean']:.6f} | "
            f"{row['uniform_mean']:.6f} | {row['delta']:+.6f} |"
        )
    (output_root / "PRIORBENCH_V9_RESULT.md").write_text(
        "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
    )
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = analyze(
        campaign_path=args.campaign,
        ledger_path=args.ledger,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
