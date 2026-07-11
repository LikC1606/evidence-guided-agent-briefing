#!/usr/bin/env python3
"""Analyze external symbolic runs with paired hierarchical inference."""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.audit_external_symbolic_run import _schema_errors


ROOT = Path(__file__).resolve().parents[1]
ROUNDS = (1, 2, 3, 4)
ARMS = ("NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF")
COMPLETED_STATUSES = {"complete", "invalid_strategy_fallback_scored"}


def solved_auc(problem_rows: list[dict[str, Any]], rounds: tuple[int, ...]) -> int:
    best = 0
    total = 0
    for round_index in rounds:
        solved = sum(
            bool(row["solved"]) for row in problem_rows if row.get("round") == round_index
        )
        best = max(best, solved)
        total += best
    return total


def solved_auc4(problem_rows: list[dict[str, Any]]) -> int:
    return solved_auc(problem_rows, ROUNDS)


def _mean(values: Iterable[float]) -> float | None:
    materialized = list(values)
    return float(statistics.fmean(materialized)) if materialized else None


def _median(values: Iterable[float]) -> float | None:
    materialized = list(values)
    return float(statistics.median(materialized)) if materialized else None


def _numeric(row: dict[str, Any], name: str) -> float | None:
    value = row.get(name)
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return float(value)
    return None


def _quantile(values: list[float], probability: float) -> float:
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = probability * (len(ordered) - 1)
    lower = math.floor(position)
    upper = math.ceil(position)
    if lower == upper:
        return ordered[lower]
    fraction = position - lower
    return ordered[lower] * (1 - fraction) + ordered[upper] * fraction


def _validate_and_index_rows(
    rows: list[dict[str, Any]],
    rounds: tuple[int, ...],
) -> tuple[list[dict[str, Any]], dict[tuple[str, int, str, int], list[dict[str, Any]]]]:
    analytic_rows: list[dict[str, Any]] = []
    cells: dict[tuple[str, int, str, int], list[dict[str, Any]]] = defaultdict(list)
    seen_units: set[tuple[str, int, str, str, int]] = set()
    for index, original in enumerate(rows):
        if not isinstance(original, dict):
            raise ValueError(f"analysis row {index} is not an object")
        row = dict(original)
        if "problem" not in row and isinstance(row.get("formula_id"), str):
            row["problem"] = row["formula_id"]
        framework = row.get("framework")
        repetition = row.get("repetition")
        arm = row.get("arm")
        round_index = row.get("round")
        if not isinstance(framework, str) or not framework:
            raise ValueError(f"analysis row {index} has invalid framework")
        if type(repetition) is not int or repetition < 0:
            raise ValueError(f"analysis row {index} has invalid repetition")
        if arm not in ARMS:
            raise ValueError(f"analysis row {index} has invalid arm")
        if round_index not in rounds:
            raise ValueError(f"analysis row {index} has invalid round")
        cell_key = (framework, repetition, arm, round_index)
        cells[cell_key].append(row)
        problem = row.get("problem")
        if problem is None:
            continue
        if not isinstance(problem, str) or not problem:
            raise ValueError(f"analysis row {index} has invalid problem")
        if not isinstance(row.get("solved"), bool):
            raise ValueError(f"analysis row {index} has invalid solved flag")
        unit_key = (framework, repetition, problem, arm, round_index)
        if unit_key in seen_units:
            raise ValueError(f"duplicate analysis row: {unit_key}")
        seen_units.add(unit_key)
        analytic_rows.append(row)
    return analytic_rows, cells


def _cell_status(rows: list[dict[str, Any]]) -> str:
    statuses = [row.get("cell_status") for row in rows if isinstance(row.get("cell_status"), str)]
    if not statuses:
        return "complete" if any("problem" in row or "formula_id" in row for row in rows) else "unknown"
    return statuses[0] if len(set(statuses)) == 1 else "inconsistent_status"


