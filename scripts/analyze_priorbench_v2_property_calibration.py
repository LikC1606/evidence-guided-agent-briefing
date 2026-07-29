#!/usr/bin/env python3
"""Post-hoc property-calibration audit for the completed PriorBench V2 block."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_pmlb_ordered_shape_prior import (
    GAIN_THRESHOLD,
    UCRSpec,
    _diagnose,
)
from scripts.freeze_priorbench_v2_heldout_selection import (
    CONTRACT as SELECTION_CONTRACT,
)
from scripts.task_prior_contracts import atomic_write_json


CONTRACT = "egab.priorbench_v2.posthoc_property_calibration.v1"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _rounded(value: float) -> float:
    return round(float(value), 12)


def _brier_summary(
    rows: list[dict[str, Any]], *, literature_probability: float
) -> dict[str, Any]:
    if not rows:
        raise ValueError("property-calibration family cannot be empty")
    truths = [1.0 if row["property_state"] == "true" else 0.0 for row in rows]
    literature_scores = [(literature_probability - truth) ** 2 for truth in truths]
    uniform_scores = [(0.5 - truth) ** 2 for truth in truths]
    literature_brier = sum(literature_scores) / len(literature_scores)
    uniform_brier = sum(uniform_scores) / len(uniform_scores)
    return {
        "task_count": len(rows),
        "true_count": int(sum(truths)),
        "false_count": len(rows) - int(sum(truths)),
        "empirical_true_rate": _rounded(sum(truths) / len(truths)),
        "literature_probability_true": _rounded(literature_probability),
        "uniform_probability_true": 0.5,
        "literature_brier": _rounded(literature_brier),
        "uniform_brier": _rounded(uniform_brier),
        "literature_minus_uniform_brier": _rounded(
            literature_brier - uniform_brier
        ),
        "tasks": rows,
    }


def analyze_property_calibration(
    *, selection_path: Path, ucr_source_root: Path
) -> dict[str, Any]:
    selection_file = selection_path.expanduser().resolve()
    selection = _load(selection_file)
    if selection.get("contract_version") != SELECTION_CONTRACT:
        raise ValueError("invalid PriorBench V2 held-out selection contract")
    if selection.get("task_count") != 6:
        raise ValueError("property-calibration audit requires all six tasks")

    calibration = selection.get("prior_calibration")
    if not isinstance(calibration, dict):
        raise ValueError("selection is missing frozen prior calibration")

    ucr_rows: list[dict[str, Any]] = []
    source_root = ucr_source_root.expanduser().resolve()
    for selected in selection["families"]["ucr"]["selected_tasks"]:
        spec = UCRSpec(str(selected["dataset"]), int(selected["zenodo_record_id"]))
        diagnostic = _diagnose(source_root, spec)
        if diagnostic["train_sha256"] != selected["train_sha256"]:
            raise ValueError(f"UCR TRAIN hash mismatch: {spec.name}")
        if diagnostic["test_sha256"] != selected["test_sha256"]:
            raise ValueError(f"UCR TEST hash mismatch: {spec.name}")
        ucr_rows.append(
            {
                "task_id": str(selected["task_id"]),
                "dataset": spec.name,
                "property": "level_relative_ordered_shape_material_gain",
                "property_state": str(diagnostic["state"]),
                "truth_source": "post_hoc_official_train_test_diagnostic",
                "raw_additive_auc": diagnostic["raw_additive_auc"],
                "ordered_summary_auc": diagnostic["ordered_summary_auc"],
                "ordered_summary_gain": diagnostic["ordered_summary_gain"],
                "material_gain_threshold": diagnostic["material_gain_threshold"],
                "diagnostic_protocol": diagnostic["protocol"],
                "train_sha256": diagnostic["train_sha256"],
                "test_sha256": diagnostic["test_sha256"],
            }
        )

    boolean_rows: list[dict[str, Any]] = []
    for selected in selection["families"]["boolean"]["selected_tasks"]:
        state = str(selected["latent_state"])
        if state not in {"true", "false"}:
            raise ValueError("Boolean latent state must be binary")
        boolean_rows.append(
            {
                "task_id": str(selected["task_id"]),
                "generator_family": str(selected["generator_family"]),
                "property": "material_non_additive_joint_structure",
                "property_state": state,
                "truth_source": "frozen_owner_generator_configuration",
                "target_outcomes_used_to_define_state": False,
            }
        )

    ucr = _brier_summary(
        ucr_rows,
        literature_probability=float(calibration["ucr"]["probability_true"]),
    )
    boolean = _brier_summary(
        boolean_rows,
        literature_probability=float(calibration["pmlb"]["probability_true"]),
    )
    all_rows = [
        *[
            {"property_state": row["property_state"]}
            for row in ucr_rows
        ],
        *[
            {"property_state": row["property_state"]}
            for row in boolean_rows
        ],
    ]
    literature_scores = [
        ucr["literature_brier"] * ucr["task_count"],
        boolean["literature_brier"] * boolean["task_count"],
    ]
    uniform_scores = [
        ucr["uniform_brier"] * ucr["task_count"],
        boolean["uniform_brier"] * boolean["task_count"],
    ]
    overall_literature = sum(literature_scores) / len(all_rows)
    overall_uniform = sum(uniform_scores) / len(all_rows)
    return {
        "contract_version": CONTRACT,
        "status": "complete_post_hoc_development_only",
        "purpose": (
            "Diagnose whether the frozen family-level probabilities predicted the "
            "target mechanism properties; this is not an agent-efficacy analysis."
        ),
        "analysis_timing": "after_confirmatory_outcomes_revealed",
        "target_outcomes_seen": True,
        "confirmatory_claim_eligible": False,
        "selection_sha256": _sha256(selection_file),
        "ucr_property_threshold": GAIN_THRESHOLD,
        "families": {
            "ucr_sequence": ucr,
            "boolean_rule": boolean,
        },
        "overall": {
            "task_count": len(all_rows),
            "literature_brier": _rounded(overall_literature),
            "uniform_brier": _rounded(overall_uniform),
            "literature_minus_uniform_brier": _rounded(
                overall_literature - overall_uniform
            ),
        },
        "interpretation_limits": [
            "The UCR property states use target official-test labels and are post-hoc.",
            "This audit cannot validate a repaired task-conditioned matcher.",
            "No reference-class rule may be tuned on these six labels for a new efficacy claim.",
        ],
        "next_action": (
            "Use these tasks only to diagnose descriptors and conformance; freeze new "
            "tasks before testing a prospectively specified task-conditioned matcher."
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--ucr-source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = analyze_property_calibration(
        selection_path=args.selection,
        ucr_source_root=args.ucr_source_root,
    )
    destination = args.output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    atomic_write_json(destination, report)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
