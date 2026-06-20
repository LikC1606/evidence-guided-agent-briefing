#!/usr/bin/env python3
"""Build a structured task catalog for outcome binding and profile auditing."""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

try:
    from scripts.generate_outcome_binding_candidates import (
        PROFILE_KEYS,
        candidate_id_for,
        normalize_profile_value,
        profile_from_context,
        source_type_for,
    )
    from scripts.audit_task_root_hygiene import hygiene_blockers
except ModuleNotFoundError:
    from generate_outcome_binding_candidates import (
        PROFILE_KEYS,
        candidate_id_for,
        normalize_profile_value,
        profile_from_context,
        source_type_for,
    )
    from audit_task_root_hygiene import hygiene_blockers


CONTRACT_VERSION = "egab.task_catalog.v1"
PROFILE_SCHEMA_VERSION = "egab.task_profile_schema.v1"
ROOT = Path(__file__).resolve().parents[1]
CORE_FIELDS = ["benchmark", "task", "task_root", "metric", "execution_mode", "domain_pack", "metric_direction"]
PROFILE_FIELD_OPTIONS = {
    "execution_mode": [
        "lm_training",
        "prompt_or_inference",
        "supervised_modeling",
        "program_or_script_patch",
        "task_specific_dynamic",
    ],
    "domain_pack": ["lm_static_pack", "dynamic_task_derived"],
    "metric_direction": ["higher", "lower"],
}
CSV_FIELDS = [
    "candidate_id",
    "benchmark",
    "task",
    "task_root",
    "task_root_exists",
    "task_root_is_dir",
    "task_family",
    "source_type",
    "source_path",
    "metric",
    "execution_mode",
    "domain_pack",
    "metric_direction",
    "execution_ready",
    "execution_blockers",
    "profile_status",
    "profile_quality_score",
    "missing_core_fields",
    "missing_profile_fields",
    "placeholder_fields",
    "direct_asset_status",
    "notes",
]
REPAIR_FIELDS = [
    "candidate_id",
    "benchmark",
    "task",
    "task_root",
    "source_type",
    "profile_status",
    "field",
    "current_value",
    "reviewed_value",
    "review_status",
    "required",
    "allowed_values",
    "repair_instruction",
    "binding_impact",
]
BLOCKING_ASSET_VALUES = {
    "blocked-no-code",
    "blocked_no_code",
    "restore_needed",
    "not_installed",
    "unavailable_without_direct_asset",
    "missing_executable",
    "source_snapshot_incomplete",
}


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def display_path(path: Path) -> str:
    resolved = path.resolve()
    try:
        return str(resolved.relative_to(ROOT))
    except ValueError:
        return str(resolved)


def normalize_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def discover_context_paths(task_roots: list[Path], search_roots: list[Path]) -> list[Path]:
    paths: list[Path] = []
    for root in task_roots:
        resolved = root.expanduser().resolve()
        paths.append(resolved if resolved.name == "task_context.json" else resolved / "task_context.json")
    for search_root in search_roots:
        resolved = search_root.expanduser().resolve()
        if resolved.is_file() and resolved.name == "task_context.json":
            paths.append(resolved)
        elif resolved.is_dir():
            paths.extend(sorted(resolved.rglob("task_context.json")))
    deduped: list[Path] = []
    seen: set[Path] = set()
    for path in paths:
        if path in seen or not path.is_file():
            continue
        seen.add(path)
        deduped.append(path)
    return deduped


def catalog_rows_from_json(path: Path) -> list[dict[str, Any]]:
    payload = read_json(path.expanduser().resolve())
    if isinstance(payload, dict):
        rows = payload.get("tasks") or payload.get("candidates") or payload.get("benchmarks") or []
    elif isinstance(payload, list):
        rows = payload
    else:
        rows = []
    return [row for row in rows if isinstance(row, dict)]