def _build_units(
    analytic_rows: list[dict[str, Any]],
    rounds: tuple[int, ...],
) -> tuple[list[dict[str, Any]], int]:
    grouped: dict[tuple[str, int, str, str], list[dict[str, Any]]] = defaultdict(list)
    for row in analytic_rows:
        grouped[(row["framework"], row["repetition"], row["problem"], row["arm"])].append(row)
    units: list[dict[str, Any]] = []
    incomplete = 0
    for (framework, repetition, problem, arm), problem_rows in sorted(grouped.items()):
        if {row["round"] for row in problem_rows} != set(rounds):
            incomplete += 1
            continue
        final_row = next(row for row in problem_rows if row["round"] == rounds[-1])
        final_status = str(final_row.get("status", ""))
        invalid = bool(final_row.get("invalid", False)) or final_status in {
            "invalid_expression",
            "missing_candidate",
        }
        unit = {
            "framework": framework,
            "repetition": repetition,
            "problem": problem,
            "arm": arm,
            "auc": solved_auc(problem_rows, rounds),
            "final_solved": any(bool(row["solved"]) for row in problem_rows),
            "invalid": invalid,
            "complexity": _numeric(final_row, "complexity"),
            "hidden_nmse": _numeric(final_row, "hidden_nmse"),
        }
        if rounds == ROUNDS:
            unit["auc4"] = unit["auc"]
        units.append(unit)
    return units, incomplete


def _hierarchical_bootstrap(
    pairs: list[dict[str, Any]], samples: int, seed: int
) -> list[float]:
    if not pairs:
        return []
    grouped: dict[str, dict[int, list[float]]] = defaultdict(lambda: defaultdict(list))
    for pair in pairs:
        grouped[pair["framework"]][pair["repetition"]].append(float(pair["delta"]))
    rng = random.Random(seed)
    estimates: list[float] = []
    for _ in range(samples):
        sampled: list[float] = []
        for framework in sorted(grouped):
            repetitions = sorted(grouped[framework])
            for _ in repetitions:
                repetition = rng.choice(repetitions)
                problems = grouped[framework][repetition]
                sampled.extend(rng.choice(problems) for _ in problems)
        estimates.append(float(statistics.fmean(sampled)))
    return estimates


def _randomization_p_value(deltas: list[float], samples: int, seed: int) -> float | None:
    if not deltas:
        return None
    observed = abs(float(statistics.fmean(deltas)))
    rng = random.Random(seed)
    as_extreme = 0
    tolerance = 1e-12
    for _ in range(samples):
        randomized = statistics.fmean(
            value if rng.getrandbits(1) else -value for value in deltas
        )
        if abs(randomized) + tolerance >= observed:
            as_extreme += 1
    return (as_extreme + 1) / (samples + 1)


