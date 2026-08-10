#!/usr/bin/env python3
"""Materialize the hardened MLAgentBench-derived vectorization task."""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
import os
import platform
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any

try:
    from scripts.audit_task_root_hygiene import audit_task_root
    from scripts.build_public_feedback_envelope import validate_adapter_config
    from scripts.prior_protocol import (
        validate_bundle,
        validate_free_text_manifest,
        validate_manifest,
        validate_native_manifest,
        validate_source_snapshots,
    )
except ModuleNotFoundError:
    from audit_task_root_hygiene import audit_task_root
    from build_public_feedback_envelope import validate_adapter_config
    from prior_protocol import (
        validate_bundle,
        validate_free_text_manifest,
        validate_manifest,
        validate_native_manifest,
        validate_source_snapshots,
    )


CONTRACT_VERSION = "egab.prior_vectorization_materialization.v1"
ENVIRONMENT_VERSION = "egab.mlagentbench_vectorization_environment.v1"
ASSET_RELATIVE_PATH = Path(
    "assets/confirmatory_tasks/mlagentbench-vectorization"
)
REQUIRED_ASSET_FILES = [
    "THIRD_PARTY_NOTICE.md",
    "agent_workspace/AGENTS.md",
    "agent_workspace/public_check.py",
    "agent_workspace/solution.py",
    "agent_workspace/task_context.json",
    "verifier_bundle/config.json",
    "verifier_bundle/evaluate.py",
    "prior_v1/AGENTS.md",
    "prior_v1/free_text_manifest.json",
    "prior_v1/free_text_prior.md",
    "prior_v1/native_manifest.json",
    "prior_v1/prior_cards.json",
    "prior_v1/prior_manifest.json",
    "prior_v1/public_feedback_adapter.json",
    "prior_v1/task_context.json",
    "prior_v1/source_snapshots/S001-numpy-sliding-window-view-2.3.txt",
    "prior_v1/source_snapshots/S002-numpy-einsum-2.3.txt",
    "prior_v1/source_snapshots/S003-numpy-matmul-2.3.txt",
    "prior_v1/source_snapshots/S004-task-contract.txt",
]


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def asset_root() -> Path:
    repository_candidate = Path(__file__).resolve().parents[1] / ASSET_RELATIVE_PATH
    installed_candidate = Path(sys.prefix).resolve() / ASSET_RELATIVE_PATH
    for candidate in [repository_candidate, installed_candidate]:
        if all((candidate / relative).is_file() for relative in REQUIRED_ASSET_FILES):
            return candidate
    searched = ", ".join(str(path) for path in [repository_candidate, installed_candidate])
    raise FileNotFoundError(f"vectorization task assets are incomplete; searched: {searched}")


def file_records(root: Path) -> list[dict[str, str]]:
    return [
        {
            "path": path.relative_to(root).as_posix(),
            "sha256": sha256_file(path),
        }
        for path in sorted(root.rglob("*"))
        if path.is_file()
        and path.suffix != ".pyc"
        and "__pycache__" not in path.relative_to(root).parts
    ]


def check_assets() -> dict[str, Any]:
    source = asset_root().resolve()
    config = read_json(source / "verifier_bundle" / "config.json")
    errors: list[str] = []
    if config.get("contract_version") != "egab.mlagentbench_vectorization_config.v1":
        errors.append("verifier config contract is invalid")
    prior_root = source / "prior_v1"
    try:
        bundle = read_json(prior_root / "prior_cards.json")
        task_contract = prior_root / "task_context.json"
        structured = (prior_root / "AGENTS.md").read_text(encoding="utf-8")
        prose = (prior_root / "free_text_prior.md").read_text(encoding="utf-8")
        checks = [
            validate_bundle(bundle),
            validate_source_snapshots(bundle, prior_root),
            validate_manifest(
                read_json(prior_root / "prior_manifest.json"),
                bundle,
                structured,
                task_contract,
            ),
            validate_native_manifest(
                read_json(prior_root / "native_manifest.json"),
                bundle,
                task_contract,
            ),
            validate_free_text_manifest(
                read_json(prior_root / "free_text_manifest.json"),
                bundle,
                prose,
                task_contract,
                structured,
                0.1,
            ),
        ]
        errors.extend(error for result in checks for error in result["errors"])
        adapter = read_json(prior_root / "public_feedback_adapter.json")
        errors.extend(validate_adapter_config(adapter)["errors"])
        if adapter.get("public_feedback_source_hash") != sha256_file(
            source / "agent_workspace" / "public_check.py"
        ):
            errors.append("public feedback adapter does not bind the bundled public checker")
        card_ids = {card.get("card_id") for card in bundle.get("cards", [])}
        rule_ids = {rule.get("card_id") for rule in adapter.get("card_rules", [])}
        if card_ids != rule_ids:
            errors.append("public feedback adapter rules do not cover the frozen cards exactly")
        if (source / "agent_workspace" / "task_context.json").read_bytes() != task_contract.read_bytes():
            errors.append("prior and agent task contracts differ")
    except (OSError, json.JSONDecodeError, TypeError) as exc:
        errors.append(f"cannot validate vectorization study bundle: {exc}")
    records = file_records(source)
    return {
        "contract_version": "egab.prior_vectorization_asset_check.v1",
        "status": "ok" if not errors else "failed",
        "asset_root": str(source),
        "required_file_count": len(REQUIRED_ASSET_FILES),
        "files": records,
        "errors": errors,
        "claim_boundary": (
            "This check verifies installed static resources only. It does not "
            "materialize a task, lock NumPy, run an endpoint, or approve a cohort."
        ),
    }


