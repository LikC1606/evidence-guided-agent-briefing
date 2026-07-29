#!/usr/bin/env python3
"""Audit whether the frozen P001 prior predicted fresh target structure."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import time
from pathlib import Path
from typing import Any

import pandas as pd

if __package__ in {None, ""}:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.pmlb_mixed_structural import diagnose_mixed_structure
from scripts.task_prior_contracts import atomic_write_json


CONTRACT_VERSION = "egab.pmlb_mixed_prospective_prior_alignment.v1"
SELECTION_CONTRACT = "egab.pmlb_mixed_prospective_selection.v1"


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _source_commit(source: Path) -> str:
    completed = subprocess.run(
        ["git", "-C", str(source), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def _mean(values: list[float]) -> float:
    if not values:
        raise ValueError("cannot average an empty sequence")
    return sum(values) / len(values)


def _source_family(row: dict[str, Any]) -> str:
    value = row.get("canonical_source_family", row.get("source_family"))
    if not isinstance(value, str) or not value:
        raise ValueError("selection row lacks a source family")
    return value


def _macro_by_family(rows: list[dict[str, Any]], key: str) -> float:
    families = sorted({str(row["source_family"]) for row in rows})
    return _mean(
        [
            _mean(
                [
                    float(row[key])
                    for row in rows
                    if row["source_family"] == family
                ]
            )
            for family in families
        ]
    )


def analyze(
    *,
    source_root: Path,
    selection_path: Path,
    campaign_path: Path,
    result_path: Path,
) -> dict[str, Any]:
    source = source_root.expanduser().resolve()
    selection_file = selection_path.expanduser().resolve()
    campaign_file = campaign_path.expanduser().resolve()
    result_file = result_path.expanduser().resolve()
    selection = _load(selection_file)
    campaign = _load(campaign_file)
    result = _load(result_file)

    if selection.get("contract_version") != SELECTION_CONTRACT or selection.get(
        "status"
    ) != "frozen_before_target_tables_diagnostics_or_agent_calls":
        raise ValueError("prospective selection is not frozen")
    if _source_commit(source) != selection.get("source_commit"):
        raise ValueError("PMLB source commit differs from the frozen selection")
    if result.get("status") != "complete" or result.get("cell_count") != 40:
        raise ValueError("a complete 40-cell result is required")
    if result.get("valid_cell_count") != 40:
        raise ValueError("prior alignment requires 40 valid cells")

    selection_by_task = {
        str(row["task_id"]): row
        for row in selection.get("tasks", [])
        if row.get("phase") == "confirmatory"
    }
    probability_by_task = {
        str(row["task_id"]): float(row["metadata_probability_true"])
        for row in campaign.get("selected_tasks", [])
    }
    base_probability_by_task = {
        str(row["task_id"]): float(row["base_probability_true"])
        for row in campaign.get("selected_tasks", [])
    }
    result_by_task = {
        str(row["task_id"]): row for row in result.get("tasks", [])
    }
    task_ids = sorted(result_by_task)
    if not task_ids or set(task_ids) != set(selection_by_task):
        raise ValueError("selection and result task identities differ")
    if set(task_ids) != set(probability_by_task):
        raise ValueError("campaign and result task identities differ")

    rows: list[dict[str, Any]] = []
    for task_id in task_ids:
        selected = selection_by_task[task_id]
        dataset = str(selected["dataset"])
        data_path = source / "datasets" / dataset / f"{dataset}.tsv.gz"
        if _sha256(data_path) != selected["dataset_file_sha256"]:
            raise ValueError(f"PMLB data hash differs from selection: {dataset}")
        frame = pd.read_csv(data_path, sep="\t")
        feature_types = {
            str(name): str(value)
            for name, value in selected["feature_types"].items()
        }
        started = time.monotonic()
        diagnostic = diagnose_mixed_structure(frame, feature_types)
        state_true = diagnostic["P001"]["state"] == "true"
        probability = probability_by_task[task_id]
        base_probability = base_probability_by_task[task_id]
        rows.append(
            {
                "task_id": task_id,
                "dataset_owner_only": dataset,
                "source_family": _source_family(selected),
                "feature_count": len(feature_types),
                "factor_scope_match": 4 <= len(feature_types) <= 50,
                "metadata_probability_true": probability,
                "base_probability_true": base_probability,
                "target_P001_state": diagnostic["P001"]["state"],
                "target_P001_gain": float(diagnostic["P001"]["gain_mean"]),
                "metadata_brier": (probability - float(state_true)) ** 2,
                "base_brier": (base_probability - float(state_true)) ** 2,
                "uniform_brier": 0.25,
                "metadata_state_correct_at_half": (probability >= 0.5)
                == state_true,
                "task_delta_literature_minus_uniform": float(
                    result_by_task[task_id][
                        "metric_delta_literature_minus_uniform"
                    ]
                ),
                "diagnostic_seconds": round(time.monotonic() - started, 3),
                "diagnostic": diagnostic,
            }
        )

    cells = list(result["cells"])
    arm_counts: dict[str, dict[str, int]] = {}
    for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR"):
        arm_rows = [row for row in cells if row["arm"] == arm]
        arm_counts[arm] = {
            "cell_count": len(arm_rows),
            "additive_logistic_count": sum(
                row["mechanism_family"] == "additive_logistic"
                for row in arm_rows
            ),
            "joint_tree_count": sum(
                row["mechanism_family"] == "joint_tree" for row in arm_rows
            ),
        }

    in_scope = [row for row in rows if row["factor_scope_match"]]
    out_of_scope = [row for row in rows if not row["factor_scope_match"]]
    metadata_brier = _macro_by_family(rows, "metadata_brier")
    uniform_brier = _macro_by_family(rows, "uniform_brier")
    return {
        "contract_version": CONTRACT_VERSION,
        "status": "complete_posthoc_failure_analysis",
        "paper_evidence": False,
        "parent_confirmatory_result_sha256": _sha256(result_file),
        "selection_sha256": _sha256(selection_file),
        "campaign_sha256": _sha256(campaign_file),
        "task_count": len(rows),
        "source_family_count": len({row["source_family"] for row in rows}),
        "factor_scope_match_task_count": len(in_scope),
        "factor_scope_mismatch_task_count": len(out_of_scope),
        "metadata_source_family_macro_brier": metadata_brier,
        "base_source_family_macro_brier": _macro_by_family(rows, "base_brier"),
        "uniform_source_family_macro_brier": uniform_brier,
        "metadata_brier_beats_uniform": metadata_brier < uniform_brier,
        "metadata_state_accuracy_at_half": _mean(
            [float(row["metadata_state_correct_at_half"]) for row in rows]
        ),
        "in_scope_task_macro_delta": _mean(
            [row["task_delta_literature_minus_uniform"] for row in in_scope]
        ),
        "out_of_scope_task_macro_delta": _mean(
            [row["task_delta_literature_minus_uniform"] for row in out_of_scope]
        ),
        "arm_mechanism_counts": arm_counts,
        "tasks": rows,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--result", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = analyze(
        source_root=args.source_root,
        selection_path=args.selection,
        campaign_path=args.campaign,
        result_path=args.result,
    )
    atomic_write_json(args.output.expanduser().resolve(), report)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
