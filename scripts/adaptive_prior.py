#!/usr/bin/env python3
"""Deterministic public-feedback state for adaptive evidence-guided priors."""

from __future__ import annotations

import math
from copy import deepcopy
from pathlib import Path
from typing import Any

try:
    from scripts.prior_protocol import (
        CARD_STATES,
        high_risk_text_findings,
        is_sha256,
        nonempty_text,
        sha256_payload,
    )
except ModuleNotFoundError:
    from prior_protocol import (
        CARD_STATES,
        high_risk_text_findings,
        is_sha256,
        nonempty_text,
        sha256_payload,
    )


RUNTIME_STATE_VERSION = "egab.prior_runtime_state.v1"
PORTFOLIO_VERSION = "egab.candidate_portfolio.v1"
RUNTIME_EVENT_VERSION = "egab.prior_runtime_event.v1"
ADAPTIVE_ARM = "ADAPTIVE_PRIOR"

ACTIVE_CARD_STATES = {"unresolved", "supported"}
OBSERVATION_QUALITIES = {"valid", "ambiguous", "invalid", "missing"}
CARD_OUTCOMES = {
    "supported",
    "contradicted",
    "ambiguous",
    "retired",
    "reactivated",
    "no_change",
}
BRANCH_TYPES = {"baseline", "prior_guided", "outside_prior", "composition"}
CANDIDATE_STATUSES = {"incumbent", "retained", "rejected", "invalid"}
GATES = {"cold_start", "normal", "stagnation", "backoff", "finalized"}
SUGGESTION_MODES = {"diagnose", "explore", "compose", "finalize", "backoff"}


def finite_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(float(value))
    )


def nonnegative_number(value: Any) -> bool:
    return finite_number(value) and float(value) >= 0


def probability(value: Any, *, allow_one: bool = True) -> bool:
    if not finite_number(value):
        return False
    upper_ok = float(value) <= 1 if allow_one else float(value) < 1
    return float(value) >= 0 and upper_ok


def integer(value: Any, *, minimum: int = 0) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= minimum


def string_list(value: Any) -> bool:
    return (
        isinstance(value, list)
        and all(nonempty_text(item) for item in value)
        and len(value) == len(set(value))
    )


def validation(errors: list[str], **stats: Any) -> dict[str, Any]:
    return {"status": "ok" if not errors else "failed", "errors": errors, "stats": stats}


def require_object(
    payload: Any,
    *,
    required: set[str],
    prefix: str,
    errors: list[str],
) -> bool:
    if not isinstance(payload, dict):
        errors.append(f"{prefix} must be an object")
        return False
    missing = sorted(required - set(payload))
    unexpected = sorted(set(payload) - required)
    for field in missing:
        errors.append(f"{prefix} missing {field}")
    for field in unexpected:
        errors.append(f"{prefix} contains unexpected field {field}")
    return not missing and not unexpected


def valid_relative_ref(value: Any) -> bool:
    if value is None:
        return True
    if not nonempty_text(value):
        return False
    path = Path(value)
    return not path.is_absolute() and ".." not in path.parts


def better_score(candidate: float, incumbent: float | None, direction: str) -> bool:
    if incumbent is None:
        return True
    return candidate > incumbent if direction == "higher" else candidate < incumbent


def manifest_hash(manifest: dict[str, Any]) -> str:
    return sha256_payload(manifest)


def global_influence(policy: dict[str, Any], valid_observation_count: int) -> float:
    if policy["gate"] in {"backoff", "finalized"}:
        return 0.0
    value = (
        float(policy["gate_multiplier"])
        * float(policy["lambda_0"])
        * float(policy["beta"])
        / (float(policy["beta"]) + valid_observation_count)
    )
    return round(value, 12)


def card_influence(card: dict[str, Any], global_value: float) -> float:
    if card["state"] not in ACTIVE_CARD_STATES:
        return 0.0
    value = global_value * float(card["decision_relevance"]) / (1 + int(card["use_count"]))
    return round(value, 12)


def initial_candidate_portfolio(
    bundle: dict[str, Any],
    manifest: dict[str, Any],
    *,
    score_direction: str,
    baseline_candidate_id: str = "baseline",
    baseline_score: float | None = None,
    baseline_artifact_ref: str | None = None,
    baseline_artifact_hash: str | None = None,
) -> dict[str, Any]:
    if score_direction not in {"higher", "lower"}:
        raise ValueError("score_direction must be higher or lower")
    if not nonempty_text(baseline_candidate_id):
        raise ValueError("baseline_candidate_id must be non-empty")
    if baseline_score is not None and not finite_number(baseline_score):
        raise ValueError("baseline_score must be finite when provided")
    if not valid_relative_ref(baseline_artifact_ref):
        raise ValueError("baseline_artifact_ref must be a safe relative path")
    if (baseline_artifact_ref is None) != (baseline_artifact_hash is None):
        raise ValueError("baseline artifact ref and hash must be provided together")
    if baseline_artifact_hash is not None and not is_sha256(baseline_artifact_hash):
        raise ValueError("baseline_artifact_hash must be a sha256 digest")
    node = {
        "candidate_id": baseline_candidate_id,
        "round": 0,
        "parent_ids": [],
        "branch_type": "baseline",
        "status": "incumbent",
        "artifact_ref": baseline_artifact_ref,
        "artifact_hash": baseline_artifact_hash,
        "hypothesis": "Task-provided baseline reference.",
        "rival": "A legal experimental change improves the task-native endpoint.",
        "changed_dimensions": [],
        "target_card_ids": [],
        "public_score": float(baseline_score) if baseline_score is not None else None,
        "observation_id": None,
    }
    return {
        "contract_version": PORTFOLIO_VERSION,
        "task_id": bundle["task_id"],
        "prior_manifest_hash": manifest_hash(manifest),
        "arm": ADAPTIVE_ARM,
        "status": "running",
        "score_direction": score_direction,
        "baseline_candidate_id": baseline_candidate_id,
        "incumbent_candidate_id": baseline_candidate_id,
        "nodes": [node],
    }


