#!/usr/bin/env python3
"""Evaluate whether a frozen EGAB resource-prior package is experiment-ready."""

from __future__ import annotations

import argparse
import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any


QUALITY_VERSION = "egab.resource_prior_quality.v1"
REQUIRED_FILES = [
    "EGAB_AGENT_BRIEF.md",
    "policy_ir.json",
    "resource_manifest.json",
    "resource_index.jsonl",
    "resource_index.sqlite",
    "query_resource_index.py",
    "RESOURCE_PRIOR_GUIDE.md",
    "allowed_resource_contract.md",
    "contamination_precheck.json",
    "resource_prior_download_manifest.json",
    "resource_prior_facts.json",
    "resource_prior_facts.md",
    "resource_prior_playbook.json",
    "resource_prior_playbook.md",
    "task_execution_contract.json",
    "execution_contracts.json",
    "artifact_hashes.json",
]
MANDATORY_CHECKS = [
    "required_files_present",
    "manifest_contract",
    "pre_run_frozen",
    "hashes_match",
    "contamination_clean",
    "sqlite_queryable",
    "query_tool_works",
    "facts_contract",
    "facts_pre_run_frozen",
    "source_facts_indexed",
    "source_requirement_content_fact_coverage",
    "playbook_contract",
    "playbook_indexed",
    "metric_priority_policy_present",
    "trajectory_control_present",
    "playbook_metric_priority_present",
    "playbook_trajectory_control_present",
    "task_execution_contract_file_present",
    "task_execution_contract_indexed",
    "playbook_task_execution_contract_present",
    "metric_contract_fact_present",
    "output_contract_fact_present",
]

META_FACT_TYPES = {
    "source_requirement_contract",
    "resource_provenance",
    "task_profile_contract",
}
META_SOURCE_PATHS = {
    "policy_ir.json",
    "task_context.json",
    "resource_prior_download_manifest.json",
}


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package_or_task_root", type=Path)
    parser.add_argument("--pass-threshold", type=float, default=0.85)
    parser.add_argument("--min-resource-count", type=int, default=5)
    parser.add_argument("--require-downloaded-source", action="store_true")
    parser.add_argument("--output", type=Path, help="Optional JSON output path.")
    return parser.parse_args(argv)


def package_root(path: Path) -> Path:
    path = path.expanduser().resolve()
    nested = path / "resource_prior"
    return nested if nested.is_dir() else path


def read_json(path: Path) -> Any:
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return None


def sha256_file(path: Path) -> str:
    import hashlib

    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return "sha256:" + hasher.hexdigest()


def sqlite_stats(index_path: Path) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    if not index_path.is_file():
        return {"resource_count": 0, "by_type": {}, "route_families": []}, ["missing resource_index.sqlite"]
    try:
        connection = sqlite3.connect(index_path)
        connection.row_factory = sqlite3.Row
        count = int(connection.execute("SELECT COUNT(*) FROM resources").fetchone()[0])
        by_type = {
            str(row["resource_type"]): int(row["count"])
            for row in connection.execute("SELECT resource_type, COUNT(*) AS count FROM resources GROUP BY resource_type")
        }
        route_families = [
            str(row["route_family"])
            for row in connection.execute(
                "SELECT DISTINCT route_family FROM resources WHERE route_family != '' ORDER BY route_family"
            )
        ]
        return {"resource_count": count, "by_type": by_type, "route_families": route_families}, errors
    except Exception as exc:
        return {"resource_count": 0, "by_type": {}, "route_families": []}, [str(exc)]
    finally:
        try:
            connection.close()
        except Exception:
            pass


def query_tool_works(root: Path) -> tuple[bool, str]:
    tool = root / "query_resource_index.py"
    if not tool.is_file():
        return False, "missing query_resource_index.py"
    result = subprocess.run(
        [sys.executable, str(tool), "stats"],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=15,
    )
    if result.returncode != 0:
        return False, result.stderr.strip() or result.stdout.strip()
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        return False, "query_resource_index.py stats did not return JSON"
    if not isinstance(payload, dict) or int(payload.get("resource_count") or 0) <= 0:
        return False, "query_resource_index.py stats reported no resources"
    return True, ""


