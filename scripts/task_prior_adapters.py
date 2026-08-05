#!/usr/bin/env python3
"""Shared read-only mount and optional usage-trace handling for task priors."""

from __future__ import annotations

import json
import os
import re
import shutil
import stat
from pathlib import Path

if __package__ in {None, ""}:
    from generate_prior_arm_artifacts import artifact_bundle_sha256
else:
    from scripts.generate_prior_arm_artifacts import artifact_bundle_sha256


COMMON_STARTUP_INSTRUCTION = (
    "Read egab_prior/prior.md before selecting the first research route.\n"
    "The prior is advisory. You may deviate when task observations justify it.\n"
    "Local source materials are available under egab_prior/sources for verification."
)
EVIDENCE_ONLY_STARTUP_INSTRUCTION = (
    "Task-local evidence is available under egab_prior/evidence.json and egab_prior/sources.\n"
    "Use it as reference material. No EGAB route recommendation is mounted."
)
BAYESIAN_STARTUP_INSTRUCTION = (
    "Read the frozen pre-run prior in egab_prior/prior.json and prior.md before the first "
    "substantive decision.\n"
    "Treat route probabilities as initial task beliefs, not endpoint evidence or mandatory "
    "actions.\n"
    "EGAB will not update these probabilities; subsequent adaptation belongs to the research "
    "agent."
)
ALLOWED_DECISIONS = {"adopted", "modified", "merged", "deviated", "independent_route"}
ALLOWED_ARMS = {
    "BLINDED",
    "NATIVE",
    "NO_PRIOR",
    "EVIDENCE_ONLY",
    "SOFT_PRIOR",
    "UNIFORM_PRIOR",
    "LITERATURE_PRIOR",
    "EGAB_PRIOR",
    "PERMUTED_PRIOR",
}


def _make_tree_writable(root: Path) -> None:
    if not root.exists():
        return
    for path in root.rglob("*"):
        if path.is_file():
            path.chmod(stat.S_IWRITE)


def mount_prior_arm(
    arm_root: Path,
    workspace: Path,
    *,
    framework: str,
) -> dict[str, object]:
    if framework not in {"deepscientist", "autoresearch"}:
        raise ValueError(f"unsupported framework: {framework}")
    manifest_path = arm_root / "mount_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or manifest.get("contract_version") not in {
        "egab.prior_arm.v1", "egab.prior_arm.v2"
    }:
        raise ValueError("invalid mount manifest contract")
    arm = manifest.get("arm")
    if arm not in {
        "EVIDENCE_ONLY", "SOFT_PRIOR", "UNIFORM_PRIOR", "EGAB_PRIOR", "PERMUTED_PRIOR"
    }:
        raise ValueError(f"arm is not mountable through an EGAB adapter: {arm}")
    mount_files = manifest.get("mount_files")
    if not isinstance(mount_files, list) or not all(isinstance(item, str) for item in mount_files):
        raise ValueError("mount_manifest.json requires string mount_files")
    if mount_files != sorted(set(mount_files)):
        raise ValueError("mount_manifest.json mount_files must be sorted and unique")
    resolved_root = arm_root.resolve()
    for relative in mount_files:
        source = (arm_root / relative).resolve()
        try:
            source.relative_to(resolved_root)
        except ValueError as exc:
            raise ValueError(f"invalid mount file: {relative}") from exc
        if not source.is_file():
            raise ValueError(f"invalid mount file: {relative}")
    actual_hash = artifact_bundle_sha256(arm_root, mount_files)
    if actual_hash != manifest.get("artifact_bundle_sha256"):
        raise ValueError("arm artifact bundle hash mismatch")

    workspace.mkdir(parents=True, exist_ok=True)
    mount_root = workspace / "egab_prior"
    if mount_root.exists():
        raise FileExistsError(f"mount root already exists: {mount_root}")
    try:
        for relative in mount_files:
            source = arm_root / relative
            target = mount_root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        mounted_hash = artifact_bundle_sha256(mount_root, mount_files)
        if mounted_hash != actual_hash:
            raise ValueError("mounted artifact bundle hash mismatch")
        for relative in mount_files:
            os.chmod(mount_root / relative, stat.S_IREAD)
    except Exception:
        _make_tree_writable(mount_root)
        if mount_root.exists():
            shutil.rmtree(mount_root)
        raise
    return {
        "contract_version": "egab.task_prior_mount.v1",
        "framework": framework,
        "arm": arm,
        "mount_root": str(mount_root.resolve()),
        "mount_files": mount_files,
        "artifact_bundle_sha256": actual_hash,
        "evidence_snapshot_sha256": manifest["evidence_snapshot_sha256"],
        "source_package_manifest_sha256": manifest["source_package_manifest_sha256"],
        "startup_instruction": (
            EVIDENCE_ONLY_STARTUP_INSTRUCTION
            if arm == "EVIDENCE_ONLY"
            else (
                BAYESIAN_STARTUP_INSTRUCTION
                if arm in {"UNIFORM_PRIOR", "EGAB_PRIOR", "PERMUTED_PRIOR"}
                else COMMON_STARTUP_INSTRUCTION
            )
        ),
    }


