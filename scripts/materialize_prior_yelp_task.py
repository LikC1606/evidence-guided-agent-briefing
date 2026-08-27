#!/usr/bin/env python3
"""Materialize a label-isolated Yelp Review Full classification task."""

from __future__ import annotations

import argparse
import bisect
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
except ModuleNotFoundError:
    from audit_task_root_hygiene import audit_task_root


CONTRACT_VERSION = "egab.prior_yelp_review_full_materialization.v2"
DATASET_MANIFEST_VERSION = "egab.yelp_review_full_dataset_manifest.v2"
CALIBRATION_MANIFEST_VERSION = "egab.yelp_review_full_calibration_manifest.v1"
ENVIRONMENT_VERSION = "egab.yelp_review_full_environment.v1"
CONFIG_VERSION = "egab.yelp_review_full_config.v2"
ASSET_RELATIVE_PATH = Path("assets/confirmatory_tasks/yelp-review-full")
DEFAULT_TASK_SLUG = "yelp-review-full-hardened-v2"
REQUIRED_ASSET_FILES = [
    "THIRD_PARTY_NOTICE.md",
    "agent_workspace/AGENTS.md",
    "agent_workspace/task_context.json",
    "agent_workspace/train.py",
    "calibration_bundle/public_check.py",
    "verifier_bundle/config.json",
    "verifier_bundle/evaluate.py",
]
pyarrow: Any = None
parquet: Any = None


def require_pyarrow() -> tuple[Any, Any]:
    global pyarrow, parquet
    if pyarrow is None or parquet is None:
        try:
            import pyarrow as pyarrow_module
            import pyarrow.parquet as parquet_module
        except ModuleNotFoundError as exc:
            raise RuntimeError(
                "PyArrow is required to materialize Yelp Review Full; "
                "--check-only does not require it"
            ) from exc
        pyarrow = pyarrow_module
        parquet = parquet_module
    return pyarrow, parquet


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=True, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(
                json.dumps(row, ensure_ascii=True, separators=(",", ":")) + "\n"
            )


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def sha256_payload(payload: Any) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=True, sort_keys=True, separators=(",", ":")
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


def record_file(path: Path, *, relative_to: Path) -> dict[str, Any]:
    return {
        "path": path.relative_to(relative_to).as_posix(),
        "sha256": sha256_file(path),
        "size_bytes": path.stat().st_size,
    }


def asset_root() -> Path:
    repository_candidate = Path(__file__).resolve().parents[1] / ASSET_RELATIVE_PATH
    installed_candidate = Path(sys.prefix).resolve() / ASSET_RELATIVE_PATH
    for candidate in [repository_candidate, installed_candidate]:
        if all((candidate / relative).is_file() for relative in REQUIRED_ASSET_FILES):
            return candidate
    searched = ", ".join(
        str(path) for path in [repository_candidate, installed_candidate]
    )
    raise FileNotFoundError(f"Yelp task assets are incomplete; searched: {searched}")


def check_assets() -> dict[str, Any]:
    source = asset_root().resolve()
    config = read_json(source / "verifier_bundle" / "config.json")
    errors: list[str] = []
    if not isinstance(config, dict):
        errors.append("verifier config must be an object")
    else:
        try:
            validate_config(config)
        except ValueError as exc:
            errors.append(str(exc))
    records = [
        record_file(source / relative, relative_to=source)
        for relative in REQUIRED_ASSET_FILES
    ]
    return {
        "contract_version": "egab.prior_yelp_review_full_asset_check.v1",
        "status": "ok" if not errors else "failed",
        "asset_root": str(source),
        "required_file_count": len(REQUIRED_ASSET_FILES),
        "files": records,
        "errors": errors,
        "claim_boundary": (
            "This checks installed static resources only. It does not read or "
            "download Yelp data, materialize labels, train a model, run an "
            "endpoint, or approve a cohort."
        ),
    }


def locate_dataset(dataset_root: Path, config: dict[str, Any]) -> Path:
    root = dataset_root.expanduser().resolve()
    commit = str(config["source_commit"])
    candidates = [
        root,
        root / "snapshots" / commit,
        root / "datasets--yelp_review_full" / "snapshots" / commit,
    ]
    expected = sorted(config["expected_source_sha256"])
    for candidate in candidates:
        if all((candidate / relative).is_file() for relative in expected):
            return candidate
    raise ValueError(
        "dataset root must contain the pinned Yelp Review Full Hugging Face "
        f"snapshot {commit}; this command never downloads data"
    )


