#!/usr/bin/env python3
"""Evaluate EGAB resource-prior source resolution before collection/package build."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import urlparse


QUALITY_VERSION = "egab.resource_source_resolution_quality.v1"
SOURCE_SPEC_VERSION = "egab.resource_prior_source_spec.v1"
RESOLUTION_VERSION = "egab.resource_prior_source_resolution.v1"
FORBIDDEN_FRAGMENTS = [
    "hidden",
    "gold",
    "label",
    "target_lock",
    "baseline_trajectory",
    "no_brief_results",
    "sibling",
    "endpoint_score",
    "scores_",
    "debug.log",
]
MANDATORY_CHECKS = [
    "policy_source_requirements_present",
    "source_spec_present",
    "source_spec_contract",
    "resolution_report_present",
    "resolution_report_contract",
    "pre_run_frozen",
    "required_requirements_covered",
    "no_unresolved_required_requirements",
    "no_forbidden_sources",
    "selected_sources_valid",
]


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--pass-threshold", type=float, default=0.85)
    parser.add_argument("--min-source-count", type=int, default=1)
    parser.add_argument("--min-kind-count", type=int, default=1)
    parser.add_argument("--output", type=Path, help="Optional JSON output path.")
    return parser.parse_args(argv)


def read_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def normalize_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def source_requirements(policy_ir: Any) -> list[dict[str, Any]]:
    if not isinstance(policy_ir, dict):
        return []
    diagnostic = policy_ir.get("diagnostic_prior")
    if not isinstance(diagnostic, dict):
        return []
    rows = diagnostic.get("source_requirements")
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict)]


def requirement_id(row: dict[str, Any], fallback: int) -> str:
    value = str(row.get("requirement_id") or "").strip()
    return value or f"requirement_{fallback}"


def risky_fragments(value: str) -> list[str]:
    lowered = value.lower()
    return [fragment for fragment in FORBIDDEN_FRAGMENTS if fragment in lowered]


def valid_url(value: str) -> bool:
    parsed = urlparse(value)
    return parsed.scheme in {"http", "https"} and bool(parsed.netloc)


def local_source_exists(task_root: Path, path_value: str) -> bool:
    path = Path(path_value).expanduser()
    if not path.is_absolute():
        path = task_root / path
    try:
        resolved = path.resolve()
        resolved.relative_to(task_root)
    except ValueError:
        return False
    return resolved.is_file()


def selected_sources(spec: Any) -> list[dict[str, Any]]:
    if not isinstance(spec, dict):
        return []
    rows = spec.get("sources")
    if not isinstance(rows, list):
        return []
    return [row for row in rows if isinstance(row, dict)]


def source_value(row: dict[str, Any]) -> str:
    kind = str(row.get("kind") or "").strip()
    if kind == "url":
        return str(row.get("url") or "").strip()
    return str(row.get("path") or "").strip()


def score_resolution(
    task_root: Path,
    *,
    pass_threshold: float,
    min_source_count: int,
    min_kind_count: int,
) -> dict[str, Any]:
    task_root = task_root.expanduser().resolve()
    policy_ir = read_json(task_root / "policy_ir.json")
    source_spec = read_json(task_root / "resource_prior_sources.json")
    resolution_report = read_json(task_root / "resource_prior_source_resolution.json")
    requirements = source_requirements(policy_ir)
    requirement_ids = [requirement_id(row, index) for index, row in enumerate(requirements, start=1)]
    required_ids = [
        requirement_id(row, index)
        for index, row in enumerate(requirements, start=1)
        if bool(row.get("required_before_downstream"))
    ]
    sources = selected_sources(source_spec)
    source_requirement_ids = {
        str(row.get("requirement_id") or "").strip()
        for row in sources
        if str(row.get("requirement_id") or "").strip()
    }
    unresolved = []
    if isinstance(source_spec, dict) and isinstance(source_spec.get("unresolved_requirements"), list):
        unresolved.extend(row for row in source_spec["unresolved_requirements"] if isinstance(row, dict))
    if isinstance(resolution_report, dict) and isinstance(resolution_report.get("unresolved_requirements"), list):
        unresolved.extend(row for row in resolution_report["unresolved_requirements"] if isinstance(row, dict))
    unresolved_required = [
        row
        for row in unresolved
        if bool(row.get("required_before_downstream"))
    ]

    invalid_sources: list[str] = []
    forbidden_sources: list[str] = []
    metadata_missing: list[str] = []
    kinds: set[str] = set()
    for index, row in enumerate(sources, start=1):
        kind = str(row.get("kind") or "").strip()
        value = source_value(row)
        source_id = str(row.get("source_id") or f"source[{index}]")
        if kind:
            kinds.add(kind)
        if not kind or kind not in {"url", "local_path"}:
            invalid_sources.append(f"{source_id}: unsupported kind {kind or '<missing>'}")
        if not value:
            invalid_sources.append(f"{source_id}: missing url/path")
        if risky_fragments(value) or risky_fragments(source_id) or risky_fragments(str(row.get("title") or "")):
            forbidden_sources.append(f"{source_id}: forbidden fragment in source metadata")
        if kind == "url" and value and not valid_url(value):
            invalid_sources.append(f"{source_id}: invalid URL {value}")
        if kind == "local_path" and value and not local_source_exists(task_root, value):
            invalid_sources.append(f"{source_id}: local source does not exist or escapes task_root: {value}")
        if not str(row.get("requirement_id") or "").strip():
            metadata_missing.append(f"{source_id}: missing requirement_id")
        if not normalize_list(row.get("evidence_to_extract")):
            metadata_missing.append(f"{source_id}: missing evidence_to_extract")
        if not str(row.get("contamination_guard") or "").strip():
            metadata_missing.append(f"{source_id}: missing contamination_guard")

    required_missing = sorted(set(required_ids) - source_requirement_ids)
    checks = {
        "policy_source_requirements_present": bool(requirements),
        "source_spec_present": isinstance(source_spec, dict),
        "source_spec_contract": isinstance(source_spec, dict)
        and source_spec.get("contract_version") == SOURCE_SPEC_VERSION,
        "resolution_report_present": isinstance(resolution_report, dict),
        "resolution_report_contract": isinstance(resolution_report, dict)
        and resolution_report.get("contract_version") == RESOLUTION_VERSION,
        "pre_run_frozen": isinstance(source_spec, dict)
        and source_spec.get("pre_run_only") is True
        and source_spec.get("runtime_refresh_allowed") is False,
        "required_requirements_covered": not required_missing,
        "no_unresolved_required_requirements": not unresolved_required,
        "no_forbidden_sources": not forbidden_sources,
        "selected_sources_valid": not invalid_sources,
        "source_metadata_complete": not metadata_missing,
        "source_count_floor": len(sources) >= min_source_count,
        "source_kind_diversity": len(kinds) >= min_kind_count,
        "all_requirement_ids_known": source_requirement_ids.issubset(set(requirement_ids)),
    }
    score = sum(1 for value in checks.values() if value) / len(checks)
    missing_checks = [name for name, passed in checks.items() if not passed]
    mandatory_failed = [name for name in MANDATORY_CHECKS if not checks.get(name)]
    errors: list[str] = []
    if required_missing:
        errors.append("required source requirements missing candidates: " + ", ".join(required_missing))
    if unresolved_required:
        errors.append(
            "unresolved required source requirements: "
            + ", ".join(str(row.get("requirement_id") or row.get("role") or "<unknown>") for row in unresolved_required)
        )
    errors.extend(forbidden_sources)
    errors.extend(invalid_sources)
    if mandatory_failed:
        errors.append("mandatory checks failed: " + ", ".join(mandatory_failed))
    passed = not mandatory_failed and not errors and score >= pass_threshold
    return {
        "contract_version": QUALITY_VERSION,
        "status": "ok" if passed else "failed",
        "passed": passed,
        "task_root": str(task_root),
        "score": round(score, 4),
        "pass_threshold": pass_threshold,
        "checks": checks,
        "missing_checks": missing_checks,
        "mandatory_failed_checks": mandatory_failed,
        "source_requirement_count": len(requirements),
        "required_source_requirement_count": len(required_ids),
        "selected_source_count": len(sources),
        "selected_source_kinds": sorted(kinds),
        "covered_requirement_ids": sorted(source_requirement_ids),
        "required_missing_requirement_ids": required_missing,
        "unresolved_required_requirements": unresolved_required,
        "invalid_sources": invalid_sources,
        "forbidden_sources": forbidden_sources,
        "metadata_missing": metadata_missing,
        "errors": errors,
        "claim_boundary": "This gate checks pre-run source resolution quality only, not source truth or endpoint effectiveness.",
    }


def main(argv: list[str]) -> int:
    args = parse_args(argv[1:])
    payload = score_resolution(
        args.task_root,
        pass_threshold=args.pass_threshold,
        min_source_count=args.min_source_count,
        min_kind_count=args.min_kind_count,
    )
    if args.output:
        output = args.output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        payload["output"] = str(output)
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