def _comparison(
    units: list[dict[str, Any]],
    control_arm: str,
    treatment_arm: str,
    bootstrap_samples: int,
    randomization_samples: int,
    seed: int,
    rounds: tuple[int, ...],
) -> dict[str, Any]:
    by_key: dict[tuple[str, int, str], dict[str, dict[str, Any]]] = defaultdict(dict)
    for unit in units:
        by_key[(unit["framework"], unit["repetition"], unit["problem"])][unit["arm"]] = unit
    pairs: list[dict[str, Any]] = []
    for (framework, repetition, problem), arm_rows in sorted(by_key.items()):
        if control_arm not in arm_rows or treatment_arm not in arm_rows:
            continue
        control = arm_rows[control_arm]
        treatment = arm_rows[treatment_arm]
        pairs.append(
            {
                "framework": framework,
                "repetition": repetition,
                "problem": problem,
                "control_auc": control["auc"],
                "treatment_auc": treatment["auc"],
                "delta": treatment["auc"] - control["auc"],
                "control_final_solved": control["final_solved"],
                "treatment_final_solved": treatment["final_solved"],
            }
        )
    deltas = [float(pair["delta"]) for pair in pairs]
    bootstrap = _hierarchical_bootstrap(pairs, bootstrap_samples, seed)
    ci: list[float | None] = (
        [_quantile(bootstrap, 0.025), _quantile(bootstrap, 0.975)]
        if bootstrap
        else [None, None]
    )
    framework_effects = []
    for framework in sorted({pair["framework"] for pair in pairs}):
        subset = [pair for pair in pairs if pair["framework"] == framework]
        subset_bootstrap = _hierarchical_bootstrap(
            subset, bootstrap_samples, seed + 1000 + len(framework_effects)
        )
        framework_effect = {
            "framework": framework,
            "paired_units": len(subset),
            "auc_delta": _mean(pair["delta"] for pair in subset),
            "bootstrap_ci95": [
                _quantile(subset_bootstrap, 0.025),
                _quantile(subset_bootstrap, 0.975),
            ],
        }
        if rounds == ROUNDS:
            framework_effect["auc4_delta"] = framework_effect["auc_delta"]
        framework_effects.append(framework_effect)
    result = {
        "metric": f"best_so_far_solved_count_auc{len(rounds)}",
        "control_arm": control_arm,
        "treatment_arm": treatment_arm,
        "paired_units": len(pairs),
        "control_auc_mean": _mean(pair["control_auc"] for pair in pairs),
        "treatment_auc_mean": _mean(pair["treatment_auc"] for pair in pairs),
        "auc_delta": _mean(deltas),
        "bootstrap_ci95": ci,
        "randomization_p_value": _randomization_p_value(
            deltas, randomization_samples, seed + 2000
        ),
        "control_final_solved_rate": _mean(
            float(pair["control_final_solved"]) for pair in pairs
        ),
        "treatment_final_solved_rate": _mean(
            float(pair["treatment_final_solved"]) for pair in pairs
        ),
        "final_solved_rate_delta": _mean(
            float(pair["treatment_final_solved"]) - float(pair["control_final_solved"])
            for pair in pairs
        ),
        "framework_effects": framework_effects,
    }
    if rounds == ROUNDS:
        result.update(
            {
                "control_auc4_mean": result["control_auc_mean"],
                "treatment_auc4_mean": result["treatment_auc_mean"],
                "auc4_delta": result["auc_delta"],
            }
        )
    return result


def _arm_summaries(
    units: list[dict[str, Any]], rounds: tuple[int, ...]
) -> dict[str, Any]:
    summaries: dict[str, Any] = {}
    for arm in ARMS:
        subset = [unit for unit in units if unit["arm"] == arm]
        summary = {
            "trajectory_count": len(subset),
            "mean_auc": _mean(unit["auc"] for unit in subset),
            "median_auc": _median(unit["auc"] for unit in subset),
            "final_solved_rate": _mean(float(unit["final_solved"]) for unit in subset),
            "invalid_count": sum(bool(unit["invalid"]) for unit in subset),
            "mean_complexity": _mean(
                unit["complexity"] for unit in subset if unit["complexity"] is not None
            ),
            "median_complexity": _median(
                unit["complexity"] for unit in subset if unit["complexity"] is not None
            ),
            "mean_hidden_nmse": _mean(
                unit["hidden_nmse"] for unit in subset if unit["hidden_nmse"] is not None
            ),
            "median_hidden_nmse": _median(
                unit["hidden_nmse"] for unit in subset if unit["hidden_nmse"] is not None
            ),
        }
        if rounds == ROUNDS:
            summary["mean_auc4"] = summary["mean_auc"]
            summary["median_auc4"] = summary["median_auc"]
        summaries[arm] = summary
    return summaries


def _first_numeric(rows: list[dict[str, Any]], names: list[str]) -> float | None:
    for row in rows:
        for name in names:
            value = _numeric(row, name)
            if value is not None:
                return value
        usage = row.get("usage")
        if isinstance(usage, dict):
            for name in names:
                value = usage.get(name)
                if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
                    return float(value)
    return None


