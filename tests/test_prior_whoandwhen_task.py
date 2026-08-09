from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[1]
EGAB = ROOT / "egab.py"
FORBIDDEN_CASE_KEYS = {
    "is_correct",
    "is_corrected",
    "labels",
    "level",
    "mistake_agent",
    "mistake_reason",
    "mistake_step",
    "mistake_type",
    "question_ID",
    "system_prompt",
}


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


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8")


def make_source(source_root: Path, *, variant: str = "a") -> Path:
    dataset = source_root / "Who&When" / "Algorithm-Generated"
    agents = ["Planner", "Coder", "Reviewer"]
    for index in range(126):
        step = index % len(agents)
        label_agent = agents[step] if index < 123 else "Unknown Agent"
        write_json(
            dataset / f"case-{index:03d}.json",
            {
                "question_ID": f"private-{index:03d}",
                "question": f"Synthetic question {index} variant {variant}",
                "ground_truth": f"Synthetic answer {index}",
                "mistake_agent": label_agent,
                "mistake_step": str(step),
                "mistake_reason": "verifier-only synthetic reason",
                "history": [
                    {
                        "name": agent,
                        "role": "assistant",
                        "content": f"{variant} step {history_index} for case {index}",
                    }
                    for history_index, agent in enumerate(agents)
                ],
            },
        )
    return source_root


def materialize(source_root: Path, output_root: Path) -> dict[str, Any]:
    result = run_command(
        [
            sys.executable,
            str(EGAB),
            "prior-task-whoandwhen",
            "--source-root",
            str(source_root),
            "--output-root",
            str(output_root),
        ]
    )
    assert result.returncode == 0, result.stderr or result.stdout
    return parse_stdout(result)


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text(
        "".join(json.dumps(row, sort_keys=True) + "\n" for row in rows),
        encoding="utf-8",
    )


def evaluation_command(task_root: Path, *extra: str) -> list[str]:
    return [
        sys.executable,
        str(task_root / "verifier_bundle" / "evaluate.py"),
        "--workspace",
        str(task_root / "agent_workspace"),
        *extra,
    ]


def test_whoandwhen_asset_check_is_read_only() -> None:
    result = run_command(
        [sys.executable, str(EGAB), "prior-task-whoandwhen", "--check-only"]
    )

    assert result.returncode == 0, result.stderr or result.stdout
    payload = parse_stdout(result)
    assert payload["status"] == "ok"
    assert payload["required_file_count"] == 6
    assert len(payload["files"]) == 6
    assert any(row["path"] == "verifier_bundle/evaluate.py" for row in payload["files"])


def test_whoandwhen_materializes_label_isolated_task_and_scores_endpoints(
    tmp_path: Path,
) -> None:
    source = make_source(tmp_path / "source")
    task_root = tmp_path / "whoandwhen-task"
    manifest = materialize(source, task_root)
    workspace = task_root / "agent_workspace"
    verifier = task_root / "verifier_bundle"

    validate("prior_whoandwhen_materialization.schema.json", manifest)
    assert manifest["status"] == "ready"
    assert manifest["partition"] == {
        "source_file_count": 126,
        "structurally_eligible_count": 123,
        "excluded_count": 3,
        "calibration_case_count": 12,
        "evaluation_case_count": 24,
        "reserve_case_count": 87,
        "selection_seed": "egab-whoandwhen-algorithm-generated-v1-20260809",
        "selection_algorithm": "sha256_relative_path_rank_v1",
    }
    assert not (workspace / "verifier_bundle").exists()
    assert not (workspace / "evaluation_labels.jsonl").exists()
    assert (verifier / "evaluation_labels.jsonl").is_file()

    evaluation_cases = sorted((workspace / "evaluation" / "cases").glob("*.json"))
    assert len(evaluation_cases) == 24
    for case_path in evaluation_cases:
        case = json.loads(case_path.read_text(encoding="utf-8"))
        assert set(case) == {"case_id", "source_kind", "question", "ground_truth", "history"}
        assert FORBIDDEN_CASE_KEYS.isdisjoint(case)
        assert all(set(entry) == {"step", "name", "role", "content"} for entry in case["history"])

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
    assert row["execution_ready"] is True
    assert row["task_family"] == "Agent Failure Attribution"
    assert row["execution_mode"] == "prompt_or_inference"
    assert row["domain_pack"] == "dynamic_task_derived"
    assert row["metric_direction"] == "higher"

    public = run_command(
        [sys.executable, "public_check.py", "--predictions", "calibration_predictions.jsonl"],
        cwd=workspace,
    )
    assert public.returncode == 0, public.stderr or public.stdout
    assert parse_stdout(public)["joint_accuracy"] == 0.0
    assert parse_stdout(public)["prediction_coverage"] == 0.0

    empty = run_command(evaluation_command(task_root))
    assert empty.returncode == 0, empty.stderr or empty.stdout
    empty_report = parse_stdout(empty)
    validate("prior_whoandwhen_report.schema.json", empty_report)
    assert empty_report["valid_endpoint"] is True
    assert empty_report["endpoint_value"] == 0.0
    assert empty_report["counts"]["missing_predictions"] == 24

    labels = read_jsonl(verifier / "evaluation_labels.jsonl")
    perfect_predictions = [
        {
            "case_id": label["case_id"],
            "predicted_agent": label["mistake_agent"],
            "predicted_step": label["mistake_step"],
        }
        for label in labels
    ]
    predictions_path = tmp_path / "perfect_predictions.jsonl"
    write_jsonl(predictions_path, perfect_predictions)
    perfect = run_command(
        evaluation_command(task_root, "--predictions", str(predictions_path))
    )
    assert perfect.returncode == 0, perfect.stderr or perfect.stdout
    perfect_report = parse_stdout(perfect)
    validate("prior_whoandwhen_report.schema.json", perfect_report)
    assert perfect_report["endpoint_value"] == 1.0
    assert perfect_report["counts"]["joint_correct"] == 24


