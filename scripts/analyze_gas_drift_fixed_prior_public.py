#!/usr/bin/env python3
"""Analyze the frozen Gas Drift public block before hidden evaluation."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import statistics
import sys
from itertools import combinations
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_prior_contracts import atomic_write_json


PRIMARY_CONTRASTS = (
    ("LITERATURE_PRIOR", "NATIVE"),
    ("LITERATURE_PRIOR", "UNIFORM_PRIOR"),
)
SECONDARY_CONTRASTS = (
    ("LITERATURE_PRIOR", "EVIDENCE_ONLY"),
    ("EVIDENCE_ONLY", "NATIVE"),
    ("UNIFORM_PRIOR", "EVIDENCE_ONLY"),
)


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _mean(values: list[float]) -> float:
    if not values or not all(math.isfinite(value) for value in values):
        raise ValueError("finite non-empty values are required")
    return statistics.fmean(values)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _mechanism_tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.casefold()))


def _mean_pairwise_token_jaccard_distance(texts: list[str]) -> float:
    distances = []
    for left, right in combinations(texts, 2):
        left_tokens = _mechanism_tokens(left)
        right_tokens = _mechanism_tokens(right)
        union = left_tokens | right_tokens
        similarity = len(left_tokens & right_tokens) / len(union) if union else 1.0
        distances.append(1.0 - similarity)
    return _mean(distances) if distances else 0.0


def _mechanism_summary(
    rows: list[dict[str, Any]], arms: list[str]
) -> dict[str, dict[str, float | int | bool]]:
    summary: dict[str, dict[str, float | int | bool]] = {}
    for arm in arms:
        selected = [row for row in rows if row["arm"] == arm]
        summary[arm] = {
            "proposal_count": len(selected),
            "exact_unique_mechanism_count": len(
                {str(row["mechanism_sha256"]) for row in selected}
            ),
            "mean_pairwise_token_jaccard_distance": (
                _mean_pairwise_token_jaccard_distance(
                    [str(row["mechanism"]) for row in selected]
                )
            ),
            "candidate_promotion_count": sum(
                row["candidate_promoted"] is True for row in selected
            ),
            "prior_used_count": sum(
                row["prior_decision"] == "used" for row in selected
            ),
            "all_stage_audits_clean": all(
                row["proposal_audit"] == "ok"
                and row["implementation_audit"] == "ok"
                for row in selected
            ),
        }
    return summary


def analyze(root: Path) -> dict[str, Any]:
    public = root.expanduser().resolve()
    execution = _load(public / "execution_manifest.json")
    plan = _load(public / "PUBLIC_DEVELOPMENT_PLAN.json")
    if execution.get("hidden_evaluation_allowed") is not False:
        raise ValueError("public campaign did not preserve the hidden boundary")
    task_ids = execution.get("task_ids")
    if not isinstance(task_ids, list) or len(task_ids) != 1:
        raise ValueError("exactly one task is required")
    task_id = str(task_ids[0])
    contract = _load(public / "tasks" / task_id / "workspace_seed" / "task_contract.json")
    metric_key = str(contract.get("metric_key") or "")
    rounds = execution.get("formal_rounds")
    if not metric_key or isinstance(rounds, bool) or not isinstance(rounds, int):
        raise ValueError("metric and round contracts are required")
    evaluator_map = execution.get("evaluator_sha256")
    baseline_map = execution.get("baseline_metric")
    if not isinstance(evaluator_map, dict) or not isinstance(baseline_map, dict):
        raise ValueError("evaluator and baseline maps are required")
    evaluator_hash = str(evaluator_map[task_id])
    baseline = float(baseline_map[task_id])
    protocol = str(execution.get("protocol_id") or "")

    cells: dict[tuple[str, str, str], tuple[Path, dict[str, Any]]] = {}
    campaign = public / "campaigns" / "development"
    for directory in campaign.glob("cell-*"):
        status_path = directory / "cell_status.json"
        if not status_path.is_file():
            continue
        status = _load(status_path)
        if not str(status.get("cell_id") or "").startswith(protocol + "|"):
            continue
        key = (
            str(status.get("framework")),
            str(status.get("arm")),
            str(status.get("replicate_id")),
        )
        if key in cells:
            raise ValueError(f"duplicate cell: {key}")
        cells[key] = (directory, status)

    rows: list[dict[str, Any]] = []
    mechanism_rows: list[dict[str, Any]] = []
    observed_start_metrics: list[float] = []
    for planned in plan.get("rows", []):
        if not isinstance(planned, dict):
            raise ValueError("plan rows must be objects")
        key = (
            str(planned.get("framework")),
            str(planned.get("arm")),
            str(planned.get("replicate_id")),
        )
        if key not in cells:
            raise ValueError(f"missing planned cell: {key}")
        directory, status = cells[key]
        if status.get("status") != "complete" or status.get("completed_rounds") != list(
            range(1, rounds + 1)
        ):
            raise ValueError(f"incomplete planned cell: {key}")
        values: list[float] = []
        start_metric: float | None = None
        for round_index in range(1, rounds + 1):
            round_root = directory / "rounds" / f"round_{round_index:03d}"
            manifest = _load(round_root / "round_manifest.json")
            metrics = _load(
                directory / "evaluations" / f"round_{round_index:03d}" / "metrics.json"
            )
            hypothesis_path = round_root / "scientific_hypothesis.json"
            hypothesis = _load(hypothesis_path)
            implementation = _load(round_root / "implementation_trace.json")
            agent = _load(round_root / "agent_report.json")
            selection = agent.get("public_selection")
            proposal_audit = agent.get("open-proposal_tool_audit")
            implementation_audit = agent.get(
                "frozen-hypothesis-execution_tool_audit"
            )
            value = float(manifest.get("metric_value"))
            if (
                manifest.get("evaluator_sha256") != evaluator_hash
                or metrics.get("evaluator_sha256") != evaluator_hash
                or metrics.get("split") != "public"
                or float(metrics.get(metric_key)) != value
                or manifest.get("online_prior_update") is not False
                or manifest.get("proposal_space") != "open"
            ):
                raise ValueError(f"round integrity failure: {key} round {round_index}")
            if (
                agent.get("status") != "ok"
                or not isinstance(selection, dict)
                or not isinstance(proposal_audit, dict)
                or proposal_audit.get("status") != "ok"
                or not isinstance(implementation_audit, dict)
                or implementation_audit.get("status") != "ok"
                or implementation.get("mechanism_preserved") is not True
                or implementation.get("hypothesis_sha256") != _sha256(hypothesis_path)
                or implementation.get("hypothesis_id") != hypothesis.get("hypothesis_id")
            ):
                raise ValueError(
                    f"proposal or implementation integrity failure: {key} "
                    f"round {round_index}"
                )
            incumbent_metric = float(selection.get("incumbent_metric"))
            candidate_metric = float(selection.get("candidate_metric"))
            if not math.isfinite(incumbent_metric) or not math.isfinite(candidate_metric):
                raise ValueError(f"non-finite selection metric: {key} round {round_index}")
            if round_index == 1:
                start_metric = incumbent_metric
                observed_start_metrics.append(start_metric)
            mechanism = str(hypothesis.get("mechanism") or "").strip()
            if not mechanism:
                raise ValueError(f"missing mechanism: {key} round {round_index}")
            mechanism_rows.append(
                {
                    "framework": key[0],
                    "arm": key[1],
                    "replicate_id": key[2],
                    "round": round_index,
                    "hypothesis_id": str(hypothesis.get("hypothesis_id") or ""),
                    "mechanism": mechanism,
                    "mechanism_sha256": hashlib.sha256(
                        mechanism.encode("utf-8")
                    ).hexdigest(),
                    "prior_decision": str(agent.get("prior_decision") or ""),
                    "candidate_metric": candidate_metric,
                    "candidate_promoted": selection.get("candidate_promoted") is True,
                    "proposal_audit": proposal_audit.get("status"),
                    "implementation_audit": implementation_audit.get("status"),
                }
            )
            values.append(value)
        if start_metric is None:
            raise ValueError(f"missing observed start metric: {key}")
        trapezoid_auc = (
            start_metric / 2 + sum(values[:-1]) + values[-1] / 2
        ) / rounds
        rows.append(
            {
                "order": int(planned["order"]),
                "framework": key[0],
                "arm": key[1],
                "replicate_id": key[2],
                "round_metrics": values,
                "observed_start_metric": start_metric,
                "mean_round_metric": _mean(values),
                "baseline_anchored_trapezoid_auc": trapezoid_auc,
                "final_metric": values[-1],
                "cell_id": status["cell_id"],
            }
        )
    if len(rows) != len(cells) or len(rows) != len(plan.get("rows", [])):
        raise ValueError("public block contains unplanned or missing cells")
    if max(observed_start_metrics) - min(observed_start_metrics) > 1e-12:
        raise ValueError("campaign cells do not share one observed start metric")
    observed_start_metric = _mean(observed_start_metrics)

    arms = [str(value) for value in execution.get("arms", [])]
    arm_summary: dict[str, dict[str, float | int]] = {}
    for arm in arms:
        selected = [row for row in rows if row["arm"] == arm]
        arm_summary[arm] = {
            "replicate_count": len(selected),
            "mean_round_metric": _mean(
                [float(row["mean_round_metric"]) for row in selected]
            ),
            "mean_baseline_anchored_trapezoid_auc": _mean(
                [float(row["baseline_anchored_trapezoid_auc"]) for row in selected]
            ),
            "mean_final_metric": _mean(
                [float(row["final_metric"]) for row in selected]
            ),
        }

    by_key = {(str(row["replicate_id"]), str(row["arm"])): row for row in rows}
    replicate_ids = sorted({str(row["replicate_id"]) for row in rows})

    def contrast(treatment: str, control: str) -> dict[str, Any]:
        paired = []
        for replicate_id in replicate_ids:
            treatment_row = by_key[(replicate_id, treatment)]
            control_row = by_key[(replicate_id, control)]
            paired.append(
                {
                    "replicate_id": replicate_id,
                    "mean_round_delta": float(treatment_row["mean_round_metric"])
                    - float(control_row["mean_round_metric"]),
                    "trapezoid_auc_delta": float(
                        treatment_row["baseline_anchored_trapezoid_auc"]
                    )
                    - float(control_row["baseline_anchored_trapezoid_auc"]),
                    "final_delta": float(treatment_row["final_metric"])
                    - float(control_row["final_metric"]),
                }
            )
        return {
            "treatment": treatment,
            "control": control,
            "paired": paired,
            "mean_round_delta": _mean([row["mean_round_delta"] for row in paired]),
            "mean_trapezoid_auc_delta": _mean(
                [row["trapezoid_auc_delta"] for row in paired]
            ),
            "mean_final_delta": _mean([row["final_delta"] for row in paired]),
            "inference_status": "directional_pilot_only_n_equals_3",
        }

    primary = [contrast(*pair) for pair in PRIMARY_CONTRASTS]
    secondary = [contrast(*pair) for pair in SECONDARY_CONTRASTS]
    gate_passed = all(row["mean_trapezoid_auc_delta"] > 0 for row in primary)
    decision = (
        "pass_to_frozen_owner_only_hidden_evaluation"
        if gate_passed
        else "stop_before_hidden_evaluation"
    )
    return {
        "contract_version": "egab.gas_drift_public_gate.v1",
        "status": "ok",
        "decision": decision,
        "task_id": task_id,
        "metric_key": metric_key,
        "metric_direction": contract.get("metric_direction"),
        "baseline_metric": baseline,
        "observed_campaign_start_metric": observed_start_metric,
        "baseline_remeasurement_delta": observed_start_metric - baseline,
        "baseline_anchor_policy": (
            "AUC uses the common in-campaign round-1 incumbent remeasurement; "
            "paired AUC deltas are invariant to a common anchor."
        ),
        "rounds": rounds,
        "cell_count": len(rows),
        "hidden_metrics_used": False,
        "gate_rule": (
            "mean baseline-anchored trapezoid AUC for Literature must exceed both "
            "Native and Uniform"
        ),
        "gate_passed": gate_passed,
        "arm_summary": arm_summary,
        "primary_contrasts": primary,
        "secondary_contrasts": secondary,
        "mechanism_summary": _mechanism_summary(mechanism_rows, arms),
        "mechanism_rows": sorted(
            mechanism_rows,
            key=lambda row: (
                str(row["replicate_id"]),
                str(row["arm"]),
                int(row["round"]),
            ),
        ),
        "rows": sorted(rows, key=lambda row: int(row["order"])),
        "claim_scope": "directional_public_pilot_not_statistical_confirmation",
    }


def _markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Gas Drift public gate",
        "",
        f"Decision: `{report['decision']}`.",
        "",
        "This is a directional three-replicate pilot, not a significance claim.",
        "",
        (
            f"Frozen baseline: `{report['baseline_metric']:.6f}`; common in-campaign "
            f"remeasurement: `{report['observed_campaign_start_metric']:.6f}` "
            f"(delta `{report['baseline_remeasurement_delta']:+.6f}`)."
        ),
        "",
        f"| Arm | Mean {report['rounds']}-round metric | Mean AUC | Mean final |",
        "|---|---:|---:|---:|",
    ]
    for arm, row in report["arm_summary"].items():
        lines.append(
            f"| {arm} | {row['mean_round_metric']:.6f} | "
            f"{row['mean_baseline_anchored_trapezoid_auc']:.6f} | "
            f"{row['mean_final_metric']:.6f} |"
        )
    lines.extend(["", "## Primary contrasts", ""])
    for row in report["primary_contrasts"]:
        lines.append(
            f"- {row['treatment']} - {row['control']}: "
            f"AUC {row['mean_trapezoid_auc_delta']:+.6f}, "
            f"final {row['mean_final_delta']:+.6f}."
        )
    lines.extend(["", "## Mechanism diagnostics", ""])
    lines.extend(
        [
            "| Arm | Proposals | Exact unique | Lexical distance | Promoted | Audits clean |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for arm, row in report["mechanism_summary"].items():
        lines.append(
            f"| {arm} | {row['proposal_count']} | "
            f"{row['exact_unique_mechanism_count']} | "
            f"{row['mean_pairwise_token_jaccard_distance']:.6f} | "
            f"{row['candidate_promotion_count']} | "
            f"{str(row['all_stage_audits_clean']).lower()} |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--experiment-root", required=True, type=Path)
    args = parser.parse_args(argv)
    root = args.experiment_root.expanduser().resolve()
    report = analyze(root)
    atomic_write_json(root / "PUBLIC_GATE_ANALYSIS.json", report)
    (root / "PUBLIC_GATE_ANALYSIS.md").write_text(
        _markdown(report), encoding="utf-8", newline="\n"
    )
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
