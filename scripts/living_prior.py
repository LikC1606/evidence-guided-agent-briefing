#!/usr/bin/env python3
"""Dynamic, paper-facing literature priors for open scientific search."""

from __future__ import annotations

import copy
import hashlib
import math
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable, Mapping

from scripts.task_belief_contracts import canonical_sha256
from scripts.task_belief_theory import gaussian_effect_posterior


DELTA_CARD_CONTRACT = "egab.literature_delta_card.v1"
LEGACY_LIVING_PRIOR_CONTRACT = "egab.living_prior.v1"
LIVING_PRIOR_CONTRACT = "egab.living_prior.v2"
OBSERVATION_CONTRACT = "egab.living_prior_observation.v1"
UPDATE_CONTRACT = "egab.living_prior_update.v1"

_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_CARD_FIELDS = {
    "contract_version",
    "card_id",
    "operator_id",
    "context",
    "baseline",
    "modification",
    "effect",
    "mechanism",
    "applicability_conditions",
    "failure_modes",
    "source",
    "uncertainty",
}
_CONTEXT_FIELDS = {"summary", "tags"}
_EFFECT_FIELDS = {
    "metric",
    "direction",
    "reported_change",
    "normalized_gain",
    "variance",
    "normalization",
}
_MECHANISM_FIELDS = {"summary", "causal_chain"}
_SOURCE_FIELDS = {
    "title",
    "url",
    "artifact_sha256",
    "locator",
    "published_at",
    "retrieved_at",
}
_UNCERTAINTY_FIELDS = {"confidence", "notes"}
_PRIOR_FIELDS = {
    "contract_version",
    "task_id",
    "round",
    "task_context",
    "generation_policy",
    "literature_snapshot_sha256",
    "parent_prior_sha256",
    "operators",
    "task_evidence",
}
_LEGACY_PRIOR_FIELDS = _PRIOR_FIELDS - {"task_evidence"}
_POLICY_FIELDS = {
    "proposal_space",
    "candidate_set",
    "controller_reranking",
    "native_base_mass",
    "knowledge_mass",
    "native_support_preserved",
}
_OPERATOR_FIELDS = {
    "operator_id",
    "origin",
    "baseline_variants",
    "modification_variants",
    "mechanisms",
    "applicability_conditions",
    "failure_modes",
    "sources",
    "literature_posterior",
    "task_likelihood",
    "posterior",
}
_OBSERVATION_FIELDS = {
    "contract_version",
    "task_id",
    "round",
    "hypothesis_id",
    "hypothesis_sha256",
    "operator_id",
    "operator_definition",
    "metric",
    "metric_direction",
    "baseline_value",
    "candidate_value",
    "normalized_gain",
    "variance",
    "normalization",
    "normalization_scale",
    "attributable",
    "mechanism_assessment",
    "failure_analysis",
    "observed_at",
}
_UPDATE_FIELDS = {
    "contract_version",
    "event_id",
    "event_type",
    "task_id",
    "round",
    "operator_id",
    "previous_prior_sha256",
    "input_sha256",
    "next_prior_sha256",
    "previous_update_sha256",
    "recorded_at",
}
_OPERATOR_DEFINITION_FIELDS = {
    "operator_id",
    "baseline",
    "modification",
    "mechanism",
    "applicability_conditions",
    "failure_modes",
}
_SOURCE_RECORD_FIELDS = {
    "card_id",
    "card_sha256",
    "title",
    "url",
    "artifact_sha256",
    "locator",
    "published_at",
    "retrieved_at",
    "context",
    "baseline",
    "modification",
    "effect",
    "mechanism",
    "applicability_conditions",
    "failure_modes",
    "uncertainty",
    "normalized_gain",
    "variance",
    "task_relevance",
}
_TASK_EVIDENCE_FIELDS = {
    "round",
    "hypothesis_id",
    "hypothesis_sha256",
    "operator_id",
    "baseline_value",
    "candidate_value",
    "normalized_gain",
    "variance",
    "attribution_status",
    "mechanism_assessment",
    "failure_analysis",
    "observed_at",
}


def _text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _finite(value: object) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(float(value))
    )


def _string_list(value: object, *, nonempty: bool) -> bool:
    return (
        isinstance(value, list)
        and (bool(value) or not nonempty)
        and all(_text(item) for item in value)
        and len(value) == len(set(value))
    )


