#!/usr/bin/env python3
"""Analyze EGAB-Lite randomized complete blocks without CRN assumptions."""

from __future__ import annotations

import argparse
import json
import math
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.egab_lite import LITE_ARMS, LITE_MAIN_ARMS
from scripts.task_prior_contracts import atomic_write_json


LITE_ANALYSIS_CONTRACT = "egab.egab_lite_analysis.v2"
LITE_TRAJECTORY_ANALYSIS_CONTRACT = "egab.egab_lite_trajectory_analysis.v1"
COMPONENT_CONTRAST_ARMS = {
    "RAW_EVIDENCE": ("EVIDENCE_ONLY", "NATIVE"),
    "COMPILED_PRIOR": ("LITERATURE_PRIOR", "EVIDENCE_ONLY"),
    "PROPERTY_SEMANTICS": ("UNIFORM_PRIOR", "EVIDENCE_ONLY"),
    "CALIBRATED_PROBABILITY": ("LITERATURE_PRIOR", "UNIFORM_PRIOR"),
    "FULL_SYSTEM": ("LITERATURE_PRIOR", "NATIVE"),
}


def _percentile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    if not ordered:
        raise ValueError("cannot compute a percentile of no values")
    position = probability * (len(ordered) - 1)
    lower = int(math.floor(position))
    upper = int(math.ceil(position))
    if lower == upper:
        return ordered[lower]
    weight = position - lower
    return ordered[lower] * (1.0 - weight) + ordered[upper] * weight


def _summary(values: list[float]) -> dict[str, object]:
    return {
        "count": len(values),
        "mean": statistics.mean(values),
        "standard_deviation": statistics.stdev(values) if len(values) > 1 else 0.0,
        "minimum": min(values),
        "maximum": max(values),
    }