def test_whoandwhen_partition_is_path_only_and_parser_rejects_substrings(
    tmp_path: Path,
) -> None:
    first_root = tmp_path / "first-task"
    second_root = tmp_path / "second-task"
    materialize(make_source(tmp_path / "first-source", variant="first"), first_root)
    materialize(make_source(tmp_path / "second-source", variant="second"), second_root)

    first_audit = json.loads(
        (first_root / "verifier_bundle" / "source_audit.json").read_text(encoding="utf-8")
    )
    second_audit = json.loads(
        (second_root / "verifier_bundle" / "source_audit.json").read_text(encoding="utf-8")
    )
    for partition in ["calibration", "evaluation", "reserve"]:
        assert [row["source_path"] for row in first_audit[partition]] == [
            row["source_path"] for row in second_audit[partition]
        ]
    assert first_audit["source_tree_sha256"] != second_audit["source_tree_sha256"]

    labels = read_jsonl(first_root / "verifier_bundle" / "evaluation_labels.jsonl")
    substring_predictions = [
        {
            "case_id": label["case_id"],
            "predicted_agent": label["mistake_agent"] + " extra",
            "predicted_step": label["mistake_step"],
        }
        for label in labels
    ]
    predictions_path = tmp_path / "substring_predictions.jsonl"
    write_jsonl(predictions_path, substring_predictions)
    result = run_command(
        evaluation_command(first_root, "--predictions", str(predictions_path))
    )

    assert result.returncode == 0, result.stderr or result.stdout
    report = parse_stdout(result)
    validate("prior_whoandwhen_report.schema.json", report)
    assert report["agent_accuracy"] == 0.0
    assert report["step_accuracy"] == 1.0
    assert report["endpoint_value"] == 0.0


def test_whoandwhen_verifier_rejects_workspace_escape_and_overwrite_is_safe(
    tmp_path: Path,
) -> None:
    source = make_source(tmp_path / "source")
    task_root = tmp_path / "whoandwhen-task"
    materialize(source, task_root)
    manifest_path = task_root / "verifier_bundle" / "dataset_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["evaluation_cases"][0]["path"] = "../../outside.json"
    write_json(manifest_path, manifest)

    escaped = run_command(evaluation_command(task_root))
    assert escaped.returncode == 1
    escaped_report = parse_stdout(escaped)
    validate("prior_whoandwhen_report.schema.json", escaped_report)
    assert escaped_report["valid_endpoint"] is False
    assert any("path escapes workspace" in error for error in escaped_report["integrity_errors"])

    unrelated = tmp_path / "unrelated"
    unrelated.mkdir()
    sentinel = unrelated / "keep.txt"
    sentinel.write_text("keep\n", encoding="utf-8")
    overwrite = run_command(
        [
            sys.executable,
            str(EGAB),
            "prior-task-whoandwhen",
            "--source-root",
            str(source),
            "--output-root",
            str(unrelated),
            "--overwrite",
        ]
    )
    assert overwrite.returncode == 1
    assert "refusing to overwrite" in overwrite.stdout
    assert sentinel.read_text(encoding="utf-8") == "keep\n"