def validate_literature_delta_card(payload: object) -> list[str]:
    """Validate one source-grounded, transferable research modification."""
    if not isinstance(payload, dict) or payload.get("contract_version") != DELTA_CARD_CONTRACT:
        return ["invalid literature Delta Card contract"]
    errors: list[str] = []
    if set(payload) != _CARD_FIELDS:
        errors.append("literature Delta Card fields do not match the contract")
    for field in ("card_id", "operator_id", "baseline", "modification"):
        if not _text(payload.get(field)):
            errors.append(f"literature Delta Card {field} must be non-empty")

    context = payload.get("context")
    if not isinstance(context, dict) or set(context) != _CONTEXT_FIELDS:
        errors.append("literature Delta Card context fields do not match")
    else:
        if not _text(context.get("summary")):
            errors.append("literature Delta Card context summary must be non-empty")
        if not _string_list(context.get("tags"), nonempty=True):
            errors.append("literature Delta Card context tags must be unique strings")

    effect = payload.get("effect")
    if not isinstance(effect, dict) or set(effect) != _EFFECT_FIELDS:
        errors.append("literature Delta Card effect fields do not match")
    else:
        for field in ("metric", "reported_change", "normalization"):
            if not _text(effect.get(field)):
                errors.append(f"literature Delta Card effect {field} must be non-empty")
        if effect.get("direction") not in {"increase", "decrease"}:
            errors.append("literature Delta Card effect direction is invalid")
        gain = effect.get("normalized_gain")
        if not _finite(gain) or not -1.0 <= float(gain) <= 1.0:
            errors.append("literature Delta Card normalized gain must be in [-1, 1]")
        variance = effect.get("variance")
        if not _finite(variance) or float(variance) <= 0.0:
            errors.append("literature Delta Card effect variance must be positive")

    mechanism = payload.get("mechanism")
    if not isinstance(mechanism, dict) or set(mechanism) != _MECHANISM_FIELDS:
        errors.append("literature Delta Card mechanism fields do not match")
    else:
        if not _text(mechanism.get("summary")):
            errors.append("literature Delta Card mechanism summary must be non-empty")
        if not _string_list(mechanism.get("causal_chain"), nonempty=True):
            errors.append("literature Delta Card causal chain must be unique strings")

    if not _string_list(payload.get("applicability_conditions"), nonempty=True):
        errors.append("literature Delta Card applicability conditions are invalid")
    if not _string_list(payload.get("failure_modes"), nonempty=False):
        errors.append("literature Delta Card failure modes are invalid")

    source = payload.get("source")
    if not isinstance(source, dict) or set(source) != _SOURCE_FIELDS:
        errors.append("literature Delta Card source fields do not match")
    else:
        for field in ("title", "locator", "published_at", "retrieved_at"):
            if not _text(source.get(field)):
                errors.append(f"literature Delta Card source {field} must be non-empty")
        url = source.get("url")
        if not _text(url) or not str(url).startswith(("https://", "http://")):
            errors.append("literature Delta Card source URL must be HTTP(S)")
        digest = source.get("artifact_sha256")
        if not isinstance(digest, str) or _SHA256.fullmatch(digest) is None:
            errors.append("literature Delta Card source artifact hash must be sha256")

    uncertainty = payload.get("uncertainty")
    if not isinstance(uncertainty, dict) or set(uncertainty) != _UNCERTAINTY_FIELDS:
        errors.append("literature Delta Card uncertainty fields do not match")
    else:
        if uncertainty.get("confidence") not in {"low", "medium", "high"}:
            errors.append("literature Delta Card confidence is invalid")
        if not _string_list(uncertainty.get("notes"), nonempty=False):
            errors.append("literature Delta Card uncertainty notes are invalid")
    return errors


def validate_literature_delta_card_artifact(
    card: object, artifact: Path
) -> list[str]:
    """Verify that a Delta Card is bound to the downloaded source bytes."""
    errors = validate_literature_delta_card(card)
    if errors:
        return errors
    path = artifact.expanduser().resolve()
    if not path.is_file():
        return ["literature Delta Card source artifact is missing"]
    assert isinstance(card, dict)
    source = card["source"]
    assert isinstance(source, dict)
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    if source["artifact_sha256"] != actual:
        return ["literature Delta Card artifact hash mismatch"]
    return []


def _unique_text(rows: Iterable[str]) -> list[str]:
    return sorted(set(rows))


def _posterior(mean: float, variance: float, count: int) -> dict[str, object]:
    return {"mean": mean, "variance": variance, "evidence_count": count}


def _combined_effect_posterior(
    literature: dict[str, Any], task: dict[str, Any]
) -> dict[str, object]:
    observations: list[dict[str, float]] = []
    task_precision = float(task["precision"])
    if task_precision > 0.0:
        observations.append(
            {
                "normalized_gain": float(task["precision_weighted_gain"])
                / task_precision,
                "variance": 1.0 / task_precision,
            }
        )
    result = gaussian_effect_posterior(
        prior_mean=float(literature["mean"]),
        prior_variance=float(literature["variance"]),
        observations=observations,
    )
    return _posterior(
        result["mean"],
        result["variance"],
        int(literature["evidence_count"]) + int(task["observation_count"]),
    )


def _source_record(card: dict[str, Any], *, task_relevance: float) -> dict[str, object]:
    effect = card["effect"]
    source = card["source"]
    return {
        "card_id": card["card_id"],
        "card_sha256": canonical_sha256(card),
        "title": source["title"],
        "url": source["url"],
        "artifact_sha256": source["artifact_sha256"],
        "locator": source["locator"],
        "published_at": source["published_at"],
        "retrieved_at": source["retrieved_at"],
        "context": copy.deepcopy(card["context"]),
        "baseline": card["baseline"],
        "modification": card["modification"],
        "effect": copy.deepcopy(effect),
        "mechanism": copy.deepcopy(card["mechanism"]),
        "applicability_conditions": copy.deepcopy(card["applicability_conditions"]),
        "failure_modes": copy.deepcopy(card["failure_modes"]),
        "uncertainty": copy.deepcopy(card["uncertainty"]),
        "normalized_gain": effect["normalized_gain"],
        "variance": effect["variance"],
        "task_relevance": task_relevance,
    }