def validate_existing_output(output_root: Path) -> None:
    if output_root.is_symlink() or not output_root.is_dir():
        raise ValueError("--overwrite only accepts an existing materialized task directory")
    manifest_path = output_root / "materialization_manifest.json"
    try:
        manifest = read_json(manifest_path)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(
            "refusing to overwrite a directory without a valid vectorization manifest"
        ) from exc
    if (
        not isinstance(manifest, dict)
        or manifest.get("contract_version") != CONTRACT_VERSION
        or manifest.get("task_identity", {}).get("task_slug")
        != "mlagentbench-vectorization-v1"
    ):
        raise ValueError(
            "refusing to overwrite a directory not owned by this materializer"
        )


def environment_lock(config: dict[str, Any]) -> dict[str, Any]:
    try:
        numpy_version = importlib.metadata.version("numpy")
    except importlib.metadata.PackageNotFoundError as exc:
        raise RuntimeError("NumPy must be installed before materializing this task") from exc
    thread_environment = config.get("thread_environment")
    if not isinstance(thread_environment, dict) or not thread_environment:
        raise ValueError("verifier config must define thread_environment")
    return {
        "contract_version": ENVIRONMENT_VERSION,
        "python_implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
        "numpy_version": numpy_version,
        "thread_environment": {
            str(key): str(value) for key, value in sorted(thread_environment.items())
        },
        "freeze_rule": (
            "Run every matched arm with this exact Python/NumPy lock and the "
            "thread environment in verifier config. Freeze hardware separately "
            "in the confirmatory study specification."
        ),
    }


