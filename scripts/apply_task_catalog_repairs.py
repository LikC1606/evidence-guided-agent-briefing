#!/usr/bin/env python3
"""Apply reviewed task-profile repair rows to a task catalog."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

try:
    from scripts.build_task_catalog import (
        CORE_FIELDS,
        CSV_FIELDS,
        PROFILE_FIELD_OPTIONS,
        PROFILE_KEYS,
        build_task_entry,
        csv_value,
        repair_rows as catalog_repair_rows,
        render_markdown,
        task_profile_schema,
        write_csv,
        write_json,
    )
    from scripts.generate_outcome_binding_candidates import normalize_profile_value
except ModuleNotFoundError:
    from build_task_catalog import (
        CORE_FIELDS,
        CSV_FIELDS,
        PROFILE_FIELD_OPTIONS,
        PROFILE_KEYS,
        build_task_entry,
        csv_value,
        repair_rows as catalog_repair_rows,
        render_markdown,
        task_profile_schema,
        write_csv,
        write_json,
    )
    from generate_outcome_binding_candidates import normalize_profile_value


CONTRACT_VERSION = "egab.task_catalog_repair_application.v1"
APPROVED_STATUSES = {"approved", "ready"}
REPAIR_OUTPUT_FIELDS = [
    "candidate_id",
    "task",
    "field",
    "reviewed_value",
    "review_status",
    "status",
    "message",
]


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return [dict(row) for row in csv.DictReader(handle)]


def write_rows_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: csv_value(row.get(field)) for field in fieldnames})


def task_key(row: dict[str, Any]) -> tuple[str, str]:
    return (str(row.get("candidate_id") or "").strip(), str(row.get("task_root") or "").strip())


def row_task_key(row: dict[str, str]) -> tuple[str, str]:
    return (str(row.get("candidate_id") or "").strip(), str(row.get("task_root") or "").strip())


def allowed_value(field: str, value: str) -> bool:
    allowed = PROFILE_FIELD_OPTIONS.get(field)
    if not allowed:
        return True
    return normalize_profile_value(field, value) in set(allowed)


def canonical_value(field: str, value: str) -> str:
    return normalize_profile_value(field, value) if field in PROFILE_KEYS else str(value or "").strip()


def apply_value(task: dict[str, Any], field: str, value: str) -> None:
    clean = canonical_value(field, value)
    task[field] = clean
    if field in PROFILE_KEYS:
        profile = task.get("task_profile") if isinstance(task.get("task_profile"), dict) else {}
        profile[field] = clean
        task["task_profile"] = profile
        task["profile"] = dict(profile)


def repair_rows_by_task(rows: list[dict[str, str]]) -> dict[tuple[str, str], list[dict[str, str]]]:
    grouped: dict[tuple[str, str], list[dict[str, str]]] = {}
    for row in rows:
        grouped.setdefault(row_task_key(row), []).append(row)
    return grouped


def repair_row_value(row: dict[str, str]) -> str:
    return str(row.get("reviewed_value") or "").strip()


def repair_row_approved(row: dict[str, str], allow_unapproved: bool) -> bool:
    if allow_unapproved:
        return True
    return str(row.get("review_status") or "").strip().lower() in APPROVED_STATUSES


def rebuild_task(task: dict[str, Any]) -> dict[str, Any]:
    return build_task_entry(
        task,
        Path(str(task.get("task_root") or ".")),
        Path(str(task.get("source_path") or task.get("task_root") or ".")),
        str(task.get("source_type") or "catalog"),
    )


def apply_repairs(
    *,
    catalog_json: Path,
    repair_sheet_csv: Path,
    output_dir: Path,
    require_ready: bool,
    allow_unapproved: bool,
) -> dict[str, Any]:
    catalog = read_json(catalog_json)
    if not isinstance(catalog, dict):
        raise ValueError(f"Expected catalog JSON object: {catalog_json}")
    tasks = catalog.get("tasks")
    if not isinstance(tasks, list):
        raise ValueError("catalog_json has no tasks list")
    repair_rows = read_csv(repair_sheet_csv)
    grouped_repairs = repair_rows_by_task(repair_rows)
    application_rows: list[dict[str, Any]] = []
    errors: list[str] = []
    repaired_tasks: list[dict[str, Any]] = []
    for raw_task in tasks:
        if not isinstance(raw_task, dict):
            continue
        task = dict(raw_task)
        repairs = grouped_repairs.get(task_key(task), [])
        for row in repairs:
            field = str(row.get("field") or "").strip()
            value = repair_row_value(row)
            row_status = "applied"
            message = ""
            if field not in CORE_FIELDS:
                row_status = "rejected"
                message = f"unknown repair field: {field}"
            elif not repair_row_approved(row, allow_unapproved):
                row_status = "skipped"
                message = "review_status must be approved or ready"
            elif not value:
                row_status = "skipped"
                message = "reviewed_value is blank"
            elif not allowed_value(field, value):
                row_status = "rejected"
                message = f"value `{value}` is not allowed for {field}"
            else:
                apply_value(task, field, value)
            if row_status == "rejected":
                errors.append(f"{task.get('candidate_id')} {field}: {message}")
            application_rows.append(
                {
                    "candidate_id": task.get("candidate_id", ""),
                    "task": task.get("task", ""),
                    "field": field,
                    "reviewed_value": value,
                    "review_status": row.get("review_status", ""),
                    "status": row_status,
                    "message": message,
                }
            )
        repaired_tasks.append(rebuild_task(task))

    status_counts = Counter(task["profile_status"] for task in repaired_tasks)
    profile_ready_count = status_counts.get("profile_ready", 0)
    not_ready_count = len(repaired_tasks) - profile_ready_count
    remaining_repair_rows = catalog_repair_rows(repaired_tasks, task_profile_schema())
    if require_ready and not_ready_count:
        errors.append(f"{not_ready_count} tasks are not profile_ready after repairs")
    status = "failed" if errors else "ok"
    output_dir.mkdir(parents=True, exist_ok=True)
    repaired_json = output_dir / "repaired_task_catalog.json"
    repaired_csv = output_dir / "repaired_task_catalog.csv"
    repaired_md = output_dir / "repaired_task_catalog.md"
    application_json = output_dir / "task_catalog_repair_application.json"
    application_csv = output_dir / "task_catalog_repair_application.csv"
    schema_json = output_dir / "task_profile_schema.json"
    payload = {
        "contract_version": "egab.task_catalog.v1",
        "status": status,
        "source_catalog_json": str(catalog_json),
        "repair_sheet_csv": str(repair_sheet_csv),
        "task_count": len(repaired_tasks),
        "profile_ready_count": profile_ready_count,
        "profile_incomplete_count": (
            status_counts.get("profile_incomplete", 0)
            + status_counts.get("context_incomplete", 0)
            + status_counts.get("task_root_missing", 0)
            + status_counts.get("execution_blocked", 0)
        ),
        "execution_blocked_count": status_counts.get("execution_blocked", 0),
        "template_or_example_count": status_counts.get("template_or_example", 0),
        "repair_row_count": len(remaining_repair_rows),
        "profile_status_counts": dict(status_counts),
        "quality_gate": {
            "require_ready": require_ready,
            "allow_unapproved": allow_unapproved,
            "required_core_fields": CORE_FIELDS,
            "required_profile_fields": PROFILE_KEYS,
        },
        "repair_application": {
            "contract_version": CONTRACT_VERSION,
            "status": status,
            "applied_count": sum(1 for row in application_rows if row["status"] == "applied"),
            "skipped_count": sum(1 for row in application_rows if row["status"] == "skipped"),
            "rejected_count": sum(1 for row in application_rows if row["status"] == "rejected"),
            "errors": errors,
            "rows": application_rows,
        },
        "tasks": repaired_tasks,
        "claim_boundary": (
            "Applied repairs update task-profile planning metadata only. They do not create benchmark outcomes or evidence "
            "of positive effect."
        ),
    }
    payload["repaired_task_catalog_json"] = str(repaired_json.resolve())
    payload["repaired_task_catalog_csv"] = str(repaired_csv.resolve())
    payload["repaired_task_catalog_md"] = str(repaired_md.resolve())
    payload["task_catalog_repair_application_json"] = str(application_json.resolve())
    payload["task_catalog_repair_application_csv"] = str(application_csv.resolve())
    payload["task_profile_schema_json"] = str(schema_json.resolve())
    write_json(repaired_json, payload)
    write_csv(repaired_csv, repaired_tasks)
    repaired_md.write_text(render_markdown(payload), encoding="utf-8")
    write_json(application_json, payload["repair_application"])
    write_rows_csv(application_csv, REPAIR_OUTPUT_FIELDS, application_rows)
    write_json(schema_json, task_profile_schema())
    return {
        "status": status,
        "repaired_task_catalog_json": str(repaired_json.resolve()),
        "repaired_task_catalog_csv": str(repaired_csv.resolve()),
        "repaired_task_catalog_md": str(repaired_md.resolve()),
        "task_catalog_repair_application_json": str(application_json.resolve()),
        "task_catalog_repair_application_csv": str(application_csv.resolve()),
        "task_count": len(repaired_tasks),
        "profile_ready_count": profile_ready_count,
        "applied_count": payload["repair_application"]["applied_count"],
        "skipped_count": payload["repair_application"]["skipped_count"],
        "rejected_count": payload["repair_application"]["rejected_count"],
        "error_count": len(errors),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog-json", type=Path, required=True)
    parser.add_argument("--repair-sheet-csv", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--require-ready", action="store_true", help="Exit non-zero unless all tasks are profile_ready after repairs.")
    parser.add_argument("--allow-unapproved", action="store_true", help="Apply rows even when review_status is not approved/ready.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    result = apply_repairs(
        catalog_json=args.catalog_json.expanduser().resolve(),
        repair_sheet_csv=args.repair_sheet_csv.expanduser().resolve(),
        output_dir=args.output_dir.expanduser().resolve(),
        require_ready=args.require_ready,
        allow_unapproved=args.allow_unapproved,
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