def context_value(row: dict[str, Any], *keys: str) -> str:
    for key in keys:
        value = row.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def normalized_source_type(task_root: Path, declared_source_type: Any = "") -> str:
    path_type = source_type_for(task_root)
    if path_type in {"template", "example"}:
        return path_type
    return str(declared_source_type or "catalog").strip() or "catalog"


def execution_blockers(row: dict[str, Any], task_root: Path | None = None) -> list[str]:
    blockers: list[str] = []
    for key in ["direct_asset_status", "snapshot_status", "execution_status", "asset_status", "static_code_audit_status"]:
        value = str(row.get(key) or "").strip()
        if value and value.lower() in BLOCKING_ASSET_VALUES:
            blockers.append(f"{key}={value}")
    for flag in normalize_list(row.get("risk_flags")):
        if flag.lower() in BLOCKING_ASSET_VALUES:
            blockers.append(f"risk_flag={flag}")
    if task_root is not None and task_root.expanduser().is_dir():
        blockers.extend(hygiene_blockers(task_root))
    return blockers


def profile_status(
    missing_core_fields: list[str],
    missing_profile_fields: list[str],
    source_type: str,
    task_root_is_dir: bool,
    blockers: list[str],
) -> str:
    if source_type in {"template", "example"}:
        return "template_or_example"
    if not task_root_is_dir:
        return "task_root_missing"
    if blockers:
        return "execution_blocked"
    if missing_profile_fields:
        return "profile_incomplete"
    if missing_core_fields:
        return "context_incomplete"
    return "profile_ready"


def profile_quality_score(missing_core_fields: list[str], missing_profile_fields: list[str]) -> float:
    total = len(CORE_FIELDS)
    missing = set(missing_core_fields) | set(missing_profile_fields)
    return round((total - len(missing)) / total, 4)


def placeholder_fields(normalized: dict[str, str]) -> list[str]:
    placeholders: list[str] = []
    for field in CORE_FIELDS:
        value = normalized.get(field, "")
        if not normalize_profile_value(field, value):
            placeholders.append(field)
    return placeholders


def build_task_entry(row: dict[str, Any], task_root: Path, source_path: Path, source_type: str) -> dict[str, Any]:
    source_type = normalized_source_type(task_root, source_type)
    profile = profile_from_context(row)
    resolved_task_root = task_root.expanduser()
    task_root_exists = resolved_task_root.exists()
    task_root_is_dir = resolved_task_root.is_dir()
    benchmark = context_value(row, "benchmark", "name")
    task = context_value(row, "task", "task_slug", "task_family") or task_root.name
    metric = context_value(row, "metric", "endpoint_metric", "score_metric")
    execution_mode = profile.get("execution_mode", "")
    domain_pack = profile.get("domain_pack", "")
    metric_direction = profile.get("metric_direction", "")
    normalized = {
        "benchmark": benchmark,
        "task": task,
        "task_root": str(task_root),
        "metric": metric,
        "execution_mode": execution_mode,
        "domain_pack": domain_pack,
        "metric_direction": metric_direction,
    }
    missing_core = [field for field in CORE_FIELDS if not str(normalized.get(field) or "").strip()]
    missing_profile = [field for field in PROFILE_KEYS if not profile.get(field)]
    placeholders = placeholder_fields(normalized)
    blockers = execution_blockers(row, task_root=task_root)
    status = profile_status(missing_core, missing_profile, source_type, task_root_is_dir, blockers)
    entry = {
        "candidate_id": str(row.get("candidate_id") or candidate_id_for(task_root, {**row, "benchmark": benchmark, "task": task})),
        "benchmark": benchmark,
        "task": task,
        "task_slug": context_value(row, "task_slug") or task,
        "task_root": str(task_root),
        "task_root_exists": task_root_exists,
        "task_root_is_dir": task_root_is_dir,
        "task_family": context_value(row, "task_family"),
        "source_type": source_type,
        "source_path": str(source_path),
        "metric": metric,
        "execution_mode": execution_mode,
        "domain_pack": domain_pack,
        "metric_direction": metric_direction,
        "execution_ready": not blockers,
        "execution_blockers": blockers,
        "task_profile": profile,
        "profile": profile,
        "profile_status": status,
        "profile_quality_score": profile_quality_score(missing_core, missing_profile),
        "missing_core_fields": missing_core,
        "missing_profile_fields": missing_profile,
        "placeholder_fields": placeholders,
        "direct_asset_status": context_value(row, "direct_asset_status"),
        "paper_claim_scope": context_value(row, "paper_claim_scope"),
        "allowed_edits": normalize_list(row.get("allowed_edits")),
        "forbidden_edits": normalize_list(row.get("forbidden_edits")),
        "budget_rounds": context_value(row, "budget_rounds", "budget"),
        "success_rule": context_value(row, "success_rule"),
        "target_rule": context_value(row, "target_rule"),
    }
    notes: list[str] = []
    if source_type in {"template", "example"}:
        notes.append(f"{source_type}_source_not_evidence")
    if not task_root_is_dir:
        notes.append("task_root_missing_or_not_directory")
    if blockers:
        notes.append("execution_blocked=" + ",".join(blockers))
    if missing_profile:
        notes.append("missing_profile_fields=" + ",".join(missing_profile))
    if placeholders:
        notes.append("placeholder_fields=" + ",".join(placeholders))
    entry["notes"] = "; ".join(notes)
    return entry