def materialize(output_root: Path, *, overwrite: bool) -> dict[str, Any]:
    source = asset_root().resolve()
    output = output_root.expanduser().resolve()
    unsafe_roots = {
        Path(output.anchor).resolve(),
        Path.home().resolve(),
        Path.cwd().resolve(),
        Path(__file__).resolve().parents[1],
        Path(sys.prefix).resolve(),
    }
    if output in unsafe_roots:
        raise ValueError(f"refusing broad output root: {output}")
    if output == source or source in output.parents or output in source.parents:
        raise ValueError("output root must be separate from the bundled source assets")
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        if not overwrite:
            raise FileExistsError(f"output root exists; pass --overwrite: {output}")
        validate_existing_output(output)

    staging = Path(
        tempfile.mkdtemp(prefix=f".{output.name}.staging-", dir=output.parent)
    )
    backup: Path | None = None
    try:
        agent_stage = staging / "agent_workspace"
        verifier_stage = staging / "verifier_bundle"
        study_stage = staging / "study_bundle"
        ignore_runtime_files = shutil.ignore_patterns("__pycache__", "*.pyc")
        shutil.copytree(
            source / "agent_workspace", agent_stage, ignore=ignore_runtime_files
        )
        shutil.copytree(
            source / "verifier_bundle", verifier_stage, ignore=ignore_runtime_files
        )
        shutil.copytree(source / "prior_v1", study_stage, ignore=ignore_runtime_files)
        shutil.copy2(source / "THIRD_PARTY_NOTICE.md", staging / "THIRD_PARTY_NOTICE.md")
        config = read_json(verifier_stage / "config.json")
        lock = environment_lock(config)
        write_json(verifier_stage / "environment_lock.json", lock)
        for executable in [agent_stage / "public_check.py", verifier_stage / "evaluate.py"]:
            executable.chmod(executable.stat().st_mode | 0o111)

        hygiene = audit_task_root(agent_stage)
        agent_files = file_records(agent_stage)
        verifier_files = file_records(verifier_stage)
        manifest = {
            "contract_version": CONTRACT_VERSION,
            "status": "ready" if hygiene["status"] == "ok" else "blocked",
            "task_identity": {
                "benchmark": "MLAgentBench-derived hardened task suite v1",
                "task_slug": "mlagentbench-vectorization-v1",
                "task_family": "Numerical Kernel Optimization",
            },
            "paths": {
                "agent_workspace": str(output / "agent_workspace"),
                "verifier_bundle": str(output / "verifier_bundle"),
                "task_context": str(output / "agent_workspace" / "task_context.json"),
                "evaluator": str(output / "verifier_bundle" / "evaluate.py"),
                "environment_lock": str(output / "verifier_bundle" / "environment_lock.json"),
                "study_bundle": str(output / "study_bundle"),
                "prior_bundle": str(output / "study_bundle" / "prior_cards.json"),
                "adapter_config": str(
                    output / "study_bundle" / "public_feedback_adapter.json"
                ),
            },
            "agent_visible_files": agent_files,
            "verifier_only_files": verifier_files,
            "study_files": file_records(study_stage),
            "hygiene_audit": {
                "status": hygiene["status"],
                "blocking_finding_count": hygiene["blocking_finding_count"],
                "findings": hygiene["findings"],
            },
            "mount_contract": {
                "agent_mount": "agent_workspace only",
                "verifier_mount": "verifier_bundle only after the agent action budget closes",
                "parent_directory_agent_visible": False,
                "submission_csv_used": False,
                "evaluator_controls_correctness_and_timing": True,
                "study_surface_policy": {
                    "NATIVE": [],
                    "EVIDENCE_PROSE": ["free_text_prior.md"],
                    "STATIC_CARDS": ["AGENTS.md"],
                    "ADAPTIVE_PRIOR": [
                        "AGENTS.md",
                        "runtime-generated prior_planning_view.md",
                    ],
                },
            },
            "environment_lock": lock,
            "source_provenance": {
                "upstream_project": "https://github.com/snap-stanford/MLAgentBench",
                "upstream_task": "MLAgentBench/benchmarks/vectorization/env/train.py",
                "upstream_source_sha256": (
                    "sha256:fe9442577dc78d1e53657f9ddf0904272d70de2b8e8759a531a484c68e2cbcf5"
                ),
                "adaptation": "hardened verifier-separated derivative",
                "official_leaderboard_score": False,
            },
            "claim_boundary": (
                "Ready means the static task is materialized, hygiene-clean, and "
                "verifier-separated. It is not independent human approval, launch "
                "authorization, an arm outcome, or evidence of a positive treatment effect."
            ),
        }
        write_json(staging / "materialization_manifest.json", manifest)

        if output.exists():
            backup = Path(
                tempfile.mkdtemp(prefix=f".{output.name}.backup-", dir=output.parent)
            )
            backup.rmdir()
            os.replace(output, backup)
        try:
            os.replace(staging, output)
        except Exception:
            if backup is not None and backup.exists() and not output.exists():
                os.replace(backup, output)
                backup = None
            raise
        if backup is not None and backup.exists():
            shutil.rmtree(backup)
            backup = None
        return read_json(output / "materialization_manifest.json")
    finally:
        if staging.exists():
            shutil.rmtree(staging)
        if backup is not None and backup.exists():
            shutil.rmtree(backup)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--check-only", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        if args.check_only:
            if args.output_root is not None or args.overwrite:
                raise ValueError("--check-only cannot be combined with output options")
            payload = check_assets()
        else:
            if args.output_root is None:
                raise ValueError("--output-root is required unless --check-only is used")
            payload = materialize(args.output_root, overwrite=args.overwrite)
    except (FileExistsError, FileNotFoundError, OSError, RuntimeError, ValueError) as exc:
        print(json.dumps({"status": "failed", "errors": [str(exc)]}, sort_keys=True))
        return 1
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] in {"ok", "ready"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