def _card_from_source_record(
    operator_id: str, source: dict[str, Any]
) -> dict[str, object]:
    return {
        "contract_version": DELTA_CARD_CONTRACT,
        "card_id": source["card_id"],
        "operator_id": operator_id,
        "context": copy.deepcopy(source["context"]),
        "baseline": source["baseline"],
        "modification": source["modification"],
        "effect": copy.deepcopy(source["effect"]),
        "mechanism": copy.deepcopy(source["mechanism"]),
        "applicability_conditions": copy.deepcopy(
            source["applicability_conditions"]
        ),
        "failure_modes": copy.deepcopy(source["failure_modes"]),
        "source": {
            "title": source["title"],
            "url": source["url"],
            "artifact_sha256": source["artifact_sha256"],
            "locator": source["locator"],
            "published_at": source["published_at"],
            "retrieved_at": source["retrieved_at"],
        },
        "uncertainty": copy.deepcopy(source["uncertainty"]),
    }


def compile_living_prior(
    cards: list[dict[str, Any]],
    *,
    task_id: str,
    task_context: str,
    native_base_mass: float = 0.2,
    card_relevance: Mapping[str, float] | None = None,
) -> dict[str, object]:
    """Compile task-start literature into an open-support Gaussian prior."""
    if not _text(task_id) or not _text(task_context):
        raise ValueError("task_id and task_context must be non-empty")
    if not _finite(native_base_mass) or not 0.0 < float(native_base_mass) <= 1.0:
        raise ValueError("native_base_mass must be in (0, 1]")
    if not cards:
        raise ValueError("at least one literature Delta Card is required")
    errors = [error for card in cards for error in validate_literature_delta_card(card)]
    if errors:
        raise ValueError("; ".join(errors))
    card_ids = [str(card["card_id"]) for card in cards]
    if len(card_ids) != len(set(card_ids)):
        raise ValueError("literature Delta Card IDs must be unique")

    relevance = dict(card_relevance or {})
    unknown = set(relevance) - set(card_ids)
    if unknown:
        raise ValueError("card relevance contains unknown card IDs")
    for card_id, value in relevance.items():
        if not _finite(value) or not 0.0 < float(value) <= 1.0:
            raise ValueError(f"card relevance for {card_id} must be in (0, 1]")

    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for card in sorted(cards, key=lambda row: str(row["card_id"])):
        groups[str(card["operator_id"])].append(card)
    operators: list[dict[str, object]] = []
    for operator_id in sorted(groups):
        rows = groups[operator_id]
        precision = 0.0
        weighted_gain = 0.0
        sources: list[dict[str, object]] = []
        for card in rows:
            effect = card["effect"]
            weight = float(relevance.get(str(card["card_id"]), 1.0))
            card_precision = weight / float(effect["variance"])
            precision += card_precision
            weighted_gain += card_precision * float(effect["normalized_gain"])
            sources.append(_source_record(card, task_relevance=weight))
        literature = _posterior(weighted_gain / precision, 1.0 / precision, len(rows))
        operators.append(
            {
                "operator_id": operator_id,
                "origin": "literature",
                "baseline_variants": _unique_text(str(row["baseline"]) for row in rows),
                "modification_variants": _unique_text(
                    str(row["modification"]) for row in rows
                ),
                "mechanisms": [copy.deepcopy(row["mechanism"]) for row in rows],
                "applicability_conditions": _unique_text(
                    value for row in rows for value in row["applicability_conditions"]
                ),
                "failure_modes": _unique_text(
                    value for row in rows for value in row["failure_modes"]
                ),
                "sources": sources,
                "literature_posterior": literature,
                "task_likelihood": {
                    "observation_count": 0,
                    "precision": 0.0,
                    "precision_weighted_gain": 0.0,
                },
                "posterior": copy.deepcopy(literature),
            }
        )
    ordered_cards = sorted(cards, key=lambda row: str(row["card_id"]))
    base_mass = float(native_base_mass)
    prior: dict[str, object] = {
        "contract_version": LIVING_PRIOR_CONTRACT,
        "task_id": task_id,
        "round": 0,
        "task_context": task_context,
        "generation_policy": {
            "proposal_space": "open",
            "candidate_set": "unbounded",
            "controller_reranking": False,
            "native_base_mass": base_mass,
            "knowledge_mass": 1.0 - base_mass,
            "native_support_preserved": True,
        },
        "literature_snapshot_sha256": canonical_sha256(ordered_cards),
        "parent_prior_sha256": None,
        "operators": operators,
        "task_evidence": [],
    }
    prior_errors = validate_living_prior(prior)
    if prior_errors:
        raise ValueError("; ".join(prior_errors))
    return prior


