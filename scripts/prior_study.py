#!/usr/bin/env python3
"""Arm-invariant public state and benchmark feedback adaptation."""

from __future__ import annotations

import math
from copy import deepcopy
from typing import Any

try:
    from scripts.adaptive_prior import (
        ADAPTIVE_ARM,
        CARD_OUTCOMES,
        OBSERVATION_QUALITIES,
        apply_runtime_event,
        better_score,
        finite_number,
        integer,
        nonempty_text,
        nonnegative_number,
        probability,
        string_list,
        valid_relative_ref,
        validate_candidate_portfolio,
        validate_runtime_state,
    )
    from scripts.prior_protocol import high_risk_text_findings, is_sha256, sha256_payload
except ModuleNotFoundError:
    from adaptive_prior import (
        ADAPTIVE_ARM,
        CARD_OUTCOMES,
        OBSERVATION_QUALITIES,
        apply_runtime_event,
        better_score,
        finite_number,
        integer,
        nonempty_text,
        nonnegative_number,
        probability,
        string_list,
        valid_relative_ref,
        validate_candidate_portfolio,
        validate_runtime_state,
    )
    from prior_protocol import high_risk_text_findings, is_sha256, sha256_payload


PUBLIC_FEEDBACK_VERSION = "egab.public_feedback_envelope.v1"
PUBLIC_STATE_VERSION = "egab.public_run_state.v1"
FEEDBACK_BINDING_VERSION = "egab.public_feedback_binding.v1"

STUDY_ARMS = {"NATIVE", "EVIDENCE_PROSE", "STATIC_CARDS", ADAPTIVE_ARM}
RUN_STATUSES = {"running", "finalized"}
CANDIDATE_STATUSES = {"incumbent", "retained", "rejected", "invalid"}
PHASES = {"diagnose", "explore", "compose", "finalize"}
EVENT_TYPES = {"experiment", "finalize"}


def validation(errors: list[str], **stats: Any) -> dict[str, Any]:
    return {"status": "ok" if not errors else "failed", "errors": errors, "stats": stats}


def require_object(
    value: Any,
    *,
    fields: set[str],
    prefix: str,
    errors: list[str],
) -> bool:
    if not isinstance(value, dict):
        errors.append(f"{prefix} must be an object")
        return False
    missing = sorted(fields - set(value))
    unexpected = sorted(set(value) - fields)
    errors.extend(f"{prefix} missing {field}" for field in missing)
    errors.extend(f"{prefix} contains unexpected field {field}" for field in unexpected)
    return not missing and not unexpected


def observation_hash(envelope: dict[str, Any]) -> str:
    return sha256_payload(
        {
            "observation_id": envelope["observation_id"],
            "public_payload": envelope["public_payload"],
        }
    )


def envelope_link_hash(binding: dict[str, Any], envelope: dict[str, Any]) -> str:
    previous = binding["envelope_hashes"][-1] if binding["envelope_hashes"] else None
    return sha256_payload(
        {
            "previous_envelope_link_hash": previous,
            "envelope_hash": sha256_payload(envelope),
        }
    )


def initial_public_state(
    *,
    task_id: str,
    run_id: str,
    budget: float,
    budget_unit: str,
    score_direction: str,
    baseline_candidate_id: str = "baseline",
    baseline_score: float | None = None,
    baseline_artifact_ref: str | None = None,
    baseline_artifact_hash: str | None = None,
    finalization_reserve: float = 0.0,
) -> dict[str, Any]:
    if not nonempty_text(task_id) or not nonempty_text(run_id):
        raise ValueError("task_id and run_id must be non-empty")
    if not finite_number(budget) or float(budget) <= 0:
        raise ValueError("budget must be positive")
    if not nonempty_text(budget_unit):
        raise ValueError("budget_unit must be non-empty")
    if score_direction not in {"higher", "lower"}:
        raise ValueError("score_direction must be higher or lower")
    if not nonempty_text(baseline_candidate_id):
        raise ValueError("baseline_candidate_id must be non-empty")
    if baseline_score is not None and not finite_number(baseline_score):
        raise ValueError("baseline_score must be finite or null")
    if not valid_relative_ref(baseline_artifact_ref):
        raise ValueError("baseline_artifact_ref must be a safe relative path")
    if (baseline_artifact_ref is None) != (baseline_artifact_hash is None):
        raise ValueError("baseline artifact ref and hash must be paired")
    if baseline_artifact_hash is not None and not is_sha256(baseline_artifact_hash):
        raise ValueError("baseline_artifact_hash must be a sha256 digest")
    if not nonnegative_number(finalization_reserve) or float(finalization_reserve) >= float(budget):
        raise ValueError("finalization_reserve must be non-negative and smaller than budget")
    baseline = {
        "candidate_id": baseline_candidate_id,
        "round": 0,
        "parent_ids": [],
        "status": "incumbent",
        "artifact_ref": baseline_artifact_ref,
        "artifact_hash": baseline_artifact_hash,
        "hypothesis": "Task-provided baseline reference.",
        "rival": "A legal experimental change improves the task-native endpoint.",
        "changed_dimensions": [],
        "public_score": float(baseline_score) if baseline_score is not None else None,
        "observation_id": None,
    }
    return {
        "contract_version": PUBLIC_STATE_VERSION,
        "task_id": task_id,
        "run_id": run_id,
        "status": "running",
        "round": 0,
        "budget": {
            "total": float(budget),
            "consumed": 0.0,
            "remaining": float(budget),
            "unit": budget_unit,
            "finalization_reserve": float(finalization_reserve),
        },
        "score_direction": score_direction,
        "baseline_candidate_id": baseline_candidate_id,
        "incumbent_candidate_id": baseline_candidate_id,
        "candidates": [baseline],
        "history": [],
        "public_observation_hashes": [],
        "final_uncertainties": [],
    }


