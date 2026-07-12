#!/usr/bin/env python3
"""Compile a frozen reliability-weighted Gibbs prior over research routes."""

from __future__ import annotations

import copy
import math
import random


ACTIONABLE_ROLES = {"candidate", "fallback"}


def _number(value: object, field: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be numeric")
    result = float(value)
    if not math.isfinite(result) or not low <= result <= high:
        raise ValueError(f"{field} must be in [{low}, {high}]")
    return result


def _positive(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be positive and finite")
    result = float(value)
    if not math.isfinite(result) or result <= 0.0:
        raise ValueError(f"{field} must be positive and finite")
    return result


def _entropy(probabilities: list[float]) -> float:
    return -sum(probability * math.log(probability) for probability in probabilities)


def build_theory_aligned_prior_fields(
    routes: list[dict[str, object]],
    assessments: list[dict[str, object]],
    *,
    neutral_pseudocount: float = 1.0,
    temperature: float = 1.0,
    effective_evidence_target: float = 2.0,
    maximum_strength: float = 0.8,
) -> dict[str, object]:
    """Return the preregistered generalized-Bayesian transform and diagnostics."""
    neutral_pseudocount = _positive(neutral_pseudocount, "neutral_pseudocount")
    temperature = _positive(temperature, "temperature")
    effective_evidence_target = _positive(
        effective_evidence_target, "effective_evidence_target"
    )
    maximum_strength = _number(maximum_strength, "maximum_strength", 0.0, 1.0)

    actionable = [
        copy.deepcopy(route) for route in routes if route.get("role") in ACTIONABLE_ROLES
    ]
    if len(actionable) < 2:
        raise ValueError("theory-aligned prior requires at least two actionable routes")
    route_ids = [str(route.get("route_id") or "") for route in actionable]
    if any(not route_id for route_id in route_ids) or len(route_ids) != len(set(route_ids)):
        raise ValueError("actionable route_id values must be present and unique")

    declared_pairs: set[tuple[str, str]] = set()
    for route in actionable:
        evidence_ids = route.get("evidence_ids")
        if not isinstance(evidence_ids, list):
            raise ValueError(f"route {route['route_id']} requires evidence_ids")
        pairs = {(str(route["route_id"]), str(evidence_id)) for evidence_id in evidence_ids}
        if len(pairs) != len(evidence_ids):
            raise ValueError(f"route {route['route_id']} has duplicate evidence_ids")
        declared_pairs.update(pairs)

    route_weights = {route_id: [] for route_id in route_ids}
    route_directions = {route_id: [] for route_id in route_ids}
    assessed_pairs: set[tuple[str, str]] = set()
    for assessment in assessments:
        route_id = str(assessment.get("route_id") or "")
        evidence_id = str(assessment.get("evidence_id") or "")
        if route_id not in route_weights:
            raise ValueError(f"unknown route_id in assessment: {route_id}")
        pair = (route_id, evidence_id)
        if pair not in declared_pairs:
            raise ValueError(
                f"unknown evidence-to-route assessment pair: {evidence_id} -> {route_id}"
            )
        if pair in assessed_pairs:
            raise ValueError(
                f"duplicate evidence-to-route assessment pair: {evidence_id} -> {route_id}"
            )
        assessed_pairs.add(pair)
        weight = (
            _number(assessment.get("task_relevance"), "task_relevance", 0.0, 1.0)
            * _number(
                assessment.get("source_reliability"),
                "source_reliability",
                0.0,
                1.0,
            )
            * _number(assessment.get("applicability"), "applicability", 0.0, 1.0)
        )
        direction = _number(
            assessment.get("directional_support"), "directional_support", -1.0, 1.0
        )
        route_weights[route_id].append(weight)
        route_directions[route_id].append(direction)

    route_stats: list[dict[str, float]] = []
    for route_id in route_ids:
        weights = route_weights[route_id]
        directions = route_directions[route_id]
        weight_sum = sum(weights)
        directional_sum = sum(
            weight * direction for weight, direction in zip(weights, directions, strict=True)
        )
        absolute_directional_sum = sum(
            weight * abs(direction)
            for weight, direction in zip(weights, directions, strict=True)
        )
        squared_weight_sum = sum(weight * weight for weight in weights)
        effective_evidence = (
            weight_sum * weight_sum / squared_weight_sum if squared_weight_sum else 0.0
        )
        agreement = (
            abs(directional_sum) / absolute_directional_sum
            if absolute_directional_sum
            else 0.0
        )
        route_stats.append(
            {
                "reliability_weight_sum": weight_sum,
                "weighted_directional_sum": directional_sum,
                "route_log_evidence": directional_sum
                / (neutral_pseudocount + weight_sum),
                "effective_evidence": effective_evidence,
                "directional_certainty_sum": absolute_directional_sum,
                "agreement": agreement,
            }
        )

    logits = [stats["route_log_evidence"] / temperature for stats in route_stats]
    offset = max(logits)
    exponentials = [math.exp(logit - offset) for logit in logits]
    normalizer = sum(exponentials)
    raw_probabilities = [value / normalizer for value in exponentials]
    coverage = len(assessed_pairs) / len(declared_pairs) if declared_pairs else 0.0
    amount = sum(
        min(1.0, stats["effective_evidence"] / effective_evidence_target)
        for stats in route_stats
    ) / len(route_stats)
    total_weight = sum(stats["reliability_weight_sum"] for stats in route_stats)
    certainty = (
        sum(stats["directional_certainty_sum"] for stats in route_stats) / total_weight
        if total_weight
        else 0.0
    )
    agreement = (
        sum(
            stats["reliability_weight_sum"] * stats["agreement"]
            for stats in route_stats
        )
        / total_weight
        if total_weight
        else 0.0
    )
    strength = maximum_strength * coverage * amount * certainty * agreement
    uniform_probability = 1.0 / len(actionable)
    probabilities = [
        (1.0 - strength) * uniform_probability + strength * raw_probability
        for raw_probability in raw_probabilities
    ]

    for route, stats, raw_probability, probability in zip(
        actionable, route_stats, raw_probabilities, probabilities, strict=True
    ):
        route.update(stats)
        route["raw_gibbs_probability"] = raw_probability
        route["prior_probability"] = probability

    return {
        "prior_kind": "evidence_conditioned",
        "prior_strength": strength,
        "prior_entropy": _entropy(probabilities),
        "coverage": coverage,
        "evidence_amount": amount,
        "certainty": certainty,
        "agreement": agreement,
        "prior_transform": {
            "name": "reliability_weighted_gibbs_with_uniform_shrinkage",
            "neutral_pseudocount": neutral_pseudocount,
            "temperature": temperature,
            "effective_evidence_target": effective_evidence_target,
            "maximum_strength": maximum_strength,
        },
        "routes": actionable,
    }


def permuted_prior_projection(
    prior: dict[str, object], *, permutation_seed: int
) -> dict[str, object]:
    """Permute prior mass across fixed route labels for a diagnostic arm."""
    if isinstance(permutation_seed, bool) or not isinstance(permutation_seed, int):
        raise ValueError("permutation_seed must be an integer")
    projected = copy.deepcopy(prior)
    routes = projected.get("routes")
    if not isinstance(routes, list) or len(routes) < 2:
        raise ValueError("prior requires at least two routes")

    probabilities = [float(route["prior_probability"]) for route in routes]
    original_top = max(range(len(routes)), key=probabilities.__getitem__)
    source_indices = list(range(len(routes)))
    random.Random(permutation_seed).shuffle(source_indices)
    assigned = [probabilities[index] for index in source_indices]
    if max(range(len(routes)), key=assigned.__getitem__) == original_top:
        source_indices = source_indices[1:] + source_indices[:1]
        assigned = [probabilities[index] for index in source_indices]

    mapping: dict[str, str] = {}
    for target_index, source_index in enumerate(source_indices):
        target = routes[target_index]
        source = routes[source_index]
        target["prior_probability"] = probabilities[source_index]
        mapping[str(target["route_id"])] = str(source["route_id"])
    projected["prior_kind"] = "permuted_evidence_conditioned"
    projected["permutation_seed"] = permutation_seed
    projected["permutation_mapping"] = mapping
    return projected
