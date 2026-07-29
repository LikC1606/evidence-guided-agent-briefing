#!/usr/bin/env python3
"""Generate isolated four-arm bundles for dynamic task-belief experiments."""

from __future__ import annotations

import hashlib
import json
import shutil
import sys
from pathlib import Path, PurePosixPath
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_task_belief_packet import (
    build_belief_packet,
    build_control_packet,
    render_belief_packet_markdown,
)
from scripts.freeze_task_prior import verify_task_prior
from scripts.generate_prior_arm_artifacts import artifact_bundle_sha256
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


ARM_CONTRACT = "egab.task_belief_arm.v1"
ARMS = ("NATIVE", "STATIC_EGAB", "DYNAMIC_EGAB", "SHUFFLED_DYNAMIC")
FORBIDDEN_EVALUATOR_FILE_FRAGMENTS = (
    "evaluator",
    "answer_key",
    "hidden_metric",
    "private_label",
    "test_label",
)


def _load_json(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"expected JSON object: {path}")
    return payload


def _package_bytes(root: Path) -> int:
    return sum(
        path.stat().st_size
        for path in root.rglob("*")
        if path.is_file() and path.name != "manifest.json"
    )


def _reject_symlinks(root: Path) -> None:
    if any(path.is_symlink() for path in root.rglob("*")):
        raise ValueError(f"task-belief package contains symlink: {root}")


def _reject_hidden_evaluator_files(root: Path) -> None:
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        normalized = path.name.lower().replace("-", "_").replace(" ", "_")
        if any(fragment in normalized for fragment in FORBIDDEN_EVALUATOR_FILE_FRAGMENTS):
            relative = path.relative_to(root).as_posix()
            raise ValueError(f"task-belief package contains hidden evaluator file: {relative}")


def _source_count(root: Path) -> int:
    evidence = _load_json(root / "evidence.json")
    sources = evidence.get("sources")
    if not isinstance(sources, list):
        raise ValueError("evidence sources must be a list")
    return len(sources)


def _verify_package(root: Path) -> None:
    _reject_symlinks(root)
    _reject_hidden_evaluator_files(root)
    report = verify_task_prior(root)
    if report.get("status") != "ok":
        raise ValueError(f"task-belief package verification failed: {root}")
    for relative in (
        "claims.json",
        "claim_audit.json",
        "belief_states/round_000.json",
        "evidence.json",
        "manifest.json",
    ):
        if not (root / relative).is_file():
            raise FileNotFoundError(f"task-belief package file missing: {relative}")


def _copy_file(root: Path, output: Path, relative: str) -> str:
    path = PurePosixPath(relative)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"unsafe package path: {relative}")
    source = root.joinpath(*path.parts)
    if not source.is_file() or source.is_symlink():
        raise FileNotFoundError(f"package source missing or unsafe: {relative}")
    destination = output.joinpath(*path.parts)
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    return path.as_posix()


def _treatment_package_files(root: Path, claims: dict[str, Any]) -> list[str]:
    files = {
        "claims.json",
        "claim_audit.json",
        "evidence.json",
        "belief_states/round_000.json",
    }
    rows = claims.get("claims")
    if not isinstance(rows, list):
        raise ValueError("claims rows are missing")
    for row in rows:
        if not isinstance(row, dict):
            continue
        locators = row.get("source_locators")
        if not isinstance(locators, list):
            continue
        for locator in locators:
            if not isinstance(locator, dict):
                continue
            relative = str(locator.get("path", ""))
            files.add(relative)
            parts = PurePosixPath(relative).parts
            if len(parts) >= 2 and parts[0] == "sources":
                source_record = f"sources/{parts[1]}/source.json"
                if (root / source_record).is_file():
                    files.add(source_record)
    evidence = _load_json(root / "evidence.json")
    for source in evidence.get("sources", []):
        if not isinstance(source, dict):
            raise ValueError("evidence source row must be an object")
        raw_source_id = str(source.get("source_id", ""))
        source_id = PurePosixPath(raw_source_id)
        if (
            source_id.is_absolute()
            or len(source_id.parts) != 1
            or str(source_id) in {"", ".", ".."}
            or any(value in raw_source_id for value in ("/", "\\", ":"))
        ):
            raise ValueError(f"unsafe source ID: {source_id}")
        source_root = root / "sources" / str(source_id)
        if not source_root.is_dir():
            raise FileNotFoundError(f"declared source directory missing: {source_id}")
        files.update(
            path.relative_to(root).as_posix()
            for path in source_root.rglob("*")
            if path.is_file()
        )
    return sorted(files)


