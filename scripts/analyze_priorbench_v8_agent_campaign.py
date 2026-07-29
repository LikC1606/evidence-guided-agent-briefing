#!/usr/bin/env python3
"""Analyze the frozen PriorBench-v8 base-prior agent pilot by intention to treat."""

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

from scripts.freeze_priorbench_v8_agent_campaign import CAMPAIGN_CONTRACT
from scripts.run_priorbench_v8_agent_campaign import LEDGER_CONTRACT
from scripts.task_prior_contracts import atomic_write_json


ANALYSIS_CONTRACT = "egab.priorbench_v8_analysis.v1"


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _hypothesis(run_root: Path, cell_id: str) -> dict[str, str | None]:
    digest = hashlib.sha256(cell_id.encode("utf-8")).hexdigest()[:16]
    path = (
        run_root
        / "cells"
        / f"cell-{digest}"
        / "rounds"
        / "round_001"
        / "scientific_hypothesis.json"
    )
    if not path.is_file():
        return {"sha256": None, "family": "missing", "statement": None}
    payload = _load(path)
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
    return {
        "sha256": (
            hashlib.sha256(normalized.encode("utf-8")).hexdigest()
            if normalized
            else None
        ),
        "family": family,
        "statement": str(payload.get("statement") or "") or None,
    }


def analyze(*, campaign_path: Path, ledger_path: Path, output: Path) -> dict[str, Any]:
    campaign = _load(campaign_path.expanduser().resolve())
    ledger_file = ledger_path.expanduser().resolve()
    ledger = _load(ledger_file)
    run_root = ledger_file.parent
    if campaign.get("contract_version") != CAMPAIGN_CONTRACT:
        raise ValueError("invalid PriorBench-v8 campaign")
    if ledger.get("contract_version") != LEDGER_CONTRACT or ledger.get(
        "status"
    ) != "terminal":
        raise ValueError("PriorBench-v8 ledger is not terminal")
    frozen = {str(row["cell_id"]): row for row in campaign["cells"]}
    observed = {str(row["cell_id"]): row for row in ledger["cells"]}
    if set(frozen) != set(observed):
        raise ValueError("PriorBench-v8 ledger cell set differs from campaign")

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
        hypothesis = _hypothesis(run_root, cell_id)
        rows.append(
            {
                "cell_id": cell_id,
                "task_id": spec["task_id"],
                "arm": spec["arm"],
                "replicate_id": spec["replicate_id"],
                "valid": valid,
                "itt_fallback": not valid,
                "roc_auc": metric,
                "hypothesis_sha256": hypothesis["sha256"],
                "mechanism_family": hypothesis["family"],
                "statement": hypothesis["statement"],
            }
        )

    by_key = {(str(row["task_id"]), str(row["arm"])): row for row in rows}
    task_ids = sorted({str(row["task_id"]) for row in rows})
    pairs: list[dict[str, Any]] = []
    for task_id in task_ids:
        literature = by_key[(task_id, "LITERATURE_PRIOR")]
        uniform = by_key[(task_id, "UNIFORM_PRIOR")]
        delta = float(literature["roc_auc"]) - float(uniform["roc_auc"])
        pairs.append(
            {
                "task_id": task_id,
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
                "literature_valid": literature["valid"],
                "uniform_valid": uniform["valid"],
            }
        )

    primary = statistics.mean(float(row["delta"]) for row in pairs)
    positive_tasks = sum(float(row["delta"]) > 0 for row in pairs)
    pair_wins = sum(bool(row["literature_wins"]) for row in pairs)
    family_separations = sum(bool(row["semantic_family_separated"]) for row in pairs)
    invalid = {
        arm: sum(row["arm"] == arm and not row["valid"] for row in rows)
        for arm in campaign["arms"]
    }
    gate = campaign["pilot_gate"]
    gates = {
        "literature_minus_uniform_mean_positive": primary > 0,
        "minimum_positive_task_count": positive_tasks
        >= int(gate["minimum_positive_task_count"]),
        "minimum_pair_wins": pair_wins >= int(gate["minimum_pair_wins"]),
        "literature_invalid_rate_not_higher": invalid["LITERATURE_PRIOR"]
        <= invalid["UNIFORM_PRIOR"],
        "minimum_semantic_family_separations": family_separations
        >= int(gate["minimum_semantic_family_separations"]),
    }
    report = {
        "contract_version": ANALYSIS_CONTRACT,
        "status": "complete",
        "decision": "pass" if all(gates.values()) else "fail",
        "primary_endpoint": campaign["primary_endpoint"],
        "primary_comparison": campaign["primary_comparison"],
        "literature_minus_uniform_mean": primary,
        "positive_task_count": positive_tasks,
        "pair_win_count": pair_wins,
        "semantic_family_separation_count": family_separations,
        "invalid_count_by_arm": invalid,
        "gates": gates,
        "task_pairs": pairs,
        "cells": rows,
    }
    output_root = output.expanduser().resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    atomic_write_json(output_root / "PRIORBENCH_V8_ANALYSIS.json", report)
    task_count = len(pairs)
    lines = [
        "# PriorBench V8 Base-Prior Agent Pilot Result",
        "",
        f"Decision: **{report['decision'].upper()}**",
        "",
        f"- Literature - Uniform: `{primary:+.6f}` ROC-AUC",
        f"- Positive tasks: `{positive_tasks}/{task_count}`",
        f"- Pair wins: `{pair_wins}/{task_count}`",
        f"- Semantic family separations: `{family_separations}/{task_count}`",
        f"- Invalid cells: `{json.dumps(invalid, sort_keys=True)}`",
        "",
        "## Tasks",
        "",
        "| Task | Literature | Uniform | Delta | Lit family | Uniform family |",
        "|---|---:|---:|---:|---|---|",
    ]
    for row in pairs:
        lines.append(
            f"| {row['task_id']} | {row['literature_roc_auc']:.6f} | "
            f"{row['uniform_roc_auc']:.6f} | {row['delta']:+.6f} | "
            f"{row['literature_mechanism_family']} | "
            f"{row['uniform_mechanism_family']} |"
        )
    (output_root / "PRIORBENCH_V8_RESULT.md").write_text(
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
