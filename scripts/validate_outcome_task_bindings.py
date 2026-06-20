#!/usr/bin/env python3
"""Validate that outcome collection task-binding slots are filled before launch."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


CONTRACT_VERSION = "egab.outcome_task_bindings_validation.v1"
ROOT = Path(__file__).resolve().parents[1]
REQUIRED_FIELDS = [
    "profile_bucket",
    "profile_slug",
    "outcome_slot",
    "required_matched_seeds",
    "required_arms",
    "benchmark",
    "task",
    "task_root",
    "binding_status",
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


def slot_key(row: dict[str, Any]) -> tuple[str, str]:
    return (str(row.get("profile_bucket") or "").strip(), str(row.get("outcome_slot") or "").strip())


def task_root_is_fixture(path: Path) -> bool:
    parts = {part.lower() for part in path.resolve().parts}
    return bool(parts & {"templates", "examples"})


def normalized_task_root_identity(value: object) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    path = Path(text).expanduser()
    if not path.is_absolute():
        path = ROOT / path
    return str(path.resolve(strict=False))


def read_bindings(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return [dict(row) for row in reader]


def expected_slots(plan: dict[str, Any]) -> dict[tuple[str, str], dict[str, Any]]:
    rows = plan.get("task_binding_slots")
    if not isinstance(rows, list):
        return {}
    output: dict[tuple[str, str], dict[str, Any]] = {}
    for row in rows:
        if isinstance(row, dict):
            output[slot_key(row)] = row
    return output


def validate_bindings(plan_path: Path, bindings_path: Path) -> dict[str, Any]:
    plan = read_json(plan_path)
    expected = expected_slots(plan)
    rows = read_bindings(bindings_path)
    errors: list[str] = []
    warnings: list[str] = []
    current = plan.get("current") if isinstance(plan.get("current"), dict) else {}
    task_coverage = current.get("task_coverage") if isinstance(current.get("task_coverage"), dict) else {}
    existing_task_counts = task_coverage.get("task_counts") if isinstance(task_coverage.get("task_counts"), dict) else {}
    existing_task_roots = {
        normalized_task_root_identity(task_root)
        for task_root in existing_task_counts
        if normalized_task_root_identity(task_root)
    }
    requirements = plan.get("requirements") if isinstance(plan.get("requirements"), dict) else {}
    min_outcomes_per_task = max(1, parse_int(requirements.get("min_outcomes_per_task")))
    min_distinct_tasks = max(0, parse_int(requirements.get("min_distinct_tasks")))
    existing_qualified_tasks = sum(
        1
        for count in existing_task_counts.values()
        if parse_int(count) >= min_outcomes_per_task
    )
    required_new_task_roots = max(0, min_distinct_tasks - existing_qualified_tasks)
    task_diversity_roots: dict[str, list[int]] = {}
    cross_coverage_roots: dict[str, list[int]] = {}
    if not expected:
        errors.append("plan_json has no task_binding_slots")
    if not rows:
        errors.append("bindings_csv has no rows")

    observed: dict[tuple[str, str], dict[str, str]] = {}
    duplicate_keys: set[tuple[str, str]] = set()
    for index, row in enumerate(rows, start=2):
        missing_fields = [field for field in REQUIRED_FIELDS if field not in row]
        if missing_fields:
            errors.append(f"row {index} missing columns: {', '.join(missing_fields)}")
            continue
        key = slot_key(row)
        if key in observed:
            duplicate_keys.add(key)
        observed[key] = row
        if key not in expected:
            errors.append(f"row {index} unexpected slot: profile_bucket={key[0]} outcome_slot={key[1]}")
            continue
        expected_row = expected[key]
        expected_notes = str(expected_row.get("notes") or "")
        for field in ["profile_slug", "required_matched_seeds", "required_arms"]:
            expected_value = str(expected_row.get(field) or "").strip()
            observed_value = str(row.get(field) or "").strip()
            if observed_value != expected_value:
                errors.append(
                    f"row {index} {field} mismatch for {key[0]} {key[1]}: expected `{expected_value}`, got `{observed_value}`"
                )
        blank_required = [
            field
            for field in ["benchmark", "task", "task_root"]
            if not str(row.get(field) or "").strip()
        ]
        if blank_required:
            errors.append(f"row {index} unbound fields: {', '.join(blank_required)}")
        task_root_text = str(row.get("task_root") or "").strip()
        if task_root_text:
            task_root = Path(task_root_text).expanduser()
            if not task_root.is_dir():
                errors.append(f"row {index} task_root must exist and be a directory: {task_root_text}")
            elif task_root_is_fixture(task_root):
                errors.append(f"row {index} task_root must not be under templates/ or examples/: {task_root_text}")
        if str(row.get("binding_status") or "").strip().lower() not in {"bound", "ready"}:
            errors.append(f"row {index} binding_status must be `bound` or `ready`")
        if "task_diversity_required" in expected_notes and task_root_text:
            task_root_identity = normalized_task_root_identity(task_root_text)
            if task_root_identity in existing_task_roots:
                errors.append(f"row {index} task_diversity_required slot reuses existing task_root: {task_root_text}")
            task_diversity_roots.setdefault(task_root_identity, []).append(index)
        if "profile_task_cross_coverage_required" in expected_notes and task_root_text:
            task_root_identity = normalized_task_root_identity(task_root_text)
            if task_root_identity in existing_task_roots:
                errors.append(f"row {index} profile_task_cross_coverage_required slot reuses existing task_root: {task_root_text}")
            cross_coverage_roots.setdefault(task_root_identity, []).append(index)

    for key in sorted(duplicate_keys):
        errors.append(f"duplicate binding slot: profile_bucket={key[0]} outcome_slot={key[1]}")
    missing = sorted(set(expected) - set(observed))
    for key in missing:
        errors.append(f"missing binding slot: profile_bucket={key[0]} outcome_slot={key[1]}")

    task_keys = [
        (
            str(row.get("profile_bucket") or "").strip(),
            str(row.get("benchmark") or "").strip(),
            str(row.get("task") or "").strip(),
        )
        for row in rows
        if str(row.get("benchmark") or "").strip() and str(row.get("task") or "").strip()
    ]
    duplicate_tasks = sorted({key for key in task_keys if task_keys.count(key) > 1})
    for profile, benchmark, task in duplicate_tasks:
        warnings.append(f"duplicate task within profile: {profile} / {benchmark} / {task}")
    for task_root_text, row_numbers in sorted(task_diversity_roots.items()):
        if task_root_text in existing_task_roots:
            continue
        if len(row_numbers) < min_outcomes_per_task:
            errors.append(
                f"task_diversity_required task_root `{task_root_text}` has {len(row_numbers)} bound outcome(s), "
                f"requires at least {min_outcomes_per_task}"
            )
    qualified_new_task_roots = [
        task_root_text
        for task_root_text, row_numbers in task_diversity_roots.items()
        if task_root_text not in existing_task_roots and len(row_numbers) >= min_outcomes_per_task
    ]
    if required_new_task_roots > 0 and len(qualified_new_task_roots) < required_new_task_roots:
        errors.append(
            "task_diversity_required has "
            f"{len(qualified_new_task_roots)} qualified new task_root(s), requires at least {required_new_task_roots}"
        )
    for task_root_text, row_numbers in sorted(cross_coverage_roots.items()):
        if task_root_text in existing_task_roots:
            continue
        if len(row_numbers) < min_outcomes_per_task:
            errors.append(
                f"profile_task_cross_coverage_required task_root `{task_root_text}` has {len(row_numbers)} bound outcome(s), "
                f"requires at least {min_outcomes_per_task}"
            )
    qualified_cross_roots = [
        task_root_text
        for task_root_text, row_numbers in cross_coverage_roots.items()
        if task_root_text not in existing_task_roots and len(row_numbers) >= min_outcomes_per_task
    ]
    if cross_coverage_roots and not qualified_cross_roots:
        errors.append("profile_task_cross_coverage_required has no qualified new task_root")

    bound_count = sum(
        1
        for row in rows
        if str(row.get("benchmark") or "").strip()
        and str(row.get("task") or "").strip()
        and str(row.get("task_root") or "").strip()
        and str(row.get("binding_status") or "").strip().lower() in {"bound", "ready"}
    )
    return {
        "contract_version": CONTRACT_VERSION,
        "status": "ok" if not errors else "failed",
        "plan_json": display_path(plan_path),
        "bindings_csv": display_path(bindings_path),
        "expected_slot_count": len(expected),
        "observed_row_count": len(rows),
        "bound_count": bound_count,
        "unbound_count": max(0, len(expected) - bound_count),
        "errors": errors,
        "warnings": warnings,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan-json", type=Path, required=True)
    parser.add_argument("--bindings-csv", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    payload = validate_bindings(
        plan_path=args.plan_json.expanduser().resolve(),
        bindings_path=args.bindings_csv.expanduser().resolve(),
    )
    if args.output:
        write_json(args.output.expanduser().resolve(), payload)
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
