#!/usr/bin/env python3
"""Bounded prior re-ranking over an unchanged native candidate sample."""

from __future__ import annotations

import math
from typing import Any

from scripts.task_belief_contracts import (
    canonical_sha256,
    validate_hypothesis_registration,
)


NATIVE_HYPOTHESES_CONTRACT = "egab.native_hypotheses.v2"
PRIOR_SCORES_CONTRACT = "egab.prior_scores.v1"
PRIOR_SELECTION_CONTRACT = "egab.prior_selection.v1"
PRIOR_WEIGHT = 0.2
NATIVE_CANDIDATE_COUNT = 3
ALLOWED_ARMS = {"NATIVE", "STATIC_EGAB", "DYNAMIC_EGAB", "SHUFFLED_DYNAMIC"}


def _finite_number(value: object) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def _validate_native_payload(payload: object) -> tuple[list[dict[str, Any]], dict[str, float]]:
    if not isinstance(payload, dict) or set(payload) != {
        "contract_version",
        "task_id",
        "round",
        "hypotheses",
        "native_scores",
    }:
        raise ValueError("invalid native hypotheses payload")
    if payload.get("contract_version") != NATIVE_HYPOTHESES_CONTRACT:
        raise ValueError("invalid native hypotheses contract")
    task_id = payload.get("task_id")
    round_index = payload.get("round")
    if not isinstance(task_id, str) or not task_id.strip():
        raise ValueError("native task_id must be non-empty")
    if not isinstance(round_index, int) or isinstance(round_index, bool) or round_index < 1:
        raise ValueError("native round must be positive")
    hypotheses = payload.get("hypotheses")
    if not isinstance(hypotheses, list) or len(hypotheses) != NATIVE_CANDIDATE_COUNT:
        raise ValueError(f"native hypotheses must contain exactly {NATIVE_CANDIDATE_COUNT} candidates")
    ids: list[str] = []
    normalized: list[dict[str, Any]] = []
    for hypothesis in hypotheses:
        errors = validate_hypothesis_registration(hypothesis)
        if errors or not isinstance(hypothesis, dict):
            raise ValueError("invalid native hypothesis")
        if hypothesis.get("origin") != "native_unlinked" or hypothesis.get("primary_claim_id") is not None:
            raise ValueError("all candidates must remain native and unlinked")
        if hypothesis.get("task_id") != task_id or hypothesis.get("round") != round_index:
            raise ValueError("native hypothesis task or round mismatch")
        hypothesis_id = str(hypothesis.get("hypothesis_id") or "")
        ids.append(hypothesis_id)
        normalized.append(hypothesis)
    if len(set(ids)) != NATIVE_CANDIDATE_COUNT:
        raise ValueError("native hypothesis IDs must be unique")

    rows = payload.get("native_scores")
    if not isinstance(rows, list) or len(rows) != NATIVE_CANDIDATE_COUNT:
        raise ValueError("native scores must cover every candidate")
    scores: dict[str, float] = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"hypothesis_id", "score"}:
            raise ValueError("invalid native score")
        hypothesis_id = str(row.get("hypothesis_id") or "")
        score = row.get("score")
        if hypothesis_id in scores or not _finite_number(score) or not 0 <= float(score) <= 1:
            raise ValueError("native score must be unique, finite, and in [0, 1]")
        scores[hypothesis_id] = float(score)
    if set(scores) != set(ids):
        raise ValueError("native scores must exactly match native candidates")
    return normalized, scores


def candidate_set_sha256(native_payload: object) -> str:
    _validate_native_payload(native_payload)
    return canonical_sha256(native_payload)


def _validate_prior_payload(
    payload: object,
    native_payload: dict[str, Any],
    candidate_ids: set[str],
) -> dict[str, float]:
    if not isinstance(payload, dict) or set(payload) != {
        "contract_version",
        "task_id",
        "round",
        "candidate_set_sha256",
        "scores",
    }:
        raise ValueError("invalid prior scores payload")
    if payload.get("contract_version") != PRIOR_SCORES_CONTRACT:
        raise ValueError("invalid prior scores contract")
    if payload.get("task_id") != native_payload.get("task_id") or payload.get("round") != native_payload.get("round"):
        raise ValueError("prior scores task or round mismatch")
    if payload.get("candidate_set_sha256") != candidate_set_sha256(native_payload):
        raise ValueError("prior scores candidate set hash mismatch")
    rows = payload.get("scores")
    if not isinstance(rows, list):
        raise ValueError("prior scores must be a list")
    scores: dict[str, float] = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {
            "hypothesis_id",
            "prior_score",
            "evidence_ids",
        }:
            raise ValueError("invalid prior score record")
        hypothesis_id = str(row.get("hypothesis_id") or "")
        prior_score = row.get("prior_score")
        evidence_ids = row.get("evidence_ids")
        if hypothesis_id in scores:
            raise ValueError("prior score IDs must be unique")
        if not _finite_number(prior_score) or not -1 <= float(prior_score) <= 1:
            raise ValueError("prior_score must be finite and in [-1, 1]")
        if not isinstance(evidence_ids, list) or not all(
            isinstance(value, str) and value.strip() for value in evidence_ids
        ):
            raise ValueError("evidence_ids must be a string list")
        scores[hypothesis_id] = float(prior_score)
    if set(scores) != candidate_ids:
        raise ValueError("prior score IDs must exactly match native candidates")
    return scores


def rerank_native_candidates(
    native_payload: dict[str, Any],
    prior_payload: dict[str, Any],
    *,
    arm: str,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Return one original candidate and an auditable bounded-score decision."""
    if arm not in ALLOWED_ARMS:
        raise ValueError(f"unsupported arm: {arm}")
    hypotheses, native_scores = _validate_native_payload(native_payload)
    ids = {str(row["hypothesis_id"]) for row in hypotheses}
    prior_scores = _validate_prior_payload(prior_payload, native_payload, ids)
    if arm == "NATIVE" and any(score != 0.0 for score in prior_scores.values()):
        raise ValueError("NATIVE requires zero prior scores")

    ordered_ids = [str(row["hypothesis_id"]) for row in hypotheses]
    native_choice = max(ordered_ids, key=lambda value: native_scores[value])
    final_scores = {
        hypothesis_id: round(
            native_scores[hypothesis_id] + PRIOR_WEIGHT * prior_scores[hypothesis_id],
            12,
        )
        for hypothesis_id in ordered_ids
    }
    selected_id = max(ordered_ids, key=lambda value: final_scores[value])
    selected = next(
        row for row in hypotheses if str(row["hypothesis_id"]) == selected_id
    )
    selection = {
        "contract_version": PRIOR_SELECTION_CONTRACT,
        "task_id": native_payload["task_id"],
        "round": native_payload["round"],
        "arm": arm,
        "candidate_set_sha256": candidate_set_sha256(native_payload),
        "prior_weight": PRIOR_WEIGHT,
        "selected_hypothesis_id": selected_id,
        "native_score": native_scores[selected_id],
        "prior_score": prior_scores[selected_id],
        "final_score": final_scores[selected_id],
        "native_rank_changed": selected_id != native_choice,
    }
    return selected, selection
