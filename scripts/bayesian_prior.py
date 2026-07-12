#!/usr/bin/env python3
"""Compile fixed evidence-conditioned probabilities over research routes."""

from __future__ import annotations

import copy
import math


ACTIONABLE_ROLES = {"candidate", "fallback"}


def _bounded(value: object, field: str, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be numeric")
    number = float(value)
    if not math.isfinite(number) or not low <= number <= high:
        raise ValueError(f"{field} must be in [{low}, {high}]")
    return number


def _entropy(probabilities: list[float]) -> float:
    return -sum(value * math.log(value) for value in probabilities)


def build_bayesian_prior_fields(
    routes: list[dict[str, object]],
    assessments: list[dict[str, object]],
    *,
    temperature: float = 1.0,
    maximum_strength: float = 0.8,
) -> dict[str, object]:
    actionable = [
        copy.deepcopy(row) for row in routes if row.get("role") in ACTIONABLE_ROLES
    ]
    if len(actionable) < 2:
        raise ValueError("Bayesian prior requires at least two actionable routes")
    route_ids = [str(row.get("route_id") or "") for row in actionable]
    if any(not value for value in route_ids) or len(route_ids) != len(set(route_ids)):
        raise ValueError("actionable route_id values must be present and unique")
    if temperature <= 0.0 or not 0.0 <= maximum_strength <= 1.0:
        raise ValueError("invalid prior transform parameters")

    declared_pairs: set[tuple[str, str]] = set()
    for route in actionable:
        evidence_ids = route.get("evidence_ids")
        if not isinstance(evidence_ids, list):
            raise ValueError(f"route {route['route_id']} requires evidence_ids")
        declared_pairs.update(
            (str(route["route_id"]), str(item)) for item in evidence_ids
        )

    scores = {route_id: 0.0 for route_id in route_ids}
    contributions: list[float] = []
    used_evidence: set[str] = set()
    assessed_pairs: set[tuple[str, str]] = set()
    for row in assessments:
        route_id = str(row.get("route_id") or "")
        evidence_id = str(row.get("evidence_id") or "")
        if route_id not in scores:
            raise ValueError(f"unknown route_id in assessment: {route_id}")
        if (route_id, evidence_id) not in declared_pairs:
            raise ValueError(
                f"unknown evidence-to-route assessment pair: {evidence_id} -> {route_id}"
            )
        pair = (route_id, evidence_id)
        if pair in assessed_pairs:
            raise ValueError(
                f"duplicate evidence-to-route assessment pair: {evidence_id} -> {route_id}"
            )
        assessed_pairs.add(pair)
        relevance = _bounded(row.get("task_relevance"), "task_relevance", 0.0, 1.0)
        reliability = _bounded(
            row.get("source_reliability"), "source_reliability", 0.0, 1.0
        )
        applicability = _bounded(row.get("applicability"), "applicability", 0.0, 1.0)
        direction = _bounded(
            row.get("directional_support"), "directional_support", -1.0, 1.0
        )
        contribution = relevance * reliability * applicability * direction
        scores[route_id] += contribution
        contributions.append(contribution)
        used_evidence.add(evidence_id)

    logits = [scores[route_id] / temperature for route_id in route_ids]
    offset = max(logits)
    exponentials = [math.exp(value - offset) for value in logits]
    denominator = sum(exponentials)
    evidence_probabilities = [value / denominator for value in exponentials]
    coverage = min(1.0, len(used_evidence) / (2.0 * len(actionable)))
    certainty = (
        sum(abs(value) for value in contributions) / len(contributions)
        if contributions
        else 0.0
    )
    strength = min(maximum_strength, coverage * certainty)
    base = 1.0 / len(actionable)
    probabilities = [
        (1.0 - strength) * base + strength * value for value in evidence_probabilities
    ]

    for route, log_score, probability in zip(
        actionable, logits, probabilities, strict=True
    ):
        route["prior_log_score"] = log_score
        route["prior_probability"] = probability
    return {
        "prior_kind": "evidence_conditioned",
        "prior_strength": strength,
        "prior_entropy": _entropy(probabilities),
        "prior_transform": {
            "name": "log_evidence_pool_with_uniform_shrinkage",
            "temperature": temperature,
            "maximum_strength": maximum_strength,
        },
        "routes": actionable,
    }


def uniform_prior_projection(prior: dict[str, object]) -> dict[str, object]:
    projected = copy.deepcopy(prior)
    routes = projected.get("routes")
    if not isinstance(routes, list) or len(routes) < 2:
        raise ValueError("uniform projection requires at least two routes")
    probability = 1.0 / len(routes)
    for route in routes:
        if not isinstance(route, dict):
            raise ValueError("uniform projection route must be an object")
        route["prior_log_score"] = 0.0
        route["prior_probability"] = probability
    projected["prior_kind"] = "uniform"
    projected["prior_strength"] = 0.0
    projected["prior_entropy"] = math.log(len(routes))
    return projected
