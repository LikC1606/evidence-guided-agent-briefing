#!/usr/bin/env python3
"""Compile audited evidence and route proposals into an advisory soft prior."""

from __future__ import annotations

import copy
import json

from scripts.bayesian_prior import build_bayesian_prior_fields
from scripts.theory_aligned_prior import build_theory_aligned_prior_fields
from scripts.task_prior_contracts import (
    BAYESIAN_PRIOR_CONTRACT,
    BAYESIAN_PRIOR_V2_CONTRACT,
    evidence_snapshot_sha256,
    validate_bayesian_prior,
    validate_bayesian_prior_v2,
    validate_evidence_snapshot,
    validate_soft_prior,
)


def compile_soft_prior(
    task_contract: dict[str, object],
    evidence_snapshot: dict[str, object],
    candidate: dict[str, object],
) -> dict[str, object]:
    evidence_errors = validate_evidence_snapshot(evidence_snapshot)
    if evidence_errors:
        raise ValueError("; ".join(evidence_errors))
    routes = candidate.get("routes")
    if not isinstance(routes, list):
        raise ValueError("prior candidate requires routes list")
    uncertainties = candidate.get("uncertainties", [])
    prior = {
        "contract_version": "egab.soft_prior.v1",
        "task_objective": task_contract.get("task_objective", ""),
        "task_contract": copy.deepcopy(task_contract),
        "evidence_snapshot_sha256": evidence_snapshot_sha256(evidence_snapshot),
        "routes": sorted(copy.deepcopy(routes), key=lambda row: row.get("priority", 0)),
        "uncertainties": copy.deepcopy(uncertainties),
    }
    evidence_rows = evidence_snapshot["evidence"]
    assert isinstance(evidence_rows, list)
    accepted = {str(row["evidence_id"]) for row in evidence_rows if isinstance(row, dict)}
    errors = validate_soft_prior(prior, accepted)
    if errors:
        raise ValueError("; ".join(errors))
    return prior


def compile_bayesian_prior(
    task_contract: dict[str, object],
    evidence_snapshot: dict[str, object],
    candidate: dict[str, object],
) -> dict[str, object]:
    evidence_errors = validate_evidence_snapshot(evidence_snapshot)
    if evidence_errors:
        raise ValueError("; ".join(evidence_errors))
    routes = candidate.get("routes")
    assessments = candidate.get("route_evidence_assessments")
    if not isinstance(routes, list) or not all(isinstance(row, dict) for row in routes):
        raise ValueError("Bayesian prior candidate requires routes")
    if not isinstance(assessments, list) or not all(
        isinstance(row, dict) for row in assessments
    ):
        raise ValueError("Bayesian prior candidate requires route_evidence_assessments")
    ordered_routes = sorted(copy.deepcopy(routes), key=lambda row: row.get("priority", 0))
    fields = build_bayesian_prior_fields(ordered_routes, copy.deepcopy(assessments))
    prior = {
        "contract_version": BAYESIAN_PRIOR_CONTRACT,
        "task_objective": task_contract.get("task_objective", ""),
        "task_contract": copy.deepcopy(task_contract),
        "evidence_snapshot_sha256": evidence_snapshot_sha256(evidence_snapshot),
        **fields,
        "uncertainties": copy.deepcopy(candidate.get("uncertainties", [])),
    }
    evidence_rows = evidence_snapshot["evidence"]
    assert isinstance(evidence_rows, list)
    accepted = {str(row["evidence_id"]) for row in evidence_rows if isinstance(row, dict)}
    errors = validate_bayesian_prior(prior, accepted)
    if errors:
        raise ValueError("; ".join(errors))
    return prior


