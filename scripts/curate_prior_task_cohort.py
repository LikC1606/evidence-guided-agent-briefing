#!/usr/bin/env python3
"""Build and evaluate an outcome-blind confirmatory task cohort."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

try:
    from scripts.prior_protocol import read_json, sha256_file, sha256_payload, write_json
except ModuleNotFoundError:
    from prior_protocol import read_json, sha256_file, sha256_payload, write_json


SPEC_VERSION = "egab.prior_task_cohort_spec.v1"
REPORT_VERSION = "egab.prior_task_cohort.v1"
CATALOG_VERSION = "egab.task_catalog.v1"
CRITERIA = [
    "sequential_decisions",
    "budget_limited",
    "feedback_available",
    "same_action_space_across_arms",
    "task_native_endpoint_available",
    "evaluator_and_parser_freezable",
    "prior_sources_feasible",
    "no_hidden_answer_dependency",
]
CATALOG_FIELDS = [
    "candidate_id",
    "benchmark",
    "task",
    "task_slug",
    "task_family",
    "task_root",
    "source_type",
    "profile_status",
    "execution_ready",
    "execution_mode",
    "domain_pack",
    "metric",
    "metric_direction",
]
PROHIBITED_OUTCOME_FIELDS = [
    "arm",
    "arm_id",
    "arm_outcomes",
    "baseline_score",
    "baseline_value",
    "best_score",
    "delta",
    "effect",
    "effect_size",
    "endpoint_score",
    "endpoint_value",
    "final_score",
    "metric_value",
    "observed_effect",
    "outcome",
    "outcomes",
    "p_value",
    "result",
    "results",
    "score",
    "scores",
    "treatment_score",
    "treatment_value",
    "win_rate",
]
READY_REVIEWER_TYPES = {
    "independent_human",
    "domain_expert_human",
    "automated_preflight",
}
REVIEWER_TYPES = READY_REVIEWER_TYPES | {"unassigned"}
REVIEW_STATUSES = {"pending", "approved", "rejected"}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Initialize or evaluate an outcome-blind confirmatory task cohort."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="Create a review specification from a complete task catalog.")
    init_parser.add_argument("--catalog", type=Path, required=True)
    init_parser.add_argument("--cohort-id", required=True)
    init_parser.add_argument("--selection-seed", required=True)
    init_parser.add_argument("--target-tasks", type=int, default=6)
    init_parser.add_argument("--min-families", type=int, default=3)
    init_parser.add_argument("--min-execution-modes", type=int, default=2)
    init_parser.add_argument("--min-domain-packs", type=int, default=2)
    init_parser.add_argument("--max-tasks-per-family", type=int, default=2)
    init_parser.add_argument("--output", type=Path, required=True)
    init_parser.add_argument("--overwrite", action="store_true")

    evaluate_parser = subparsers.add_parser("evaluate", help="Evaluate a completed cohort specification.")
    evaluate_parser.add_argument("spec", type=Path)
    evaluate_parser.add_argument("--output", type=Path, required=True)
    evaluate_parser.add_argument("--overwrite", action="store_true")
    evaluate_parser.add_argument(
        "--report-only",
        action="store_true",
        help="Return zero after writing a structurally valid blocked report.",
    )
    return parser.parse_args(argv)


def fail(message: str) -> int:
    print(json.dumps({"status": "failed", "errors": [message]}, sort_keys=True))
    return 1


def nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def require_keys(value: Any, required: set[str], label: str, errors: list[str]) -> bool:
    if not isinstance(value, dict):
        errors.append(f"{label} must be an object")
        return False
    missing = sorted(required - set(value))
    unexpected = sorted(set(value) - required)
    if missing:
        errors.append(f"{label} is missing fields: {', '.join(missing)}")
    if unexpected:
        errors.append(f"{label} has unexpected fields: {', '.join(unexpected)}")
    return not missing and not unexpected


def path_for_display(path: Path, base: Path) -> str:
    try:
        return Path(os.path.relpath(path.resolve(), base.resolve())).as_posix()
    except ValueError:
        return str(path.resolve())


def normalized_text(value: Any) -> str:
    return str(value or "").strip()


def task_id_for(row: dict[str, Any]) -> str:
    return normalized_text(row.get("task_slug")) or normalized_text(row.get("candidate_id"))


def identity_hash_for(row: dict[str, Any]) -> str:
    return sha256_payload(
        {
            "benchmark": normalized_text(row.get("benchmark")).casefold(),
            "task_id": task_id_for(row).casefold(),
        }
    )


def catalog_key_for(row: dict[str, Any]) -> str:
    return sha256_payload(
        {
            "candidate_id": normalized_text(row.get("candidate_id")),
            "task_root": normalized_text(row.get("task_root")),
            "source_path": normalized_text(row.get("source_path")),
        }
    )


def catalog_projection(row: dict[str, Any]) -> dict[str, Any]:
    projection = {field: row.get(field) for field in CATALOG_FIELDS}
    projection["candidate_id"] = normalized_text(projection["candidate_id"])
    projection["task_id"] = task_id_for(row)
    projection["identity_hash"] = identity_hash_for(row)
    projection["catalog_key"] = catalog_key_for(row)
    for field in [
        "benchmark",
        "task",
        "task_slug",
        "task_family",
        "task_root",
        "source_type",
        "profile_status",
        "execution_mode",
        "domain_pack",
        "metric",
        "metric_direction",
    ]:
        projection[field] = normalized_text(projection[field])
    projection["execution_ready"] = projection["execution_ready"] is True
    return projection


def catalog_rows(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict) or payload.get("contract_version") != CATALOG_VERSION:
        raise ValueError(f"catalog must use {CATALOG_VERSION}")
    rows = payload.get("tasks")
    if not isinstance(rows, list) or not rows or any(not isinstance(row, dict) for row in rows):
        raise ValueError("catalog.tasks must be a non-empty array of objects")
    return rows


def validate_policy(policy: Any, errors: list[str]) -> None:
    fields = {
        "target_task_count",
        "minimum_task_families",
        "minimum_execution_modes",
        "minimum_domain_packs",
        "maximum_tasks_per_family",
        "selection_seed",
        "selection_algorithm",
    }
    if not require_keys(policy, fields, "spec.policy", errors):
        return
    integer_fields = [
        "target_task_count",
        "minimum_task_families",
        "minimum_execution_modes",
        "minimum_domain_packs",
        "maximum_tasks_per_family",
    ]
    for field in integer_fields:
        value = policy.get(field)
        if not isinstance(value, int) or isinstance(value, bool) or value < 1:
            errors.append(f"spec.policy.{field} must be a positive integer")
    target = policy.get("target_task_count")
    if isinstance(target, int) and not isinstance(target, bool):
        for field in ["minimum_task_families", "minimum_execution_modes", "minimum_domain_packs"]:
            value = policy.get(field)
            if isinstance(value, int) and value > target:
                errors.append(f"spec.policy.{field} cannot exceed target_task_count")
    if not nonempty(policy.get("selection_seed")) or len(policy["selection_seed"]) < 8:
        errors.append("spec.policy.selection_seed must contain at least eight characters")
    if policy.get("selection_algorithm") != "family_round_robin_sha256_v1":
        errors.append("spec.policy.selection_algorithm must be family_round_robin_sha256_v1")


def validate_spec(spec: Any) -> list[str]:
    errors: list[str] = []
    fields = {
        "contract_version",
        "cohort_id",
        "candidate_universe",
        "policy",
        "outcome_blindness",
        "reviewer",
        "candidates",
    }
    if not require_keys(spec, fields, "spec", errors):
        return errors
    if spec.get("contract_version") != SPEC_VERSION:
        errors.append(f"spec.contract_version must be {SPEC_VERSION}")
    if not nonempty(spec.get("cohort_id")):
        errors.append("spec.cohort_id must be non-empty")

    universe_fields = {
        "catalog_path",
        "catalog_sha256",
        "row_count",
        "frozen_before_screening",
        "selection_fields",
        "prohibited_outcome_fields",
    }
    universe = spec.get("candidate_universe")
    if require_keys(universe, universe_fields, "spec.candidate_universe", errors):
        if not nonempty(universe.get("catalog_path")):
            errors.append("spec.candidate_universe.catalog_path must be non-empty")
        if not nonempty(universe.get("catalog_sha256")):
            errors.append("spec.candidate_universe.catalog_sha256 must be non-empty")
        if not isinstance(universe.get("row_count"), int) or isinstance(universe.get("row_count"), bool):
            errors.append("spec.candidate_universe.row_count must be an integer")
        if universe.get("frozen_before_screening") is not True:
            errors.append("spec.candidate_universe.frozen_before_screening must be true")
        if universe.get("selection_fields") != CATALOG_FIELDS:
            errors.append("spec.candidate_universe.selection_fields do not match the frozen contract")
        if universe.get("prohibited_outcome_fields") != PROHIBITED_OUTCOME_FIELDS:
            errors.append("spec.candidate_universe.prohibited_outcome_fields do not match the frozen contract")

    validate_policy(spec.get("policy"), errors)

    blindness_fields = {
        "attestation_status",
        "task_outcomes_used_for_selection",
        "pilot_effects_used_for_selection",
        "development_effects_used_for_selection",
        "candidate_universe_changed_after_screening",
        "notes",
    }
    blindness = spec.get("outcome_blindness")
    if require_keys(blindness, blindness_fields, "spec.outcome_blindness", errors):
        if blindness.get("attestation_status") not in {"pending", "approved"}:
            errors.append("spec.outcome_blindness.attestation_status is invalid")
        for field in [
            "task_outcomes_used_for_selection",
            "pilot_effects_used_for_selection",
            "development_effects_used_for_selection",
            "candidate_universe_changed_after_screening",
        ]:
            if blindness.get(field) not in {True, False, None}:
                errors.append(f"spec.outcome_blindness.{field} must be boolean or null")
        if not isinstance(blindness.get("notes"), str):
            errors.append("spec.outcome_blindness.notes must be a string")

    reviewer_fields = {"reviewer_id", "reviewer_type", "review_protocol"}
    reviewer = spec.get("reviewer")
    if require_keys(reviewer, reviewer_fields, "spec.reviewer", errors):
        if not nonempty(reviewer.get("reviewer_id")):
            errors.append("spec.reviewer.reviewer_id must be non-empty")
        if reviewer.get("reviewer_type") not in REVIEWER_TYPES:
            errors.append("spec.reviewer.reviewer_type is invalid")
        if not nonempty(reviewer.get("review_protocol")):
            errors.append("spec.reviewer.review_protocol must be non-empty")

    candidates = spec.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        errors.append("spec.candidates must be a non-empty array")
        return errors
    candidate_fields = set(CATALOG_FIELDS) | {
        "task_id",
        "identity_hash",
        "catalog_key",
        "review",
    }
    review_fields = {"status", "criteria", "rationale", "exclusion_reasons"}
    seen_keys: set[str] = set()
    for index, candidate in enumerate(candidates):
        label = f"spec.candidates[{index}]"
        if not require_keys(candidate, candidate_fields, label, errors):
            continue
        for field in [
            "candidate_id",
            "task_id",
            "identity_hash",
            "catalog_key",
            "benchmark",
            "task",
            "task_root",
            "source_type",
            "profile_status",
        ]:
            if not nonempty(candidate.get(field)):
                errors.append(f"{label}.{field} must be non-empty")
        key = candidate.get("catalog_key")
        if isinstance(key, str):
            if key in seen_keys:
                errors.append(f"{label}.catalog_key is duplicated")
            seen_keys.add(key)
        if not isinstance(candidate.get("execution_ready"), bool):
            errors.append(f"{label}.execution_ready must be boolean")
        review = candidate.get("review")
        if not require_keys(review, review_fields, f"{label}.review", errors):
            continue
        if review.get("status") not in REVIEW_STATUSES:
            errors.append(f"{label}.review.status is invalid")
        criteria = review.get("criteria")
        if not require_keys(criteria, set(CRITERIA), f"{label}.review.criteria", errors):
            continue
        for criterion in CRITERIA:
            if criteria.get(criterion) not in {True, False, None}:
                errors.append(f"{label}.review.criteria.{criterion} must be boolean or null")
        if not isinstance(review.get("rationale"), str):
            errors.append(f"{label}.review.rationale must be a string")
        reasons = review.get("exclusion_reasons")
        if not isinstance(reasons, list) or any(not nonempty(reason) for reason in reasons):
            errors.append(f"{label}.review.exclusion_reasons must be an array of non-empty strings")
    return errors


def prohibited_catalog_keys(value: Any, prefix: str = "") -> list[str]:
    findings: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            if str(key).casefold() in PROHIBITED_OUTCOME_FIELDS:
                findings.append(path)
            findings.extend(prohibited_catalog_keys(item, path))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            findings.extend(prohibited_catalog_keys(item, f"{prefix}[{index}]"))
    return findings


def mechanical_reasons(candidate: dict[str, Any]) -> list[str]:
    reasons: list[str] = []
    if candidate["profile_status"] != "profile_ready":
        reasons.append(f"profile_status={candidate['profile_status']}")
    if candidate["source_type"] != "task_root":
        reasons.append(f"source_type={candidate['source_type']}")
    if candidate["execution_ready"] is not True:
        reasons.append("execution_ready=false")
    task_root = Path(candidate["task_root"]).expanduser()
    if not task_root.is_dir():
        reasons.append("task_root_not_directory")
    for field in ["task_family", "execution_mode", "domain_pack", "metric", "metric_direction"]:
        if not nonempty(candidate.get(field)):
            reasons.append(f"missing_{field}")
    if candidate.get("metric_direction") not in {"higher", "lower", "min", "max"}:
        reasons.append("invalid_metric_direction")
    return reasons


def review_reasons(candidate: dict[str, Any]) -> list[str]:
    review = candidate["review"]
    status = review["status"]
    criteria = review["criteria"]
    if status == "pending":
        return ["review_pending"]
    false_criteria = [name for name in CRITERIA if criteria[name] is False]
    pending_criteria = [name for name in CRITERIA if criteria[name] is None]
    reasons: list[str] = []
    if status == "approved":
        reasons.extend(f"criterion_not_met:{name}" for name in false_criteria)
        reasons.extend(f"criterion_unreviewed:{name}" for name in pending_criteria)
        if not nonempty(review["rationale"]):
            reasons.append("approved_review_requires_rationale")
    elif status == "rejected":
        if not false_criteria:
            reasons.append("rejected_review_requires_a_false_criterion")
        if not review["exclusion_reasons"]:
            reasons.append("rejected_review_requires_exclusion_reason")
        if pending_criteria:
            reasons.extend(f"criterion_unreviewed:{name}" for name in pending_criteria)
    return reasons


def rank(seed: str, *parts: str) -> str:
    payload = "\0".join([seed, *parts]).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def select_candidates(
    candidates: list[dict[str, Any]], policy: dict[str, Any]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    by_identity: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for candidate in candidates:
        by_identity[candidate["identity_hash"]].append(candidate)
    representatives: list[dict[str, Any]] = []
    duplicates: list[dict[str, Any]] = []
    seed = policy["selection_seed"]
    for rows in by_identity.values():
        ordered = sorted(rows, key=lambda row: rank(seed, row["identity_hash"], row["catalog_key"]))
        representatives.append(ordered[0])
        duplicates.extend(ordered[1:])

    by_family: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for candidate in representatives:
        by_family[candidate["task_family"]].append(candidate)
    for family, rows in by_family.items():
        rows.sort(key=lambda row: rank(seed, family, row["identity_hash"], row["catalog_key"]))
    family_order = sorted(by_family, key=lambda family: rank(seed, family))

    selected: list[dict[str, Any]] = []
    family_counts: dict[str, int] = defaultdict(int)
    target = policy["target_task_count"]
    maximum = policy["maximum_tasks_per_family"]
    while len(selected) < target:
        progress = False
        for family in family_order:
            if len(selected) >= target:
                break
            if family_counts[family] >= maximum or not by_family[family]:
                continue
            selected.append(by_family[family].pop(0))
            family_counts[family] += 1
            progress = True
        if not progress:
            break
    return selected, duplicates


def add_check(
    checks: list[dict[str, str]], blockers: list[str], name: str, passed: bool, detail: str
) -> None:
    checks.append({"name": name, "status": "pass" if passed else "fail", "detail": detail})
    if not passed:
        blockers.append(f"{name}: {detail}")


def initialize(args: argparse.Namespace) -> int:
    catalog_path = args.catalog.expanduser().resolve()
    output = args.output.expanduser().resolve()
    if output.exists() and not args.overwrite:
        return fail(f"output exists; pass --overwrite: {output}")
    if not catalog_path.is_file():
        return fail(f"catalog does not exist: {catalog_path}")
    if not nonempty(args.cohort_id):
        return fail("--cohort-id must be non-empty")
    policy = {
        "target_task_count": args.target_tasks,
        "minimum_task_families": args.min_families,
        "minimum_execution_modes": args.min_execution_modes,
        "minimum_domain_packs": args.min_domain_packs,
        "maximum_tasks_per_family": args.max_tasks_per_family,
        "selection_seed": args.selection_seed,
        "selection_algorithm": "family_round_robin_sha256_v1",
    }
    policy_errors: list[str] = []
    validate_policy(policy, policy_errors)
    if policy_errors:
        return fail("; ".join(policy_errors))
    try:
        catalog = read_json(catalog_path)
        rows = catalog_rows(catalog)
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        return fail(str(exc))
    findings = prohibited_catalog_keys(catalog)
    if findings:
        return fail("catalog contains prohibited outcome fields: " + ", ".join(findings))

    candidates: list[dict[str, Any]] = []
    for row in rows:
        candidate = catalog_projection(row)
        candidate["review"] = {
            "status": "pending",
            "criteria": {criterion: None for criterion in CRITERIA},
            "rationale": "",
            "exclusion_reasons": [],
        }
        candidates.append(candidate)
    spec = {
        "contract_version": SPEC_VERSION,
        "cohort_id": args.cohort_id.strip(),
        "candidate_universe": {
            "catalog_path": path_for_display(catalog_path, output.parent),
            "catalog_sha256": sha256_file(catalog_path),
            "row_count": len(rows),
            "frozen_before_screening": True,
            "selection_fields": CATALOG_FIELDS,
            "prohibited_outcome_fields": PROHIBITED_OUTCOME_FIELDS,
        },
        "policy": policy,
        "outcome_blindness": {
            "attestation_status": "pending",
            "task_outcomes_used_for_selection": None,
            "pilot_effects_used_for_selection": None,
            "development_effects_used_for_selection": None,
            "candidate_universe_changed_after_screening": None,
            "notes": "",
        },
        "reviewer": {
            "reviewer_id": "unassigned",
            "reviewer_type": "unassigned",
            "review_protocol": "Review task mechanics only; do not inspect outcome or arm-effect data.",
        },
        "candidates": candidates,
    }
    write_json(output, spec)
    print(
        json.dumps(
            {
                "status": "initialized",
                "cohort_id": spec["cohort_id"],
                "candidate_count": len(candidates),
                "catalog_sha256": spec["candidate_universe"]["catalog_sha256"],
                "output": str(output),
            },
            sort_keys=True,
        )
    )
    return 0


def render_markdown(payload: dict[str, Any]) -> str:
    counts = payload["counts"]
    lines = [
        "# Outcome-Blind Confirmatory Task Cohort",
        "",
        f"Cohort: {payload['cohort_id']}",
        f"Status: {payload['status'].upper()}",
        f"Catalog rows: {counts['catalog_candidate_count']}",
        f"Mechanically eligible task identities: {counts['mechanically_eligible_identity_count']}",
        f"Review-eligible task identities: {counts['review_eligible_identity_count']}",
        f"Selected tasks: {counts['selected_task_count']} / {payload['policy']['target_task_count']}",
        "",
    ]
    if payload["blockers"]:
        lines.extend(["## Blockers", ""])
        lines.extend(f"- {item}" for item in payload["blockers"])
        lines.append("")
    if payload["selected"]:
        lines.extend(["## Selected Tasks", ""])
        lines.extend(
            f"- `{row['task_id']}` ({row['task_family']}; {row['execution_mode']})"
            for row in payload["selected"]
        )
        lines.append("")
    lines.extend(
        [
            "Selection uses only the frozen catalog projection and screening rubric.",
            "Do not use pilot, development, or historical arm outcomes to edit this cohort.",
            "",
        ]
    )
    return "\n".join(lines)


def evaluate(args: argparse.Namespace) -> int:
    spec_path = args.spec.expanduser().resolve()
    output = args.output.expanduser().resolve()
    if not spec_path.is_file():
        return fail(f"spec does not exist: {spec_path}")
    existing = [path for path in [output, output.with_suffix(".md")] if path.exists()]
    if existing and not args.overwrite:
        return fail("output exists; pass --overwrite: " + ", ".join(map(str, existing)))
    try:
        spec = read_json(spec_path)
    except (OSError, json.JSONDecodeError) as exc:
        return fail(str(exc))
    errors = validate_spec(spec)
    if errors:
        print(json.dumps({"status": "failed", "errors": errors}, sort_keys=True))
        return 1

    catalog_raw = Path(spec["candidate_universe"]["catalog_path"])
    catalog_path = (
        catalog_raw.resolve()
        if catalog_raw.is_absolute()
        else (spec_path.parent / catalog_raw).resolve()
    )
    if not catalog_path.is_file():
        return fail(f"candidate catalog does not exist: {catalog_path}")
    try:
        catalog = read_json(catalog_path)
        rows = catalog_rows(catalog)
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        return fail(str(exc))

    blockers: list[str] = []
    warnings: list[str] = []
    checks: list[dict[str, str]] = []
    actual_catalog_hash = sha256_file(catalog_path)
    expected_catalog_hash = spec["candidate_universe"]["catalog_sha256"]
    add_check(
        checks,
        blockers,
        "catalog_hash",
        actual_catalog_hash == expected_catalog_hash,
        "catalog hash matches the frozen candidate universe"
        if actual_catalog_hash == expected_catalog_hash
        else f"catalog hash mismatch: expected {expected_catalog_hash}, observed {actual_catalog_hash}",
    )
    prohibited = prohibited_catalog_keys(catalog)
    add_check(
        checks,
        blockers,
        "outcome_field_scan",
        not prohibited,
        "candidate catalog contains no prohibited outcome fields"
        if not prohibited
        else "prohibited fields: " + ", ".join(prohibited),
    )

    expected = {row["catalog_key"]: row for row in (catalog_projection(item) for item in rows)}
    supplied = {row["catalog_key"]: row for row in spec["candidates"]}
    universe_matches = (
        len(expected) == len(rows)
        and len(supplied) == len(spec["candidates"])
        and set(expected) == set(supplied)
    )
    mismatches: list[str] = []
    if universe_matches:
        for key, projection in expected.items():
            actual = {field: supplied[key][field] for field in projection}
            if actual != projection:
                mismatches.append(key)
    universe_matches = universe_matches and not mismatches
    add_check(
        checks,
        blockers,
        "candidate_universe",
        universe_matches,
        "every catalog row is represented exactly once"
        if universe_matches
        else "candidate rows are missing, duplicated, or changed after initialization",
    )
    row_count_matches = spec["candidate_universe"]["row_count"] == len(rows)
    add_check(
        checks,
        blockers,
        "candidate_row_count",
        row_count_matches,
        f"catalog contains {len(rows)} rows; specification records {spec['candidate_universe']['row_count']}",
    )

    blindness = spec["outcome_blindness"]
    blindness_ready = (
        blindness["attestation_status"] == "approved"
        and blindness["task_outcomes_used_for_selection"] is False
        and blindness["pilot_effects_used_for_selection"] is False
        and blindness["development_effects_used_for_selection"] is False
        and blindness["candidate_universe_changed_after_screening"] is False
    )
    add_check(
        checks,
        blockers,
        "outcome_blind_attestation",
        blindness_ready,
        "review attests that only frozen task mechanics informed selection"
        if blindness_ready
        else "outcome-blind attestation is incomplete or records forbidden outcome use",
    )
    reviewer_ready = spec["reviewer"]["reviewer_type"] in READY_REVIEWER_TYPES
    automated_screen = spec["reviewer"]["reviewer_type"] == "automated_preflight"
    add_check(
        checks,
        blockers,
        "screening_review",
        reviewer_ready,
        (
            "screening was completed by a frozen automated preflight; "
            "this is not independent human validation"
        )
        if automated_screen
        else "screening was completed by an eligible human reviewer"
        if reviewer_ready
        else "ready cohorts require a completed human or automated-preflight review",
    )
    if automated_screen:
        warnings.append(
            "Task screening used automated_preflight and must not be described as "
            "independent human or domain-expert validation."
        )

    audit: list[dict[str, Any]] = []
    mechanically_eligible: list[dict[str, Any]] = []
    review_eligible: list[dict[str, Any]] = []
    pending_review_identities: set[str] = set()
    invalid_review_identities: set[str] = set()
    for candidate in spec["candidates"]:
        mechanical = mechanical_reasons(candidate)
        review = review_reasons(candidate)
        if not mechanical:
            mechanically_eligible.append(candidate)
            if candidate["review"]["status"] == "pending":
                pending_review_identities.add(candidate["identity_hash"])
            elif review:
                invalid_review_identities.add(candidate["identity_hash"])
            elif candidate["review"]["status"] == "approved":
                review_eligible.append(candidate)
        eligibility = "eligible"
        reasons = mechanical + review
        if mechanical:
            eligibility = "mechanically_ineligible"
        elif candidate["review"]["status"] == "pending":
            eligibility = "review_pending"
        elif review:
            eligibility = "invalid_review"
        elif candidate["review"]["status"] == "rejected":
            eligibility = "review_excluded"
            reasons.extend(candidate["review"]["exclusion_reasons"])
        audit.append(
            {
                "catalog_key": candidate["catalog_key"],
                "candidate_id": candidate["candidate_id"],
                "task_id": candidate["task_id"],
                "identity_hash": candidate["identity_hash"],
                "task_family": candidate["task_family"],
                "task_root": candidate["task_root"],
                "profile_status": candidate["profile_status"],
                "review_status": candidate["review"]["status"],
                "eligibility": eligibility,
                "reasons": sorted(set(reasons)),
            }
        )

    mechanical_identity_count = len({row["identity_hash"] for row in mechanically_eligible})
    review_identity_count = len({row["identity_hash"] for row in review_eligible})
    add_check(
        checks,
        blockers,
        "complete_mechanical_reviews",
        not pending_review_identities and not invalid_review_identities,
        "all mechanically eligible task identities have complete reviews"
        if not pending_review_identities and not invalid_review_identities
        else (
            f"pending identities={len(pending_review_identities)}, "
            f"invalid review identities={len(invalid_review_identities)}"
        ),
    )

    policy = spec["policy"]
    selected, duplicates = select_candidates(review_eligible, policy)
    duplicate_keys = {row["catalog_key"] for row in duplicates}
    for row in audit:
        if row["catalog_key"] in duplicate_keys and row["eligibility"] == "eligible":
            row["eligibility"] = "duplicate_identity"
            row["reasons"].append("duplicate_task_identity")
    selected_keys = {row["catalog_key"] for row in selected}
    for row in audit:
        if row["catalog_key"] in selected_keys:
            row["eligibility"] = "selected"

    selected_families = {row["task_family"] for row in selected}
    selected_modes = {row["execution_mode"] for row in selected}
    selected_packs = {row["domain_pack"] for row in selected}
    target = policy["target_task_count"]
    add_check(
        checks,
        blockers,
        "target_task_count",
        len(selected) == target,
        f"selected {len(selected)} unique tasks; require {target}",
    )
    coverage_checks = [
        ("task_family_coverage", len(selected_families), policy["minimum_task_families"]),
        ("execution_mode_coverage", len(selected_modes), policy["minimum_execution_modes"]),
        ("domain_pack_coverage", len(selected_packs), policy["minimum_domain_packs"]),
    ]
    for name, observed, required in coverage_checks:
        add_check(checks, blockers, name, observed >= required, f"observed {observed}; require at least {required}")
    family_counts: dict[str, int] = defaultdict(int)
    for row in selected:
        family_counts[row["task_family"]] += 1
    family_cap_ready = all(count <= policy["maximum_tasks_per_family"] for count in family_counts.values())
    add_check(
        checks,
        blockers,
        "task_family_cap",
        family_cap_ready,
        f"maximum selected tasks per family is {max(family_counts.values(), default=0)}; "
        f"cap is {policy['maximum_tasks_per_family']}",
    )

    selected_output = [
        {
            "candidate_id": row["candidate_id"],
            "catalog_key": row["catalog_key"],
            "task_id": row["task_id"],
            "identity_hash": row["identity_hash"],
            "benchmark": row["benchmark"],
            "task": row["task"],
            "task_family": row["task_family"],
            "task_root": row["task_root"],
            "execution_mode": row["execution_mode"],
            "domain_pack": row["domain_pack"],
            "metric": row["metric"],
            "metric_direction": row["metric_direction"],
        }
        for row in selected
    ]
    status = "ready" if not blockers else "blocked"
    source_spec = path_for_display(spec_path, output.parent)
    payload: dict[str, Any] = {
        "contract_version": REPORT_VERSION,
        "status": status,
        "launch_eligible": status == "ready",
        "cohort_id": spec["cohort_id"],
        "source_spec": source_spec,
        "source_spec_hash": sha256_file(spec_path),
        "source_catalog": path_for_display(catalog_path, output.parent),
        "source_catalog_hash": actual_catalog_hash,
        "policy": policy,
        "outcome_blindness": blindness,
        "reviewer": spec["reviewer"],
        "counts": {
            "catalog_candidate_count": len(rows),
            "mechanically_eligible_candidate_count": len(mechanically_eligible),
            "mechanically_eligible_identity_count": mechanical_identity_count,
            "review_eligible_candidate_count": len(review_eligible),
            "review_eligible_identity_count": review_identity_count,
            "pending_review_identity_count": len(pending_review_identities),
            "selected_task_count": len(selected),
            "selected_task_family_count": len(selected_families),
            "selected_execution_mode_count": len(selected_modes),
            "selected_domain_pack_count": len(selected_packs),
            "minimum_additional_mechanical_tasks_needed": max(0, target - mechanical_identity_count),
            "minimum_additional_review_eligible_tasks_needed": max(0, target - review_identity_count),
        },
        "selected": selected_output,
        "candidate_audit": audit,
        "checks": checks,
        "blockers": blockers,
        "warnings": sorted(set(warnings)),
    }
    payload["cohort_hash"] = sha256_payload(payload)
    write_json(output, payload)
    output.with_suffix(".md").write_text(render_markdown(payload), encoding="utf-8")
    print(
        json.dumps(
            {
                "status": status,
                "launch_eligible": payload["launch_eligible"],
                "cohort_id": payload["cohort_id"],
                "selected_task_count": len(selected),
                "mechanically_eligible_identity_count": mechanical_identity_count,
                "blocker_count": len(blockers),
                "cohort_hash": payload["cohort_hash"],
                "output": str(output),
            },
            sort_keys=True,
        )
    )
    if status == "blocked" and not args.report_only:
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.command == "init":
        return initialize(args)
    if args.command == "evaluate":
        return evaluate(args)
    return fail(f"unknown command: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
