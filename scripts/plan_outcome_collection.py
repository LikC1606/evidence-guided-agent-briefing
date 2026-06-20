#!/usr/bin/env python3
"""Plan profile-balanced outcome collection from an effect-probability gap report."""

from __future__ import annotations

import argparse
import csv
import json
import re
from pathlib import Path
from typing import Any


CONTRACT_VERSION = "egab.outcome_collection_plan.v1"
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ARMS = ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"]
RUN_SLOT_FIELDS = [
    "run_slot_id",
    "profile_bucket",
    "profile_slug",
    "outcome_slot",
    "seed_slot",
    "arm",
    "assigned_device",
    "launch_batch",
    "status",
]
TASK_BINDING_FIELDS = [
    "profile_bucket",
    "profile_slug",
    "outcome_slot",
    "required_matched_seeds",
    "required_arms",
    "benchmark",
    "task",
    "task_root",
    "binding_status",
    "notes",
]


def read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return payload


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(ROOT))
    except ValueError:
        return str(resolved)


def parse_int(value: object) -> int:
    if value in (None, ""):
        return 0
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def profile_counts(payload: dict[str, Any]) -> dict[str, int]:
    coverage = payload.get("coverage")
    if not isinstance(coverage, dict):
        return {}
    counts = coverage.get("profile_bucket_counts")
    if not isinstance(counts, dict):
        return {}
    output: dict[str, int] = {}
    for bucket, count in counts.items():
        name = str(bucket).strip()
        if name:
            output[name] = max(0, parse_int(count))
    return dict(sorted(output.items()))


def new_bucket_name(existing: set[str], index: int) -> str:
    while True:
        candidate = f"new_profile_bucket_{index:03d}"
        if candidate not in existing:
            return candidate
        index += 1


def parse_profile_bucket(value: str) -> dict[str, str]:
    profile: dict[str, str] = {}
    for item in str(value or "").split("|"):
        if "=" not in item:
            continue
        key, raw = item.split("=", 1)
        key = key.strip()
        raw = str(raw or "").strip()
        if key and raw:
            profile[key] = raw
    return profile


def is_structured_profile_bucket(value: str) -> bool:
    profile = parse_profile_bucket(value)
    required = {"execution_mode", "domain_pack", "metric_direction"}
    return required.issubset(profile) and not any(str(profile[key]).startswith("unknown_") for key in required)


def required_new_profile_bucket_count(
    *,
    counts: dict[str, int],
    min_profile_buckets: int,
    min_outcomes_per_profile: int,
) -> int:
    if min_profile_buckets <= 0:
        return 0
    threshold = max(0, min_outcomes_per_profile)
    if threshold <= 0:
        return max(0, min_profile_buckets - len(counts))
    qualified = sum(1 for count in counts.values() if count >= threshold)
    underfilled = sum(1 for count in counts.values() if 0 <= count < threshold)
    return max(0, min_profile_buckets - qualified - underfilled)