def compile_theory_aligned_prior(
    task_contract: dict[str, object],
    evidence_snapshot: dict[str, object],
    candidate: dict[str, object],
) -> dict[str, object]:
    evidence_errors = validate_evidence_snapshot(evidence_snapshot)
    if evidence_errors:
        raise ValueError("; ".join(evidence_errors))
    routes = candidate.get("routes")
    assessments = candidate.get("route_evidence_assessments")
    if not isinstance(routes, list) or not all(isinstance(row, dict) for row in routes):
        raise ValueError("theory-aligned prior candidate requires routes")
    if not isinstance(assessments, list) or not all(
        isinstance(row, dict) for row in assessments
    ):
        raise ValueError("theory-aligned prior candidate requires route_evidence_assessments")
    ordered_routes = sorted(copy.deepcopy(routes), key=lambda row: row.get("priority", 0))
    fields = build_theory_aligned_prior_fields(
        ordered_routes, copy.deepcopy(assessments)
    )
    prior = {
        "contract_version": BAYESIAN_PRIOR_V2_CONTRACT,
        "task_objective": task_contract.get("task_objective", ""),
        "task_contract": copy.deepcopy(task_contract),
        "evidence_snapshot_sha256": evidence_snapshot_sha256(evidence_snapshot),
        **fields,
        "uncertainties": copy.deepcopy(candidate.get("uncertainties", [])),
    }
    evidence_rows = evidence_snapshot["evidence"]
    assert isinstance(evidence_rows, list)
    accepted = {str(row["evidence_id"]) for row in evidence_rows if isinstance(row, dict)}
    errors = validate_bayesian_prior_v2(prior, accepted)
    if errors:
        raise ValueError("; ".join(errors))
    return prior


def _format_contract_value(value: object) -> str:
    if isinstance(value, list):
        return ", ".join(str(item) for item in value) if value else "none"
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value)


def _append_evidence_rows(
    lines: list[str], rows: list[dict[str, object]], kinds: set[str]
) -> None:
    matching = [row for row in rows if row.get("evidence_kind") in kinds]
    if not matching:
        lines.append("- None recorded.")
        return
    for row in matching:
        lines.append(
            f"- `{row['evidence_id']}` {row['claim']} Source: `{row['source_id']}`. "
            f"Confidence: `{row['confidence']}`."
        )


