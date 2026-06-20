#!/usr/bin/env python3
"""Materialize or audit EGAB artifacts for a downstream benchmark package."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

try:
    from scripts.verify_policy_ir_artifacts import load_json, task_artifact_consistency_audit
except ModuleNotFoundError:
    from verify_policy_ir_artifacts import load_json, task_artifact_consistency_audit


CONTRACT_VERSION = "egab.downstream_artifact_package.v1"
MANIFEST_NAME = "egab_mount_manifest.json"
CANONICAL_EGAB_ARTIFACTS = [
    "agent_brief.md",
    "agent_brief_audit.md",
    "policy_ir.json",
    "evidence_registry.json",
    "memo_for_review.md",
    "reviewed_memo_v2.md",
    "balanced_agent_brief.md",
    "agent_context.md",
    "task_context.json",
]
RESOURCE_PRIOR_ARTIFACTS = [
    "EGAB_AGENT_BRIEF.md",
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
MODE_REQUIRED = {
    "no-brief": [],
    "brief-only": [],
    "verified-policy": ["agent_brief.md", "policy_ir.json"],
    "resource-prior": [*RESOURCE_PRIOR_ARTIFACTS, "policy_ir.json"],
}

RESOURCE_PRIOR_STARTUP_INSTRUCTION = (
    "Before the first autonomous change, read resource_prior_playbook.md, then use "
    "query_resource_index.py to lock metric/output/index/field contracts and select one testable mechanism."
)


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def read_json_dict(path: Path) -> dict[str, Any]:
    errors: list[str] = []
    payload = load_json(path, errors)
    return payload if isinstance(payload, dict) else {}


def source_consistency(source_task_root: Path) -> dict[str, Any]:
    policy_path = source_task_root / "policy_ir.json"
    brief_path = source_task_root / "agent_brief.md"
    if not policy_path.is_file() or not brief_path.is_file():
        return {
            "present": False,
            "status": "not_checked",
            "errors": [],
            "reason": "source task root lacks policy_ir.json or agent_brief.md",
        }
    policy_ir = read_json_dict(policy_path)
    brief_text = brief_path.read_text(encoding="utf-8", errors="replace")
    payload, errors = task_artifact_consistency_audit(source_task_root, policy_ir, brief_text)
    review_status = policy_ir.get("review_status") if isinstance(policy_ir.get("review_status"), dict) else {}
    return {
        "present": True,
        "status": "ok" if not errors else "failed",
        "review_status": review_status,
        **payload,
    }


def mounted_files_for(mode: str, brief_name: str) -> list[str]:
    if mode == "brief-only":
        return [brief_name]
    if mode == "resource-prior":
        mounted = list(MODE_REQUIRED[mode])
        return [brief_name if name == "EGAB_AGENT_BRIEF.md" else name for name in mounted]
    return list(MODE_REQUIRED[mode])


def forbidden_files_for(mode: str, brief_name: str) -> list[str]:
    mounted = set(mounted_files_for(mode, brief_name))
    forbidden = [name for name in [*CANONICAL_EGAB_ARTIFACTS, *RESOURCE_PRIOR_ARTIFACTS] if name not in mounted]
    if mode != "verified-policy" and "policy_ir.json" not in forbidden:
        forbidden.append("policy_ir.json")
    if mode == "resource-prior" and "policy_ir.json" in forbidden:
        forbidden.remove("policy_ir.json")
    return sorted(set(forbidden))


def remove_unexpected_artifacts(package_root: Path, mode: str, brief_name: str, quarantine_dir: Path | None) -> list[str]:
    removed: list[str] = []
    for name in forbidden_files_for(mode, brief_name):
        path = package_root / name
        if not path.exists():
            continue
        if quarantine_dir:
            quarantine_dir.mkdir(parents=True, exist_ok=True)
            destination = quarantine_dir / name
            if destination.exists():
                destination = quarantine_dir / f"{name}.{sha256_file(path)[:12]}"
            shutil.move(str(path), str(destination))
        elif path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
        removed.append(name)
    return removed


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def copy_required_artifacts(source_task_root: Path, package_root: Path, mode: str, brief_name: str) -> list[str]:
    package_root.mkdir(parents=True, exist_ok=True)
    mounted = mounted_files_for(mode, brief_name)
    if mode == "brief-only":
        source = source_task_root / "agent_brief.md"
        if not source.is_file():
            raise FileNotFoundError(f"source agent_brief.md missing: {source}")
        shutil.copy2(source, package_root / brief_name)
    elif mode == "verified-policy":
        for name in mounted:
            source = source_task_root / name
            if not source.is_file():
                raise FileNotFoundError(f"source artifact missing: {source}")
            shutil.copy2(source, package_root / name)
    elif mode == "resource-prior":
        resource_root = source_task_root / "resource_prior"
        if not resource_root.is_dir():
            resource_root = source_task_root
        for name in mounted:
            source_name = "EGAB_AGENT_BRIEF.md" if name == brief_name else name
            source = resource_root / source_name
            if not source.is_file():
                raise FileNotFoundError(
                    f"source resource-prior artifact missing: {source}; "
                    "run `egab.py resource-prior-package <task_root> --overwrite` first"
                )
            shutil.copy2(source, package_root / name)
    return mounted


def audit_resource_prior_manifest(package_root: Path, mounted: list[str]) -> list[str]:
    errors: list[str] = []
    resource_manifest = read_json_dict(package_root / "resource_manifest.json")
    if resource_manifest.get("contract_version") != "egab.resource_prior.v1":
        errors.append("resource_manifest.json contract_version must be egab.resource_prior.v1")
    if resource_manifest.get("pre_run_only") is not True:
        errors.append("resource_manifest.json must declare pre_run_only=true")
    if resource_manifest.get("runtime_refresh_allowed") is not False:
        errors.append("resource_manifest.json must declare runtime_refresh_allowed=false")
    manifest_mounts = resource_manifest.get("mount_files")
    if isinstance(manifest_mounts, list):
        missing = sorted(set(mounted) - {str(item) for item in manifest_mounts})
        missing = [name for name in missing if name != "EGAB_AGENT_BRIEF.md"]
        if missing:
            errors.append("resource_manifest.json mount_files missing: " + ", ".join(missing))
    else:
        errors.append("resource_manifest.json mount_files must be a list")

    precheck = read_json_dict(package_root / "contamination_precheck.json")
    if precheck.get("status") != "ok":
        errors.append("contamination_precheck.json status must be ok")
    hashes = read_json_dict(package_root / "artifact_hashes.json")
    file_hashes = hashes.get("file_hashes") if isinstance(hashes.get("file_hashes"), dict) else {}
    for name in mounted:
        if name == "artifact_hashes.json":
            continue
        if name not in file_hashes:
            errors.append(f"artifact_hashes.json missing hash for {name}")
            continue
        expected_hash = str(file_hashes.get(name))
        actual_hash = "sha256:" + sha256_file(package_root / name)
        if expected_hash != actual_hash:
            errors.append(f"artifact_hashes.json hash mismatch for {name}")
    return errors


def audit_package(package_root: Path, mode: str, brief_name: str, require_manifest: bool) -> dict[str, Any]:
    package_root = package_root.expanduser().resolve()
    mounted = mounted_files_for(mode, brief_name)
    forbidden = forbidden_files_for(mode, brief_name)
    errors: list[str] = []
    warnings: list[str] = []

    if not package_root.is_dir():
        errors.append(f"package_root does not exist: {package_root}")
    for name in mounted:
        path = package_root / name
        if not path.is_file() or path.stat().st_size == 0:
            errors.append(f"{mode} package must expose non-empty {name}")
    contaminating = sorted(name for name in forbidden if (package_root / name).exists())
    for name in contaminating:
        errors.append(f"{mode} package must not expose stale EGAB artifact: {name}")

    manifest_path = package_root / MANIFEST_NAME
    manifest: dict[str, Any] = {}
    if manifest_path.is_file():
        manifest = read_json_dict(manifest_path)
        if manifest.get("contract_version") != CONTRACT_VERSION:
            errors.append(f"{MANIFEST_NAME} contract_version must be {CONTRACT_VERSION}")
        if manifest.get("mode") != mode:
            errors.append(f"{MANIFEST_NAME} mode must be {mode}")
        manifest_mounts = manifest.get("mount_files")
        if isinstance(manifest_mounts, list):
            missing = sorted(set(mounted) - {str(item) for item in manifest_mounts})
            if missing:
                errors.append(f"{MANIFEST_NAME} mount_files missing: {', '.join(missing)}")
        else:
            errors.append(f"{MANIFEST_NAME} mount_files must be a list")
    elif require_manifest:
        errors.append(f"missing {MANIFEST_NAME}")
    else:
        warnings.append(f"missing {MANIFEST_NAME}; audit used filesystem rules only")
    if mode == "resource-prior":
        errors.extend(audit_resource_prior_manifest(package_root, mounted))

    return {
        "contract_version": CONTRACT_VERSION,
        "status": "ok" if not errors else "failed",
        "mode": mode,
        "package_root": str(package_root),
        "mount_files": mounted,
        "forbidden_files": forbidden,
        "contaminating_artifacts": contaminating,
        "manifest_present": manifest_path.is_file(),
        "manifest": manifest,
        "errors": errors,
        "warnings": warnings,
    }


def materialize_package(
    source_task_root: Path,
    package_root: Path,
    mode: str,
    brief_name: str,
    overwrite_mounted_artifacts: bool,
    quarantine_dir: Path | None,
) -> dict[str, Any]:
    source_task_root = source_task_root.expanduser().resolve()
    package_root = package_root.expanduser().resolve()
    if not source_task_root.is_dir():
        raise FileNotFoundError(f"source_task_root not found: {source_task_root}")
    consistency = source_consistency(source_task_root)
    if consistency.get("status") == "failed":
        raise ValueError("source task artifacts are inconsistent: " + "; ".join(str(error) for error in consistency.get("errors", [])))
    review_status = consistency.get("review_status") if isinstance(consistency.get("review_status"), dict) else {}
    if (
        mode in {"verified-policy", "resource-prior"}
        and review_status.get("review_bridge_required") is True
        and review_status.get("verified_policy_ready") is not True
    ):
        raise ValueError(f"{mode} package requires a human/proxy review artifact; review_status is not ready")

    removed: list[str] = []
    if overwrite_mounted_artifacts:
        removed = remove_unexpected_artifacts(package_root, mode, brief_name, quarantine_dir)
    mounted = copy_required_artifacts(source_task_root, package_root, mode, brief_name)
    artifact_hashes = {name: "sha256:" + sha256_file(package_root / name) for name in mounted}
    source_hashes = {}
    if mode == "brief-only":
        source_hashes["agent_brief.md"] = "sha256:" + sha256_file(source_task_root / "agent_brief.md")
    elif mode == "verified-policy":
        source_hashes = {name: "sha256:" + sha256_file(source_task_root / name) for name in mounted}
    elif mode == "resource-prior":
        resource_root = source_task_root / "resource_prior"
        if not resource_root.is_dir():
            resource_root = source_task_root
        source_hashes = {
            name: "sha256:" + sha256_file(resource_root / ("EGAB_AGENT_BRIEF.md" if name == brief_name else name))
            for name in mounted
        }

    manifest = {
        "contract_version": CONTRACT_VERSION,
        "generated_at": now_iso(),
        "mode": mode,
        "source_task_root": str(source_task_root),
        "package_root": str(package_root),
        "mount_files": mounted,
        "forbidden_files": forbidden_files_for(mode, brief_name),
        "artifact_hashes": artifact_hashes,
        "source_hashes": source_hashes,
        "source_consistency": consistency,
        "removed_stale_artifacts": removed,
    }
    if mode == "resource-prior":
        manifest["startup_instruction"] = RESOURCE_PRIOR_STARTUP_INSTRUCTION
        manifest["required_first_read"] = ["resource_prior_playbook.md", "RESOURCE_PRIOR_GUIDE.md"]
    write_json(package_root / MANIFEST_NAME, manifest)
    audit = audit_package(package_root, mode, brief_name, require_manifest=True)
    return {
        "status": audit["status"],
        "mode": mode,
        "source_task_root": str(source_task_root),
        "package_root": str(package_root),
        "manifest": str(package_root / MANIFEST_NAME),
        "removed_stale_artifacts": removed,
        "audit": audit,
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package_root", type=Path)
    parser.add_argument("--source-task-root", type=Path)
    parser.add_argument("--mode", choices=sorted(MODE_REQUIRED), required=True)
    parser.add_argument("--brief-name", default="EGAB_AGENT_BRIEF.md")
    parser.add_argument("--audit-only", action="store_true")
    parser.add_argument("--require-manifest", action="store_true")
    parser.add_argument("--overwrite-mounted-artifacts", action="store_true")
    parser.add_argument("--quarantine-dir", type=Path)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        if args.audit_only or not args.source_task_root:
            payload = audit_package(args.package_root, args.mode, args.brief_name, args.require_manifest)
        else:
            payload = materialize_package(
                args.source_task_root,
                args.package_root,
                args.mode,
                args.brief_name,
                args.overwrite_mounted_artifacts,
                args.quarantine_dir.expanduser().resolve() if args.quarantine_dir else None,
            )
    except Exception as exc:
        payload = {
            "contract_version": CONTRACT_VERSION,
            "status": "failed",
            "mode": args.mode,
            "package_root": str(args.package_root.expanduser().resolve()),
            "errors": [str(exc)],
        }
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload.get("status") == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