def analyze_egab_lite_results(
    rows: Iterable[dict[str, Any]],
    *,
    metric_field: str,
    metric_direction: str,
    bootstrap_samples: int = 10_000,
    bootstrap_seed: int = 20260731,
    require_fixed_execution_budget: bool = True,
) -> dict[str, object]:
    """Estimate arm effects with block adjustment and an unblocked sensitivity check."""
    if not isinstance(metric_field, str) or not metric_field.strip():
        raise ValueError("metric_field must be non-empty")
    if metric_direction not in {"increase", "decrease"}:
        raise ValueError("metric_direction must be increase or decrease")
    if type(bootstrap_samples) is not int or bootstrap_samples < 100:
        raise ValueError("bootstrap_samples must be at least 100")
    if isinstance(bootstrap_seed, bool) or not isinstance(bootstrap_seed, int):
        raise ValueError("bootstrap_seed must be an integer")
    if type(require_fixed_execution_budget) is not bool:
        raise ValueError("require_fixed_execution_budget must be boolean")

    block_values: dict[tuple[str, str, str], dict[str, float]] = defaultdict(dict)
    arm_values: dict[str, list[float]] = {arm: [] for arm in LITE_ARMS}
    execution_budget_rows: list[tuple[int, bool]] = []
    confirmatory_identity_rows: list[tuple[bool, str]] = []
    row_count = 0
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("result rows must be objects")
        arm = str(row.get("arm") or "")
        if arm not in LITE_ARMS:
            raise ValueError(f"unknown EGAB-Lite arm: {arm}")
        value = row.get(metric_field)
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
        ):
            raise ValueError(f"result row has invalid metric {metric_field}: {arm}")
        block = (
            str(row.get("task_id") or ""),
            str(row.get("framework") or ""),
            str(row.get("replicate_id") or ""),
        )
        if not all(block):
            raise ValueError("result rows require task_id, framework, and replicate_id")
        if arm in block_values[block]:
            raise ValueError(f"duplicate arm in randomized block: {block}/{arm}")
        number = float(value)
        block_values[block][arm] = number
        arm_values[arm].append(number)
        has_invocations = "model_invocations" in row
        has_repair = "metric_blind_repair_attempted" in row
        if has_invocations != has_repair:
            raise ValueError("execution-budget fields must be supplied together")
        if has_invocations:
            invocations = row["model_invocations"]
            repair_attempted = row["metric_blind_repair_attempted"]
            if type(invocations) is not int or invocations < 0:
                raise ValueError("model_invocations must be a non-negative integer")
            if not isinstance(repair_attempted, bool):
                raise ValueError("metric_blind_repair_attempted must be boolean")
            execution_budget_rows.append((invocations, repair_attempted))
        has_counted = "counted" in row
        has_phase = "phase" in row
        if has_counted != has_phase:
            raise ValueError("counted and phase fields must be supplied together")
        if has_counted:
            counted = row["counted"]
            phase = row["phase"]
            if type(counted) is not bool or not isinstance(phase, str):
                raise ValueError("counted and phase fields are invalid")
            confirmatory_identity_rows.append((counted, phase))
        row_count += 1
    if not block_values:
        raise ValueError("no EGAB-Lite result rows were supplied")
    observed_arms = {arm for values in block_values.values() for arm in values}
    if not set(LITE_MAIN_ARMS) <= observed_arms:
        missing = sorted(set(LITE_MAIN_ARMS) - observed_arms)
        raise ValueError(f"EGAB-Lite analysis is missing main arms: {missing}")
    expected = observed_arms
    incomplete = [block for block, values in block_values.items() if set(values) != expected]
    if incomplete:
        raise ValueError(f"incomplete randomized blocks: {incomplete}")
    if execution_budget_rows and len(execution_budget_rows) != row_count:
        raise ValueError("execution-budget fields must be supplied for every row")
    if require_fixed_execution_budget and not execution_budget_rows:
        raise ValueError(
            "confirmatory EGAB-Lite analysis requires execution-budget fields"
        )
    if confirmatory_identity_rows and len(confirmatory_identity_rows) != row_count:
        raise ValueError("counted and phase fields must be supplied for every row")
    if require_fixed_execution_budget and confirmatory_identity_rows and any(
        not counted or phase != "confirmatory"
        for counted, phase in confirmatory_identity_rows
    ):
        raise ValueError(
            "confirmatory EGAB-Lite analysis requires counted confirmatory rows"
        )

    execution_budget_audit: dict[str, object] = {"available": False}
    if execution_budget_rows:
        invocation_counts = sorted({row[0] for row in execution_budget_rows})
        repair_count = sum(row[1] for row in execution_budget_rows)
        if require_fixed_execution_budget and (
            len(invocation_counts) != 1 or repair_count != 0
        ):
            raise ValueError(
                "confirmatory EGAB-Lite analysis requires equal realized model "
                "calls and zero repair calls"
            )
        execution_budget_audit = {
            "available": True,
            "status": (
                "passed_equal_realized_calls_without_repair"
                if len(invocation_counts) == 1 and repair_count == 0
                else "realized_model_calls_differ"
            ),
            "realized_model_invocation_counts": invocation_counts,
            "metric_blind_repair_count": repair_count,
            "cell_count": len(execution_budget_rows),
        }

    sign = 1.0 if metric_direction == "increase" else -1.0
    block_ids = sorted(block_values)
    rng = random.Random(bootstrap_seed)

    def task_equal_weighted_contrast(
        treatment_arm: str, reference_arm: str
    ) -> dict[str, object]:
        by_task: dict[str, list[float]] = defaultdict(list)
        for block in block_ids:
            by_task[block[0]].append(
                sign
                * (
                    block_values[block][treatment_arm]
                    - block_values[block][reference_arm]
                )
            )
        task_effects = {
            task_id: statistics.mean(values)
            for task_id, values in sorted(by_task.items())
        }
        values = list(task_effects.values())
        bootstrap = (
            [
                statistics.mean([rng.choice(values) for _ in values])
                for _ in range(bootstrap_samples)
            ]
            if len(values) >= 3
            else []
        )
        return {
            "estimator": "equal_weighted_mean_of_task_level_block_contrasts",
            "task_count": len(values),
            "task_effects_positive_favor_treatment": task_effects,
            "coefficient_positive_favors_treatment": statistics.mean(values),
            "bootstrap_unit": "task",
            "bootstrap_samples": bootstrap_samples if bootstrap else 0,
            "bootstrap_status": (
                "estimated"
                if bootstrap
                else "not_estimated_requires_3_tasks"
            ),
            "bootstrap_95_interval": (
                [_percentile(bootstrap, 0.025), _percentile(bootstrap, 0.975)]
                if bootstrap
                else None
            ),
        }

    block_contrasts: dict[str, dict[str, object]] = {}
    independent_sensitivity: dict[str, dict[str, object]] = {}
    native_values = arm_values["NATIVE"]
    analysis_arms = tuple(arm for arm in LITE_ARMS if arm in observed_arms)
    for arm in analysis_arms:
        if arm == "NATIVE":
            continue
        differences = [
            sign * (block_values[block][arm] - block_values[block]["NATIVE"])
            for block in block_ids
        ]
        block_bootstrap = (
            [
                statistics.mean([rng.choice(differences) for _ in differences])
                for _ in range(bootstrap_samples)
            ]
            if len(differences) >= 2
            else []
        )
        block_contrasts[arm] = {
            "reference_arm": "NATIVE",
            "estimator": "randomized_complete_block_fixed_effects",
            "coefficient_positive_favors_arm": statistics.mean(differences),
            "block_count": len(differences),
            "bootstrap_unit": "replicate_block",
            "bootstrap_samples": bootstrap_samples if block_bootstrap else 0,
            "bootstrap_status": (
                "estimated"
                if block_bootstrap
                else "not_estimated_requires_2_blocks"
            ),
            "bootstrap_95_interval": (
                [
                    _percentile(block_bootstrap, 0.025),
                    _percentile(block_bootstrap, 0.975),
                ]
                if block_bootstrap
                else None
            ),
            "task_generalization": task_equal_weighted_contrast(arm, "NATIVE"),
        }

        raw_difference = sign * (
            statistics.mean(arm_values[arm]) - statistics.mean(native_values)
        )
        independent_bootstrap = (
            [
                sign
                * (
                    statistics.mean(
                        [rng.choice(arm_values[arm]) for _ in arm_values[arm]]
                    )
                    - statistics.mean(
                        [rng.choice(native_values) for _ in native_values]
                    )
                )
                for _ in range(bootstrap_samples)
            ]
            if len(arm_values[arm]) >= 2 and len(native_values) >= 2
            else []
        )
        independent_sensitivity[arm] = {
            "reference_arm": "NATIVE",
            "estimator": "independent_arm_difference_in_means",
            "difference_positive_favors_arm": raw_difference,
            "bootstrap_unit": "independent_observation_within_arm",
            "bootstrap_samples": bootstrap_samples if independent_bootstrap else 0,
            "bootstrap_status": (
                "estimated"
                if independent_bootstrap
                else "not_estimated_requires_2_per_arm"
            ),
            "bootstrap_95_interval": (
                [
                    _percentile(independent_bootstrap, 0.025),
                    _percentile(independent_bootstrap, 0.975),
                ]
                if independent_bootstrap
                else None
            ),
        }

    component_contrasts: dict[str, dict[str, object]] = {}
    for name, (treatment_arm, reference_arm) in COMPONENT_CONTRAST_ARMS.items():
        if treatment_arm not in observed_arms or reference_arm not in observed_arms:
            continue
        differences = [
            sign
            * (
                block_values[block][treatment_arm]
                - block_values[block][reference_arm]
            )
            for block in block_ids
        ]
        bootstrap = (
            [
                statistics.mean([rng.choice(differences) for _ in differences])
                for _ in range(bootstrap_samples)
            ]
            if len(differences) >= 2
            else []
        )
        component_contrasts[name] = {
            "treatment_arm": treatment_arm,
            "reference_arm": reference_arm,
            "estimator": "randomized_complete_block_fixed_effects",
            "coefficient_positive_favors_treatment": statistics.mean(differences),
            "block_values_positive_favor_treatment": differences,
            "block_count": len(differences),
            "bootstrap_unit": "replicate_block",
            "bootstrap_samples": bootstrap_samples if bootstrap else 0,
            "bootstrap_status": (
                "estimated" if bootstrap else "not_estimated_requires_2_blocks"
            ),
            "bootstrap_95_interval": (
                [
                    _percentile(bootstrap, 0.025),
                    _percentile(bootstrap, 0.975),
                ]
                if bootstrap
                else None
            ),
            "task_generalization": task_equal_weighted_contrast(
                treatment_arm, reference_arm
            ),
        }

    return {
        "contract_version": LITE_ANALYSIS_CONTRACT,
        "metric_field": metric_field,
        "metric_direction": metric_direction,
        "arms": list(analysis_arms),
        "observation_count": row_count,
        "block_count": len(block_ids),
        "inference_status": (
            "bootstrap_intervals_available"
            if len(block_ids) >= 2
            else "descriptive_only_insufficient_replication"
        ),
        "task_generalization_status": (
            "task_bootstrap_intervals_available"
            if len({block[0] for block in block_ids}) >= 3
            else "task_generalization_not_estimated_requires_3_tasks"
        ),
        "design": {
            "randomization_unit": "arm_order_within_replicate_block",
            "model_calls": "independent",
            "paired_model_seeds": False,
            "common_random_numbers": False,
        },
        "execution_budget_audit": execution_budget_audit,
        "raw_arm_summaries": {
            arm: _summary(arm_values[arm]) for arm in analysis_arms
        },
        "block_adjusted_model": {
            "formula": f"{metric_field} ~ arm + task:framework:replicate_block",
            "reference_arm": "NATIVE",
            "estimation": "complete-block fixed-effect contrasts",
        },
        "block_adjusted_contrasts": block_contrasts,
        "component_contrasts": component_contrasts,
        "independent_arm_sensitivity": independent_sensitivity,
        "bootstrap_seed": bootstrap_seed,
    }