def validate_living_prior(payload: object) -> list[str]:
    """Validate invariants needed for dynamic updates and open generation."""
    if not isinstance(payload, dict) or payload.get("contract_version") not in {
        LEGACY_LIVING_PRIOR_CONTRACT,
        LIVING_PRIOR_CONTRACT,
    }:
        return ["invalid living prior contract"]
    errors: list[str] = []
    expected_fields = (
        _PRIOR_FIELDS
        if payload["contract_version"] == LIVING_PRIOR_CONTRACT
        else _LEGACY_PRIOR_FIELDS
    )
    if set(payload) != expected_fields:
        errors.append("living prior fields do not match the contract")
    if not _text(payload.get("task_id")) or not _text(payload.get("task_context")):
        errors.append("living prior task identity and context must be non-empty")
    round_index = payload.get("round")
    if isinstance(round_index, bool) or not isinstance(round_index, int) or round_index < 0:
        errors.append("living prior round must be a non-negative integer")
    snapshot = payload.get("literature_snapshot_sha256")
    if not isinstance(snapshot, str) or _SHA256.fullmatch(snapshot) is None:
        errors.append("living prior literature snapshot hash must be sha256")
    parent = payload.get("parent_prior_sha256")
    if parent is not None and (not isinstance(parent, str) or _SHA256.fullmatch(parent) is None):
        errors.append("living prior parent hash must be null or sha256")

    policy = payload.get("generation_policy")
    if not isinstance(policy, dict) or set(policy) != _POLICY_FIELDS:
        errors.append("living prior generation policy fields do not match")
    else:
        native = policy.get("native_base_mass")
        knowledge = policy.get("knowledge_mass")
        if (
            policy.get("proposal_space") != "open"
            or policy.get("candidate_set") != "unbounded"
            or policy.get("controller_reranking") is not False
            or policy.get("native_support_preserved") is not True
        ):
            errors.append("living prior must preserve open native generation")
        if not _finite(native) or not 0.0 < float(native) <= 1.0:
            errors.append("living prior native base mass must be in (0, 1]")
        if not _finite(knowledge) or not 0.0 <= float(knowledge) < 1.0:
            errors.append("living prior knowledge mass must be in [0, 1)")
        if _finite(native) and _finite(knowledge) and not math.isclose(
            float(native) + float(knowledge), 1.0, abs_tol=1e-12
        ):
            errors.append("living prior generation masses must sum to one")

    operators = payload.get("operators")
    if not isinstance(operators, list) or not operators:
        errors.append("living prior requires at least one literature operator")
        operators = []
    operator_ids: list[str] = []
    source_card_ids: list[str] = []
    for operator in operators:
        if not isinstance(operator, dict) or set(operator) != _OPERATOR_FIELDS:
            errors.append("living prior operator fields do not match")
            continue
        if not _text(operator.get("operator_id")):
            errors.append("living prior operator ID must be non-empty")
        else:
            operator_ids.append(str(operator["operator_id"]))
        if operator.get("origin") not in {
            "literature",
            "native_discovery",
            "native_discovery_with_literature",
        }:
            errors.append("living prior operator origin is invalid")
        for field in (
            "baseline_variants",
            "modification_variants",
            "applicability_conditions",
        ):
            if not _string_list(operator.get(field), nonempty=True):
                errors.append(f"living prior {field} must be unique strings")
        if not _string_list(operator.get("failure_modes"), nonempty=False):
            errors.append("living prior failure modes must be unique strings")
        sources = operator.get("sources")
        if not isinstance(sources, list):
            errors.append("living prior operator sources must be a list")
        elif operator.get("origin") in {
            "literature",
            "native_discovery_with_literature",
        } and not sources:
            errors.append("literature-origin operator requires sources")
        elif operator.get("origin") == "native_discovery" and sources:
            errors.append("native-discovery operator must not claim literature sources")
        valid_source_records = isinstance(sources, list)
        if isinstance(sources, list):
            for source in sources:
                if not isinstance(source, dict) or set(source) != _SOURCE_RECORD_FIELDS:
                    errors.append("living prior source record fields do not match")
                    valid_source_records = False
                    continue
                source_card_ids.append(str(source.get("card_id")))
                relevance = source.get("task_relevance")
                if not _finite(relevance) or not 0.0 < float(relevance) <= 1.0:
                    errors.append("living prior source task relevance must be in (0, 1]")
                try:
                    reconstructed = _card_from_source_record(
                        str(operator.get("operator_id")), source
                    )
                except KeyError:
                    errors.append("living prior source record is incomplete")
                    valid_source_records = False
                    continue
                if validate_literature_delta_card(reconstructed):
                    errors.append("living prior source record is not a valid Delta Card")
                    valid_source_records = False
                elif source.get("card_sha256") != canonical_sha256(reconstructed):
                    errors.append("living prior source card hash mismatch")
                effect = source.get("effect")
                if isinstance(effect, dict) and (
                    source.get("normalized_gain") != effect.get("normalized_gain")
                    or source.get("variance") != effect.get("variance")
                ):
                    errors.append("living prior source effect projection mismatch")
        mechanisms = operator.get("mechanisms")
        if not isinstance(mechanisms, list) or not mechanisms:
            errors.append("living prior operator requires mechanisms")
        for field in ("literature_posterior", "posterior"):
            posterior = operator.get(field)
            if not isinstance(posterior, dict) or set(posterior) != {
                "mean",
                "variance",
                "evidence_count",
            }:
                errors.append(f"living prior {field} fields do not match")
                continue
            if not _finite(posterior.get("mean")):
                errors.append(f"living prior {field} mean must be finite")
            if not _finite(posterior.get("variance")) or float(posterior["variance"]) <= 0:
                errors.append(f"living prior {field} variance must be positive")
            count = posterior.get("evidence_count")
            minimum_count = 0 if field == "literature_posterior" else 1
            if (
                isinstance(count, bool)
                or not isinstance(count, int)
                or count < minimum_count
            ):
                errors.append(f"living prior {field} evidence count is invalid")
        likelihood = operator.get("task_likelihood")
        if not isinstance(likelihood, dict) or set(likelihood) != {
            "observation_count",
            "precision",
            "precision_weighted_gain",
        }:
            errors.append("living prior task likelihood fields do not match")
        else:
            count = likelihood.get("observation_count")
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                errors.append("living prior observation count must be non-negative")
            for field in ("precision", "precision_weighted_gain"):
                if not _finite(likelihood.get(field)):
                    errors.append(f"living prior task likelihood {field} must be finite")
            if _finite(likelihood.get("precision")) and float(likelihood["precision"]) < 0:
                errors.append("living prior task likelihood precision must be non-negative")
        literature = operator.get("literature_posterior")
        posterior = operator.get("posterior")
        if (
            valid_source_records
            and isinstance(sources, list)
            and isinstance(literature, dict)
            and set(literature) == {"mean", "variance", "evidence_count"}
        ):
            literature_count = literature.get("evidence_count")
            if isinstance(literature_count, bool) or not isinstance(
                literature_count, int
            ):
                pass
            elif literature_count != len(sources):
                errors.append("living prior literature evidence count mismatch")
            if sources:
                precision = sum(
                    float(source["task_relevance"]) / float(source["variance"])
                    for source in sources
                )
                expected_mean = sum(
                    float(source["task_relevance"])
                    / float(source["variance"])
                    * float(source["normalized_gain"])
                    for source in sources
                ) / precision
                if not math.isclose(
                    float(literature.get("mean", math.nan)),
                    expected_mean,
                    abs_tol=1e-12,
                ) or not math.isclose(
                    float(literature.get("variance", math.nan)),
                    1.0 / precision,
                    abs_tol=1e-12,
                ):
                    errors.append("living prior literature posterior does not match sources")
        if (
            isinstance(literature, dict)
            and isinstance(likelihood, dict)
            and isinstance(posterior, dict)
            and set(literature) == {"mean", "variance", "evidence_count"}
            and set(likelihood)
            == {"observation_count", "precision", "precision_weighted_gain"}
            and set(posterior) == {"mean", "variance", "evidence_count"}
        ):
            try:
                expected_posterior = _combined_effect_posterior(literature, likelihood)
            except (KeyError, TypeError, ValueError, ZeroDivisionError):
                errors.append("living prior posterior evidence is invalid")
            else:
                if (
                    posterior.get("evidence_count")
                    != expected_posterior["evidence_count"]
                    or not _finite(posterior.get("mean"))
                    or not _finite(posterior.get("variance"))
                    or not math.isclose(
                        float(posterior["mean"]),
                        float(expected_posterior["mean"]),
                        abs_tol=1e-12,
                    )
                    or not math.isclose(
                        float(posterior["variance"]),
                        float(expected_posterior["variance"]),
                        abs_tol=1e-12,
                    )
                ):
                    errors.append("living prior posterior does not match its evidence")
    if len(operator_ids) != len(set(operator_ids)):
        errors.append("living prior operator IDs must be unique")
    if operator_ids != sorted(operator_ids):
        errors.append("living prior operators must be sorted")
    if len(source_card_ids) != len(set(source_card_ids)):
        errors.append("living prior source card IDs must be globally unique")
    task_evidence = payload.get("task_evidence", [])
    if not isinstance(task_evidence, list):
        errors.append("living prior task evidence must be a list")
    else:
        evidence_rounds: list[int] = []
        evidence_hypotheses: list[tuple[int, str]] = []
        for evidence in task_evidence:
            if not isinstance(evidence, dict) or set(evidence) != _TASK_EVIDENCE_FIELDS:
                errors.append("living prior task evidence fields do not match")
                continue
            round_value = evidence.get("round")
            if (
                isinstance(round_value, bool)
                or not isinstance(round_value, int)
                or round_value < 1
            ):
                errors.append("living prior task evidence round must be positive")
            else:
                evidence_rounds.append(round_value)
            for field in (
                "hypothesis_id",
                "operator_id",
                "mechanism_assessment",
                "failure_analysis",
                "observed_at",
            ):
                if not _text(evidence.get(field)):
                    errors.append(f"living prior task evidence {field} must be non-empty")
            digest = evidence.get("hypothesis_sha256")
            if not isinstance(digest, str) or _SHA256.fullmatch(digest) is None:
                errors.append("living prior task evidence hypothesis hash must be sha256")
            if isinstance(round_value, int) and not isinstance(round_value, bool) and _text(
                evidence.get("hypothesis_id")
            ):
                evidence_hypotheses.append(
                    (round_value, str(evidence["hypothesis_id"]))
                )
            if evidence.get("operator_id") not in operator_ids:
                errors.append("living prior task evidence operator is unknown")
            for field in (
                "baseline_value",
                "candidate_value",
                "normalized_gain",
                "variance",
            ):
                if not _finite(evidence.get(field)):
                    errors.append(f"living prior task evidence {field} must be finite")
            if _finite(evidence.get("normalized_gain")) and not -1.0 <= float(
                evidence["normalized_gain"]
            ) <= 1.0:
                errors.append("living prior task evidence gain must be in [-1, 1]")
            if _finite(evidence.get("variance")) and float(evidence["variance"]) <= 0:
                errors.append("living prior task evidence variance must be positive")
            expected_status = (
                "startup_predictive_association"
                if evidence.get("round") == 1
                else "incremental_predictive_association"
            )
            if evidence.get("attribution_status") != expected_status:
                errors.append("living prior task evidence attribution status is invalid")
        if evidence_rounds != sorted(evidence_rounds):
            errors.append("living prior task evidence must be ordered by round")
        if len(evidence_hypotheses) != len(set(evidence_hypotheses)):
            errors.append("living prior task evidence round-hypothesis pairs must be unique")
    return errors


