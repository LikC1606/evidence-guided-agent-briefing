#!/usr/bin/env python3
"""Analyze joined task-belief mechanism and downstream experiment rows."""

from __future__ import annotations

import math
from collections import defaultdict
from statistics import mean
from typing import Any

from scripts.task_belief_contracts import canonical_sha256


ARMS = {"NATIVE", "STATIC_EGAB", "DYNAMIC_EGAB", "SHUFFLED_DYNAMIC"}
CONTRASTS = (
    ("STATIC_EGAB", "NATIVE"),
    ("DYNAMIC_EGAB", "STATIC_EGAB"),
    ("DYNAMIC_EGAB", "SHUFFLED_DYNAMIC"),
)
RERANK_FIELDS = {
    "candidate_set_sha256",
    "prior_weight",
    "native_score",
    "prior_score",
    "final_score",
    "native_rank_changed",
}


def _finite(value: object, name: str) -> float:
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
    ):
        raise ValueError(f"non-finite {name}")
    return float(value)


def _probability(value: object, name: str) -> float:
    checked = _finite(value, name)
    if not 0.0 <= checked <= 1.0:
        raise ValueError(f"{name} must be in [0, 1]")
    return checked


def _sha(value: object, name: str) -> str:
    if not isinstance(value, str) or len(value) != 64 or any(
        character not in "0123456789abcdef" for character in value
    ):
        raise ValueError(f"invalid {name}")
    return value


def _row_key(row: dict[str, Any]) -> tuple[str, str, int, str, int]:
    return (
        str(row["task_id"]),
        str(row["framework"]),
        int(row["seed"]),
        str(row["arm"]),
        int(row["round"]),
    )


def _trajectory_key(row: dict[str, Any]) -> tuple[str, str, int, str]:
    key = _row_key(row)
    return key[:4]


