#!/usr/bin/env python3
"""Build leakage-safe route outcome memory from completed matched-arm results."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


CONTRACT_VERSION = "egab.route_outcome_memory.v1"
ROOT = Path(__file__).resolve().parents[1]
UNSAFE_PROVENANCE_TERMS = [
    "current ablation",
    "current run",
    "live ablation",
    "same ablation",
    "sibling run",
    "sibling-run",
    "in-progress",
]


def read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return payload


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def parse_float(value: object) -> float | None:
    if value in (None, ""):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def parse_int(value: object) -> int:
    if value in (None, ""):
        return 0
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(ROOT))
    except ValueError:
        return str(resolved)


def leakage_safe_provenance(provenance: str, uses_current_ablation: bool) -> bool:
    lowered = provenance.lower()
    safe_before_current = [
        "before current ablation",
        "prior to current ablation",
        "before the current ablation",
        "prior to the current ablation",
    ]
    if not uses_current_ablation and any(term in lowered for term in safe_before_current):
        return True
    return not uses_current_ablation and not any(term in lowered for term in UNSAFE_PROVENANCE_TERMS)


def route_clusters(policy_ir: dict[str, Any]) -> list[dict[str, Any]]:
    rows = policy_ir.get("route_clusters")
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict) and row.get("family")]


def task_profile(policy_ir: dict[str, Any], task_root: Path) -> dict[str, Any]:
    profile = policy_ir.get("task_profile")
    if isinstance(profile, dict):
        return profile
    path = task_root / "task_profile.json"
    if path.is_file():
        payload = read_json(path)
        return payload if isinstance(payload, dict) else {}
    return {}


def exposure_weight(rank: int) -> float:
    if rank <= 1:
        return 1.0
    if rank <= 3:
        return 0.5
    return 0.25


def policy_exposures(policy_ir: dict[str, Any]) -> list[dict[str, Any]]:
    exposures: list[dict[str, Any]] = []
    for index, row in enumerate(route_clusters(policy_ir), start=1):
        rank = parse_int(row.get("rank")) or index
        if rank <= 1:
            attribution = "policy_level_primary_route"
        elif rank <= 3:
            attribution = "policy_level_secondary_route"
        else:
            attribution = "policy_level_listed_route"
        exposures.append(
            {
                "family": str(row.get("family")),
                "label": str(row.get("label") or row.get("family")),
                "mechanisms": list(row.get("mechanisms") or []),
                "rank": rank,
                "attribution": attribution,
                "exposure_weight": exposure_weight(rank),
                "supporting_evidence_ids": list(row.get("supporting_evidence_ids") or []),
            }
        )
    return exposures


def comparison_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows = payload.get("comparisons")
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict)]


def select_metric_row(payload: dict[str, Any], metric: str | None) -> dict[str, Any]:
    rows = comparison_rows(payload)
    if metric:
        for row in rows:
            if str(row.get("metric") or "") == metric:
                return row
        raise ValueError(f"Metric `{metric}` not found in comparison payload")
    if not rows:
        raise ValueError("comparison payload contains no comparisons")
    return rows[0]


def ci_values(row: dict[str, Any]) -> tuple[float | None, float | None]:
    ci = row.get("bootstrap_ci95_improvement")
    if isinstance(ci, list) and len(ci) >= 2:
        return parse_float(ci[0]), parse_float(ci[1])
    return None, None


def classify_effect(
    *,
    mean_improvement: float | None,
    ci_low: float | None,
    ci_high: float | None,
    matched_seed_count: int,
    min_matched_seeds: int,
    positive_threshold: float,
    negative_threshold: float,
) -> tuple[str, str]:
    if matched_seed_count < min_matched_seeds or mean_improvement is None:
        return "insufficient_matched_seeds", "insufficient"
    if mean_improvement > positive_threshold:
        confidence = "directional_mean_only"
        if ci_low is not None and ci_low > 0:
            confidence = "ci95_positive"
        return "positive", confidence
    if mean_improvement < -negative_threshold:
        confidence = "directional_mean_only"
        if ci_high is not None and ci_high < 0:
            confidence = "ci95_negative"
        return "negative", confidence
    return "mixed", "near_zero_or_ci_crossing"


def aggregate_family_outcomes(rows: list[dict[str, Any]], positive_threshold: float, negative_threshold: float) -> list[dict[str, Any]]:
    by_family: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        by_family.setdefault(str(row["family"]), []).append(row)
    aggregates: list[dict[str, Any]] = []
    for family in sorted(by_family):
        family_rows = by_family[family]
        weighted_values: list[float] = []
        weights: list[float] = []
        for row in family_rows:
            value = parse_float(row.get("mean_improvement"))
            if value is None:
                continue
            weight = max(1.0, float(row.get("matched_seed_count") or 0)) * float(row.get("exposure_weight") or 1.0)
            weighted_values.append(value * weight)
            weights.append(weight)
        weighted_mean = round(sum(weighted_values) / sum(weights), 6) if weights else None
        labels = [str(row.get("outcome")) for row in family_rows]
        positive_count = labels.count("positive")
        negative_count = labels.count("negative")
        insufficient_count = labels.count("insufficient_matched_seeds")
        if weighted_mean is None or insufficient_count == len(family_rows):
            aggregate_outcome = "insufficient_matched_seeds"
        elif weighted_mean > positive_threshold and positive_count >= negative_count:
            aggregate_outcome = "positive"
        elif weighted_mean < -negative_threshold and negative_count > positive_count:
            aggregate_outcome = "negative"
        else:
            aggregate_outcome = "mixed"
        aggregates.append(
            {
                "family": family,
                "label": family_rows[0].get("label", family),
                "mechanisms": sorted(
                    {
                        str(mechanism)
                        for row in family_rows
                        for mechanism in row.get("mechanisms", [])
                        if str(mechanism).strip()
                    }
                ),
                "aggregate_outcome": aggregate_outcome,
                "weighted_mean_improvement": weighted_mean,
                "source_count": len(family_rows),
                "matched_seed_count_total": sum(parse_int(row.get("matched_seed_count")) for row in family_rows),
                "positive_source_count": positive_count,
                "negative_source_count": negative_count,
                "mixed_source_count": labels.count("mixed"),
                "insufficient_source_count": insufficient_count,
                "source_outcomes": family_rows,
            }
        )
    return aggregates


def instruction_for(row: dict[str, Any], profile_key: dict[str, Any]) -> str:
    family = str(row.get("family") or "route")
    label = str(row.get("label") or family)
    mode = str(profile_key.get("execution_mode") or "matching task")
    outcome = str(row.get("aggregate_outcome") or "")
    if outcome == "positive":
        return (
            f"Prefer `{family}` / {label} as an early candidate on future `{mode}` tasks with matching benchmark, "
            "metric direction, budget, and allowed edit surface; still start with one reversible test and matched evaluation."
        )
    if outcome == "negative":
        return (
            f"Do not repeat `{family}` / {label} unchanged on similar task profiles; if revisiting it, change the mechanism "
            "or demote it behind a distinct route family."
        )
    if outcome == "insufficient_matched_seeds":
        return (
            f"Do not use `{family}` / {label} as a priority boost yet; collect more matched completed runs before promotion."
        )
    return (
        f"Use `{family}` / {label} only as a guarded secondary route on similar task profiles; require early pivot if the first valid result is weak."
    )


def local_feedback_from_memory(payload: dict[str, Any]) -> dict[str, Any]:
    profile_key = payload["profile_key"]
    rows = []
    for item in payload["route_family_outcomes"]:
        outcome = str(item.get("aggregate_outcome") or "mixed")
        rows.append(
            {
                "family": item["family"],
                "variant": item.get("label", item["family"]),
                "outcome": f"historical_{outcome}",
                "instruction": instruction_for(item, profile_key),
                "mechanisms": list(item.get("mechanisms") or []),
                "matched_seed_count_total": item.get("matched_seed_count_total", 0),
                "weighted_mean_improvement": item.get("weighted_mean_improvement"),
                "source_count": item.get("source_count", 0),
                "attribution": "policy_level_route_exposure_not_route_causal_proof",
            }
        )
    return {
        "schema_version": 1,
        "source": "route_outcome_memory",
        "leakage_safe": payload["provenance"]["leakage_safe"],
        "uses_current_endpoint_outcomes": payload["provenance"]["uses_current_ablation_endpoint_outcomes"],
        "provenance": payload["provenance"]["label"],
        "summary": (
            "Historical matched-arm outcomes converted to route-family prior feedback. "
            "Attribution is policy-level exposure, not proof that one route alone caused the endpoint effect."
        ),
        "route_family_feedback": rows,
    }


def build_memory(
    *,
    task_roots: list[Path],
    comparison_paths: list[Path],
    metric: str | None,
    provenance: str,
    uses_current_ablation: bool,
    min_matched_seeds: int,
    positive_threshold: float,
    negative_threshold: float,
) -> dict[str, Any]:
    if len(task_roots) != len(comparison_paths):
        raise ValueError("--task-root and --comparison-json must be supplied the same number of times")
    source_records: list[dict[str, Any]] = []
    outcome_rows: list[dict[str, Any]] = []
    profile_keys: list[dict[str, Any]] = []
    for task_root, comparison_path in zip(task_roots, comparison_paths):
        policy_path = task_root / "policy_ir.json"
        policy_ir = read_json(policy_path)
        comparison = read_json(comparison_path)
        metric_row = select_metric_row(comparison, metric)
        selected_metric = str(metric_row.get("metric") or "")
        mean_improvement = parse_float(metric_row.get("mean_improvement"))
        matched_seed_count = parse_int(metric_row.get("matched_seed_count"))
        ci_low, ci_high = ci_values(metric_row)
        outcome, confidence = classify_effect(
            mean_improvement=mean_improvement,
            ci_low=ci_low,
            ci_high=ci_high,
            matched_seed_count=matched_seed_count,
            min_matched_seeds=min_matched_seeds,
            positive_threshold=positive_threshold,
            negative_threshold=negative_threshold,
        )
        profile = task_profile(policy_ir, task_root)
        profile_key = {
            "execution_mode": profile.get("execution_mode", ""),
            "domain_pack": profile.get("domain_pack", ""),
            "metric_direction": profile.get("metric_direction", ""),
        }
        profile_keys.append(profile_key)
        exposures = policy_exposures(policy_ir)
        source_id = f"S{len(source_records) + 1:03d}"
        source_records.append(
            {
                "source_id": source_id,
                "task_root": display_path(task_root),
                "policy_ir": display_path(policy_path),
                "comparison_json": display_path(comparison_path),
                "comparison_contract_version": comparison.get("contract_version", ""),
                "control_arm": comparison.get("control_arm", ""),
                "treatment_arm": comparison.get("treatment_arm", ""),
                "metric": selected_metric,
                "matched_seed_count": matched_seed_count,
                "mean_improvement": mean_improvement,
                "bootstrap_ci95_improvement": [ci_low, ci_high],
                "outcome": outcome,
                "confidence": confidence,
                "profile_key": profile_key,
                "route_exposures": exposures,
            }
        )
        for exposure in exposures:
            outcome_rows.append(
                {
                    **exposure,
                    "source_id": source_id,
                    "metric": selected_metric,
                    "matched_seed_count": matched_seed_count,
                    "mean_improvement": mean_improvement,
                    "bootstrap_ci95_improvement": [ci_low, ci_high],
                    "outcome": outcome,
                    "confidence": confidence,
                }
            )
    profile_key = profile_keys[0] if profile_keys else {}
    if any(profile != profile_key for profile in profile_keys[1:]):
        profile_key = {
            "execution_mode": "mixed",
            "domain_pack": "mixed",
            "metric_direction": "mixed",
        }
    leakage_safe = leakage_safe_provenance(provenance, uses_current_ablation)
    payload = {
        "contract_version": CONTRACT_VERSION,
        "provenance": {
            "label": provenance,
            "leakage_safe": leakage_safe,
            "uses_current_ablation_endpoint_outcomes": uses_current_ablation,
            "note": "Use only for future runs or pre-registered historical pilots; do not regenerate a current treatment brief from its own endpoint outcomes.",
        },
        "profile_key": profile_key,
        "selection": {
            "metric": metric or "first_comparison_metric",
            "min_matched_seeds": min_matched_seeds,
            "positive_threshold": positive_threshold,
            "negative_threshold": negative_threshold,
        },
        "claim_boundary": "Route outcomes are policy-level exposure summaries, not route-causal proof.",
        "sources": source_records,
        "route_family_outcomes": aggregate_family_outcomes(outcome_rows, positive_threshold, negative_threshold),
    }
    payload["local_feedback"] = local_feedback_from_memory(payload)
    return payload


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-root", type=Path, action="append", required=True, help="Completed task root containing policy_ir.json. Repeat with --comparison-json.")
    parser.add_argument("--comparison-json", type=Path, action="append", required=True, help="matched_arm_comparison.json produced by `egab compare`. Repeat with --task-root.")
    parser.add_argument("--metric", help="Metric name from matched_arm_comparison.json. Defaults to the first comparison row.")
    parser.add_argument("--output", type=Path, required=True, help="Write route_outcome_memory.json here.")
    parser.add_argument("--write-local-feedback", type=Path, help="Optionally write the derived local_feedback.json payload here.")
    parser.add_argument("--provenance", required=True, help="Historical source label, for example `completed pilot before current ablation`.")
    parser.add_argument("--uses-current-ablation", action="store_true", help="Mark memory as unsafe for treatment-brief compilation.")
    parser.add_argument("--min-matched-seeds", type=int, default=2)
    parser.add_argument("--positive-threshold", type=float, default=0.0)
    parser.add_argument("--negative-threshold", type=float, default=0.0)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    payload = build_memory(
        task_roots=[path.expanduser().resolve() for path in args.task_root],
        comparison_paths=[path.expanduser().resolve() for path in args.comparison_json],
        metric=args.metric,
        provenance=args.provenance,
        uses_current_ablation=args.uses_current_ablation,
        min_matched_seeds=args.min_matched_seeds,
        positive_threshold=args.positive_threshold,
        negative_threshold=args.negative_threshold,
    )
    output = args.output.expanduser().resolve()
    write_json(output, payload)
    if args.write_local_feedback:
        write_json(args.write_local_feedback.expanduser().resolve(), payload["local_feedback"])
    print(json.dumps({"status": "ok", "output": str(output), "leakage_safe": payload["provenance"]["leakage_safe"]}, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