def hash_errors(root: Path, hashes: Any) -> list[str]:
    if not isinstance(hashes, dict):
        return ["artifact_hashes.json is missing or invalid"]
    file_hashes = hashes.get("file_hashes")
    if not isinstance(file_hashes, dict):
        return ["artifact_hashes.json lacks file_hashes"]
    errors: list[str] = []
    for name in REQUIRED_FILES:
        if name == "artifact_hashes.json":
            continue
        path = root / name
        expected = file_hashes.get(name)
        if not expected:
            errors.append(f"missing hash for {name}")
            continue
        if not path.is_file():
            errors.append(f"missing file for hash check: {name}")
            continue
        actual = sha256_file(path)
        if actual != expected:
            errors.append(f"hash mismatch for {name}")
    return errors


def normalize_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def diagnostic_prior(policy_ir: Any) -> dict[str, Any]:
    if not isinstance(policy_ir, dict):
        return {}
    row = policy_ir.get("diagnostic_prior")
    return row if isinstance(row, dict) else {}


def metric_priority_policy(policy_ir: Any) -> dict[str, Any]:
    row = diagnostic_prior(policy_ir).get("metric_priority_policy")
    return row if isinstance(row, dict) else {}


def trajectory_control(policy_ir: Any) -> dict[str, Any]:
    row = diagnostic_prior(policy_ir).get("trajectory_control")
    return row if isinstance(row, dict) else {}


def valid_metric_priority_policy(policy_ir: Any) -> bool:
    row = metric_priority_policy(policy_ir)
    return (
        row.get("contract_version") == "egab.metric_priority_policy.v1"
        and bool(str(row.get("primary_metric") or "").strip())
        and bool(str(row.get("auxiliary_metric_policy") or "").strip())
        and bool(normalize_list(row.get("conflict_resolution_rules")))
        and bool(normalize_list(row.get("required_feedback_fields")))
    )


def valid_trajectory_control(policy_ir: Any) -> bool:
    row = trajectory_control(policy_ir)
    return (
        row.get("contract_version") == "egab.trajectory_control.v1"
        and bool(normalize_list(row.get("required_round_record_fields")))
        and bool(normalize_list(row.get("adherence_checks")))
        and bool(normalize_list(row.get("drift_conditions")))
        and bool(normalize_list(row.get("correction_actions")))
    )


def playbook_has_metric_priority(playbook: Any) -> bool:
    if not isinstance(playbook, dict):
        return False
    row = playbook.get("metric_priority_policy")
    startup = " ".join(json.dumps(item, ensure_ascii=False) for item in playbook.get("startup_sequence", []) if isinstance(item, dict)).lower()
    loop = " ".join(json.dumps(item, ensure_ascii=False) for item in playbook.get("round_loop", []) if isinstance(item, dict)).lower()
    return (
        isinstance(row, dict)
        and row.get("contract_version") == "egab.metric_priority_policy.v1"
        and "primary" in startup
        and "primary" in loop
        and "auxiliary" in loop
    )


def playbook_has_trajectory_control(playbook: Any) -> bool:
    if not isinstance(playbook, dict):
        return False
    row = playbook.get("trajectory_control")
    startup = " ".join(json.dumps(item, ensure_ascii=False) for item in playbook.get("startup_sequence", []) if isinstance(item, dict)).lower()
    loop = " ".join(json.dumps(item, ensure_ascii=False) for item in playbook.get("round_loop", []) if isinstance(item, dict)).lower()
    return (
        isinstance(row, dict)
        and row.get("contract_version") == "egab.trajectory_control.v1"
        and "trajectory" in startup
        and "trajectory" in loop
        and "drift" in loop
    )


def valid_task_execution_contract(contract: Any) -> bool:
    if not isinstance(contract, dict):
        return False
    if contract.get("contract_version") != "egab.task_execution_contract.v1":
        return False
    if contract.get("status") == "empty":
        return True
    return (
        contract.get("status") == "ok"
        and isinstance(contract.get("indexing_contracts"), list)
        and isinstance(contract.get("field_preservation_contracts"), list)
        and isinstance(contract.get("forbidden_field_contracts"), list)
        and isinstance(contract.get("output_contracts"), list)
        and isinstance(contract.get("valid_value_contracts"), list)
        and isinstance(contract.get("forbidden_drift"), list)
    )