def validate_living_prior_observation(payload: object) -> list[str]:
    """Validate one attributable task result before updating the local posterior."""
    if not isinstance(payload, dict) or payload.get("contract_version") != OBSERVATION_CONTRACT:
        return ["invalid living prior observation contract"]
    errors: list[str] = []
    if set(payload) != _OBSERVATION_FIELDS:
        errors.append("living prior observation fields do not match the contract")
    for field in (
        "task_id",
        "hypothesis_id",
        "operator_id",
        "metric",
        "normalization",
        "mechanism_assessment",
        "failure_analysis",
        "observed_at",
    ):
        if not _text(payload.get(field)):
            errors.append(f"living prior observation {field} must be non-empty")
    round_index = payload.get("round")
    if isinstance(round_index, bool) or not isinstance(round_index, int) or round_index < 1:
        errors.append("living prior observation round must be positive")
    digest = payload.get("hypothesis_sha256")
    if not isinstance(digest, str) or _SHA256.fullmatch(digest) is None:
        errors.append("living prior observation hypothesis hash must be sha256")
    if payload.get("metric_direction") not in {"increase", "decrease"}:
        errors.append("living prior observation metric direction is invalid")
    for field in (
        "baseline_value",
        "candidate_value",
        "normalized_gain",
        "normalization_scale",
    ):
        if not _finite(payload.get(field)):
            errors.append(f"living prior observation {field} must be finite")
    gain = payload.get("normalized_gain")
    if _finite(gain) and not -1.0 <= float(gain) <= 1.0:
        errors.append("living prior observation normalized gain must be in [-1, 1]")
    variance = payload.get("variance")
    if not _finite(variance) or float(variance) <= 0.0:
        errors.append("living prior observation variance must be positive")
    scale = payload.get("normalization_scale")
    if not _finite(scale) or float(scale) <= 0.0:
        errors.append("living prior observation normalization scale must be positive")
    if all(
        _finite(payload.get(field))
        for field in (
            "baseline_value",
            "candidate_value",
            "normalized_gain",
            "normalization_scale",
        )
    ) and payload.get("metric_direction") in {"increase", "decrease"}:
        improvement = (
            float(payload["candidate_value"]) - float(payload["baseline_value"])
            if payload["metric_direction"] == "increase"
            else float(payload["baseline_value"]) - float(payload["candidate_value"])
        )
        expected_gain = min(1.0, max(-1.0, improvement / float(scale)))
        if not math.isclose(
            float(payload["normalized_gain"]), expected_gain, abs_tol=1e-12
        ):
            errors.append("living prior observation normalized gain mismatch")
    if payload.get("attributable") is not True:
        errors.append("living prior observation must be attributable")
    definition = payload.get("operator_definition")
    if definition is not None:
        if not isinstance(definition, dict) or set(definition) != _OPERATOR_DEFINITION_FIELDS:
            errors.append("living prior operator definition fields do not match")
        else:
            if definition.get("operator_id") != payload.get("operator_id"):
                errors.append("living prior operator definition ID mismatch")
            for field in ("operator_id", "baseline", "modification"):
                if not _text(definition.get(field)):
                    errors.append(f"living prior operator definition {field} must be non-empty")
            mechanism = definition.get("mechanism")
            if not isinstance(mechanism, dict) or set(mechanism) != _MECHANISM_FIELDS:
                errors.append("living prior operator definition mechanism is invalid")
            else:
                if not _text(mechanism.get("summary")) or not _string_list(
                    mechanism.get("causal_chain"), nonempty=True
                ):
                    errors.append("living prior operator definition mechanism is incomplete")
            if not _string_list(definition.get("applicability_conditions"), nonempty=True):
                errors.append("living prior operator definition applicability is invalid")
            if not _string_list(definition.get("failure_modes"), nonempty=False):
                errors.append("living prior operator definition failure modes are invalid")
    return errors


