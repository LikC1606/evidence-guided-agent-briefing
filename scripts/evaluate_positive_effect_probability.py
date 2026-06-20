#!/usr/bin/env python3
"""Evaluate whether completed EGAB outcomes support a target positive-effect probability."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

try:
    from scripts.build_route_outcome_memory import classify_effect, parse_float, parse_int, read_json, write_json
    from scripts.build_route_outcome_memory_bank_from_runs import probability_claim_provenance_errors
except ModuleNotFoundError:
    from build_route_outcome_memory import classify_effect, parse_float, parse_int, read_json, write_json
    from build_route_outcome_memory_bank_from_runs import probability_claim_provenance_errors


CONTRACT_VERSION = "egab.positive_effect_probability.v1"
ROOT = Path(__file__).resolve().parents[1]


def display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(ROOT))
    except ValueError:
        return str(resolved)


def comparison_rows(payload: dict[str, Any]) -> list[dict[str, Any]]:
    rows = payload.get("comparisons")
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict)]


def select_comparison_row(payload: dict[str, Any], metric: str | None) -> dict[str, Any] | None:
    rows = comparison_rows(payload)
    if metric:
        for row in rows:
            if str(row.get("metric") or "") == metric:
                return row
        return None
    return rows[0] if rows else None


def ci_values(row: dict[str, Any]) -> tuple[float | None, float | None]:
    ci = row.get("bootstrap_ci95_improvement")
    if isinstance(ci, list) and len(ci) >= 2:
        return parse_float(ci[0]), parse_float(ci[1])
    return None, None


def outcome_from_comparison(
    row: dict[str, Any],
    *,
    min_matched_seeds: int,
    positive_threshold: float,
    negative_threshold: float,
) -> tuple[str, str]:
    ci_low, ci_high = ci_values(row)
    return classify_effect(
        mean_improvement=parse_float(row.get("mean_improvement")),
        ci_low=ci_low,
        ci_high=ci_high,
        matched_seed_count=parse_int(row.get("matched_seed_count")),
        min_matched_seeds=min_matched_seeds,
        positive_threshold=positive_threshold,
        negative_threshold=negative_threshold,
    )


def memory_leakage_status(memory: dict[str, Any]) -> tuple[bool, str]:
    provenance = memory.get("provenance")
    if not isinstance(provenance, dict):
        return False, "missing provenance"
    if provenance.get("leakage_safe") is not True:
        return False, "provenance.leakage_safe is not true"
    if provenance.get("uses_current_ablation_endpoint_outcomes") is True:
        return False, "uses current ablation endpoint outcomes"
    return True, ""


def memory_source_inclusion(outcome: str, matched_seed_count: int, min_matched_seeds: int) -> tuple[bool, str]:
    if outcome not in {"positive", "negative", "mixed"}:
        return False, outcome or "missing_outcome"
    if matched_seed_count < min_matched_seeds:
        return False, "insufficient_matched_seeds"
    return True, ""


def outcomes_from_memory(memory: dict[str, Any], source_path: str, *, min_matched_seeds: int) -> list[dict[str, Any]]:
    rows = memory.get("sources")
    profile_key = memory.get("profile_key") if isinstance(memory.get("profile_key"), dict) else {}
    leakage_safe, leakage_reason = memory_leakage_status(memory)
    if not leakage_safe:
        return [
            {
                "source": source_path,
                "source_id": "memory",
                "metric": "",
                "outcome": "unsafe_provenance",
                "confidence": "excluded",
                "matched_seed_count": 0,
                "mean_improvement": None,
                "profile_key": profile_key,
                "included": False,
                "excluded_reason": leakage_reason,
            }
        ]
    if not isinstance(rows, list):
        return []
    output: list[dict[str, Any]] = []
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            continue
        outcome = str(row.get("outcome") or "")
        matched_seed_count = parse_int(row.get("matched_seed_count"))
        included, excluded_reason = memory_source_inclusion(outcome, matched_seed_count, min_matched_seeds)
        row_profile = row.get("profile_key") if isinstance(row.get("profile_key"), dict) else profile_key
        output.append(
            {
                "source": source_path,
                "source_id": str(row.get("source_id") or f"S{index:03d}"),
                "task_root": str(row.get("task_root") or ""),
                "comparison_json": str(row.get("comparison_json") or ""),
                "control_arm": str(row.get("control_arm") or ""),
                "treatment_arm": str(row.get("treatment_arm") or ""),
                "metric": str(row.get("metric") or ""),
                "outcome": outcome,
                "confidence": str(row.get("confidence") or ""),
                "matched_seed_count": matched_seed_count,
                "mean_improvement": parse_float(row.get("mean_improvement")),
                "profile_key": selected_profile_key(row_profile) if isinstance(row_profile, dict) else {},
                "included": included,
                "excluded_reason": excluded_reason,
            }
        )
    return output


def outcomes_from_direct_memory_path(path: Path) -> list[dict[str, Any]]:
    return [
        {
            "source": display_path(path),
            "source_id": "memory",
            "metric": "",
            "outcome": "unsafe_provenance",
            "confidence": "excluded",
            "matched_seed_count": 0,
            "mean_improvement": None,
            "profile_key": {},
            "included": False,
            "excluded_reason": "direct --memory inputs are not accepted for probability claims; use outcome-bank-from-runs --for-probability-claim",
        }
    ]


def outcomes_from_memory_bank(path: Path, *, min_matched_seeds: int) -> list[dict[str, Any]]:
    payload = read_json(path)
    discovery = payload.get("discovery") if isinstance(payload.get("discovery"), dict) else {}
    if discovery.get("for_probability_claim") is not True:
        return [
            {
                "source": display_path(path),
                "source_id": "memory_bank",
                "metric": "",
                "outcome": "unsafe_provenance",
                "confidence": "excluded",
                "matched_seed_count": 0,
                "mean_improvement": None,
                "profile_key": {},
                "included": False,
                "excluded_reason": "memory bank was not built with outcome-bank-from-runs --for-probability-claim",
            }
        ]
    rows = payload.get("memories")
    if not isinstance(rows, list):
        return []
    output: list[dict[str, Any]] = []
    for index, entry in enumerate(rows, start=1):
        if not isinstance(entry, dict):
            continue
        memory = entry.get("memory")
        if not isinstance(memory, dict):
            continue
        source_path = str(entry.get("source_path") or f"{display_path(path)}#memory-{index}")
        output.extend(outcomes_from_memory(memory, source_path, min_matched_seeds=min_matched_seeds))
    return output


def selected_profile_key(profile: dict[str, Any]) -> dict[str, str]:
    direction = str(profile.get("metric_direction") or "").strip().lower()
    if direction in {"min", "lower", "lower_is_better"}:
        direction = "lower"
    elif direction in {"max", "higher", "higher_is_better"}:
        direction = "higher"
    elif direction not in {"higher", "lower"}:
        direction = direction or "unknown"
    return {
        "execution_mode": str(profile.get("execution_mode") or ""),
        "domain_pack": str(profile.get("domain_pack") or ""),
        "metric_direction": direction,
    }


def profile_key_from_task_root(task_root: Path | None) -> dict[str, str]:
    if task_root is None:
        return {}
    policy_path = task_root / "policy_ir.json"
    if policy_path.is_file():
        try:
            policy_ir = read_json(policy_path)
        except Exception:
            policy_ir = {}
        profile = policy_ir.get("task_profile") if isinstance(policy_ir.get("task_profile"), dict) else {}
        if profile:
            return selected_profile_key(profile)
    profile_path = task_root / "task_profile.json"
    if profile_path.is_file():
        try:
            profile = read_json(profile_path)
        except Exception:
            profile = {}
        if isinstance(profile, dict):
            return selected_profile_key(profile)
    return {}


def outcomes_from_comparison_path(
    path: Path,
    *,
    metric: str | None,
    task_root: Path | None,
    min_matched_seeds: int,
    positive_threshold: float,
    negative_threshold: float,
) -> list[dict[str, Any]]:
    payload = read_json(path)
    comparison_source = display_path(path)
    task_root_display = display_path(task_root) if task_root is not None else ""
    profile_key = profile_key_from_task_root(task_root)
    row = select_comparison_row(payload, metric)
    if row is None:
        return [
            {
                "source": comparison_source,
                "source_id": "comparison",
                "task_root": task_root_display,
                "comparison_json": comparison_source,
                "control_arm": str(payload.get("control_arm") or ""),
                "treatment_arm": str(payload.get("treatment_arm") or ""),
                "metric": metric or "",
                "outcome": "insufficient_matched_seeds",
                "confidence": "missing_metric",
                "matched_seed_count": 0,
                "mean_improvement": None,
                "profile_key": profile_key,
                "included": False,
                "excluded_reason": "metric not found" if metric else "comparison contains no metric rows",
            }
        ]
    provenance_errors = probability_claim_provenance_errors(
        payload,
        path,
        str(row.get("metric") or metric or ""),
        min_matched_seeds,
    )
    if provenance_errors:
        return [
            {
                "source": comparison_source,
                "source_id": "comparison",
                "task_root": task_root_display,
                "comparison_json": comparison_source,
                "control_arm": str(payload.get("control_arm") or ""),
                "treatment_arm": str(payload.get("treatment_arm") or ""),
                "metric": str(row.get("metric") or metric or ""),
                "outcome": "unsafe_provenance",
                "confidence": "excluded",
                "matched_seed_count": 0,
                "mean_improvement": None,
                "profile_key": profile_key,
                "included": False,
                "excluded_reason": "; ".join(provenance_errors),
            }
        ]
    outcome, confidence = outcome_from_comparison(
        row,
        min_matched_seeds=min_matched_seeds,
        positive_threshold=positive_threshold,
        negative_threshold=negative_threshold,
    )
    return [
        {
            "source": comparison_source,
            "source_id": "comparison",
            "task_root": task_root_display,
            "comparison_json": comparison_source,
            "control_arm": str(payload.get("control_arm") or ""),
            "treatment_arm": str(payload.get("treatment_arm") or ""),
            "metric": str(row.get("metric") or ""),
            "outcome": outcome,
            "confidence": confidence,
            "matched_seed_count": parse_int(row.get("matched_seed_count")),
            "mean_improvement": parse_float(row.get("mean_improvement")),
            "profile_key": profile_key,
            "included": outcome in {"positive", "negative", "mixed"},
            "excluded_reason": "" if outcome in {"positive", "negative", "mixed"} else outcome,
        }
    ]


def normalized_identity_part(value: object) -> str:
    return " ".join(str(value or "").strip().split())


def outcome_identity(row: dict[str, Any]) -> str:
    metric = normalized_identity_part(row.get("metric"))
    comparison_json = normalized_identity_part(row.get("comparison_json"))
    control_arm = normalized_identity_part(row.get("control_arm"))
    treatment_arm = normalized_identity_part(row.get("treatment_arm"))
    if comparison_json:
        return "|".join(
            [
                "comparison",
                comparison_json,
                f"metric={metric}",
                f"control={control_arm}",
                f"treatment={treatment_arm}",
            ]
        )
    task_root = normalized_identity_part(row.get("task_root"))
    if task_root:
        return "|".join(
            [
                "task",
                task_root,
                f"metric={metric}",
                f"control={control_arm}",
                f"treatment={treatment_arm}",
            ]
        )
    return "|".join(
        [
            "source",
            normalized_identity_part(row.get("source")),
            normalized_identity_part(row.get("source_id")),
            f"metric={metric}",
        ]
    )


def outcome_content_signature(row: dict[str, Any]) -> tuple[Any, ...]:
    return (
        row.get("included") is True,
        normalized_identity_part(row.get("outcome")),
        normalized_identity_part(row.get("confidence")),
        parse_int(row.get("matched_seed_count")),
        parse_float(row.get("mean_improvement")),
    )


def mark_excluded(row: dict[str, Any], reason: str) -> dict[str, Any]:
    output = dict(row)
    output["included"] = False
    output["excluded_reason"] = reason
    return output


def deduplicate_outcomes(outcomes: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, int]]:
    grouped: dict[str, list[tuple[int, dict[str, Any]]]] = {}
    with_identity: list[dict[str, Any]] = []
    for index, row in enumerate(outcomes):
        output = dict(row)
        identity = outcome_identity(output)
        output["outcome_identity"] = identity
        with_identity.append(output)
        grouped.setdefault(identity, []).append((index, output))

    deduplicated = list(with_identity)
    duplicate_excluded = 0
    conflicting_duplicate_excluded = 0
    for identity, items in grouped.items():
        if len(items) <= 1:
            continue
        signatures = {outcome_content_signature(row) for _, row in items}
        if len(signatures) > 1:
            for index, row in items:
                deduplicated[index] = mark_excluded(row, "conflicting duplicate outcome identity")
            conflicting_duplicate_excluded += len(items)
            continue
        _, first = items[0]
        deduplicated[items[0][0]] = first
        for index, row in items[1:]:
            duplicate = mark_excluded(row, "duplicate outcome identity")
            duplicate["duplicate_of"] = identity
            deduplicated[index] = duplicate
            duplicate_excluded += 1

    return deduplicated, {
        "raw_outcomes": len(outcomes),
        "unique_outcome_identities": len(grouped),
        "duplicate_excluded": duplicate_excluded,
        "conflicting_duplicate_excluded": conflicting_duplicate_excluded,
    }


def beta_tail_probability_integer(alpha: int, beta: int, threshold: float) -> float:
    if threshold <= 0:
        return 1.0
    if threshold >= 1:
        return 0.0
    n = alpha + beta - 1
    total = 0.0
    for j in range(alpha):
        total += math.comb(n, j) * (threshold**j) * ((1 - threshold) ** (n - j))
    return max(0.0, min(1.0, total))


def additional_positive_outcomes_needed(
    *,
    included_count: int,
    positive_count: int,
    nonpositive_count: int,
    target_probability: float,
    posterior_confidence_threshold: float,
    min_outcomes: int,
    prior_alpha: int,
    prior_beta: int,
    max_extra: int = 10000,
) -> int | None:
    for extra in range(max_extra + 1):
        candidate_included = included_count + extra
        alpha = prior_alpha + positive_count + extra
        beta = prior_beta + nonpositive_count
        posterior_predictive = alpha / (alpha + beta) if alpha + beta else 0.0
        posterior_rate_tail = beta_tail_probability_integer(alpha, beta, target_probability)
        if (
            candidate_included >= min_outcomes
            and posterior_predictive >= target_probability
            and posterior_rate_tail >= posterior_confidence_threshold
        ):
            return extra
    return None


def profile_bucket(row: dict[str, Any]) -> str:
    profile = row.get("profile_key")
    if not isinstance(profile, dict):
        profile = {}
    execution_mode = normalized_identity_part(profile.get("execution_mode")) or "unknown_execution_mode"
    domain_pack = normalized_identity_part(profile.get("domain_pack")) or "unknown_domain_pack"
    metric_direction = normalized_identity_part(profile.get("metric_direction")) or "unknown_metric_direction"
    return "|".join(
        [
            f"execution_mode={execution_mode}",
            f"domain_pack={domain_pack}",
            f"metric_direction={metric_direction}",
        ]
    )


def profile_bucket_counts(outcomes: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in outcomes:
        bucket = profile_bucket(row)
        counts[bucket] = counts.get(bucket, 0) + 1
    return dict(sorted(counts.items()))


def task_identity(row: dict[str, Any]) -> str:
    return normalized_identity_part(row.get("task_root"))


def task_counts(outcomes: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in outcomes:
        task = task_identity(row)
        if not task:
            continue
        counts[task] = counts.get(task, 0) + 1
    return dict(sorted(counts.items()))


def profile_task_pair_counts(outcomes: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in outcomes:
        task = task_identity(row)
        if not task:
            continue
        key = f"{profile_bucket(row)}|task_root={task}"
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items()))


def profile_task_cross_coverage(
    outcomes: list[dict[str, Any]],
    *,
    min_outcomes_per_pair: int,
) -> dict[str, Any]:
    pair_counts = profile_task_pair_counts(outcomes)
    qualified_pairs = {pair: count for pair, count in pair_counts.items() if count >= max(1, min_outcomes_per_pair)}
    profile_to_tasks: dict[str, set[str]] = {}
    task_to_profiles: dict[str, set[str]] = {}
    for row in outcomes:
        task = task_identity(row)
        if not task:
            continue
        profile = profile_bucket(row)
        pair = f"{profile}|task_root={task}"
        if pair not in qualified_pairs:
            continue
        profile_to_tasks.setdefault(profile, set()).add(task)
        task_to_profiles.setdefault(task, set()).add(profile)
    profiles_with_multiple_tasks = sum(1 for tasks in profile_to_tasks.values() if len(tasks) >= 2)
    tasks_with_multiple_profiles = sum(1 for profiles in task_to_profiles.values() if len(profiles) >= 2)
    one_to_one_confounded = bool(qualified_pairs) and profiles_with_multiple_tasks == 0 and tasks_with_multiple_profiles == 0
    return {
        "profile_task_pair_counts": pair_counts,
        "qualified_profile_task_pairs": len(qualified_pairs),
        "min_outcomes_per_pair": max(1, min_outcomes_per_pair),
        "profiles_with_multiple_qualified_tasks": profiles_with_multiple_tasks,
        "tasks_with_multiple_qualified_profiles": tasks_with_multiple_profiles,
        "one_to_one_profile_task_confounding_risk": one_to_one_confounded,
    }


def qualified_profile_buckets(profile_counts: dict[str, int], min_outcomes_per_profile: int) -> dict[str, int]:
    threshold = max(0, min_outcomes_per_profile)
    if threshold <= 0:
        return dict(profile_counts)
    return {bucket: count for bucket, count in profile_counts.items() if count >= threshold}


def qualified_count(counts: dict[str, int], min_outcomes_per_item: int) -> int:
    threshold = max(0, min_outcomes_per_item)
    if threshold <= 0:
        return len(counts)
    return sum(1 for count in counts.values() if count >= threshold)


def additional_profile_outcomes_needed(
    profile_counts: dict[str, int],
    *,
    min_profile_buckets: int,
    min_outcomes_per_profile: int,
) -> int:
    if min_profile_buckets <= 0:
        return 0
    threshold = max(0, min_outcomes_per_profile)
    if threshold <= 0:
        return max(0, min_profile_buckets - len(profile_counts))

    qualified_count = sum(1 for count in profile_counts.values() if count >= threshold)
    needed_buckets = max(0, min_profile_buckets - qualified_count)
    if needed_buckets == 0:
        return 0
    top_up_costs = sorted(threshold - count for count in profile_counts.values() if count < threshold)
    candidate_costs = top_up_costs + [threshold] * needed_buckets
    return sum(candidate_costs[:needed_buckets])


def additional_diversity_outcomes_needed(
    counts: dict[str, int],
    *,
    min_distinct_items: int,
    min_outcomes_per_item: int,
) -> int:
    if min_distinct_items <= 0:
        return 0
    threshold = max(1, min_outcomes_per_item)
    qualified_items = sum(1 for count in counts.values() if count >= threshold)
    needed_items = max(0, min_distinct_items - qualified_items)
    if needed_items == 0:
        return 0
    top_up_costs = sorted(threshold - count for count in counts.values() if 0 < count < threshold)
    candidate_costs = top_up_costs + [threshold] * needed_items
    return sum(candidate_costs[:needed_items])


def evaluate(
    outcomes: list[dict[str, Any]],
    *,
    target_probability: float,
    posterior_confidence_threshold: float,
    min_outcomes: int,
    min_profile_buckets: int,
    min_outcomes_per_profile: int,
    min_distinct_tasks: int,
    min_outcomes_per_task: int,
    global_generalization_claim: bool,
    require_unseen_task_readiness: bool,
    unseen_min_profile_buckets: int,
    unseen_min_outcomes_per_profile: int,
    prior_alpha: int,
    prior_beta: int,
) -> dict[str, Any]:
    audited_outcomes, dedup_audit = deduplicate_outcomes(outcomes)
    included = [row for row in audited_outcomes if row.get("included") is True]
    positive_count = sum(1 for row in included if row.get("outcome") == "positive")
    nonpositive_count = sum(1 for row in included if row.get("outcome") in {"negative", "mixed"})
    alpha = prior_alpha + positive_count
    beta = prior_beta + nonpositive_count
    posterior_predictive = alpha / (alpha + beta) if alpha + beta else 0.0
    posterior_rate_tail = beta_tail_probability_integer(alpha, beta, target_probability)
    enough = len(included) >= min_outcomes
    profile_counts = profile_bucket_counts(included)
    qualified_profiles = qualified_profile_buckets(profile_counts, min_outcomes_per_profile)
    enough_profiles = len(qualified_profiles) >= min_profile_buckets
    task_count_map = task_counts(included)
    qualified_tasks = qualified_count(task_count_map, min_outcomes_per_task)
    enough_tasks = qualified_tasks >= min_distinct_tasks
    cross_coverage = profile_task_cross_coverage(
        included,
        min_outcomes_per_pair=max(min_outcomes_per_task, min_outcomes_per_profile, unseen_min_outcomes_per_profile, 1),
    )
    unseen_qualified_profiles = qualified_profile_buckets(profile_counts, unseen_min_outcomes_per_profile)
    unseen_ready = len(unseen_qualified_profiles) >= unseen_min_profile_buckets
    passed = (
        enough
        and enough_profiles
        and enough_tasks
        and (not require_unseen_task_readiness or unseen_ready)
        and posterior_predictive >= target_probability
        and posterior_rate_tail >= posterior_confidence_threshold
    )
    status = "ok" if passed else (
        "insufficient"
        if not enough or not enough_profiles or not enough_tasks or (require_unseen_task_readiness and not unseen_ready)
        else "failed"
    )
    additional_positive_needed = additional_positive_outcomes_needed(
        included_count=len(included),
        positive_count=positive_count,
        nonpositive_count=nonpositive_count,
        target_probability=target_probability,
        posterior_confidence_threshold=posterior_confidence_threshold,
        min_outcomes=min_outcomes,
        prior_alpha=prior_alpha,
        prior_beta=prior_beta,
    )
    additional_profile_needed = additional_profile_outcomes_needed(
        profile_counts,
        min_profile_buckets=min_profile_buckets,
        min_outcomes_per_profile=min_outcomes_per_profile,
    )
    additional_unseen_profile_needed = additional_profile_outcomes_needed(
        profile_counts,
        min_profile_buckets=unseen_min_profile_buckets,
        min_outcomes_per_profile=unseen_min_outcomes_per_profile,
    )
    additional_task_needed = additional_diversity_outcomes_needed(
        task_count_map,
        min_distinct_items=min_distinct_tasks,
        min_outcomes_per_item=min_outcomes_per_task,
    )
    minimum_additional_needed = (
        max(
            additional_positive_needed,
            additional_profile_needed,
            additional_task_needed,
            additional_unseen_profile_needed if require_unseen_task_readiness else 0,
        )
        if additional_positive_needed is not None
        else None
    )
    return {
        "contract_version": CONTRACT_VERSION,
        "status": status,
        "passed": passed,
        "target_probability": target_probability,
        "posterior_confidence_threshold": posterior_confidence_threshold,
        "min_outcomes": min_outcomes,
        "min_profile_buckets": min_profile_buckets,
        "min_outcomes_per_profile": min_outcomes_per_profile,
        "min_distinct_tasks": min_distinct_tasks,
        "min_outcomes_per_task": min_outcomes_per_task,
        "global_generalization_claim": global_generalization_claim,
        "require_unseen_task_readiness": require_unseen_task_readiness,
        "prior": {"alpha": prior_alpha, "beta": prior_beta},
        "counts": {
            **dedup_audit,
            "included_outcomes": len(included),
            "positive": positive_count,
            "nonpositive": nonpositive_count,
            "excluded": len(audited_outcomes) - len(included),
        },
        "coverage": {
            "distinct_profile_buckets": len(profile_counts),
            "qualified_profile_buckets": len(qualified_profiles),
            "min_profile_buckets": min_profile_buckets,
            "min_outcomes_per_profile": min_outcomes_per_profile,
            "profile_bucket_shortfall": max(0, min_profile_buckets - len(profile_counts)),
            "qualified_profile_bucket_shortfall": max(0, min_profile_buckets - len(qualified_profiles)),
            "profile_bucket_counts": profile_counts,
        },
        "task_coverage": {
            "distinct_tasks": len(task_count_map),
            "qualified_tasks": qualified_tasks,
            "min_distinct_tasks": min_distinct_tasks,
            "min_outcomes_per_task": min_outcomes_per_task,
            "task_shortfall": max(0, min_distinct_tasks - qualified_tasks),
            "additional_task_outcomes_needed": additional_task_needed,
            "task_counts": task_count_map,
        },
        "profile_task_cross_coverage": {
            **cross_coverage,
            "claim_risk": (
                "Profile and task evidence are one-to-one confounded; broad unseen-task claims should collect "
                "additional outcomes that place multiple task_roots inside at least one profile bucket or reuse a task_root across profiles."
                if global_generalization_claim and cross_coverage["one_to_one_profile_task_confounding_risk"]
                else ""
            ),
        },
        "unseen_task_readiness": {
            "required": require_unseen_task_readiness,
            "passed": unseen_ready,
            "min_profile_buckets": unseen_min_profile_buckets,
            "min_outcomes_per_profile": unseen_min_outcomes_per_profile,
            "qualified_profile_buckets": len(unseen_qualified_profiles),
            "qualified_profile_bucket_shortfall": max(0, unseen_min_profile_buckets - len(unseen_qualified_profiles)),
            "additional_profile_outcomes_needed": additional_unseen_profile_needed,
            "claim_boundary": (
                "Cross-profile or unseen-task claims require multiple qualified task-profile buckets; "
                "single-profile evidence can only support a narrower historical-scope claim."
            ),
        },
        "posterior": {
            "alpha": alpha,
            "beta": beta,
            "predictive_positive_probability": round(posterior_predictive, 6),
            "probability_positive_rate_ge_target": round(posterior_rate_tail, 6),
        },
        "gap_to_target": {
            "min_outcomes_shortfall": max(0, min_outcomes - len(included)),
            "profile_bucket_shortfall": max(0, min_profile_buckets - len(qualified_profiles)),
            "additional_all_positive_outcomes_needed": additional_positive_needed,
            "additional_profile_outcomes_needed": additional_profile_needed,
            "additional_task_outcomes_needed": additional_task_needed,
            "additional_unseen_profile_outcomes_needed": additional_unseen_profile_needed if require_unseen_task_readiness else 0,
            "minimum_additional_outcomes_needed": minimum_additional_needed,
            "assumption": (
                "Optimistic lower bound: every additional leakage-safe matched outcome is positive and has a unique outcome identity. "
                "Profile coverage gaps require enough outcomes in new or underfilled task-profile buckets."
            ),
        },
        "claim_boundary": (
            "This estimates historical positive-effect probability from completed matched outcomes. "
            "It is not proof for unseen tasks unless the completed outcome set is representative and leakage-safe."
        ),
        "outcomes": audited_outcomes,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--memory-bank", type=Path, action="append", default=[], help="route_outcome_memory_bank.json path. Repeatable.")
    parser.add_argument("--memory", type=Path, action="append", default=[], help="route_outcome_memory.json path. Repeatable.")
    parser.add_argument("--comparison-json", type=Path, action="append", default=[], help="matched_arm_comparison.json path. Repeatable.")
    parser.add_argument("--comparison-task-root", type=Path, action="append", default=[], help="Optional task_root paired by position with --comparison-json. Repeatable.")
    parser.add_argument("--metric", help="Metric to read from direct comparison JSON inputs.")
    parser.add_argument("--output", type=Path, help="Optional JSON output path.")
    parser.add_argument("--target-probability", type=float, default=0.9)
    parser.add_argument("--posterior-confidence-threshold", type=float, default=0.9)
    parser.add_argument("--min-outcomes", type=int, default=20)
    parser.add_argument("--min-profile-buckets", type=int, default=0, help="Require this many distinct task profile buckets among included outcomes.")
    parser.add_argument("--min-outcomes-per-profile", type=int, default=0, help="Minimum included outcomes required for a profile bucket to count toward --min-profile-buckets.")
    parser.add_argument("--min-distinct-tasks", type=int, default=0, help="Require this many distinct task_root values among included outcomes.")
    parser.add_argument("--min-outcomes-per-task", type=int, default=0, help="Minimum included outcomes required for a task_root to count toward --min-distinct-tasks.")
    parser.add_argument("--global-generalization-claim", action="store_true", help="Shortcut for stricter cross-profile and cross-task evidence gates before claiming broad unseen-task generalization.")
    parser.add_argument("--require-unseen-task-readiness", action="store_true", help="Require profile diversity/depth before supporting unseen-task or cross-profile claims.")
    parser.add_argument("--unseen-min-profile-buckets", type=int, default=3, help="Qualified profile buckets required when --require-unseen-task-readiness is set.")
    parser.add_argument("--unseen-min-outcomes-per-profile", type=int, default=3, help="Outcomes per profile bucket required when --require-unseen-task-readiness is set.")
    parser.add_argument("--min-matched-seeds", type=int, default=2)
    parser.add_argument("--positive-threshold", type=float, default=0.0)
    parser.add_argument("--negative-threshold", type=float, default=0.0)
    parser.add_argument("--prior-alpha", type=int, default=1)
    parser.add_argument("--prior-beta", type=int, default=1)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    require_unseen_task_readiness = args.require_unseen_task_readiness or args.global_generalization_claim
    min_distinct_tasks = args.min_distinct_tasks
    min_outcomes_per_task = args.min_outcomes_per_task
    if args.global_generalization_claim:
        min_distinct_tasks = min_distinct_tasks or args.unseen_min_profile_buckets
        min_outcomes_per_task = min_outcomes_per_task or args.unseen_min_outcomes_per_profile
    outcomes: list[dict[str, Any]] = []
    for path in args.memory_bank:
        outcomes.extend(outcomes_from_memory_bank(path.expanduser().resolve(), min_matched_seeds=args.min_matched_seeds))
    for path in args.memory:
        memory_path = path.expanduser().resolve()
        outcomes.extend(outcomes_from_direct_memory_path(memory_path))
    if args.comparison_task_root and len(args.comparison_task_root) != len(args.comparison_json):
        raise SystemExit("--comparison-task-root must be omitted or supplied once per --comparison-json")
    for index, path in enumerate(args.comparison_json):
        task_root = args.comparison_task_root[index].expanduser().resolve() if args.comparison_task_root else None
        outcomes.extend(
            outcomes_from_comparison_path(
                path.expanduser().resolve(),
                metric=args.metric,
                task_root=task_root,
                min_matched_seeds=args.min_matched_seeds,
                positive_threshold=args.positive_threshold,
                negative_threshold=args.negative_threshold,
            )
        )
    payload = evaluate(
        outcomes,
        target_probability=args.target_probability,
        posterior_confidence_threshold=args.posterior_confidence_threshold,
        min_outcomes=args.min_outcomes,
        min_profile_buckets=args.min_profile_buckets,
        min_outcomes_per_profile=args.min_outcomes_per_profile,
        min_distinct_tasks=min_distinct_tasks,
        min_outcomes_per_task=min_outcomes_per_task,
        global_generalization_claim=args.global_generalization_claim,
        require_unseen_task_readiness=require_unseen_task_readiness,
        unseen_min_profile_buckets=args.unseen_min_profile_buckets,
        unseen_min_outcomes_per_profile=args.unseen_min_outcomes_per_profile,
        prior_alpha=args.prior_alpha,
        prior_beta=args.prior_beta,
    )
    if args.output:
        write_json(args.output.expanduser().resolve(), payload)
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
