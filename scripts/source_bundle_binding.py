#!/usr/bin/env python3
"""Freeze and verify a content-addressed controller-side source snapshot."""

from __future__ import annotations

import hashlib
import re
import shutil
from pathlib import Path, PurePosixPath
from typing import Any

from scripts.task_belief_contracts import canonical_sha256


SOURCE_BUNDLE_BINDING_CONTRACT = "egab.source_bundle_binding.v1"
SOURCE_BUNDLE_BINDING_FIELDS = {
    "contract_version",
    "bundle_path",
    "tree_sha256",
    "source_file_count",
    "source_bytes",
    "evidence_snapshot_sha256",
    "evidence_store_sha256",
    "files",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _is_sha256(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value) is not None


def source_tree_manifest(root: Path) -> list[dict[str, object]]:
    source = root.expanduser().resolve()
    if not source.is_dir():
        raise ValueError(f"source bundle root is missing: {source}")
    files: list[dict[str, object]] = []
    for path in sorted(source.rglob("*")):
        if path.is_symlink():
            raise ValueError(f"source bundle cannot contain symlinks: {path}")
        if path.is_file():
            files.append(
                {
                    "path": path.relative_to(source).as_posix(),
                    "bytes": path.stat().st_size,
                    "sha256": _sha256(path),
                }
            )
    if not files:
        raise ValueError("source bundle must contain at least one file")
    return files


def source_tree_sha256(root: Path) -> str:
    return canonical_sha256({"files": source_tree_manifest(root)})


def validate_source_bundle_binding(
    payload: object, *, bundle_root: Path | None = None
) -> list[str]:
    if (
        not isinstance(payload, dict)
        or payload.get("contract_version") != SOURCE_BUNDLE_BINDING_CONTRACT
    ):
        return ["invalid source bundle binding contract"]
    errors: list[str] = []
    if set(payload) != SOURCE_BUNDLE_BINDING_FIELDS:
        errors.append("source bundle binding fields do not match the contract")
    for field in (
        "tree_sha256",
        "evidence_snapshot_sha256",
        "evidence_store_sha256",
    ):
        value = payload.get(field)
        if not _is_sha256(value):
            errors.append(f"source bundle binding {field} must be sha256")
    tree_hash = str(payload.get("tree_sha256") or "")
    if payload.get("bundle_path") != f"source_bundles/{tree_hash}":
        errors.append("source bundle path is not content addressed")
    files = payload.get("files")
    if not isinstance(files, list) or not files:
        errors.append("source bundle binding files must be non-empty")
        files = []
    if payload.get("source_file_count") != len(files):
        errors.append("source bundle binding file count mismatch")
    expected_bytes = sum(
        int(row.get("bytes", 0)) for row in files if isinstance(row, dict)
    )
    if payload.get("source_bytes") != expected_bytes:
        errors.append("source bundle binding byte count mismatch")
    paths: list[str] = []
    for row in files:
        if not isinstance(row, dict) or set(row) != {"path", "bytes", "sha256"}:
            errors.append("source bundle file fields do not match the contract")
            continue
        path = row.get("path")
        digest = row.get("sha256")
        size = row.get("bytes")
        safe_path = PurePosixPath(path) if isinstance(path, str) else None
        if (
            safe_path is None
            or not path
            or safe_path.is_absolute()
            or ".." in safe_path.parts
            or "\\" in path
            or ":" in safe_path.parts[0]
        ):
            errors.append("source bundle file path is unsafe")
        else:
            paths.append(path)
        if not _is_sha256(digest):
            errors.append("source bundle file sha256 is invalid")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            errors.append("source bundle file byte count is invalid")
    if len(paths) != len(set(paths)):
        errors.append("source bundle file paths must be unique")
    if files and canonical_sha256({"files": files}) != tree_hash:
        errors.append("source bundle tree hash mismatch")
    if bundle_root is not None:
        try:
            actual_files = source_tree_manifest(bundle_root)
        except ValueError as exc:
            errors.append(str(exc))
        else:
            if actual_files != files:
                errors.append("source bundle content does not match the binding")
    return errors


def freeze_source_bundle(
    *,
    source_root: Path,
    bundle_store_root: Path,
    evidence_snapshot_sha256: str,
    evidence_store_sha256: str,
) -> tuple[dict[str, object], Path]:
    source = source_root.expanduser().resolve()
    store = bundle_store_root.expanduser().resolve()
    files = source_tree_manifest(source)
    tree_hash = canonical_sha256({"files": files})
    destination = store / tree_hash
    if destination.exists():
        if source_tree_manifest(destination) != files:
            raise ValueError("existing content-addressed source bundle is corrupted")
    else:
        store.mkdir(parents=True, exist_ok=True)
        shutil.copytree(source, destination)
    binding: dict[str, object] = {
        "contract_version": SOURCE_BUNDLE_BINDING_CONTRACT,
        "bundle_path": f"source_bundles/{tree_hash}",
        "tree_sha256": tree_hash,
        "source_file_count": len(files),
        "source_bytes": sum(int(row["bytes"]) for row in files),
        "evidence_snapshot_sha256": evidence_snapshot_sha256,
        "evidence_store_sha256": evidence_store_sha256,
        "files": files,
    }
    errors = validate_source_bundle_binding(binding, bundle_root=destination)
    if errors:
        raise ValueError("; ".join(errors))
    return binding, destination