def playbook_has_task_execution_contract(playbook: Any) -> bool:
    if not isinstance(playbook, dict):
        return False
    contract = playbook.get("task_execution_contract")
    startup = " ".join(json.dumps(item, ensure_ascii=False) for item in playbook.get("startup_sequence", []) if isinstance(item, dict)).lower()
    return (
        isinstance(contract, dict)
        and contract.get("contract_version") == "egab.task_execution_contract.v1"
        and ("task_execution_contract" in startup or "index basis" in startup)
    )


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


def is_source_content_fact(row: dict[str, Any]) -> bool:
    fact_type = str(row.get("fact_type") or "")
    source_path = str(row.get("source_path") or "")
    if fact_type in META_FACT_TYPES:
        return False
    if source_path in META_SOURCE_PATHS:
        return False
    return bool(source_path)


def fact_stats(facts_payload: Any, policy_ir: Any) -> dict[str, Any]:
    facts = facts_payload.get("facts") if isinstance(facts_payload, dict) else []
    facts = [row for row in facts if isinstance(row, dict)] if isinstance(facts, list) else []
    by_type: dict[str, int] = {}
    covered_requirements: set[str] = set()
    content_by_type: dict[str, int] = {}
    content_covered_requirements: set[str] = set()
    orphan_source_fact_count = 0
    for row in facts:
        fact_type = str(row.get("fact_type") or "")
        if fact_type:
            by_type[fact_type] = by_type.get(fact_type, 0) + 1
        requirement_id = str(row.get("requirement_id") or "")
        if requirement_id:
            covered_requirements.add(requirement_id)
        if is_source_content_fact(row):
            if fact_type:
                content_by_type[fact_type] = content_by_type.get(fact_type, 0) + 1
            if requirement_id:
                content_covered_requirements.add(requirement_id)
            else:
                orphan_source_fact_count += 1
    required_requirements = [
        str(row.get("requirement_id") or "")
        for row in source_requirements(policy_ir)
        if bool(row.get("required_before_downstream")) and str(row.get("requirement_id") or "")
    ]
    missing_requirements = sorted(set(required_requirements) - covered_requirements)
    content_missing_requirements = sorted(set(required_requirements) - content_covered_requirements)
    task_context = policy_ir.get("task_context") if isinstance(policy_ir, dict) and isinstance(policy_ir.get("task_context"), dict) else {}
    task_profile = policy_ir.get("task_profile") if isinstance(policy_ir, dict) and isinstance(policy_ir.get("task_profile"), dict) else {}
    metric_expected = bool(task_context.get("metric") or task_context.get("success_rule") or task_profile.get("metric_direction"))
    output_terms = " ".join(
        [
            " ".join(normalize_list(task_profile.get("output_contract_hints"))),
            " ".join(
                " ".join(normalize_list(row.get("evidence_to_extract")))
                + " "
                + str(row.get("role") or "")
                + " "
                + str(row.get("query_seed") or "")
                for row in source_requirements(policy_ir)
            ),
        ]
    ).lower()
    output_expected = any(term in output_terms for term in ["output", "submission", "prediction", "format", "schema", "parser"])
    baseline_expected = any(term in output_terms for term in ["baseline", "starter", "reference implementation", "run command"])
    return {
        "fact_count": len(facts),
        "fact_types": by_type,
        "source_content_fact_count": sum(content_by_type.values()),
        "source_content_fact_types": content_by_type,
        "required_requirement_ids": sorted(required_requirements),
        "covered_requirement_ids": sorted(covered_requirements),
        "missing_requirement_ids": missing_requirements,
        "content_covered_requirement_ids": sorted(content_covered_requirements),
        "content_missing_requirement_ids": content_missing_requirements,
        "orphan_source_fact_count": orphan_source_fact_count,
        "metric_expected": metric_expected,
        "output_expected": output_expected,
        "baseline_expected": baseline_expected,
    }