def analyze_egab_lite_trajectory_results(
    rows: Iterable[dict[str, Any]],
    *,
    metric_field: str,
    metric_direction: str,
    round_field: str = "round",
    bootstrap_samples: int = 10_000,
    bootstrap_seed: int = 20260731,
    require_fixed_execution_budget: bool = True,
) -> dict[str, object]:
    """Aggregate complete per-round trajectories into the preregistered outcomes."""
    if not isinstance(round_field, str) or not round_field.strip():
        raise ValueError("round_field must be non-empty")
    cells: dict[tuple[str, str, str, str], dict[int, dict[str, Any]]] = defaultdict(dict)
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("trajectory rows must be objects")
        arm = str(row.get("arm") or "")
        if arm not in LITE_ARMS:
            raise ValueError(f"unknown EGAB-Lite arm: {arm}")
        key = (
            str(row.get("task_id") or ""),
            str(row.get("framework") or ""),
            str(row.get("replicate_id") or ""),
            arm,
        )
        if not all(key):
            raise ValueError(
                "trajectory rows require task_id, framework, replicate_id, and arm"
            )
        round_index = row.get(round_field)
        if type(round_index) is not int or round_index < 1:
            raise ValueError("trajectory round values must be positive integers")
        if round_index in cells[key]:
            raise ValueError(f"duplicate trajectory round: {key}/{round_index}")
        cells[key][round_index] = row
    if not cells:
        raise ValueError("no EGAB-Lite trajectory rows were supplied")

    aggregated: list[dict[str, Any]] = []
    round_counts: set[int] = set()
    for key, rounds in sorted(cells.items()):
        ordered_rounds = sorted(rounds)
        if ordered_rounds != list(range(1, ordered_rounds[-1] + 1)):
            raise ValueError(f"trajectory rounds must be contiguous from one: {key}")
        round_counts.add(len(ordered_rounds))
        values: list[float] = []
        invocations = 0
        repair_attempted = False
        budget_available = True
        for round_index in ordered_rounds:
            row = rounds[round_index]
            value = row.get(metric_field)
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(float(value))
            ):
                raise ValueError(
                    f"trajectory row has invalid metric {metric_field}: {key}"
                )
            values.append(float(value))
            has_invocations = "model_invocations" in row
            has_repair = "metric_blind_repair_attempted" in row
            if has_invocations != has_repair:
                raise ValueError("execution-budget fields must be supplied together")
            if not has_invocations:
                budget_available = False
                continue
            call_count = row["model_invocations"]
            repaired = row["metric_blind_repair_attempted"]
            if type(call_count) is not int or call_count < 0:
                raise ValueError("model_invocations must be a non-negative integer")
            if type(repaired) is not bool:
                raise ValueError("metric_blind_repair_attempted must be boolean")
            invocations += call_count
            repair_attempted = repair_attempted or repaired
        if not budget_available and any(
            "model_invocations" in row for row in rounds.values()
        ):
            raise ValueError(
                "execution-budget fields must be supplied for every trajectory round"
            )
        if metric_direction == "increase":
            best_so_far = [max(values[: index + 1]) for index in range(len(values))]
        elif metric_direction == "decrease":
            best_so_far = [min(values[: index + 1]) for index in range(len(values))]
        else:
            raise ValueError("metric_direction must be increase or decrease")
        task_id, framework, replicate_id, arm = key
        summary: dict[str, Any] = {
            "task_id": task_id,
            "framework": framework,
            "replicate_id": replicate_id,
            "arm": arm,
            "round1_quality": values[0],
            "best_so_far_area": statistics.fmean(best_so_far),
            "final_endpoint": best_so_far[-1],
        }
        if budget_available:
            summary.update(
                {
                    "model_invocations": invocations,
                    "metric_blind_repair_attempted": repair_attempted,
                }
            )
        aggregated.append(summary)
    if len(round_counts) != 1:
        raise ValueError("all EGAB-Lite cells must have the same round count")

    analyses = {
        outcome: analyze_egab_lite_results(
            aggregated,
            metric_field=outcome,
            metric_direction=metric_direction,
            bootstrap_samples=bootstrap_samples,
            bootstrap_seed=bootstrap_seed,
            require_fixed_execution_budget=require_fixed_execution_budget,
        )
        for outcome in ("round1_quality", "best_so_far_area", "final_endpoint")
    }
    return {
        "contract_version": LITE_TRAJECTORY_ANALYSIS_CONTRACT,
        "source_metric_field": metric_field,
        "metric_direction": metric_direction,
        "round_field": round_field,
        "round_count": next(iter(round_counts)),
        "cell_count": len(aggregated),
        "primary_outcomes": ["round1_quality", "best_so_far_area"],
        "secondary_outcomes": ["final_endpoint"],
        "outcome_analyses": analyses,
        "bootstrap_seed": bootstrap_seed,
    }


