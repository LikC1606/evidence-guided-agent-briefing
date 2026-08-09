from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator


ROOT = Path(__file__).resolve().parents[1]
CRITERIA = [
    "sequential_decisions",
    "budget_limited",
    "feedback_available",
    "same_action_space_across_arms",
    "task_native_endpoint_available",
    "evaluator_and_parser_freezable",
    "prior_sources_feasible",
    "no_hidden_answer_dependency",
]


def write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def build_catalog(root: Path, *, task_count: int, duplicate_first: bool = False) -> Path:
    rows: list[dict[str, Any]] = []
    for index in range(task_count):
        task_id = f"task-{index + 1}"
        task_root = root / "tasks" / task_id
        task_root.mkdir(parents=True)
        context = task_root / "task_context.json"
        write_json(context, {"task_id": task_id})
        rows.append(
            {
                "candidate_id": f"candidate-{index + 1}",
                "benchmark": "Synthetic benchmark",
                "task": f"Synthetic task {index + 1}",
                "task_slug": task_id,
                "task_family": f"family-{index % 3 + 1}",
                "task_root": str(task_root),
                "source_path": str(context),
                "source_type": "task_root",
                "profile_status": "profile_ready",
                "execution_ready": True,
                "execution_mode": ["planning", "modeling", "systems"][index % 3],
                "domain_pack": ["static", "dynamic"][index % 2],
                "metric": f"metric-{index + 1}",
                "metric_direction": "higher" if index % 2 == 0 else "lower",
            }
        )
    if duplicate_first:
        duplicate_root = root / "tasks" / "task-1-copy"
        duplicate_root.mkdir(parents=True)
        duplicate_context = duplicate_root / "task_context.json"
        write_json(duplicate_context, {"task_id": "task-1"})
        duplicate = dict(rows[0])
        duplicate["task_root"] = str(duplicate_root)
        duplicate["source_path"] = str(duplicate_context)
        rows.append(duplicate)
    catalog_path = root / "task_catalog.json"
    write_json(
        catalog_path,
        {
            "contract_version": "egab.task_catalog.v1",
            "status": "ok",
            "tasks": rows,
        },
    )
    return catalog_path


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROOT / "egab.py"), "prior-cohort", *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
    )


def initialize(catalog: Path, spec: Path, *, target: int = 6) -> subprocess.CompletedProcess[str]:
    return run_cli(
        "init",
        "--catalog",
        str(catalog),
        "--cohort-id",
        "synthetic-confirmatory-cohort",
        "--selection-seed",
        "synthetic-selection-v1",
        "--target-tasks",
        str(target),
        "--min-families",
        "3",
        "--min-execution-modes",
        "2",
        "--min-domain-packs",
        "2",
        "--max-tasks-per-family",
        "2",
        "--output",
        str(spec),
    )


def approve_spec(
    spec_path: Path,
    *,
    reviewer_type: str = "independent_human",
) -> None:
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    spec["outcome_blindness"] = {
        "attestation_status": "approved",
        "task_outcomes_used_for_selection": False,
        "pilot_effects_used_for_selection": False,
        "development_effects_used_for_selection": False,
        "candidate_universe_changed_after_screening": False,
        "notes": "Reviewed from frozen task mechanics only.",
    }
    spec["reviewer"] = {
        "reviewer_id": "frozen-screening-review-1",
        "reviewer_type": reviewer_type,
        "review_protocol": "Apply every criterion without inspecting task or treatment outcomes.",
    }
    for candidate in spec["candidates"]:
        candidate["review"] = {
            "status": "approved",
            "criteria": {criterion: True for criterion in CRITERIA},
            "rationale": "The task exposes sequential, budgeted decisions and a frozen endpoint.",
            "exclusion_reasons": [],
        }
    write_json(spec_path, spec)


def test_prior_cohort_allows_disclosed_automated_preflight(tmp_path: Path) -> None:
    catalog = build_catalog(tmp_path, task_count=6)
    spec = tmp_path / "cohort_spec.json"
    initialized = initialize(catalog, spec)
    assert initialized.returncode == 0, initialized.stderr or initialized.stdout
    approve_spec(spec, reviewer_type="automated_preflight")
    output = tmp_path / "cohort.json"

    result = run_cli("evaluate", str(spec), "--output", str(output))

    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(output.read_text(encoding="utf-8"))
    validate("prior_task_cohort.schema.json", output)
    assert payload["status"] == "ready"
    assert payload["reviewer"]["reviewer_type"] == "automated_preflight"
    assert any("not be described as independent human" in row for row in payload["warnings"])


