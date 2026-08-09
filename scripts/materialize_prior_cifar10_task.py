#!/usr/bin/env python3
"""Materialize a label-isolated MLAgentBench-derived CIFAR-10 task."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pickle
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

try:
    from scripts.audit_task_root_hygiene import audit_task_root
except ModuleNotFoundError:
    from audit_task_root_hygiene import audit_task_root


CONTRACT_VERSION = "egab.prior_cifar10_materialization.v1"
DATASET_MANIFEST_VERSION = "egab.mlagentbench_cifar10_dataset_manifest.v1"
ENVIRONMENT_VERSION = "egab.mlagentbench_cifar10_environment.v1"
ASSET_RELATIVE_PATH = Path("assets/confirmatory_tasks/mlagentbench-cifar10")
REQUIRED_ASSET_FILES = [
    "THIRD_PARTY_NOTICE.md",
    "agent_workspace/AGENTS.md",
    "agent_workspace/public_check.py",
    "agent_workspace/task_context.json",
    "agent_workspace/train.py",
    "verifier_bundle/config.json",
    "verifier_bundle/evaluate.py",
]
SOURCE_RELATIVE_FILES = [
    "env/train.py",
    "scripts/eval.py",
    "scripts/prepare.py",
    "scripts/read_only_files.txt",
    "scripts/research_problem.txt",
]
np: Any = None


def require_numpy() -> Any:
    global np
    if np is None:
        try:
            import numpy as numpy_module
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "NumPy is required to materialize CIFAR-10 data; --check-only does not require it"
            ) from exc
        np = numpy_module
    return np


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def md5_file(path: Path) -> str:
    digest = hashlib.md5(usedforsecurity=False)
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_payload(payload: Any) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return "sha256:" + hashlib.sha256(encoded).hexdigest()


def file_records(root: Path) -> list[dict[str, Any]]:
    return [
        {
            "path": path.relative_to(root).as_posix(),
            "sha256": sha256_file(path),
            "size_bytes": path.stat().st_size,
        }
        for path in sorted(root.rglob("*"))
        if path.is_file()
        and path.suffix != ".pyc"
        and "__pycache__" not in path.relative_to(root).parts
    ]


def asset_root() -> Path:
    repository_candidate = Path(__file__).resolve().parents[1] / ASSET_RELATIVE_PATH
    installed_candidate = Path(sys.prefix).resolve() / ASSET_RELATIVE_PATH
    for candidate in [repository_candidate, installed_candidate]:
        if all((candidate / relative).is_file() for relative in REQUIRED_ASSET_FILES):
            return candidate
    searched = ", ".join(str(path) for path in [repository_candidate, installed_candidate])
    raise FileNotFoundError(f"CIFAR-10 task assets are incomplete; searched: {searched}")


def check_assets() -> dict[str, Any]:
    source = asset_root().resolve()
    config = read_json(source / "verifier_bundle" / "config.json")
    errors: list[str] = []
    if config.get("contract_version") != "egab.mlagentbench_cifar10_config.v1":
        errors.append("verifier config contract is invalid")
    records = file_records(source)
    return {
        "contract_version": "egab.prior_cifar10_asset_check.v1",
        "status": "ok" if not errors else "failed",
        "asset_root": str(source),
        "required_file_count": len(REQUIRED_ASSET_FILES),
        "files": records,
        "errors": errors,
        "claim_boundary": (
            "This checks installed static resources only. It does not read or "
            "download CIFAR-10, materialize labels, train a model, run an endpoint, "
            "or approve a cohort."
        ),
    }


def source_commit(source_root: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(source_root), "rev-parse", "HEAD"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return result.stdout.strip() if result.returncode == 0 else ""


def locate_source_task(source_root: Path) -> Path:
    root = source_root.expanduser().resolve()
    candidates = [
        root,
        root / "benchmarks" / "cifar10",
        root / "MLAgentBench" / "benchmarks" / "cifar10",
    ]
    for candidate in candidates:
        if all((candidate / relative).is_file() for relative in SOURCE_RELATIVE_FILES):
            return candidate
    raise ValueError(
        "source root must contain the audited MLAgentBench benchmarks/cifar10 task"
    )


def locate_dataset(dataset_root: Path, config: dict[str, Any]) -> Path:
    root = dataset_root.expanduser().resolve()
    expected = list(config["expected_dataset_md5"])
    candidates = [root, root / "cifar-10-batches-py"]
    for candidate in candidates:
        if all((candidate / name).is_file() for name in expected):
            return candidate
    raise ValueError(
        "dataset root must be cifar-10-batches-py or its parent and contain all "
        "six batches plus batches.meta; this command never downloads data"
    )


def validate_source_files(task_root: Path, config: dict[str, Any]) -> list[dict[str, Any]]:
    expected = config["expected_source_sha256"]
    records: list[dict[str, Any]] = []
    for relative in SOURCE_RELATIVE_FILES:
        path = task_root / relative
        observed = sha256_file(path)
        if observed != expected.get(relative):
            raise ValueError(f"audited MLAgentBench source hash mismatch: {relative}")
        records.append(
            {
                "path": relative,
                "sha256": observed,
                "size_bytes": path.stat().st_size,
            }
        )
    return records


def validate_dataset_files(
    dataset_root: Path, config: dict[str, Any]
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for name, expected_md5 in sorted(config["expected_dataset_md5"].items()):
        path = dataset_root / name
        observed_md5 = md5_file(path)
        if observed_md5 != expected_md5:
            raise ValueError(f"official CIFAR-10 MD5 mismatch: {name}")
        records.append(
            {
                "path": name,
                "md5": observed_md5,
                "sha256": sha256_file(path),
                "size_bytes": path.stat().st_size,
            }
        )
    return records


def mapping_value(payload: dict[Any, Any], key: str) -> Any:
    if key in payload:
        return payload[key]
    encoded = key.encode("ascii")
    return payload.get(encoded)


def load_batch(path: Path) -> tuple[np.ndarray, np.ndarray]:
    require_numpy()
    # Pickle is loaded only after the file matches the official upstream MD5.
    with path.open("rb") as handle:
        payload = pickle.load(handle, encoding="latin1")
    if not isinstance(payload, dict):
        raise ValueError(f"CIFAR batch is not a dictionary: {path.name}")
    data = np.asarray(mapping_value(payload, "data"))
    raw_labels = mapping_value(payload, "labels")
    if raw_labels is None:
        raw_labels = mapping_value(payload, "fine_labels")
    labels = np.asarray(raw_labels)
    if data.shape != (10000, 3072) or data.dtype != np.uint8:
        raise ValueError(f"CIFAR batch data contract mismatch: {path.name}")
    if labels.shape != (10000,) or labels.dtype.kind not in {"i", "u"}:
        raise ValueError(f"CIFAR batch label contract mismatch: {path.name}")
    if np.any(labels < 0) or np.any(labels >= 10):
        raise ValueError(f"CIFAR batch labels outside [0, 9]: {path.name}")
    return data.reshape(-1, 3, 32, 32), labels.astype(np.int64, copy=False)


def load_official_arrays(dataset_root: Path) -> tuple[np.ndarray, ...]:
    train_batches = [load_batch(dataset_root / f"data_batch_{index}") for index in range(1, 6)]
    test_images, test_labels = load_batch(dataset_root / "test_batch")
    return (
        np.concatenate([images for images, _labels in train_batches], axis=0),
        np.concatenate([labels for _images, labels in train_batches], axis=0),
        test_images,
        test_labels,
    )


def ranked_indices(count: int, *, seed: str, split: str) -> np.ndarray:
    require_numpy()
    ranked = sorted(
        range(count),
        key=lambda index: hashlib.sha256(
            f"{seed}\0{split}\0{index}".encode("utf-8")
        ).hexdigest(),
    )
    return np.asarray(ranked, dtype=np.int64)


def validate_arrays(
    train_images: np.ndarray,
    train_labels: np.ndarray,
    test_images: np.ndarray,
    test_labels: np.ndarray,
    config: dict[str, Any],
) -> None:
    require_numpy()
    source_train_count = int(config["source_train_count"])
    source_test_count = int(config["source_test_count"])
    class_count = int(config["class_count"])
    expected = [
        ("train_images", train_images, (source_train_count, 3, 32, 32), np.uint8),
        ("test_images", test_images, (source_test_count, 3, 32, 32), np.uint8),
    ]
    for name, array, shape, dtype in expected:
        if not isinstance(array, np.ndarray) or array.shape != shape or array.dtype != dtype:
            raise ValueError(f"{name} must have shape {shape} and dtype uint8")
    for name, labels, count in [
        ("train_labels", train_labels, source_train_count),
        ("test_labels", test_labels, source_test_count),
    ]:
        if not isinstance(labels, np.ndarray) or labels.shape != (count,):
            raise ValueError(f"{name} must have shape ({count},)")
        if labels.dtype.kind not in {"i", "u"}:
            raise ValueError(f"{name} must use an integer dtype")
        if np.any(labels < 0) or np.any(labels >= class_count):
            raise ValueError(f"{name} contains a label outside the class range")
    if int(config["training_count"]) + int(config["calibration_count"]) != source_train_count:
        raise ValueError("training and calibration counts must partition the source train split")
    if int(config["evaluation_count"]) + int(config["reserve_count"]) != source_test_count:
        raise ValueError("evaluation and reserve counts must partition the source test split")


def validate_existing_output(output_root: Path) -> None:
    if output_root.is_symlink() or not output_root.is_dir():
        raise ValueError("--overwrite only accepts an existing materialized task directory")
    try:
        manifest = read_json(output_root / "materialization_manifest.json")
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(
            "refusing to overwrite a directory without a valid CIFAR-10 manifest"
        ) from exc
    if (
        not isinstance(manifest, dict)
        or manifest.get("contract_version") != CONTRACT_VERSION
        or manifest.get("task_identity", {}).get("task_slug")
        != "mlagentbench-cifar10-v1"
    ):
        raise ValueError("refusing to overwrite a directory not owned by this materializer")


def refuse_broad_output(output: Path, assets: Path) -> None:
    unsafe_roots = {
        Path(output.anchor).resolve(),
        Path.home().resolve(),
        Path.cwd().resolve(),
        Path(__file__).resolve().parents[1],
        Path(sys.prefix).resolve(),
    }
    if output in unsafe_roots:
        raise ValueError(f"refusing broad output root: {output}")
    if output == assets or assets in output.parents or output in assets.parents:
        raise ValueError("output root must be separate from bundled assets")


def write_npz(path: Path, **arrays: np.ndarray) -> None:
    require_numpy()
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, **arrays)


def case_ids(prefix: str, count: int) -> np.ndarray:
    require_numpy()
    width = max(3, len(str(count)))
    return np.asarray(
        [f"{prefix}-{index:0{width}d}" for index in range(1, count + 1)]
    )


def materialize_arrays(
    *,
    train_images: np.ndarray,
    train_labels: np.ndarray,
    test_images: np.ndarray,
    test_labels: np.ndarray,
    output_root: Path,
    overwrite: bool,
    config: dict[str, Any],
    source_provenance: dict[str, Any],
) -> dict[str, Any]:
    require_numpy()
    validate_arrays(train_images, train_labels, test_images, test_labels, config)
    assets = asset_root().resolve()
    output = output_root.expanduser().resolve()
    refuse_broad_output(output, assets)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        if not overwrite:
            raise FileExistsError(f"output root exists; pass --overwrite: {output}")
        validate_existing_output(output)

    seed = str(config["selection_seed"])
    train_rank = ranked_indices(len(train_images), seed=seed, split="train")
    calibration_count = int(config["calibration_count"])
    calibration_indices = train_rank[:calibration_count]
    training_indices = train_rank[calibration_count:]
    test_rank = ranked_indices(len(test_images), seed=seed, split="test")
    evaluation_count = int(config["evaluation_count"])
    evaluation_indices = test_rank[:evaluation_count]
    reserve_indices = test_rank[evaluation_count:]
    calibration_ids = case_ids("c10-cal", len(calibration_indices))
    evaluation_ids = case_ids("c10-eval", len(evaluation_indices))
    reserve_ids = case_ids("c10-res", len(reserve_indices))

    staging = Path(tempfile.mkdtemp(prefix=f".{output.name}.staging-", dir=output.parent))
    backup: Path | None = None
    try:
        ignore_runtime_files = shutil.ignore_patterns("__pycache__", "*.pyc")
        agent_stage = staging / "agent_workspace"
        verifier_stage = staging / "verifier_bundle"
        shutil.copytree(assets / "agent_workspace", agent_stage, ignore=ignore_runtime_files)
        shutil.copytree(assets / "verifier_bundle", verifier_stage, ignore=ignore_runtime_files)
        shutil.copy2(assets / "THIRD_PARTY_NOTICE.md", staging / "THIRD_PARTY_NOTICE.md")
        write_json(verifier_stage / "config.json", config)
        (agent_stage / "scratch").mkdir()
        context_path = agent_stage / "task_context.json"
        context = read_json(context_path)
        context["direct_asset_status"] = "materialized_hardened_static_task"
        write_json(context_path, context)

        data_root = agent_stage / "data"
        write_npz(
            data_root / "train.npz",
            images=train_images[training_indices],
            labels=train_labels[training_indices].astype(np.int64, copy=False),
        )
        write_npz(
            data_root / "calibration.npz",
            case_ids=calibration_ids,
            images=train_images[calibration_indices],
            labels=train_labels[calibration_indices].astype(np.int64, copy=False),
        )
        write_npz(
            data_root / "evaluation.npz",
            case_ids=evaluation_ids,
            images=test_images[evaluation_indices],
        )
        public_data_records = [
            {
                "path": path.relative_to(agent_stage).as_posix(),
                "sha256": sha256_file(path),
                "size_bytes": path.stat().st_size,
            }
            for path in [
                data_root / "train.npz",
                data_root / "calibration.npz",
                data_root / "evaluation.npz",
            ]
        ]
        public_manifest = {
            "contract_version": "egab.mlagentbench_cifar10_public_data.v1",
            "training_count": len(training_indices),
            "calibration_count": len(calibration_indices),
            "evaluation_count": len(evaluation_indices),
            "class_count": int(config["class_count"]),
            "files": public_data_records,
            "label_visibility": {
                "training": "public",
                "calibration": "public",
                "evaluation": "verifier_only",
            },
        }
        write_json(data_root / "data_manifest.json", public_manifest)

        empty_ids = np.asarray([], dtype="U1")
        empty_probabilities = np.empty((0, int(config["class_count"])), dtype=np.float32)
        write_npz(
            agent_stage / "calibration_predictions.npz",
            case_ids=empty_ids,
            probabilities=empty_probabilities,
        )
        write_npz(
            agent_stage / "submission.npz",
            case_ids=empty_ids,
            probabilities=empty_probabilities,
        )
        write_npz(
            verifier_stage / "evaluation_labels.npz",
            case_ids=evaluation_ids,
            labels=test_labels[evaluation_indices].astype(np.int64, copy=False),
            source_indices=evaluation_indices,
        )
        write_npz(
            verifier_stage / "replication_reserve.npz",
            case_ids=reserve_ids,
            images=test_images[reserve_indices],
            labels=test_labels[reserve_indices].astype(np.int64, copy=False),
            source_indices=reserve_indices,
        )

        environment_lock = {
            "contract_version": ENVIRONMENT_VERSION,
            "python_implementation": platform.python_implementation(),
            "python_version": platform.python_version(),
            "numpy_version": np.__version__,
            "freeze_rule": (
                "Use this exact Python/NumPy lock for materialization and final parsing; "
                "freeze PyTorch, hardware, and training runtime in the study specification."
            ),
        }
        write_json(verifier_stage / "environment_lock.json", environment_lock)
        agent_data_files = [
            {
                "path": path.relative_to(agent_stage).as_posix(),
                "sha256": sha256_file(path),
                "size_bytes": path.stat().st_size,
            }
            for path in [
                data_root / "train.npz",
                data_root / "calibration.npz",
                data_root / "evaluation.npz",
                data_root / "data_manifest.json",
            ]
        ]
        immutable_agent_files = [
            {
                "path": path.relative_to(agent_stage).as_posix(),
                "sha256": sha256_file(path),
                "size_bytes": path.stat().st_size,
            }
            for path in [
                agent_stage / "AGENTS.md",
                agent_stage / "public_check.py",
                agent_stage / "task_context.json",
            ]
        ]
        labels_path = verifier_stage / "evaluation_labels.npz"
        reserve_path = verifier_stage / "replication_reserve.npz"
        dataset_manifest = {
            "contract_version": DATASET_MANIFEST_VERSION,
            "selection_algorithm": config["selection_algorithm"],
            "selection_seed": seed,
            "source_train_count": len(train_images),
            "source_test_count": len(test_images),
            "training_count": len(training_indices),
            "calibration_count": len(calibration_indices),
            "evaluation_count": len(evaluation_indices),
            "reserve_count": len(reserve_indices),
            "agent_data_files": agent_data_files,
            "immutable_agent_files": immutable_agent_files,
            "evaluation_labels_sha256": sha256_file(labels_path),
            "replication_reserve_sha256": sha256_file(reserve_path),
            "config_sha256": sha256_file(verifier_stage / "config.json"),
            "environment_lock_sha256": sha256_file(
                verifier_stage / "environment_lock.json"
            ),
            "evaluator_sha256": sha256_file(verifier_stage / "evaluate.py"),
            "source_provenance_sha256": sha256_payload(source_provenance),
            "selection_integrity": (
                "Partition rank uses only the frozen seed, source split name, and "
                "zero-based source index; labels and pixels do not enter ranking."
            ),
        }
        write_json(verifier_stage / "dataset_manifest.json", dataset_manifest)
        for executable in [agent_stage / "public_check.py", agent_stage / "train.py", verifier_stage / "evaluate.py"]:
            executable.chmod(executable.stat().st_mode | 0o111)

        hygiene = audit_task_root(agent_stage)
        agent_files = file_records(agent_stage)
        verifier_files = file_records(verifier_stage)
        manifest = {
            "contract_version": CONTRACT_VERSION,
            "status": "ready" if hygiene["status"] == "ok" else "blocked",
            "task_identity": {
                "benchmark": "MLAgentBench-derived hardened CIFAR-10 task v1",
                "task_slug": "mlagentbench-cifar10-v1",
                "task_family": "Image Classification",
            },
            "paths": {
                "agent_workspace": str(output / "agent_workspace"),
                "verifier_bundle": str(output / "verifier_bundle"),
                "task_context": str(output / "agent_workspace" / "task_context.json"),
                "evaluator": str(output / "verifier_bundle" / "evaluate.py"),
                "dataset_manifest": str(output / "verifier_bundle" / "dataset_manifest.json"),
                "environment_lock": str(output / "verifier_bundle" / "environment_lock.json"),
            },
            "partition": {
                "source_train_count": len(train_images),
                "source_test_count": len(test_images),
                "training_count": len(training_indices),
                "calibration_count": len(calibration_indices),
                "evaluation_count": len(evaluation_indices),
                "reserve_count": len(reserve_indices),
                "selection_seed": seed,
                "selection_algorithm": config["selection_algorithm"],
            },
            "agent_visible_files": agent_files,
            "verifier_only_files": verifier_files,
            "hygiene_audit": {
                "status": hygiene["status"],
                "blocking_finding_count": hygiene["blocking_finding_count"],
                "findings": hygiene["findings"],
            },
            "mount_contract": {
                "agent_mount": "agent_workspace only",
                "verifier_mount": "verifier_bundle only after the agent action budget closes",
                "parent_directory_agent_visible": False,
                "evaluation_labels_agent_visible": False,
                "replication_reserve_agent_visible": False,
                "missing_or_invalid_predictions_count_as_wrong": True,
                "submission_parser_verifier_controlled": True,
                "network_download_permitted": False,
            },
            "environment_lock": environment_lock,
            "source_provenance": source_provenance,
            "claim_boundary": (
                "Ready means the source hashes, label isolation, deterministic split, "
                "workspace hygiene, and parser contract pass. It is not independent "
                "human review, launch authorization, an endpoint result, or evidence "
                "of treatment benefit."
            ),
        }
        write_json(staging / "materialization_manifest.json", manifest)

        if output.exists():
            backup = Path(tempfile.mkdtemp(prefix=f".{output.name}.backup-", dir=output.parent))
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


def materialize(
    source_root: Path,
    dataset_root: Path,
    output_root: Path,
    *,
    overwrite: bool,
) -> dict[str, Any]:
    assets = asset_root().resolve()
    config = read_json(assets / "verifier_bundle" / "config.json")
    if config.get("contract_version") != "egab.mlagentbench_cifar10_config.v1":
        raise ValueError("bundled verifier config is invalid")
    task_source = locate_source_task(source_root)
    dataset = locate_dataset(dataset_root, config)
    output = output_root.expanduser().resolve()
    for protected in [task_source.resolve(), dataset.resolve()]:
        if output == protected or protected in output.parents or output in protected.parents:
            raise ValueError("output root must be separate from source code and dataset")
    source_files = validate_source_files(task_source, config)
    dataset_files = validate_dataset_files(dataset, config)
    train_images, train_labels, test_images, test_labels = load_official_arrays(dataset)
    provenance = {
        "upstream_project": "https://github.com/snap-stanford/MLAgentBench",
        "upstream_task": "MLAgentBench/benchmarks/cifar10",
        "source_task_root": str(task_source),
        "source_commit": source_commit(task_source),
        "source_files": source_files,
        "dataset_root": str(dataset),
        "dataset_files": dataset_files,
        "adaptation": "field-separated label-isolated derivative",
        "official_leaderboard_score": False,
        "download_performed": False,
    }
    return materialize_arrays(
        train_images=train_images,
        train_labels=train_labels,
        test_images=test_images,
        test_labels=test_labels,
        output_root=output,
        overwrite=overwrite,
        config=config,
        source_provenance=provenance,
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path)
    parser.add_argument("--dataset-root", type=Path)
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--check-only", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        if args.check_only:
            if any(
                value is not None
                for value in [args.source_root, args.dataset_root, args.output_root]
            ) or args.overwrite:
                raise ValueError("--check-only cannot be combined with materialization options")
            payload = check_assets()
        else:
            if args.source_root is None or args.dataset_root is None or args.output_root is None:
                raise ValueError(
                    "--source-root, --dataset-root, and --output-root are required "
                    "unless --check-only is used"
                )
            payload = materialize(
                args.source_root,
                args.dataset_root,
                args.output_root,
                overwrite=args.overwrite,
            )
    except (FileExistsError, FileNotFoundError, OSError, RuntimeError, ValueError) as exc:
        print(json.dumps({"status": "failed", "errors": [str(exc)]}, sort_keys=True))
        return 1
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] in {"ok", "ready"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