def validate_source_files(
    dataset_root: Path, config: dict[str, Any]
) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for relative, expected in sorted(config["expected_source_sha256"].items()):
        path = dataset_root / relative
        observed = sha256_file(path)
        if observed != expected:
            raise ValueError(f"pinned Yelp source hash mismatch: {relative}")
        records.append(record_file(path, relative_to=dataset_root))
    return records


def validate_config(config: dict[str, Any]) -> None:
    if config.get("contract_version") != CONFIG_VERSION:
        raise ValueError("bundled Yelp verifier config is invalid")
    positive_integer_fields = [
        "source_train_count",
        "source_test_count",
        "training_count",
        "calibration_count",
        "evaluation_count",
        "reserve_count",
        "class_count",
        "max_submission_bytes",
        "max_prediction_line_bytes",
    ]
    if any(
        not isinstance(config.get(field), int) or isinstance(config.get(field), bool)
        for field in positive_integer_fields
    ):
        raise ValueError("Yelp config integer fields are invalid")
    if any(config[field] <= 0 for field in positive_integer_fields):
        raise ValueError("Yelp config integer fields must be positive")
    offset_fields = ["train_rank_offset", "test_rank_offset"]
    if any(
        not isinstance(config.get(field), int)
        or isinstance(config.get(field), bool)
        or config[field] < 0
        for field in offset_fields
    ):
        raise ValueError("Yelp config rank offsets must be non-negative integers")
    if (
        config["train_rank_offset"]
        + config["training_count"]
        + config["calibration_count"]
        > config["source_train_count"]
    ):
        raise ValueError("training and calibration samples exceed the source train split")
    if (
        config["test_rank_offset"]
        + config["evaluation_count"]
        + config["reserve_count"]
        > config["source_test_count"]
    ):
        raise ValueError("evaluation and reserve samples exceed the source test split")
    if config["class_count"] != 5:
        raise ValueError("Yelp Review Full must use five classes")
    if config.get("selection_algorithm") != "sha256_split_index_rank_with_offsets_v2":
        raise ValueError("Yelp selection algorithm is invalid")
    if not isinstance(config.get("selection_seed"), str) or not config["selection_seed"]:
        raise ValueError("Yelp selection seed is invalid")
    source_commit = config.get("source_commit")
    if (
        not isinstance(source_commit, str)
        or len(source_commit) != 40
        or any(character not in "0123456789abcdef" for character in source_commit)
    ):
        raise ValueError("Yelp source commit is invalid")
    expected_paths = {
        "README.md",
        "yelp_review_full/test-00000-of-00001.parquet",
        "yelp_review_full/train-00000-of-00001.parquet",
    }
    expected_hashes = config.get("expected_source_sha256")
    if not isinstance(expected_hashes, dict) or set(expected_hashes) != expected_paths:
        raise ValueError("Yelp source hash map is invalid")
    if any(
        not isinstance(value, str)
        or len(value) != 71
        or not value.startswith("sha256:")
        or any(character not in "0123456789abcdef" for character in value[7:])
        for value in expected_hashes.values()
    ):
        raise ValueError("Yelp source hash value is invalid")


def validate_parquet_contract(
    path: Path,
    *,
    expected_rows: int,
) -> Any:
    pa, pq = require_pyarrow()
    parquet_file = pq.ParquetFile(path)
    if parquet_file.metadata.num_rows != expected_rows:
        raise ValueError(f"Yelp row count mismatch: {path.name}")
    schema = parquet_file.schema_arrow
    if schema.names != ["label", "text"]:
        raise ValueError(f"Yelp field order mismatch: {path.name}")
    if not pa.types.is_int64(schema.field("label").type):
        raise ValueError(f"Yelp label type mismatch: {path.name}")
    if not pa.types.is_string(schema.field("text").type):
        raise ValueError(f"Yelp text type mismatch: {path.name}")
    return parquet_file