def slugify(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "profile"


def preferred_new_bucket(
    existing: set[str],
    preferred_buckets: list[str],
    preferred_index: int,
    generated_index: int,
) -> tuple[str, int, int]:
    while preferred_index < len(preferred_buckets):
        candidate = preferred_buckets[preferred_index]
        preferred_index += 1
        if candidate and candidate not in existing:
            return candidate, preferred_index, generated_index
    return new_bucket_name(existing, generated_index), preferred_index, generated_index + 1


def allocate_profile_targets(
    *,
    counts: dict[str, int],
    min_profile_buckets: int,
    min_outcomes_per_profile: int,
    minimum_additional_outcomes: int,
    preferred_profile_buckets: list[str] | None = None,
) -> list[dict[str, Any]]:
    threshold = max(0, min_outcomes_per_profile)
    qualifying_target = max(1, threshold)
    additions = {bucket: 0 for bucket in counts}
    reasons = {bucket: "existing_profile_bucket" for bucket in counts}
    selected: list[str] = []
    existing_names = set(counts)
    preferred_buckets = [bucket for bucket in (preferred_profile_buckets or []) if bucket and bucket not in existing_names]
    preferred_index = 0

    if min_profile_buckets > 0:
        qualified_count = sum(1 for count in counts.values() if threshold <= 0 or count >= threshold)
        needed_buckets = max(0, min_profile_buckets - qualified_count)
        top_up_costs = sorted(
            (qualifying_target - count, bucket)
            for bucket, count in counts.items()
            if count < qualifying_target
        )
        new_index = 1
        for _ in range(needed_buckets):
            if top_up_costs and top_up_costs[0][0] <= qualifying_target:
                cost, bucket = top_up_costs.pop(0)
                additions[bucket] += cost
                reasons[bucket] = "top_up_underfilled_profile_bucket"
                selected.append(bucket)
                continue
            bucket, preferred_index, new_index = preferred_new_bucket(
                existing_names,
                preferred_buckets,
                preferred_index,
                new_index,
            )
            existing_names.add(bucket)
            counts[bucket] = 0
            additions[bucket] = qualifying_target
            reasons[bucket] = "new_profile_bucket_for_coverage"
            selected.append(bucket)

    base_additions = sum(additions.values())
    remaining = max(0, minimum_additional_outcomes - base_additions)
    distribution_buckets = selected or [
        bucket for bucket, count in sorted(counts.items()) if threshold <= 0 or count + additions[bucket] >= threshold
    ]
    if not distribution_buckets and remaining > 0:
        bucket, preferred_index, _ = preferred_new_bucket(existing_names, preferred_buckets, preferred_index, 1)
        counts[bucket] = 0
        additions[bucket] = 0
        reasons[bucket] = "new_profile_bucket_for_probability_gap"
        distribution_buckets = [bucket]
    for index in range(remaining):
        bucket = distribution_buckets[index % len(distribution_buckets)]
        additions[bucket] += 1

    rows: list[dict[str, Any]] = []
    for bucket in sorted(additions):
        additional = additions[bucket]
        if additional <= 0 and counts.get(bucket, 0) <= 0:
            continue
        rows.append(
            {
                "profile_bucket": bucket,
                "current_outcomes": counts.get(bucket, 0),
                "additional_outcomes": additional,
                "target_outcomes": counts.get(bucket, 0) + additional,
                "role": reasons.get(bucket, "existing_profile_bucket"),
            }
        )
    return rows


def add_run_requirements(
    rows: list[dict[str, Any]],
    *,
    arms: list[str],
    matched_seeds_per_outcome: int,
) -> list[dict[str, Any]]:
    arm_count = len(arms)
    seeds = max(1, matched_seeds_per_outcome)
    output: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item["matched_seeds_per_outcome"] = seeds
        item["arm_count"] = arm_count
        item["planned_downstream_runs"] = int(item["additional_outcomes"]) * seeds * arm_count
        output.append(item)
    return output


def build_run_slots(targets: list[dict[str, Any]], arms: list[str], matched_seeds_per_outcome: int) -> list[dict[str, Any]]:
    slots: list[dict[str, Any]] = []
    seeds = max(1, matched_seeds_per_outcome)
    for target in targets:
        bucket = str(target["profile_bucket"])
        profile_slug = slugify(bucket)
        for outcome_index in range(1, int(target["additional_outcomes"]) + 1):
            outcome_slot = f"outcome_{outcome_index:03d}"
            for seed_slot in range(1, seeds + 1):
                for arm in arms:
                    slots.append(
                        {
                            "run_slot_id": f"{profile_slug}__{outcome_slot}__seed{seed_slot:03d}__{slugify(arm)}",
                            "profile_bucket": bucket,
                            "profile_slug": profile_slug,
                            "outcome_slot": outcome_slot,
                            "seed_slot": seed_slot,
                            "arm": arm,
                            "status": "planned_task_unbound",
                        }
                    )
    return slots


def build_task_binding_slots(targets: list[dict[str, Any]], arms: list[str], matched_seeds_per_outcome: int) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seeds = max(1, matched_seeds_per_outcome)
    for target in targets:
        bucket = str(target["profile_bucket"])
        profile_slug = slugify(bucket)
        for outcome_index in range(1, int(target["additional_outcomes"]) + 1):
            rows.append(
                {
                    "profile_bucket": bucket,
                    "profile_slug": profile_slug,
                    "outcome_slot": f"outcome_{outcome_index:03d}",
                    "required_matched_seeds": seeds,
                    "required_arms": ",".join(arms),
                    "benchmark": "",
                    "task": "",
                    "task_root": "",
                    "binding_status": "unbound",
                    "notes": "",
                }
            )
    return rows


def annotate_task_diversity_slots(rows: list[dict[str, Any]], additional_task_outcomes_needed: int, min_outcomes_per_task: int) -> list[dict[str, Any]]:
    needed = max(0, additional_task_outcomes_needed)
    if needed <= 0:
        return rows
    output: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        item = dict(row)
        if index < needed:
            note = str(item.get("notes") or "").strip()
            diversity_note = (
                "task_diversity_required: bind this outcome to a task_root not already counted toward the "
                f"min_distinct_tasks gate; each new task should contribute at least {max(1, min_outcomes_per_task)} outcome(s)."
            )
            item["notes"] = f"{note}; {diversity_note}" if note else diversity_note
        output.append(item)
    return output


def annotate_profile_task_cross_coverage_slots(
    rows: list[dict[str, Any]],
    additional_cross_coverage_outcomes_needed: int,
    min_outcomes_per_task: int,
) -> list[dict[str, Any]]:
    needed = max(0, additional_cross_coverage_outcomes_needed)
    if needed <= 0:
        return rows
    output: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        item = dict(row)
        if index < needed:
            note = str(item.get("notes") or "").strip()
            cross_note = (
                "profile_task_cross_coverage_required: bind this outcome to a task_root that reduces profile/task "
                f"one-to-one confounding; each selected new task should contribute at least {max(1, min_outcomes_per_task)} outcome(s)."
            )
            item["notes"] = f"{note}; {cross_note}" if note else cross_note
        output.append(item)
    return output


def assign_slot_schedule(slots: list[dict[str, Any]], devices: list[str], max_parallel: int) -> list[dict[str, Any]]:
    parallel = max(1, max_parallel or len(devices) or 1)
    output: list[dict[str, Any]] = []
    for index, slot in enumerate(slots):
        item = dict(slot)
        item["assigned_device"] = devices[index % len(devices)] if devices else ""
        item["launch_batch"] = (index // parallel) + 1
        output.append(item)
    return output


def write_run_slots_csv(path: Path, slots: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=RUN_SLOT_FIELDS)
        writer.writeheader()
        for slot in slots:
            writer.writerow({field: slot.get(field, "") for field in RUN_SLOT_FIELDS})


def write_task_bindings_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=TASK_BINDING_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in TASK_BINDING_FIELDS})