def ranked_cards(state: dict[str, Any]) -> list[dict[str, Any]]:
    return sorted(
        (card for card in state["cards"] if float(card["influence"]) > 0),
        key=lambda card: (-float(card["influence"]), card["card_id"]),
    )


def build_suggestion(state: dict[str, Any], portfolio: dict[str, Any]) -> dict[str, Any]:
    if state["status"] == "finalized" or (
        state["round"] > 0
        and float(state["budget"]["remaining"])
        <= float(state["budget"]["finalization_reserve"])
    ):
        return {
            "mode": "finalize",
            "recommended_card_ids": [],
            "outside_prior_required": False,
            "reason": "The run is finalized or only the frozen finalization reserve remains.",
        }
    cards = ranked_cards(state)
    recommended = [card["card_id"] for card in cards[:2]]
    if not cards:
        return {
            "mode": "backoff",
            "recommended_card_ids": [],
            "outside_prior_required": True,
            "reason": "No card retains positive influence; continue native or outside-prior search.",
        }
    if state["policy"]["gate"] == "stagnation":
        return {
            "mode": "explore",
            "recommended_card_ids": recommended,
            "outside_prior_required": True,
            "reason": "Valid non-improving observations reached the frozen stagnation window.",
        }
    retained_nonbaseline = [
        node
        for node in portfolio["nodes"]
        if node["branch_type"] != "baseline" and node["status"] in {"incumbent", "retained"}
    ]
    supported = [card for card in cards if card["state"] == "supported"]
    if supported and len(retained_nonbaseline) >= 2:
        return {
            "mode": "compose",
            "recommended_card_ids": recommended,
            "outside_prior_required": True,
            "reason": "Multiple retained branches are available for an explicit composition test.",
        }
    return {
        "mode": "diagnose",
        "recommended_card_ids": recommended,
        "outside_prior_required": True,
        "reason": "Test a high-influence unresolved distinction while preserving an outside-prior branch.",
    }


def initial_runtime_state(
    bundle: dict[str, Any],
    manifest: dict[str, Any],
    portfolio: dict[str, Any],
    *,
    lambda_0: float = 0.5,
    beta: float = 2.0,
    normal_gate_multiplier: float = 0.25,
    stagnation_window: int = 2,
    finalization_reserve: float = 0.0,
) -> dict[str, Any]:
    if not probability(lambda_0, allow_one=False):
        raise ValueError("lambda_0 must be in [0, 1)")
    if not finite_number(beta) or float(beta) <= 0:
        raise ValueError("beta must be positive")
    if not probability(normal_gate_multiplier):
        raise ValueError("normal_gate_multiplier must be in [0, 1]")
    if not integer(stagnation_window, minimum=1):
        raise ValueError("stagnation_window must be a positive integer")
    total = float(bundle["runtime"]["budget"])
    if not nonnegative_number(finalization_reserve) or float(finalization_reserve) >= total:
        raise ValueError("finalization_reserve must be non-negative and smaller than the budget")
    cards = []
    for source in bundle["cards"]:
        cards.append(
            {
                "card_id": source["card_id"],
                "state": source["state"],
                "decision_relevance": float(source["priority"]["decision_relevance"]),
                "use_count": 0,
                "evidence_count": int(source["evidence_count"]),
                "contradiction_count": int(source["contradiction_count"]),
                "influence": 0.0,
                "last_public_observation_id": None,
                "next_test": source["test"]["design"],
                "override_reason": None,
            }
        )
    state = {
        "contract_version": RUNTIME_STATE_VERSION,
        "task_id": bundle["task_id"],
        "prior_manifest_hash": manifest_hash(manifest),
        "arm": ADAPTIVE_ARM,
        "status": "running",
        "round": 0,
        "valid_observation_count": 0,
        "budget": {
            "total": total,
            "consumed": 0.0,
            "remaining": total,
            "unit": bundle["runtime"]["budget_unit"],
            "finalization_reserve": float(finalization_reserve),
        },
        "policy": {
            "lambda_0": float(lambda_0),
            "beta": float(beta),
            "normal_gate_multiplier": float(normal_gate_multiplier),
            "stagnation_window": stagnation_window,
            "gate": "cold_start",
            "gate_multiplier": 1.0,
            "global_influence": 0.0,
            "no_improvement_count": 0,
        },
        "cards": cards,
        "suggestion": {},
        "public_event_hashes": [],
        "portfolio_hash": sha256_payload(portfolio),
    }
    if not any(card["state"] in ACTIVE_CARD_STATES for card in cards):
        state["policy"]["gate"] = "backoff"
        state["policy"]["gate_multiplier"] = 0.0
    state["policy"]["global_influence"] = global_influence(state["policy"], 0)
    for card in state["cards"]:
        card["influence"] = card_influence(card, state["policy"]["global_influence"])
    state["suggestion"] = build_suggestion(state, portfolio)
    return state


