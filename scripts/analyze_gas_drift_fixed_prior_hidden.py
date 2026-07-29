#!/usr/bin/env python3
"""Analyze frozen Gas Drift hidden endpoints after owner-only execution."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_prior_contracts import atomic_write_json


CONTRASTS = (
    ("LITERATURE_PRIOR", "NATIVE", "primary_main"),
    ("LITERATURE_PRIOR", "UNIFORM_PRIOR", "primary_probability"),
    ("EVIDENCE_ONLY", "NATIVE", "secondary_retrieval"),
    ("UNIFORM_PRIOR", "EVIDENCE_ONLY", "secondary_factor_semantics"),
)


def _next_action(plan: dict[str, Any]) -> str:
    frameworks = {
        str(value)
        for value in plan.get("frameworks", [])
        if isinstance(value, str) and value
    }
    if "deepscientist" in frameworks:
        return (
            "stop_same_task_hidden_reuse_and_move_to_an_independent_"
            "predeclared_benchmark"
        )
    return "run_predeclared_deepscientist_replication_without_exposing_hidden_outputs"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def analyze(root: Path) -> dict[str, Any]:
    experiment = root.expanduser().resolve()
    plan = _load(experiment / "hidden_freeze_v1" / "HIDDEN_CONFIRMATORY_PLAN.json")
    audit = _load(experiment / "HIDDEN_EXECUTION_AUDIT.json")
    if (
        plan.get("status") != "frozen"
        or plan.get("model_calls_allowed") is not False
        or audit.get("status") != "complete"
        or audit.get("model_calls") != 0
    ):
        raise ValueError("hidden freeze or execution audit is invalid")
    evaluator_hash = str(plan.get("evaluator_sha256") or "")
    metric_key = str(plan.get("metric_key") or "")
    rows: list[dict[str, Any]] = []
    for row in plan.get("rows", []):
        if not isinstance(row, dict):
            raise ValueError("hidden plan rows must be objects")
        arm = str(row["arm"])
        replicate = str(row["replicate_id"])
        metrics = _load(
            experiment
            / "hidden_results_v1"
            / arm
            / f"replicate-{replicate}"
            / "metrics.json"
        )
        if (
            metrics.get("status") != "ok"
            or metrics.get("split") != "hidden"
            or metrics.get("evaluator_sha256") != evaluator_hash
            or metrics.get("case_count") != 4
        ):
            raise ValueError(f"invalid hidden metrics: {arm} replicate {replicate}")
        rows.append(
            {
                "order": int(row["order"]),
                "arm": arm,
                "replicate_id": replicate,
                "method_sha256": row["method_sha256"],
                "public_final_metric": float(row["public_final_metric"]),
                "hidden_balanced_accuracy": float(metrics[metric_key]),
                "hidden_macro_f1": float(metrics["macro_f1"]),
                "hidden_accuracy": float(metrics["accuracy"]),
                "per_case_balanced_accuracy": {
                    str(case["case_id"]): float(case[metric_key])
                    for case in metrics["per_case"]
                },
            }
        )
    if len(rows) != int(plan.get("row_count", -1)) or len(rows) != int(
        audit.get("row_count", -2)
    ):
        raise ValueError("hidden row count mismatch")

    arms = [str(value) for value in plan.get("arms", [])]
    summary: dict[str, dict[str, float | int]] = {}
    for arm in arms:
        selected = [row for row in rows if row["arm"] == arm]
        summary[arm] = {
            "replicate_count": len(selected),
            "mean_public_final_metric": statistics.fmean(
                float(row["public_final_metric"]) for row in selected
            ),
            "mean_hidden_balanced_accuracy": statistics.fmean(
                float(row["hidden_balanced_accuracy"]) for row in selected
            ),
            "mean_hidden_macro_f1": statistics.fmean(
                float(row["hidden_macro_f1"]) for row in selected
            ),
            "mean_hidden_accuracy": statistics.fmean(
                float(row["hidden_accuracy"]) for row in selected
            ),
        }

    by_key = {(str(row["replicate_id"]), str(row["arm"])): row for row in rows}
    replicate_ids = sorted({str(row["replicate_id"]) for row in rows})
    contrasts = []
    for treatment, control, role in CONTRASTS:
        paired = [
            {
                "replicate_id": replicate,
                "delta": float(by_key[(replicate, treatment)]["hidden_balanced_accuracy"])
                - float(by_key[(replicate, control)]["hidden_balanced_accuracy"]),
            }
            for replicate in replicate_ids
        ]
        contrasts.append(
            {
                "role": role,
                "treatment": treatment,
                "control": control,
                "paired": paired,
                "mean_delta": statistics.fmean(row["delta"] for row in paired),
                "inference_status": "directional_pilot_only_n_equals_3",
            }
        )
    main = next(row for row in contrasts if row["role"] == "primary_main")
    probability = next(
        row for row in contrasts if row["role"] == "primary_probability"
    )
    return {
        "contract_version": "egab.gas_drift_hidden_analysis.v1",
        "status": "ok",
        "task_id": plan.get("task_id"),
        "metric_key": metric_key,
        "evaluator_sha256": evaluator_hash,
        "row_count": len(rows),
        "model_calls": 0,
        "arm_summary": summary,
        "contrasts": contrasts,
        "main_claim_status": (
            "directionally_supported" if main["mean_delta"] > 0 else "directionally_refuted"
        ),
        "probability_component_status": (
            "directionally_supported"
            if probability["mean_delta"] > 0
            else "directionally_refuted"
        ),
        "next_action": _next_action(plan),
        "claim_scope": "directional_hidden_pilot_not_statistical_confirmation",
        "rows": sorted(rows, key=lambda row: int(row["order"])),
    }


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Gas Drift hidden analysis",
        "",
        f"Main claim: `{report['main_claim_status']}`.",
        f"Probability component: `{report['probability_component_status']}`.",
        "",
        "This is a directional three-replicate pilot, not a significance claim.",
        "",
        "| Arm | Public final | Hidden balanced accuracy | Hidden macro F1 |",
        "|---|---:|---:|---:|",
    ]
    for arm, row in report["arm_summary"].items():
        lines.append(
            f"| {arm} | {row['mean_public_final_metric']:.6f} | "
            f"{row['mean_hidden_balanced_accuracy']:.6f} | "
            f"{row['mean_hidden_macro_f1']:.6f} |"
        )
    lines.extend(["", "## Contrasts", ""])
    for row in report["contrasts"]:
        lines.append(
            f"- {row['treatment']} - {row['control']}: {row['mean_delta']:+.6f}."
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", required=True, type=Path)
    args = parser.parse_args(argv)
    root = args.experiment_root.expanduser().resolve()
    report = analyze(root)
    atomic_write_json(root / "HIDDEN_ANALYSIS.json", report)
    (root / "HIDDEN_ANALYSIS.md").write_text(
        _markdown(report), encoding="utf-8", newline="\n"
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