def render_markdown(plan: dict[str, Any]) -> str:
    lines = [
        "# Outcome Collection Plan",
        "",
        f"- Source: `{plan['source_effect_probability_json']}`",
        f"- Input status: `{plan['input_status']}`",
        f"- Planned additional outcomes: `{plan['planned_additional_outcomes']}`",
        f"- Planned downstream runs: `{plan['execution_requirements']['planned_downstream_runs']}`",
        f"- Task binding slots: `{plan['execution_requirements']['task_binding_slot_count']}`",
        f"- Minimum profile buckets: `{plan['requirements']['min_profile_buckets']}`",
        f"- Minimum outcomes per profile: `{plan['requirements']['min_outcomes_per_profile']}`",
        f"- Minimum distinct tasks: `{plan['requirements'].get('min_distinct_tasks') or 0}`",
        f"- Minimum outcomes per task: `{plan['requirements'].get('min_outcomes_per_task') or 0}`",
        f"- Require unseen-task readiness: `{plan['requirements'].get('require_unseen_task_readiness') is True}`",
        f"- Task-diversity binding slots: `{sum(1 for row in plan['task_binding_slots'] if 'task_diversity_required' in str(row.get('notes') or ''))}`",
        f"- Profile-task cross-coverage slots: `{sum(1 for row in plan['task_binding_slots'] if 'profile_task_cross_coverage_required' in str(row.get('notes') or ''))}`",
        f"- Arms: `{', '.join(plan['execution_requirements']['arms'])}`",
        f"- Matched seeds per outcome: `{plan['execution_requirements']['matched_seeds_per_outcome']}`",
        f"- Devices: `{', '.join(plan['execution_requirements']['devices']) or 'unassigned'}`",
        f"- Max parallel: `{plan['execution_requirements']['max_parallel']}`",
        f"- Estimated launch waves: `{plan['execution_requirements']['estimated_launch_waves']}`",
        "",
        "| Profile bucket | Current | Add outcomes | Target outcomes | Downstream runs | Role |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in plan["profile_targets"]:
        lines.append(
            "| {profile_bucket} | {current_outcomes} | {additional_outcomes} | {target_outcomes} | {planned_downstream_runs} | {role} |".format(
                **row
            )
        )
    lines.extend(["", plan["claim_boundary"], ""])
    return "\n".join(lines)


def build_plan(
    effect_probability_path: Path,
    output_dir: Path,
    preferred_profile_buckets: list[str],
    arms: list[str],
    matched_seeds_per_outcome: int,
    devices: list[str],
    max_parallel: int,
) -> dict[str, Any]:
    payload = read_json(effect_probability_path)
    coverage = payload.get("coverage") if isinstance(payload.get("coverage"), dict) else {}
    gaps = payload.get("gap_to_target") if isinstance(payload.get("gap_to_target"), dict) else {}
    unseen = payload.get("unseen_task_readiness") if isinstance(payload.get("unseen_task_readiness"), dict) else {}
    require_unseen = payload.get("require_unseen_task_readiness") is True or unseen.get("required") is True
    minimum_additional = parse_int(gaps.get("minimum_additional_outcomes_needed"))
    if require_unseen:
        minimum_additional = max(minimum_additional, parse_int(gaps.get("additional_unseen_profile_outcomes_needed")))
    additional_task_outcomes_needed = parse_int(gaps.get("additional_task_outcomes_needed"))
    minimum_additional = max(minimum_additional, additional_task_outcomes_needed)
    counts = profile_counts(payload)
    task_coverage = payload.get("task_coverage") if isinstance(payload.get("task_coverage"), dict) else {}
    cross_coverage = payload.get("profile_task_cross_coverage") if isinstance(payload.get("profile_task_cross_coverage"), dict) else {}
    min_outcomes_per_task = parse_int(payload.get("min_outcomes_per_task") or task_coverage.get("min_outcomes_per_task"))
    additional_cross_coverage_outcomes_needed = (
        max(1, min_outcomes_per_task)
        if payload.get("global_generalization_claim") is True
        and cross_coverage.get("one_to_one_profile_task_confounding_risk") is True
        else 0
    )
    minimum_additional = max(minimum_additional, additional_cross_coverage_outcomes_needed)
    if require_unseen:
        min_profile_buckets = parse_int(unseen.get("min_profile_buckets") or payload.get("min_profile_buckets") or coverage.get("min_profile_buckets"))
        min_outcomes_per_profile = parse_int(
            unseen.get("min_outcomes_per_profile") or payload.get("min_outcomes_per_profile") or coverage.get("min_outcomes_per_profile")
        )
    else:
        min_profile_buckets = parse_int(payload.get("min_profile_buckets") or coverage.get("min_profile_buckets"))
        min_outcomes_per_profile = parse_int(
            payload.get("min_outcomes_per_profile") or coverage.get("min_outcomes_per_profile")
        )
    global_generalization_claim = payload.get("global_generalization_claim") is True
    needed_new_profile_buckets = required_new_profile_bucket_count(
        counts=counts,
        min_profile_buckets=min_profile_buckets,
        min_outcomes_per_profile=min_outcomes_per_profile,
    )
    structured_preferred = [
        bucket
        for bucket in preferred_profile_buckets
        if bucket not in counts and is_structured_profile_bucket(bucket)
    ]
    if (global_generalization_claim or require_unseen) and needed_new_profile_buckets > len(structured_preferred):
        return {
            "status": "failed",
            "reason": "insufficient_structured_profile_buckets",
            "source_effect_probability_json": display_path(effect_probability_path),
            "needed_new_profile_buckets": needed_new_profile_buckets,
            "structured_preferred_profile_buckets": len(structured_preferred),
            "requirements": {
                "global_generalization_claim": global_generalization_claim,
                "require_unseen_task_readiness": require_unseen,
                "min_profile_buckets": min_profile_buckets,
                "min_outcomes_per_profile": min_outcomes_per_profile,
            },
            "next_actions": [
                "Pass one --profile-bucket per missing profile target using execution_mode=...|domain_pack=...|metric_direction=...",
                "Use task-catalog/profile-quality outputs to choose profile buckets that correspond to real executable benchmark tasks.",
            ],
        }
    targets = allocate_profile_targets(
        counts=dict(counts),
        min_profile_buckets=min_profile_buckets,
        min_outcomes_per_profile=min_outcomes_per_profile,
        minimum_additional_outcomes=minimum_additional,
        preferred_profile_buckets=preferred_profile_buckets,
    )
    targets = add_run_requirements(
        targets,
        arms=arms,
        matched_seeds_per_outcome=matched_seeds_per_outcome,
    )
    planned_downstream_runs = sum(row["planned_downstream_runs"] for row in targets)
    task_binding_slots = build_task_binding_slots(
        targets,
        arms=arms,
        matched_seeds_per_outcome=matched_seeds_per_outcome,
    )
    task_binding_slots = annotate_task_diversity_slots(
        task_binding_slots,
        additional_task_outcomes_needed=additional_task_outcomes_needed,
        min_outcomes_per_task=min_outcomes_per_task,
    )
    task_binding_slots = annotate_profile_task_cross_coverage_slots(
        task_binding_slots,
        additional_cross_coverage_outcomes_needed=additional_cross_coverage_outcomes_needed,
        min_outcomes_per_task=min_outcomes_per_task,
    )
    run_slots = build_run_slots(targets, arms=arms, matched_seeds_per_outcome=matched_seeds_per_outcome)
    run_slots = assign_slot_schedule(run_slots, devices=devices, max_parallel=max_parallel)
    effective_parallel = max(1, max_parallel or len(devices) or 1)
    estimated_launch_waves = (len(run_slots) + effective_parallel - 1) // effective_parallel
    plan = {
        "contract_version": CONTRACT_VERSION,
        "status": "ok",
        "source_effect_probability_json": display_path(effect_probability_path),
        "input_status": payload.get("status", ""),
        "input_passed": payload.get("passed") is True,
        "requirements": {
            "target_probability": payload.get("target_probability"),
            "posterior_confidence_threshold": payload.get("posterior_confidence_threshold"),
            "min_outcomes": payload.get("min_outcomes"),
            "min_profile_buckets": min_profile_buckets,
            "min_outcomes_per_profile": min_outcomes_per_profile,
            "min_distinct_tasks": payload.get("min_distinct_tasks"),
            "min_outcomes_per_task": payload.get("min_outcomes_per_task"),
            "global_generalization_claim": global_generalization_claim,
            "require_unseen_task_readiness": require_unseen,
            "profile_task_cross_coverage_required": additional_cross_coverage_outcomes_needed > 0,
            "additional_profile_task_cross_coverage_outcomes_needed": additional_cross_coverage_outcomes_needed,
            "preferred_profile_buckets": preferred_profile_buckets,
        },
        "current": {
            "counts": payload.get("counts", {}),
            "coverage": coverage,
            "unseen_task_readiness": unseen,
            "task_coverage": task_coverage,
            "profile_task_cross_coverage": cross_coverage,
            "profile_bucket_counts": counts,
        },
        "gaps": gaps,
        "planned_additional_outcomes": sum(row["additional_outcomes"] for row in targets),
        "execution_requirements": {
            "arms": arms,
            "arm_count": len(arms),
            "matched_seeds_per_outcome": max(1, matched_seeds_per_outcome),
            "planned_downstream_runs": planned_downstream_runs,
            "task_binding_slot_count": len(task_binding_slots),
            "devices": devices,
            "max_parallel": effective_parallel,
            "estimated_launch_waves": estimated_launch_waves,
        },
        "profile_targets": targets,
        "task_binding_slots": task_binding_slots,
        "run_slots": run_slots,
        "claim_boundary": (
            "This is a collection plan, not evidence of positive effect. It assumes future outcomes are leakage-safe, "
            "unique, matched, and positive before they can satisfy the probability gate. Run slots are task-unbound until mapped "
            "to concrete benchmark tasks."
        ),
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "outcome_collection_plan.json"
    md_path = output_dir / "outcome_collection_plan.md"
    task_bindings_csv_path = output_dir / "outcome_collection_task_bindings.csv"
    slots_csv_path = output_dir / "outcome_collection_run_slots.csv"
    write_json(json_path, plan)
    md_path.write_text(render_markdown(plan), encoding="utf-8")
    write_task_bindings_csv(task_bindings_csv_path, task_binding_slots)
    write_run_slots_csv(slots_csv_path, run_slots)
    return {
        "status": "ok",
        "outcome_collection_plan_json": str(json_path.resolve()),
        "outcome_collection_plan_md": str(md_path.resolve()),
        "outcome_collection_task_bindings_csv": str(task_bindings_csv_path.resolve()),
        "outcome_collection_run_slots_csv": str(slots_csv_path.resolve()),
        "planned_additional_outcomes": plan["planned_additional_outcomes"],
        "planned_downstream_runs": planned_downstream_runs,
        "profile_target_count": len(targets),
        "task_binding_slot_count": len(task_binding_slots),
        "run_slot_count": len(run_slots),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--effect-probability-json", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--arms", default="NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF")
    parser.add_argument("--matched-seeds-per-outcome", type=int, default=3)
    parser.add_argument("--devices", default="", help="Comma-separated device ids for static round-robin slot assignment.")
    parser.add_argument("--max-parallel", type=int, default=0, help="Estimated concurrent slots per launch wave. Defaults to len(--devices) or 1.")
    parser.add_argument(
        "--profile-bucket",
        action="append",
        default=[],
        help="Preferred profile bucket to use for new collection targets. Repeatable.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    result = build_plan(
        effect_probability_path=args.effect_probability_json.expanduser().resolve(),
        output_dir=args.output_dir.expanduser().resolve(),
        preferred_profile_buckets=[str(bucket).strip() for bucket in args.profile_bucket if str(bucket).strip()],
        arms=[arm.strip() for arm in args.arms.split(",") if arm.strip()] or DEFAULT_ARMS,
        matched_seeds_per_outcome=args.matched_seeds_per_outcome,
        devices=[device.strip() for device in args.devices.split(",") if device.strip()],
        max_parallel=args.max_parallel,
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result.get("status") == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