def score_package(
    package_or_task_root: Path,
    *,
    pass_threshold: float,
    min_resource_count: int,
    require_downloaded_source: bool,
) -> dict[str, Any]:
    root = package_root(package_or_task_root)
    errors: list[str] = []
    warnings: list[str] = []
    manifest = read_json(root / "resource_manifest.json")
    precheck = read_json(root / "contamination_precheck.json")
    hashes = read_json(root / "artifact_hashes.json")
    download_manifest = read_json(root / "resource_prior_download_manifest.json")
    execution_contracts = read_json(root / "execution_contracts.json")
    task_execution_contract = read_json(root / "task_execution_contract.json")
    playbook = read_json(root / "resource_prior_playbook.json")
    policy_ir = read_json(root / "policy_ir.json")
    facts_payload = read_json(root / "resource_prior_facts.json")
    facts = fact_stats(facts_payload, policy_ir)
    stats, sqlite_errors = sqlite_stats(root / "resource_index.sqlite")
    if sqlite_errors:
        errors.extend(sqlite_errors)
    query_ok, query_error = query_tool_works(root)
    if query_error:
        errors.append(query_error)
    hash_check_errors = hash_errors(root, hashes)
    if hash_check_errors:
        errors.extend(hash_check_errors)

    present_files = [name for name in REQUIRED_FILES if (root / name).is_file()]
    missing_files = sorted(set(REQUIRED_FILES) - set(present_files))
    by_type = stats["by_type"]
    collected_count = 0
    if isinstance(download_manifest, dict):
        try:
            collected_count = int(download_manifest.get("collected_count") or 0)
        except (TypeError, ValueError):
            collected_count = 0
    if require_downloaded_source and collected_count <= 0:
        errors.append("--require-downloaded-source set but no collected sources are recorded")

    checks = {
        "required_files_present": not missing_files,
        "manifest_contract": isinstance(manifest, dict) and manifest.get("contract_version") == "egab.resource_prior.v1",
        "pre_run_frozen": isinstance(manifest, dict)
        and manifest.get("pre_run_only") is True
        and manifest.get("runtime_refresh_allowed") is False
        and manifest.get("dynamic_egab_calls_allowed") is False,
        "hashes_match": not hash_check_errors,
        "contamination_clean": isinstance(precheck, dict) and precheck.get("status") == "ok",
        "sqlite_queryable": not sqlite_errors and stats["resource_count"] > 0,
        "query_tool_works": query_ok,
        "resource_count_floor": stats["resource_count"] >= min_resource_count,
        "task_contract_present": by_type.get("task_contract", 0) > 0,
        "route_policy_present": by_type.get("route_policy", 0) > 0,
        "evidence_or_source_present": sum(
            by_type.get(name, 0)
            for name in ["evidence_card", "retrieval_candidate", "nonpaper_source", "local_document", "downloaded_source"]
        )
        > 0,
        "download_manifest_present": isinstance(download_manifest, dict)
        and download_manifest.get("contract_version") == "egab.resource_prior_sources.v1",
        "downloaded_source_present": collected_count > 0 or not require_downloaded_source,
        "claim_boundary_present": by_type.get("claim_boundary", 0) > 0,
        "route_portfolio_present": isinstance(manifest, dict)
        and isinstance(manifest.get("route_portfolio"), list)
        and len(manifest.get("route_portfolio") or []) > 0,
        "execution_contracts_present": isinstance(execution_contracts, dict)
        and execution_contracts.get("contract_version") == "egab.execution_contract_bundle.v1",
        "execution_contracts_indexed": by_type.get("execution_contract", 0) > 0
        or not isinstance(execution_contracts, dict)
        or int(execution_contracts.get("route_count") or 0) == 0,
        "task_execution_contract_file_present": valid_task_execution_contract(task_execution_contract),
        "task_execution_contract_indexed": by_type.get("task_execution_contract", 0) > 0,
        "diagnostic_prior_present": by_type.get("diagnostic_prior", 0) > 0,
        "failure_modes_indexed": by_type.get("failure_mode", 0) > 0,
        "validation_gates_indexed": by_type.get("validation_gate", 0) > 0,
        "action_templates_indexed": by_type.get("action_template", 0) > 0,
        "source_requirements_indexed": by_type.get("source_requirement", 0) > 0,
        "source_facts_indexed": by_type.get("source_fact", 0) > 0 or by_type.get("resource_prior_facts", 0) > 0,
        "playbook_contract": isinstance(playbook, dict)
        and playbook.get("contract_version") == "egab.resource_prior_playbook.v1"
        and playbook.get("pre_run_only") is True
        and playbook.get("runtime_refresh_allowed") is False
        and isinstance(playbook.get("startup_sequence"), list)
        and isinstance(playbook.get("round_loop"), list)
        and isinstance(playbook.get("query_plan"), list),
        "playbook_indexed": by_type.get("resource_prior_playbook", 0) > 0 and by_type.get("playbook_step", 0) > 0,
        "metric_priority_policy_present": valid_metric_priority_policy(policy_ir),
        "metric_priority_policy_indexed": by_type.get("metric_priority_policy", 0) > 0,
        "trajectory_control_present": valid_trajectory_control(policy_ir),
        "trajectory_control_indexed": by_type.get("trajectory_control", 0) > 0,
        "playbook_metric_priority_present": playbook_has_metric_priority(playbook),
        "playbook_trajectory_control_present": playbook_has_trajectory_control(playbook),
        "playbook_task_execution_contract_present": playbook_has_task_execution_contract(playbook),
        "facts_contract": isinstance(facts_payload, dict)
        and facts_payload.get("contract_version") == "egab.resource_prior_facts.v1"
        and isinstance(facts_payload.get("facts"), list),
        "facts_pre_run_frozen": isinstance(facts_payload, dict)
        and facts_payload.get("pre_run_only") is True
        and facts_payload.get("runtime_refresh_allowed") is False,
        "source_requirement_fact_coverage": not facts["missing_requirement_ids"],
        "source_requirement_content_fact_coverage": not facts["content_missing_requirement_ids"],
        "metric_contract_fact_present": not facts["metric_expected"] or facts["fact_types"].get("metric_contract", 0) > 0,
        "output_contract_fact_present": not facts["output_expected"] or facts["fact_types"].get("output_contract", 0) > 0,
        "baseline_contract_fact_present": not facts["baseline_expected"] or facts["fact_types"].get("baseline_contract", 0) > 0,
    }
    if missing_files:
        errors.append("missing required files: " + ", ".join(missing_files))
    if isinstance(precheck, dict) and precheck.get("warnings"):
        warnings.extend(str(item) for item in precheck.get("warnings", []))
    score = sum(1 for value in checks.values() if value) / len(checks)
    mandatory_failed = [name for name in MANDATORY_CHECKS if not checks.get(name)]
    missing_checks = [name for name, passed in checks.items() if not passed]
    passed = not mandatory_failed and not errors and score >= pass_threshold
    if mandatory_failed:
        errors.append("mandatory checks failed: " + ", ".join(mandatory_failed))
    return {
        "contract_version": QUALITY_VERSION,
        "status": "ok" if passed else "failed",
        "passed": passed,
        "package_root": str(root),
        "score": round(score, 4),
        "pass_threshold": pass_threshold,
        "checks": checks,
        "missing_checks": missing_checks,
        "mandatory_failed_checks": mandatory_failed,
        "min_resource_count": min_resource_count,
        "require_downloaded_source": require_downloaded_source,
        "resource_count": stats["resource_count"],
        "resource_types": by_type,
        "route_families": stats["route_families"],
        "downloaded_source_count": collected_count,
        "playbook_step_count": by_type.get("playbook_step", 0),
        "fact_count": facts["fact_count"],
        "fact_types": facts["fact_types"],
        "source_content_fact_count": facts["source_content_fact_count"],
        "source_content_fact_types": facts["source_content_fact_types"],
        "required_requirement_ids": facts["required_requirement_ids"],
        "covered_requirement_ids": facts["covered_requirement_ids"],
        "missing_requirement_ids": facts["missing_requirement_ids"],
        "content_covered_requirement_ids": facts["content_covered_requirement_ids"],
        "content_missing_requirement_ids": facts["content_missing_requirement_ids"],
        "orphan_source_fact_count": facts["orphan_source_fact_count"],
        "missing_files": missing_files,
        "errors": errors,
        "warnings": warnings,
        "claim_boundary": "This quality gate checks pre-run package readiness, not endpoint effectiveness.",
    }


def main(argv: list[str]) -> int:
    args = parse_args(argv[1:])
    payload = score_package(
        args.package_or_task_root,
        pass_threshold=args.pass_threshold,
        min_resource_count=args.min_resource_count,
        require_downloaded_source=args.require_downloaded_source,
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