def load_task_context(path: Path) -> dict[str, Any] | None:
    try:
        payload = read_json(path)
    except (OSError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None


def build_entries(task_roots: list[Path], search_roots: list[Path], catalog_jsons: list[Path]) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for context_path in discover_context_paths(task_roots, search_roots):
        payload = load_task_context(context_path)
        if payload is None:
            continue
        task_root = context_path.parent
        entry = build_task_entry(payload, task_root, context_path, source_type_for(task_root))
        key = (entry["candidate_id"], str(Path(entry["task_root"]).expanduser().resolve()))
        if key in seen:
            continue
        seen.add(key)
        entries.append(entry)
    for catalog_path in catalog_jsons:
        resolved_catalog = catalog_path.expanduser().resolve()
        for index, row in enumerate(catalog_rows_from_json(resolved_catalog), start=1):
            task_root = Path(str(row.get("task_root") or row.get("root") or f"catalog_task_{index}")).expanduser()
            entry = build_task_entry(row, task_root, resolved_catalog, normalized_source_type(task_root, row.get("source_type")))
            key = (entry["candidate_id"], str(entry["task_root"]))
            if key in seen:
                continue
            seen.add(key)
            entries.append(entry)
    return sorted(entries, key=lambda item: (item["profile_status"], item["source_type"], item["benchmark"], item["task"]))


def csv_value(value: Any) -> str:
    if isinstance(value, list):
        return ";".join(str(item) for item in value)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False, sort_keys=True)
    return str(value or "")


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: csv_value(row.get(field)) for field in CSV_FIELDS})


def write_rows_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow({field: csv_value(row.get(field)) for field in fieldnames})