def _validate_update_record(payload: object) -> list[str]:
    if not isinstance(payload, dict) or payload.get("contract_version") != UPDATE_CONTRACT:
        return ["invalid living prior update contract"]
    errors: list[str] = []
    if set(payload) != _UPDATE_FIELDS:
        errors.append("living prior update fields do not match the contract")
    for field in ("event_id", "task_id", "operator_id", "recorded_at"):
        if not _text(payload.get(field)):
            errors.append(f"living prior update {field} must be non-empty")
    if payload.get("event_type") not in {"task_observation", "literature_ingested"}:
        errors.append("living prior update event type is invalid")
    for field in (
        "previous_prior_sha256",
        "input_sha256",
        "next_prior_sha256",
    ):
        value = payload.get(field)
        if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
            errors.append(f"living prior update {field} must be sha256")
    previous_update = payload.get("previous_update_sha256")
    if previous_update is not None and (
        not isinstance(previous_update, str) or _SHA256.fullmatch(previous_update) is None
    ):
        errors.append("living prior previous update hash must be null or sha256")
    return errors


def update_living_prior_from_observation(
    prior: dict[str, Any],
    observation: dict[str, Any],
    *,
    previous_update_sha256: str | None = None,
) -> tuple[dict[str, object], dict[str, object]]:
    """Apply one conjugate Gaussian task update to the used operator only."""
    errors = [
        *validate_living_prior(prior),
        *validate_living_prior_observation(observation),
    ]
    if errors:
        raise ValueError("; ".join(errors))
    if previous_update_sha256 is not None and _SHA256.fullmatch(previous_update_sha256) is None:
        raise ValueError("previous_update_sha256 must be null or sha256")
    if observation["task_id"] != prior["task_id"]:
        raise ValueError("living prior observation task mismatch")
    if observation["round"] != int(prior["round"]) + 1:
        raise ValueError("living prior observation must use the next round")
    matches = [
        row for row in prior["operators"] if row["operator_id"] == observation["operator_id"]
    ]
    definition = observation["operator_definition"]
    if len(matches) == 1 and definition is not None:
        raise ValueError("known living-prior operator definition must be null")
    if not matches and definition is None:
        raise ValueError("new living-prior operator requires a definition")
    if len(matches) > 1:
        raise ValueError("living prior operator ID is ambiguous")

    next_prior = copy.deepcopy(prior)
    next_prior["round"] = observation["round"]
    next_prior["parent_prior_sha256"] = canonical_sha256(prior)
    if not matches:
        assert isinstance(definition, dict)
        next_prior["operators"].append(
            {
                "operator_id": definition["operator_id"],
                "origin": "native_discovery",
                "baseline_variants": [definition["baseline"]],
                "modification_variants": [definition["modification"]],
                "mechanisms": [copy.deepcopy(definition["mechanism"])],
                "applicability_conditions": copy.deepcopy(
                    definition["applicability_conditions"]
                ),
                "failure_modes": copy.deepcopy(definition["failure_modes"]),
                "sources": [],
                "literature_posterior": _posterior(0.0, 1.0, 0),
                "task_likelihood": {
                    "observation_count": 0,
                    "precision": 0.0,
                    "precision_weighted_gain": 0.0,
                },
                "posterior": _posterior(0.0, 1.0, 0),
            }
        )
        next_prior["operators"].sort(key=lambda row: str(row["operator_id"]))
    for operator in next_prior["operators"]:
        if operator["operator_id"] != observation["operator_id"]:
            continue
        task = operator["task_likelihood"]
        observation_precision = 1.0 / float(observation["variance"])
        task["observation_count"] = int(task["observation_count"]) + 1
        task["precision"] = float(task["precision"]) + observation_precision
        task["precision_weighted_gain"] = (
            float(task["precision_weighted_gain"])
            + observation_precision * float(observation["normalized_gain"])
        )
        operator["posterior"] = _combined_effect_posterior(
            operator["literature_posterior"], task
        )

    if next_prior["contract_version"] == LIVING_PRIOR_CONTRACT:
        next_prior["task_evidence"].append(
            {
                "round": observation["round"],
                "hypothesis_id": observation["hypothesis_id"],
                "hypothesis_sha256": observation["hypothesis_sha256"],
                "operator_id": observation["operator_id"],
                "baseline_value": observation["baseline_value"],
                "candidate_value": observation["candidate_value"],
                "normalized_gain": observation["normalized_gain"],
                "variance": observation["variance"],
                "attribution_status": (
                    "startup_predictive_association"
                    if observation["round"] == 1
                    else "incremental_predictive_association"
                ),
                "mechanism_assessment": observation["mechanism_assessment"],
                "failure_analysis": observation["failure_analysis"],
                "observed_at": observation["observed_at"],
            }
        )

    next_errors = validate_living_prior(next_prior)
    if next_errors:
        raise ValueError("; ".join(next_errors))
    previous_hash = canonical_sha256(prior)
    input_hash = canonical_sha256(observation)
    event_seed = {
        "event_type": "task_observation",
        "previous_prior_sha256": previous_hash,
        "input_sha256": input_hash,
    }
    update: dict[str, object] = {
        "contract_version": UPDATE_CONTRACT,
        "event_id": f"U-{canonical_sha256(event_seed)[:20]}",
        "event_type": "task_observation",
        "task_id": prior["task_id"],
        "round": observation["round"],
        "operator_id": observation["operator_id"],
        "previous_prior_sha256": previous_hash,
        "input_sha256": input_hash,
        "next_prior_sha256": canonical_sha256(next_prior),
        "previous_update_sha256": previous_update_sha256,
        "recorded_at": observation["observed_at"],
    }
    update_errors = _validate_update_record(update)
    if update_errors:
        raise ValueError("; ".join(update_errors))
    return next_prior, update


