#!/usr/bin/env python3
"""Calibrate, select, and freeze a source-linked symbolic benchmark catalog."""

from __future__ import annotations

import argparse
import copy
import hashlib
import itertools
import json
import math
import statistics
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.external_symbolic_catalog import CATALOG_VERSION, validate_catalog_payload
from scripts.external_symbolic_executor import (
    MAX_COMPLEXITY,
    PublicFrame,
    _fit_family,
    ast_complexity,
    evaluate_expression,
    normalized_mse,
    prune_expression,
)
from scripts.symbolic_feature_library import MAX_FEATURES


CALIBRATION_VERSION = "egab.external_symbolic_calibration.v1"
SELECTION_VERSION = "egab.external_symbolic_selection.v1"
FAMILY_ORDER = (
    "linear",
    "polynomial",
    "product",
    "ratio",
    "rational",
    "exp_log",
    "trigonometric",
    "separable",
    "ode_polynomial",
)
WRONG_FAMILY_RULE_VERSION = "egab.external_symbolic_wrong_family.v1"


def preset(family: str, structure: str, transforms: list[str]) -> dict[str, Any]:
    return {
        "family": family,
        "structure": structure,
        "unary_transforms": transforms,
        "interactions": [],
        "max_terms": 8,
        "fit_constants": True,
    }


ORACLE_PRESETS = (
    preset("linear", "additive", ["identity"]),
    preset("polynomial", "additive", ["identity"]),
    preset("product", "multiplicative", ["identity"]),
    preset("ratio", "separable_ratio", ["identity"]),
    preset("rational", "separable_ratio", ["identity"]),
    preset("exp_log", "composed_unary", ["exp", "log", "sqrt"]),
    preset("trigonometric", "composed_unary", ["sin", "cos"]),
    preset("separable", "separable_product", ["sqrt", "log", "sin", "cos"]),
    preset("ode_polynomial", "low_order_dynamics", ["identity"]),
)


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def load_selection_config(path: Path) -> dict[str, Any]:
    payload = _load_json(path)
    if payload.get("contract_version") != SELECTION_VERSION:
        raise ValueError(f"selection config must use {SELECTION_VERSION}")
    required = {"source_commit", "seed", "target_counts", "sampling", "limits", "runtime_seconds", "calibration", "balance"}
    missing = sorted(required - set(payload))
    if missing:
        raise ValueError("selection config missing fields: " + ", ".join(missing))
    if sum(payload["target_counts"][name] for name in ["development", "evaluation"]) != 42:
        raise ValueError("selection config must request exactly 42 problems")
    if int(payload["limits"]["max_features"]) != MAX_FEATURES:
        raise ValueError(f"selection max_features must match executor cap {MAX_FEATURES}")
    if int(payload["limits"]["max_ast_complexity"]) != MAX_COMPLEXITY:
        raise ValueError(f"selection max_ast_complexity must match executor cap {MAX_COMPLEXITY}")
    return payload


