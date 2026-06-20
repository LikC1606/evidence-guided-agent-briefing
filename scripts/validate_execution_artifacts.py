#!/usr/bin/env python3
"""Validate downstream artifacts against EGAB route execution contracts."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any


REPORT_VERSION = "egab.execution_artifacts_report.v1"
POLICY_IR_VERSION = "egab.policy_ir.v1"
ROUTE_EXECUTION_CONTRACT_VERSION = "egab.route_execution_contract.v1"
MODEL_BACKED_MODE = "model_backed_reasoning"
MODEL_CONFIG_KEYS = {"model", "model_name", "backend", "provider", "engine", "checkpoint"}
RAW_OUTPUT_KEYS = {"output", "response", "completion", "content", "text", "model_output"}
RAW_INPUT_KEYS = {"prompt", "input", "messages", "case_id", "record_id"}
HEURISTIC_DOWNGRADE_TERMS = [
    "deterministic heuristic",
    "regex",
    "regular expression",
    "keyword",
    "rule-based",
    "rule based",
    "manual score",
    "hand-coded",
    "hand coded",
    "no model call",
]


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy-ir", type=Path, required=True)
    parser.add_argument("--run-root", type=Path, required=True)
    parser.add_argument("--route-id", help="Validate one route. Defaults to the primary ranked route.")
    parser.add_argument("--all-routes", action="store_true", help="Validate every route cluster with an execution contract.")
    parser.add_argument("--output", type=Path)
    return parser.parse_args(argv)


def read_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def normalize_strings(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def rank_key(route: dict[str, Any], index: int) -> tuple[float, int]:
    value = route.get("rank", route.get("priority"))
    if isinstance(value, int | float):
        return float(value), index
    return float("inf"), index


def route_clusters(policy_ir: Any) -> list[dict[str, Any]]:
    if not isinstance(policy_ir, dict):
        return []
    clusters = policy_ir.get("route_clusters")
    if not isinstance(clusters, list):
        return []
    rows = [row for row in clusters if isinstance(row, dict)]
    return [row for _, row in sorted(enumerate(rows), key=lambda item: rank_key(item[1], item[0]))]


def selected_routes(policy_ir: Any, *, route_id: str | None, all_routes: bool) -> list[dict[str, Any]]:
    rows = [row for row in route_clusters(policy_ir) if isinstance(row.get("execution_contract"), dict)]
    if route_id:
        return [
            row
            for row in rows
            if str(row.get("route_id") or "").strip() == route_id
            or str(row.get("family") or "").strip() == route_id
        ]
    if all_routes:
        return rows
    return rows[:1]


def manifest_entries(run_root: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for name in ("execution_artifacts_manifest.json", "changed_files_manifest.json", "artifact_manifest.json"):
        payload = read_json(run_root / name)
        if not isinstance(payload, dict):
            continue
        artifacts = payload.get("artifacts") or payload.get("files") or payload.get("entries") or []
        if isinstance(artifacts, list):
            entries.extend(item for item in artifacts if isinstance(item, dict))
    return entries


def manifest_match(required: str, entries: list[dict[str, Any]]) -> bool:
    lowered = required.lower()
    for entry in entries:
        fields = [
            entry.get("name"),
            entry.get("type"),
            entry.get("artifact_type"),
            entry.get("path"),
            entry.get("relative_path"),
        ]
        values = [str(value).strip().lower() for value in fields if str(value or "").strip()]
        if lowered in values:
            return True
        if any(Path(value).name == lowered for value in values):
            return True
    return False


def artifact_present(run_root: Path, required: str, entries: list[dict[str, Any]]) -> bool:
    required = required.strip()
    if not required:
        return False
    if (run_root / required).is_file():
        return True
    if manifest_match(required, entries):
        return True
    lowered = required.lower()
    if lowered == "prediction_or_result_file":
        patterns = ["*prediction*.jsonl", "*prediction*.json", "*result*.json", "*summary*.json"]
        return any(path.is_file() for pattern in patterns for path in run_root.rglob(pattern))
    return any(path.is_file() and path.name.lower() == lowered for path in run_root.rglob("*"))


def validate_model_config(run_root: Path) -> tuple[bool, str]:
    payload = read_json(run_root / "model_config.json")
    if not isinstance(payload, dict):
        return False, "model_config.json must be a JSON object"
    if not any(str(payload.get(key) or "").strip() for key in MODEL_CONFIG_KEYS):
        return False, "model_config.json must identify model/backend/provider/checkpoint"
    return True, ""


def validate_raw_outputs(run_root: Path) -> tuple[bool, str]:
    path = run_root / "raw_model_outputs.jsonl"
    if not path.is_file():
        return False, "raw_model_outputs.jsonl missing"
    seen = 0
    valid = 0
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            seen += 1
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                return False, "raw_model_outputs.jsonl contains non-JSON line"
            if not isinstance(payload, dict):
                return False, "raw_model_outputs.jsonl entries must be JSON objects"
            if any(key in payload for key in RAW_OUTPUT_KEYS) and any(key in payload for key in RAW_INPUT_KEYS):
                valid += 1
    if seen <= 0:
        return False, "raw_model_outputs.jsonl has no records"
    if valid <= 0:
        return False, "raw_model_outputs.jsonl lacks input/output fields"
    return True, ""


def validate_parse_report(run_root: Path) -> tuple[bool, str]:
    payload = read_json(run_root / "parse_report.json")
    if not isinstance(payload, dict):
        return False, "parse_report.json must be a JSON object"
    status = str(payload.get("status") or "").strip().lower()
    if status in {"failed", "error", "invalid"}:
        return False, "parse_report.json reports failed status"
    parsed = payload.get("parsed_count", payload.get("records_parsed", payload.get("valid_records")))
    if parsed is not None:
        try:
            if int(parsed) <= 0:
                return False, "parse_report.json reports zero parsed records"
        except (TypeError, ValueError):
            return False, "parse_report.json parsed count must be numeric"
    elif status not in {"ok", "passed", "success"}:
        return False, "parse_report.json must declare ok status or parsed record count"
    return True, ""


def valid_downgrade_record(run_root: Path, required_fields: list[str]) -> tuple[bool, str]:
    payload = read_json(run_root / "downgrade_record.json")
    if not isinstance(payload, dict):
        return False, "downgrade_record.json missing"
    missing = [field for field in required_fields if not str(payload.get(field) or "").strip()]
    if missing:
        return False, "downgrade_record.json missing fields: " + ", ".join(missing)
    return True, ""


def scan_heuristic_terms(run_root: Path) -> list[str]:
    matches: list[str] = []
    allowed_suffixes = {".py", ".md", ".txt", ".json", ".jsonl", ".yaml", ".yml"}
    skip_names = {"policy_ir.json", "agent_brief.md", "EGAB_AGENT_BRIEF.md", "raw_model_outputs.jsonl"}
    pattern = re.compile("|".join(re.escape(term) for term in HEURISTIC_DOWNGRADE_TERMS), re.IGNORECASE)
    for path in run_root.rglob("*"):
        if not path.is_file() or path.name in skip_names or path.suffix.lower() not in allowed_suffixes:
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")[:512_000]
        except OSError:
            continue
        if pattern.search(text):
            matches.append(str(path.relative_to(run_root)))
    return sorted(matches)


def validate_route(route: dict[str, Any], run_root: Path) -> dict[str, Any]:
    contract = route.get("execution_contract") if isinstance(route.get("execution_contract"), dict) else {}
    route_id = str(route.get("route_id") or route.get("family") or "unknown")
    errors: list[str] = []
    warnings: list[str] = []
    entries = manifest_entries(run_root)
    if contract.get("contract_version") != ROUTE_EXECUTION_CONTRACT_VERSION:
        errors.append(f"{route_id}: execution_contract contract_version must be {ROUTE_EXECUTION_CONTRACT_VERSION}")
    mode = str(contract.get("required_execution_mode") or "").strip()
    required = normalize_strings(contract.get("required_artifacts"))
    missing = [artifact for artifact in required if not artifact_present(run_root, artifact, entries)]
    if missing:
        errors.append(f"{route_id}: missing required execution artifacts: {', '.join(missing)}")

    model_checks: dict[str, bool | str] = {}
    if mode == MODEL_BACKED_MODE:
        for name, checker in [
            ("model_config_valid", validate_model_config),
            ("raw_model_outputs_valid", validate_raw_outputs),
            ("parse_report_valid", validate_parse_report),
        ]:
            ok, reason = checker(run_root)
            model_checks[name] = ok
            if reason:
                model_checks[f"{name}_reason"] = reason
            if not ok:
                errors.append(f"{route_id}: {reason}")

    downgrade = contract.get("downgrade_policy") if isinstance(contract.get("downgrade_policy"), dict) else {}
    required_fields = normalize_strings(downgrade.get("required_record_fields"))
    downgrade_ok, downgrade_reason = valid_downgrade_record(run_root, required_fields)
    heuristic_matches = scan_heuristic_terms(run_root) if mode == MODEL_BACKED_MODE else []
    silent_downgrade = bool(missing and heuristic_matches and not downgrade_ok)
    if silent_downgrade:
        errors.append(
            f"{route_id}: model-backed route appears downgraded to heuristic/keyword/regex execution without a valid downgrade_record.json"
        )
    elif heuristic_matches and not missing:
        warnings.append("heuristic terms appeared in implementation files, but required model-backed artifacts are present")

    checks = {
        "route_execution_contract_present": bool(contract),
        "required_artifacts_present": not missing,
        "silent_downgrade_absent": not silent_downgrade,
        "downgrade_record_valid": downgrade_ok,
        **model_checks,
    }
    return {
        "route_id": route_id,
        "family": str(route.get("family") or ""),
        "required_execution_mode": mode,
        "required_artifacts": required,
        "missing_artifacts": missing,
        "heuristic_downgrade_files": heuristic_matches,
        "downgrade_record_reason": "" if downgrade_ok else downgrade_reason,
        "checks": checks,
        "status": "ok" if not errors else "failed",
        "errors": errors,
        "warnings": warnings,
    }


def validate(policy_ir_path: Path, run_root: Path, *, route_id: str | None, all_routes: bool) -> dict[str, Any]:
    errors: list[str] = []
    policy_ir = read_json(policy_ir_path)
    if not isinstance(policy_ir, dict):
        errors.append(f"policy_ir must be JSON object: {policy_ir_path}")
        return {
            "contract_version": REPORT_VERSION,
            "status": "failed",
            "policy_ir": str(policy_ir_path),
            "run_root": str(run_root),
            "route_reports": [],
            "checks": {},
            "errors": errors,
        }
    if policy_ir.get("contract_version") not in {POLICY_IR_VERSION, None}:
        errors.append(f"policy_ir contract_version should be {POLICY_IR_VERSION}")
    if not run_root.is_dir():
        errors.append(f"run_root not found: {run_root}")
    routes = selected_routes(policy_ir, route_id=route_id, all_routes=all_routes)
    if not routes:
        errors.append("no route with execution_contract selected")
    reports = [validate_route(route, run_root) for route in routes] if run_root.is_dir() else []
    route_errors = [error for report in reports for error in report["errors"]]
    errors.extend(route_errors)
    aggregate_checks = {
        "selected_route_count": len(routes),
        "all_selected_routes_ok": bool(reports) and all(report["status"] == "ok" for report in reports),
        "any_silent_downgrade": any(not report["checks"].get("silent_downgrade_absent") for report in reports),
        "all_required_artifacts_present": bool(reports) and all(report["checks"].get("required_artifacts_present") for report in reports),
    }
    return {
        "contract_version": REPORT_VERSION,
        "status": "ok" if not errors else "failed",
        "policy_ir": str(policy_ir_path),
        "run_root": str(run_root),
        "route_reports": reports,
        "checks": aggregate_checks,
        "errors": errors,
        "claim_boundary": "This validates route execution evidence, not endpoint superiority.",
    }


def main(argv: list[str]) -> int:
    args = parse_args(argv[1:])
    payload = validate(
        args.policy_ir.expanduser().resolve(),
        args.run_root.expanduser().resolve(),
        route_id=args.route_id,
        all_routes=args.all_routes,
    )
    if args.output:
        output = args.output.expanduser().resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