def task_profile_schema() -> dict[str, Any]:
    return {
        "contract_version": PROFILE_SCHEMA_VERSION,
        "status": "ok",
        "required_core_fields": CORE_FIELDS,
        "required_profile_fields": PROFILE_KEYS,
        "field_specs": {
            "benchmark": {
                "type": "string",
                "required": True,
                "instruction": "Name the benchmark/protocol actually used by downstream execution.",
            },
            "task": {
                "type": "string",
                "required": True,
                "instruction": "Name the concrete task, split, or benchmark instance.",
            },
            "task_root": {
                "type": "path",
                "required": True,
                "instruction": "Point to the concrete task root that will be copied or mounted for runs.",
            },
            "metric": {
                "type": "string",
                "required": True,
                "instruction": "Name the endpoint metric parsed after downstream execution.",
            },
            "execution_mode": {
                "type": "enum",
                "required": True,
                "allowed_values": PROFILE_FIELD_OPTIONS["execution_mode"],
                "instruction": "Select the downstream execution mode from the benchmark protocol, not from filename keywords.",
            },
            "domain_pack": {
                "type": "enum",
                "required": True,
                "allowed_values": PROFILE_FIELD_OPTIONS["domain_pack"],
                "instruction": "Use lm_static_pack only for explicit LM-training route packs; otherwise use dynamic_task_derived.",
            },
            "metric_direction": {
                "type": "enum",
                "required": True,
                "allowed_values": PROFILE_FIELD_OPTIONS["metric_direction"],
                "instruction": "Use higher when larger metric values are better, lower when smaller values are better.",
            },
        },
        "non_inference_rule": "Do not infer these fields from benchmark names or loose keyword matches; copy them from task docs or fill them during task review.",
    }


def current_field_value(row: dict[str, Any], field: str) -> str:
    value = row.get(field)
    if isinstance(value, (list, dict)):
        return csv_value(value)
    return str(value or "")


def repair_instruction_for(field: str, schema: dict[str, Any]) -> str:
    spec = schema["field_specs"].get(field, {})
    return str(spec.get("instruction") or "Fill this field from reviewed benchmark documentation.")