def render_prior_markdown(
    prior: dict[str, object], evidence_snapshot: dict[str, object]
) -> str:
    actual_snapshot = evidence_snapshot_sha256(evidence_snapshot)
    if prior.get("evidence_snapshot_sha256") != actual_snapshot:
        raise ValueError("evidence snapshot hash mismatch")
    evidence_rows = evidence_snapshot.get("evidence")
    sources = evidence_snapshot.get("sources")
    routes = prior.get("routes")
    if not isinstance(evidence_rows, list) or not isinstance(sources, list) or not isinstance(routes, list):
        raise ValueError("prior and evidence snapshot require list fields")
    typed_evidence = [row for row in evidence_rows if isinstance(row, dict)]
    typed_sources = [row for row in sources if isinstance(row, dict)]

    lines = [
        "# Task-Local Research Prior",
        "",
        "> This prior is advisory. The downstream agent may reorder, modify, merge,",
        "> reject, or replace any route when task observations justify doing so.",
        "",
        "## Task Contract",
        "",
    ]
    if prior.get("contract_version") in {
        BAYESIAN_PRIOR_CONTRACT,
        BAYESIAN_PRIOR_V2_CONTRACT,
    }:
        lines[5:5] = [
            "> Generated once before task-local execution and frozen unchanged.",
            "> EGAB does not update these probabilities from current-run outcomes.",
            "",
            f"- Prior kind: `{prior['prior_kind']}`",
            f"- Prior strength: `{float(prior['prior_strength']):.6f}`",
            f"- Prior entropy: `{float(prior['prior_entropy']):.6f}`",
            "",
        ]
    task_contract = prior.get("task_contract")
    if not isinstance(task_contract, dict):
        raise ValueError("prior requires task_contract")
    for key in sorted(task_contract):
        lines.append(f"- **{key}:** {_format_contract_value(task_contract[key])}")

    lines.extend(["", "## Evidence-Backed Facts", ""])
    _append_evidence_rows(lines, typed_evidence, {"fact"})
    lines.extend(["", "## Task-Specific Inferences and Proposals", ""])
    _append_evidence_rows(lines, typed_evidence, {"inference", "proposal"})

    lines.extend(["", "## Candidate Route Portfolio", ""])
    if not routes:
        lines.append("- No evidence-supported route was compiled.")
    for route in routes:
        if not isinstance(route, dict):
            continue
        experiment = route["first_experiment"]
        assert isinstance(experiment, dict)
        lines.extend(
            [
                f"### {route['priority']}. {route['title']} (`{route['route_id']}`)",
                "",
                f"- Role: `{route['role']}`",
                f"- Advisory: `{str(route['advisory']).lower()}`",
                *(
                    [
                        f"- Prior probability: `{float(route['prior_probability']):.6f}`",
                        f"- Prior log score: `{float(route['prior_log_score']):.6f}`",
                    ]
                    if prior.get("contract_version") == BAYESIAN_PRIOR_CONTRACT
                    else (
                        [
                            f"- Raw Gibbs probability: `{float(route['raw_gibbs_probability']):.6f}`",
                            f"- Final prior probability: `{float(route['prior_probability']):.6f}`",
                            f"- Route log evidence: `{float(route['route_log_evidence']):.6f}`",
                        ]
                        if prior.get("contract_version") == BAYESIAN_PRIOR_V2_CONTRACT
                        else []
                    )
                ),
                f"- Hypothesis: {route['hypothesis']}",
                f"- Mechanism: {route['mechanism']}",
                f"- Evidence: {', '.join(str(item) for item in route['evidence_ids'])}",
                f"- Assumptions: {', '.join(str(item) for item in route['assumptions']) or 'none'}",
                f"- First experiment: {experiment['change']}",
                f"- Fixed conditions: {', '.join(str(item) for item in experiment['fixed_conditions'])}",
                f"- Metrics: {', '.join(str(item) for item in experiment['metrics'])}",
                f"- Success signal: {route['success_signal']}",
                f"- Failure signal: {route['failure_signal']}",
                f"- Pivot: {route['pivot']}",
                f"- Cost / confidence: `{route['estimated_cost']}` / `{route['confidence']}`",
                "",
            ]
        )

    lines.extend(["## Recommended Starting Order", ""])
    if not routes:
        lines.append("- No starting route is recommended.")
    for route in routes:
        if isinstance(route, dict):
            lines.append(
                f"- `{route['route_id']}`: priority {route['priority']} ({route['role']})."
            )

    lines.extend(["", "## Failure Modes and Negative Evidence", ""])
    limitation_count = 0
    for row in typed_evidence:
        limitations = row.get("limitations", [])
        if not isinstance(limitations, list):
            continue
        for limitation in limitations:
            lines.append(f"- `{row['evidence_id']}` {limitation}")
            limitation_count += 1
    if limitation_count == 0:
        lines.append("- None recorded.")

    lines.extend(["", "## Minimal Experiment Plan", ""])
    if not routes:
        lines.append("- Acquire stronger evidence before selecting an implementation route.")
    for route in routes:
        if not isinstance(route, dict):
            continue
        experiment = route["first_experiment"]
        assert isinstance(experiment, dict)
        lines.append(
            f"- `{route['route_id']}` Change: {experiment['change']} Metrics: "
            f"{', '.join(str(item) for item in experiment['metrics'])}."
        )

    lines.extend(["", "## Uncertainty and Missing Evidence", ""])
    uncertainties = prior.get("uncertainties", [])
    if not isinstance(uncertainties, list):
        raise ValueError("prior uncertainties must be a list")
    if not uncertainties:
        lines.append("- None recorded.")
    else:
        lines.extend(f"- {item}" for item in uncertainties)

    lines.extend(["", "## Source Index", ""])
    if not typed_sources:
        lines.append("- No retained sources.")
    for source in typed_sources:
        identity = source.get("commit_sha") or source.get("sha256") or "no-content-hash"
        lines.append(
            f"- `{source['source_id']}` status `{source['status']}` identity `{identity}`."
        )
    lines.append("")
    return "\n".join(lines)
