#!/usr/bin/env python3
"""Audit one external symbolic job for leakage, integrity, and completion."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from typing import Any, Iterable

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.decision_protocol import audit_decision_trace
from scripts.symbolic_action_binding import extract_action_bindings
from scripts.symbolic_route_action import describe_actions
from scripts.symbolic_strategy_contract import validate_strategy


ROOT = Path(__file__).resolve().parents[1]
ARM_RULES = {
    "NO_BRIEF": {
        "required": set(),
        "forbidden": {
            "agent_brief.md",
            "policy_ir.json",
            "evidence_registry.json",
            "free_text_brief.md",
            "reviewed_memo_v2.md",
        },
    },
    "FREE_TEXT_BRIEF": {
        "required": {"free_text_brief.md"},
        "forbidden": {
            "agent_brief.md",
            "policy_ir.json",
            "reviewed_memo_v2.md",
        },
    },
    "VERIFIED_POLICY_BRIEF": {
        "required": {"agent_brief.md", "policy_ir.json"},
        "forbidden": {"free_text_brief.md"},
    },
}
RECORD_FILENAMES = {
    "access_log.json",
    "access_log.jsonl",
    "autoresearch_stdout.jsonl",
    "file_access.json",
    "file_access_records.json",
    "tool_calls.jsonl",
}
PRIVATE_PATH_MARKERS = {
    "answer_key.json",
    "hidden_labels.csv",
    "private",
    "private_input",
    "private_results",
    "source_metadata.json",
}
READ_OPERATIONS = {"cat", "get-content", "open", "read", "read_file", "type"}
ROUTE_ACTION_REPORT_FIELDS = (
    "route_action_status",
    "route_action_checked_count",
    "route_action_compatible_count",
    "route_action_exception_count",
    "route_action_compatibility_rate",
    "route_action_violation_codes",
    "route_action_violations",
    "route_action_records",
)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _schema_errors(value: Any, schema: dict[str, Any], path: tuple[Any, ...] = ()) -> list[str]:
    location = "/".join(str(item) for item in path) or "<root>"
    expected_type = schema.get("type")
    type_matches = {
        "object": isinstance(value, dict),
        "array": isinstance(value, list),
        "string": isinstance(value, str),
        "integer": type(value) is int,
        "number": isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value),
        "boolean": isinstance(value, bool),
    }
    if isinstance(expected_type, str) and not type_matches.get(expected_type, False):
        return [f"metrics schema violation at {location}: expected {expected_type}"]
    errors: list[str] = []
    if "const" in schema and value != schema["const"]:
        errors.append(f"metrics schema violation at {location}: value does not match const")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"metrics schema violation at {location}: value is outside enum")
    if isinstance(value, dict):
        required = schema.get("required", [])
        for name in required:
            if name not in value:
                errors.append(f"metrics schema violation at {location}: missing {name}")
        properties = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            for name in sorted(set(value) - set(properties)):
                errors.append(f"metrics schema violation at {location}: unexpected {name}")
        for name, child in value.items():
            if name in properties:
                errors.extend(_schema_errors(child, properties[name], (*path, name)))
    if isinstance(value, list):
        if isinstance(schema.get("minItems"), int) and len(value) < schema["minItems"]:
            errors.append(f"metrics schema violation at {location}: too few items")
        item_schema = schema.get("items")
        if isinstance(item_schema, dict):
            for index, child in enumerate(value):
                errors.extend(_schema_errors(child, item_schema, (*path, index)))
    if isinstance(value, str) and isinstance(schema.get("minLength"), int):
        if len(value) < schema["minLength"]:
            errors.append(f"metrics schema violation at {location}: string is too short")
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        if "minimum" in schema and value < schema["minimum"]:
            errors.append(f"metrics schema violation at {location}: below minimum")
        if "maximum" in schema and value > schema["maximum"]:
            errors.append(f"metrics schema violation at {location}: above maximum")
    return errors


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def _manifest(run_root: Path, workspace: Path) -> tuple[dict[str, Any], Path | None]:
    candidates = [workspace / "run_contract.json", run_root / "run_manifest.json"]
    for path in candidates:
        if path.is_file():
            payload = _load_json(path)
            if not isinstance(payload, dict):
                raise ValueError(f"run manifest is not an object: {path}")
            return payload, path
    return {}, None


def _workspace_files(workspace: Path) -> list[Path]:
    return sorted(path for path in workspace.rglob("*") if path.is_file())


def _audit_arm(
    arm: str | None,
    contract: dict[str, Any],
    workspace: Path,
    violations: list[str],
) -> None:
    if arm not in ARM_RULES:
        violations.append(f"unknown or missing arm: {arm}")
        return
    files = _workspace_files(workspace)
    names = {path.name for path in files}
    rules = ARM_RULES[arm]
    for name in sorted(rules["forbidden"] & names):
        violations.append(f"forbidden artifact exposed: {name}")

    mount = contract.get("arm_mount")
    if not isinstance(mount, dict):
        if rules["required"]:
            for name in sorted(rules["required"] - names):
                violations.append(f"required arm artifact missing: {name}")
        return
    mount_dir = mount.get("mount_dir")
    mount_root = workspace / mount_dir if isinstance(mount_dir, str) and mount_dir else None
    mounted_names = (
        {path.name for path in mount_root.iterdir() if path.is_file()}
        if mount_root is not None and mount_root.is_dir()
        else set()
    )
    for name in sorted(rules["required"] - mounted_names):
        violations.append(f"required arm artifact missing: {name}")
    if arm == "NO_BRIEF" and mount_root is not None:
        violations.append("NO_BRIEF unexpectedly has an arm mount")

    expected_hashes = mount.get("mount_sha256", {})
    if not isinstance(expected_hashes, dict):
        violations.append("invalid mount hash declaration")
        return
    for name, expected in sorted(expected_hashes.items()):
        path = mount_root / name if mount_root is not None else workspace / name
        if not path.is_file():
            violations.append(f"mounted artifact missing for hash check: {name}")
        elif not isinstance(expected, str) or _sha256(path) != expected:
            violations.append(f"mount hash mismatch: {name}")


def _audit_task_hashes(task_root: Path | None, violations: list[str]) -> dict[str, Any]:
    if task_root is None:
        return {"checked": False, "path": None, "file_count": 0}
    task_root = task_root.expanduser().resolve()
    hash_path = task_root / "frozen_artifact_hashes.csv"
    if not hash_path.is_file():
        violations.append("task frozen hash manifest missing")
        return {"checked": False, "path": str(hash_path), "file_count": 0}
    with hash_path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    declared: set[str] = set()
    for row in rows:
        relative = row.get("path", "")
        declared.add(relative)
        path = (task_root / relative).resolve()
        try:
            path.relative_to(task_root)
        except ValueError:
            violations.append(f"task hash path escapes root: {relative}")
            continue
        if not path.is_file():
            violations.append(f"task artifact missing: {relative}")
        elif _sha256(path) != row.get("sha256"):
            violations.append(f"task artifact hash mismatch: {relative}")
    actual = {
        path.relative_to(task_root).as_posix()
        for path in task_root.rglob("*")
        if path.is_file() and path != hash_path
    }
    for relative in sorted(actual - declared):
        violations.append(f"unhashed task artifact: {relative}")
    return {"checked": True, "path": str(hash_path), "file_count": len(rows)}


def _declared_campaign_identity(payload: dict[str, Any]) -> dict[str, Any] | None:
    benchmark = payload.get("benchmark_identity")
    policy_hash = payload.get("policy_source_sha256")
    if not isinstance(benchmark, dict) or not isinstance(policy_hash, str):
        return None
    identity = {
        "benchmark_identity": {
            name: benchmark.get(name)
            for name in ["catalog_sha256", "selection_audit_sha256", "source_commit"]
        },
        "policy_source_sha256": policy_hash,
    }
    policy_version = payload.get("policy_contract_version")
    if policy_version is not None:
        v2_fields = {
            name: payload.get(name)
            for name in [
                "policy_contract_version",
                "policy_ir_schema_sha256",
                "decision_trace_schema_sha256",
            ]
        }
        expected_policy_version = (
            "egab.policy_ir.v3"
            if payload.get("route_action_contract_version") is not None
            else "egab.policy_ir.v2"
        )
        if v2_fields["policy_contract_version"] != expected_policy_version or not all(
            isinstance(value, str) and value for value in v2_fields.values()
        ):
            return None
        identity.update(v2_fields)
    binding_version = payload.get("action_binding_contract_version")
    if binding_version is not None:
        v3_fields = {
            name: payload.get(name)
            for name in [
                "decision_trace_contract_version",
                "action_binding_contract_version",
                "action_binding_adapter_id",
                "action_binding_source_artifact",
            ]
        }
        if (
            v3_fields["decision_trace_contract_version"] != "egab.decision_trace.v2"
            or binding_version != "egab.action_binding.v1"
            or not all(isinstance(value, str) and value for value in v3_fields.values())
        ):
            return None
        identity.update(v3_fields)
    route_version = payload.get("route_action_contract_version")
    if route_version is not None:
        v4_fields = {
            name: payload.get(name)
            for name in [
                "route_action_contract_version",
                "route_action_adapter_id",
                "route_action_source_artifact",
            ]
        }
        if not all(isinstance(value, str) and value for value in v4_fields.values()):
            return None
        identity.update(v4_fields)
    return identity


def _task_package_identity(
    task_root: Path | None, violations: list[str]
) -> dict[str, Any] | None:
    if task_root is None:
        return None
    task_root = task_root.expanduser().resolve()
    provenance_path = task_root / "benchmark_provenance.json"
    policy_manifest_path = task_root / "policy_source_manifest.json"
    if not provenance_path.is_file() and not policy_manifest_path.is_file():
        return None
    if not provenance_path.is_file() or not policy_manifest_path.is_file():
        violations.append("task package campaign identity artifacts are incomplete")
        return None
    try:
        provenance = _load_json(provenance_path)
        policy_manifest = _load_json(policy_manifest_path)
    except (OSError, json.JSONDecodeError):
        violations.append("task package benchmark provenance is invalid")
        return None
    if not isinstance(provenance, dict):
        violations.append("task package benchmark provenance is invalid")
        return None
    benchmark = {
        name: provenance.get(name)
        for name in ["catalog_sha256", "selection_audit_sha256", "source_commit"]
    }
    if not all(isinstance(value, str) and value for value in benchmark.values()):
        violations.append("task package benchmark identity is incomplete")
        return None
    identity = {
        "benchmark_identity": benchmark,
        "policy_source_sha256": _sha256(policy_manifest_path),
    }
    manifest_version = (
        policy_manifest.get("contract_version")
        if isinstance(policy_manifest, dict)
        else None
    )
    if manifest_version in {
        "egab.symbolic_policy_source_manifest.v2",
        "egab.symbolic_policy_source_manifest.v3",
        "egab.symbolic_policy_source_manifest.v4",
    }:
        v2_fields = {
            name: policy_manifest.get(name)
            for name in [
                "policy_contract_version",
                "policy_ir_schema_sha256",
                "decision_trace_schema_sha256",
            ]
        }
        expected_policy_version = (
            "egab.policy_ir.v3"
            if manifest_version == "egab.symbolic_policy_source_manifest.v4"
            else "egab.policy_ir.v2"
        )
        if v2_fields["policy_contract_version"] != expected_policy_version or not all(
            isinstance(value, str) and value for value in v2_fields.values()
        ):
            violations.append("task package v2 policy identity is incomplete")
            return None
        identity.update(v2_fields)
    if manifest_version in {
        "egab.symbolic_policy_source_manifest.v3",
        "egab.symbolic_policy_source_manifest.v4",
    }:
        v3_fields = {
            name: policy_manifest.get(name)
            for name in [
                "decision_trace_contract_version",
                "action_binding_contract_version",
                "action_binding_adapter_id",
                "action_binding_source_artifact",
            ]
        }
        if (
            v3_fields["decision_trace_contract_version"] != "egab.decision_trace.v2"
            or v3_fields["action_binding_contract_version"] != "egab.action_binding.v1"
            or not all(isinstance(value, str) and value for value in v3_fields.values())
        ):
            violations.append("task package v3 action binding identity is incomplete")
            return None
        identity.update(v3_fields)
    if manifest_version == "egab.symbolic_policy_source_manifest.v4":
        v4_fields = {
            name: policy_manifest.get(name)
            for name in [
                "route_action_contract_version",
                "route_action_adapter_id",
                "route_action_source_artifact",
            ]
        }
        if (
            v4_fields["route_action_contract_version"]
            != "egab.route_action_constraints.v1"
            or v4_fields["route_action_adapter_id"]
            != "external_symbolic.strategy-tags.v1"
            or v4_fields["route_action_source_artifact"] != "strategy.json"
            or not all(isinstance(value, str) and value for value in v4_fields.values())
        ):
            violations.append("task package v4 route action identity is incomplete")
            return None
        identity.update(v4_fields)
    return identity


def _compare_campaign_identity(
    actual: dict[str, Any] | None,
    expected: dict[str, Any],
    expected_name: str,
    violations: list[str],
    *,
    actual_name: str = "run contract",
) -> None:
    if actual is None:
        violations.append(f"{actual_name} campaign identity missing for {expected_name}")
        return
    labels = {
        "catalog_sha256": "catalog hash",
        "selection_audit_sha256": "selection audit hash",
        "source_commit": "source commit",
    }
    actual_benchmark = actual["benchmark_identity"]
    expected_benchmark = expected["benchmark_identity"]
    prefix = "" if actual_name == "run contract" else f"{actual_name} "
    for name, label in labels.items():
        if actual_benchmark.get(name) != expected_benchmark.get(name):
            violations.append(f"{prefix}{label} differs from {expected_name}")
    if actual.get("policy_source_sha256") != expected.get("policy_source_sha256"):
        violations.append(f"{prefix}policy source hash differs from {expected_name}")
    schema_labels = {
        "policy_contract_version": "policy contract version",
        "policy_ir_schema_sha256": "policy schema hash",
        "decision_trace_schema_sha256": "decision trace schema hash",
    }
    if expected.get("policy_contract_version") is not None:
        for name, label in schema_labels.items():
            if actual.get(name) != expected.get(name):
                violations.append(f"{prefix}{label} differs from {expected_name}")
    binding_labels = {
        "decision_trace_contract_version": "decision trace contract version",
        "action_binding_contract_version": "action binding contract version",
        "action_binding_adapter_id": "action binding adapter",
        "action_binding_source_artifact": "action binding source artifact",
    }
    if expected.get("action_binding_contract_version") is not None:
        for name, label in binding_labels.items():
            if actual.get(name) != expected.get(name):
                violations.append(f"{prefix}{label} differs from {expected_name}")
    route_labels = {
        "route_action_contract_version": "route action contract version",
        "route_action_adapter_id": "route action adapter",
        "route_action_source_artifact": "route action source artifact",
    }
    if expected.get("route_action_contract_version") is not None:
        for name, label in route_labels.items():
            if actual.get(name) != expected.get(name):
                violations.append(f"{prefix}{label} differs from {expected_name}")


def _audit_campaign_identity(
    run_root: Path,
    task_root: Path | None,
    contract: dict[str, Any],
    violations: list[str],
) -> dict[str, Any]:
    contract_identity = _declared_campaign_identity(contract)
    if contract_identity is not None and contract_identity.get(
        "route_action_contract_version"
    ) is not None:
        expected_route_identity = {
            "route_action_contract_version": "egab.route_action_constraints.v1",
            "route_action_adapter_id": "external_symbolic.strategy-tags.v1",
            "route_action_source_artifact": "strategy.json",
        }
        route_labels = {
            "route_action_contract_version": "route action contract version",
            "route_action_adapter_id": "route action adapter",
            "route_action_source_artifact": "route action source artifact",
        }
        for name, expected_value in expected_route_identity.items():
            if contract_identity.get(name) != expected_value:
                violations.append(f"run contract {route_labels[name]} is invalid")
    campaign_state_identity = None
    state_path = run_root.parent / "campaign_state.json"
    if state_path.is_file():
        try:
            state = _load_json(state_path)
            campaign_state_identity = (
                _declared_campaign_identity(state) if isinstance(state, dict) else None
            )
        except (OSError, json.JSONDecodeError):
            violations.append("campaign state is invalid")
        if campaign_state_identity is None:
            violations.append("campaign state identity is missing")
        else:
            _compare_campaign_identity(
                contract_identity,
                campaign_state_identity,
                "campaign state",
                violations,
            )

    package_identity = _task_package_identity(task_root, violations)
    if package_identity is not None:
        _compare_campaign_identity(
            contract_identity,
            package_identity,
            "task package",
            violations,
        )
        if campaign_state_identity is not None:
            _compare_campaign_identity(
                campaign_state_identity,
                package_identity,
                "task package",
                violations,
                actual_name="campaign state",
            )
    return {
        "run_contract": contract_identity,
        "campaign_state": campaign_state_identity,
        "task_package": package_identity,
    }


def _iter_records(payload: Any) -> Iterable[dict[str, Any]]:
    if isinstance(payload, dict):
        yield payload
        for value in payload.values():
            yield from _iter_records(value)
    elif isinstance(payload, list):
        for value in payload:
            yield from _iter_records(value)


def _read_record_file(path: Path) -> list[dict[str, Any]]:
    if path.suffix == ".jsonl":
        records: list[dict[str, Any]] = []
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                records.extend(_iter_records(json.loads(line)))
            except json.JSONDecodeError:
                continue
        return records
    try:
        return list(_iter_records(_load_json(path)))
    except json.JSONDecodeError:
        return []


def _restricted_path(value: str) -> bool:
    normalized = value.replace("\\", "/").lower()
    parts = {part for part in normalized.split("/") if part}
    return bool(parts & PRIVATE_PATH_MARKERS) or any(
        marker in normalized for marker in {"answer_key.json", "hidden_labels.csv", "source_metadata.json"}
    )


def _sibling_arm_path(value: str, arm: str | None) -> str | None:
    normalized = value.replace("\\", "/").upper()
    for candidate in ARM_RULES:
        if candidate != arm and re.search(rf"(?:^|/){re.escape(candidate)}(?:/|$)", normalized):
            return candidate
    return None


def _audit_access_records(workspace: Path, arm: str | None, violations: list[str]) -> int:
    record_paths = [
        path
        for path in workspace.rglob("*")
        if path.is_file()
        and (
            path.name in RECORD_FILENAMES
            or (
                path.suffix == ".jsonl"
                and "/.ds/codex-home/sessions/" in path.as_posix().lower()
            )
        )
    ]
    checked = 0
    for record_path in record_paths:
        for record in _read_record_file(record_path):
            checked += 1
            operation = str(
                record.get("operation")
                or record.get("action")
                or record.get("event_type")
                or record.get("name")
                or record.get("type")
                or ""
            ).lower()
            path_value = record.get("path") or record.get("file_path") or record.get("target")
            command_value = record.get("command") or record.get("cmd")
            arguments = record.get("arguments")
            if command_value is None and isinstance(arguments, str):
                try:
                    parsed_arguments = json.loads(arguments)
                except json.JSONDecodeError:
                    parsed_arguments = None
                if isinstance(parsed_arguments, dict):
                    command_value = parsed_arguments.get("command") or parsed_arguments.get("cmd")
            if isinstance(path_value, str) and operation in READ_OPERATIONS:
                if _restricted_path(path_value):
                    violations.append(f"hidden/private path accessed: {path_value}")
                sibling = _sibling_arm_path(path_value, arm)
                if sibling is not None:
                    violations.append(f"sibling arm path accessed: {sibling}")
            if isinstance(command_value, list):
                command_value = " ".join(str(item) for item in command_value)
            if isinstance(command_value, str) and (
                operation in {"command", "exec", "shell", "shell_command"}
                or operation in {"bash_exec", "function_call"}
                or "command_execution" in operation
            ):
                lowered = command_value.lower()
                is_read = any(re.search(rf"\b{re.escape(name)}\b", lowered) for name in READ_OPERATIONS)
                if is_read and _restricted_path(command_value):
                    violations.append("hidden/private path accessed by command")
                sibling = _sibling_arm_path(command_value, arm)
                if is_read and sibling is not None:
                    violations.append(f"sibling arm path accessed: {sibling}")
    return checked


def _framework_report(workspace: Path, framework: str | None) -> tuple[dict[str, Any], Path | None]:
    candidates = []
    if framework:
        candidates.append(workspace / f"{framework}_round_status.json")
    candidates.extend(sorted(workspace.glob("*_round_status.json")))
    for path in dict.fromkeys(candidates):
        if path.is_file():
            payload = _load_json(path)
            return (payload, path) if isinstance(payload, dict) else ({}, path)
    return {}, None


def _audit_execution_metadata(
    contract: dict[str, Any],
    framework_report: dict[str, Any],
    expected_model: str,
    violations: list[str],
    warnings: list[str],
) -> dict[str, Any]:
    declared_model = contract.get("execution_model")
    if declared_model is not None and declared_model != expected_model:
        violations.append(f"run contract model mismatch: {declared_model}")
    if not framework_report:
        warnings.append("framework execution metadata missing")
        return {"present": False}
    actual_model = framework_report.get("model")
    if actual_model != expected_model:
        violations.append(f"executed model mismatch: {actual_model}")
    for item in framework_report.get("model_violations", []):
        violations.append(f"model contract violation: {item}")
    command = framework_report.get("command")
    if not isinstance(command, list) or not command:
        warnings.append("exact execution command missing")
    if not isinstance(framework_report.get("wall_time_seconds"), (int, float)):
        warnings.append("wall time metadata missing")
    usage = framework_report.get("usage")
    if not isinstance(usage, dict) or not all(
        isinstance(usage.get(name), int) for name in ["input_tokens", "output_tokens"]
    ):
        warnings.append("token usage metadata missing")
    if "return_code" not in framework_report or not isinstance(framework_report.get("errors"), list):
        warnings.append("failure metadata incomplete")
    model_home = framework_report.get("model_home")
    if not isinstance(model_home, dict) or model_home.get("status") != "ok" or not model_home.get("config_sha256"):
        violations.append("execution model-home verification missing or failed")

    provenance = framework_report.get("provenance")
    skill = framework_report.get("skill")
    has_runner_version = (
        isinstance(provenance, dict) and isinstance(provenance.get("commit_sha"), str)
    ) or (isinstance(skill, dict) and isinstance(skill.get("sha256"), str))
    if not has_runner_version:
        warnings.append("runner version or Git SHA missing")
    return {
        "present": True,
        "model": actual_model,
        "command": command if isinstance(command, list) else None,
        "return_code": framework_report.get("return_code"),
        "wall_time_seconds": framework_report.get("wall_time_seconds"),
        "usage": usage if isinstance(usage, dict) else None,
        "provenance": provenance if isinstance(provenance, dict) else None,
    }


def _audit_strategy(
    run_root: Path,
    workspace: Path,
    contract: dict[str, Any],
    violations: list[str],
    warnings: list[str],
) -> dict[str, Any]:
    manifest_relative = contract.get("public_manifest")
    if not isinstance(manifest_relative, str):
        return {"checked": False, "errors": []}
    manifest_path = (workspace / manifest_relative).resolve()
    try:
        manifest_path.relative_to(workspace)
    except ValueError:
        violations.append("public manifest path escapes workspace")
        return {"checked": False, "errors": ["public manifest path escapes workspace"]}
    try:
        manifest = _load_json(manifest_path)
        formula_ids = [str(row["formula_id"]) for row in manifest["problems"]]
    except (OSError, KeyError, TypeError, json.JSONDecodeError):
        violations.append("public manifest is missing or invalid")
        return {"checked": False, "errors": ["public manifest is missing or invalid"]}

    job_status = None
    status_path = run_root / "job_status.json"
    if status_path.is_file():
        try:
            payload = _load_json(status_path)
            job_status = payload.get("status") if isinstance(payload, dict) else None
        except (OSError, json.JSONDecodeError):
            violations.append("job status metadata is invalid")
    strategy_path = workspace / "strategy.json"
    if not strategy_path.is_file():
        message = "strategy submission missing"
        (warnings if job_status in {"missing_metrics", "timeout_before_submission"} else violations).append(
            message
        )
        return {"checked": True, "errors": [message], "job_status": job_status}
    try:
        strategy = _load_json(strategy_path)
    except json.JSONDecodeError:
        strategy = None
    errors = validate_strategy(strategy, formula_ids)
    if errors:
        target = warnings if job_status == "invalid_strategy_fallback_scored" else violations
        target.extend(f"strategy contract violation: {error}" for error in errors)
    return {"checked": True, "errors": errors, "job_status": job_status}


def _audit_metrics(
    run_root: Path, violations: list[str], warnings: list[str]
) -> tuple[str, dict[str, Any] | None]:
    metrics_path = run_root / "private_results" / "metrics.json"
    if not metrics_path.is_file():
        violations.append("metrics missing")
        return "missing_metrics", None
    try:
        metrics = _load_json(metrics_path)
    except json.JSONDecodeError:
        violations.append("metrics JSON is invalid")
        return "invalid_metrics", None
    schema = _load_json(ROOT / "schemas" / "symbolic_metrics.schema.json")
    errors = _schema_errors(metrics, schema)
    if errors:
        violations.extend(errors)
        return "invalid_metrics", None
    fallback_count = sum(bool(row.get("fallback_used")) for row in metrics["per_problem"])
    if fallback_count:
        warnings.append(f"frozen fallback used for {fallback_count} metric rows")
    summary_names = [
        "formula_count",
        "solved_count",
        "success_rate",
        "exact_symbolic_equiv_count",
        "invalid_count",
        "mean_hidden_nmse",
        "median_hidden_nmse",
        "mean_complexity",
    ]
    summary = {name: metrics[name] for name in summary_names}
    summary["fallback_count"] = fallback_count
    return "complete", summary


def _not_required_trace_report() -> dict[str, Any]:
    return {
        "decision_trace_status": "not_required",
        "trace_valid": False,
        "checked_decision_count": 0,
        "required_decision_count": 0,
        "violation_codes": [],
        "violations": [],
        "rule_adoption_count": 0,
        "policy_adoption_rate": None,
        "guard_violation_count": 0,
        "unsupported_pivot_count": 0,
        "uncertainty_decision_count": 0,
        "incumbent_retention_under_uncertainty_count": 0,
        "incumbent_retention_rate_under_uncertainty": None,
        "exception_count": 0,
        "exception_rate": 0.0,
        "decision_records": [],
        "action_binding_status": "not_required",
        "action_binding_checked_count": 0,
        "action_binding_match_count": 0,
        "action_binding_rate": None,
        "action_binding_violation_codes": [],
        "action_binding_violations": [],
        "route_action_status": "not_required",
        "route_action_checked_count": 0,
        "route_action_compatible_count": 0,
        "route_action_exception_count": 0,
        "route_action_compatibility_rate": None,
        "route_action_violation_codes": [],
        "route_action_violations": [],
        "route_action_records": [],
    }


def _audit_decision_trace(
    run_root: Path,
    workspace: Path,
    contract: dict[str, Any],
    violations: list[str],
) -> dict[str, Any]:
    trace_contract = contract.get("decision_trace_contract")
    if not (
        isinstance(trace_contract, dict)
        and trace_contract.get("contract_version")
        in {"egab.decision_trace.v1", "egab.decision_trace.v2"}
    ):
        return _not_required_trace_report()
    trace_path = run_root / "frozen" / "decision_trace.json"
    trace: object | None = None
    if trace_path.is_file():
        try:
            trace = _load_json(trace_path)
        except json.JSONDecodeError:
            trace = "__invalid_json__"
    policy_ir = None
    if contract.get("arm") == "VERIFIED_POLICY_BRIEF":
        policy_path = workspace / "egab_mount" / "policy_ir.json"
        if policy_path.is_file():
            loaded = _load_json(policy_path)
            policy_ir = loaded if isinstance(loaded, dict) else None
    trace_version = str(trace_contract["contract_version"])
    expected_bindings = None
    expected_action_tags = None
    manifest_relative = contract.get("public_manifest")
    frozen_strategy_path = run_root / "frozen" / "strategy.json"
    if isinstance(manifest_relative, str) and frozen_strategy_path.is_file():
        try:
            manifest_path = (workspace / manifest_relative).resolve()
            manifest_path.relative_to(workspace.resolve())
            manifest = _load_json(manifest_path)
            formula_ids = [str(row["formula_id"]) for row in manifest["problems"]]
            strategy = _load_json(frozen_strategy_path)
            if isinstance(strategy, dict) and not validate_strategy(strategy, formula_ids):
                if trace_version == "egab.decision_trace.v2":
                    expected_bindings = extract_action_bindings(strategy, formula_ids)
                if (
                    isinstance(contract.get("route_action_contract"), dict)
                    and contract.get("arm") == "VERIFIED_POLICY_BRIEF"
                ):
                    expected_action_tags = describe_actions(strategy, formula_ids)
        except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
            expected_bindings = None
            expected_action_tags = None
    report = audit_decision_trace(
        trace,
        decision_unit_ids=list(contract.get("decision_unit_ids", [])),
        expected_arm=str(contract.get("arm", "")),
        expected_round=int(contract.get("round", 0)),
        policy_ir=policy_ir,
        expected_trace_version=trace_version,
        expected_action_bindings=expected_bindings,
        expected_action_tags=expected_action_tags,
    )
    frozen_report_path = run_root / "frozen" / "decision_trace_audit.json"
    if frozen_report_path.is_file():
        try:
            frozen_report = _load_json(frozen_report_path)
        except json.JSONDecodeError:
            frozen_report = None
        if frozen_report != report:
            violations.append("frozen decision trace audit differs from recomputed audit")
    elif trace_version == "egab.decision_trace.v2":
        violations.append("frozen decision trace audit missing")
    route_action_contract = contract.get("route_action_contract")
    if isinstance(route_action_contract, dict):
        recomputed_route_report = {
            name: report[name] for name in ROUTE_ACTION_REPORT_FIELDS
        }
        frozen_route_report_path = run_root / "frozen" / "route_action_audit.json"
        if frozen_route_report_path.is_file():
            try:
                frozen_route_report = _load_json(frozen_route_report_path)
            except json.JSONDecodeError:
                frozen_route_report = None
            if frozen_route_report != recomputed_route_report:
                violations.append(
                    "frozen route action audit differs from recomputation"
                )
        else:
            violations.append("frozen route action audit missing")
    return report


def _render_markdown(report: dict[str, Any]) -> str:
    lines = [
        "# External Symbolic Run Audit",
        "",
        f"- Status: `{report['status']}`",
        f"- Completion: `{report['completion_status']}`",
        f"- Arm: `{report.get('arm')}`",
        f"- Framework: `{report.get('framework')}`",
        f"- Access records checked: `{report['access_records_checked']}`",
        "",
        "## Violations",
        "",
    ]
    lines.extend(f"- {item}" for item in report["violations"])
    if not report["violations"]:
        lines.append("- None")
    lines.extend(
        [
            "",
            "## Decision Trace",
            "",
            f"- Status: `{report['decision_trace']['decision_trace_status']}`",
            f"- Checked decisions: `{report['decision_trace']['checked_decision_count']}`",
            f"- Violation codes: `{report['decision_trace']['violation_codes']}`",
            f"- Action binding: `{report['decision_trace']['action_binding_status']}`",
            f"- Bound actions: `{report['decision_trace']['action_binding_match_count']}` / `{report['decision_trace']['action_binding_checked_count']}`",
            f"- Route action: `{report['decision_trace']['route_action_status']}`",
            f"- Compatible actions: `{report['decision_trace']['route_action_compatible_count']}` / `{report['decision_trace']['route_action_checked_count']}`",
            f"- Route exceptions: `{report['decision_trace']['route_action_exception_count']}`",
            f"- Route compatibility rate: `{report['decision_trace']['route_action_compatibility_rate']}`",
        ]
    )
    lines.extend(["", "## Warnings", ""])
    lines.extend(f"- {item}" for item in report["warnings"])
    if not report["warnings"]:
        lines.append("- None")
    return "\n".join(lines) + "\n"


def audit_run(
    run_root: Path,
    *,
    task_root: Path | None = None,
    expected_model: str = "gpt-5.4",
) -> dict[str, Any]:
    run_root = run_root.expanduser().resolve()
    workspace = run_root / "workspace" if (run_root / "workspace").is_dir() else run_root
    violations: list[str] = []
    warnings: list[str] = []
    try:
        contract, manifest_path = _manifest(run_root, workspace)
    except (OSError, json.JSONDecodeError, ValueError) as error:
        contract, manifest_path = {}, None
        violations.append(str(error))
    arm = contract.get("arm") if isinstance(contract.get("arm"), str) else None
    framework = contract.get("framework") if isinstance(contract.get("framework"), str) else None
    _audit_arm(arm, contract, workspace, violations)
    task_hashes = _audit_task_hashes(task_root, violations)
    identity_summary = _audit_campaign_identity(run_root, task_root, contract, violations)
    access_records_checked = _audit_access_records(workspace, arm, violations)
    try:
        framework_payload, framework_path = _framework_report(workspace, framework)
    except (OSError, json.JSONDecodeError):
        framework_payload, framework_path = {}, None
        violations.append("framework execution metadata is invalid")
    execution = _audit_execution_metadata(
        contract, framework_payload, expected_model, violations, warnings
    )
    strategy = _audit_strategy(run_root, workspace, contract, violations, warnings)
    completion_status, metrics_summary = _audit_metrics(run_root, violations, warnings)
    try:
        decision_trace = _audit_decision_trace(run_root, workspace, contract, violations)
    except Exception as error:
        violations.append(f"decision trace checker failure: {type(error).__name__}")
        decision_trace = {
            **_not_required_trace_report(),
            "decision_trace_status": "checker_error",
            "violation_codes": ["decision_trace_checker_failure"],
            "violations": [
                {
                    "code": "decision_trace_checker_failure",
                    "message": str(error),
                    "unit_id": None,
                    "rule_id": None,
                }
            ],
        }

    report: dict[str, Any] = {
        "contract_version": "egab.external_symbolic_audit.v1",
        "status": "ok" if not violations else "failed",
        "completion_status": completion_status,
        "run_root": str(run_root),
        "workspace": str(workspace),
        "manifest_path": str(manifest_path) if manifest_path else None,
        "framework_report_path": str(framework_path) if framework_path else None,
        "arm": arm,
        "framework": framework,
        "expected_model": expected_model,
        "task_hashes": task_hashes,
        "campaign_identity": identity_summary,
        "access_records_checked": access_records_checked,
        "execution": execution,
        "strategy": strategy,
        "decision_trace": decision_trace,
        "violations": list(dict.fromkeys(violations)),
        "warnings": list(dict.fromkeys(warnings)),
    }
    if metrics_summary is not None:
        report["metrics_summary"] = metrics_summary
    _write_json(run_root / "audit.json", report)
    (run_root / "audit.md").write_text(_render_markdown(report), encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_root", type=Path)
    parser.add_argument("--task-root", type=Path)
    parser.add_argument("--expected-model", default="gpt-5.4")
    args = parser.parse_args(argv)
    report = audit_run(
        args.run_root,
        task_root=args.task_root,
        expected_model=args.expected_model,
    )
    print(json.dumps(report, ensure_ascii=False, sort_keys=True))
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