def validate_prior_use_trace(trace: object, *, endpoint_status: str) -> dict[str, object]:
    result: dict[str, object] = {
        "trace_status": "missing",
        "endpoint_status": endpoint_status,
        "endpoint_valid": endpoint_status == "complete",
    }
    if trace is None:
        return result
    errors: list[str] = []
    if not isinstance(trace, dict):
        errors.append("trace must be an object")
    else:
        if trace.get("contract_version") != "egab.prior_use_trace.v2":
            errors.append("invalid contract_version")
        task_id = trace.get("task_id")
        if not isinstance(task_id, str) or not task_id:
            errors.append("task_id must be a non-empty string")
        if trace.get("arm") not in ALLOWED_ARMS:
            errors.append("invalid arm")
        round_index = trace.get("round")
        if type(round_index) is not int or round_index < 1:
            errors.append("round must be a positive integer")
        bundle_hash = trace.get("artifact_bundle_sha256")
        if not isinstance(bundle_hash, str) or re.fullmatch(r"[0-9a-f]{64}", bundle_hash) is None:
            errors.append("invalid artifact_bundle_sha256")
        if not isinstance(trace.get("prior_read"), bool):
            errors.append("prior_read must be bool")
        if trace.get("decision") not in ALLOWED_DECISIONS:
            errors.append("invalid decision")
        evidence_ids = trace.get("evidence_ids_used")
        if not isinstance(evidence_ids, list) or not all(
            isinstance(item, str) and item for item in evidence_ids
        ):
            errors.append("evidence_ids_used must be a string list")
        initial_route = trace.get("initial_route_id")
        if initial_route is not None and (not isinstance(initial_route, str) or not initial_route):
            errors.append("initial_route_id must be string or null")
        deviation_reason = trace.get("deviation_reason")
        if deviation_reason is not None and not isinstance(deviation_reason, str):
            errors.append("deviation_reason must be string or null")
        if type(trace.get("route_switch_after_feedback")) is not bool:
            errors.append("route_switch_after_feedback must be bool")
    if errors:
        return {**result, "trace_status": "malformed", "trace_errors": errors}
    assert isinstance(trace, dict)
    return {
        **result,
        "trace_status": "valid",
        "task_id": trace["task_id"],
        "arm": trace["arm"],
        "round": trace["round"],
        "artifact_bundle_sha256": trace["artifact_bundle_sha256"],
        "decision": trace["decision"],
        "prior_read": trace["prior_read"],
        "initial_route_id": trace.get("initial_route_id"),
        "evidence_ids_used": trace["evidence_ids_used"],
        "deviation_reason": trace.get("deviation_reason"),
        "route_switch_after_feedback": trace["route_switch_after_feedback"],
    }
