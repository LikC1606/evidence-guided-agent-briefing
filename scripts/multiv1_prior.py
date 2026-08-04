#!/usr/bin/env python3
"""Compile an outcome-blind portfolio of alternative EGAB startup priors.

MULTIV1 is exploratory. It preserves several independently compiled latent
scientific belief states instead of selecting one prior before task execution.
The downstream agent receives an advisory portfolio and keeps an open
hypothesis space; no candidate is an algorithm or a forced route.
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.latent_scientific_prior import (
    LATENT_PRIOR_CANDIDATE_CONTRACT,
    compile_latent_scientific_prior,
    contains_realized_intervention_convention,
    contains_route_directive,
    latent_prior_fixture_mode,
    validate_latent_scientific_prior,
)
from scripts.task_prior_contracts import (
    atomic_write_json,
    canonical_json_bytes,
    evidence_snapshot_sha256,
    validate_evidence_snapshot,
    validate_task_contract,
)


MULTIV1_VERSION = "MULTIV1"
MULTIV1_CANDIDATE_CONTRACT = "egab.multiv1_prior_candidate.v1"
MULTIV1_PORTFOLIO_CONTRACT = "egab.multiv1_prior_portfolio.v1"
MIN_CANDIDATES = 2
MAX_CANDIDATES = 5
MAX_PROPERTIES_PER_CANDIDATE = 5

_CANDIDATE_FIELDS = {"prior_id", "title", "rationale", "properties", "uncertainties"}
_ROOT_FIELDS = {"contract_version", "task_id", "candidates", "uncertainties"}
_PORTFOLIO_FIELDS = {
    "contract_version",
    "task_id",
    "evidence_snapshot_sha256",
    "prior_timing",
    "hypothesis_space",
    "prior_semantics",
    "compiler",
    "candidate_count",
    "admissible_candidate_count",
    "prior_readiness",
    "candidates",
    "uncertainties",
}


def _text(value: object, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value.strip()


def _string_list(value: object, field: str, *, allow_empty: bool = False) -> list[str]:
    if not isinstance(value, list) or (not allow_empty and not value):
        raise ValueError(f"{field} must be a {'possibly empty' if allow_empty else 'non-empty'} list")
    if not all(isinstance(item, str) and item.strip() for item in value):
        raise ValueError(f"{field} must contain non-empty strings")
    return [str(item).strip() for item in value]


def _sha256(payload: object) -> str:
    return hashlib.sha256(canonical_json_bytes(payload)).hexdigest()


def _normalized_implication(value: str) -> str:
    return " ".join(re.findall(r"\w+", value.casefold(), flags=re.UNICODE))


def _validate_candidate_shape(candidate: object) -> tuple[str, list[dict[str, Any]], list[str]]:
    if not isinstance(candidate, dict) or set(candidate) != _ROOT_FIELDS:
        raise ValueError("MULTIV1 candidate root fields do not match the contract")
    if candidate.get("contract_version") != MULTIV1_CANDIDATE_CONTRACT:
        raise ValueError("invalid MULTIV1 candidate contract")
    task_id = _text(candidate.get("task_id"), "candidate.task_id")
    rows = candidate.get("candidates")
    if not isinstance(rows, list) or not MIN_CANDIDATES <= len(rows) <= MAX_CANDIDATES:
        raise ValueError(
            f"MULTIV1 requires {MIN_CANDIDATES} to {MAX_CANDIDATES} candidate priors"
        )
    uncertainties = _string_list(candidate.get("uncertainties"), "candidate.uncertainties", allow_empty=True)
    normalized: list[dict[str, Any]] = []
    prior_ids: list[str] = []
    signatures: set[tuple[str, ...]] = set()
    observable_sets: list[tuple[str, set[str]]] = []
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict) or set(row) != _CANDIDATE_FIELDS:
            raise ValueError(f"MULTIV1 candidate {index} fields do not match the contract")
        prior_id = _text(row.get("prior_id"), f"candidate {index}.prior_id")
        title = _text(row.get("title"), f"candidate {prior_id}.title")
        rationale = _text(row.get("rationale"), f"candidate {prior_id}.rationale")
        if any(
            contains_route_directive(value)
            or contains_realized_intervention_convention(value)
            for value in (title, rationale)
        ):
            raise ValueError(
                f"candidate {prior_id} title/rationale must remain algorithm-agnostic"
            )
        properties = row.get("properties")
        if not isinstance(properties, list) or not 1 <= len(properties) <= MAX_PROPERTIES_PER_CANDIDATE:
            raise ValueError(
                f"candidate {prior_id} properties must contain 1 to {MAX_PROPERTIES_PER_CANDIDATE} rows"
            )
        property_ids: list[str] = []
        candidate_observables: set[str] = set()
        for property_row in properties:
            if not isinstance(property_row, dict):
                raise ValueError(f"candidate {prior_id} properties must be objects")
            property_id = _text(property_row.get("property_id"), f"candidate {prior_id}.property_id")
            property_ids.append(property_id)
            implications = _string_list(
                property_row.get("observable_implications"),
                f"candidate {prior_id}.{property_id}.observable_implications",
            )
            candidate_observables.update(
                implication
                for implication in map(_normalized_implication, implications)
                if implication
            )
        if len(property_ids) != len(set(property_ids)):
            raise ValueError(f"candidate {prior_id} repeats a property_id")
        signature = tuple(sorted(property_ids))
        if signature in signatures:
            raise ValueError("MULTIV1 candidates must have distinct property portfolios")
        signatures.add(signature)
        prior_ids.append(prior_id)
        observable_sets.append((prior_id, candidate_observables))
        normalized.append(
            {
                "prior_id": prior_id,
                "title": title,
                "rationale": rationale,
                "properties": copy.deepcopy(properties),
                "uncertainties": _string_list(
                    row.get("uncertainties"),
                    f"candidate {prior_id}.uncertainties",
                    allow_empty=True,
                ),
            }
        )
    if len(prior_ids) != len(set(prior_ids)):
        raise ValueError("MULTIV1 candidate prior_id values must be unique")
    for prior_id, observables in observable_sets:
        other_observables = set().union(
            *(other for other_id, other in observable_sets if other_id != prior_id)
        )
        if not observables.difference(other_observables):
            raise ValueError(
                f"candidate {prior_id} needs at least one decision-separating observable implication"
            )
    return task_id, normalized, uncertainties


def validate_multiv1_candidate(candidate: object) -> list[str]:
    """Return contract errors for the model-produced MULTIV1 candidate bundle."""
    try:
        _validate_candidate_shape(candidate)
    except (TypeError, ValueError) as exc:
        return [str(exc)]
    return []


def compile_multiv1_prior_portfolio(
    task_contract: dict[str, object],
    evidence_snapshot: dict[str, object],
    candidate: dict[str, object],
    *,
    kappa: float = 1.0,
    fixture_mode: bool = False,
) -> dict[str, object]:
    """Compile each proposed prior independently and retain the full portfolio."""
    task_errors = validate_task_contract(task_contract)
    evidence_errors = validate_evidence_snapshot(evidence_snapshot)
    if task_errors or evidence_errors:
        raise ValueError("; ".join([*task_errors, *evidence_errors]))
    task_id, candidates, portfolio_uncertainties = _validate_candidate_shape(candidate)
    if task_contract.get("task_id") != task_id:
        raise ValueError("MULTIV1 candidate task_id does not match task contract")

    compiled_candidates: list[dict[str, object]] = []
    for row in candidates:
        latent_candidate = {
            "contract_version": LATENT_PRIOR_CANDIDATE_CONTRACT,
            "properties": row["properties"],
        }
        compiled = compile_latent_scientific_prior(
            task_contract,
            evidence_snapshot,
            latent_candidate,
            kappa=kappa,
            fixture_mode=fixture_mode,
        )
        compiled_candidates.append(
            {
                "prior_id": row["prior_id"],
                "title": row["title"],
                "rationale": row["rationale"],
                "uncertainties": row["uncertainties"],
                "property_ids": [
                    str(property_row["property_id"])
                    for property_row in row["properties"]
                ],
                "prior_sha256": _sha256(compiled),
                "prior_readiness": compiled["prior_readiness"],
                "prior": compiled,
            }
        )

    admissible = [
        row for row in compiled_candidates if row["prior_readiness"] == "ready"
    ]
    snapshot_hash = evidence_snapshot_sha256(evidence_snapshot)
    portfolio: dict[str, object] = {
        "contract_version": MULTIV1_PORTFOLIO_CONTRACT,
        "task_id": task_id,
        "evidence_snapshot_sha256": snapshot_hash,
        "prior_timing": "startup_frozen",
        "hypothesis_space": "open",
        "prior_semantics": "alternative_frozen_task_belief_states",
        "compiler": {
            "version": MULTIV1_VERSION,
            "transform": "independent_latent_prior_per_candidate",
            "kappa": float(kappa),
            "candidate_bounds": [MIN_CANDIDATES, MAX_CANDIDATES],
            "property_bound_per_candidate": MAX_PROPERTIES_PER_CANDIDATE,
            "selection": "agent_choice_or_merge_without_endpoint_access",
            "online_prior_update": False,
            "outcome_blind": True,
        },
        "candidate_count": len(compiled_candidates),
        "admissible_candidate_count": len(admissible),
        "prior_readiness": "ready" if len(admissible) >= MIN_CANDIDATES else "abstain",
        "candidates": compiled_candidates,
        "uncertainties": portfolio_uncertainties,
    }
    errors = validate_multiv1_portfolio(portfolio, evidence_snapshot=evidence_snapshot)
    if errors:
        raise ValueError("; ".join(errors))
    return portfolio


def validate_multiv1_portfolio(
    payload: object,
    *,
    evidence_snapshot: dict[str, object] | None = None,
) -> list[str]:
    if not isinstance(payload, dict):
        return ["invalid MULTIV1 portfolio contract"]
    errors: list[str] = []
    if set(payload) != _PORTFOLIO_FIELDS:
        errors.append("MULTIV1 portfolio fields do not match the contract")
    if payload.get("contract_version") != MULTIV1_PORTFOLIO_CONTRACT:
        errors.append("invalid MULTIV1 portfolio contract")
    if payload.get("prior_timing") != "startup_frozen":
        errors.append("MULTIV1 prior must be startup_frozen")
    if payload.get("hypothesis_space") != "open":
        errors.append("MULTIV1 hypothesis space must remain open")
    if payload.get("prior_semantics") != "alternative_frozen_task_belief_states":
        errors.append("MULTIV1 prior semantics are invalid")
    compiler = payload.get("compiler")
    if not isinstance(compiler, dict) or compiler.get("version") != MULTIV1_VERSION:
        errors.append("MULTIV1 compiler metadata is invalid")
    candidates = payload.get("candidates")
    if not isinstance(candidates, list):
        errors.append("MULTIV1 candidates must be a list")
        return errors
    if payload.get("candidate_count") != len(candidates):
        errors.append("MULTIV1 candidate_count is inconsistent")
    if not MIN_CANDIDATES <= len(candidates) <= MAX_CANDIDATES:
        errors.append("MULTIV1 candidate count is outside the allowed range")
    prior_ids: list[str] = []
    admissible_count = 0
    for row in candidates:
        if not isinstance(row, dict):
            errors.append("MULTIV1 candidate entries must be objects")
            continue
        expected = {
            "prior_id",
            "title",
            "rationale",
            "uncertainties",
            "property_ids",
            "prior_sha256",
            "prior_readiness",
            "prior",
        }
        if set(row) != expected:
            errors.append("MULTIV1 compiled candidate fields do not match")
            continue
        prior_id = row.get("prior_id")
        if not isinstance(prior_id, str) or not prior_id.strip():
            errors.append("MULTIV1 compiled candidate prior_id is invalid")
        else:
            prior_ids.append(prior_id)
        if row.get("prior_readiness") not in {"ready", "abstain"}:
            errors.append(f"MULTIV1 candidate {prior_id} readiness is invalid")
        else:
            admissible_count += row["prior_readiness"] == "ready"
        prior = row.get("prior")
        prior_errors = validate_latent_scientific_prior(
            prior,
            fixture_mode=latent_prior_fixture_mode(prior)
            if isinstance(prior, dict)
            else False,
        )
        errors.extend(f"candidate {prior_id}: {error}" for error in prior_errors)
        if isinstance(prior, dict) and isinstance(row.get("property_ids"), list):
            actual_ids = [str(item.get("property_id")) for item in prior.get("properties", [])]
            if actual_ids != row["property_ids"]:
                errors.append(f"candidate {prior_id} property_ids do not match prior")
            if _sha256(prior) != row.get("prior_sha256"):
                errors.append(f"candidate {prior_id} prior_sha256 does not match prior")
    if len(prior_ids) != len(set(prior_ids)):
        errors.append("MULTIV1 compiled prior_id values must be unique")
    if payload.get("admissible_candidate_count") != admissible_count:
        errors.append("MULTIV1 admissible_candidate_count is inconsistent")
    expected_readiness = "ready" if admissible_count >= MIN_CANDIDATES else "abstain"
    if payload.get("prior_readiness") != expected_readiness:
        errors.append("MULTIV1 prior_readiness is inconsistent")
    if evidence_snapshot is not None:
        expected_hash = evidence_snapshot_sha256(evidence_snapshot)
        if payload.get("evidence_snapshot_sha256") != expected_hash:
            errors.append("MULTIV1 evidence snapshot hash mismatch")
    return errors


def render_multiv1_prior_markdown(payload: dict[str, object]) -> str:
    errors = validate_multiv1_portfolio(payload)
    if errors:
        raise ValueError("; ".join(errors))
    lines = [
        "# EGAB MULTIV1 Multi-Prior Portfolio",
        "",
        "> This is a frozen, advisory portfolio of alternative scientific belief states.",
        "> It does not define a candidate algorithm or a required research route.",
        "> The downstream agent may compare, merge, modify, or reject the candidates.",
        "",
        "## Contract",
        "",
        f"- Version: `{MULTIV1_VERSION}`",
        f"- Task: `{payload['task_id']}`",
        "- Timing: `startup_frozen`",
        "- Hypothesis space: `open`",
        f"- Candidate priors: `{payload['candidate_count']}`",
        f"- Admissible candidates: `{payload['admissible_candidate_count']}`",
        f"- Portfolio status: `{payload['prior_readiness']}`",
        "",
        "## Candidate Priors",
        "",
    ]
    for index, candidate in enumerate(payload["candidates"], start=1):
        assert isinstance(candidate, dict)
        prior = candidate["prior"]
        assert isinstance(prior, dict)
        lines.extend(
            [
                f"### {index}. {candidate['title']} (`{candidate['prior_id']}`)",
                "",
                f"- Status: `{candidate['prior_readiness']}`",
                f"- Rationale: {candidate['rationale']}",
                f"- Uncertainties: {', '.join(candidate['uncertainties']) or 'none'}",
                "",
            ]
        )
        properties = prior.get("properties", [])
        for property_row in properties:
            assert isinstance(property_row, dict)
            lines.extend(
                [
                    f"- **{property_row['property_id']}** ({property_row['property_type']})",
                    f"  - Proposition: {property_row['proposition']}",
                    f"  - Prior probability: `{float(property_row['prior_probability']):.6f}`",
                    f"  - Scope: {'; '.join(property_row['scope_conditions'])}",
                    f"  - Observable implications: {'; '.join(property_row['observable_implications'])}",
                    f"  - Evidence IDs: {', '.join(property_row['evidence_ids'])}",
                ]
            )
        lines.append("")
    lines.extend(
        [
            "## Candidate Use Protocol",
            "",
            "- Treat probabilities as scientific beliefs, never as model, feature, prediction, or ensemble weights.",
            "- Group operationally equivalent candidates before choosing a route.",
            "- Record one unique observable implication, discriminating test, and rejection condition per live comparison class.",
            "- Test one discrimination-efficient route at a time; do not implement every candidate simultaneously.",
            "- Preserve the best valid incumbent. A worse route is negative evidence, not a replacement final method.",
            "- Keep this startup portfolio frozen. Task-visible feedback may guide later experiments but must not rewrite these probabilities.",
            "- Merge implementations only after separate evidence supports complementarity and the merged method improves under the unchanged metric contract.",
            "",
            "## Use Boundary",
            "",
            "- Do not treat the highest probability as a mandatory action.",
            "- Do not use current-run endpoints to choose or rewrite a candidate prior.",
            "- Keep any downstream hypothesis generation open and record prior adoption or rejection.",
            "",
        ]
    )
    return "\n".join(lines)


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task-contract", required=True, type=Path)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--kappa", type=float, default=1.0)
    parser.add_argument("--fixture-mode", action="store_true")
    args = parser.parse_args(argv)

    task = _load_json(args.task_contract)
    evidence = _load_json(args.evidence)
    candidate = _load_json(args.candidate)
    portfolio = compile_multiv1_prior_portfolio(
        task,
        evidence,
        candidate,
        kappa=args.kappa,
        fixture_mode=args.fixture_mode,
    )
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    atomic_write_json(output / "prior_portfolio.json", portfolio)
    (output / "prior_portfolio.md").write_text(
        render_multiv1_prior_markdown(portfolio), encoding="utf-8", newline="\n"
    )
    manifest = {
        "contract_version": "egab.multiv1_manifest.v1",
        "version": MULTIV1_VERSION,
        "task_id": portfolio["task_id"],
        "evidence_snapshot_sha256": portfolio["evidence_snapshot_sha256"],
        "prior_portfolio_sha256": _sha256(portfolio),
        "candidate_count": portfolio["candidate_count"],
        "prior_readiness": portfolio["prior_readiness"],
    }
    atomic_write_json(output / "multiv1_manifest.json", manifest)
    print(json.dumps({"status": "ok", **manifest}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
