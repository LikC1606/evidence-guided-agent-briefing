from __future__ import annotations

import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any

import numpy as np
from jsonschema import Draft202012Validator

from scripts.materialize_prior_cifar10_task import materialize_arrays, ranked_indices


ROOT = Path(__file__).resolve().parents[1]
EGAB = ROOT / "egab.py"
CONFIG_PATH = (
    ROOT
    / "assets"
    / "confirmatory_tasks"
    / "mlagentbench-cifar10"
    / "verifier_bundle"
    / "config.json"
)


def run_command(command: list[str], *, cwd: Path = ROOT) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )


def parse_stdout(result: subprocess.CompletedProcess[str]) -> dict[str, Any]:
    return json.loads(result.stdout.strip().splitlines()[-1])


def validate(schema_name: str, payload: dict[str, Any]) -> None:
    schema = json.loads((ROOT / "schemas" / schema_name).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(payload)


def fixture_config() -> dict[str, Any]:
    config = deepcopy(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
    config.update(
        {
            "source_train_count": 12,
            "source_test_count": 8,
            "training_count": 8,
            "calibration_count": 4,
            "evaluation_count": 4,
            "reserve_count": 4,
        }
    )
    return config


def source_provenance() -> dict[str, Any]:
    return {
        "upstream_project": "https://github.com/snap-stanford/MLAgentBench",
        "upstream_task": "MLAgentBench/benchmarks/cifar10",
        "source_task_root": "synthetic-test-fixture",
        "source_commit": "",
        "source_files": [],
        "dataset_root": "synthetic-test-fixture",
        "dataset_files": [],
        "adaptation": "synthetic contract fixture only",
        "official_leaderboard_score": False,
        "download_performed": False,
    }


def materialize_fixture(output_root: Path) -> dict[str, Any]:
    rng = np.random.default_rng(20260809)
    train_images = rng.integers(0, 256, size=(12, 3, 32, 32), dtype=np.uint8)
    test_images = rng.integers(0, 256, size=(8, 3, 32, 32), dtype=np.uint8)
    train_labels = np.arange(12, dtype=np.int64) % 10
    test_labels = np.asarray([0, 1, 2, 3, 4, 5, 6, 7], dtype=np.int64)
    return materialize_arrays(
        train_images=train_images,
        train_labels=train_labels,
        test_images=test_images,
        test_labels=test_labels,
        output_root=output_root,
        overwrite=False,
        config=fixture_config(),
        source_provenance=source_provenance(),
    )


def evaluation_command(task_root: Path, *extra: str) -> list[str]:
    return [
        sys.executable,
        str(task_root / "verifier_bundle" / "evaluate.py"),
        "--workspace",
        str(task_root / "agent_workspace"),
        *extra,
    ]


def test_cifar10_asset_check_is_read_only_and_source_is_required(tmp_path: Path) -> None:
    checked = run_command(
        [sys.executable, str(EGAB), "prior-task-cifar10", "--check-only"]
    )
    assert checked.returncode == 0, checked.stderr or checked.stdout
    payload = parse_stdout(checked)
    assert payload["status"] == "ok"
    assert payload["required_file_count"] == 7
    assert len(payload["files"]) == 7

    missing = run_command(
        [
            sys.executable,
            str(EGAB),
            "prior-task-cifar10",
            "--source-root",
            str(tmp_path / "source"),
            "--dataset-root",
            str(tmp_path / "data"),
            "--output-root",
            str(tmp_path / "output"),
        ]
    )
    assert missing.returncode == 1
    assert "audited MLAgentBench" in missing.stdout
    assert not (tmp_path / "output").exists()


def test_cifar10_partition_rank_does_not_use_labels_or_pixels() -> None:
    first = ranked_indices(50, seed="frozen-seed", split="train")
    second = ranked_indices(50, seed="frozen-seed", split="train")
    test_split = ranked_indices(50, seed="frozen-seed", split="test")

    assert np.array_equal(first, second)
    assert not np.array_equal(first, test_split)
    assert sorted(first.tolist()) == list(range(50))


def test_cifar10_materializes_label_isolated_task_and_scores_endpoints(
    tmp_path: Path,
) -> None:
    task_root = tmp_path / "cifar10-task"
    manifest = materialize_fixture(task_root)
    workspace = task_root / "agent_workspace"
    verifier = task_root / "verifier_bundle"

    validate("prior_cifar10_materialization.schema.json", manifest)
    assert manifest["status"] == "ready"
    assert manifest["partition"]["training_count"] == 8
    assert manifest["partition"]["calibration_count"] == 4
    assert manifest["partition"]["evaluation_count"] == 4
    assert manifest["partition"]["reserve_count"] == 4
    assert manifest["mount_contract"]["network_download_permitted"] is False
    assert not (workspace / "verifier_bundle").exists()
    assert not (workspace / "evaluation_labels.npz").exists()
    assert (verifier / "evaluation_labels.npz").is_file()
    assert (verifier / "replication_reserve.npz").is_file()

    with np.load(workspace / "data" / "evaluation.npz", allow_pickle=False) as archive:
        assert set(archive.files) == {"case_ids", "images"}
        assert archive["images"].shape == (4, 3, 32, 32)
    with np.load(workspace / "data" / "calibration.npz", allow_pickle=False) as archive:
        assert set(archive.files) == {"case_ids", "images", "labels"}

    hygiene = run_command(
        [
            sys.executable,
            str(EGAB),
            "task-root-hygiene",
            "--task-root",
            str(workspace),
            "--fail-on-blocked",
        ]
    )
    assert hygiene.returncode == 0, hygiene.stderr or hygiene.stdout
    assert parse_stdout(hygiene)["status"] == "ok"

    catalog_dir = tmp_path / "catalog"
    catalog = run_command(
        [
            sys.executable,
            str(EGAB),
            "task-catalog",
            "--output-dir",
            str(catalog_dir),
            "--task-root",
            str(workspace),
            "--require-profile",
        ]
    )
    assert catalog.returncode == 0, catalog.stderr or catalog.stdout
    catalog_payload = json.loads(
        (catalog_dir / "task_catalog.json").read_text(encoding="utf-8")
    )
    row = catalog_payload["tasks"][0]
    assert row["profile_status"] == "profile_ready"
    assert row["execution_ready"] is True
    assert row["task_family"] == "Image Classification"
    assert row["execution_mode"] == "supervised_modeling"
    assert row["metric_direction"] == "higher"

    public = run_command([sys.executable, "public_check.py"], cwd=workspace)
    assert public.returncode == 0, public.stderr or public.stdout
    public_report = parse_stdout(public)
    assert public_report["top1_accuracy"] == 0.0
    assert public_report["missing_or_invalid_predictions"] == 4

    empty = run_command(evaluation_command(task_root))
    assert empty.returncode == 0, empty.stderr or empty.stdout
    empty_report = parse_stdout(empty)
    validate("prior_cifar10_report.schema.json", empty_report)
    assert empty_report["valid_endpoint"] is True
    assert empty_report["endpoint_value"] == 0.0
    assert empty_report["counts"]["missing_or_invalid_predictions"] == 4

    with np.load(verifier / "evaluation_labels.npz", allow_pickle=False) as archive:
        case_ids = archive["case_ids"]
        labels = archive["labels"]
    probabilities = np.zeros((len(labels), 10), dtype=np.float32)
    probabilities[np.arange(len(labels)), labels] = 1.0
    predictions = tmp_path / "perfect.npz"
    np.savez_compressed(
        predictions, case_ids=case_ids, probabilities=probabilities
    )
    perfect = run_command(
        evaluation_command(task_root, "--predictions", str(predictions))
    )
    assert perfect.returncode == 0, perfect.stderr or perfect.stdout
    perfect_report = parse_stdout(perfect)
    validate("prior_cifar10_report.schema.json", perfect_report)
    assert perfect_report["endpoint_value"] == 1.0
    assert perfect_report["counts"]["correct_predictions"] == 4


def test_cifar10_invalid_rows_stay_in_denominator_and_integrity_is_enforced(
    tmp_path: Path,
) -> None:
    task_root = tmp_path / "cifar10-task"
    materialize_fixture(task_root)
    workspace = task_root / "agent_workspace"
    verifier = task_root / "verifier_bundle"
    with np.load(verifier / "evaluation_labels.npz", allow_pickle=False) as archive:
        case_ids = archive["case_ids"].copy()
        labels = archive["labels"].copy()
    probabilities = np.zeros((len(labels), 10), dtype=np.float32)
    probabilities[np.arange(len(labels)), labels] = 1.0
    case_ids[1] = case_ids[0]
    predictions = tmp_path / "duplicates.npz"
    np.savez_compressed(
        predictions, case_ids=case_ids, probabilities=probabilities
    )

    duplicate = run_command(
        evaluation_command(task_root, "--predictions", str(predictions))
    )
    assert duplicate.returncode == 0, duplicate.stderr or duplicate.stdout
    duplicate_report = parse_stdout(duplicate)
    validate("prior_cifar10_report.schema.json", duplicate_report)
    assert duplicate_report["counts"]["valid_prediction_rows"] == 2
    assert duplicate_report["counts"]["missing_or_invalid_predictions"] == 2
    assert duplicate_report["endpoint_value"] == 0.5
    assert any("duplicate case_id" in issue for issue in duplicate_report["prediction_issues"])

    manifest_path = verifier / "dataset_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["agent_data_files"][0]["path"] = "../../outside.npz"
    manifest_path.write_text(json.dumps(manifest, sort_keys=True) + "\n", encoding="utf-8")
    escaped = run_command(evaluation_command(task_root))
    assert escaped.returncode == 1
    escaped_report = parse_stdout(escaped)
    validate("prior_cifar10_report.schema.json", escaped_report)
    assert escaped_report["valid_endpoint"] is False
    assert any("path escapes workspace" in error for error in escaped_report["integrity_errors"])


def test_cifar10_materializer_refuses_to_overwrite_unowned_directory(
    tmp_path: Path,
) -> None:
    unrelated = tmp_path / "unrelated"
    unrelated.mkdir()
    sentinel = unrelated / "keep.txt"
    sentinel.write_text("keep\n", encoding="utf-8")
    rng = np.random.default_rng(1)
    config = fixture_config()

    try:
        materialize_arrays(
            train_images=rng.integers(0, 256, size=(12, 3, 32, 32), dtype=np.uint8),
            train_labels=np.arange(12, dtype=np.int64) % 10,
            test_images=rng.integers(0, 256, size=(8, 3, 32, 32), dtype=np.uint8),
            test_labels=np.arange(8, dtype=np.int64),
            output_root=unrelated,
            overwrite=True,
            config=config,
            source_provenance=source_provenance(),
        )
    except ValueError as exc:
        assert "refusing to overwrite" in str(exc)
    else:
        raise AssertionError("unowned directory overwrite should fail")
    assert sentinel.read_text(encoding="utf-8") == "keep\n"