def _mounted_bytes(root: Path, mount_files: list[str]) -> int:
    return sum(root.joinpath(*PurePosixPath(path).parts).stat().st_size for path in mount_files)


def _materialize_treatment(
    package: Path,
    output: Path,
    available_capabilities: list[str],
) -> list[str]:
    claims = _load_json(package / "claims.json")
    state = _load_json(package / "belief_states" / "round_000.json")
    copied = [
        _copy_file(package, output, relative)
        for relative in _treatment_package_files(package, claims)
    ]
    packet = build_belief_packet(
        state,
        claims,
        maximum_claims=2,
        available_capabilities=available_capabilities,
    )
    atomic_write_json(output / "belief_packet.json", packet)
    (output / "belief_packet.md").write_text(
        render_belief_packet_markdown(packet), encoding="utf-8"
    )
    copied.extend(["belief_packet.json", "belief_packet.md"])
    return sorted(copied)


def _materialize_shuffled_treatment(
    package: Path,
    output: Path,
    *,
    target_task_id: str,
    provenance: dict[str, Any],
) -> list[str]:
    source_claims = _load_json(package / "claims.json")
    source_state = _load_json(package / "belief_states" / "round_000.json")
    copied = [
        _copy_file(package, output, relative)
        for relative in _treatment_package_files(package, source_claims)
    ]
    mounted_claims = json.loads(json.dumps(source_claims))
    mounted_claims["task_id"] = target_task_id
    mounted_state = json.loads(json.dumps(source_state))
    mounted_state["task_id"] = target_task_id
    mounted_state["claims_sha256"] = canonical_sha256(mounted_claims)
    mounted_audit = _load_json(package / "claim_audit.json")
    mounted_audit["task_id"] = target_task_id
    if "claims_sha256" in mounted_audit:
        mounted_audit["claims_sha256"] = canonical_sha256(mounted_claims)
    atomic_write_json(output / "claims.json", mounted_claims)
    atomic_write_json(output / "belief_states" / "round_000.json", mounted_state)
    atomic_write_json(output / "claim_audit.json", mounted_audit)
    packet = build_belief_packet(
        mounted_state,
        mounted_claims,
        maximum_claims=2,
        available_capabilities=None,
        fixture_mode=len(mounted_claims.get("claims", [])) < 5,
    )
    atomic_write_json(output / "belief_packet.json", packet)
    (output / "belief_packet.md").write_text(
        render_belief_packet_markdown(packet), encoding="utf-8"
    )
    source_rows_sha256 = canonical_sha256(source_claims["claims"])
    mounted_rows_sha256 = canonical_sha256(mounted_claims["claims"])
    semantics = {
        "contract_version": "egab.shuffled_prior_semantics.v1",
        "source_task_id": provenance["source_task_id"],
        "target_task_id": target_task_id,
        "claim_semantics_task_id": provenance["claim_semantics_task_id"],
        "semantic_rewrite": False,
        "source_claim_rows_sha256": source_rows_sha256,
        "mounted_claim_rows_sha256": mounted_rows_sha256,
    }
    if source_rows_sha256 != mounted_rows_sha256:
        raise ValueError("shuffled claim semantics changed during target rebinding")
    atomic_write_json(output / "shuffle_semantics.json", semantics)
    copied.extend(
        ["belief_packet.json", "belief_packet.md", "shuffle_semantics.json"]
    )
    return sorted(set(copied))