def _derived_seed(seed: int, problem_id: str, split: str) -> int:
    digest = hashlib.sha256(f"{CALIBRATION_VERSION}:{seed}:{problem_id}:{split}:inputs".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big")


def _sample_inputs(candidate: dict[str, Any], split: str, count: int, seed: int) -> np.ndarray:
    variables = [row["canonical_name"] for row in candidate["variables"]]
    domains = candidate["sampling"]["domains"][split]
    rng = np.random.default_rng(_derived_seed(seed, candidate["problem_id"], split))
    return np.column_stack(
        [rng.uniform(float(domains[name][0]), float(domains[name][1]), size=count) for name in variables]
    )


def _frame(prefix: str, variables: list[str], inputs: np.ndarray, labels: np.ndarray) -> PublicFrame:
    return PublicFrame(
        row_ids=[f"{prefix}{index:04d}" for index in range(len(inputs))],
        variables=variables,
        inputs=inputs,
        labels=labels,
    )


def _family_preference(candidate: dict[str, Any]) -> dict[str, int]:
    source_family = candidate["source"]["family"]
    operators = set(candidate.get("source_tags", {}).get("operators", []))
    if source_family == "strogatz":
        if operators & {"sin", "cos"}:
            ordered = ["separable", "trigonometric", "ode_polynomial", "rational", "ratio"]
        elif "divide" in operators:
            ordered = ["rational", "ratio", "separable", "ode_polynomial", "polynomial"]
        else:
            ordered = ["ode_polynomial", "polynomial", "product", "separable", "ratio"]
        ordered.extend(["exp_log", "trigonometric", "linear"])
    elif operators & {"sin", "cos"}:
        ordered = ["trigonometric", "separable", "exp_log", "ratio", "rational", "product", "polynomial"]
    elif operators & {"exp", "log", "sqrt"}:
        ordered = ["exp_log", "separable", "rational", "ratio", "product", "polynomial", "trigonometric"]
    elif "divide" in operators:
        ordered = ["ratio", "rational", "separable", "product", "polynomial", "exp_log", "trigonometric"]
    elif operators & {"multiply", "power"}:
        ordered = ["product", "polynomial", "separable", "ratio", "rational", "exp_log", "trigonometric"]
    else:
        ordered = ["linear", "polynomial", "product", "separable", "ratio", "rational", "exp_log", "trigonometric"]
    ordered = list(dict.fromkeys(ordered))
    ordered.extend(family for family in FAMILY_ORDER if family not in ordered)
    return {family: index for index, family in enumerate(ordered)}


def _predeclared_wrong_family(candidate: dict[str, Any], oracle_family: str) -> tuple[str, str]:
    operators = set(candidate.get("source_tags", {}).get("operators", []))
    if candidate["source"]["family"] == "strogatz":
        preferred = "linear"
        rule = "dynamics_to_linear"
    elif operators & {"sin", "cos", "exp", "log", "sqrt"}:
        preferred = "polynomial"
        rule = "composed_to_polynomial"
    elif "divide" in operators:
        preferred = "polynomial"
        rule = "division_to_polynomial"
    elif operators & {"multiply", "power"}:
        preferred = "linear"
        rule = "nonlinear_algebraic_to_linear"
    else:
        preferred = "trigonometric"
        rule = "additive_to_trigonometric"
    if preferred == oracle_family:
        preferred = "trigonometric" if oracle_family != "trigonometric" else "linear"
        rule += "_oracle_collision_fallback"
    return preferred, f"{WRONG_FAMILY_RULE_VERSION}:{rule}"


def _calibrate_candidate(candidate: dict[str, Any], config: dict[str, Any], seed: int) -> dict[str, Any]:
    variables = [row["canonical_name"] for row in candidate["variables"]]
    expression = candidate["equation"]["canonical"]
    sampling = config["sampling"]
    train_inputs = _sample_inputs(candidate, "train", int(sampling["train_rows"]), seed)
    validation_inputs = _sample_inputs(candidate, "validation", int(sampling["validation_rows"]), seed)
    hidden_inputs = _sample_inputs(candidate, "hidden", int(sampling["hidden_rows"]), seed)
    train_labels = evaluate_expression(expression, variables, train_inputs)
    validation_labels = evaluate_expression(expression, variables, validation_inputs)
    hidden_labels = evaluate_expression(expression, variables, hidden_inputs)
    train = _frame("t", variables, train_inputs, train_labels)
    validation = _frame("v", variables, validation_inputs, validation_labels)
    threshold = float(config["calibration"]["solve_nmse_max"])
    complexity_limit = int(config["limits"]["max_ast_complexity"])
    results: list[dict[str, Any]] = []
    candidate_started = time.perf_counter()

    def evaluate_preset(preset_row: dict[str, Any], max_terms: int) -> dict[str, Any]:
        row = copy.deepcopy(preset_row)
        row["max_terms"] = max_terms
        started = time.perf_counter()
        try:
            fitted_expression, validation_nmse = _fit_family(train, validation, row, str(row["family"]))
            pruned = prune_expression(fitted_expression, MAX_COMPLEXITY)
            hidden_predictions = evaluate_expression(pruned.expression, variables, hidden_inputs)
            hidden_nmse = normalized_mse(hidden_labels, hidden_predictions)
            complexity = ast_complexity(pruned.expression)
            error = ""
        except (ValueError, TypeError, OverflowError, np.linalg.LinAlgError) as exception:
            fitted_expression = "0"
            validation_nmse = 1_000_000.0
            hidden_nmse = 1_000_000.0
            complexity = 1
            error = type(exception).__name__
        runtime = time.perf_counter() - started
        return {
            "family": row["family"],
            "expression": fitted_expression,
            "validation_nmse": float(validation_nmse),
            "hidden_nmse": float(hidden_nmse),
            "complexity": int(complexity),
            "runtime_seconds": runtime,
            "solved": hidden_nmse <= threshold and complexity <= complexity_limit,
            "error": error,
        }

    for preset_row in ORACLE_PRESETS:
        results.append(evaluate_preset(preset_row, int(config["limits"]["max_terms"])))
    generic_fallback = evaluate_preset(preset("polynomial", "additive", ["identity"]), 3)
    solved = [result for result in results if result["solved"]]
    preference = _family_preference(candidate)
    oracle = min(
        solved,
        key=lambda result: (
            preference.get(str(result["family"]), len(preference)),
            result["complexity"],
            result["hidden_nmse"],
            result["family"],
        ),
    ) if solved else None
    wrong_family, wrong_rule = _predeclared_wrong_family(candidate, str(oracle["family"])) if oracle else ("linear", "")
    wrong = next((result for result in results if result["family"] == wrong_family), None)
    output = copy.deepcopy(candidate)
    output["family_results"] = results
    output["oracle"] = oracle
    output["plausible_wrong_family"] = wrong
    output["plausible_wrong_family_rule"] = wrong_rule
    output["generic_fallback"] = generic_fallback
    output["calibration_runtime_seconds"] = time.perf_counter() - candidate_started
    return output


def _candidate_contract_exclusion(candidate: dict[str, Any], config: dict[str, Any]) -> str | None:
    limits = config["limits"]
    if len(candidate.get("variables", [])) > int(limits["max_variables"]):
        return "too_many_variables"
    try:
        complexity = ast_complexity(candidate["equation"]["canonical"])
    except (KeyError, TypeError, ValueError):
        return "invalid_canonical_expression"
    if complexity > int(limits["max_ast_complexity"]):
        return "ast_complexity_exceeded"
    sampling = candidate.get("sampling", {})
    expected_rows = {
        "train": int(config["sampling"]["train_rows"]),
        "validation": int(config["sampling"]["validation_rows"]),
        "hidden": int(config["sampling"]["hidden_rows"]),
    }
    if sampling.get("row_counts") != expected_rows:
        return "sampling_row_contract_mismatch"
    if float(sampling.get("target_noise", -1.0)) != float(config["sampling"]["target_noise"]):
        return "target_noise_contract_mismatch"
    if float(sampling.get("train_domain_fraction", -1.0)) != 0.6:
        return "train_domain_contract_mismatch"
    if float(sampling.get("validation_domain_fraction", -1.0)) != 0.8:
        return "validation_domain_contract_mismatch"
    return None


def _exclusion(candidate: dict[str, Any], reason: str) -> dict[str, Any]:
    return {
        "problem_id": candidate.get("problem_id", ""),
        "dataset_name": candidate.get("source", {}).get("dataset_name", ""),
        "reason": reason,
    }


def calibrate_candidates(
    source_audit: Path | dict[str, Any],
    work_root: Path,
    *,
    seed: int,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    source = _load_json(source_audit) if isinstance(source_audit, Path) else copy.deepcopy(source_audit)
    if source.get("contract_version") != "egab.external_symbolic_source_audit.v1":
        raise ValueError("invalid source audit contract")
    if config is None:
        config = load_selection_config(Path(__file__).parents[1] / "configs" / "external_symbolic_catalog_selection.json")
    work_root.mkdir(parents=True, exist_ok=True)
    calibrated: list[dict[str, Any]] = []
    excluded = list(source.get("excluded", []))
    for candidate in source.get("candidates", []):
        contract_reason = _candidate_contract_exclusion(candidate, config)
        if contract_reason:
            excluded.append(_exclusion(candidate, contract_reason))
            continue
        try:
            result = _calibrate_candidate(candidate, config, seed)
        except (KeyError, ValueError, TypeError, OverflowError, np.linalg.LinAlgError) as exception:
            excluded.append(_exclusion(candidate, f"calibration_error:{type(exception).__name__}"))
            continue
        if result["oracle"] is None:
            excluded.append(_exclusion(candidate, "oracle_unsolved"))
        elif result["calibration_runtime_seconds"] > float(config["runtime_seconds"]["problem_max"]):
            excluded.append(_exclusion(candidate, "problem_runtime_exceeded"))
        else:
            calibrated.append(result)
        problem_path = work_root / f"{candidate['problem_id']}.json"
        problem_path.write_text(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {
        "contract_version": CALIBRATION_VERSION,
        "source_commit": source["source_commit"],
        "seed": seed,
        "candidate_count": len(calibrated),
        "excluded_count": len(excluded),
        "candidates": calibrated,
        "excluded": excluded,
    }


def _stable_key(row: dict[str, Any], seed: int) -> str:
    return hashlib.sha256(f"{seed}:{row['problem_id']}".encode("utf-8")).hexdigest()


def _deduplicated_eligible(calibration: dict[str, Any]) -> list[dict[str, Any]]:
    eligible: list[dict[str, Any]] = []
    expression_hashes: set[str] = set()
    behavior_hashes: set[str] = set()
    for row in sorted(calibration.get("candidates", []), key=lambda item: item["problem_id"]):
        oracle = row.get("oracle")
        wrong = row.get("plausible_wrong_family")
        if not isinstance(oracle, dict) or not oracle.get("solved"):
            continue
        if not isinstance(wrong, dict):
            continue
        expression_digest = row["hashes"]["expression_sha256"]
        behavior_digest = row["hashes"]["behavior_sha256"]
        if expression_digest in expression_hashes or behavior_digest in behavior_hashes:
            continue
        expression_hashes.add(expression_digest)
        behavior_hashes.add(behavior_digest)
        eligible.append(copy.deepcopy(row))
    return eligible


def _balanced_pick(pool: list[dict[str, Any]], count: int, seed: int, initial: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    selected = list(initial or [])
    candidates = list(pool)
    while len(selected) < count and candidates:
        family_counts = Counter(row["oracle"]["family"] for row in selected)
        chosen = min(
            candidates,
            key=lambda row: (
                family_counts[row["oracle"]["family"]],
                row["oracle"]["complexity"],
                _stable_key(row, seed),
            ),
        )
        selected.append(chosen)
        candidates.remove(chosen)
    return selected


def _composition_objective(rows: list[dict[str, Any]], config: dict[str, Any], seed: int) -> tuple[Any, ...]:
    count = len(rows)
    gate = config["calibration"]
    runtime_gate = config["runtime_seconds"]
    family_counts = {
        family: sum(
            next(result for result in row["family_results"] if result["family"] == family)["solved"]
            for row in rows
        )
        for family in FAMILY_ORDER
    }
    generic_rate = sum(row["generic_fallback"]["solved"] for row in rows) / count
    fixed_rate = max(family_counts.values()) / count
    discrimination_rate = sum(not row["plausible_wrong_family"]["solved"] for row in rows) / count
    oracle_counts = Counter(row["oracle"]["family"] for row in rows)
    represented = sum(
        amount >= int(gate["minimum_problems_per_oracle_family"])
        for amount in oracle_counts.values()
    )
    runtimes = [float(row["calibration_runtime_seconds"]) for row in rows]
    violations = [
        max(int(gate["minimum_oracle_families"]) - represented, 0) / int(gate["minimum_oracle_families"]),
        max(float(gate["generic_fallback_solved_rate_min"]) - generic_rate, 0.0),
        max(generic_rate - float(gate["generic_fallback_solved_rate_max"]), 0.0),
        max(fixed_rate - float(gate["single_fixed_family_solved_rate_max"]), 0.0),
        max(float(gate["family_discriminative_rate_min"]) - discrimination_rate, 0.0),
        max(sum(runtimes) - float(runtime_gate["all_42_max"]), 0.0) / float(runtime_gate["all_42_max"]),
        max(statistics.median(runtimes) - float(runtime_gate["problem_median_max"]), 0.0) / float(runtime_gate["problem_median_max"]),
        max(max(runtimes) - float(runtime_gate["problem_max"]), 0.0) / float(runtime_gate["problem_max"]),
    ]
    stable_identity = hashlib.sha256(
        ":".join(sorted(_stable_key(row, seed) for row in rows)).encode("utf-8")
    ).hexdigest()
    return (
        sum(value > 0 for value in violations),
        sum(violations),
        fixed_rate,
        sum(runtimes),
        max(oracle_counts.values()),
        stable_identity,
    )


def _select_composition(
    fixed_rows: list[dict[str, Any]],
    pool: list[dict[str, Any]],
    total_count: int,
    config: dict[str, Any],
    seed: int,
) -> list[dict[str, Any]]:
    needed = total_count - len(fixed_rows)
    if needed < 0 or len(pool) < needed:
        return list(fixed_rows)
    selected = _balanced_pick(pool, total_count, seed, initial=fixed_rows)
    fixed_ids = {row["problem_id"] for row in fixed_rows}
    reserves = [row for row in pool if row["problem_id"] not in {item["problem_id"] for item in selected}]
    while reserves:
        current_objective = _composition_objective(selected, config, seed)
        best_objective = current_objective
        best_swap: tuple[int, int] | None = None
        for selected_index, reserve_index in itertools.product(range(len(selected)), range(len(reserves))):
            if selected[selected_index]["problem_id"] in fixed_ids:
                continue
            candidate = list(selected)
            candidate[selected_index] = reserves[reserve_index]
            candidate_objective = _composition_objective(candidate, config, seed)
            if candidate_objective < best_objective:
                best_objective = candidate_objective
                best_swap = selected_index, reserve_index
        if best_swap is None:
            break
        selected_index, reserve_index = best_swap
        selected[selected_index], reserves[reserve_index] = reserves[reserve_index], selected[selected_index]
    return selected


def _largest_remainder_targets(values: list[Any], count: int) -> dict[Any, int]:
    totals = Counter(values)
    total = len(values)
    exact = {value: amount * count / total for value, amount in totals.items()}
    targets = {value: math.floor(number) for value, number in exact.items()}
    remaining = count - sum(targets.values())
    for value in sorted(totals, key=lambda item: (-(exact[item] - targets[item]), str(item)))[:remaining]:
        targets[value] += 1
    return targets


def _assign_splits(rows: list[dict[str, Any]], development_count: int, seed: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    dimensions = {
        "source": lambda row: row["source"]["family"],
        "oracle": lambda row: row["oracle"]["family"],
        "difficulty": lambda row: "anchor" if row["generic_fallback"]["solved"] else "discriminative",
        "variables": lambda row: len(row["variables"]),
    }
    targets = {
        name: _largest_remainder_targets([getter(row) for row in rows], development_count)
        for name, getter in dimensions.items()
    }
    current = {name: Counter() for name in dimensions}
    remaining = list(rows)
    development: list[dict[str, Any]] = []
    while len(development) < development_count:
        def score(row: dict[str, Any]) -> tuple[float, str]:
            unmet = 0.0
            for name, getter in dimensions.items():
                value = getter(row)
                unmet += max(targets[name].get(value, 0) - current[name][value], 0)
            return (-unmet, _stable_key(row, seed + 1))

        chosen = min(remaining, key=score)
        development.append(chosen)
        remaining.remove(chosen)
        for name, getter in dimensions.items():
            current[name][getter(chosen)] += 1

    def objective(dev: list[dict[str, Any]], evaluation: list[dict[str, Any]]) -> tuple[Any, ...]:
        gaps = [
            _balance_gap(dev, evaluation, getter)
            for getter in dimensions.values()
        ]
        identity = tuple(sorted(_stable_key(row, seed + 2) for row in dev))
        return max(gaps, default=0.0), sum(gaps), identity

    evaluation = remaining
    while True:
        current_objective = objective(development, evaluation)
        best_objective = current_objective
        best_swap: tuple[int, int] | None = None
        for dev_index, eval_index in itertools.product(range(len(development)), range(len(evaluation))):
            candidate_development = list(development)
            candidate_evaluation = list(evaluation)
            candidate_development[dev_index], candidate_evaluation[eval_index] = (
                candidate_evaluation[eval_index],
                candidate_development[dev_index],
            )
            candidate_objective = objective(candidate_development, candidate_evaluation)
            if candidate_objective < best_objective:
                best_objective = candidate_objective
                best_swap = dev_index, eval_index
        if best_swap is None:
            break
        dev_index, eval_index = best_swap
        development[dev_index], evaluation[eval_index] = evaluation[eval_index], development[dev_index]
    return development, evaluation


def _balance_gap(development: list[dict[str, Any]], evaluation: list[dict[str, Any]], getter: Any) -> float:
    dev_counts = Counter(getter(row) for row in development)
    eval_counts = Counter(getter(row) for row in evaluation)
    values = set(dev_counts) | set(eval_counts)
    return max(
        (abs(dev_counts[value] / len(development) - eval_counts[value] / len(evaluation)) * 100 for value in values),
        default=0.0,
    )


def _selection_metrics(rows: list[dict[str, Any]], development: list[dict[str, Any]], evaluation: list[dict[str, Any]]) -> dict[str, Any]:
    family_rates = {
        family: sum(
            next(result for result in row["family_results"] if result["family"] == family)["solved"] for row in rows
        ) / len(rows)
        for family in FAMILY_ORDER
    }
    return {
        "selected_count": len(rows),
        "source_family_counts": dict(sorted(Counter(row["source"]["family"] for row in rows).items())),
        "generic_fallback_solved_rate": sum(row["generic_fallback"]["solved"] for row in rows) / len(rows),
        "maximum_fixed_family_solved_rate": max(family_rates.values()),
        "fixed_family_solved_rates": family_rates,
        "oracle_family_counts": dict(sorted(Counter(row["oracle"]["family"] for row in rows).items())),
        "family_discriminative_rate": sum(not row["plausible_wrong_family"]["solved"] for row in rows) / len(rows),
        "total_runtime_seconds": sum(float(row["calibration_runtime_seconds"]) for row in rows),
        "median_problem_runtime_seconds": statistics.median(float(row["calibration_runtime_seconds"]) for row in rows),
        "maximum_problem_runtime_seconds": max(float(row["calibration_runtime_seconds"]) for row in rows),
        "balance_gaps": {
            "source_family": _balance_gap(development, evaluation, lambda row: row["source"]["family"]),
            "oracle_family": _balance_gap(development, evaluation, lambda row: row["oracle"]["family"]),
            "difficulty": _balance_gap(
                development,
                evaluation,
                lambda row: "anchor" if row["generic_fallback"]["solved"] else "discriminative",
            ),
            "variable_count": _balance_gap(development, evaluation, lambda row: len(row["variables"])),
        },
    }


def _selection_gates(
    metrics: dict[str, Any],
    config: dict[str, Any],
    rows: list[dict[str, Any]],
    development: list[dict[str, Any]],
    evaluation: list[dict[str, Any]],
) -> dict[str, bool]:
    gate = config["calibration"]
    oracle_counts = metrics["oracle_family_counts"]
    represented = sum(count >= int(gate["minimum_problems_per_oracle_family"]) for count in oracle_counts.values())
    runtime = config["runtime_seconds"]
    maximum_gap = float(config["balance"]["maximum_split_percentage_point_gap"])
    target = config["target_counts"]
    source_counts = metrics["source_family_counts"]
    replacement_count = max(0, int(target["strogatz"]) - source_counts.get("strogatz", 0))
    expression_hashes = [row["hashes"]["expression_sha256"] for row in rows]
    behavior_hashes = [row["hashes"]["behavior_sha256"] for row in rows]
    finite_metrics = all(
        math.isfinite(float(result[key]))
        for row in rows
        for result in row["family_results"]
        for key in ["validation_nmse", "hidden_nmse", "runtime_seconds"]
    )
    return {
        "exact_problem_count": len(rows) == int(target["development"]) + int(target["evaluation"]),
        "exact_split_counts": len(development) == int(target["development"]) and len(evaluation) == int(target["evaluation"]),
        "source_mix": (
            source_counts.get("strogatz", 0) <= int(target["strogatz"])
            and source_counts.get("feynman", 0) == int(target["feynman"]) + replacement_count
            and set(source_counts) <= {"feynman", "strogatz"}
        ),
        "all_oracles_solved": all(row["oracle"]["solved"] for row in rows),
        "generic_fallback_interval": (
            float(gate["generic_fallback_solved_rate_min"])
            <= metrics["generic_fallback_solved_rate"]
            <= float(gate["generic_fallback_solved_rate_max"])
        ),
        "fixed_family_ceiling": metrics["maximum_fixed_family_solved_rate"] <= float(gate["single_fixed_family_solved_rate_max"]),
        "oracle_family_representation": represented >= int(gate["minimum_oracle_families"]),
        "family_discrimination": metrics["family_discriminative_rate"] >= float(gate["family_discriminative_rate_min"]),
        "runtime_total": metrics["total_runtime_seconds"] <= float(runtime["all_42_max"]),
        "runtime_median": metrics["median_problem_runtime_seconds"] <= float(runtime["problem_median_max"]),
        "runtime_maximum": metrics["maximum_problem_runtime_seconds"] <= float(runtime["problem_max"]),
        "split_balance": all(gap <= maximum_gap for gap in metrics["balance_gaps"].values()),
        "unique_expression_hashes": len(expression_hashes) == len(set(expression_hashes)),
        "unique_behavior_hashes": len(behavior_hashes) == len(set(behavior_hashes)),
        "finite_calibration_metrics": finite_metrics,
    }


def _assert_selection_gates(
    metrics: dict[str, Any],
    config: dict[str, Any],
    rows: list[dict[str, Any]],
    development: list[dict[str, Any]],
    evaluation: list[dict[str, Any]],
) -> dict[str, bool]:
    gates = _selection_gates(metrics, config, rows, development, evaluation)
    if not gates["oracle_family_representation"]:
        raise ValueError("selection must contain at least four executor families with five problems each")
    if not gates["generic_fallback_interval"]:
        raise ValueError("generic fallback solved rate is outside the frozen interval")
    if not gates["fixed_family_ceiling"]:
        raise ValueError("one fixed family exceeds the solved-rate ceiling")
    if not gates["family_discrimination"]:
        raise ValueError("family-discriminative rate is below the frozen minimum")
    if not gates["runtime_total"]:
        raise ValueError("total calibration runtime exceeds the frozen maximum")
    if not gates["runtime_median"]:
        raise ValueError("median problem runtime exceeds the frozen maximum")
    if not gates["runtime_maximum"]:
        raise ValueError("problem runtime exceeds the frozen maximum")
    if not gates["split_balance"]:
        raise ValueError("development/evaluation balance exceeds the frozen percentage-point gap")
    remaining = [name for name, passed in gates.items() if not passed]
    if remaining:
        raise ValueError("selection failed frozen gates: " + ", ".join(remaining))
    return gates


def _catalog_problem(row: dict[str, Any], split: str) -> dict[str, Any]:
    difficulty = "anchor" if row["generic_fallback"]["solved"] else "discriminative"
    return {
        "problem_id": row["problem_id"],
        "split": split,
        "source": copy.deepcopy(row["source"]),
        "license": copy.deepcopy(row["license"]),
        "equation": copy.deepcopy(row["equation"]),
        "variables": copy.deepcopy(row["variables"]),
        "sampling": copy.deepcopy(row["sampling"]),
        "hashes": copy.deepcopy(row["hashes"]),
        "tags": {
            "source_family": row["source"]["family"],
            "executor_family": row["oracle"]["family"],
            "difficulty": difficulty,
            "operators": list(row["source_tags"]["operators"]),
            "variable_count": len(row["variables"]),
        },
        "oracle": {
            "strategy_id": f"oracle-{row['oracle']['family']}-v1",
            "family": row["oracle"]["family"],
            "calibration_status": "passed",
        },
    }


def select_catalog(calibration: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    if calibration.get("contract_version") != CALIBRATION_VERSION:
        raise ValueError("invalid calibration contract")
    if calibration.get("source_commit") != config["source_commit"]:
        raise ValueError("calibration source commit differs from selection config")
    eligible = _deduplicated_eligible(calibration)
    total_target = int(config["target_counts"]["development"]) + int(config["target_counts"]["evaluation"])
    strogatz_target = int(config["target_counts"]["strogatz"])
    strogatz = [row for row in eligible if row["source"]["family"] == "strogatz"]
    feynman = [row for row in eligible if row["source"]["family"] == "feynman"]
    selected_strogatz = _balanced_pick(strogatz, min(strogatz_target, len(strogatz)), int(config["seed"]))
    selected = _select_composition(
        selected_strogatz,
        feynman,
        total_target,
        config,
        int(config["seed"]),
    )
    if len(selected) != total_target:
        raise ValueError(f"insufficient unique eligible candidates: have {len(selected)}, need {total_target}")
    development, evaluation = _assign_splits(
        selected, int(config["target_counts"]["development"]), int(config["seed"])
    )
    metrics = _selection_metrics(selected, development, evaluation)
    _assert_selection_gates(metrics, config, selected, development, evaluation)
    development_ids = {row["problem_id"] for row in development}
    problems = [
        _catalog_problem(row, "development" if row["problem_id"] in development_ids else "evaluation")
        for row in sorted(selected, key=lambda item: (item["problem_id"] not in development_ids, item["problem_id"]))
    ]
    catalog = {
        "catalog_version": CATALOG_VERSION,
        "source_repository": {
            "url": "https://github.com/EpistasisLab/pmlb",
            "commit": config["source_commit"],
            "license": "MIT",
            "license_url": f"https://github.com/EpistasisLab/pmlb/blob/{config['source_commit']}/LICENSE",
        },
        "selection": {
            "contract_version": SELECTION_VERSION,
            "seed": int(config["seed"]),
            "development_count": len(development),
            "evaluation_count": len(evaluation),
        },
        "problems": problems,
    }
    errors = validate_catalog_payload(catalog, require_production_counts=True)
    if errors:
        raise ValueError("selected catalog failed validation: " + "; ".join(errors))
    return catalog


def selection_audit(calibration: dict[str, Any], catalog: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    selected_ids = {row["problem_id"] for row in catalog["problems"]}
    selected = [row for row in calibration["candidates"] if row["problem_id"] in selected_ids]
    development_ids = {row["problem_id"] for row in catalog["problems"] if row["split"] == "development"}
    development = [row for row in selected if row["problem_id"] in development_ids]
    evaluation = [row for row in selected if row["problem_id"] not in development_ids]
    metrics = _selection_metrics(selected, development, evaluation)
    gates = _assert_selection_gates(metrics, config, selected, development, evaluation)
    split_summary = {
        "development_count": len(development),
        "evaluation_count": len(evaluation),
        "development_source_family_counts": dict(sorted(Counter(row["source"]["family"] for row in development).items())),
        "evaluation_source_family_counts": dict(sorted(Counter(row["source"]["family"] for row in evaluation).items())),
        "development_oracle_family_counts": dict(sorted(Counter(row["oracle"]["family"] for row in development).items())),
        "evaluation_oracle_family_counts": dict(sorted(Counter(row["oracle"]["family"] for row in evaluation).items())),
    }
    return {
        "contract_version": "egab.external_symbolic_selection_audit.v1",
        "status": "passed",
        "source_commit": config["source_commit"],
        "selected_problem_ids": sorted(selected_ids),
        "replacement_count": max(0, int(config["target_counts"]["strogatz"]) - sum(row["source"]["family"] == "strogatz" for row in selected)),
        "gates": gates,
        "split_summary": split_summary,
        "metrics": metrics,
        "exclusions": calibration.get("excluded", []),
    }


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-audit", type=Path, required=True)
    parser.add_argument("--selection-config", type=Path, required=True)
    parser.add_argument("--work-root", type=Path, required=True)
    parser.add_argument("--catalog-out", type=Path, required=True)
    parser.add_argument("--audit-out", type=Path, required=True)
    parser.add_argument("--manifest-out", type=Path, required=True)
    args = parser.parse_args(argv)
    config = load_selection_config(args.selection_config)
    calibration = calibrate_candidates(
        args.source_audit,
        args.work_root,
        seed=int(config["seed"]),
        config=config,
    )
    catalog = select_catalog(calibration, config)
    audit = selection_audit(calibration, catalog, config)
    _write_json(args.catalog_out, catalog)
    _write_json(args.audit_out, audit)
    manifest = {
        "contract_version": "egab.external_symbolic_source_manifest.v1",
        "source_audit_sha256": _sha256(args.source_audit),
        "selection_config_sha256": _sha256(args.selection_config),
        "catalog_sha256": _sha256(args.catalog_out),
        "selection_audit_sha256": _sha256(args.audit_out),
        "source_commit": config["source_commit"],
        "paper_urls": ["https://arxiv.org/abs/1905.11481", "https://doi.org/10.1016/j.engappai.2016.07.004"],
    }
    _write_json(args.manifest_out, manifest)
    print(json.dumps({"status": audit["status"], "catalog_out": str(args.catalog_out), "selected": len(catalog["problems"])}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
