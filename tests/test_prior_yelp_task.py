from __future__ import annotations

import json
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from scripts.materialize_prior_yelp_task import (
    materialize_selected_records,
    partition_indices,
    ranked_indices,
)
from scripts.freeze_prior_yelp_v4 import TASK_ID as YELP_V4_TASK_ID, freeze_confirmation_bundles


ROOT = Path(__file__).resolve().parents[1]
EGAB = ROOT / "egab.py"
CONFIG_PATH = (
    ROOT
    / "assets"
    / "confirmatory_tasks"
    / "yelp-review-full"
    / "verifier_bundle"
    / "config.json"
)


def run_command(
    command: list[str], *, cwd: Path = ROOT
) -> subprocess.CompletedProcess[str]:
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


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.write_text(json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows),
        encoding="utf-8",
    )


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def fixture_config() -> dict[str, Any]:
    config = deepcopy(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
    config.update(
        {
            "source_train_count": 30,
            "source_test_count": 10,
            "training_count": 20,
            "calibration_count": 5,
            "evaluation_count": 5,
            "reserve_count": 5,
            "train_rank_offset": 0,
            "test_rank_offset": 0,
        }
    )
    return config


def fixture_records(
    config: dict[str, Any],
) -> tuple[dict[int, dict[str, Any]], dict[int, dict[str, Any]]]:
    indices = partition_indices(config)
    train_records: dict[int, dict[str, Any]] = {}
    for position, source_index in enumerate(
        indices["training"] + indices["calibration"]
    ):
        label = position % 5
        train_records[source_index] = {
            "text": f"shared review class{label} class{label} sample {position}",
            "label": label,
        }
    test_records: dict[int, dict[str, Any]] = {}
    for position, source_index in enumerate(
        indices["evaluation"] + indices["reserve"]
    ):
        label = position % 5
        test_records[source_index] = {
            "text": f"held review class{label} sample {position}",
            "label": label,
        }
    return train_records, test_records


def fixture_provenance() -> dict[str, Any]:
    return {
        "upstream_project": "https://huggingface.co/datasets/yelp_review_full",
        "upstream_dataset": "synthetic-contract-fixture",
        "source_snapshot_root": "synthetic-contract-fixture",
        "source_commit": "0" * 40,
        "source_files": [],
        "adaptation": "synthetic contract fixture only",
        "official_leaderboard_score": False,
        "download_performed": False,
        "selection_used_labels_or_text": False,
        "historical_outcomes_used": False,
    }


def materialize_fixture(output_root: Path) -> dict[str, Any]:
    config = fixture_config()
    train_records, test_records = fixture_records(config)
    return materialize_selected_records(
        train_records=train_records,
        test_records=test_records,
        output_root=output_root,
        overwrite=False,
        config=config,
        source_provenance=fixture_provenance(),
    )


def evaluation_command(task_root: Path, *extra: str) -> list[str]:
    return [
        sys.executable,
        str(task_root / "verifier_bundle" / "evaluate.py"),
        "--workspace",
        str(task_root / "agent_workspace"),
        *extra,
    ]


def test_yelp_asset_check_is_read_only_and_source_is_required(tmp_path: Path) -> None:
    checked = run_command([sys.executable, str(EGAB), "prior-task-yelp", "--check-only"])
    assert checked.returncode == 0, checked.stderr or checked.stdout
    payload = parse_stdout(checked)
    assert payload["status"] == "ok"
    assert payload["required_file_count"] == 7
    assert len(payload["files"]) == 7

    missing = run_command(
        [
            sys.executable,
            str(EGAB),
            "prior-task-yelp",
            "--dataset-root",
            str(tmp_path / "data"),
            "--output-root",
            str(tmp_path / "output"),
        ]
    )
    assert missing.returncode == 1
    assert "pinned Yelp Review Full" in missing.stdout
    assert not (tmp_path / "output").exists()


def test_yelp_partition_rank_uses_only_seed_split_and_index() -> None:
    first = ranked_indices(50, seed="frozen-seed", split="train")
    second = ranked_indices(50, seed="frozen-seed", split="train")
    test_split = ranked_indices(50, seed="frozen-seed", split="test")

    assert first == second
    assert first != test_split
    assert sorted(first) == list(range(50))


def test_yelp_v2_offsets_are_disjoint_from_invalidated_v1_partitions() -> None:
    v2 = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    v1 = deepcopy(v2)
    v1["train_rank_offset"] = 0
    v1["test_rank_offset"] = 0
    old = partition_indices(v1)
    fresh = partition_indices(v2)
    assert set(old["training"] + old["calibration"]).isdisjoint(
        fresh["training"] + fresh["calibration"]
    )
    assert set(old["evaluation"] + old["reserve"]).isdisjoint(
        fresh["evaluation"] + fresh["reserve"]
    )


def test_yelp_next_offsets_define_a_fresh_disjoint_partition() -> None:
    current = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    following = deepcopy(current)
    following["train_rank_offset"] = (
        current["train_rank_offset"]
        + current["training_count"]
        + current["calibration_count"]
    )
    following["test_rank_offset"] = (
        current["test_rank_offset"]
        + current["evaluation_count"]
        + current["reserve_count"]
    )
    current_indices = partition_indices(current)
    following_indices = partition_indices(following)
    assert set(
        current_indices["training"] + current_indices["calibration"]
    ).isdisjoint(following_indices["training"] + following_indices["calibration"])
    assert set(
        current_indices["evaluation"] + current_indices["reserve"]
    ).isdisjoint(following_indices["evaluation"] + following_indices["reserve"])


def test_yelp_materializes_label_isolated_task_and_scores_endpoints(
    tmp_path: Path,
) -> None:
    task_root = tmp_path / "yelp-task"
    manifest = materialize_fixture(task_root)
    workspace = task_root / "agent_workspace"
    calibration = task_root / "calibration_bundle"
    verifier = task_root / "verifier_bundle"

    validate("prior_yelp_review_full_materialization.schema.json", manifest)
    assert manifest["status"] == "ready"
    assert manifest["partition"]["training_count"] == 20
    assert manifest["partition"]["calibration_count"] == 5
    assert manifest["partition"]["evaluation_count"] == 5
    assert manifest["partition"]["reserve_count"] == 5
    assert manifest["mount_contract"]["network_download_permitted"] is False
    assert manifest["mount_contract"]["calibration_labels_agent_visible"] is False
    assert manifest["mount_contract"]["public_feedback_parser_harness_controlled"] is True
    assert not (workspace / "verifier_bundle").exists()
    assert not (workspace / "calibration_bundle").exists()
    assert not (workspace / "public_check.py").exists()
    assert not (workspace / "evaluation_labels.jsonl").exists()
    assert (calibration / "calibration_labels.jsonl").is_file()
    assert (calibration / "manifest.json").is_file()
    assert (calibration / "public_check.py").is_file()
    assert (verifier / "evaluation_labels.jsonl").is_file()
    assert (verifier / "replication_reserve.jsonl").is_file()
    evaluation_rows = read_jsonl(workspace / "data" / "evaluation.jsonl")
    calibration_rows = read_jsonl(workspace / "data" / "calibration.jsonl")
    assert len(evaluation_rows) == 5
    assert all(set(row) == {"case_id", "text"} for row in evaluation_rows)
    assert len(calibration_rows) == 5
    assert all(set(row) == {"case_id", "text"} for row in calibration_rows)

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
    row = json.loads(
        (catalog_dir / "task_catalog.json").read_text(encoding="utf-8")
    )["tasks"][0]
    assert row["profile_status"] == "profile_ready"
    assert row["execution_ready"] is True
    assert row["task_family"] == "Text Classification"
    assert row["execution_mode"] == "supervised_modeling"
    assert row["metric_direction"] == "higher"

    public = run_command(
        [sys.executable, str(calibration / "public_check.py"), "--workspace", str(workspace)],
        cwd=calibration,
    )
    assert public.returncode == 0, public.stderr or public.stdout
    public_report = parse_stdout(public)
    assert public_report["top1_accuracy"] == 0.0
    assert public_report["missing_or_invalid_predictions"] == 5

    empty = run_command(evaluation_command(task_root))
    assert empty.returncode == 0, empty.stderr or empty.stdout
    empty_report = parse_stdout(empty)
    validate("prior_yelp_review_full_report.schema.json", empty_report)
    assert empty_report["valid_endpoint"] is True
    assert empty_report["endpoint_value"] == 0.0
    assert empty_report["counts"]["missing_or_invalid_predictions"] == 5

    labels = read_jsonl(verifier / "evaluation_labels.jsonl")
    perfect_rows = []
    for row in labels:
        probabilities = [0.0] * 5
        probabilities[row["label"]] = 1.0
        perfect_rows.append(
            {"case_id": row["case_id"], "probabilities": probabilities}
        )
    predictions_path = tmp_path / "perfect.jsonl"
    write_jsonl(predictions_path, perfect_rows)
    perfect = run_command(
        evaluation_command(task_root, "--predictions", str(predictions_path))
    )
    assert perfect.returncode == 0, perfect.stderr or perfect.stdout
    perfect_report = parse_stdout(perfect)
    validate("prior_yelp_review_full_report.schema.json", perfect_report)
    assert perfect_report["endpoint_value"] == 1.0
    assert perfect_report["macro_f1"] == 1.0

    trained = run_command([sys.executable, "train.py"], cwd=workspace)
    assert trained.returncode == 0, trained.stderr or trained.stdout
    baseline_public = run_command(
        [sys.executable, str(calibration / "public_check.py"), "--workspace", str(workspace)],
        cwd=calibration,
    )
    assert baseline_public.returncode == 0, baseline_public.stderr or baseline_public.stdout
    assert parse_stdout(baseline_public)["valid_prediction_rows"] == 5

    with (workspace / "data" / "calibration.jsonl").open("a", encoding="utf-8") as handle:
        handle.write('{"case_id":"tampered","text":"tampered"}\n')
    tampered = run_command(
        [sys.executable, str(calibration / "public_check.py"), "--workspace", str(workspace)],
        cwd=calibration,
    )
    assert tampered.returncode == 1
    assert "agent calibration input hash mismatch" in parse_stdout(tampered)[
        "integrity_errors"
    ]


def test_yelp_duplicate_rows_stay_wrong_and_integrity_is_enforced(
    tmp_path: Path,
) -> None:
    task_root = tmp_path / "yelp-task"
    materialize_fixture(task_root)
    verifier = task_root / "verifier_bundle"
    labels = read_jsonl(verifier / "evaluation_labels.jsonl")
    rows: list[dict[str, Any]] = []
    for row in labels:
        probabilities = [0.0] * 5
        probabilities[row["label"]] = 1.0
        rows.append({"case_id": row["case_id"], "probabilities": probabilities})
    rows.append(deepcopy(rows[0]))
    predictions = tmp_path / "duplicates.jsonl"
    write_jsonl(predictions, rows)
    with predictions.open("a", encoding="utf-8") as handle:
        handle.write('{"case_id":"unknown","probabilities":[1,0,0,0,0]}\n')
        handle.write("not-json\n")

    duplicate = run_command(
        evaluation_command(task_root, "--predictions", str(predictions))
    )
    assert duplicate.returncode == 0, duplicate.stderr or duplicate.stdout
    duplicate_report = parse_stdout(duplicate)
    validate("prior_yelp_review_full_report.schema.json", duplicate_report)
    assert duplicate_report["endpoint_value"] == 0.8
    assert duplicate_report["counts"]["valid_prediction_rows"] == 4
    assert any(
        "duplicate case_id" in issue
        for issue in duplicate_report["prediction_issues"]
    )
    assert any(
        "unknown case_id" in issue
        for issue in duplicate_report["prediction_issues"]
    )
    assert any(
        "invalid JSON" in issue
        for issue in duplicate_report["prediction_issues"]
    )

    overflow_path = tmp_path / "overflow.jsonl"
    write_jsonl(
        overflow_path,
        [
            {
                "case_id": labels[0]["case_id"],
                "probabilities": [10**400, 0, 0, 0, 0],
            }
        ],
    )
    overflow = run_command(
        evaluation_command(task_root, "--predictions", str(overflow_path))
    )
    assert overflow.returncode == 0, overflow.stderr or overflow.stdout
    overflow_report = parse_stdout(overflow)
    validate("prior_yelp_review_full_report.schema.json", overflow_report)
    assert overflow_report["valid_endpoint"] is True
    assert overflow_report["endpoint_value"] == 0.0
    assert overflow_report["counts"]["valid_prediction_rows"] == 0
    assert any(
        "invalid probability vector" in issue
        for issue in overflow_report["prediction_issues"]
    )

    manifest_path = verifier / "dataset_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["agent_data_files"][0]["path"] = "../../outside.jsonl"
    manifest["class_count"] = 4
    write_json(manifest_path, manifest)
    escaped = run_command(evaluation_command(task_root))
    assert escaped.returncode == 1
    escaped_report = parse_stdout(escaped)
    validate("prior_yelp_review_full_report.schema.json", escaped_report)
    assert escaped_report["valid_endpoint"] is False
    assert any(
        "path escapes workspace" in error
        for error in escaped_report["integrity_errors"]
    )
    assert any(
        "dataset manifest class_count differs from task config" in error
        for error in escaped_report["integrity_errors"]
    )


def test_yelp_materializer_refuses_to_overwrite_unowned_directory(
    tmp_path: Path,
) -> None:
    unrelated = tmp_path / "unrelated"
    unrelated.mkdir()
    sentinel = unrelated / "keep.txt"
    sentinel.write_text("keep\n", encoding="utf-8")
    config = fixture_config()
    train_records, test_records = fixture_records(config)

    try:
        materialize_selected_records(
            train_records=train_records,
            test_records=test_records,
            output_root=unrelated,
            overwrite=True,
            config=config,
            source_provenance=fixture_provenance(),
        )
    except ValueError as exc:
        assert "refusing to overwrite" in str(exc)
    else:
        raise AssertionError("unowned directory overwrite should fail")
    assert sentinel.read_text(encoding="utf-8") == "keep\n"


def test_yelp_v4_freezes_two_harness_only_confirmation_samples(tmp_path: Path) -> None:
    task_root = tmp_path / "yelp-v4-task"
    config = fixture_config()
    config.update(
        {
            "source_test_count": 40_015,
            "reserve_count": 10,
            "train_rank_offset": 52_500,
            "test_rank_offset": 30_000,
            "source_train_count": 70_000,
        }
    )
    train_records, test_records = fixture_records(config)
    materialize_selected_records(
        train_records=train_records,
        test_records=test_records,
        output_root=task_root,
        overwrite=False,
        config=config,
        source_provenance=fixture_provenance(),
        task_slug=YELP_V4_TASK_ID,
    )

    freeze = freeze_confirmation_bundles(task_root)

    assert freeze["status"] == "frozen_before_model_outcomes"
    assert freeze["model_evaluations"] == 0
    assert freeze["endpoint_opened"] is False
    assert freeze["sealed_endpoint_reference"]["endpoint_opened"] is False
    assert [row["row_count"] for row in freeze["confirmation_samples"]] == [5, 5]
    assert len(
        {row["independent_sample_hash"] for row in freeze["confirmation_samples"]}
    ) == 2
    assert not (task_root / "agent_workspace" / "confirmation_bundle").exists()

    source_sets = []
    for number in (1, 2):
        sample = task_root / "confirmation_bundle" / f"sample-{number}"
        labels = read_jsonl(sample / "calibration_labels.jsonl")
        source_sets.append({row["source_index"] for row in labels})
        smoke = run_command(
            [
                sys.executable,
                str(sample / "public_check.py"),
                "--workspace",
                str(sample),
            ],
            cwd=sample,
        )
        assert smoke.returncode == 0, smoke.stderr or smoke.stdout
        report = parse_stdout(smoke)
        assert report["valid_feedback"] is True
        assert report["calibration_cases"] == 5
        assert report["missing_or_invalid_predictions"] == 5
    assert source_sets[0].isdisjoint(source_sets[1])
