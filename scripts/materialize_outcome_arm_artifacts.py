#!/usr/bin/env python3
"""Materialize EGAB arm artifacts into outcome-bound run workspaces."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

try:
    from scripts.generate_benchmark_run_matrix import ARM_CONTRACTS
    from scripts.validate_egab_contracts import validate_policy_ir
except ModuleNotFoundError:
    from generate_benchmark_run_matrix import ARM_CONTRACTS
    from validate_egab_contracts import validate_policy_ir


CONTRACT_VERSION = "egab.outcome_arm_artifacts.v1"
NO_BRIEF = "NO_BRIEF"
KNOWN_ARM_ARTIFACTS = {
    "agent_brief.md",
    "balanced_agent_brief.md",
    "evidence_registry.json",
    "free_text_brief.md",
    "memo_for_review.md",
    "policy_ir.json",
    "reviewed_memo_v2.md",
    "search_only_brief.md",
    "irrelevant_brief.md",
}
MOUNT_AUDIT_FILE = "egab_mount_audit.json"
TASK_ROOT_FORBIDDEN_ARTIFACTS = {
    "agent_brief.md",
    "balanced_agent_brief.md",
    "evidence_registry.json",
    "free_text_brief.md",
    "memo_for_review.md",
    "policy_ir.json",
    "reviewed_memo_v2.md",
}


def read_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return payload


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def artifact_bundle_hash(workspace: Path, mount_files: list[str]) -> str:
    if not mount_files:
        return "NO_ARTIFACTS"
    normalized = [
        {"path": name, "sha256": sha256_file(workspace / name)}
        for name in sorted(mount_files)
    ]
    payload = json.dumps(normalized, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(payload.encode("utf-8")).hexdigest()


def parse_source_map(path: Path) -> dict[Path, Path]:
    mapping: dict[Path, Path] = {}
    suffix = path.suffix.lower()
    if suffix == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, dict):
            rows = payload.get("mappings", payload.get("sources", payload))
            if isinstance(rows, dict):
                iterable = [{"task_root": task_root, "artifact_source_root": source} for task_root, source in rows.items()]
            else:
                iterable = rows
        else:
            iterable = payload
        if not isinstance(iterable, list):
            raise ValueError(f"invalid artifact source map JSON: {path}")
        for row in iterable:
            if not isinstance(row, dict):
                raise ValueError(f"invalid artifact source map row: {row}")
            task_root = str(row.get("task_root") or "").strip()
            source_root = str(row.get("artifact_source_root") or row.get("source_root") or "").strip()
            if task_root and source_root:
                mapping[Path(task_root).expanduser().resolve()] = Path(source_root).expanduser().resolve()
        return mapping

    with path.open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise ValueError(f"artifact source map CSV has no header: {path}")
        for row in reader:
            task_root = str(row.get("task_root") or "").strip()
            source_root = str(row.get("artifact_source_root") or row.get("source_root") or "").strip()
            if task_root and source_root:
                mapping[Path(task_root).expanduser().resolve()] = Path(source_root).expanduser().resolve()
    return mapping


def source_dir_for_arm(source_root: Path, arm: str) -> Path:
    candidates = [
        source_root / "arm_artifacts" / arm,
        source_root / arm,
    ]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    return candidates[0]


def load_source_mount_files(source_root: Path, arm: str) -> list[str] | None:
    manifest_path = source_dir_for_arm(source_root, arm) / "mount_manifest.json"
    if not manifest_path.is_file():
        return None
    manifest = read_json(manifest_path)
    mount_files = manifest.get("mount_files")
    if not isinstance(mount_files, list) or not all(isinstance(item, str) for item in mount_files):
        raise ValueError(f"invalid mount_files in {manifest_path}")
    return mount_files


def remove_known_workspace_artifacts(workspace: Path) -> None:
    for name in KNOWN_ARM_ARTIFACTS:
        path = workspace / name
        if path.is_file() or path.is_symlink():
            path.unlink()
        elif path.exists():
            shutil.rmtree(path)
    audit_path = workspace / MOUNT_AUDIT_FILE
    if audit_path.is_file() or audit_path.is_symlink():
        audit_path.unlink()
    elif audit_path.exists():
        shutil.rmtree(audit_path)


def validate_task_root_clean(task_root: Path, run_id: str) -> list[str]:
    errors: list[str] = []
    if not task_root.is_dir():
        return [f"{run_id}: task_root is missing or not a directory: {task_root}"]
    for name in sorted(TASK_ROOT_FORBIDDEN_ARTIFACTS):
        if (task_root / name).exists():
            errors.append(f"{run_id}: task_root contains forbidden EGAB artifact: {name}")
    return errors


def validate_workspace_contract(workspace: Path, required: list[str], forbidden: set[str], run_id: str) -> list[str]:
    errors: list[str] = []
    for name in required:
        if not (workspace / name).is_file():
            errors.append(f"{run_id}: missing required mounted artifact: {name}")
    for name in sorted(forbidden):
        if (workspace / name).exists():
            errors.append(f"{run_id}: forbidden artifact present in workspace: {name}")
    return errors


def validate_arm_mount_contract(arm: str, required: list[str], run_id: str) -> list[str]:
    if arm not in ARM_CONTRACTS:
        return [f"{run_id}: unknown arm contract: {arm}"]
    expected_required = [str(item) for item in ARM_CONTRACTS[arm].get("must_mount", [])]
    if sorted(required) != sorted(expected_required):
        return [
            f"{run_id}: must_mount {sorted(required)} does not match {arm} contract {sorted(expected_required)}"
        ]
    return []


def validate_source_policy_contract(source_dir: Path, arm: str, required: list[str], run_id: str) -> list[str]:
    if arm != "VERIFIED_POLICY_BRIEF" or "policy_ir.json" not in required:
        return []
    policy_path = source_dir / "policy_ir.json"
    if not policy_path.is_file():
        return [f"{run_id}: missing source policy_ir.json for VERIFIED_POLICY_BRIEF: {policy_path}"]
    _, policy_errors = validate_policy_ir(policy_path)
    return [f"{run_id}: source policy_ir.json contract error: {error}" for error in policy_errors]


def source_mount_manifest(source_dir: Path) -> dict[str, Any]:
    manifest_path = source_dir / "mount_manifest.json"
    if not manifest_path.is_file():
        return {}
    return read_json(manifest_path)


def selected_candidate_audit_errors(audit: dict[str, Any], run_id: str) -> list[str]:
    if not audit or audit.get("present") is not True:
        return []
    errors: list[str] = []
    if audit.get("status") == "failed":
        audit_errors = audit.get("errors")
        detail = "; ".join(str(item) for item in audit_errors[:5]) if isinstance(audit_errors, list) else "unknown selected-candidate audit failure"
        errors.append(f"{run_id}: source selected_agent_brief_candidate audit failed: {detail}")
    repair_audit = audit.get("future_only_repair_spec_audit") if isinstance(audit.get("future_only_repair_spec_audit"), dict) else {}
    action_count = int(repair_audit.get("action_count") or 0)
    if action_count > 0:
        if int(repair_audit.get("spec_count") or 0) < action_count:
            errors.append(f"{run_id}: source selected_agent_brief_candidate audit lacks repair_spec coverage")
        if repair_audit.get("required_fields_present") is not True:
            missing = repair_audit.get("missing_fields")
            detail = ", ".join(str(item) for item in missing[:5]) if isinstance(missing, list) and missing else "unknown missing fields"
            errors.append(f"{run_id}: source selected_agent_brief_candidate repair specs incomplete: {detail}")
        gates = repair_audit.get("validation_gates")
        if not isinstance(gates, list) or not gates:
            errors.append(f"{run_id}: source selected_agent_brief_candidate repair specs lack validation gates")
    return errors


def mount_audit_payload(*, run: dict[str, Any], source_root: Path, source_dir: Path, arm: str) -> dict[str, Any]:
    manifest = source_mount_manifest(source_dir)
    selected = manifest.get("selected_agent_brief_candidate") if isinstance(manifest.get("selected_agent_brief_candidate"), dict) else {}
    return {
        "contract_version": CONTRACT_VERSION,
        "run_id": run.get("run_id", ""),
        "arm": arm,
        "artifact_source_root": str(source_root),
        "source_mount_manifest": str((source_dir / "mount_manifest.json").resolve()) if (source_dir / "mount_manifest.json").is_file() else "",
        "selected_agent_brief_candidate": selected
        or {
            "present": False,
            "status": "not_supplied",
            "selected_candidate_id": "",
            "future_only_repair_spec_audit": {},
        },
        "claim_boundary": "This sidecar is pre-run provenance only and must not be mounted into the downstream agent input.",
    }


def materialize_run(
    run: dict[str, Any],
    *,
    source_map: dict[Path, Path],
    overwrite: bool,
) -> tuple[dict[str, Any], list[str]]:
    run_id = str(run.get("run_id") or "")
    arm = str(run.get("arm") or "").upper()
    workspace = Path(str(run.get("workspace") or "")).expanduser().resolve()
    task_root = Path(str(run.get("task_root") or "")).expanduser().resolve()
    required = [str(item) for item in run.get("must_mount", []) if isinstance(item, str)]
    explicitly_forbidden = {str(item) for item in run.get("must_not_mount", []) if isinstance(item, str)}
    allowed = set(required)
    forbidden = explicitly_forbidden | (KNOWN_ARM_ARTIFACTS - allowed)
    errors = validate_arm_mount_contract(arm, required, run_id)
    errors.extend(validate_task_root_clean(task_root, run_id))
    if not workspace.is_dir():
        errors.append(f"{run_id}: workspace is missing or not a directory: {workspace}")
    if errors:
        return {**run, "arm_artifact_status": "failed"}, errors
    if overwrite:
        remove_known_workspace_artifacts(workspace)
    if arm == NO_BRIEF or not required:
        errors.extend(validate_workspace_contract(workspace, [], forbidden, run_id))
        updated = {
            **run,
            "arm_artifact_status": "no_mount_allowed",
            "mounted_artifacts": [],
            "artifact_source_root": "",
            "artifact_bundle_hash": "NO_ARTIFACTS",
        }
        return updated, errors

    source_root = source_map.get(task_root)
    if source_root is None:
        errors.append(f"{run_id}: missing artifact source mapping for task_root: {task_root}")
        return {**run, "arm_artifact_status": "failed"}, errors
    if not source_root.is_dir():
        errors.append(f"{run_id}: artifact source root is missing or not a directory: {source_root}")
        return {**run, "arm_artifact_status": "failed", "artifact_source_root": str(source_root)}, errors
    source_mount_files = load_source_mount_files(source_root, arm)
    if source_mount_files is not None and sorted(source_mount_files) != sorted(required):
        errors.append(
            f"{run_id}: source mount_manifest files {sorted(source_mount_files)} do not match required {sorted(required)}"
        )
    source_dir = source_dir_for_arm(source_root, arm)
    source_manifest = source_mount_manifest(source_dir)
    selected_audit = source_manifest.get("selected_agent_brief_candidate") if isinstance(source_manifest.get("selected_agent_brief_candidate"), dict) else {}
    if arm == "VERIFIED_POLICY_BRIEF":
        errors.extend(selected_candidate_audit_errors(selected_audit, run_id))
    errors.extend(validate_source_policy_contract(source_dir, arm, required, run_id))
    for name in required:
        source = source_dir / name
        target = workspace / name
        if not source.is_file():
            errors.append(f"{run_id}: missing source artifact for {arm}: {source}")
        if target.exists() and not overwrite:
            errors.append(f"{run_id}: target artifact already exists; use --overwrite: {target}")
    if errors:
        return {**run, "arm_artifact_status": "failed", "artifact_source_root": str(source_root)}, errors
    for name in required:
        source = source_dir / name
        target = workspace / name
        shutil.copy2(source, target)
    if arm == "VERIFIED_POLICY_BRIEF":
        write_json(workspace / MOUNT_AUDIT_FILE, mount_audit_payload(run=run, source_root=source_root, source_dir=source_dir, arm=arm))
    errors.extend(validate_workspace_contract(workspace, required, forbidden, run_id))
    updated = {
        **run,
        "arm_artifact_status": "mounted" if not errors else "failed",
        "mounted_artifacts": required if not errors else [],
        "artifact_source_root": str(source_root),
        "mount_audit": str(workspace / MOUNT_AUDIT_FILE) if arm == "VERIFIED_POLICY_BRIEF" and not errors else "",
        "artifact_bundle_hash": artifact_bundle_hash(workspace, required) if not errors else "",
    }
    return updated, errors


def materialize_artifacts(
    *,
    matrix_json: Path,
    artifact_source_map: Path,
    output_dir: Path,
    overwrite: bool,
) -> dict[str, Any]:
    matrix_path = matrix_json.expanduser().resolve()
    source_map = parse_source_map(artifact_source_map.expanduser().resolve())
    matrix = read_json(matrix_path)
    runs = [run for run in matrix.get("runs", []) if isinstance(run, dict)]
    updated_runs: list[dict[str, Any]] = []
    errors: list[str] = []
    rows: list[dict[str, Any]] = []
    for run in runs:
        updated, run_errors = materialize_run(run, source_map=source_map, overwrite=overwrite)
        updated_runs.append(updated)
        errors.extend(run_errors)
        rows.append(
            {
                "run_id": updated.get("run_id", ""),
                "arm": updated.get("arm", ""),
                "workspace": updated.get("workspace", ""),
                "task_root": updated.get("task_root", ""),
                "artifact_source_root": updated.get("artifact_source_root", ""),
                "mounted_artifacts": updated.get("mounted_artifacts", []),
                "artifact_bundle_hash": updated.get("artifact_bundle_hash", ""),
                "status": updated.get("arm_artifact_status", "failed"),
            }
        )
    status = "ok" if not errors else "failed"
    output_dir.mkdir(parents=True, exist_ok=True)
    updated_matrix = {
        **matrix,
        "runs": updated_runs,
        "arm_artifacts_materialized": status == "ok",
        "arm_artifacts_contract_version": CONTRACT_VERSION,
        "arm_artifact_source_map": str(artifact_source_map.expanduser().resolve()),
    }
    matrix_output = output_dir / "outcome_bound_benchmark_run_matrix_with_arm_artifacts.json"
    report_output = output_dir / "outcome_arm_artifacts.json"
    markdown_output = output_dir / "outcome_arm_artifacts.md"
    write_json(matrix_output, updated_matrix)
    report = {
        "contract_version": CONTRACT_VERSION,
        "status": status,
        "matrix_json": str(matrix_path),
        "artifact_source_map": str(artifact_source_map.expanduser().resolve()),
        "run_count": len(rows),
        "mounted_run_count": sum(1 for row in rows if row["status"] == "mounted"),
        "no_mount_run_count": sum(1 for row in rows if row["status"] == "no_mount_allowed"),
        "source_count": len(source_map),
        "errors": errors,
        "runs": rows,
        "claim_boundary": (
            "This report only confirms pre-run artifact isolation. It is not endpoint evidence and does "
            "not support positive-effect probability claims."
        ),
    }
    write_json(report_output, report)
    write_markdown(markdown_output, report)
    return {
        "status": status,
        "run_matrix_with_arm_artifacts": str(matrix_output),
        "mount_report": str(report_output),
        "mount_report_md": str(markdown_output),
        "mounted_run_count": report["mounted_run_count"],
        "no_mount_run_count": report["no_mount_run_count"],
        "error_count": len(errors),
    }


def write_markdown(path: Path, report: dict[str, Any]) -> None:
    lines = [
        "# Outcome Arm Artifacts",
        "",
        f"- Status: `{report['status']}`",
        f"- Run count: `{report['run_count']}`",
        f"- Mounted run count: `{report['mounted_run_count']}`",
        f"- No-mount run count: `{report['no_mount_run_count']}`",
        "",
        "| run_id | arm | status | files |",
        "| --- | --- | --- | --- |",
    ]
    for row in report["runs"][:200]:
        files = ", ".join(row["mounted_artifacts"]) if row["mounted_artifacts"] else "-"
        lines.append(f"| {row['run_id']} | {row['arm']} | {row['status']} | {files} |")
    if len(report["runs"]) > 200:
        lines.append(f"| ... | ... | ... | {len(report['runs']) - 200} more rows omitted |")
    if report["errors"]:
        lines.extend(["", "## Errors", ""])
        lines.extend(f"- {error}" for error in report["errors"][:100])
        if len(report["errors"]) > 100:
            lines.append(f"- ... {len(report['errors']) - 100} more errors omitted")
    lines.extend(["", report["claim_boundary"], ""])
    path.write_text("\n".join(lines), encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matrix-json", type=Path, required=True)
    parser.add_argument("--artifact-source-map", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        result = materialize_artifacts(
            matrix_json=args.matrix_json,
            artifact_source_map=args.artifact_source_map,
            output_dir=args.output_dir.expanduser().resolve(),
            overwrite=args.overwrite,
        )
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