def update_living_prior_from_literature(
    prior: dict[str, Any],
    card: dict[str, Any],
    *,
    previous_update_sha256: str | None = None,
) -> tuple[dict[str, object], dict[str, object]]:
    """Ingest a new paper while retaining all task-local observations."""
    errors = [*validate_living_prior(prior), *validate_literature_delta_card(card)]
    if errors:
        raise ValueError("; ".join(errors))
    if previous_update_sha256 is not None and _SHA256.fullmatch(previous_update_sha256) is None:
        raise ValueError("previous_update_sha256 must be null or sha256")
    known_card_ids = {
        str(source["card_id"])
        for operator in prior["operators"]
        for source in operator["sources"]
    }
    if card["card_id"] in known_card_ids:
        raise ValueError("literature Delta Card was already ingested")
    matches = [
        row for row in prior["operators"] if row["operator_id"] == card["operator_id"]
    ]
    if len(matches) > 1:
        raise ValueError("new literature operator ID is ambiguous")

    next_prior = copy.deepcopy(prior)
    previous_hash = canonical_sha256(prior)
    card_hash = canonical_sha256(card)
    next_prior["parent_prior_sha256"] = previous_hash
    next_prior["literature_snapshot_sha256"] = canonical_sha256(
        {
            "previous_snapshot_sha256": prior["literature_snapshot_sha256"],
            "ingested_card_sha256": card_hash,
        }
    )
    if not matches:
        next_prior["operators"].append(
            {
                "operator_id": card["operator_id"],
                "origin": "literature",
                "baseline_variants": [],
                "modification_variants": [],
                "mechanisms": [],
                "applicability_conditions": [],
                "failure_modes": [],
                "sources": [],
                "literature_posterior": _posterior(0.0, 1.0, 0),
                "task_likelihood": {
                    "observation_count": 0,
                    "precision": 0.0,
                    "precision_weighted_gain": 0.0,
                },
                "posterior": _posterior(0.0, 1.0, 0),
            }
        )
        next_prior["operators"].sort(key=lambda row: str(row["operator_id"]))
    for operator in next_prior["operators"]:
        if operator["operator_id"] != card["operator_id"]:
            continue
        effect = card["effect"]
        source = card["source"]
        literature = operator["literature_posterior"]
        old_precision = (
            1.0 / float(literature["variance"])
            if int(literature["evidence_count"]) > 0
            else 0.0
        )
        new_precision = 1.0 / float(effect["variance"])
        total_literature_precision = old_precision + new_precision
        operator["literature_posterior"] = _posterior(
            (
                old_precision * float(literature["mean"])
                + new_precision * float(effect["normalized_gain"])
            )
            / total_literature_precision,
            1.0 / total_literature_precision,
            int(literature["evidence_count"]) + 1,
        )
        if operator["origin"] == "native_discovery":
            operator["origin"] = "native_discovery_with_literature"
        operator["baseline_variants"] = _unique_text(
            [*operator["baseline_variants"], str(card["baseline"])]
        )
        operator["modification_variants"] = _unique_text(
            [*operator["modification_variants"], str(card["modification"])]
        )
        operator["mechanisms"].append(copy.deepcopy(card["mechanism"]))
        operator["applicability_conditions"] = _unique_text(
            [*operator["applicability_conditions"], *card["applicability_conditions"]]
        )
        operator["failure_modes"] = _unique_text(
            [*operator["failure_modes"], *card["failure_modes"]]
        )
        operator["sources"].append(_source_record(card, task_relevance=1.0))
        operator["posterior"] = _combined_effect_posterior(
            operator["literature_posterior"], operator["task_likelihood"]
        )

    next_errors = validate_living_prior(next_prior)
    if next_errors:
        raise ValueError("; ".join(next_errors))
    event_seed = {
        "event_type": "literature_ingested",
        "previous_prior_sha256": previous_hash,
        "input_sha256": card_hash,
    }
    update: dict[str, object] = {
        "contract_version": UPDATE_CONTRACT,
        "event_id": f"U-{canonical_sha256(event_seed)[:20]}",
        "event_type": "literature_ingested",
        "task_id": prior["task_id"],
        "round": prior["round"],
        "operator_id": card["operator_id"],
        "previous_prior_sha256": previous_hash,
        "input_sha256": card_hash,
        "next_prior_sha256": canonical_sha256(next_prior),
        "previous_update_sha256": previous_update_sha256,
        "recorded_at": source["retrieved_at"],
    }
    update_errors = _validate_update_record(update)
    if update_errors:
        raise ValueError("; ".join(update_errors))
    return next_prior, update


def validate_living_prior_transition(
    previous: dict[str, Any],
    update_input: dict[str, Any],
    next_prior: dict[str, Any],
    update: dict[str, Any],
) -> list[str]:
    """Verify an immutable update record against both endpoint states."""
    errors = _validate_update_record(update)
    if errors:
        return errors
    try:
        if update.get("event_type") == "task_observation":
            expected_prior, expected_update = update_living_prior_from_observation(
                previous,
                update_input,
                previous_update_sha256=update.get("previous_update_sha256"),
            )
        elif update.get("event_type") == "literature_ingested":
            expected_prior, expected_update = update_living_prior_from_literature(
                previous,
                update_input,
                previous_update_sha256=update.get("previous_update_sha256"),
            )
        else:
            return ["unsupported living prior transition event type"]
    except ValueError as exc:
        return [f"invalid living prior transition: {exc}"]
    if canonical_sha256(next_prior) != canonical_sha256(expected_prior):
        errors.append("living prior transition next state mismatch")
    if canonical_sha256(update) != canonical_sha256(expected_update):
        errors.append("living prior transition update record mismatch")
    return errors
