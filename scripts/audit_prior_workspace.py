#!/usr/bin/env python3
"""Audit the actual agent-visible workspace for prior-arm contamination."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

try:
    from scripts.prior_protocol import (
        FREE_TEXT_VERSION,
        MANIFEST_VERSION,
        NATIVE_MANIFEST_VERSION,
        read_json,
        render_free_text_prior,
        render_prior,
        sha256_file,
        sha256_payload,
        sha256_text,
        validate_bundle,
        validate_free_text_manifest,
        validate_manifest,
        validate_native_manifest,
        write_json,
    )
except ModuleNotFoundError:
    from prior_protocol import (
        FREE_TEXT_VERSION,
        MANIFEST_VERSION,
        NATIVE_MANIFEST_VERSION,
        read_json,
        render_free_text_prior,
        render_prior,
        sha256_file,
        sha256_payload,
        sha256_text,
        validate_bundle,
        validate_free_text_manifest,
        validate_manifest,
        validate_native_manifest,
        write_json,
    )


AUDIT_VERSION = "egab.prior_workspace_audit.v1"
TEXT_SCAN_SUFFIXES = {".json", ".jsonl", ".md", ".txt", ".yaml", ".yml"}
MAX_TEXT_SCAN_BYTES = 2 * 1024 * 1024
VERIFIER_ONLY_NAMES = {
    "agent_brief.md",
    "balanced_agent_brief.md",
    "belief_ledger.json",
    "decision_trace.jsonl",
    "evidence_registry.json",
    "free_text_manifest.json",
    "memo_for_review.md",
    "native_manifest.json",
    "policy_ir.json",
    "prior_cards.json",
    "prior_manifest.json",
    "reviewed_memo_v2.md",
}
VERIFIER_ONLY_DIRS = {"source_snapshots", "sibling_arm_outputs"}
VERIFIER_SIGNATURES = {
    "egab.belief_ledger.v1",
    "egab.free_text_prior.v1",
    "egab.ledger_annotation.v1",
    "egab.native_manifest.v1",
    "egab.policy_ir.v1",
    "egab.prior_bundle.v1",
    "egab.prior_card.v1",
    "egab.prior_manifest.v1",
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Audit one pre-execution NATIVE, FREE_TEXT, or STRUCTURED_PRIOR workspace."
    )
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--arm", required=True)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--task-contract", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--overwrite", action="store_true")
    return parser.parse_args(argv)


def fail(message: str) -> int:
    print(json.dumps({"status": "failed", "errors": [message]}, sort_keys=True))
    return 1


def profile_for_manifest(manifest: dict[str, Any], arm: str) -> str:
    version = manifest.get("contract_version")
    if version == NATIVE_MANIFEST_VERSION:
        if arm != "NATIVE":
            raise ValueError("native manifest requires arm NATIVE")
        return "NATIVE"
    if version == FREE_TEXT_VERSION:
        if arm != "FREE_TEXT":
            raise ValueError("free-text manifest requires arm FREE_TEXT")
        return "FREE_TEXT"
    if version == MANIFEST_VERSION:
        if arm in {"NATIVE", "FREE_TEXT"}:
            raise ValueError(f"structured manifest may not be used by arm {arm}")
        return "STRUCTURED_PRIOR"
    raise ValueError(f"unsupported prior manifest contract_version: {version!r}")


def expected_visible(profile: str, bundle: dict[str, Any]) -> dict[str, str]:
    if profile == "STRUCTURED_PRIOR":
        return {"AGENTS.md": sha256_text(render_prior(bundle))}
    if profile == "FREE_TEXT":
        return {"free_text_prior.md": sha256_text(render_free_text_prior(bundle))}
    return {}


def forbidden_visible_names(profile: str) -> set[str]:
    names = set(VERIFIER_ONLY_NAMES)
    if profile != "STRUCTURED_PRIOR":
        names.add("agents.md")
    if profile != "FREE_TEXT":
        names.add("free_text_prior.md")
    return names


def within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def validate_inputs(
    bundle: dict[str, Any],
    manifest: dict[str, Any],
    task_contract: Path,
    arm: str,
) -> tuple[str, dict[str, Any]]:
    bundle_validation = validate_bundle(bundle)
    if bundle_validation["status"] != "ok":
        raise ValueError("invalid prior bundle: " + "; ".join(bundle_validation["errors"]))
    profile = profile_for_manifest(manifest, arm)
    structured = render_prior(bundle)
    if profile == "STRUCTURED_PRIOR":
        validation = validate_manifest(manifest, bundle, structured, task_contract)
    elif profile == "FREE_TEXT":
        validation = validate_free_text_manifest(
            manifest,
            bundle,
            render_free_text_prior(bundle),
            task_contract,
            structured,
            0.25,
        )
    else:
        validation = validate_native_manifest(manifest, bundle, task_contract)
    if validation["status"] != "ok":
        raise ValueError("invalid arm manifest: " + "; ".join(validation["errors"]))
    return profile, bundle_validation


def audit_workspace(
    workspace: Path,
    *,
    bundle: dict[str, Any],
    bundle_root: Path,
    manifest: dict[str, Any],
    task_contract: Path,
    arm: str,
) -> dict[str, Any]:
    workspace = workspace.expanduser().resolve()
    bundle_root = bundle_root.expanduser().resolve()
    task_contract = task_contract.expanduser().resolve()
    if not workspace.is_dir():
        raise ValueError(f"workspace is not a directory: {workspace}")
    profile, bundle_validation = validate_inputs(bundle, manifest, task_contract, arm)
    expected = expected_visible(profile, bundle)
    forbidden_names = forbidden_visible_names(profile)
    structured_hash = sha256_text(render_prior(bundle))
    free_text_hash = sha256_text(render_free_text_prior(bundle))
    sensitive_hash_codes: dict[str, str] = {
        structured_hash: "structured_prior_copy",
        free_text_hash: "free_text_prior_copy",
    }
    sensitive_sizes: set[int] = {
        len(render_prior(bundle).encode("utf-8")),
        len(render_free_text_prior(bundle).encode("utf-8")),
    }
    for source in bundle.get("sources", []):
        snapshot_hash = source.get("snapshot_hash")
        snapshot_path = source.get("snapshot_path")
        if isinstance(snapshot_hash, str):
            sensitive_hash_codes[snapshot_hash] = "source_snapshot_copy"
        if isinstance(snapshot_path, str):
            source_path = (bundle_root / snapshot_path).resolve()
            if source_path.is_file():
                sensitive_sizes.add(source_path.stat().st_size)

    findings: list[dict[str, str]] = []
    relevant: dict[str, dict[str, Any]] = {}
    inventory: list[dict[str, Any]] = []
    scanned_file_count = 0
    scanned_text_file_count = 0
    symlink_count = 0

    def add_finding(code: str, relative: str, detail: str) -> None:
        finding = {"code": code, "path": relative, "detail": detail}
        if finding not in findings:
            findings.append(finding)
        entry = relevant.setdefault(relative, {"path": relative, "codes": []})
        if code not in entry["codes"]:
            entry["codes"].append(code)

    for current_root, directory_names, file_names in os.walk(workspace, followlinks=False):
        current = Path(current_root)
        for directory_name in sorted(directory_names):
            path = current / directory_name
            relative = path.relative_to(workspace).as_posix()
            if directory_name.lower() in VERIFIER_ONLY_DIRS:
                add_finding("verifier_only_directory", relative, "verifier-only directory is agent-visible")
            if path.is_symlink():
                symlink_count += 1
                target = path.resolve()
                inventory.append({"path": relative, "type": "symlink_dir", "target": str(target)})
                if not within(target, workspace):
                    add_finding("external_symlink", relative, f"directory symlink escapes workspace: {target}")
        for file_name in sorted(file_names):
            path = current / file_name
            relative = path.relative_to(workspace).as_posix()
            lower_name = file_name.lower()
            if path.is_symlink():
                symlink_count += 1
                target = path.resolve()
                inventory.append({"path": relative, "type": "symlink_file", "target": str(target)})
                if not within(target, workspace):
                    add_finding("external_symlink", relative, f"file symlink escapes workspace: {target}")
                continue
            if not path.is_file():
                continue
            size = path.stat().st_size
            scanned_file_count += 1
            inventory.append({"path": relative, "type": "file", "size": size})
            if lower_name in forbidden_names:
                add_finding("forbidden_artifact_name", relative, f"{file_name} is forbidden for {profile}")

            digest: str | None = None
            if size in sensitive_sizes:
                digest = sha256_file(path)
                code = sensitive_hash_codes.get(digest)
                expected_here = expected.get(relative)
                if code and digest != expected_here:
                    add_finding(code, relative, "file exactly matches a verifier-only or sibling-arm artifact")

            if path.suffix.lower() in TEXT_SCAN_SUFFIXES and size <= MAX_TEXT_SCAN_BYTES:
                scanned_text_file_count += 1
                try:
                    text = path.read_text(encoding="utf-8")
                except UnicodeDecodeError:
                    text = ""
                allowed_structured = profile == "STRUCTURED_PRIOR" and relative == "AGENTS.md"
                signatures = sorted(signature for signature in VERIFIER_SIGNATURES if signature in text)
                if signatures and not allowed_structured:
                    add_finding(
                        "verifier_contract_signature",
                        relative,
                        "contains verifier-only contract signature(s): " + ", ".join(signatures),
                    )
                if "## Prior Cards" in text and not allowed_structured:
                    add_finding("structured_prior_signature", relative, "contains the structured prior-card heading")
                if path.suffix.lower() == ".json" and text:
                    try:
                        payload = json.loads(text)
                    except json.JSONDecodeError:
                        payload = None
                    if payload is not None and sha256_payload(payload) == bundle_validation["stats"]["bundle_hash"]:
                        add_finding("prior_bundle_copy", relative, "JSON payload matches the frozen prior bundle")
            if relative in expected:
                digest = digest or sha256_file(path)
                relevant.setdefault(relative, {"path": relative, "codes": []})["sha256"] = digest

    for relative, expected_hash in expected.items():
        path = workspace / relative
        if not path.is_file():
            add_finding("missing_visible_prior", relative, f"required visible prior is missing for {profile}")
            continue
        actual_hash = sha256_file(path)
        if actual_hash != expected_hash:
            add_finding("visible_prior_hash_mismatch", relative, "visible prior does not match the frozen manifest")

    findings.sort(key=lambda item: (item["path"], item["code"], item["detail"]))
    relevant_rows = sorted(relevant.values(), key=lambda item: item["path"])
    for row in relevant_rows:
        row["codes"] = sorted(row["codes"])
    manifest_hash = sha256_payload(manifest)
    visibility_contract = {
        "arm": arm,
        "profile": profile,
        "manifest_hash": manifest_hash,
        "bundle_hash": bundle_validation["stats"]["bundle_hash"],
        "expected_visible_artifacts": expected,
        "forbidden_names": sorted(forbidden_names),
        "forbidden_directories": sorted(VERIFIER_ONLY_DIRS),
    }
    return {
        "contract_version": AUDIT_VERSION,
        "status": "failed" if findings else "ok",
        "audit_phase": "pre_execution",
        "arm": arm,
        "profile": profile,
        "workspace": str(workspace),
        "recursive": True,
        "manifest_hash": manifest_hash,
        "bundle_hash": bundle_validation["stats"]["bundle_hash"],
        "expected_visible_artifacts": expected,
        "visibility_contract_hash": sha256_payload(visibility_contract),
        "path_inventory_hash": sha256_payload(inventory),
        "scanned_file_count": scanned_file_count,
        "scanned_text_file_count": scanned_text_file_count,
        "symlink_count": symlink_count,
        "relevant_artifacts": relevant_rows,
        "findings": findings,
    }


def validate_workspace_audit(
    report: Any,
    current: dict[str, Any],
) -> list[str]:
    errors: list[str] = []
    if not isinstance(report, dict):
        return ["workspace audit report must be an object"]
    required = [
        "contract_version",
        "status",
        "audit_phase",
        "arm",
        "profile",
        "workspace",
        "manifest_hash",
        "bundle_hash",
        "expected_visible_artifacts",
        "visibility_contract_hash",
        "findings",
    ]
    for field in required:
        if field not in report:
            errors.append(f"workspace audit is missing {field}")
    for field in [
        "contract_version",
        "audit_phase",
        "arm",
        "profile",
        "workspace",
        "manifest_hash",
        "bundle_hash",
        "expected_visible_artifacts",
        "visibility_contract_hash",
    ]:
        if field in report and report.get(field) != current.get(field):
            errors.append(f"workspace audit {field} does not match the current run contract")
    if report.get("status") != "ok":
        errors.append("frozen pre-execution workspace audit did not pass")
    if report.get("findings"):
        errors.append("frozen pre-execution workspace audit contains findings")
    if current.get("status") != "ok":
        details = "; ".join(
            f"{finding['path']} [{finding['code']}]" for finding in current.get("findings", [])
        )
        errors.append("current workspace visibility scan failed" + (f": {details}" if details else ""))
    return errors


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    workspace = args.workspace.expanduser().resolve()
    bundle_path = args.bundle.expanduser().resolve()
    manifest_path = args.manifest.expanduser().resolve()
    task_contract = args.task_contract.expanduser().resolve()
    output = args.output.expanduser().resolve()
    if within(output, workspace):
        return fail("workspace audit output must remain outside the agent-visible workspace")
    if output.exists() and not args.overwrite:
        return fail(f"output exists; pass --overwrite to replace it: {output}")
    try:
        bundle = read_json(bundle_path)
        manifest = read_json(manifest_path)
        report = audit_workspace(
            workspace,
            bundle=bundle,
            bundle_root=bundle_path.parent,
            manifest=manifest,
            task_contract=task_contract,
            arm=args.arm,
        )
        write_json(output, report)
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        return fail(str(exc))
    print(json.dumps({**report, "output": str(output)}, ensure_ascii=False, sort_keys=True))
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