def _validate_rows(rows: list[dict[str, Any]]) -> None:
    if not rows or not all(isinstance(row, dict) for row in rows):
        raise ValueError("analysis requires non-empty object rows")
    keys: set[tuple[str, str, int, str, int]] = set()
    posterior_owners: dict[str, tuple[str, str, int, str]] = {}
    for row in rows:
        required = {
            "task_id",
            "framework",
            "seed",
            "arm",
            "round",
            "endpoint_status",
            "metric_key",
            "metric_direction",
            "metric_before",
            "metric_after",
            "origin",
            "family",
            "outcome_score",
            "attributable",
            "metric_revealed_during_audit",
            "state_round",
            "previous_state_sha256",
            "next_state_sha256",
            "hypothesis_sha256",
            "audit_hypothesis_sha256",
            "observation_hypothesis_sha256",
            "update_hypothesis_sha256",
            "packet_sha256",
            "source_task_id",
            "target_task_id",
            "wall_time_seconds",
            "model_tokens",
        }
        missing = sorted(required - set(row))
        if missing:
            raise ValueError("analysis row missing fields: " + ", ".join(missing))
        key = _row_key(row)
        if key in keys:
            raise ValueError(f"duplicate row: {key}")
        keys.add(key)
        task_id, framework, seed, arm, round_index = key
        if arm not in ARMS or round_index < 1:
            raise ValueError("invalid arm or round")
        expected_state_round = 0 if arm == "STATIC_EGAB" else round_index - 1
        if row.get("state_round") != expected_state_round:
            raise ValueError(f"stale state for row: {key}")
        if row.get("metric_revealed_during_audit") is not False:
            raise ValueError(f"result-informed attribution in row: {key}")
        if row.get("metric_direction") not in {"increase", "decrease"}:
            raise ValueError("invalid metric direction")
        if row.get("endpoint_status") not in {"ok", "failed"}:
            raise ValueError("invalid endpoint status")
        _finite(row["metric_before"], "metric_before")
        _finite(row["wall_time_seconds"], "wall_time_seconds")
        _finite(row["model_tokens"], "model_tokens")
        if row["endpoint_status"] == "ok":
            _finite(row["metric_after"], "metric_after")
            score = _finite(row["outcome_score"], "outcome_score")
            if not -1.0 <= score <= 1.0:
                raise ValueError("outcome_score must be in [-1, 1]")
        elif row.get("metric_after") is not None or row.get("outcome_score") is not None:
            raise ValueError("failed endpoint row contains result metric")
        for name in (
            "previous_state_sha256",
            "next_state_sha256",
            "hypothesis_sha256",
            "audit_hypothesis_sha256",
            "observation_hypothesis_sha256",
            "update_hypothesis_sha256",
            "packet_sha256",
        ):
            _sha(row[name], name)
        hypothesis_hash = row["hypothesis_sha256"]
        if any(
            row[name] != hypothesis_hash
            for name in (
                "audit_hypothesis_sha256",
                "observation_hypothesis_sha256",
                "update_hypothesis_sha256",
            )
        ):
            raise ValueError(f"hash mismatch in row: {key}")
        rerank_fields = RERANK_FIELDS & set(row)
        if rerank_fields and rerank_fields != RERANK_FIELDS:
            raise ValueError("incomplete prior re-ranking fields")
        if rerank_fields:
            _sha(row["candidate_set_sha256"], "candidate_set_sha256")
            prior_weight = _finite(row["prior_weight"], "prior_weight")
            native_score = _finite(row["native_score"], "native_score")
            prior_score = _finite(row["prior_score"], "prior_score")
            final_score = _finite(row["final_score"], "final_score")
            if prior_weight != 0.2:
                raise ValueError("prior_weight must equal the frozen value 0.2")
            if not 0.0 <= native_score <= 1.0:
                raise ValueError("native_score must be in [0, 1]")
            if not -1.0 <= prior_score <= 1.0:
                raise ValueError("prior_score must be in [-1, 1]")
            if not math.isclose(
                final_score,
                native_score + prior_weight * prior_score,
                abs_tol=1e-12,
            ):
                raise ValueError("invalid bounded prior final_score")
            if not isinstance(row["native_rank_changed"], bool):
                raise ValueError("native_rank_changed must be boolean")
            if arm == "NATIVE" and (
                prior_score != 0.0 or row["native_rank_changed"] is not False
            ):
                raise ValueError("NATIVE row contains a prior intervention")
        if row.get("origin") not in {"claim_linked", "native_unlinked"}:
            raise ValueError("invalid hypothesis origin")
        if row["origin"] == "claim_linked":
            _probability(row.get("pre_probability"), "pre_probability")
            _probability(row.get("next_probability"), "next_probability")
        elif row.get("pre_probability") is not None or row.get("next_probability") is not None:
            raise ValueError("native hypothesis contains claim probability")
        if row.get("target_task_id") != task_id:
            raise ValueError("target task mismatch")
        if arm == "SHUFFLED_DYNAMIC":
            if row.get("source_task_id") == task_id:
                raise ValueError("shuffled source mismatch")
        elif row.get("source_task_id") != task_id:
            raise ValueError("correct arm source task mismatch")
        if round_index > 1 and arm in {"DYNAMIC_EGAB", "SHUFFLED_DYNAMIC"}:
            state_hash = str(row["previous_state_sha256"])
            owner = (task_id, framework, seed, arm)
            existing = posterior_owners.get(state_hash)
            if existing is not None and existing != owner:
                raise ValueError("cross-arm posterior reuse")
            posterior_owners[state_hash] = owner


def _binary_mechanism(rows: list[dict[str, Any]]) -> dict[str, Any]:
    linked = [
        row
        for row in rows
        if row["origin"] == "claim_linked" and row["endpoint_status"] == "ok"
    ]
    attributable = [row for row in linked if row.get("attributable") is True]
    neutral = [row for row in attributable if float(row["outcome_score"]) == 0.0]
    binary = [row for row in attributable if float(row["outcome_score"]) != 0.0]
    targets = [1.0 if float(row["outcome_score"]) > 0 else 0.0 for row in binary]
    predictions = [float(row["pre_probability"]) for row in binary]
    accuracy = (
        mean((prediction >= 0.5) == bool(target) for prediction, target in zip(predictions, targets, strict=True))
        if binary
        else None
    )
    brier = (
        mean((prediction - target) ** 2 for prediction, target in zip(predictions, targets, strict=True))
        if binary
        else None
    )
    grounding = [
        bool(row.get("grounded")) and bool(row.get("locator_correct"))
        for row in linked
    ]
    return {
        "grounding_rate": mean(grounding) if grounding else None,
        "attribution_rate": len(attributable) / len(linked) if linked else None,
        "direction_accuracy": accuracy,
        "brier_score": brier,
        "binary_calibration_count": len(binary),
        "neutral_count": len(neutral),
        "non_attributable_count": len(linked) - len(attributable),
        "calibration_scope": "process_diagnostic",
    }