def repair_rows(entries: list[dict[str, Any]], schema: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for entry in entries:
        fields = sorted(set(entry.get("missing_core_fields", [])) | set(entry.get("placeholder_fields", [])))
        if not entry.get("task_root_is_dir") and "task_root" not in fields:
            fields.append("task_root")
        for field in fields:
            spec = schema["field_specs"].get(field, {})
            rows.append(
                {
                    "candidate_id": entry["candidate_id"],
                    "benchmark": entry["benchmark"],
                    "task": entry["task"],
                    "task_root": entry["task_root"],
                    "source_type": entry["source_type"],
                    "profile_status": entry["profile_status"],
                    "field": field,
                    "current_value": current_field_value(entry, field),
                    "reviewed_value": "",
                    "review_status": "needs_review",
                    "required": "yes" if field in CORE_FIELDS else "no",
                    "allowed_values": spec.get("allowed_values", ""),
                    "repair_instruction": repair_instruction_for(field, schema),
                    "binding_impact": "required_before_outcome_binding" if field in CORE_FIELDS else "review_before_launch",
                }
            )
    return rows


def render_markdown(payload: dict[str, Any]) -> str:
    lines = [
        "# Task Catalog",
        "",
        f"- Task count: `{payload['task_count']}`",
        f"- Profile-ready count: `{payload['profile_ready_count']}`",
        f"- Profile-incomplete count: `{payload['profile_incomplete_count']}`",
        f"- Execution-blocked count: `{payload.get('execution_blocked_count', 0)}`",
        f"- Template/example count: `{payload['template_or_example_count']}`",
        f"- Repair rows: `{payload['repair_row_count']}`",
        f"- Status: `{payload['status']}`",
        "",
        "| status | benchmark | task | profile | missing profile | source |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in payload["tasks"]:
        profile = "|".join(f"{key}={row.get(key, '')}" for key in PROFILE_KEYS if row.get(key)) or "-"
        lines.append(
            "| {status} | {benchmark} | {task} | {profile} | {missing} | {source} |".format(
                status=row["profile_status"],
                benchmark=row["benchmark"] or "-",
                task=row["task"] or "-",
                profile=profile,
                missing=",".join(row["missing_profile_fields"]) or "-",
                source=row["source_type"],
            )
        )
    lines.extend(
        [
            "",
            "This catalog copies structured task-profile fields. It does not infer task type from benchmark names or free text.",
            "",
        ]
    )
    return "\n".join(lines)


def build_catalog(
    *,
    output_dir: Path,
    task_roots: list[Path],
    search_roots: list[Path],
    catalog_jsons: list[Path],
    require_profile: bool,
) -> dict[str, Any]:
    entries = build_entries(task_roots, search_roots, catalog_jsons)
    status_counts = Counter(row["profile_status"] for row in entries)
    profile_ready_count = status_counts.get("profile_ready", 0)
    incomplete_count = len(entries) - profile_ready_count
    status = "failed" if require_profile and incomplete_count else "ok"
    output_dir.mkdir(parents=True, exist_ok=True)
    catalog_json = output_dir / "task_catalog.json"
    catalog_csv = output_dir / "task_catalog.csv"
    catalog_md = output_dir / "task_catalog.md"
    schema_json = output_dir / "task_profile_schema.json"
    repair_csv = output_dir / "task_profile_repair_sheet.csv"
    schema = task_profile_schema()
    repairs = repair_rows(entries, schema)
    payload = {
        "contract_version": CONTRACT_VERSION,
        "status": status,
        "task_count": len(entries),
        "profile_ready_count": profile_ready_count,
        "profile_incomplete_count": (
            status_counts.get("profile_incomplete", 0)
            + status_counts.get("context_incomplete", 0)
            + status_counts.get("task_root_missing", 0)
            + status_counts.get("execution_blocked", 0)
        ),
        "execution_blocked_count": status_counts.get("execution_blocked", 0),
        "template_or_example_count": status_counts.get("template_or_example", 0),
        "source_type_counts": dict(Counter(row["source_type"] for row in entries)),
        "profile_status_counts": dict(status_counts),
        "quality_gate": {
            "require_profile": require_profile,
            "required_core_fields": CORE_FIELDS,
            "required_profile_fields": PROFILE_KEYS,
        },
        "repair_row_count": len(repairs),
        "tasks": entries,
        "claim_boundary": (
            "Task catalogs are launch-planning inputs, not outcome evidence. A profile-ready task still needs reviewed "
            "binding, matched-arm execution, curation, and leakage-safe outcome banking before it can support effect claims."
        ),
    }
    payload["task_catalog_json"] = str(catalog_json.resolve())
    payload["task_catalog_csv"] = str(catalog_csv.resolve())
    payload["task_catalog_md"] = str(catalog_md.resolve())
    payload["task_profile_schema_json"] = str(schema_json.resolve())
    payload["task_profile_repair_sheet_csv"] = str(repair_csv.resolve())
    write_json(catalog_json, payload)
    write_json(schema_json, schema)
    write_csv(catalog_csv, entries)
    write_rows_csv(repair_csv, REPAIR_FIELDS, repairs)
    catalog_md.write_text(render_markdown(payload), encoding="utf-8")
    return {
        "status": status,
        "task_catalog_json": str(catalog_json.resolve()),
        "task_catalog_csv": str(catalog_csv.resolve()),
        "task_catalog_md": str(catalog_md.resolve()),
        "task_profile_schema_json": str(schema_json.resolve()),
        "task_profile_repair_sheet_csv": str(repair_csv.resolve()),
        "task_count": len(entries),
        "profile_ready_count": profile_ready_count,
        "profile_incomplete_count": payload["profile_incomplete_count"],
        "template_or_example_count": payload["template_or_example_count"],
        "repair_row_count": len(repairs),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--task-root", action="append", type=Path, default=[], help="Task root containing task_context.json. Repeatable.")
    parser.add_argument("--search-root", action="append", type=Path, default=[], help="Directory to search recursively for task_context.json. Repeatable.")
    parser.add_argument("--catalog-json", action="append", type=Path, default=[], help="Existing task catalog JSON to normalize. Repeatable.")
    parser.add_argument("--require-profile", action="store_true", help="Exit non-zero unless every row is profile_ready.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    result = build_catalog(
        output_dir=args.output_dir.expanduser().resolve(),
        task_roots=args.task_root,
        search_roots=args.search_root,
        catalog_jsons=args.catalog_json,
        require_profile=args.require_profile,
    )
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