def validate_candidate_node(
    node: Any,
    *,
    prefix: str,
    seen_ids: set[str],
    card_ids: set[str] | None,
) -> list[str]:
    errors: list[str] = []
    fields = {
        "candidate_id",
        "round",
        "parent_ids",
        "branch_type",
        "status",
        "artifact_ref",
        "artifact_hash",
        "hypothesis",
        "rival",
        "changed_dimensions",
        "target_card_ids",
        "public_score",
        "observation_id",
    }
    if not require_object(node, required=fields, prefix=prefix, errors=errors):
        return errors
    candidate_id = node["candidate_id"]
    if not nonempty_text(candidate_id):
        errors.append(f"{prefix}.candidate_id must be non-empty")
    elif candidate_id in seen_ids:
        errors.append(f"{prefix}.candidate_id is duplicated: {candidate_id}")
    if not integer(node["round"]):
        errors.append(f"{prefix}.round must be a non-negative integer")
    if not string_list(node["parent_ids"]):
        errors.append(f"{prefix}.parent_ids must contain unique non-empty strings")
    else:
        for parent_id in node["parent_ids"]:
            if parent_id not in seen_ids:
                errors.append(f"{prefix}.parent_ids references an unknown or later node: {parent_id}")
    if node["branch_type"] not in BRANCH_TYPES:
        errors.append(f"{prefix}.branch_type is invalid")
    if node["status"] not in CANDIDATE_STATUSES:
        errors.append(f"{prefix}.status is invalid")
    if not valid_relative_ref(node["artifact_ref"]):
        errors.append(f"{prefix}.artifact_ref must be null or a safe relative path")
    if (node["artifact_ref"] is None) != (node["artifact_hash"] is None):
        errors.append(f"{prefix} artifact_ref and artifact_hash must be null or present together")
    if node["artifact_hash"] is not None and not is_sha256(node["artifact_hash"]):
        errors.append(f"{prefix}.artifact_hash must be a sha256 digest")
    for field in ["hypothesis", "rival"]:
        if not nonempty_text(node[field]):
            errors.append(f"{prefix}.{field} must be non-empty text")
    for field in ["changed_dimensions", "target_card_ids"]:
        if not string_list(node[field]):
            errors.append(f"{prefix}.{field} must contain unique non-empty strings")
    if card_ids is not None and isinstance(node["target_card_ids"], list):
        unknown = sorted(set(node["target_card_ids"]) - card_ids)
        if unknown:
            errors.append(f"{prefix}.target_card_ids contains unknown cards: {unknown}")
    if node["public_score"] is not None and not finite_number(node["public_score"]):
        errors.append(f"{prefix}.public_score must be finite or null")
    if node["observation_id"] is not None and not nonempty_text(node["observation_id"]):
        errors.append(f"{prefix}.observation_id must be non-empty or null")
    branch = node["branch_type"]
    if branch == "baseline":
        if (
            node["round"] != 0
            or node["parent_ids"]
            or node["target_card_ids"]
            or node["changed_dimensions"]
            or node["observation_id"] is not None
        ):
            errors.append(
                f"{prefix} baseline must be round 0 without parents, changed dimensions, "
                "target cards, or observation"
            )
    elif branch == "prior_guided":
        if len(node["parent_ids"]) != 1 or not node["target_card_ids"]:
            errors.append(f"{prefix} prior_guided nodes require one parent and target cards")
    elif branch == "outside_prior":
        if len(node["parent_ids"]) != 1 or node["target_card_ids"]:
            errors.append(f"{prefix} outside_prior nodes require one parent and no target cards")
    elif branch == "composition" and len(node["parent_ids"]) < 2:
        errors.append(f"{prefix} composition nodes require at least two parents")
    if branch in {"prior_guided", "outside_prior", "composition"}:
        if not integer(node["round"], minimum=1):
            errors.append(f"{prefix} non-baseline nodes require a positive round")
        if not node["changed_dimensions"]:
            errors.append(f"{prefix} non-baseline nodes require changed dimensions")
        if not nonempty_text(node["observation_id"]):
            errors.append(f"{prefix} non-baseline nodes require an observation_id")
    return errors