def generate_task_belief_arms(
    correct_package: Path,
    shuffled_package: Path,
    output_root: Path,
) -> dict[str, dict[str, object]]:
    correct = correct_package.expanduser().resolve()
    shuffled = shuffled_package.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if output.exists():
        raise FileExistsError(f"task-belief arm output already exists: {output}")
    _verify_package(correct)
    _verify_package(shuffled)
    correct_claims = _load_json(correct / "claims.json")
    shuffled_claims = _load_json(shuffled / "claims.json")
    target_task_id = str(correct_claims.get("task_id", ""))
    if not target_task_id:
        raise ValueError("correct package must declare a target task")
    target_contract = _load_json(correct / "task_contract.json")
    raw_capabilities = target_contract.get("available_capabilities")
    if not isinstance(raw_capabilities, list) or not raw_capabilities or not all(
        isinstance(item, str) and item.strip() for item in raw_capabilities
    ):
        raise ValueError("target task contract requires available_capabilities")
    available_capabilities = sorted({item.strip() for item in raw_capabilities})
    provenance_path = shuffled / "shuffle_provenance.json"
    if not provenance_path.is_file():
        raise ValueError("shuffled package requires shuffle_provenance.json")
    provenance = _load_json(provenance_path)
    if (
        provenance.get("contract_version") != "egab.task_belief_shuffle.v1"
        or provenance.get("target_task_id") != target_task_id
        or provenance.get("source_task_id") == target_task_id
        or provenance.get("claim_semantics_task_id")
        != provenance.get("source_task_id")
        or provenance.get("semantic_rewrite") is not False
        or shuffled_claims.get("task_id") != provenance.get("source_task_id")
        or provenance.get("selection_frozen_before_treatment") is not True
    ):
        raise ValueError("shuffle_provenance contract is invalid")
    if abs(_source_count(correct) - _source_count(shuffled)) > 1:
        raise ValueError("correct and shuffled source-count mismatch")
    correct_bytes = _package_bytes(correct)
    shuffled_bytes = _package_bytes(shuffled)
    if max(correct_bytes, shuffled_bytes) > 1.2 * min(correct_bytes, shuffled_bytes):
        raise ValueError("correct and shuffled package-size mismatch exceeds 20%")

    output.mkdir(parents=True)
    manifests: dict[str, dict[str, object]] = {}
    for arm in ARMS:
        arm_root = output / arm
        arm_root.mkdir()
        if arm == "NATIVE":
            control = build_control_packet(target_task_id, 1)
            atomic_write_json(arm_root / "control_packet.json", control)
            mount_files = ["control_packet.json"]
            source_task_id = target_task_id
            source_manifest = correct / "manifest.json"
        else:
            source = shuffled if arm == "SHUFFLED_DYNAMIC" else correct
            source_task_id = (
                str(provenance["source_task_id"])
                if arm == "SHUFFLED_DYNAMIC"
                else target_task_id
            )
            mount_files = (
                _materialize_shuffled_treatment(
                    source,
                    arm_root,
                    target_task_id=target_task_id,
                    provenance=provenance,
                )
                if arm == "SHUFFLED_DYNAMIC"
                else _materialize_treatment(
                    source,
                    arm_root,
                    available_capabilities,
                )
            )
            source_manifest = source / "manifest.json"
        manifest: dict[str, object] = {
            "contract_version": ARM_CONTRACT,
            "arm": arm,
            "target_task_id": target_task_id,
            "source_task_id": source_task_id,
            "dynamic_update": arm == "DYNAMIC_EGAB",
            "model_calls_per_round": 1,
            "proposal_space": "open",
            "prior_timing": "startup",
            "maximum_packet_claims": 2,
            "available_capabilities": available_capabilities,
            "eta": 0.5,
            "automatic_retry": False,
            "online_web_retrieval": False,
            "mount_files": mount_files,
            "source_package_manifest_sha256": hashlib.sha256(
                source_manifest.read_bytes()
            ).hexdigest(),
            "artifact_bundle_sha256": artifact_bundle_sha256(arm_root, mount_files),
            "mounted_source_count": 0 if arm == "NATIVE" else _source_count(source),
            "mounted_bytes": _mounted_bytes(arm_root, mount_files),
        }
        atomic_write_json(arm_root / "mount_manifest.json", manifest)
        manifests[arm] = manifest
    correct_mounted = int(manifests["DYNAMIC_EGAB"]["mounted_bytes"])
    shuffled_mounted = int(manifests["SHUFFLED_DYNAMIC"]["mounted_bytes"])
    if max(correct_mounted, shuffled_mounted) > 1.2 * min(
        correct_mounted, shuffled_mounted
    ):
        raise ValueError("correct and shuffled mounted-size mismatch exceeds 20%")
    if (
        manifests["DYNAMIC_EGAB"]["mounted_source_count"]
        != manifests["SHUFFLED_DYNAMIC"]["mounted_source_count"]
    ):
        raise ValueError("correct and shuffled mounted-source-count mismatch")
    return manifests