def ranked_indices(count: int, *, seed: str, split: str) -> list[int]:
    return sorted(
        range(count),
        key=lambda index: hashlib.sha256(
            f"{seed}\0{split}\0{index}".encode("utf-8")
        ).hexdigest(),
    )


def partition_indices(config: dict[str, Any]) -> dict[str, list[int]]:
    seed = str(config["selection_seed"])
    train_rank = ranked_indices(
        int(config["source_train_count"]), seed=seed, split="train"
    )
    training_count = int(config["training_count"])
    calibration_count = int(config["calibration_count"])
    train_offset = int(config["train_rank_offset"])
    test_rank = ranked_indices(
        int(config["source_test_count"]), seed=seed, split="test"
    )
    evaluation_count = int(config["evaluation_count"])
    reserve_count = int(config["reserve_count"])
    test_offset = int(config["test_rank_offset"])
    return {
        "training": train_rank[train_offset : train_offset + training_count],
        "calibration": train_rank[
            train_offset + training_count : train_offset + training_count + calibration_count
        ],
        "evaluation": test_rank[test_offset : test_offset + evaluation_count],
        "reserve": test_rank[
            test_offset + evaluation_count : test_offset + evaluation_count + reserve_count
        ],
    }


def derived_case_id(seed: str, *, partition: str, source_index: int) -> str:
    digest = hashlib.sha256(
        f"{seed}\0case-id\0{partition}\0{source_index}".encode("utf-8")
    ).hexdigest()
    return f"yrf-{partition[:4]}-{digest[:20]}"


def read_selected_rows(
    parquet_file: Any,
    selected_indices: list[int],
    *,
    class_count: int,
) -> dict[int, dict[str, Any]]:
    group_ends: list[int] = []
    total = 0
    for group_index in range(parquet_file.metadata.num_row_groups):
        total += parquet_file.metadata.row_group(group_index).num_rows
        group_ends.append(total)
    grouped: dict[int, list[tuple[int, int]]] = {}
    for source_index in selected_indices:
        if source_index < 0 or source_index >= total:
            raise ValueError("selected Yelp source index is outside the source split")
        group_index = bisect.bisect_right(group_ends, source_index)
        group_start = 0 if group_index == 0 else group_ends[group_index - 1]
        grouped.setdefault(group_index, []).append(
            (source_index, source_index - group_start)
        )
    records: dict[int, dict[str, Any]] = {}
    for group_index, requests in sorted(grouped.items()):
        table = parquet_file.read_row_group(
            group_index, columns=["label", "text"], use_threads=False
        )
        labels = table.column("label")
        texts = table.column("text")
        for source_index, local_index in requests:
            label = labels[local_index].as_py()
            text = texts[local_index].as_py()
            if (
                isinstance(label, bool)
                or not isinstance(label, int)
                or not 0 <= label < class_count
            ):
                raise ValueError("Yelp source contains an invalid class label")
            if not isinstance(text, str) or not text:
                raise ValueError("Yelp source contains invalid review text")
            records[source_index] = {"text": text, "label": label}
    if set(records) != set(selected_indices):
        raise ValueError("Yelp source extraction did not return every selected row")
    return records


def validate_selected_records(
    records: dict[int, dict[str, Any]],
    required_indices: list[int],
    *,
    class_count: int,
) -> None:
    if set(records) != set(required_indices):
        raise ValueError("selected records do not match the frozen source indices")
    for source_index in required_indices:
        row = records[source_index]
        if not isinstance(row, dict) or set(row) != {"text", "label"}:
            raise ValueError("selected record fields are invalid")
        if not isinstance(row["text"], str) or not row["text"]:
            raise ValueError("selected record text is invalid")
        label = row["label"]
        if (
            isinstance(label, bool)
            or not isinstance(label, int)
            or not 0 <= label < class_count
        ):
            raise ValueError("selected record label is invalid")


def environment_lock() -> dict[str, Any]:
    versions: dict[str, str] = {}
    for field, package in {
        "numpy_version": "numpy",
        "scipy_version": "scipy",
        "scikit_learn_version": "scikit-learn",
    }.items():
        try:
            versions[field] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError as exc:
            raise RuntimeError(
                f"{package} must be installed before materializing this task"
            ) from exc
    return {
        "contract_version": ENVIRONMENT_VERSION,
        "python_implementation": platform.python_implementation(),
        "python_version": platform.python_version(),
        **versions,
        "freeze_rule": (
            "Run every matched arm with this exact Python, NumPy, SciPy, and "
            "scikit-learn lock. Freeze CPU allocation, wall-clock, seed policy, "
            "and action budget separately in the confirmatory specification."
        ),
    }