def initial_feedback_binding(
    state: dict[str, Any],
    *,
    arm: str,
    adapter_id: str,
    adapter_version: str,
    executable_hash: str,
    configuration_hash: str,
    runtime_state: dict[str, Any] | None = None,
    portfolio: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if arm not in STUDY_ARMS:
        raise ValueError("arm is not a four-arm adaptive-study arm")
    for label, value in [("adapter_id", adapter_id), ("adapter_version", adapter_version)]:
        if not nonempty_text(value):
            raise ValueError(f"{label} must be non-empty")
    for label, value in [("executable_hash", executable_hash), ("configuration_hash", configuration_hash)]:
        if not is_sha256(value):
            raise ValueError(f"{label} must be a sha256 digest")
    state_result = validate_public_state(state)
    if state_result["status"] != "ok":
        raise ValueError("invalid initial public state: " + "; ".join(state_result["errors"]))
    if arm == ADAPTIVE_ARM:
        if runtime_state is None or portfolio is None:
            raise ValueError("ADAPTIVE_PRIOR requires runtime state and candidate portfolio")
        runtime_result = validate_runtime_state(runtime_state, portfolio=portfolio)
        portfolio_result = validate_candidate_portfolio(portfolio)
        errors = runtime_result["errors"] + portfolio_result["errors"]
        if errors:
            raise ValueError("invalid adaptive runtime: " + "; ".join(errors))
        if runtime_state["task_id"] != state["task_id"]:
            raise ValueError("adaptive runtime task_id does not match public state")
        if runtime_state["round"] != 0 or portfolio["nodes"][0]["candidate_id"] != state["baseline_candidate_id"]:
            raise ValueError("adaptive runtime must be at round zero with the same baseline")
        if runtime_state["budget"] != state["budget"]:
            raise ValueError("adaptive runtime budget does not match public state")
        if portfolio["score_direction"] != state["score_direction"]:
            raise ValueError("adaptive portfolio direction does not match public state")
        runtime_hash = sha256_payload(runtime_state)
        portfolio_hash = sha256_payload(portfolio)
    else:
        if runtime_state is not None or portfolio is not None:
            raise ValueError("only ADAPTIVE_PRIOR may bind card-indexed runtime artifacts")
        runtime_hash = None
        portfolio_hash = None
    return {
        "contract_version": FEEDBACK_BINDING_VERSION,
        "task_id": state["task_id"],
        "run_id": state["run_id"],
        "arm": arm,
        "status": state["status"],
        "adapter": {
            "adapter_id": adapter_id,
            "adapter_version": adapter_version,
            "executable_hash": executable_hash,
            "configuration_hash": configuration_hash,
        },
        "public_state_hash": sha256_payload(state),
        "envelope_hashes": [],
        "runtime_state_hash": runtime_hash,
        "candidate_portfolio_hash": portfolio_hash,
        "last_runtime_event_hash": None,
    }


def validate_public_candidate(
    candidate: Any,
    *,
    prefix: str,
    seen_ids: set[str],
) -> list[str]:
    errors: list[str] = []
    fields = {
        "candidate_id", "round", "parent_ids", "status", "artifact_ref", "artifact_hash",
        "hypothesis", "rival", "changed_dimensions", "public_score", "observation_id",
    }
    if not require_object(candidate, fields=fields, prefix=prefix, errors=errors):
        return errors
    candidate_id = candidate["candidate_id"]
    if not nonempty_text(candidate_id) or candidate_id in seen_ids:
        errors.append(f"{prefix}.candidate_id must be non-empty and unique")
    if not integer(candidate["round"]):
        errors.append(f"{prefix}.round must be non-negative")
    parents_valid = string_list(candidate["parent_ids"])
    if not parents_valid:
        errors.append(f"{prefix}.parent_ids must contain unique strings")
    elif not set(candidate["parent_ids"]).issubset(seen_ids):
        errors.append(f"{prefix}.parent_ids references an unknown or later candidate")
    if candidate["status"] not in CANDIDATE_STATUSES:
        errors.append(f"{prefix}.status is invalid")
    if not valid_relative_ref(candidate["artifact_ref"]):
        errors.append(f"{prefix}.artifact_ref must be null or a safe relative path")
    if (candidate["artifact_ref"] is None) != (candidate["artifact_hash"] is None):
        errors.append(f"{prefix} artifact ref and hash must be paired")
    if candidate["artifact_hash"] is not None and not is_sha256(candidate["artifact_hash"]):
        errors.append(f"{prefix}.artifact_hash must be a sha256 digest")
    for field in ["hypothesis", "rival"]:
        if not nonempty_text(candidate[field]):
            errors.append(f"{prefix}.{field} must be non-empty")
    dimensions_valid = string_list(candidate["changed_dimensions"])
    if not dimensions_valid:
        errors.append(f"{prefix}.changed_dimensions must contain unique strings")
    if candidate["public_score"] is not None and not finite_number(candidate["public_score"]):
        errors.append(f"{prefix}.public_score must be finite or null")
    if candidate["round"] == 0:
        if candidate["parent_ids"] or candidate["changed_dimensions"] or candidate["observation_id"] is not None:
            errors.append(f"{prefix} round-zero baseline cannot have parents, changes, or observation")
    else:
        if not parents_valid or not candidate["parent_ids"]:
            errors.append(f"{prefix} non-baseline candidate requires a parent")
        if not dimensions_valid or not candidate["changed_dimensions"]:
            errors.append(f"{prefix} non-baseline candidate requires changed dimensions")
        if not nonempty_text(candidate["observation_id"]):
            errors.append(f"{prefix} non-baseline candidate requires observation_id")
    return errors


def validate_public_state(state: Any) -> dict[str, Any]:
    errors: list[str] = []
    fields = {
        "contract_version", "task_id", "run_id", "status", "round", "budget",
        "score_direction", "baseline_candidate_id", "incumbent_candidate_id",
        "candidates", "history", "public_observation_hashes", "final_uncertainties",
    }
    if not require_object(state, fields=fields, prefix="public_run_state", errors=errors):
        return validation(errors, round=None)
    if state["contract_version"] != PUBLIC_STATE_VERSION:
        errors.append(f"public_run_state.contract_version must be {PUBLIC_STATE_VERSION}")
    for field in ["task_id", "run_id", "baseline_candidate_id", "incumbent_candidate_id"]:
        if not nonempty_text(state[field]):
            errors.append(f"public_run_state.{field} must be non-empty")
    if state["status"] not in RUN_STATUSES:
        errors.append("public_run_state.status is invalid")
    if not integer(state["round"]):
        errors.append("public_run_state.round must be non-negative")
    if state["score_direction"] not in {"higher", "lower"}:
        errors.append("public_run_state.score_direction must be higher or lower")
    budget_fields = {"total", "consumed", "remaining", "unit", "finalization_reserve"}
    if require_object(state["budget"], fields=budget_fields, prefix="public_run_state.budget", errors=errors):
        budget = state["budget"]
        for field in ["total", "consumed", "remaining", "finalization_reserve"]:
            if not nonnegative_number(budget[field]):
                errors.append(f"public_run_state.budget.{field} must be non-negative and finite")
        if finite_number(budget["total"]) and float(budget["total"]) <= 0:
            errors.append("public_run_state.budget.total must be positive")
        if not nonempty_text(budget["unit"]):
            errors.append("public_run_state.budget.unit must be non-empty")
        if all(finite_number(budget[field]) for field in ["total", "consumed", "remaining"]):
            if not math.isclose(float(budget["total"]), float(budget["consumed"]) + float(budget["remaining"]), abs_tol=1e-9):
                errors.append("public_run_state budget total must equal consumed plus remaining")
        if finite_number(budget["total"]) and finite_number(budget["finalization_reserve"]):
            if float(budget["finalization_reserve"]) >= float(budget["total"]):
                errors.append("public_run_state finalization reserve must be smaller than total")
    candidates = state["candidates"]
    if not isinstance(candidates, list) or not candidates:
        errors.append("public_run_state.candidates must be a non-empty list")
        candidates = []
    seen: set[str] = set()
    incumbent_nodes: list[str] = []
    candidate_rounds: list[int] = []
    observation_ids: list[str] = []
    for index, candidate in enumerate(candidates):
        errors.extend(validate_public_candidate(candidate, prefix=f"public_run_state.candidates[{index}]", seen_ids=seen))
        if isinstance(candidate, dict) and nonempty_text(candidate.get("candidate_id")):
            seen.add(candidate["candidate_id"])
            if candidate.get("status") == "incumbent":
                incumbent_nodes.append(candidate["candidate_id"])
            if integer(candidate.get("round"), minimum=1):
                candidate_rounds.append(candidate["round"])
            if nonempty_text(candidate.get("observation_id")):
                observation_ids.append(candidate["observation_id"])
    if not candidates or not isinstance(candidates[0], dict) or candidates[0].get("candidate_id") != state["baseline_candidate_id"]:
        errors.append("public_run_state first candidate must be the declared baseline")
    if incumbent_nodes != [state["incumbent_candidate_id"]]:
        errors.append("public_run_state must have exactly one matching incumbent")
    if candidate_rounds != sorted(candidate_rounds) or len(candidate_rounds) != len(set(candidate_rounds)):
        errors.append("public_run_state candidate rounds must be unique and increasing")
    if len(observation_ids) != len(set(observation_ids)):
        errors.append("public_run_state candidate observation IDs must be unique")
    history = state["history"]
    if not isinstance(history, list):
        errors.append("public_run_state.history must be a list")
        history = []
    history_fields = {
        "round", "event_type", "phase", "action_id", "observation_id", "public_observation_hash",
        "action_summary", "cost", "observation_quality", "candidate_id", "candidate_score",
        "incumbent_candidate_id", "incumbent_score", "improved",
    }
    history_hashes: list[str] = []
    for index, row in enumerate(history):
        prefix = f"public_run_state.history[{index}]"
        if not require_object(row, fields=history_fields, prefix=prefix, errors=errors):
            continue
        if row["round"] != index + 1:
            errors.append(f"{prefix}.round must be contiguous")
        if row["event_type"] not in EVENT_TYPES or row["phase"] not in PHASES:
            errors.append(f"{prefix} has invalid event_type or phase")
        for field in ["action_id", "observation_id", "action_summary", "incumbent_candidate_id"]:
            if not nonempty_text(row[field]):
                errors.append(f"{prefix}.{field} must be non-empty")
        if not is_sha256(row["public_observation_hash"]):
            errors.append(f"{prefix}.public_observation_hash must be a sha256 digest")
        else:
            history_hashes.append(row["public_observation_hash"])
        if not nonnegative_number(row["cost"]):
            errors.append(f"{prefix}.cost must be non-negative")
        if row["observation_quality"] not in OBSERVATION_QUALITIES:
            errors.append(f"{prefix}.observation_quality is invalid")
        if row["candidate_id"] is not None and not nonempty_text(row["candidate_id"]):
            errors.append(f"{prefix}.candidate_id must be non-empty or null")
        for field in ["candidate_score", "incumbent_score"]:
            if row[field] is not None and not finite_number(row[field]):
                errors.append(f"{prefix}.{field} must be finite or null")
        if not isinstance(row["improved"], bool):
            errors.append(f"{prefix}.improved must be boolean")
    hashes = state["public_observation_hashes"]
    if not string_list(hashes) or not all(is_sha256(value) for value in hashes):
        errors.append("public_run_state.public_observation_hashes must contain unique sha256 digests")
    elif hashes != history_hashes:
        errors.append("public_run_state public observation hashes must match history")
    if integer(state["round"]) and (len(history) != state["round"] or len(hashes) != state["round"]):
        errors.append("public_run_state round must equal history and hash counts")
    if not string_list(state["final_uncertainties"]):
        errors.append("public_run_state.final_uncertainties must contain unique strings")
    last_event_type = history[-1].get("event_type") if history and isinstance(history[-1], dict) else None
    if state["status"] == "finalized" and last_event_type != "finalize":
        errors.append("finalized public_run_state must end with a finalize event")
    if state["status"] == "running" and last_event_type == "finalize":
        errors.append("running public_run_state cannot end with a finalize event")
    return validation(errors, round=state.get("round"), candidate_count=len(candidates))


def validate_feedback_binding(
    binding: Any,
    *,
    state: dict[str, Any] | None = None,
    runtime_state: dict[str, Any] | None = None,
    portfolio: dict[str, Any] | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    fields = {
        "contract_version", "task_id", "run_id", "arm", "status", "adapter",
        "public_state_hash", "envelope_hashes", "runtime_state_hash",
        "candidate_portfolio_hash", "last_runtime_event_hash",
    }
    if not require_object(binding, fields=fields, prefix="public_feedback_binding", errors=errors):
        return validation(errors)
    if binding["contract_version"] != FEEDBACK_BINDING_VERSION:
        errors.append(f"public_feedback_binding.contract_version must be {FEEDBACK_BINDING_VERSION}")
    for field in ["task_id", "run_id"]:
        if not nonempty_text(binding[field]):
            errors.append(f"public_feedback_binding.{field} must be non-empty")
    if binding["arm"] not in STUDY_ARMS:
        errors.append("public_feedback_binding.arm is invalid")
    if binding["status"] not in RUN_STATUSES:
        errors.append("public_feedback_binding.status is invalid")
    adapter_fields = {"adapter_id", "adapter_version", "executable_hash", "configuration_hash"}
    if require_object(binding["adapter"], fields=adapter_fields, prefix="public_feedback_binding.adapter", errors=errors):
        adapter = binding["adapter"]
        for field in ["adapter_id", "adapter_version"]:
            if not nonempty_text(adapter[field]):
                errors.append(f"public_feedback_binding.adapter.{field} must be non-empty")
        for field in ["executable_hash", "configuration_hash"]:
            if not is_sha256(adapter[field]):
                errors.append(f"public_feedback_binding.adapter.{field} must be a sha256 digest")
    if not is_sha256(binding["public_state_hash"]):
        errors.append("public_feedback_binding.public_state_hash must be a sha256 digest")
    if not string_list(binding["envelope_hashes"]) or not all(is_sha256(value) for value in binding["envelope_hashes"]):
        errors.append("public_feedback_binding.envelope_hashes must contain unique sha256 digests")
    for field in ["runtime_state_hash", "candidate_portfolio_hash", "last_runtime_event_hash"]:
        if binding[field] is not None and not is_sha256(binding[field]):
            errors.append(f"public_feedback_binding.{field} must be a sha256 digest or null")
    adaptive_hashes = [binding["runtime_state_hash"], binding["candidate_portfolio_hash"]]
    if binding["arm"] == ADAPTIVE_ARM and any(value is None for value in adaptive_hashes):
        errors.append("ADAPTIVE_PRIOR binding requires runtime and portfolio hashes")
    if binding["arm"] != ADAPTIVE_ARM and any(value is not None for value in adaptive_hashes + [binding["last_runtime_event_hash"]]):
        errors.append("control bindings cannot contain adaptive runtime hashes")
    if state is not None:
        state_result = validate_public_state(state)
        errors.extend(state_result["errors"])
        if isinstance(state, dict):
            if binding["task_id"] != state.get("task_id") or binding["run_id"] != state.get("run_id"):
                errors.append("public_feedback_binding identity does not match public state")
            if binding["status"] != state.get("status"):
                errors.append("public_feedback_binding status does not match public state")
            if binding["public_state_hash"] != sha256_payload(state):
                errors.append("public_feedback_binding public_state_hash does not match public state")
            if (
                isinstance(state.get("round"), int)
                and isinstance(binding["envelope_hashes"], list)
                and len(binding["envelope_hashes"]) != state["round"]
            ):
                errors.append("public_feedback_binding envelope chain length must equal public round")
    if binding["arm"] == ADAPTIVE_ARM and runtime_state is not None and portfolio is not None:
        runtime_result = validate_runtime_state(runtime_state, portfolio=portfolio)
        portfolio_result = validate_candidate_portfolio(portfolio)
        errors.extend(runtime_result["errors"] + portfolio_result["errors"])
        if binding["runtime_state_hash"] != sha256_payload(runtime_state):
            errors.append("public_feedback_binding runtime_state_hash does not match runtime")
        if binding["candidate_portfolio_hash"] != sha256_payload(portfolio):
            errors.append("public_feedback_binding candidate_portfolio_hash does not match portfolio")
        if state is not None and isinstance(state, dict):
            if runtime_state.get("round") != state.get("round") or runtime_state.get("status") != state.get("status"):
                errors.append("adaptive runtime round or status does not match public state")
    envelope_hashes = binding.get("envelope_hashes")
    envelope_count = len(envelope_hashes) if isinstance(envelope_hashes, list) else 0
    return validation(errors, arm=binding.get("arm"), envelope_count=envelope_count)


def validate_public_feedback(
    envelope: Any,
    *,
    state: dict[str, Any],
    binding: dict[str, Any],
    runtime_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    fields = {
        "contract_version", "task_id", "run_id", "round", "event_type", "phase",
        "public_only", "producer", "action_id", "observation_id", "action_summary",
        "selected_reason", "cost", "observation_quality", "expected_discrimination",
        "target_card_ids", "public_payload", "card_signals", "candidate", "final_uncertainties",
    }
    if not require_object(envelope, fields=fields, prefix="public_feedback_envelope", errors=errors):
        return validation(errors)
    if envelope["contract_version"] != PUBLIC_FEEDBACK_VERSION:
        errors.append(f"public_feedback_envelope.contract_version must be {PUBLIC_FEEDBACK_VERSION}")
    if envelope["task_id"] != state["task_id"] or envelope["task_id"] != binding["task_id"]:
        errors.append("public_feedback_envelope.task_id does not match bound state")
    if envelope["run_id"] != state["run_id"] or envelope["run_id"] != binding["run_id"]:
        errors.append("public_feedback_envelope.run_id does not match bound state")
    if envelope["round"] != state["round"] + 1:
        errors.append("public_feedback_envelope.round must be the next contiguous round")
    if state["status"] != "running" or binding["status"] != "running":
        errors.append("cannot append public feedback to a finalized run")
    if envelope["event_type"] not in EVENT_TYPES or envelope["phase"] not in PHASES:
        errors.append("public_feedback_envelope event_type or phase is invalid")
    if envelope["public_only"] is not True:
        errors.append("public_feedback_envelope.public_only must be true")
    producer_fields = {"adapter_id", "adapter_version", "executable_hash", "configuration_hash"}
    if require_object(envelope["producer"], fields=producer_fields, prefix="public_feedback_envelope.producer", errors=errors):
        if envelope["producer"] != binding["adapter"]:
            errors.append("public_feedback_envelope producer does not match frozen binding")
    for field in ["action_id", "observation_id", "action_summary", "selected_reason"]:
        if not nonempty_text(envelope[field]):
            errors.append(f"public_feedback_envelope.{field} must be non-empty")
    public_hash = observation_hash(envelope)
    if public_hash in state["public_observation_hashes"]:
        errors.append("public_feedback_envelope public observation has already been applied")
    if not nonnegative_number(envelope["cost"]):
        errors.append("public_feedback_envelope.cost must be non-negative")
    elif float(envelope["cost"]) > float(state["budget"]["remaining"]) + 1e-9:
        errors.append("public_feedback_envelope.cost exceeds remaining budget")
    if envelope["observation_quality"] not in OBSERVATION_QUALITIES:
        errors.append("public_feedback_envelope.observation_quality is invalid")
    if not probability(envelope["expected_discrimination"]):
        errors.append("public_feedback_envelope.expected_discrimination must be in [0, 1]")
    targets_valid = string_list(envelope["target_card_ids"])
    if not targets_valid:
        errors.append("public_feedback_envelope.target_card_ids must contain unique strings")
        target_ids: list[str] = []
    else:
        target_ids = envelope["target_card_ids"]
    signals = envelope["card_signals"]
    if not isinstance(signals, list):
        errors.append("public_feedback_envelope.card_signals must be a list")
        signals = []
    signal_fields = {"card_id", "outcome", "evidence_refs", "reason", "next_test", "materially_new_evidence"}
    signal_ids: list[str] = []
    for index, signal in enumerate(signals):
        prefix = f"public_feedback_envelope.card_signals[{index}]"
        if not require_object(signal, fields=signal_fields, prefix=prefix, errors=errors):
            continue
        signal_ids.append(signal["card_id"])
        if not nonempty_text(signal["card_id"]):
            errors.append(f"{prefix}.card_id must be non-empty")
        if signal["outcome"] not in CARD_OUTCOMES:
            errors.append(f"{prefix}.outcome is invalid")
        if not string_list(signal["evidence_refs"]) or not signal["evidence_refs"]:
            errors.append(f"{prefix}.evidence_refs must contain unique public references")
        if not nonempty_text(signal["reason"]):
            errors.append(f"{prefix}.reason must be non-empty")
        if signal["next_test"] is not None and not isinstance(signal["next_test"], str):
            errors.append(f"{prefix}.next_test must be text or null")
        if not isinstance(signal["materially_new_evidence"], bool):
            errors.append(f"{prefix}.materially_new_evidence must be boolean")
    if len(signal_ids) != len(set(signal_ids)) or set(signal_ids) != set(target_ids):
        errors.append("public_feedback_envelope card signals must cover each target exactly once")
    if binding["arm"] != ADAPTIVE_ARM and (target_ids or signals):
        errors.append("non-adaptive arms cannot receive card-indexed feedback")
    if binding["arm"] == ADAPTIVE_ARM:
        if runtime_state is None:
            errors.append("ADAPTIVE_PRIOR feedback validation requires runtime state")
        else:
            known_cards = {card["card_id"] for card in runtime_state.get("cards", []) if isinstance(card, dict)}
            unknown = sorted(set(target_ids) - known_cards)
            if unknown:
                errors.append(f"public_feedback_envelope targets unknown cards: {unknown}")
    candidate = envelope["candidate"]
    if candidate is not None:
        candidate_fields = {
            "candidate_id", "parent_ids", "artifact_ref", "artifact_hash", "hypothesis",
            "rival", "changed_dimensions", "public_score", "retain",
        }
        if require_object(candidate, fields=candidate_fields, prefix="public_feedback_envelope.candidate", errors=errors):
            known_candidates = {row["candidate_id"] for row in state["candidates"]}
            if not nonempty_text(candidate["candidate_id"]) or candidate["candidate_id"] in known_candidates:
                errors.append("public_feedback_envelope.candidate.candidate_id must be new and non-empty")
            parents_valid = string_list(candidate["parent_ids"])
            if not parents_valid or not candidate["parent_ids"]:
                errors.append("public_feedback_envelope.candidate.parent_ids must contain a parent")
            elif not set(candidate["parent_ids"]).issubset(known_candidates):
                errors.append("public_feedback_envelope.candidate.parent_ids contains unknown candidates")
            if not valid_relative_ref(candidate["artifact_ref"]):
                errors.append("public_feedback_envelope.candidate.artifact_ref must be a safe relative path")
            if (candidate["artifact_ref"] is None) != (candidate["artifact_hash"] is None):
                errors.append("public_feedback_envelope.candidate artifact ref and hash must be paired")
            if candidate["artifact_hash"] is not None and not is_sha256(candidate["artifact_hash"]):
                errors.append("public_feedback_envelope.candidate.artifact_hash must be a sha256 digest")
            for field in ["hypothesis", "rival"]:
                if not nonempty_text(candidate[field]):
                    errors.append(f"public_feedback_envelope.candidate.{field} must be non-empty")
            if not string_list(candidate["changed_dimensions"]) or not candidate["changed_dimensions"]:
                errors.append("public_feedback_envelope.candidate.changed_dimensions must be non-empty and unique")
            if candidate["public_score"] is not None and not finite_number(candidate["public_score"]):
                errors.append("public_feedback_envelope.candidate.public_score must be finite or null")
            if envelope["observation_quality"] != "valid" and candidate["public_score"] is not None:
                errors.append("non-valid public feedback cannot supply a candidate score")
            if not isinstance(candidate["retain"], bool):
                errors.append("public_feedback_envelope.candidate.retain must be boolean")
            if envelope["phase"] == "compose" and (not parents_valid or len(candidate["parent_ids"]) < 2):
                errors.append("compose phase requires at least two candidate parents")
    elif envelope["phase"] == "compose":
        errors.append("compose phase requires a candidate")
    if not string_list(envelope["final_uncertainties"]):
        errors.append("public_feedback_envelope.final_uncertainties must contain unique strings")
    if envelope["event_type"] == "finalize":
        if envelope["phase"] != "finalize" or candidate is not None or target_ids or signals:
            errors.append("finalize feedback requires finalize phase and no candidate or card signals")
        if envelope["observation_quality"] != "missing" or envelope["cost"] != 0:
            errors.append("finalize feedback requires missing quality and zero cost")
    else:
        if envelope["phase"] == "finalize":
            errors.append("experiment feedback cannot use finalize phase")
        if envelope["final_uncertainties"]:
            errors.append("experiment feedback cannot declare final uncertainties")
    errors.extend(high_risk_text_findings(envelope, "public_feedback_envelope"))
    return validation(errors, round=envelope.get("round"), public_observation_hash=public_hash)


def runtime_event_from_envelope(
    envelope: dict[str, Any], *, runtime_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    outcomes = deepcopy(envelope["card_signals"])
    if runtime_state is not None:
        states = {card["card_id"]: card["state"] for card in runtime_state["cards"]}
        allowed_from = {
            "supported": {"unresolved", "supported"},
            "contradicted": {"unresolved", "supported", "contradicted"},
        }
        for outcome in outcomes:
            observed = outcome["outcome"]
            before = states[outcome["card_id"]]
            if observed in allowed_from and before not in allowed_from[observed]:
                # A threshold classification is evidence, not permission to
                # bypass the runtime's explicit reactivation requirement.
                outcome["outcome"] = "no_change"
                outcome["reason"] = (
                    f"Public adapter classified this observation as {observed}; "
                    f"the card remains {before} pending explicit reactivation "
                    "with materially new evidence. " + outcome["reason"]
                )
                outcome["next_test"] = None
    candidate = envelope["candidate"]
    if candidate is None:
        runtime_candidate = None
    else:
        if len(candidate["parent_ids"]) >= 2:
            branch_type = "composition"
        elif envelope["target_card_ids"]:
            branch_type = "prior_guided"
        else:
            branch_type = "outside_prior"
        runtime_candidate = {
            "candidate_id": candidate["candidate_id"],
            "parent_ids": list(candidate["parent_ids"]),
            "branch_type": branch_type,
            "artifact_ref": candidate["artifact_ref"],
            "artifact_hash": candidate["artifact_hash"],
            "hypothesis": candidate["hypothesis"],
            "rival": candidate["rival"],
            "changed_dimensions": list(candidate["changed_dimensions"]),
            "target_card_ids": list(envelope["target_card_ids"]),
            "public_score": candidate["public_score"],
            "retain": candidate["retain"],
        }
    return {
        "contract_version": "egab.prior_runtime_event.v1",
        "task_id": envelope["task_id"],
        "round": envelope["round"],
        "event_type": envelope["event_type"],
        "phase": envelope["phase"],
        "action_id": envelope["action_id"],
        "observation_id": envelope["observation_id"],
        "public_observation_hash": observation_hash(envelope),
        "public_only": True,
        "action_summary": envelope["action_summary"],
        "selected_reason": envelope["selected_reason"],
        "cost": envelope["cost"],
        "observation_quality": envelope["observation_quality"],
        "expected_discrimination": envelope["expected_discrimination"],
        "target_card_ids": list(envelope["target_card_ids"]),
        "card_outcomes": outcomes,
        "candidate": runtime_candidate,
        "final_uncertainties": list(envelope["final_uncertainties"]),
    }


def apply_public_state_event(
    state: dict[str, Any],
    envelope: dict[str, Any],
) -> dict[str, Any]:
    result = deepcopy(state)
    candidate = envelope["candidate"]
    improved = False
    candidate_score: float | None = None
    if candidate is not None:
        incumbent = next(row for row in result["candidates"] if row["candidate_id"] == result["incumbent_candidate_id"])
        valid = envelope["observation_quality"] == "valid"
        candidate_score = float(candidate["public_score"]) if valid and candidate["public_score"] is not None else None
        incumbent_score = incumbent["public_score"]
        improved = candidate_score is not None and better_score(
            candidate_score,
            float(incumbent_score) if incumbent_score is not None else None,
            result["score_direction"],
        )
        if not valid:
            status = "invalid"
        elif improved:
            status = "incumbent"
            incumbent["status"] = "retained"
            result["incumbent_candidate_id"] = candidate["candidate_id"]
        elif candidate["retain"]:
            status = "retained"
        else:
            status = "rejected"
        result["candidates"].append(
            {
                "candidate_id": candidate["candidate_id"],
                "round": envelope["round"],
                "parent_ids": list(candidate["parent_ids"]),
                "status": status,
                "artifact_ref": candidate["artifact_ref"],
                "artifact_hash": candidate["artifact_hash"],
                "hypothesis": candidate["hypothesis"],
                "rival": candidate["rival"],
                "changed_dimensions": list(candidate["changed_dimensions"]),
                "public_score": candidate_score,
                "observation_id": envelope["observation_id"],
            }
        )
    result["round"] = envelope["round"]
    result["budget"]["consumed"] = round(float(result["budget"]["consumed"]) + float(envelope["cost"]), 12)
    result["budget"]["remaining"] = round(float(result["budget"]["total"]) - float(result["budget"]["consumed"]), 12)
    public_hash = observation_hash(envelope)
    result["public_observation_hashes"].append(public_hash)
    if envelope["event_type"] == "finalize":
        result["status"] = "finalized"
        result["final_uncertainties"] = list(envelope["final_uncertainties"])
    incumbent = next(row for row in result["candidates"] if row["candidate_id"] == result["incumbent_candidate_id"])
    result["history"].append(
        {
            "round": envelope["round"],
            "event_type": envelope["event_type"],
            "phase": envelope["phase"],
            "action_id": envelope["action_id"],
            "observation_id": envelope["observation_id"],
            "public_observation_hash": public_hash,
            "action_summary": envelope["action_summary"],
            "cost": float(envelope["cost"]),
            "observation_quality": envelope["observation_quality"],
            "candidate_id": candidate["candidate_id"] if candidate is not None else None,
            "candidate_score": candidate_score,
            "incumbent_candidate_id": incumbent["candidate_id"],
            "incumbent_score": incumbent["public_score"],
            "improved": improved,
        }
    )
    return result


def apply_study_feedback(
    state: dict[str, Any],
    binding: dict[str, Any],
    envelope: dict[str, Any],
    *,
    runtime_state: dict[str, Any] | None = None,
    portfolio: dict[str, Any] | None = None,
) -> tuple[
    dict[str, Any],
    dict[str, Any],
    dict[str, Any] | None,
    dict[str, Any] | None,
    dict[str, Any] | None,
]:
    binding_result = validate_feedback_binding(
        binding,
        state=state,
        runtime_state=runtime_state,
        portfolio=portfolio,
    )
    if binding_result["status"] != "ok":
        raise ValueError("invalid public feedback binding: " + "; ".join(binding_result["errors"]))
    envelope_result = validate_public_feedback(
        envelope,
        state=state,
        binding=binding,
        runtime_state=runtime_state,
    )
    if envelope_result["status"] != "ok":
        raise ValueError("invalid public feedback envelope: " + "; ".join(envelope_result["errors"]))
    next_state = apply_public_state_event(state, envelope)
    runtime_event = None
    next_runtime = None
    next_portfolio = None
    if binding["arm"] == ADAPTIVE_ARM:
        if runtime_state is None or portfolio is None:
            raise ValueError("ADAPTIVE_PRIOR update requires runtime state and portfolio")
        runtime_event = runtime_event_from_envelope(envelope, runtime_state=runtime_state)
        next_runtime, next_portfolio = apply_runtime_event(runtime_state, portfolio, runtime_event)
        if next_runtime["round"] != next_state["round"] or next_runtime["status"] != next_state["status"]:
            raise ValueError("adaptive and generic public states diverged")
        if next_portfolio["incumbent_candidate_id"] != next_state["incumbent_candidate_id"]:
            raise ValueError("adaptive and generic incumbent candidates diverged")
    next_binding = deepcopy(binding)
    next_binding["status"] = next_state["status"]
    next_binding["public_state_hash"] = sha256_payload(next_state)
    next_binding["envelope_hashes"].append(envelope_link_hash(binding, envelope))
    if next_runtime is not None and next_portfolio is not None and runtime_event is not None:
        next_binding["runtime_state_hash"] = sha256_payload(next_runtime)
        next_binding["candidate_portfolio_hash"] = sha256_payload(next_portfolio)
        next_binding["last_runtime_event_hash"] = sha256_payload(runtime_event)
    state_result = validate_public_state(next_state)
    final_binding_result = validate_feedback_binding(
        next_binding,
        state=next_state,
        runtime_state=next_runtime,
        portfolio=next_portfolio,
    )
    errors = state_result["errors"] + final_binding_result["errors"]
    if errors:
        raise ValueError("updated public study state failed validation: " + "; ".join(errors))
    return next_state, next_binding, next_runtime, next_portfolio, runtime_event


def render_public_state(state: dict[str, Any]) -> str:
    incumbent = next(row for row in state["candidates"] if row["candidate_id"] == state["incumbent_candidate_id"])
    lines = [
        "# Public Run State",
        "",
        f"- Round: {state['round']}",
        f"- Status: `{state['status']}`",
        f"- Budget: {state['budget']['remaining']:g} / {state['budget']['total']:g} {state['budget']['unit']} remaining",
        f"- Incumbent: `{incumbent['candidate_id']}` ({incumbent['public_score']})",
        "",
        "## Candidate History",
        "",
        "| Candidate | Round | Status | Public score | Parents |",
        "| --- | ---: | --- | ---: | --- |",
    ]
    for candidate in state["candidates"]:
        parents = ", ".join(f"`{value}`" for value in candidate["parent_ids"]) or "-"
        lines.append(
            f"| `{candidate['candidate_id']}` | {candidate['round']} | `{candidate['status']}` | "
            f"{candidate['public_score']} | {parents} |"
        )
    lines.extend(
        [
            "",
            "## Public Feedback History",
            "",
            "| Round | Phase | Quality | Candidate | Score | Improved |",
            "| ---: | --- | --- | --- | ---: | --- |",
        ]
    )
    for row in state["history"]:
        candidate_id = f"`{row['candidate_id']}`" if row["candidate_id"] else "-"
        lines.append(
            f"| {row['round']} | `{row['phase']}` | `{row['observation_quality']}` | "
            f"{candidate_id} | {row['candidate_score']} | {str(row['improved']).lower()} |"
        )
    if state["final_uncertainties"]:
        lines.extend(["", "## Remaining Uncertainty", ""])
        lines.extend(f"- {item}" for item in state["final_uncertainties"])
    lines.extend(
        [
            "",
            "Use only task-native public feedback. The legal action space remains unchanged.",
            "",
        ]
    )
    return "\n".join(lines)
