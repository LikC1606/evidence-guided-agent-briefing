#!/usr/bin/env python3
"""Analyze the frozen PriorBench-v5 pilot without excluding failed cells."""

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

from scripts.freeze_priorbench_v5_campaign import CAMPAIGN_CONTRACT
from scripts.run_priorbench_v5_campaign import LEDGER_CONTRACT
from scripts.task_prior_contracts import atomic_write_json


ANALYSIS_CONTRACT = "egab.priorbench_v5_analysis.v1"


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _normalized_hypothesis_hash(run_root: Path, cell_id: str) -> str | None:
    digest = hashlib.sha256(cell_id.encode("utf-8")).hexdigest()[:16]
    path = run_root / "cells" / f"cell-{digest}" / "rounds" / "round_001" / "scientific_hypothesis.json"
    if not path.is_file():
        return None
    payload = _load(path)
    text = " ".join(
        str(payload.get(field) or "") for field in ("statement", "mechanism")
    )
    normalized = re.sub(r"\s+", " ", text).strip().casefold()
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest() if normalized else None


def analyze(*, campaign_path: Path, ledger_path: Path, output: Path) -> dict[str, Any]:
    campaign = _load(campaign_path.expanduser().resolve())
    ledger_file = ledger_path.expanduser().resolve()
    ledger = _load(ledger_file)
    run_root = ledger_file.parent
    if campaign.get("contract_version") != CAMPAIGN_CONTRACT:
        raise ValueError("invalid PriorBench-v5 campaign")
    if ledger.get("contract_version") != LEDGER_CONTRACT or ledger.get("status") != "terminal":
        raise ValueError("PriorBench-v5 ledger is not terminal")
    frozen = {str(row["cell_id"]): row for row in campaign["cells"]}
    observed = {str(row["cell_id"]): row for row in ledger["cells"]}
    if set(frozen) != set(observed):
        raise ValueError("PriorBench-v5 ledger cell set differs from campaign")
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
        rows.append(
            {
                "cell_id": cell_id,
                "task_id": spec["task_id"],
                "arm": spec["arm"],
                "replicate_id": spec["replicate_id"],
                "valid": valid,
                "itt_fallback": not valid,
                "roc_auc": metric,
                "hypothesis_sha256": _normalized_hypothesis_hash(run_root, cell_id),
            }
        )
    by_key = {
        (str(row["task_id"]), str(row["arm"]), int(row["replicate_id"])): row
        for row in rows
    }
    task_ids = sorted({str(row["task_id"]) for row in rows})
    task_rows: list[dict[str, Any]] = []
    replicate_pairs: list[dict[str, Any]] = []
    for task_id in task_ids:
        means = {
            arm: statistics.mean(
                by_key[(task_id, arm, replicate)]["roc_auc"]
                for replicate in (1, 2)
            )
            for arm in campaign["arms"]
        }
        task_rows.append(
            {
                "task_id": task_id,
                "arm_means": means,
                "literature_minus_uniform": means["LITERATURE_PRIOR"]
                - means["UNIFORM_PRIOR"],
                "literature_minus_evidence": means["LITERATURE_PRIOR"]
                - means["EVIDENCE_ONLY"],
                "literature_minus_native": means["LITERATURE_PRIOR"]
                - means["NATIVE"],
            }
        )
        for replicate in (1, 2):
            literature = by_key[(task_id, "LITERATURE_PRIOR", replicate)]
            uniform = by_key[(task_id, "UNIFORM_PRIOR", replicate)]
            replicate_pairs.append(
                {
                    "task_id": task_id,
                    "replicate_id": replicate,
                    "literature_roc_auc": literature["roc_auc"],
                    "uniform_roc_auc": uniform["roc_auc"],
                    "delta": literature["roc_auc"] - uniform["roc_auc"],
                    "literature_wins": literature["roc_auc"] > uniform["roc_auc"],
                    "hypotheses_distinct": literature["hypothesis_sha256"]
                    != uniform["hypothesis_sha256"],
                }
            )
    primary = statistics.mean(row["literature_minus_uniform"] for row in task_rows)
    positive_tasks = sum(row["literature_minus_uniform"] > 0 for row in task_rows)
    replicate_wins = sum(row["literature_wins"] for row in replicate_pairs)
    invalid = {
        arm: sum(row["arm"] == arm and not row["valid"] for row in rows)
        for arm in campaign["arms"]
    }
    all_identical = not any(row["hypotheses_distinct"] for row in replicate_pairs)
    gates = {
        "literature_minus_uniform_mean_positive": primary > 0,
        "positive_task_count": positive_tasks == 2,
        "minimum_replicate_pair_wins": replicate_wins >= 3,
        "literature_invalid_rate_not_higher": invalid["LITERATURE_PRIOR"]
        <= invalid["UNIFORM_PRIOR"],
        "all_hypotheses_identical": all_identical is False,
    }
    report = {
        "contract_version": ANALYSIS_CONTRACT,
        "status": "complete",
        "decision": "pass" if all(gates.values()) else "fail",
        "primary_endpoint": campaign["primary_endpoint"],
        "primary_comparison": campaign["primary_comparison"],
        "literature_minus_uniform_mean": primary,
        "literature_minus_evidence_mean": statistics.mean(
            row["literature_minus_evidence"] for row in task_rows
        ),
        "literature_minus_native_mean": statistics.mean(
            row["literature_minus_native"] for row in task_rows
        ),
        "positive_task_count": positive_tasks,
        "replicate_pair_win_count": replicate_wins,
        "invalid_count_by_arm": invalid,
        "all_probability_arm_hypotheses_identical": all_identical,
        "gates": gates,
        "tasks": task_rows,
        "replicate_pairs": replicate_pairs,
        "cells": rows,
    }
    output_root = output.expanduser().resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    atomic_write_json(output_root / "PRIORBENCH_V5_ANALYSIS.json", report)
    lines = [
        "# PriorBench V5 Pilot Result",
        "",
        f"Decision: **{report['decision'].upper()}**",
        "",
        f"- Literature - Uniform: `{primary:+.6f}` ROC-AUC",
        f"- Literature - Evidence-Only: `{report['literature_minus_evidence_mean']:+.6f}`",
        f"- Literature - Native: `{report['literature_minus_native_mean']:+.6f}`",
        f"- Positive tasks: `{positive_tasks}/2`",
        f"- Replicate wins: `{replicate_wins}/4`",
        f"- Invalid cells by arm: `{json.dumps(invalid, sort_keys=True)}`",
        "",
        "## Tasks",
        "",
        "| Task | Literature | Uniform | Evidence | Native | Lit - Uniform |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for row in task_rows:
        means = row["arm_means"]
        lines.append(
            f"| {row['task_id']} | {means['LITERATURE_PRIOR']:.6f} | "
            f"{means['UNIFORM_PRIOR']:.6f} | {means['EVIDENCE_ONLY']:.6f} | "
            f"{means['NATIVE']:.6f} | {row['literature_minus_uniform']:+.6f} |"
        )
    (output_root / "PRIORBENCH_V5_RESULT.md").write_text(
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
        campaign_path=args.campaign, ledger_path=args.ledger, output=args.output
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