def validate(schema_name: str, payload_path: Path) -> None:
    schema = json.loads((ROOT / "schemas" / schema_name).read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(json.loads(payload_path.read_text(encoding="utf-8")))


def test_prior_cohort_selects_deterministic_coverage_without_duplicate_inflation(tmp_path: Path) -> None:
    catalog = build_catalog(tmp_path, task_count=7, duplicate_first=True)
    spec = tmp_path / "cohort_spec.json"
    initialized = initialize(catalog, spec)
    assert initialized.returncode == 0, initialized.stderr or initialized.stdout
    validate("prior_task_cohort_spec.schema.json", spec)
    approve_spec(spec)

    first_output = tmp_path / "cohort_a.json"
    second_output = tmp_path / "cohort_b.json"
    first = run_cli("evaluate", str(spec), "--output", str(first_output))
    second = run_cli("evaluate", str(spec), "--output", str(second_output))

    assert first.returncode == 0, first.stderr or first.stdout
    assert second.returncode == 0, second.stderr or second.stdout
    first_payload = json.loads(first_output.read_text(encoding="utf-8"))
    second_payload = json.loads(second_output.read_text(encoding="utf-8"))
    validate("prior_task_cohort.schema.json", first_output)
    assert first_payload == second_payload
    assert first_payload["status"] == "ready"
    assert first_payload["launch_eligible"] is True
    assert first_payload["counts"]["review_eligible_candidate_count"] == 8
    assert first_payload["counts"]["review_eligible_identity_count"] == 7
    assert first_payload["counts"]["selected_task_count"] == 6
    assert first_payload["counts"]["selected_task_family_count"] == 3
    assert len({row["identity_hash"] for row in first_payload["selected"]}) == 6
    assert sum(row["eligibility"] == "duplicate_identity" for row in first_payload["candidate_audit"]) == 1


def test_prior_cohort_reports_mechanical_gap_before_review(tmp_path: Path) -> None:
    catalog = build_catalog(tmp_path, task_count=3)
    spec = tmp_path / "cohort_spec.json"
    initialized = initialize(catalog, spec)
    assert initialized.returncode == 0, initialized.stderr or initialized.stdout
    output = tmp_path / "cohort.json"

    result = run_cli("evaluate", str(spec), "--output", str(output), "--report-only")

    assert result.returncode == 0, result.stderr or result.stdout
    payload = json.loads(output.read_text(encoding="utf-8"))
    validate("prior_task_cohort.schema.json", output)
    assert payload["status"] == "blocked"
    assert payload["launch_eligible"] is False
    assert payload["counts"]["mechanically_eligible_identity_count"] == 3
    assert payload["counts"]["pending_review_identity_count"] == 3
    assert payload["counts"]["minimum_additional_mechanical_tasks_needed"] == 3
    assert payload["counts"]["minimum_additional_review_eligible_tasks_needed"] == 6


def test_prior_cohort_rejects_catalog_with_outcome_fields(tmp_path: Path) -> None:
    catalog = build_catalog(tmp_path, task_count=6)
    payload = json.loads(catalog.read_text(encoding="utf-8"))
    payload["tasks"][0]["result"] = 0.99
    write_json(catalog, payload)
    spec = tmp_path / "cohort_spec.json"

    result = initialize(catalog, spec)

    assert result.returncode == 1
    assert "prohibited outcome fields" in result.stdout
    assert not spec.exists()


def test_prior_cohort_blocks_catalog_changed_after_initialization(tmp_path: Path) -> None:
    catalog = build_catalog(tmp_path, task_count=6)
    spec = tmp_path / "cohort_spec.json"
    initialized = initialize(catalog, spec)
    assert initialized.returncode == 0, initialized.stderr or initialized.stdout
    approve_spec(spec)
    payload = json.loads(catalog.read_text(encoding="utf-8"))
    payload["tasks"][0]["task"] = "Changed after candidate-universe freeze"
    write_json(catalog, payload)
    output = tmp_path / "cohort.json"

    result = run_cli("evaluate", str(spec), "--output", str(output), "--report-only")

    assert result.returncode == 0, result.stderr or result.stdout
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["status"] == "blocked"
    assert any("catalog_hash" in blocker for blocker in report["blockers"])
    assert any("candidate_universe" in blocker for blocker in report["blockers"])
