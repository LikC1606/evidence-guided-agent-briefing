#!/usr/bin/env python3
"""Prepare and freeze matched task-prior smoke cell workspaces."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path, PurePosixPath
from typing import Any

from scripts.generate_prior_arm_artifacts import artifact_bundle_sha256


ARMS = {
    "NO_PRIOR",
    "EVIDENCE_ONLY",
    "SOFT_PRIOR",
    "UNIFORM_PRIOR",
    "EGAB_PRIOR",
    "PERMUTED_PRIOR",
}
EMPTY_SHA256 = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
FORBIDDEN_MOUNT_PARTS = {".git", ".compiler", "search"}


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)


def _safe_relative(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("relative path must be a string")
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or str(path) in {"", "."}:
        raise ValueError(f"unsafe relative path: {value}")
    return path.as_posix()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_job(job: dict[str, object]) -> None:
    arm = job.get("arm")
    if arm not in ARMS:
        raise ValueError(f"unsupported arm: {arm}")
    if job.get("automatic_retry") is not False:
        raise ValueError("automatic retry must be disabled")
    edits = job.get("allowed_edit_surface")
    if not isinstance(edits, list) or not edits:
        raise ValueError("allowed edit surface is missing")
    for path in edits:
        _safe_relative(path)


def _mount_prior(job: dict[str, object], arm_root: Path | None, workspace: Path) -> dict[str, Any]:
    arm = str(job["arm"])
    if arm == "NO_PRIOR":
        if arm_root is not None:
            raise ValueError("NO_PRIOR must not receive an arm root")
        if job.get("artifact_bundle_sha256") != EMPTY_SHA256:
            raise ValueError("NO_PRIOR artifact hash is not empty")
        return {"mount_dir": None, "mount_files": [], "artifact_bundle_sha256": EMPTY_SHA256}
    if arm_root is None:
        raise ValueError(f"{arm} arm root is required")
    root = arm_root.expanduser().resolve()
    manifest_path = root / "mount_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("arm") != arm:
        raise ValueError("arm manifest identity mismatch")
    for field in ("artifact_bundle_sha256", "evidence_snapshot_sha256"):
        if manifest.get(field) != job.get(field):
            raise ValueError(f"arm manifest {field} mismatch")
    files = manifest.get("mount_files")
    if not isinstance(files, list):
        raise ValueError("arm mount file list is invalid")
    actual_bundle = artifact_bundle_sha256(root, files)
    if actual_bundle != manifest.get("artifact_bundle_sha256"):
        raise ValueError("arm artifact bundle hash mismatch")
    mount = workspace / "egab_prior"
    for item in files:
        relative = _safe_relative(item)
        if FORBIDDEN_MOUNT_PARTS & set(PurePosixPath(relative).parts):
            raise ValueError(f"forbidden prior mount path: {relative}")
        source = root.joinpath(*PurePosixPath(relative).parts)
        if not source.is_file():
            raise FileNotFoundError(f"prior mount source is missing: {relative}")
        destination = mount.joinpath(*PurePosixPath(relative).parts)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    mounted_bundle = artifact_bundle_sha256(mount, files)
    if mounted_bundle != actual_bundle:
        raise ValueError("mounted artifact bundle hash mismatch")
    return {
        "mount_dir": "egab_prior",
        "mount_files": sorted(str(item) for item in files),
        "artifact_bundle_sha256": manifest["artifact_bundle_sha256"],
        "evidence_snapshot_sha256": manifest["evidence_snapshot_sha256"],
    }


def _round_contract(job: dict[str, object], round_index: int, mount: dict[str, Any]) -> dict[str, Any]:
    return {
        "contract_version": "egab.task_prior_agent_round.v1",
        "job_id": job["job_id"],
        "phase": job["phase"],
        "task_id": job["task_id"],
        "framework": job["framework"],
        "seed": job["seed"],
        "arm": job["arm"],
        "round": round_index,
        "round_budget": job["rounds"],
        "model": job["model"],
        "reasoning_effort": job["reasoning_effort"],
        "automatic_retry": False,
        "allowed_edit_surface": list(job["allowed_edit_surface"]),
        "prior_mount": mount["mount_dir"],
        "prior_mount_files": mount["mount_files"],
        "artifact_bundle_sha256": mount["artifact_bundle_sha256"],
        "evidence_snapshot_sha256": job.get("evidence_snapshot_sha256"),
        "starting_code_sha256": job["starting_code_sha256"],
        "starting_data_sha256": job["starting_data_sha256"],
        "evaluator_sha256": job["evaluator_sha256"],
        "hidden_data_sha256": job["hidden_data_sha256"],
        "launcher_sha256": job["launcher_sha256"],
        "trace_required_for_endpoint": False,
    }


def prepare_cell_workspace(
    job: dict[str, object],
    agent_seed: Path,
    arm_root: Path | None,
    cell_root: Path,
) -> Path:
    _validate_job(job)
    cell = cell_root.expanduser().resolve()
    if cell.exists():
        raise FileExistsError(f"cell root already exists: {cell}")
    seed = agent_seed.expanduser().resolve()
    if not (seed / "program.md").is_file():
        raise FileNotFoundError("agent seed program is missing")
    if not (seed / "task_contract.json").is_file():
        raise FileNotFoundError("agent seed task contract is missing")
    if (seed / "egab_prior").exists():
        raise ValueError("seed contains an EGAB prior mount")
    workspace = cell / "workspace"
    shutil.copytree(seed, workspace)
    mount = _mount_prior(job, arm_root, workspace)
    _write_json(workspace / "run_contract.json", _round_contract(job, 1, mount))
    _write_json(
        cell / "cell_manifest.json",
        {
            "contract_version": "egab.task_prior_cell.v1",
            "job": job,
            "prior_mount": mount,
            "workspace": str(workspace),
        },
    )
    return workspace


def prepare_round(
    workspace: Path,
    job: dict[str, object],
    round_index: int,
    *,
    previous_metrics: Path | None = None,
) -> Path:
    _validate_job(job)
    root = workspace.expanduser().resolve()
    contract_path = root / "run_contract.json"
    current = json.loads(contract_path.read_text(encoding="utf-8"))
    mount = {
        "mount_dir": current.get("prior_mount"),
        "mount_files": current.get("prior_mount_files", []),
        "artifact_bundle_sha256": current.get("artifact_bundle_sha256"),
    }
    if round_index > 1:
        if previous_metrics is None or not previous_metrics.is_file():
            raise FileNotFoundError("previous round metrics are required")
        shutil.copy2(previous_metrics, root / "previous_metrics.json")
        ledger = root / "round_ledger.md"
        if not ledger.is_file():
            raise FileNotFoundError("previous round ledger is missing")
        shutil.copy2(ledger, root / "previous_round_ledger.md")
        trace = root / "prior_use_trace.json"
        if trace.is_file():
            shutil.copy2(trace, root / "previous_prior_use_trace.json")
        ledger.unlink()
        if trace.is_file():
            trace.unlink()
    _write_json(contract_path, _round_contract(job, round_index, mount))
    return contract_path


def freeze_round_outputs(
    workspace: Path,
    cell_root: Path,
    round_index: int,
    allowed_edit_surface: list[str],
) -> Path:
    root = workspace.expanduser().resolve()
    frozen = cell_root.expanduser().resolve() / "rounds" / f"round_{round_index:03d}"
    if frozen.exists():
        raise FileExistsError(f"frozen round already exists: {frozen}")
    frozen.mkdir(parents=True)
    names = [
        *(_safe_relative(path) for path in allowed_edit_surface),
        "round_ledger.md",
        "prior_use_trace.json",
        "agent_round_status.json",
        "run_contract.json",
    ]
    for relative in (
        "autoresearch_stdout.jsonl",
        "autoresearch_stderr.log",
        "deepscientist_stdout.log",
        "deepscientist_stderr.log",
        "deepscientist_session.jsonl",
    ):
        if (root / relative).is_file():
            names.append(relative)
    artifact_index = root / "artifacts" / "_index.jsonl"
    if artifact_index.is_file():
        names.append("artifacts/_index.jsonl")
    artifact_runs = root / "artifacts" / "runs"
    if artifact_runs.is_dir():
        names.extend(
            path.relative_to(root).as_posix()
            for path in sorted(artifact_runs.glob("run-*.json"))
            if path.is_file()
        )
    records = []
    for relative in names:
        source = root.joinpath(*PurePosixPath(relative).parts)
        if not source.is_file():
            if relative == "prior_use_trace.json":
                continue
            raise FileNotFoundError(f"round output is missing: {relative}")
        destination = frozen.joinpath(*PurePosixPath(relative).parts)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        records.append({"path": relative, "sha256": _sha256(destination)})
    sessions = root / ".ds" / "codex-home" / "sessions"
    if sessions.is_dir():
        for source in sorted(sessions.rglob("*.jsonl")):
            relative = Path("agent_sessions") / source.relative_to(sessions)
            destination = frozen / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            records.append(
                {"path": relative.as_posix(), "sha256": _sha256(destination)}
            )
    _write_json(
        frozen / "freeze_manifest.json",
        {"contract_version": "egab.task_prior_round_freeze.v1", "files": records},
    )
    return frozen