def validate_candidate_portfolio(
    portfolio: Any,
    *,
    bundle: dict[str, Any] | None = None,
    manifest: dict[str, Any] | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    fields = {
        "contract_version",
        "task_id",
        "prior_manifest_hash",
        "arm",
        "status",
        "score_direction",
        "baseline_candidate_id",
        "incumbent_candidate_id",
        "nodes",
    }
    if not require_object(portfolio, required=fields, prefix="candidate_portfolio", errors=errors):
        return validation(errors, node_count=0)
    if portfolio["contract_version"] != PORTFOLIO_VERSION:
        errors.append(f"candidate_portfolio.contract_version must be {PORTFOLIO_VERSION}")
    if not nonempty_text(portfolio["task_id"]):
        errors.append("candidate_portfolio.task_id must be non-empty")
    if not is_sha256(portfolio["prior_manifest_hash"]):
        errors.append("candidate_portfolio.prior_manifest_hash must be a sha256 digest")
    if portfolio["arm"] != ADAPTIVE_ARM:
        errors.append(f"candidate_portfolio.arm must be {ADAPTIVE_ARM}")
    if portfolio["status"] not in {"running", "finalized"}:
        errors.append("candidate_portfolio.status is invalid")
    if portfolio["score_direction"] not in {"higher", "lower"}:
        errors.append("candidate_portfolio.score_direction must be higher or lower")
    nodes = portfolio["nodes"]
    if not isinstance(nodes, list) or not nodes:
        errors.append("candidate_portfolio.nodes must be a non-empty list")
        nodes = []
    card_ids = {card["card_id"] for card in bundle["cards"]} if bundle else None
    seen: set[str] = set()
    incumbent_nodes: list[str] = []
    candidate_rounds: list[int] = []
    observation_ids: list[str] = []
    baseline_nodes: list[str] = []
    for index, node in enumerate(nodes):
        errors.extend(
            validate_candidate_node(
                node,
                prefix=f"candidate_portfolio.nodes[{index}]",
                seen_ids=seen,
                card_ids=card_ids,
            )
        )
        if isinstance(node, dict) and nonempty_text(node.get("candidate_id")):
            seen.add(node["candidate_id"])
            if node.get("status") == "incumbent":
                incumbent_nodes.append(node["candidate_id"])
            if node.get("branch_type") == "baseline":
                baseline_nodes.append(node["candidate_id"])
            elif integer(node.get("round"), minimum=1):
                candidate_rounds.append(node["round"])
            if nonempty_text(node.get("observation_id")):
                observation_ids.append(node["observation_id"])
    if portfolio["baseline_candidate_id"] not in seen:
        errors.append("candidate_portfolio.baseline_candidate_id is absent from nodes")
    if portfolio["incumbent_candidate_id"] not in seen:
        errors.append("candidate_portfolio.incumbent_candidate_id is absent from nodes")
    if incumbent_nodes != [portfolio["incumbent_candidate_id"]]:
        errors.append("candidate_portfolio must have exactly one matching incumbent node")
    if nodes and isinstance(nodes[0], dict) and nodes[0].get("candidate_id") != portfolio["baseline_candidate_id"]:
        errors.append("candidate_portfolio first node must be the baseline")
    if baseline_nodes != [portfolio["baseline_candidate_id"]]:
        errors.append("candidate_portfolio must have exactly one matching baseline node")
    if candidate_rounds != sorted(candidate_rounds) or len(candidate_rounds) != len(set(candidate_rounds)):
        errors.append("candidate_portfolio non-baseline rounds must be unique and increasing")
    if len(observation_ids) != len(set(observation_ids)):
        errors.append("candidate_portfolio observation IDs must be unique")
    if bundle and portfolio["task_id"] != bundle.get("task_id"):
        errors.append("candidate_portfolio.task_id does not match prior bundle")
    if manifest and portfolio["prior_manifest_hash"] != manifest_hash(manifest):
        errors.append("candidate_portfolio.prior_manifest_hash does not match manifest")
    return validation(errors, node_count=len(nodes), incumbent_candidate_id=portfolio.get("incumbent_candidate_id"))


def expected_card_influence(state: dict[str, Any], card: dict[str, Any]) -> float:
    return card_influence(card, float(state["policy"]["global_influence"]))


def validate_runtime_state(
    state: Any,
    *,
    portfolio: dict[str, Any] | None = None,
    bundle: dict[str, Any] | None = None,
    manifest: dict[str, Any] | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    fields = {
        "contract_version",
        "task_id",
        "prior_manifest_hash",
        "arm",
        "status",
        "round",
        "valid_observation_count",
        "budget",
        "policy",
        "cards",
        "suggestion",
        "public_event_hashes",
        "portfolio_hash",
    }
    if not require_object(state, required=fields, prefix="prior_runtime_state", errors=errors):
        return validation(errors, card_count=0)
    if state["contract_version"] != RUNTIME_STATE_VERSION:
        errors.append(f"prior_runtime_state.contract_version must be {RUNTIME_STATE_VERSION}")
    if not nonempty_text(state["task_id"]):
        errors.append("prior_runtime_state.task_id must be non-empty")
    if not is_sha256(state["prior_manifest_hash"]):
        errors.append("prior_runtime_state.prior_manifest_hash must be a sha256 digest")
    if state["arm"] != ADAPTIVE_ARM:
        errors.append(f"prior_runtime_state.arm must be {ADAPTIVE_ARM}")
    if state["status"] not in {"running", "finalized"}:
        errors.append("prior_runtime_state.status is invalid")
    if not integer(state["round"]):
        errors.append("prior_runtime_state.round must be a non-negative integer")
    if not integer(state["valid_observation_count"]):
        errors.append("prior_runtime_state.valid_observation_count must be non-negative")
    elif integer(state["round"]) and state["valid_observation_count"] > state["round"]:
        errors.append("prior_runtime_state.valid_observation_count cannot exceed round")
    budget_fields = {"total", "consumed", "remaining", "unit", "finalization_reserve"}
    if require_object(state["budget"], required=budget_fields, prefix="prior_runtime_state.budget", errors=errors):
        budget = state["budget"]
        for field in ["total", "consumed", "remaining", "finalization_reserve"]:
            if not nonnegative_number(budget[field]):
                errors.append(f"prior_runtime_state.budget.{field} must be finite and non-negative")
        if finite_number(budget["total"]) and float(budget["total"]) <= 0:
            errors.append("prior_runtime_state.budget.total must be positive")
        if not nonempty_text(budget["unit"]):
            errors.append("prior_runtime_state.budget.unit must be non-empty")
        if all(finite_number(budget[field]) for field in ["total", "consumed", "remaining"]):
            if not math.isclose(float(budget["total"]), float(budget["consumed"]) + float(budget["remaining"]), abs_tol=1e-9):
                errors.append("prior_runtime_state budget total must equal consumed plus remaining")
        if finite_number(budget["total"]) and finite_number(budget["finalization_reserve"]):
            if float(budget["finalization_reserve"]) >= float(budget["total"]):
                errors.append("prior_runtime_state finalization reserve must be smaller than total budget")
    policy_fields = {
        "lambda_0",
        "beta",
        "normal_gate_multiplier",
        "stagnation_window",
        "gate",
        "gate_multiplier",
        "global_influence",
        "no_improvement_count",
    }
    policy_error_count = len(errors)
    policy_is_deterministic = False
    if require_object(state["policy"], required=policy_fields, prefix="prior_runtime_state.policy", errors=errors):
        policy = state["policy"]
        if not probability(policy["lambda_0"], allow_one=False):
            errors.append("prior_runtime_state.policy.lambda_0 must be in [0, 1)")
        if not finite_number(policy["beta"]) or float(policy["beta"]) <= 0:
            errors.append("prior_runtime_state.policy.beta must be positive")
        if not probability(policy["normal_gate_multiplier"]):
            errors.append("prior_runtime_state.policy.normal_gate_multiplier must be in [0, 1]")
        if not integer(policy["stagnation_window"], minimum=1):
            errors.append("prior_runtime_state.policy.stagnation_window must be positive")
        if policy["gate"] not in GATES:
            errors.append("prior_runtime_state.policy.gate is invalid")
        if not probability(policy["gate_multiplier"]):
            errors.append("prior_runtime_state.policy.gate_multiplier must be in [0, 1]")
        if not probability(policy["global_influence"], allow_one=False):
            errors.append("prior_runtime_state.policy.global_influence must be in [0, 1)")
        if not integer(policy["no_improvement_count"]):
            errors.append("prior_runtime_state.policy.no_improvement_count must be non-negative")
        if len(errors) == policy_error_count and integer(state["valid_observation_count"]):
            expected_global = global_influence(policy, state["valid_observation_count"])
            if not math.isclose(float(policy["global_influence"]), expected_global, abs_tol=1e-12):
                errors.append("prior_runtime_state.policy.global_influence is not the deterministic decay value")
            else:
                policy_is_deterministic = True
    cards = state["cards"]
    if not isinstance(cards, list) or len(cards) > 7:
        errors.append("prior_runtime_state.cards must be a list with at most seven entries")
        cards = []
    card_fields = {
        "card_id",
        "state",
        "decision_relevance",
        "use_count",
        "evidence_count",
        "contradiction_count",
        "influence",
        "last_public_observation_id",
        "next_test",
        "override_reason",
    }
    seen_cards: set[str] = set()
    for index, card in enumerate(cards):
        prefix = f"prior_runtime_state.cards[{index}]"
        card_error_count = len(errors)
        if not require_object(card, required=card_fields, prefix=prefix, errors=errors):
            continue
        if not nonempty_text(card["card_id"]) or card["card_id"] in seen_cards:
            errors.append(f"{prefix}.card_id must be non-empty and unique")
        seen_cards.add(card["card_id"])
        if card["state"] not in CARD_STATES:
            errors.append(f"{prefix}.state is invalid")
        if not probability(card["decision_relevance"]):
            errors.append(f"{prefix}.decision_relevance must be in [0, 1]")
        for field in ["use_count", "evidence_count", "contradiction_count"]:
            if not integer(card[field]):
                errors.append(f"{prefix}.{field} must be a non-negative integer")
        if not probability(card["influence"], allow_one=False):
            errors.append(f"{prefix}.influence must be in [0, 1)")
        if card["last_public_observation_id"] is not None and not nonempty_text(card["last_public_observation_id"]):
            errors.append(f"{prefix}.last_public_observation_id must be non-empty or null")
        for field in ["next_test", "override_reason"]:
            if card[field] is not None and not isinstance(card[field], str):
                errors.append(f"{prefix}.{field} must be text or null")
        if len(errors) == card_error_count and policy_is_deterministic:
            expected = expected_card_influence(state, card)
            if not math.isclose(float(card["influence"]), expected, abs_tol=1e-12):
                errors.append(f"{prefix}.influence is not the deterministic state value")
    cards_support_gate = all(
        isinstance(card, dict) and card.get("state") in CARD_STATES for card in cards
    )
    if (
        policy_is_deterministic
        and cards_support_gate
        and state["status"] in {"running", "finalized"}
        and integer(state["round"])
    ):
        if state["status"] == "finalized":
            expected_gate = "finalized"
            expected_multiplier = 0.0
        elif not any(card["state"] in ACTIVE_CARD_STATES for card in cards):
            expected_gate = "backoff"
            expected_multiplier = 0.0
        elif state["round"] == 0:
            expected_gate = "cold_start"
            expected_multiplier = 1.0
        elif policy["no_improvement_count"] >= policy["stagnation_window"]:
            expected_gate = "stagnation"
            expected_multiplier = 1.0
        else:
            expected_gate = "normal"
            expected_multiplier = float(policy["normal_gate_multiplier"])
        if policy["gate"] != expected_gate:
            errors.append("prior_runtime_state.policy.gate is not the deterministic gate")
        if not math.isclose(float(policy["gate_multiplier"]), expected_multiplier, abs_tol=1e-12):
            errors.append("prior_runtime_state.policy.gate_multiplier is not the deterministic value")
    suggestion_fields = {"mode", "recommended_card_ids", "outside_prior_required", "reason"}
    if require_object(state["suggestion"], required=suggestion_fields, prefix="prior_runtime_state.suggestion", errors=errors):
        suggestion = state["suggestion"]
        if suggestion["mode"] not in SUGGESTION_MODES:
            errors.append("prior_runtime_state.suggestion.mode is invalid")
        if not string_list(suggestion["recommended_card_ids"]):
            errors.append("prior_runtime_state.suggestion.recommended_card_ids must be unique strings")
        elif not set(suggestion["recommended_card_ids"]).issubset(seen_cards):
            errors.append("prior_runtime_state.suggestion references unknown cards")
        if not isinstance(suggestion["outside_prior_required"], bool):
            errors.append("prior_runtime_state.suggestion.outside_prior_required must be boolean")
        if not nonempty_text(suggestion["reason"]):
            errors.append("prior_runtime_state.suggestion.reason must be non-empty")
    if not string_list(state["public_event_hashes"]) or not all(is_sha256(value) for value in state["public_event_hashes"]):
        errors.append("prior_runtime_state.public_event_hashes must contain unique sha256 digests")
    elif integer(state["round"]) and len(state["public_event_hashes"]) != state["round"]:
        errors.append("prior_runtime_state.public_event_hashes length must equal round")
    if not is_sha256(state["portfolio_hash"]):
        errors.append("prior_runtime_state.portfolio_hash must be a sha256 digest")
    if bundle:
        if state["task_id"] != bundle.get("task_id"):
            errors.append("prior_runtime_state.task_id does not match prior bundle")
        bundle_ids = [card["card_id"] for card in bundle.get("cards", [])]
        if [card.get("card_id") for card in cards] != bundle_ids:
            errors.append("prior_runtime_state card order or identity does not match prior bundle")
    if manifest and state["prior_manifest_hash"] != manifest_hash(manifest):
        errors.append("prior_runtime_state.prior_manifest_hash does not match manifest")
    if portfolio:
        if state["portfolio_hash"] != sha256_payload(portfolio):
            errors.append("prior_runtime_state.portfolio_hash does not match candidate portfolio")
        if state["task_id"] != portfolio.get("task_id"):
            errors.append("prior_runtime_state.task_id does not match candidate portfolio")
        if state["prior_manifest_hash"] != portfolio.get("prior_manifest_hash"):
            errors.append("prior_runtime_state.prior_manifest_hash does not match candidate portfolio")
        if state["status"] != portfolio.get("status"):
            errors.append("prior_runtime_state.status does not match candidate portfolio")
        portfolio_rounds = [
            node.get("round")
            for node in portfolio.get("nodes", [])
            if isinstance(node, dict) and integer(node.get("round"))
        ]
        if integer(state["round"]) and any(value > state["round"] for value in portfolio_rounds):
            errors.append("candidate portfolio contains a node after the runtime round")
        if not errors and state["suggestion"] != build_suggestion(state, portfolio):
            errors.append("prior_runtime_state.suggestion is not the deterministic suggestion")
    return validation(errors, card_count=len(cards), round=state.get("round"))


def validate_runtime_event(
    event: Any,
    *,
    state: dict[str, Any],
    portfolio: dict[str, Any],
) -> dict[str, Any]:
    errors: list[str] = []
    fields = {
        "contract_version",
        "task_id",
        "round",
        "event_type",
        "phase",
        "action_id",
        "observation_id",
        "public_observation_hash",
        "public_only",
        "action_summary",
        "selected_reason",
        "cost",
        "observation_quality",
        "expected_discrimination",
        "target_card_ids",
        "card_outcomes",
        "candidate",
        "final_uncertainties",
    }
    if not require_object(event, required=fields, prefix="prior_runtime_event", errors=errors):
        return validation(errors)
    if event["contract_version"] != RUNTIME_EVENT_VERSION:
        errors.append(f"prior_runtime_event.contract_version must be {RUNTIME_EVENT_VERSION}")
    if event["task_id"] != state["task_id"]:
        errors.append("prior_runtime_event.task_id does not match runtime state")
    if event["round"] != state["round"] + 1:
        errors.append("prior_runtime_event.round must be the next contiguous round")
    if event["event_type"] not in {"experiment", "finalize"}:
        errors.append("prior_runtime_event.event_type is invalid")
    if event["phase"] not in {"diagnose", "explore", "compose", "finalize"}:
        errors.append("prior_runtime_event.phase is invalid")
    for field in ["action_id", "observation_id", "action_summary", "selected_reason"]:
        if not nonempty_text(event[field]):
            errors.append(f"prior_runtime_event.{field} must be non-empty")
    if not is_sha256(event["public_observation_hash"]):
        errors.append("prior_runtime_event.public_observation_hash must be a sha256 digest")
    elif event["public_observation_hash"] in state["public_event_hashes"]:
        errors.append("prior_runtime_event.public_observation_hash has already been applied")
    if event["public_only"] is not True:
        errors.append("prior_runtime_event.public_only must be true")
    if not nonnegative_number(event["cost"]):
        errors.append("prior_runtime_event.cost must be finite and non-negative")
    elif float(event["cost"]) > float(state["budget"]["remaining"]) + 1e-9:
        errors.append("prior_runtime_event.cost exceeds remaining budget")
    if event["observation_quality"] not in OBSERVATION_QUALITIES:
        errors.append("prior_runtime_event.observation_quality is invalid")
    if not probability(event["expected_discrimination"]):
        errors.append("prior_runtime_event.expected_discrimination must be in [0, 1]")
    card_ids = {card["card_id"] for card in state["cards"]}
    if not string_list(event["target_card_ids"]):
        errors.append("prior_runtime_event.target_card_ids must contain unique strings")
    else:
        unknown = sorted(set(event["target_card_ids"]) - card_ids)
        if unknown:
            errors.append(f"prior_runtime_event.target_card_ids contains unknown cards: {unknown}")
    outcomes = event["card_outcomes"]
    if not isinstance(outcomes, list):
        errors.append("prior_runtime_event.card_outcomes must be a list")
        outcomes = []
    outcome_fields = {"card_id", "outcome", "evidence_refs", "reason", "next_test", "materially_new_evidence"}
    outcome_ids: list[str] = []
    state_by_card = {card["card_id"]: card for card in state["cards"]}
    for index, outcome in enumerate(outcomes):
        prefix = f"prior_runtime_event.card_outcomes[{index}]"
        if not require_object(outcome, required=outcome_fields, prefix=prefix, errors=errors):
            continue
        card_id = outcome["card_id"]
        outcome_ids.append(card_id)
        if card_id not in card_ids:
            errors.append(f"{prefix}.card_id is unknown")
            continue
        if outcome["outcome"] not in CARD_OUTCOMES:
            errors.append(f"{prefix}.outcome is invalid")
            continue
        if not string_list(outcome["evidence_refs"]):
            errors.append(f"{prefix}.evidence_refs must contain unique strings")
        if not isinstance(outcome["reason"], str):
            errors.append(f"{prefix}.reason must be text")
        if outcome["next_test"] is not None and not isinstance(outcome["next_test"], str):
            errors.append(f"{prefix}.next_test must be text or null")
        if not isinstance(outcome["materially_new_evidence"], bool):
            errors.append(f"{prefix}.materially_new_evidence must be boolean")
        transition = outcome["outcome"]
        if transition in {"supported", "contradicted", "retired", "reactivated"}:
            if event["observation_quality"] != "valid":
                errors.append(f"{prefix} state-changing outcome requires a valid observation")
            if not outcome["evidence_refs"] or not nonempty_text(outcome["reason"]):
                errors.append(f"{prefix} state-changing outcome requires evidence_refs and reason")
        if event["observation_quality"] in {"invalid", "missing"} and transition not in {"ambiguous", "no_change"}:
            errors.append(f"{prefix} invalid or missing observations cannot change card state")
        before = state_by_card[card_id]["state"]
        if transition == "supported" and before not in {"unresolved", "supported"}:
            errors.append(f"{prefix} cannot support a card from state {before}")
        if transition == "contradicted" and before not in {"unresolved", "supported", "contradicted"}:
            errors.append(f"{prefix} cannot contradict a card from state {before}")
        if transition == "retired" and before not in {"unresolved", "supported", "contradicted", "retired"}:
            errors.append(f"{prefix} cannot retire a card from state {before}")
        if transition == "reactivated":
            if before not in {"dormant", "contradicted", "retired", "abstained"}:
                errors.append(f"{prefix} cannot reactivate a card from state {before}")
            if outcome["materially_new_evidence"] is not True:
                errors.append(f"{prefix} reactivation requires materially_new_evidence=true")
    if len(outcome_ids) != len(set(outcome_ids)):
        errors.append("prior_runtime_event.card_outcomes contains duplicate card IDs")
    if set(outcome_ids) != set(event["target_card_ids"]):
        errors.append("prior_runtime_event.card_outcomes must cover exactly the target_card_ids")
    if not string_list(event["final_uncertainties"]):
        errors.append("prior_runtime_event.final_uncertainties must contain unique strings")
    candidate = event["candidate"]
    if event["event_type"] == "finalize":
        if event["phase"] != "finalize" or candidate is not None or event["target_card_ids"] or outcomes:
            errors.append("finalize events require finalize phase and no candidate or card targets")
        if event["observation_quality"] != "missing":
            errors.append("finalize events must use missing observation quality")
    else:
        if event["phase"] == "finalize":
            errors.append("experiment events cannot use finalize phase")
        if event["final_uncertainties"]:
            errors.append("experiment events cannot declare final_uncertainties")
    if candidate is not None:
        candidate_fields = {
            "candidate_id",
            "parent_ids",
            "branch_type",
            "artifact_ref",
            "artifact_hash",
            "hypothesis",
            "rival",
            "changed_dimensions",
            "target_card_ids",
            "public_score",
            "retain",
        }
        if require_object(candidate, required=candidate_fields, prefix="prior_runtime_event.candidate", errors=errors):
            known_nodes = {node["candidate_id"] for node in portfolio["nodes"]}
            if not nonempty_text(candidate["candidate_id"]) or candidate["candidate_id"] in known_nodes:
                errors.append("prior_runtime_event.candidate.candidate_id must be new and non-empty")
            if not string_list(candidate["parent_ids"]):
                errors.append("prior_runtime_event.candidate.parent_ids must contain unique strings")
            elif not set(candidate["parent_ids"]).issubset(known_nodes):
                errors.append("prior_runtime_event.candidate.parent_ids contains unknown candidates")
            if candidate["branch_type"] not in {"prior_guided", "outside_prior", "composition"}:
                errors.append("prior_runtime_event.candidate.branch_type is invalid")
            if not valid_relative_ref(candidate["artifact_ref"]):
                errors.append("prior_runtime_event.candidate.artifact_ref must be a safe relative path")
            if (candidate["artifact_ref"] is None) != (candidate["artifact_hash"] is None):
                errors.append("prior_runtime_event.candidate artifact ref and hash must be paired")
            if candidate["artifact_hash"] is not None and not is_sha256(candidate["artifact_hash"]):
                errors.append("prior_runtime_event.candidate.artifact_hash must be a sha256 digest")
            for field in ["hypothesis", "rival"]:
                if not nonempty_text(candidate[field]):
                    errors.append(f"prior_runtime_event.candidate.{field} must be non-empty")
            for field in ["changed_dimensions", "target_card_ids"]:
                if not string_list(candidate[field]):
                    errors.append(f"prior_runtime_event.candidate.{field} must contain unique strings")
            if not set(candidate["target_card_ids"]).issubset(set(event["target_card_ids"])):
                errors.append("prior_runtime_event.candidate.target_card_ids must be event targets")
            if candidate["public_score"] is not None and not finite_number(candidate["public_score"]):
                errors.append("prior_runtime_event.candidate.public_score must be finite or null")
            if event["observation_quality"] != "valid" and candidate["public_score"] is not None:
                errors.append("non-valid observations cannot supply a candidate public_score")
            if not isinstance(candidate["retain"], bool):
                errors.append("prior_runtime_event.candidate.retain must be boolean")
            branch = candidate["branch_type"]
            if branch == "prior_guided" and (len(candidate["parent_ids"]) != 1 or not candidate["target_card_ids"]):
                errors.append("prior_guided candidates require one parent and target cards")
            if branch == "outside_prior" and (len(candidate["parent_ids"]) != 1 or candidate["target_card_ids"]):
                errors.append("outside_prior candidates require one parent and no target cards")
            if branch == "composition" and len(candidate["parent_ids"]) < 2:
                errors.append("composition candidates require at least two parents")
            if event["phase"] == "compose" and branch != "composition":
                errors.append("compose phase requires a composition candidate")
    elif event["phase"] == "compose":
        errors.append("compose phase requires a candidate")
    errors.extend(high_risk_text_findings(event, "prior_runtime_event"))
    return validation(errors, round=event.get("round"), target_card_count=len(event.get("target_card_ids", [])))


def apply_candidate_event(
    portfolio: dict[str, Any],
    event: dict[str, Any],
) -> tuple[dict[str, Any], bool]:
    result = deepcopy(portfolio)
    candidate = event["candidate"]
    if candidate is None:
        return result, False
    incumbent_id = result["incumbent_candidate_id"]
    incumbent_node = next(node for node in result["nodes"] if node["candidate_id"] == incumbent_id)
    incumbent_score = incumbent_node["public_score"]
    valid = event["observation_quality"] == "valid"
    score = candidate["public_score"] if valid else None
    improved = valid and score is not None and better_score(
        float(score),
        float(incumbent_score) if incumbent_score is not None else None,
        result["score_direction"],
    )
    if not valid:
        status = "invalid"
    elif improved:
        status = "incumbent"
        incumbent_node["status"] = "retained"
        result["incumbent_candidate_id"] = candidate["candidate_id"]
    elif candidate["retain"]:
        status = "retained"
    else:
        status = "rejected"
    result["nodes"].append(
        {
            "candidate_id": candidate["candidate_id"],
            "round": event["round"],
            "parent_ids": list(candidate["parent_ids"]),
            "branch_type": candidate["branch_type"],
            "status": status,
            "artifact_ref": candidate["artifact_ref"],
            "artifact_hash": candidate["artifact_hash"],
            "hypothesis": candidate["hypothesis"],
            "rival": candidate["rival"],
            "changed_dimensions": list(candidate["changed_dimensions"]),
            "target_card_ids": list(candidate["target_card_ids"]),
            "public_score": float(score) if score is not None else None,
            "observation_id": event["observation_id"],
        }
    )
    return result, improved


def apply_runtime_event(
    state: dict[str, Any],
    portfolio: dict[str, Any],
    event: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    state_validation = validate_runtime_state(state, portfolio=portfolio)
    portfolio_validation = validate_candidate_portfolio(portfolio)
    errors = state_validation["errors"] + portfolio_validation["errors"]
    if errors:
        raise ValueError("invalid adaptive runtime input: " + "; ".join(errors))
    if state["status"] != "running" or portfolio["status"] != "running":
        raise ValueError("cannot append an event to a finalized adaptive runtime")
    event_validation = validate_runtime_event(event, state=state, portfolio=portfolio)
    if event_validation["errors"]:
        raise ValueError(
            "invalid adaptive runtime input: " + "; ".join(event_validation["errors"])
        )
    next_state = deepcopy(state)
    next_portfolio, improved = apply_candidate_event(portfolio, event)
    next_state["round"] = event["round"]
    next_state["budget"]["consumed"] = round(
        float(next_state["budget"]["consumed"]) + float(event["cost"]), 12
    )
    next_state["budget"]["remaining"] = round(
        float(next_state["budget"]["total"]) - float(next_state["budget"]["consumed"]), 12
    )
    next_state["public_event_hashes"].append(event["public_observation_hash"])
    if event["event_type"] == "finalize":
        next_state["status"] = "finalized"
        next_portfolio["status"] = "finalized"
    else:
        if event["observation_quality"] == "valid":
            next_state["valid_observation_count"] += 1
            if improved:
                next_state["policy"]["no_improvement_count"] = 0
            else:
                next_state["policy"]["no_improvement_count"] += 1
        cards = {card["card_id"]: card for card in next_state["cards"]}
        outcomes = {row["card_id"]: row for row in event["card_outcomes"]}
        for card_id in event["target_card_ids"]:
            card = cards[card_id]
            outcome = outcomes[card_id]
            card["use_count"] += 1
            card["last_public_observation_id"] = event["observation_id"]
            transition = outcome["outcome"]
            if transition == "supported":
                card["state"] = "supported"
                card["evidence_count"] += 1
                card["override_reason"] = outcome["reason"]
            elif transition == "contradicted":
                card["state"] = "contradicted"
                card["contradiction_count"] += 1
                card["override_reason"] = outcome["reason"]
            elif transition == "retired":
                card["state"] = "retired"
                card["override_reason"] = outcome["reason"]
            elif transition == "reactivated":
                card["state"] = "unresolved"
                card["override_reason"] = outcome["reason"]
            elif transition == "ambiguous" and nonempty_text(outcome["reason"]):
                card["override_reason"] = outcome["reason"]
            if outcome["next_test"] is not None:
                card["next_test"] = outcome["next_test"]
    active = any(card["state"] in ACTIVE_CARD_STATES for card in next_state["cards"])
    policy = next_state["policy"]
    if next_state["status"] == "finalized":
        policy["gate"] = "finalized"
        policy["gate_multiplier"] = 0.0
    elif not active:
        policy["gate"] = "backoff"
        policy["gate_multiplier"] = 0.0
    elif policy["no_improvement_count"] >= policy["stagnation_window"]:
        policy["gate"] = "stagnation"
        policy["gate_multiplier"] = 1.0
    else:
        policy["gate"] = "normal"
        policy["gate_multiplier"] = policy["normal_gate_multiplier"]
    policy["global_influence"] = global_influence(policy, next_state["valid_observation_count"])
    for card in next_state["cards"]:
        card["influence"] = card_influence(card, policy["global_influence"])
    next_state["portfolio_hash"] = sha256_payload(next_portfolio)
    next_state["suggestion"] = build_suggestion(next_state, next_portfolio)
    return next_state, next_portfolio


def render_planning_view(state: dict[str, Any], portfolio: dict[str, Any]) -> str:
    incumbent = next(
        node for node in portfolio["nodes"] if node["candidate_id"] == portfolio["incumbent_candidate_id"]
    )
    lines = [
        "# Adaptive Prior Planning State",
        "",
        f"- Round: {state['round']}",
        f"- Status: `{state['status']}`",
        f"- Budget: {state['budget']['remaining']:g} / {state['budget']['total']:g} {state['budget']['unit']} remaining",
        f"- Prior gate: `{state['policy']['gate']}`",
        f"- Global influence: {state['policy']['global_influence']:.6f}",
        f"- Suggested mode: `{state['suggestion']['mode']}`",
        f"- Incumbent: `{incumbent['candidate_id']}` ({incumbent['public_score']})",
        "",
        state["suggestion"]["reason"],
        "",
        "## Card State",
        "",
        "| Card | State | Influence | Uses | Next test |",
        "| --- | --- | ---: | ---: | --- |",
    ]
    for card in state["cards"]:
        next_test = (card["next_test"] or "").replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| `{card['card_id']}` | `{card['state']}` | {card['influence']:.6f} | {card['use_count']} | {next_test} |"
        )
    lines.extend(
        [
            "",
            "## Candidate Portfolio",
            "",
            "| Candidate | Branch | Status | Score | Parents |",
            "| --- | --- | --- | ---: | --- |",
        ]
    )
    for node in portfolio["nodes"]:
        parents = ", ".join(f"`{item}`" for item in node["parent_ids"]) or "-"
        lines.append(
            f"| `{node['candidate_id']}` | `{node['branch_type']}` | `{node['status']}` | {node['public_score']} | {parents} |"
        )
    lines.extend(
        [
            "",
            "Outside-prior actions remain legal. This view contains public treatment-arm state only.",
            "",
        ]
    )
    return "\n".join(lines)
