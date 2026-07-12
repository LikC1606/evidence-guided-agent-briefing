#!/usr/bin/env python3
"""Build and validate preregistered task-prior experiment matrices."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import tarfile
import tempfile
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath
from typing import Any


RUN_MATRIX_CONTRACT = "egab.task_prior_run_matrix.v1"
SNAPSHOT_CONTRACT = "egab.task_snapshot_manifest.v1"
SNAPSHOT_SPEC_CONTRACT = "egab.task_snapshot_spec.v1"
SOFT_PRIOR_ARMS = ["NO_PRIOR", "EVIDENCE_ONLY", "SOFT_PRIOR"]
BAYESIAN_PRIOR_ARMS = ["NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"]
THEORY_ALIGNED_PRIOR_ARMS = [*BAYESIAN_PRIOR_ARMS, "PERMUTED_PRIOR"]
SHA256_RE = re.compile(r"[0-9a-f]{64}")


def _require_sha256(value: object, field: str) -> str:
    if not isinstance(value, str) or SHA256_RE.fullmatch(value) is None:
        raise ValueError(f"{field} must be a lowercase SHA-256")
    return value


def _canonical_sha256(payload: dict[str, object]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _is_within(path: PurePath, root: PurePath) -> bool:
    try:
        path.relative_to(root)
    except ValueError:
        return False
    return True


def _manifest_root(value: str) -> PurePath:
    return PureWindowsPath(value) if re.match(r"^[A-Za-z]:[/\\]", value) else PurePosixPath(value)


def _validate_relative_files(files: object, field: str) -> list[str]:
    if not isinstance(files, list) or not all(isinstance(item, str) for item in files):
        raise ValueError(f"{field} must be a list of relative paths")
    normalized: list[str] = []
    for item in files:
        path = PurePosixPath(item)
        if path.is_absolute() or ".." in path.parts or str(path) in {"", "."}:
            raise ValueError(f"{field} contains an unsafe path: {item}")
        normalized.append(path.as_posix())
    if len(normalized) != len(set(normalized)):
        raise ValueError(f"{field} contains duplicate paths")
    return normalized


def validate_snapshot_manifest(manifest: dict[str, object]) -> dict[str, object]:
    if manifest.get("contract_version") != SNAPSHOT_CONTRACT:
        raise ValueError("unsupported snapshot manifest contract")
    task_id = manifest.get("task_id")
    if not isinstance(task_id, str) or not task_id:
        raise ValueError("snapshot task_id is required")
    repo_commit = manifest.get("repo_commit")
    if not isinstance(repo_commit, str) or re.fullmatch(r"[0-9a-f]{40}", repo_commit) is None:
        raise ValueError("repo_commit must be a lowercase Git commit")

    agent_root_raw = manifest.get("agent_workspace_root")
    owner_root_raw = manifest.get("owner_evaluator_root")
    if not isinstance(agent_root_raw, str) or not isinstance(owner_root_raw, str):
        raise ValueError("snapshot roots must be strings")
    agent_root = _manifest_root(agent_root_raw)
    owner_root = _manifest_root(owner_root_raw)
    if not agent_root.is_absolute() or not owner_root.is_absolute():
        raise ValueError("snapshot roots must be absolute")
    if _is_within(owner_root, agent_root) or _is_within(agent_root, owner_root):
        raise ValueError("owner evaluator root must be outside the agent workspace")

    for field in (
        "starting_code_sha256",
        "starting_data_sha256",
        "evaluator_sha256",
        "hidden_data_sha256",
        "launcher_sha256",
    ):
        _require_sha256(manifest.get(field), field)

    _validate_relative_files(manifest.get("agent_visible_files"), "agent_visible_files")
    _validate_relative_files(manifest.get("owner_only_files"), "owner_only_files")
    return manifest


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _bundle_sha256(rows: list[dict[str, object]]) -> str:
    normalized = sorted(rows, key=lambda row: str(row["path"]))
    return hashlib.sha256(
        json.dumps(normalized, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _file_row(path: Path, relative: str) -> dict[str, object]:
    return {"path": relative, "bytes": path.stat().st_size, "sha256": _file_sha256(path)}


def _safe_destination(root: Path, relative: object) -> tuple[Path, str]:
    if not isinstance(relative, str):
        raise ValueError("snapshot destination must be a relative path")
    posix = PurePosixPath(relative)
    if posix.is_absolute() or ".." in posix.parts or str(posix) in {"", "."}:
        raise ValueError(f"unsafe snapshot destination: {relative}")
    normalized = posix.as_posix()
    destination = root.joinpath(*posix.parts)
    return destination, normalized


def _extract_git_commit(repo: Path, commit: str, destination: Path) -> None:
    check = subprocess.run(
        ["git", "-C", str(repo), "cat-file", "-e", f"{commit}^{{commit}}"],
        capture_output=True,
        text=True,
        check=False,
    )
    if check.returncode != 0:
        raise ValueError(f"pinned commit is unavailable in source repository: {commit}")
    destination.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as temporary:
        archive = Path(temporary) / "repo.tar"
        completed = subprocess.run(
            [
                "git",
                "-C",
                str(repo),
                "archive",
                "--format=tar",
                f"--output={archive}",
                commit,
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode != 0:
            raise ValueError(f"git archive failed for pinned commit: {completed.stderr.strip()}")
        with tarfile.open(archive, "r") as tar:
            for member in tar.getmembers():
                relative = PurePosixPath(member.name)
                if relative.is_absolute() or ".." in relative.parts:
                    raise ValueError(f"unsafe path in Git archive: {member.name}")
                target = destination.joinpath(*relative.parts)
                if member.isdir():
                    target.mkdir(parents=True, exist_ok=True)
                    continue
                if not member.isfile():
                    raise ValueError(f"unsupported non-file in Git archive: {member.name}")
                target.parent.mkdir(parents=True, exist_ok=True)
                source = tar.extractfile(member)
                if source is None:
                    raise ValueError(f"unable to read Git archive member: {member.name}")
                with target.open("wb") as stream:
                    shutil.copyfileobj(source, stream)


def _copy_entries(
    entries: object,
    destination_root: Path,
    allowed_groups: set[str],
) -> dict[str, list[dict[str, object]]]:
    if not isinstance(entries, list):
        raise ValueError("snapshot file entries must be a list")
    grouped = {group: [] for group in allowed_groups}
    seen: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("snapshot file entry must be an object")
        source_raw = entry.get("source")
        group = entry.get("group")
        if not isinstance(source_raw, str) or group not in allowed_groups:
            raise ValueError("snapshot file entry has an invalid source or group")
        source = Path(source_raw).expanduser().resolve()
        if not source.is_file():
            raise ValueError(f"snapshot source file is missing: {source}")
        destination, relative = _safe_destination(destination_root, entry.get("destination"))
        if relative in seen:
            raise ValueError(f"duplicate snapshot destination: {relative}")
        seen.add(relative)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        grouped[str(group)].append(_file_row(destination, relative))
    return grouped


def _repo_rows(repo_root: Path, data_paths: object) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    normalized_data = _validate_relative_files(data_paths, "repo_data_paths")
    data_prefixes = [PurePosixPath(path) for path in normalized_data]
    code_rows: list[dict[str, object]] = []
    data_rows: list[dict[str, object]] = []
    for path in sorted(item for item in repo_root.rglob("*") if item.is_file()):
        relative = path.relative_to(repo_root).as_posix()
        relative_path = PurePosixPath(relative)
        row = _file_row(path, f"repo/{relative}")
        is_data = any(
            relative_path == prefix or _is_within(relative_path, prefix)
            for prefix in data_prefixes
        )
        (data_rows if is_data else code_rows).append(row)
    return code_rows, data_rows


def materialize_snapshot(spec: dict[str, object], output_root: Path) -> dict[str, object]:
    """Create a clean task snapshot from one pinned Git tree and fixture allowlists."""
    if spec.get("contract_version") != SNAPSHOT_SPEC_CONTRACT:
        raise ValueError("unsupported snapshot spec contract")
    task_id = spec.get("task_id")
    repo_source_raw = spec.get("repo_source")
    commit = spec.get("repo_commit")
    if not isinstance(task_id, str) or not task_id:
        raise ValueError("snapshot spec task_id is required")
    if not isinstance(repo_source_raw, str):
        raise ValueError("snapshot spec repo_source is required")
    if not isinstance(commit, str) or re.fullmatch(r"[0-9a-f]{40}", commit) is None:
        raise ValueError("snapshot spec repo_commit is invalid")
    repo_source = Path(repo_source_raw).expanduser().resolve()
    if not repo_source.is_dir():
        raise ValueError(f"source repository is missing: {repo_source}")

    output_root = output_root.expanduser().resolve()
    if output_root.exists():
        raise FileExistsError(f"snapshot output already exists: {output_root}")
    agent_root = output_root / "agent_seed"
    owner_root = output_root / "owner_eval"
    try:
        output_root.mkdir(parents=True)
        _extract_git_commit(repo_source, commit, agent_root / "repo")
        if spec.get("copy_repo_to_owner") is True:
            _extract_git_commit(repo_source, commit, owner_root / "repo")
        else:
            owner_root.mkdir(parents=True)

        code_rows, data_rows = _repo_rows(agent_root / "repo", spec.get("repo_data_paths", []))
        agent_groups = _copy_entries(
            spec.get("agent_files", []), agent_root, {"code", "data", "instruction"}
        )
        owner_groups = _copy_entries(
            spec.get("owner_files", []),
            owner_root,
            {"evaluator", "hidden_data", "launcher"},
        )
        code_rows.extend(agent_groups["code"])
        data_rows.extend(agent_groups["data"])

        agent_files = sorted(
            path.relative_to(agent_root).as_posix()
            for path in agent_root.rglob("*")
            if path.is_file()
        )
        owner_files = sorted(
            path.relative_to(owner_root).as_posix()
            for path in owner_root.rglob("*")
            if path.is_file()
        )
        manifest: dict[str, object] = {
            "contract_version": SNAPSHOT_CONTRACT,
            "task_id": task_id,
            "repo_commit": commit,
            "agent_workspace_root": agent_root.as_posix(),
            "owner_evaluator_root": owner_root.as_posix(),
            "starting_code_sha256": _bundle_sha256(code_rows),
            "starting_data_sha256": _bundle_sha256(data_rows),
            "evaluator_sha256": _bundle_sha256(owner_groups["evaluator"]),
            "hidden_data_sha256": _bundle_sha256(owner_groups["hidden_data"]),
            "launcher_sha256": _bundle_sha256(owner_groups["launcher"]),
            "instruction_sha256": _bundle_sha256(agent_groups["instruction"]),
            "agent_visible_files": agent_files,
            "owner_only_files": owner_files,
            "provenance": {
                "repo_source": repo_source.as_posix(),
                "repo_materialization": "git archive",
            },
        }
        validate_snapshot_manifest(manifest)
        (output_root / "manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        return manifest
    except Exception:
        if output_root.exists():
            shutil.rmtree(output_root)
        raise


def verify_agent_snapshot(
    spec: dict[str, object], agent_root: Path, manifest: dict[str, object]
) -> dict[str, str]:
    """Recompute agent-visible snapshot hashes after transfer or copying."""
    validate_snapshot_manifest(manifest)
    if spec.get("contract_version") != SNAPSHOT_SPEC_CONTRACT:
        raise ValueError("unsupported snapshot spec contract")
    if spec.get("task_id") != manifest.get("task_id"):
        raise ValueError("snapshot spec and manifest task mismatch")
    root = agent_root.expanduser().resolve()
    repo = root / "repo"
    if not repo.is_dir():
        raise ValueError("agent snapshot repository is missing")
    entries = spec.get("agent_files", [])
    if not isinstance(entries, list):
        raise ValueError("agent snapshot entries must be a list")
    injected_paths = {
        PurePosixPath(str(entry.get("destination"))).as_posix()
        for entry in entries
        if isinstance(entry, dict)
        and PurePosixPath(str(entry.get("destination"))).parts[:1] == ("repo",)
    }
    code_rows, data_rows = _repo_rows(repo, spec.get("repo_data_paths", []))
    code_rows = [row for row in code_rows if row["path"] not in injected_paths]
    data_rows = [row for row in data_rows if row["path"] not in injected_paths]
    instruction_rows: list[dict[str, object]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError("agent snapshot entry must be an object")
        destination, relative = _safe_destination(root, entry.get("destination"))
        if not destination.is_file():
            raise ValueError(f"agent snapshot file is missing: {relative}")
        row = _file_row(destination, relative)
        group = entry.get("group")
        if group == "code":
            code_rows.append(row)
        elif group == "data":
            data_rows.append(row)
        elif group == "instruction":
            instruction_rows.append(row)
        else:
            raise ValueError(f"unsupported agent snapshot group: {group}")

    actual_files = sorted(
        path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()
    )
    if actual_files != manifest.get("agent_visible_files"):
        raise ValueError("agent-visible file inventory mismatch")
    code_hash = _bundle_sha256(code_rows)
    data_hash = _bundle_sha256(data_rows)
    instruction_hash = _bundle_sha256(instruction_rows)
    if code_hash != manifest.get("starting_code_sha256"):
        raise ValueError(
            "starting code hash mismatch: "
            f"expected {manifest.get('starting_code_sha256')}, got {code_hash}"
        )
    if data_hash != manifest.get("starting_data_sha256"):
        raise ValueError("starting data hash mismatch")
    if instruction_hash != manifest.get("instruction_sha256"):
        raise ValueError("instruction hash mismatch")
    return {
        "status": "ok",
        "starting_code_sha256": code_hash,
        "starting_data_sha256": data_hash,
        "instruction_sha256": instruction_hash,
    }


def _arm_order(experiment: str, task_id: str, framework: str, seed: int, arms: list[str]) -> list[str]:
    def key(arm: str) -> str:
        value = f"{experiment}|{task_id}|{framework}|{seed}|{arm}"
        return hashlib.sha256(value.encode("utf-8")).hexdigest()

    return sorted(arms, key=key)


def _phase_contract(contract: dict[str, object], task: dict[str, object], phase: str) -> tuple[list[int], int]:
    if phase == "smoke":
        smoke = contract.get("smoke")
        if not isinstance(smoke, dict):
            raise ValueError("smoke contract is missing")
        return [int(smoke["seed"])], int(smoke["rounds"])
    if phase == "confirmatory":
        seeds = task.get("seeds")
        if not isinstance(seeds, list) or not seeds:
            raise ValueError("task seeds are missing")
        return [int(seed) for seed in seeds], int(task["rounds"])
    raise ValueError(f"unsupported experiment phase: {phase}")


def build_run_matrix(
    contract: dict[str, object],
    snapshots: dict[str, dict[str, object]],
    packages: dict[str, dict[str, dict[str, object]]],
    *,
    phase: str,
) -> dict[str, object]:
    experiment = contract.get("experiment_name")
    arms = contract.get("arms")
    frameworks = contract.get("frameworks")
    tasks = contract.get("tasks")
    models = contract.get("models")
    integrity = contract.get("integrity")
    if not isinstance(experiment, str) or not experiment:
        raise ValueError("experiment_name is required")
    if not isinstance(arms, list) or tuple(arms) not in {
        tuple(SOFT_PRIOR_ARMS),
        tuple(BAYESIAN_PRIOR_ARMS),
        tuple(THEORY_ALIGNED_PRIOR_ARMS),
    }:
        raise ValueError("task-prior experiment arms are not canonical")
    if not isinstance(frameworks, list) or not all(isinstance(item, str) for item in frameworks):
        raise ValueError("framework list is invalid")
    if not isinstance(tasks, list) or not all(isinstance(item, dict) for item in tasks):
        raise ValueError("task list is invalid")
    if not isinstance(models, dict) or not isinstance(models.get("downstream_execution"), dict):
        raise ValueError("downstream model contract is missing")
    execution_model = models["downstream_execution"]
    if models.get("fallback_allowed") is not False:
        raise ValueError("model fallback must be disabled")
    if not isinstance(integrity, dict) or integrity.get("automatic_retry") is not False:
        raise ValueError("automatic retry must be disabled")

    jobs: list[dict[str, object]] = []
    for task in tasks:
        task_id = task.get("task_id")
        if not isinstance(task_id, str) or not task_id:
            raise ValueError("task_id is required")
        edit_surface = task.get("allowed_edit_surface")
        if not isinstance(edit_surface, list) or not edit_surface:
            raise ValueError(f"allowed edit surface is missing for {task_id}")
        _validate_relative_files(edit_surface, f"{task_id} allowed_edit_surface")
        snapshot = snapshots.get(task_id)
        if snapshot is None:
            raise ValueError(f"snapshot manifest missing for {task_id}")
        validate_snapshot_manifest(snapshot)
        arm_packages = packages.get(task_id)
        if arm_packages is None or set(arm_packages) != set(arms):
            raise ValueError(f"arm package manifests are incomplete for {task_id}")
        if arms == THEORY_ALIGNED_PRIOR_ARMS:
            snapshot_arms = [
                "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR", "PERMUTED_PRIOR"
            ]
        elif arms == BAYESIAN_PRIOR_ARMS:
            snapshot_arms = ["EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"]
        else:
            snapshot_arms = ["EVIDENCE_ONLY", "SOFT_PRIOR"]
        evidence_hashes = {
            _require_sha256(
                arm_packages[arm].get("evidence_snapshot_sha256"),
                f"{task_id} {arm} evidence snapshot",
            )
            for arm in snapshot_arms
        }
        if len(evidence_hashes) != 1:
            raise ValueError(f"evidence snapshot mismatch for {task_id}")
        for arm in arms:
            _require_sha256(
                arm_packages[arm].get("artifact_bundle_sha256"),
                f"{task_id} {arm} artifact bundle",
            )

        seeds, rounds = _phase_contract(contract, task, phase)
        for framework in frameworks:
            for seed in seeds:
                order = _arm_order(experiment, task_id, framework, seed, arms)
                for order_index, arm in enumerate(order):
                    arm_package = arm_packages[arm]
                    jobs.append(
                        {
                            "job_id": (
                                f"{phase}__{task_id}__{framework}__seed{seed}__"
                                f"{arm.lower()}"
                            ),
                            "phase": phase,
                            "task_id": task_id,
                            "framework": framework,
                            "seed": seed,
                            "arm": arm,
                            "order_index": order_index,
                            "rounds": rounds,
                            "allowed_edit_surface": list(edit_surface),
                            "model": execution_model.get("model"),
                            "reasoning_effort": execution_model.get("reasoning"),
                            "automatic_retry": False,
                            "snapshot_manifest_sha256": _canonical_sha256(snapshot),
                            "starting_code_sha256": snapshot["starting_code_sha256"],
                            "starting_data_sha256": snapshot["starting_data_sha256"],
                            "evaluator_sha256": snapshot["evaluator_sha256"],
                            "hidden_data_sha256": snapshot["hidden_data_sha256"],
                            "launcher_sha256": snapshot["launcher_sha256"],
                            "artifact_bundle_sha256": arm_package["artifact_bundle_sha256"],
                            "evidence_snapshot_sha256": arm_package.get(
                                "evidence_snapshot_sha256"
                            ),
                        }
                    )

    expected = contract["smoke" if phase == "smoke" else "confirmatory"]["cell_count"]
    if len(jobs) != int(expected):
        raise ValueError(f"{phase} cell count mismatch: expected {expected}, got {len(jobs)}")
    return {
        "contract_version": RUN_MATRIX_CONTRACT,
        "experiment_name": experiment,
        "phase": phase,
        "cell_count": len(jobs),
        "agent_round_count": sum(int(job["rounds"]) for job in jobs),
        "jobs": jobs,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    materialize = subparsers.add_parser("materialize", help="Create one clean snapshot")
    materialize.add_argument("--spec", type=Path, required=True)
    materialize.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    spec = json.loads(args.spec.read_text(encoding="utf-8"))
    manifest = materialize_snapshot(spec, args.output)
    print(json.dumps(manifest, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