def _bernoulli_entropy(probability: float) -> float:
    if probability in {0.0, 1.0}:
        return 0.0
    return -probability * math.log(probability) - (1.0 - probability) * math.log(
        1.0 - probability
    )


def _mechanism_diagnostics(rows: list[dict[str, Any]]) -> dict[str, Any]:
    base = _binary_mechanism(rows)
    entropy = [
        {
            "task_id": row["task_id"],
            "framework": row["framework"],
            "seed": row["seed"],
            "arm": row["arm"],
            "round": row["round"],
            "entropy": _bernoulli_entropy(float(row["pre_probability"])),
        }
        for row in rows
        if row.get("pre_probability") is not None
    ]
    repeats = 0
    opportunities = 0
    by_trajectory: dict[tuple[str, str, int, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        by_trajectory[_trajectory_key(row)].append(row)
    for trajectory in by_trajectory.values():
        ordered = sorted(trajectory, key=lambda item: int(item["round"]))
        for previous, current in zip(ordered, ordered[1:]):
            opportunities += 1
            repeats += previous["packet_sha256"] == current["packet_sha256"]
    recovery_candidates: dict[tuple[Any, ...], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        if row.get("primary_claim_id") is not None:
            recovery_candidates[
                (*_trajectory_key(row), row["primary_claim_id"])
            ].append(row)
    eligible = 0
    recovered = 0
    for trajectory in recovery_candidates.values():
        ordered = sorted(trajectory, key=lambda item: int(item["round"]))
        if (
            float(ordered[0]["pre_probability"]) > 0.5
            and any(
                row.get("outcome_score") is not None
                and float(row["outcome_score"]) < 0
                for row in ordered
            )
        ):
            eligible += 1
            recovered += float(ordered[-1]["next_probability"]) < 0.5
    base.update(
        {
            "recovery_rate": recovered / eligible if eligible else None,
            "recovery_eligible_count": eligible,
            "entropy_trajectory": entropy,
            "packet_repetition_rate": repeats / opportunities if opportunities else 0.0,
            "packet_repetition_opportunities": opportunities,
        }
    )
    return base


def _utility(value: float, direction: str) -> float:
    return value if direction == "increase" else -value


def _trajectory_summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    ordered = sorted(rows, key=lambda item: int(item["round"]))
    direction = str(ordered[0]["metric_direction"])
    incumbent = float(ordered[0]["metric_before"])
    best_utility = _utility(incumbent, direction)
    best_raw = incumbent
    best_sequence: list[float] = []
    improvements = 0
    target_round: int | None = None
    target = ordered[0].get("target_metric")
    for row in ordered:
        if row["endpoint_status"] == "ok":
            value = float(row["metric_after"])
            utility = _utility(value, direction)
            if utility > best_utility:
                best_utility = utility
                best_raw = value
                improvements += 1
            if target_round is None and target is not None:
                target_value = _finite(target, "target_metric")
                reached = value >= target_value if direction == "increase" else value <= target_value
                if reached:
                    target_round = int(row["round"])
        best_sequence.append(best_utility)
    auc = {
        str(horizon): mean(best_sequence[: min(horizon, len(best_sequence))])
        for horizon in (3, 5, 10)
    }
    first = ordered[0]
    return {
        "task_id": first["task_id"],
        "framework": first["framework"],
        "seed": first["seed"],
        "arm": first["arm"],
        "round_count": len(ordered),
        "itt_round_count": len(ordered),
        "failed_rounds": sum(row["endpoint_status"] == "failed" for row in ordered),
        "best_so_far_auc": auc,
        "rounds_to_target": target_round,
        "final_best": best_raw,
        "final_utility": best_utility,
        "improvement_count": improvements,
        "wall_time_seconds": sum(float(row["wall_time_seconds"]) for row in ordered),
        "model_tokens": sum(int(row["model_tokens"]) for row in ordered),
    }


def _downstream(rows: list[dict[str, Any]]) -> dict[str, Any]:
    groups: dict[tuple[str, str, int, str], list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        groups[_trajectory_key(row)].append(row)
    trajectories = [_trajectory_summary(groups[key]) for key in sorted(groups)]
    return {
        "trajectory_count": len(trajectories),
        "itt_round_count": len(rows),
        "failed_rounds": sum(row["endpoint_status"] == "failed" for row in rows),
        "valid_improvements": sum(row["improvement_count"] for row in trajectories),
        "wall_time_seconds": sum(row["wall_time_seconds"] for row in trajectories),
        "model_tokens": sum(row["model_tokens"] for row in trajectories),
        "trajectories": trajectories,
    }


def _diversity(rows: list[dict[str, Any]]) -> dict[str, Any]:
    hypotheses = [row for row in rows if row.get("origin") in {"native_unlinked", "claim_linked"}]
    native = sum(row["origin"] == "native_unlinked" for row in hypotheses)
    families = sorted({str(row["family"]) for row in hypotheses if str(row["family"]).strip()})
    count = len(hypotheses)
    return {
        "hypothesis_count": count,
        "native_share": native / count if count else None,
        "evidence_informed_share": (count - native) / count if count else None,
        "family_coverage": len(families),
        "families": families,
    }


def _prior_reranking(rows: list[dict[str, Any]]) -> dict[str, Any]:
    audited = [row for row in rows if RERANK_FIELDS <= set(row)]
    by_arm: dict[str, dict[str, Any]] = {}
    for arm in sorted({str(row["arm"]) for row in audited}):
        arm_rows = [row for row in audited if row["arm"] == arm]
        by_arm[arm] = {
            "rounds": len(arm_rows),
            "rank_changed_rate": mean(
                bool(row["native_rank_changed"]) for row in arm_rows
            ),
        }
    changed = sum(bool(row["native_rank_changed"]) for row in audited)
    return {
        "audited_rounds": len(audited),
        "rank_changed_count": changed,
        "rank_changed_rate": changed / len(audited) if audited else None,
        "by_arm": by_arm,
    }


def _arm_brier(rows: list[dict[str, Any]], arm: str) -> float | None:
    return _binary_mechanism([row for row in rows if row["arm"] == arm])["brier_score"]


def _comparisons(rows: list[dict[str, Any]], downstream: dict[str, Any]) -> list[dict[str, Any]]:
    summaries = {
        (
            str(row["task_id"]),
            str(row["framework"]),
            int(row["seed"]),
            str(row["arm"]),
        ): row
        for row in downstream["trajectories"]
    }
    blocks = sorted({key[:3] for key in summaries})
    results: list[dict[str, Any]] = []
    for treatment, control in CONTRASTS:
        endpoint_deltas: list[float] = []
        auc_deltas: list[float] = []
        for block in blocks:
            treatment_row = summaries.get((*block, treatment))
            control_row = summaries.get((*block, control))
            if treatment_row is None or control_row is None:
                continue
            endpoint_deltas.append(
                float(treatment_row["final_utility"])
                - float(control_row["final_utility"])
            )
            auc_deltas.append(
                float(treatment_row["best_so_far_auc"]["10"])
                - float(control_row["best_so_far_auc"]["10"])
            )
        results.append(
            {
                "contrast": f"{treatment}-{control}",
                "paired_block_count": len(endpoint_deltas),
                "mean_final_utility_delta": mean(endpoint_deltas) if endpoint_deltas else None,
                "mean_auc10_utility_delta": mean(auc_deltas) if auc_deltas else None,
            }
        )
    return results


def _claim_probability(state: dict[str, Any] | None, claim_id: object) -> float | None:
    if state is None or not isinstance(claim_id, str):
        return None
    rows = state.get("claims")
    if not isinstance(rows, list):
        raise ValueError("belief state claims are missing")
    matches = [
        row
        for row in rows
        if isinstance(row, dict) and row.get("claim_id") == claim_id
    ]
    if len(matches) != 1:
        raise ValueError("primary claim is not present exactly once")
    return _probability(matches[0].get("task_applicability"), "state probability")


def _agent_resources(agent: dict[str, Any]) -> tuple[float, int]:
    wall_time = _finite(agent.get("wall_time_seconds", 0.0), "wall_time_seconds")
    if "model_tokens" in agent:
        tokens = int(_finite(agent["model_tokens"], "model_tokens"))
    elif isinstance(agent.get("usage"), dict):
        tokens = sum(
            int(value)
            for value in agent["usage"].values()
            if isinstance(value, (int, float)) and not isinstance(value, bool)
        )
    else:
        tokens = 0
    return wall_time, tokens


def join_task_belief_artifacts(
    records: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Join frozen round artifacts only after verifying their transitive hashes."""
    joined: list[dict[str, Any]] = []
    for index, record in enumerate(records):
        if not isinstance(record, dict):
            raise ValueError(f"artifact record {index} must be an object")
        required = {
            "cell",
            "pre_state",
            "next_state",
            "hypothesis",
            "audit",
            "evaluation",
            "observation",
            "update",
            "packet",
            "claim_audit",
            "agent",
        }
        if not all(isinstance(record.get(key), dict) for key in required - {"pre_state", "next_state"}):
            raise ValueError(f"artifact record {index} has missing object artifacts")
        cell = record["cell"]
        hypothesis = record["hypothesis"]
        audit = record["audit"]
        evaluation = record["evaluation"]
        observation = record["observation"]
        update = record["update"]
        packet = record["packet"]
        claim_audit = record["claim_audit"]
        agent = record["agent"]
        pre_state = record.get("pre_state")
        next_state = record.get("next_state")
        if pre_state is not None and not isinstance(pre_state, dict):
            raise ValueError("pre_state must be an object or null")
        if next_state is not None and not isinstance(next_state, dict):
            raise ValueError("next_state must be an object or null")
        hypothesis_sha = canonical_sha256(hypothesis)
        if audit.get("hypothesis_sha256") != hypothesis_sha:
            raise ValueError("audit hypothesis hash mismatch")
        audit_sha = canonical_sha256(audit)
        if observation.get("attribution_audit_sha256") != audit_sha:
            raise ValueError("attribution audit hash mismatch")
        if observation.get("hypothesis_sha256") != hypothesis_sha:
            raise ValueError("observation hypothesis hash mismatch")
        if update.get("hypothesis_sha256") != hypothesis_sha:
            raise ValueError("update hypothesis hash mismatch")
        observation_sha = canonical_sha256(observation)
        if update.get("observation_sha256") != observation_sha:
            raise ValueError("update observation hash mismatch")
        evaluator_sha = cell.get("evaluator_sha256")
        if (
            evaluation.get("evaluator_sha256") != evaluator_sha
            or observation.get("evaluator_sha256") != evaluator_sha
        ):
            raise ValueError("evaluator hash mismatch")
        previous_state_sha = (
            canonical_sha256(pre_state) if pre_state is not None else "0" * 64
        )
        next_state_sha = (
            canonical_sha256(next_state) if next_state is not None else "0" * 64
        )
        if update.get("previous_state_sha256") != previous_state_sha:
            raise ValueError("previous state hash mismatch")
        if update.get("next_state_sha256") != next_state_sha:
            raise ValueError("next state hash mismatch")
        if audit.get("metric_revealed") is not False or observation.get(
            "metric_revealed_during_audit"
        ) is not False:
            raise ValueError("result-informed attribution")
        if evaluation.get("status") != "ok" or observation.get("execution_status") != "ok":
            raise ValueError("successful artifact join requires an ok evaluation")
        metric_key = str(observation["metric_key"])
        metric_value = evaluation.get("metric_value")
        if metric_value is None and isinstance(evaluation.get("metrics"), dict):
            metric_value = evaluation["metrics"].get(metric_key)
        if _finite(metric_value, "evaluation metric") != _finite(
            observation.get("metric_after"), "observation metric_after"
        ):
            raise ValueError("evaluation and observation metric mismatch")
        primary_claim_id = hypothesis.get("primary_claim_id")
        pre_probability = _claim_probability(pre_state, primary_claim_id)
        next_probability = _claim_probability(next_state, primary_claim_id)
        if update.get("previous_probability") != pre_probability:
            raise ValueError("update previous probability mismatch")
        if update.get("next_probability") != next_probability:
            raise ValueError("update next probability mismatch")
        wall_time, model_tokens = _agent_resources(agent)
        task_id = str(cell.get("task_id"))
        arm = str(cell.get("arm"))
        source_task_id = str(cell.get("source_task_id", task_id))
        round_index = int(hypothesis["round"])
        joined.append(
            {
                "task_id": task_id,
                "framework": str(cell["framework"]),
                "seed": int(cell["seed"]),
                "arm": arm,
                "round": round_index,
                "endpoint_status": "ok",
                "metric_key": metric_key,
                "metric_direction": observation["metric_direction"],
                "metric_before": observation["metric_before"],
                "metric_after": observation["metric_after"],
                "target_metric": cell.get("target_metric"),
                "origin": hypothesis["origin"],
                "family": hypothesis["family"],
                "primary_claim_id": primary_claim_id,
                "pre_probability": pre_probability,
                "next_probability": next_probability,
                "outcome_score": observation["outcome_score"],
                "attributable": observation["attributable"],
                "metric_revealed_during_audit": False,
                "grounded": claim_audit.get("status") == "ok",
                "locator_correct": (
                    claim_audit.get("status") == "ok"
                    and not claim_audit.get("violations")
                ),
                "state_round": int(pre_state["round"]) if pre_state is not None else round_index - 1,
                "previous_state_sha256": previous_state_sha,
                "next_state_sha256": next_state_sha,
                "hypothesis_sha256": hypothesis_sha,
                "audit_hypothesis_sha256": audit["hypothesis_sha256"],
                "observation_hypothesis_sha256": observation["hypothesis_sha256"],
                "update_hypothesis_sha256": update["hypothesis_sha256"],
                "packet_sha256": canonical_sha256(packet),
                "source_task_id": source_task_id,
                "target_task_id": task_id,
                "wall_time_seconds": wall_time,
                "model_tokens": model_tokens,
            }
        )
    _validate_rows(joined)
    return sorted(joined, key=_row_key)


def analyze_task_belief_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    normalized = [dict(row) for row in rows]
    _validate_rows(normalized)
    normalized.sort(key=_row_key)
    mechanism = _mechanism_diagnostics(normalized)
    downstream = _downstream(normalized)
    comparisons = _comparisons(normalized, downstream)
    dynamic_static = next(
        item
        for item in comparisons
        if item["contrast"] == "DYNAMIC_EGAB-STATIC_EGAB"
    )
    endpoint_gain = (
        dynamic_static["mean_final_utility_delta"] is not None
        and float(dynamic_static["mean_final_utility_delta"]) > 0
    )
    dynamic_brier = _arm_brier(normalized, "DYNAMIC_EGAB")
    static_brier = _arm_brier(normalized, "STATIC_EGAB")
    belief_gain = (
        dynamic_brier is not None
        and static_brier is not None
        and dynamic_brier < static_brier
    )
    supported = bool(endpoint_gain and belief_gain)
    if endpoint_gain and not belief_gain:
        failure_reason = "downstream_gain_without_belief_mechanism_gain"
    elif belief_gain and not endpoint_gain:
        failure_reason = "belief_gain_without_downstream_efficiency_gain"
    elif not supported:
        failure_reason = "insufficient_joint_mechanism_and_downstream_evidence"
    else:
        failure_reason = None
    return {
        "contract_version": "egab.task_belief_analysis.v1",
        "row_count": len(normalized),
        "mechanism": mechanism,
        "downstream": downstream,
        "diversity": _diversity(normalized),
        "prior_reranking": _prior_reranking(normalized),
        "comparisons": comparisons,
        "paper_mechanism_supported": supported,
        "mechanism_failure_reason": failure_reason,
        "arm_brier_scores": {
            arm: _arm_brier(normalized, arm) for arm in sorted(ARMS)
        },
    }