def _cost_summary(
    cells: dict[tuple[str, int, str, int], list[dict[str, Any]]],
    arm_summaries: dict[str, Any],
    rounds: tuple[int, ...],
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for arm in ARMS:
        arm_cells = [rows for key, rows in cells.items() if key[2] == arm]
        input_tokens = [
            value
            for rows in arm_cells
            if (value := _first_numeric(rows, ["input_tokens"])) is not None
        ]
        output_tokens = [
            value
            for rows in arm_cells
            if (value := _first_numeric(rows, ["output_tokens"])) is not None
        ]
        wall_times = [
            value
            for rows in arm_cells
            if (value := _first_numeric(rows, ["wall_time_seconds"])) is not None
        ]
        token_totals = []
        for rows in arm_cells:
            input_value = _first_numeric(rows, ["input_tokens"])
            output_value = _first_numeric(rows, ["output_tokens"])
            if input_value is not None and output_value is not None:
                token_totals.append(input_value + output_value)
        mean_tokens = _mean(token_totals)
        mean_auc = arm_summaries[arm]["mean_auc"]
        summary = {
            "cells_with_token_metadata": len(token_totals),
            "total_input_tokens": sum(input_tokens) if input_tokens else None,
            "total_output_tokens": sum(output_tokens) if output_tokens else None,
            "total_wall_time_seconds": sum(wall_times) if wall_times else None,
            "mean_tokens_per_cell": mean_tokens,
            "auc_per_1000_tokens": (
                mean_auc * 1000 / mean_tokens
                if mean_auc is not None and mean_tokens is not None and mean_tokens > 0
                else None
            ),
        }
        if rounds == ROUNDS:
            summary["auc4_per_1000_tokens"] = summary["auc_per_1000_tokens"]
        result[arm] = summary
    return result


def _decision_trace_audits(
    cells: dict[tuple[str, int, str, int], list[dict[str, Any]]],
) -> dict[tuple[str, int, str, int], dict[str, Any]]:
    audits: dict[tuple[str, int, str, int], dict[str, Any]] = {}
    for key, rows in cells.items():
        candidates = [row.get("decision_trace") for row in rows if row.get("decision_trace") is not None]
        if not candidates:
            continue
        if not all(isinstance(candidate, dict) for candidate in candidates):
            raise ValueError(f"decision trace audit must be an object for cell {key}")
        canonical = {
            json.dumps(candidate, ensure_ascii=False, sort_keys=True)
            for candidate in candidates
        }
        if len(canonical) != 1:
            raise ValueError(f"inconsistent decision trace audits for cell {key}")
        audits[key] = dict(candidates[0])
    return audits


def _mechanism_metrics(
    cells: dict[tuple[str, int, str, int], list[dict[str, Any]]],
    units: list[dict[str, Any]],
    rounds: tuple[int, ...],
) -> dict[str, Any]:
    audits = _decision_trace_audits(cells)
    audit_values = list(audits.values())
    valid_count = sum(audit.get("trace_valid") is True for audit in audit_values)
    adoption_by_arm: dict[str, float | None] = {}
    for arm in ARMS:
        values = [
            float(audit["policy_adoption_rate"])
            for key, audit in audits.items()
            if key[2] == arm
            and isinstance(audit.get("policy_adoption_rate"), (int, float))
            and not isinstance(audit.get("policy_adoption_rate"), bool)
        ]
        adoption_by_arm[arm] = _mean(values)

    record_index: dict[tuple[str, int, str, str, int], dict[str, Any]] = {}
    verified_compliance: dict[tuple[str, int, str], list[bool]] = defaultdict(list)
    for (framework, repetition, arm, round_index), audit in audits.items():
        records = audit.get("decision_records")
        if not isinstance(records, list):
            continue
        for record in records:
            if not isinstance(record, dict) or not isinstance(record.get("unit_id"), str):
                continue
            unit_id = str(record["unit_id"])
            record_index[(framework, repetition, arm, unit_id, round_index)] = record
            if arm == "VERIFIED_POLICY_BRIEF":
                verified_compliance[(framework, repetition, unit_id)].append(
                    record.get("compliant") is True
                )

    changes: Counter[int] = Counter()
    trajectories: dict[tuple[str, int, str, str], list[tuple[int, object]]] = defaultdict(list)
    for (framework, repetition, arm, unit_id, round_index), record in record_index.items():
        trajectories[(framework, repetition, arm, unit_id)].append(
            (round_index, record.get("selected_route_id"))
        )
    for rows in trajectories.values():
        ordered = sorted(rows)
        for (previous_round, previous_route), (round_index, route) in zip(ordered, ordered[1:]):
            if round_index == previous_round + 1 and route != previous_route:
                changes[round_index] += 1

    units_by_key = {
        (unit["framework"], unit["repetition"], unit["problem"], unit["arm"]): unit
        for unit in units
    }
    strata: dict[str, list[float]] = {"compliant": [], "noncompliant": []}
    for (framework, repetition, problem), decisions in verified_compliance.items():
        control = units_by_key.get((framework, repetition, problem, "FREE_TEXT_BRIEF"))
        treatment = units_by_key.get(
            (framework, repetition, problem, "VERIFIED_POLICY_BRIEF")
        )
        if control is None or treatment is None:
            continue
        stratum = "compliant" if decisions and all(decisions) else "noncompliant"
        strata[stratum].append(float(treatment["auc"] - control["auc"]))

    checked_decisions = sum(int(audit.get("checked_decision_count", 0)) for audit in audit_values)
    exceptions = sum(int(audit.get("exception_count", 0)) for audit in audit_values)
    uncertainty = sum(
        int(audit.get("uncertainty_decision_count", 0)) for audit in audit_values
    )
    retained_uncertain = sum(
        int(audit.get("incumbent_retention_under_uncertainty_count", 0))
        for audit in audit_values
    )
    trace_failures = sum(
        audit.get("decision_trace_status") in {"missing", "invalid", "checker_error"}
        or audit.get("trace_valid") is not True
        for audit in audit_values
    )
    compliance_failures = sum(
        audit.get("decision_trace_status") == "noncompliant" for audit in audit_values
    )
    stratum_summaries = {
        name: {
            "paired_units": len(values),
            "mean_auc_delta": _mean(values),
        }
        for name, values in strata.items()
    }
    if rounds == ROUNDS:
        for summary in stratum_summaries.values():
            summary["mean_auc4_delta"] = summary["mean_auc_delta"]
    return {
        "audited_cell_count": len(audits),
        "valid_decision_trace_rate": valid_count / len(audits) if audits else 0.0,
        "policy_adoption_rate_by_arm": adoption_by_arm,
        "guard_violation_count": sum(
            int(audit.get("guard_violation_count", 0)) for audit in audit_values
        ),
        "unsupported_pivot_count": sum(
            int(audit.get("unsupported_pivot_count", 0)) for audit in audit_values
        ),
        "incumbent_retention_rate_under_uncertainty": (
            retained_uncertain / uncertainty if uncertainty else None
        ),
        "exception_rate": exceptions / checked_decisions if checked_decisions else 0.0,
        "route_decision_changes_by_round": {
            str(round_index): count for round_index, count in sorted(changes.items())
        },
        "endpoint_delta_by_verified_compliance": stratum_summaries,
        "trace_contract_failure_count": trace_failures,
        "compliance_violation_count": compliance_failures,
    }


def analyze_rows(
    rows: list[dict[str, Any]],
    *,
    bootstrap_samples: int = 10_000,
    randomization_samples: int = 10_000,
    seed: int = 20260711,
    expected_cells: int | None = None,
    rounds: tuple[int, ...] = ROUNDS,
) -> dict[str, Any]:
    if bootstrap_samples < 1 or randomization_samples < 1:
        raise ValueError("inference sample counts must be positive")
    rounds = tuple(rounds)
    if rounds != tuple(range(1, len(rounds) + 1)):
        raise ValueError("rounds must be contiguous and start at 1")
    analytic_rows, cells = _validate_and_index_rows(rows, rounds)
    units, incomplete_trajectories = _build_units(analytic_rows, rounds)
    statuses = {key: _cell_status(cell_rows) for key, cell_rows in cells.items()}
    completed_cells = sum(status in COMPLETED_STATUSES for status in statuses.values())
    observed_cells = len(cells)
    if expected_cells is None:
        expected_cells = observed_cells
    if expected_cells < observed_cells:
        raise ValueError("expected_cells cannot be smaller than observed cells")
    completion_rate = completed_cells / expected_cells if expected_cells else 0.0
    status_counts = dict(sorted(Counter(statuses.values()).items()))

    primary = _comparison(
        units,
        "FREE_TEXT_BRIEF",
        "VERIFIED_POLICY_BRIEF",
        bootstrap_samples,
        randomization_samples,
        seed,
        rounds,
    )
    supporting = _comparison(
        units,
        "NO_BRIEF",
        "VERIFIED_POLICY_BRIEF",
        bootstrap_samples,
        randomization_samples,
        seed + 10_000,
        rounds,
    )
    arm_summaries = _arm_summaries(units, rounds)
    cost = _cost_summary(cells, arm_summaries, rounds)
    mechanism = _mechanism_metrics(cells, units, rounds)
    hidden_violations = sum(
        status == "hidden_access_violation"
        or any(bool(row.get("hidden_access_violation")) for row in cell_rows)
        for key, cell_rows in cells.items()
        for status in [statuses[key]]
    )
    model_violations = sum(status == "model_contract_violation" for status in statuses.values())
    command_failures = sum(
        status not in COMPLETED_STATUSES
        and status not in {"planned", "running", "unknown"}
        for status in statuses.values()
    )
    ci = primary["bootstrap_ci95"]
    p_value = primary["randomization_p_value"]
    criteria = {
        "primary_ci_lower_above_zero": ci[0] is not None and ci[0] > 0,
        "primary_randomization_p_below_0_05": p_value is not None and p_value < 0.05,
        "completion_at_least_0_95": completion_rate >= 0.95,
        "zero_hidden_access_violations": hidden_violations == 0,
        "zero_model_contract_violations": model_violations == 0,
        "zero_decision_trace_contract_failures": mechanism[
            "trace_contract_failure_count"
        ]
        == 0,
        "zero_decision_compliance_violations": mechanism[
            "compliance_violation_count"
        ]
        == 0,
    }
    report = {
        "contract_version": "egab.symbolic_analysis.v1",
        "analysis_parameters": {
            "bootstrap_samples": bootstrap_samples,
            "randomization_samples": randomization_samples,
            "seed": seed,
            "rounds": list(rounds),
            "primary_metric": f"best_so_far_solved_count_auc{len(rounds)}",
            "primary_contrast": "VERIFIED_POLICY_BRIEF_minus_FREE_TEXT_BRIEF",
        },
        "completion": {
            "expected_cells": expected_cells,
            "observed_cells": observed_cells,
            "completed_cells": completed_cells,
            "missing_cells": expected_cells - completed_cells,
            "completion_rate": completion_rate,
            "status_counts": status_counts,
        },
        "trajectory_completion": {
            "complete_trajectories": len(units),
            "incomplete_trajectories": incomplete_trajectories,
        },
        "primary_comparison": primary,
        "supporting_comparison": supporting,
        "arm_summaries": arm_summaries,
        "cost": cost,
        "mechanism_metrics": mechanism,
        "failures": {
            "command_failures": command_failures,
            "hidden_access_violations": hidden_violations,
            "model_contract_violations": model_violations,
            "status_counts": status_counts,
        },
        "promotion_gate": {
            "passed": all(criteria.values()),
            "criteria": criteria,
            "failed_criteria": [name for name, passed in criteria.items() if not passed],
        },
        "claim_boundaries": [
            "The primary causal contrast is verified policy versus evidence-matched free text.",
            "Verified policy versus no brief is a supporting total-effect comparison.",
            f"Inference applies only to complete paired {len(rounds)}-round trajectories; missing cells are reported separately.",
            "A positive result does not establish transfer beyond the frozen symbolic task and framework versions.",
            "Decision compliance is a mechanism metric and cannot rescue worse endpoint performance.",
        ],
        "unit_count": len(units),
        "units": units,
    }
    return report


def _render_markdown(report: dict[str, Any]) -> str:
    primary = report["primary_comparison"]
    completion = report["completion"]
    cost = report["cost"]
    round_count = len(report["analysis_parameters"]["rounds"])
    stable = (
        f"Primary AUC{round_count} delta: `{primary['auc_delta']}`; 95% hierarchical bootstrap CI: "
        f"`{primary['bootstrap_ci95']}`; paired randomization p-value: "
        f"`{primary['randomization_p_value']}`."
        if primary["paired_units"]
        else "No complete primary arm pairs were available."
    )
    lines = [
        "# External Symbolic Experiment Analysis",
        "",
        "## Stable Support",
        "",
        stable,
        "",
        "## Mixed Findings",
        "",
        f"Framework-specific effects: `{primary['framework_effects']}`.",
        "",
        "## Failures and Completion",
        "",
        f"Completed `{completion['completed_cells']}` of `{completion['expected_cells']}` expected cells; "
        f"incomplete trajectories: `{report['trajectory_completion']['incomplete_trajectories']}`.",
        "",
        "## Cost",
        "",
        f"Cost-normalized summaries: `{cost}`.",
        "",
        "## Decision Mechanisms",
        "",
        f"Decision-trace and compliance summaries: `{report['mechanism_metrics']}`.",
        "",
        "## Claim Boundaries",
        "",
    ]
    lines.extend(f"- {item}" for item in report["claim_boundaries"])
    return "\n".join(lines) + "\n"


def write_analysis(
    rows: list[dict[str, Any]],
    output_dir: Path,
    **analysis_options: Any,
) -> dict[str, str]:
    output_dir = output_dir.expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    report = analyze_rows(rows, **analysis_options)
    schema = json.loads(
        (ROOT / "schemas" / "symbolic_analysis.schema.json").read_text(encoding="utf-8")
    )
    errors = _schema_errors(report, schema)
    if errors:
        raise ValueError("analysis schema validation failed: " + "; ".join(errors))
    report_path = output_dir / "symbolic_analysis.json"
    csv_path = output_dir / "symbolic_analysis_units.csv"
    markdown_path = output_dir / "symbolic_analysis.md"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    fieldnames = [
        "framework",
        "repetition",
        "problem",
        "arm",
        "auc",
        "final_solved",
        "invalid",
        "complexity",
        "hidden_nmse",
    ]
    if report["analysis_parameters"]["rounds"] == list(ROUNDS):
        fieldnames.insert(5, "auc4")
    with csv_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        writer.writerows(report["units"])
    markdown_path.write_text(_render_markdown(report), encoding="utf-8")
    return {
        "report_path": str(report_path),
        "units_csv_path": str(csv_path),
        "markdown_path": str(markdown_path),
    }


def _load_rows(path: Path) -> list[dict[str, Any]]:
    if path.suffix.lower() == ".json":
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        rows = payload.get("rows") if isinstance(payload, dict) else payload
        if not isinstance(rows, list):
            raise ValueError("analysis JSON must be a row list or contain a rows list")
        return rows
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    converted: list[dict[str, Any]] = []
    for row in rows:
        item: dict[str, Any] = dict(row)
        for name in ["repetition", "round", "input_tokens", "output_tokens", "return_code"]:
            if item.get(name) not in {None, ""}:
                item[name] = int(item[name])
        for name in ["complexity", "hidden_nmse", "wall_time_seconds"]:
            if item.get(name) not in {None, ""}:
                item[name] = float(item[name])
        for name in ["solved", "invalid", "hidden_access_violation"]:
            if item.get(name) not in {None, ""}:
                item[name] = str(item[name]).lower() in {"1", "true", "yes"}
        converted.append(item)
    return converted


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--bootstrap-samples", type=int, default=10_000)
    parser.add_argument("--randomization-samples", type=int, default=10_000)
    parser.add_argument("--seed", type=int, default=20260711)
    parser.add_argument("--expected-cells", type=int)
    parser.add_argument("--rounds", type=int, nargs="+", default=list(ROUNDS))
    args = parser.parse_args(argv)
    result = write_analysis(
        _load_rows(args.input),
        args.output_dir,
        bootstrap_samples=args.bootstrap_samples,
        randomization_samples=args.randomization_samples,
        seed=args.seed,
        expected_cells=args.expected_cells,
        rounds=tuple(args.rounds),
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