def _load_rows(path: Path) -> list[dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    rows = payload.get("rows") if isinstance(payload, dict) else payload
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError("analysis input must be a JSON list or an object with rows")
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--metric-field", required=True)
    parser.add_argument(
        "--round-field",
        help="analyze per-round rows and derive round-1, best-so-far area, and endpoint",
    )
    parser.add_argument(
        "--metric-direction", required=True, choices=("increase", "decrease")
    )
    parser.add_argument("--bootstrap-samples", type=int, default=10_000)
    parser.add_argument("--bootstrap-seed", type=int, default=20260731)
    parser.add_argument(
        "--diagnostic-allow-budget-variation",
        action="store_true",
        help="allow missing, unequal, or repair-augmented calls for diagnostics only",
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args(argv)
    inputs = _load_rows(args.input)
    common = {
        "metric_field": args.metric_field,
        "metric_direction": args.metric_direction,
        "bootstrap_samples": args.bootstrap_samples,
        "bootstrap_seed": args.bootstrap_seed,
        "require_fixed_execution_budget": (
            not args.diagnostic_allow_budget_variation
        ),
    }
    report = (
        analyze_egab_lite_trajectory_results(
            inputs,
            round_field=args.round_field,
            **common,
        )
        if args.round_field
        else analyze_egab_lite_results(inputs, **common)
    )
    if args.output is not None:
        atomic_write_json(args.output, report)
    print(json.dumps(report, ensure_ascii=True, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
