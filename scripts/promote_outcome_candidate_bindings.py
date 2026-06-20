#!/usr/bin/env python3
"""Promote complete candidate task bindings to reviewed ready bindings."""

from __future__ import annotations

import argparse
import csv
import json
import tempfile
from pathlib import Path
from typing import Any

try:
    from scripts.generate_outcome_binding_candidates import TASK_BINDING_FIELDS
    from scripts.validate_outcome_task_bindings import task_root_is_fixture, validate_bindings
except ModuleNotFoundError:
    from generate_outcome_binding_candidates import TASK_BINDING_FIELDS
    from validate_outcome_task_bindings import task_root_is_fixture, validate_bindings


CONTRACT_VERSION = "egab.outcome_candidate_binding_promotion.v1"


def read_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), [dict(row) for row in reader]


def write_rows(path: Path, fieldnames: list[str], rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fieldnames})


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def promote_rows(rows: list[dict[str, str]], target_status: str, allow_unbound: bool) -> tuple[list[dict[str, str]], list[str], list[str]]:
    promoted: list[dict[str, str]] = []
    errors: list[str] = []
    warnings: list[str] = []
    task_keys: list[tuple[str, str, str]] = []
    for index, row in enumerate(rows, start=2):
        status = str(row.get("binding_status") or "").strip().lower()
        missing = [field for field in ["benchmark", "task", "task_root"] if not str(row.get(field) or "").strip()]
        task_root_text = str(row.get("task_root") or "").strip()
        if status == "candidate":
            if missing:
                errors.append(f"row {index} candidate missing fields: {', '.join(missing)}")
                if not allow_unbound:
                    continue
            if task_root_text:
                task_root = Path(task_root_text).expanduser()
                if not task_root.is_dir():
                    errors.append(f"row {index} task_root must exist and be a directory: {task_root_text}")
                    if not allow_unbound:
                        continue
                elif task_root_is_fixture(task_root):
                    errors.append(f"row {index} task_root must not be under templates/ or examples/: {task_root_text}")
                    if not allow_unbound:
                        continue
            row = dict(row)
            row["binding_status"] = target_status
            row["notes"] = "; ".join(
                part
                for part in [
                    str(row.get("notes") or "").strip(),
                    "promoted_from_candidate_after_profile_hygiene_gate",
                ]
                if part
            )
        elif status in {"ready", "bound"}:
            row = dict(row)
        elif allow_unbound:
            row = dict(row)
        else:
            errors.append(f"row {index} binding_status must be candidate, ready, or bound before promotion")
            continue
        if str(row.get("benchmark") or "").strip() and str(row.get("task") or "").strip():
            task_keys.append(
                (
                    str(row.get("profile_bucket") or "").strip(),
                    str(row.get("benchmark") or "").strip(),
                    str(row.get("task") or "").strip(),
                )
            )
        promoted.append(row)
    duplicate_tasks = sorted({key for key in task_keys if task_keys.count(key) > 1})
    for profile, benchmark, task in duplicate_tasks:
        warnings.append(f"duplicate task within profile: {profile} / {benchmark} / {task}")
    return promoted, errors, warnings


def promote_bindings(
    *,
    candidate_bindings_csv: Path,
    output_csv: Path,
    output_json: Path,
    plan_json: Path | None,
    target_status: str,
    allow_unbound: bool,
) -> dict[str, Any]:
    fieldnames, rows = read_rows(candidate_bindings_csv)
    missing_columns = [field for field in TASK_BINDING_FIELDS if field not in fieldnames]
    errors: list[str] = []
    if missing_columns:
        errors.append("candidate CSV missing columns: " + ", ".join(missing_columns))
    promoted, row_errors, warnings = promote_rows(rows, target_status=target_status, allow_unbound=allow_unbound)
    errors.extend(row_errors)
    plan_validation: dict[str, Any] | None = None
    if not errors and plan_json is not None:
        with tempfile.TemporaryDirectory(prefix="egab-promotion-") as tmp_dir:
            promoted_csv = Path(tmp_dir) / "promoted_bindings.csv"
            write_rows(promoted_csv, fieldnames, promoted)
            plan_validation = validate_bindings(plan_json, promoted_csv)
        if plan_validation.get("status") != "ok":
            for error in plan_validation.get("errors", []):
                errors.append(f"plan validation failed: {error}")
    status = "ok" if not errors else "failed"
    if status == "ok":
        write_rows(output_csv, fieldnames, promoted)
    payload = {
        "contract_version": CONTRACT_VERSION,
        "status": status,
        "candidate_bindings_csv": str(candidate_bindings_csv),
        "output_csv": str(output_csv),
        "plan_json": str(plan_json) if plan_json is not None else "",
        "target_status": target_status,
        "allow_unbound": allow_unbound,
        "input_row_count": len(rows),
        "promoted_row_count": sum(1 for row in promoted if str(row.get("binding_status") or "").strip().lower() == target_status),
        "plan_validation": plan_validation or {},
        "errors": errors,
        "warnings": warnings,
        "claim_boundary": (
            "Promotion marks complete candidate bindings as launch-ready inputs only. It is not endpoint evidence, "
            "does not prove benchmark execution succeeds, and does not support positive-effect probability claims."
        ),
    }
    write_json(output_json, payload)
    return payload


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-bindings-csv", type=Path, required=True)
    parser.add_argument("--output-csv", type=Path, required=True)
    parser.add_argument("--output-json", type=Path, required=True)
    parser.add_argument("--plan-json", type=Path, help="Optional outcome_collection_plan.json; promoted rows must validate against it before output is written.")
    parser.add_argument("--target-status", choices=["ready", "bound"], default="ready")
    parser.add_argument("--allow-unbound", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    payload = promote_bindings(
        candidate_bindings_csv=args.candidate_bindings_csv.expanduser().resolve(),
        output_csv=args.output_csv.expanduser().resolve(),
        output_json=args.output_json.expanduser().resolve(),
        plan_json=args.plan_json.expanduser().resolve() if args.plan_json else None,
        target_status=args.target_status,
        allow_unbound=args.allow_unbound,
    )
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