def task_identity(task_slug: str) -> dict[str, str]:
    prefix = "yelp-review-full-hardened-v"
    version = task_slug.removeprefix(prefix)
    if not task_slug.startswith(prefix) or not version.isdigit() or int(version) < 2:
        raise ValueError("Yelp task slug must use yelp-review-full-hardened-v<version>")
    return {
        "benchmark": f"Yelp Review Full hardened task v{version}",
        "task_slug": task_slug,
        "task_family": "Text Classification",
    }


def validate_existing_output(output_root: Path, *, task_slug: str) -> None:
    if output_root.is_symlink() or not output_root.is_dir():
        raise ValueError("--overwrite only accepts an existing materialized task directory")
    try:
        manifest = read_json(output_root / "materialization_manifest.json")
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(
            "refusing to overwrite a directory without a valid Yelp task manifest"
        ) from exc
    if (
        not isinstance(manifest, dict)
        or manifest.get("contract_version") != CONTRACT_VERSION
        or manifest.get("task_identity", {}).get("task_slug") != task_slug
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


def materialize_selected_records(
    *,
    train_records: dict[int, dict[str, Any]],
    test_records: dict[int, dict[str, Any]],
    output_root: Path,
    overwrite: bool,
    config: dict[str, Any],
    source_provenance: dict[str, Any],
    task_slug: str = DEFAULT_TASK_SLUG,
) -> dict[str, Any]:
    validate_config(config)
    identity = task_identity(task_slug)
    indices = partition_indices(config)
    train_indices = indices["training"] + indices["calibration"]
    test_indices = indices["evaluation"] + indices["reserve"]
    validate_selected_records(
        train_records, train_indices, class_count=int(config["class_count"])
    )
    validate_selected_records(
        test_records, test_indices, class_count=int(config["class_count"])
    )
    assets = asset_root().resolve()
    output = output_root.expanduser().resolve()
    refuse_broad_output(output, assets)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        if not overwrite:
            raise FileExistsError(f"output root exists; pass --overwrite: {output}")
        validate_existing_output(output, task_slug=task_slug)

    seed = str(config["selection_seed"])

    def public_rows(
        partition: str,
        records: dict[int, dict[str, Any]],
        selected: list[int],
        *,
        include_labels: bool,
    ) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for source_index in selected:
            source = records[source_index]
            row = {
                "case_id": derived_case_id(
                    seed, partition=partition, source_index=source_index
                ),
                "text": source["text"],
            }
            if include_labels:
                row["label"] = source["label"]
            rows.append(row)
        return rows

    training_rows = public_rows(
        "training", train_records, indices["training"], include_labels=True
    )
    calibration_rows = public_rows(
        "calibration", train_records, indices["calibration"], include_labels=False
    )
    evaluation_rows = public_rows(
        "evaluation", test_records, indices["evaluation"], include_labels=False
    )
    evaluation_labels = [
        {
            "case_id": derived_case_id(
                seed, partition="evaluation", source_index=source_index
            ),
            "label": test_records[source_index]["label"],
            "source_index": source_index,
        }
        for source_index in indices["evaluation"]
    ]
    calibration_labels = [
        {
            "case_id": derived_case_id(
                seed, partition="calibration", source_index=source_index
            ),
            "label": train_records[source_index]["label"],
            "source_index": source_index,
        }
        for source_index in indices["calibration"]
    ]
    reserve_rows = [
        {
            "case_id": derived_case_id(
                seed, partition="reserve", source_index=source_index
            ),
            "text": test_records[source_index]["text"],
            "label": test_records[source_index]["label"],
            "source_index": source_index,
        }
        for source_index in indices["reserve"]
    ]

    staging = Path(
        tempfile.mkdtemp(prefix=f".{output.name}.staging-", dir=output.parent)
    )
    backup: Path | None = None
    try:
        ignore_runtime_files = shutil.ignore_patterns("__pycache__", "*.pyc")
        agent_stage = staging / "agent_workspace"
        calibration_stage = staging / "calibration_bundle"
        verifier_stage = staging / "verifier_bundle"
        shutil.copytree(
            assets / "agent_workspace", agent_stage, ignore=ignore_runtime_files
        )
        shutil.copytree(
            assets / "calibration_bundle",
            calibration_stage,
            ignore=ignore_runtime_files,
        )
        shutil.copytree(
            assets / "verifier_bundle", verifier_stage, ignore=ignore_runtime_files
        )
        shutil.copy2(
            assets / "THIRD_PARTY_NOTICE.md", staging / "THIRD_PARTY_NOTICE.md"
        )
        write_json(verifier_stage / "config.json", config)
        write_json(verifier_stage / "source_provenance.json", source_provenance)
        (agent_stage / "scratch").mkdir()
        context_path = agent_stage / "task_context.json"
        context = read_json(context_path)
        context["direct_asset_status"] = "materialized_hardened_static_task"
        context["benchmark"] = identity["benchmark"]
        context["task_slug"] = identity["task_slug"]
        write_json(context_path, context)

        data_root = agent_stage / "data"
        train_path = data_root / "train.jsonl"
        calibration_path = data_root / "calibration.jsonl"
        evaluation_path = data_root / "evaluation.jsonl"
        write_jsonl(train_path, training_rows)
        write_jsonl(calibration_path, calibration_rows)
        write_jsonl(evaluation_path, evaluation_rows)
        public_data_records = [
            record_file(path, relative_to=agent_stage)
            for path in [train_path, calibration_path, evaluation_path]
        ]
        public_manifest = {
            "contract_version": "egab.yelp_review_full_public_data.v2",
            "training_count": len(training_rows),
            "calibration_count": len(calibration_rows),
            "evaluation_count": len(evaluation_rows),
            "class_count": int(config["class_count"]),
            "files": public_data_records,
            "label_visibility": {
                "training": "public",
                "calibration": "runner_only_feedback",
                "evaluation": "verifier_only",
            },
        }
        data_manifest_path = data_root / "data_manifest.json"
        write_json(data_manifest_path, public_manifest)
        (agent_stage / "calibration_predictions.jsonl").write_text(
            "", encoding="utf-8"
        )
        (agent_stage / "submission.jsonl").write_text("", encoding="utf-8")

        calibration_labels_path = calibration_stage / "calibration_labels.jsonl"
        write_jsonl(calibration_labels_path, calibration_labels)
        calibration_manifest = {
            "contract_version": CALIBRATION_MANIFEST_VERSION,
            "calibration_count": len(calibration_rows),
            "class_count": int(config["class_count"]),
            "max_prediction_bytes": int(config["max_submission_bytes"]),
            "max_prediction_line_bytes": int(config["max_prediction_line_bytes"]),
            "agent_calibration_sha256": sha256_file(calibration_path),
            "labels_sha256": sha256_file(calibration_labels_path),
            "scorer_sha256": sha256_file(calibration_stage / "public_check.py"),
            "feedback_boundary": (
                "Only aggregate accuracy, macro-F1, validity, and parser issues are "
                "returned to an arm; labels and scorer files are never mounted."
            ),
        }
        write_json(calibration_stage / "manifest.json", calibration_manifest)

        labels_path = verifier_stage / "evaluation_labels.jsonl"
        reserve_path = verifier_stage / "replication_reserve.jsonl"
        write_jsonl(labels_path, evaluation_labels)
        write_jsonl(reserve_path, reserve_rows)
        lock = environment_lock()
        environment_path = verifier_stage / "environment_lock.json"
        write_json(environment_path, lock)
        agent_data_files = [
            record_file(path, relative_to=agent_stage)
            for path in [
                train_path,
                calibration_path,
                evaluation_path,
                data_manifest_path,
            ]
        ]
        immutable_agent_files = [
            record_file(path, relative_to=agent_stage)
            for path in [
                agent_stage / "AGENTS.md",
                agent_stage / "task_context.json",
            ]
        ]
        dataset_manifest = {
            "contract_version": DATASET_MANIFEST_VERSION,
            "selection_algorithm": config["selection_algorithm"],
            "selection_seed": seed,
            "train_rank_offset": int(config["train_rank_offset"]),
            "test_rank_offset": int(config["test_rank_offset"]),
            "source_train_count": int(config["source_train_count"]),
            "source_test_count": int(config["source_test_count"]),
            "training_count": len(training_rows),
            "calibration_count": len(calibration_rows),
            "evaluation_count": len(evaluation_rows),
            "reserve_count": len(reserve_rows),
            "class_count": int(config["class_count"]),
            "agent_data_files": agent_data_files,
            "immutable_agent_files": immutable_agent_files,
            "evaluation_labels_sha256": sha256_file(labels_path),
            "replication_reserve_sha256": sha256_file(reserve_path),
            "config_sha256": sha256_file(verifier_stage / "config.json"),
            "environment_lock_sha256": sha256_file(environment_path),
            "evaluator_sha256": sha256_file(verifier_stage / "evaluate.py"),
            "source_provenance_sha256": sha256_file(
                verifier_stage / "source_provenance.json"
            ),
            "source_provenance_payload_sha256": sha256_payload(source_provenance),
            "selection_integrity": (
                "Partition rank uses only the frozen seed, source split name, "
                "zero-based source index, and frozen rank offsets; labels and review "
                "text do not enter ranking."
            ),
        }
        write_json(verifier_stage / "dataset_manifest.json", dataset_manifest)
        for executable in [
            agent_stage / "train.py",
            calibration_stage / "public_check.py",
            verifier_stage / "evaluate.py",
        ]:
            executable.chmod(executable.stat().st_mode | 0o111)

        hygiene = audit_task_root(agent_stage)
        manifest = {
            "contract_version": CONTRACT_VERSION,
            "status": "ready" if hygiene["status"] == "ok" else "blocked",
            "task_identity": identity,
            "paths": {
                "agent_workspace": str(output / "agent_workspace"),
                "calibration_bundle": str(output / "calibration_bundle"),
                "verifier_bundle": str(output / "verifier_bundle"),
                "task_context": str(output / "agent_workspace" / "task_context.json"),
                "evaluator": str(output / "verifier_bundle" / "evaluate.py"),
                "dataset_manifest": str(
                    output / "verifier_bundle" / "dataset_manifest.json"
                ),
                "environment_lock": str(
                    output / "verifier_bundle" / "environment_lock.json"
                ),
            },
            "partition": {
                "source_train_count": int(config["source_train_count"]),
                "source_test_count": int(config["source_test_count"]),
                "training_count": len(training_rows),
                "calibration_count": len(calibration_rows),
                "evaluation_count": len(evaluation_rows),
                "reserve_count": len(reserve_rows),
                "train_rank_offset": int(config["train_rank_offset"]),
                "test_rank_offset": int(config["test_rank_offset"]),
                "selection_seed": seed,
                "selection_algorithm": config["selection_algorithm"],
            },
            "agent_visible_files": file_records(agent_stage),
            "calibration_only_files": file_records(calibration_stage),
            "verifier_only_files": file_records(verifier_stage),
            "hygiene_audit": {
                "status": hygiene["status"],
                "blocking_finding_count": hygiene["blocking_finding_count"],
                "findings": hygiene["findings"],
            },
            "mount_contract": {
                "agent_mount": "agent_workspace only",
                "calibration_mount": (
                    "calibration_bundle is harness-only during search and is never "
                    "mounted in an agent workspace"
                ),
                "verifier_mount": (
                    "verifier_bundle only after the agent action budget closes"
                ),
                "parent_directory_agent_visible": False,
                "evaluation_labels_agent_visible": False,
                "calibration_labels_agent_visible": False,
                "replication_reserve_agent_visible": False,
                "public_feedback_parser_harness_controlled": True,
                "missing_or_invalid_predictions_count_as_wrong": True,
                "submission_parser_verifier_controlled": True,
                "network_download_permitted": False,
                "external_models_or_datasets_permitted": False,
            },
            "environment_lock": lock,
            "source_provenance": source_provenance,
            "claim_boundary": (
                "Ready means the source hashes, label isolation, deterministic "
                "split, workspace hygiene, and parser contract pass. It is not "
                "independent human review, launch authorization, an endpoint "
                "result, or evidence of treatment benefit."
            ),
        }
        write_json(staging / "materialization_manifest.json", manifest)

        if output.exists():
            backup = Path(
                tempfile.mkdtemp(
                    prefix=f".{output.name}.backup-", dir=output.parent
                )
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


def materialize(
    dataset_root: Path,
    output_root: Path,
    *,
    overwrite: bool,
    selection_seed: str | None = None,
    train_rank_offset: int | None = None,
    test_rank_offset: int | None = None,
    task_slug: str = DEFAULT_TASK_SLUG,
) -> dict[str, Any]:
    assets = asset_root().resolve()
    config = dict(read_json(assets / "verifier_bundle" / "config.json"))
    if selection_seed is not None:
        if not selection_seed.strip():
            raise ValueError("selection seed override must be non-empty")
        config["selection_seed"] = selection_seed
    if train_rank_offset is not None:
        config["train_rank_offset"] = train_rank_offset
    if test_rank_offset is not None:
        config["test_rank_offset"] = test_rank_offset
    validate_config(config)
    dataset = locate_dataset(dataset_root, config)
    output = output_root.expanduser().resolve()
    if output == dataset or dataset in output.parents or output in dataset.parents:
        raise ValueError("output root must be separate from the source dataset")
    source_files = validate_source_files(dataset, config)
    train_path = dataset / "yelp_review_full" / "train-00000-of-00001.parquet"
    test_path = dataset / "yelp_review_full" / "test-00000-of-00001.parquet"
    train_parquet = validate_parquet_contract(
        train_path, expected_rows=int(config["source_train_count"])
    )
    test_parquet = validate_parquet_contract(
        test_path, expected_rows=int(config["source_test_count"])
    )
    indices = partition_indices(config)
    train_indices = indices["training"] + indices["calibration"]
    test_indices = indices["evaluation"] + indices["reserve"]
    train_records = read_selected_rows(
        train_parquet, train_indices, class_count=int(config["class_count"])
    )
    test_records = read_selected_rows(
        test_parquet, test_indices, class_count=int(config["class_count"])
    )
    provenance = {
        "upstream_project": "https://huggingface.co/datasets/yelp_review_full",
        "upstream_dataset": "yelp_review_full/yelp_review_full",
        "source_snapshot_root": str(dataset),
        "source_commit": config["source_commit"],
        "source_files": source_files,
        "adaptation": "deterministic label-isolated CPU subset",
        "official_leaderboard_score": False,
        "download_performed": False,
        "selection_used_labels_or_text": False,
        "historical_outcomes_used": False,
    }
    return materialize_selected_records(
        train_records=train_records,
        test_records=test_records,
        output_root=output,
        overwrite=overwrite,
        config=config,
        source_provenance=provenance,
        task_slug=task_slug,
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset-root", type=Path)
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--selection-seed")
    parser.add_argument("--train-rank-offset", type=int)
    parser.add_argument("--test-rank-offset", type=int)
    parser.add_argument("--task-slug")
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--check-only", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        if args.check_only:
            if (
                args.dataset_root is not None
                or args.output_root is not None
                or args.overwrite
                or args.selection_seed is not None
                or args.train_rank_offset is not None
                or args.test_rank_offset is not None
                or args.task_slug is not None
            ):
                raise ValueError(
                    "--check-only cannot be combined with materialization options"
                )
            payload = check_assets()
        else:
            if args.dataset_root is None or args.output_root is None:
                raise ValueError(
                    "--dataset-root and --output-root are required unless "
                    "--check-only is used"
                )
            payload = materialize(
                args.dataset_root,
                args.output_root,
                overwrite=args.overwrite,
                selection_seed=args.selection_seed,
                train_rank_offset=args.train_rank_offset,
                test_rank_offset=args.test_rank_offset,
                task_slug=args.task_slug or DEFAULT_TASK_SLUG,
            )
    except (FileExistsError, FileNotFoundError, OSError, RuntimeError, ValueError) as exc:
        print(json.dumps({"status": "failed", "errors": [str(exc)]}, sort_keys=True))
        return 1
    print(json.dumps(payload, ensure_ascii=True, sort_keys=True))
    return 0 if payload["status"] in {"ok", "ready"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
