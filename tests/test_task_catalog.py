#!/usr/bin/env python3

from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "egab.py"


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(CLI), *args],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def write_task_context(task_root: Path, payload: dict[str, object]) -> None:
    write_json(task_root / "task_context.json", payload)


def write_repair_sheet(path: Path, rows: list[dict[str, str]], fieldnames: list[str]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def test_task_catalog_scores_structured_profiles_and_require_gate(tmp_path: Path) -> None:
    ready_root = tmp_path / "tasks" / "ready"
    incomplete_root = tmp_path / "tasks" / "incomplete"
    write_task_context(
        ready_root,
        {
            "benchmark": "ReadyBench",
            "task_slug": "ready-task",
            "task_family": "Ready task",
            "metric": "validation loss",
            "metric_direction": "min",
            "execution_mode": "lm_training",
            "domain_pack": "lm_static_pack",
            "budget_rounds": "50",
        },
    )
    write_task_context(
        incomplete_root,
        {
            "benchmark": "IncompleteBench",
            "task_slug": "incomplete-task",
            "task_family": "Incomplete task",
            "metric": "score",
            "budget_rounds": "50",
        },
    )
    output_dir = tmp_path / "catalog"

    completed = run_cli(
        "task-catalog",
        "--output-dir",
        str(output_dir),
        "--search-root",
        str(tmp_path / "tasks"),
    )

    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert result["task_count"] == 2
    assert result["profile_ready_count"] == 1
    assert result["profile_incomplete_count"] == 1
    assert result["repair_row_count"] == 3
    catalog = json.loads((output_dir / "task_catalog.json").read_text(encoding="utf-8"))
    rows = {row["task"]: row for row in catalog["tasks"]}
    assert rows["ready-task"]["profile_status"] == "profile_ready"
    assert rows["ready-task"]["metric_direction"] == "lower"
    assert rows["incomplete-task"]["profile_status"] == "profile_incomplete"
    assert rows["incomplete-task"]["missing_profile_fields"] == ["execution_mode", "domain_pack", "metric_direction"]
    schema = json.loads((output_dir / "task_profile_schema.json").read_text(encoding="utf-8"))
    assert schema["required_profile_fields"] == ["execution_mode", "domain_pack", "metric_direction"]
    assert schema["field_specs"]["execution_mode"]["allowed_values"]
    with (output_dir / "task_catalog.csv").open(encoding="utf-8", newline="") as handle:
        assert len(list(csv.DictReader(handle))) == 2
    with (output_dir / "task_profile_repair_sheet.csv").open(encoding="utf-8", newline="") as handle:
        repair_rows = list(csv.DictReader(handle))
    assert [row["field"] for row in repair_rows] == ["domain_pack", "execution_mode", "metric_direction"]
    assert all(row["binding_impact"] == "required_before_outcome_binding" for row in repair_rows)

    strict = run_cli(
        "task-catalog",
        "--output-dir",
        str(tmp_path / "strict_catalog"),
        "--search-root",
        str(tmp_path / "tasks"),
        "--require-profile",
    )
    assert strict.returncode == 1
    strict_payload = json.loads(strict.stdout)
    assert strict_payload["status"] == "failed"


def test_task_catalog_apply_repairs_produces_profile_ready_catalog(tmp_path: Path) -> None:
    task_root = tmp_path / "tasks" / "incomplete"
    write_task_context(
        task_root,
        {
            "benchmark": "RepairBench",
            "task_slug": "repair-task",
            "task_family": "Repair task",
            "metric": "validation loss",
            "budget_rounds": "50",
        },
    )
    catalog_dir = tmp_path / "catalog"
    catalog_result = run_cli("task-catalog", "--output-dir", str(catalog_dir), "--task-root", str(task_root))
    assert catalog_result.returncode == 0, catalog_result.stderr
    repair_sheet = catalog_dir / "task_profile_repair_sheet.csv"
    with repair_sheet.open(encoding="utf-8", newline="") as handle:
        repair_rows = list(csv.DictReader(handle))
        fieldnames = list(repair_rows[0])
    reviewed_values = {
        "domain_pack": "lm_static_pack",
        "execution_mode": "lm_training",
        "metric_direction": "lower",
    }
    for row in repair_rows:
        row["reviewed_value"] = reviewed_values[row["field"]]
        row["review_status"] = "approved"
    filled_repair_sheet = tmp_path / "filled_repair_sheet.csv"
    write_repair_sheet(filled_repair_sheet, repair_rows, fieldnames)
    repaired_dir = tmp_path / "repaired"

    applied = run_cli(
        "task-catalog-apply-repairs",
        "--catalog-json",
        str(catalog_dir / "task_catalog.json"),
        "--repair-sheet-csv",
        str(filled_repair_sheet),
        "--output-dir",
        str(repaired_dir),
        "--require-ready",
    )

    assert applied.returncode == 0, applied.stderr
    applied_payload = json.loads(applied.stdout)
    assert applied_payload["profile_ready_count"] == 1
    assert applied_payload["applied_count"] == 3
    assert applied_payload["rejected_count"] == 0
    repaired_catalog = json.loads((repaired_dir / "repaired_task_catalog.json").read_text(encoding="utf-8"))
    task = repaired_catalog["tasks"][0]
    assert task["profile_status"] == "profile_ready"
    assert task["execution_mode"] == "lm_training"
    assert task["domain_pack"] == "lm_static_pack"
    assert task["metric_direction"] == "lower"

    plan_path = tmp_path / "outcome_collection_plan.json"
    write_json(
        plan_path,
        {
            "contract_version": "egab.outcome_collection_plan.v1",
            "status": "ok",
            "task_binding_slots": [
                {
                    "profile_bucket": "execution_mode=lm_training|domain_pack=lm_static_pack|metric_direction=lower",
                    "profile_slug": "lm-profile",
                    "outcome_slot": "outcome_001",
                    "required_matched_seeds": 3,
                    "required_arms": "NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF",
                    "benchmark": "",
                    "task": "",
                    "task_root": "",
                    "binding_status": "unbound",
                    "notes": "",
                }
            ],
        },
    )
    candidates = run_cli(
        "outcome-binding-candidates",
        "--plan-json",
        str(plan_path),
        "--output-dir",
        str(tmp_path / "candidates"),
        "--catalog-json",
        str(repaired_dir / "repaired_task_catalog.json"),
    )
    assert candidates.returncode == 0, candidates.stderr
    candidate_payload = json.loads(candidates.stdout)
    assert candidate_payload["candidate_binding_count"] == 1


def test_task_catalog_apply_repairs_rejects_invalid_enum(tmp_path: Path) -> None:
    task_root = tmp_path / "tasks" / "invalid"
    write_task_context(
        task_root,
        {
            "benchmark": "InvalidBench",
            "task_slug": "invalid-task",
            "task_family": "Invalid task",
            "metric": "score",
            "budget_rounds": "50",
        },
    )
    catalog_dir = tmp_path / "catalog"
    catalog_result = run_cli("task-catalog", "--output-dir", str(catalog_dir), "--task-root", str(task_root))
    assert catalog_result.returncode == 0, catalog_result.stderr
    repair_sheet = catalog_dir / "task_profile_repair_sheet.csv"
    with repair_sheet.open(encoding="utf-8", newline="") as handle:
        repair_rows = list(csv.DictReader(handle))
        fieldnames = list(repair_rows[0])
    reviewed_values = {
        "domain_pack": "dynamic_task_derived",
        "execution_mode": "not_a_mode",
        "metric_direction": "higher",
    }
    for row in repair_rows:
        row["reviewed_value"] = reviewed_values[row["field"]]
        row["review_status"] = "approved"
    filled_repair_sheet = tmp_path / "invalid_repair_sheet.csv"
    write_repair_sheet(filled_repair_sheet, repair_rows, fieldnames)

    applied = run_cli(
        "task-catalog-apply-repairs",
        "--catalog-json",
        str(catalog_dir / "task_catalog.json"),
        "--repair-sheet-csv",
        str(filled_repair_sheet),
        "--output-dir",
        str(tmp_path / "repaired"),
        "--require-ready",
    )

    assert applied.returncode == 1
    payload = json.loads(applied.stdout)
    assert payload["status"] == "failed"
    assert payload["rejected_count"] == 1


def test_task_catalog_apply_repairs_reclassifies_repaired_template_path(tmp_path: Path) -> None:
    source_catalog = tmp_path / "source_catalog.json"
    missing_root = tmp_path / "missing_root"
    template_root = tmp_path / "templates" / "repaired_root"
    template_root.mkdir(parents=True)
    write_json(
        source_catalog,
        {
            "tasks": [
                {
                    "benchmark": "RepairPathBench",
                    "task": "repair-path-task",
                    "task_root": str(missing_root),
                    "source_type": "catalog",
                    "metric": "accuracy",
                    "metric_direction": "higher",
                    "execution_mode": "prompt_or_inference",
                    "domain_pack": "dynamic_task_derived",
                }
            ]
        },
    )
    catalog_dir = tmp_path / "catalog"
    catalog_result = run_cli("task-catalog", "--output-dir", str(catalog_dir), "--catalog-json", str(source_catalog))
    assert catalog_result.returncode == 0, catalog_result.stderr
    repair_sheet = catalog_dir / "task_profile_repair_sheet.csv"
    with repair_sheet.open(encoding="utf-8", newline="") as handle:
        repair_rows = list(csv.DictReader(handle))
        fieldnames = list(repair_rows[0])
    assert [row["field"] for row in repair_rows] == ["task_root"]
    repair_rows[0]["reviewed_value"] = str(template_root)
    repair_rows[0]["review_status"] = "approved"
    filled_repair_sheet = tmp_path / "filled_repair_sheet.csv"
    write_repair_sheet(filled_repair_sheet, repair_rows, fieldnames)

    applied = run_cli(
        "task-catalog-apply-repairs",
        "--catalog-json",
        str(catalog_dir / "task_catalog.json"),
        "--repair-sheet-csv",
        str(filled_repair_sheet),
        "--output-dir",
        str(tmp_path / "repaired"),
        "--require-ready",
    )

    assert applied.returncode == 1
    payload = json.loads(applied.stdout)
    assert payload["status"] == "failed"
    assert payload["profile_ready_count"] == 0
    repaired = json.loads((tmp_path / "repaired" / "repaired_task_catalog.json").read_text(encoding="utf-8"))
    task = repaired["tasks"][0]
    assert task["source_type"] == "template"
    assert task["profile_status"] == "template_or_example"


def test_task_catalog_feeds_outcome_binding_candidates(tmp_path: Path) -> None:
    task_root = tmp_path / "tasks" / "prompt"
    write_task_context(
        task_root,
        {
            "benchmark": "PromptBench",
            "task_slug": "prompt-task",
            "task_family": "Prompt task",
            "metric": "accuracy",
            "metric_direction": "max",
            "execution_mode": "prompt_or_inference",
            "domain_pack": "dynamic_task_derived",
            "budget_rounds": "50",
        },
    )
    catalog_dir = tmp_path / "catalog"
    catalog_result = run_cli("task-catalog", "--output-dir", str(catalog_dir), "--task-root", str(task_root))
    assert catalog_result.returncode == 0, catalog_result.stderr
    catalog_payload = json.loads(catalog_result.stdout)
    assert catalog_payload["repair_row_count"] == 0

    plan_path = tmp_path / "outcome_collection_plan.json"
    write_json(
        plan_path,
        {
            "contract_version": "egab.outcome_collection_plan.v1",
            "status": "ok",
            "task_binding_slots": [
                {
                    "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
                    "profile_slug": "prompt-profile",
                    "outcome_slot": "outcome_001",
                    "required_matched_seeds": 3,
                    "required_arms": "NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF",
                    "benchmark": "",
                    "task": "",
                    "task_root": "",
                    "binding_status": "unbound",
                    "notes": "",
                }
            ],
        },
    )
    candidates_dir = tmp_path / "candidates"
    candidates = run_cli(
        "outcome-binding-candidates",
        "--plan-json",
        str(plan_path),
        "--output-dir",
        str(candidates_dir),
        "--catalog-json",
        str(catalog_dir / "task_catalog.json"),
    )

    assert candidates.returncode == 0, candidates.stderr
    payload = json.loads(candidates.stdout)
    assert payload["candidate_source_count"] == 1
    assert payload["candidate_binding_count"] == 1
    candidate_payload = json.loads((candidates_dir / "outcome_binding_candidates.json").read_text(encoding="utf-8"))
    top = candidate_payload["slots"][0]["top_candidate"]
    assert top["candidate_id"] == "promptbench__prompt-task"
    assert top["candidate_status"] == "exact_profile_candidate"


def test_task_catalog_rejects_missing_task_root_even_with_complete_profile(tmp_path: Path) -> None:
    source_catalog = tmp_path / "source_catalog.json"
    missing_root = tmp_path / "missing_task_root"
    write_json(
        source_catalog,
        {
            "tasks": [
                {
                    "benchmark": "MissingRootBench",
                    "task": "missing-root-task",
                    "task_root": str(missing_root),
                    "metric": "accuracy",
                    "metric_direction": "higher",
                    "execution_mode": "prompt_or_inference",
                    "domain_pack": "dynamic_task_derived",
                }
            ]
        },
    )
    catalog_dir = tmp_path / "catalog"

    catalog_result = run_cli("task-catalog", "--output-dir", str(catalog_dir), "--catalog-json", str(source_catalog))

    assert catalog_result.returncode == 0, catalog_result.stderr
    payload = json.loads(catalog_result.stdout)
    assert payload["profile_ready_count"] == 0
    assert payload["profile_incomplete_count"] == 1
    assert payload["repair_row_count"] == 1
    catalog = json.loads((catalog_dir / "task_catalog.json").read_text(encoding="utf-8"))
    task = catalog["tasks"][0]
    assert task["profile_status"] == "task_root_missing"
    assert task["task_root_is_dir"] is False
    with (catalog_dir / "task_profile_repair_sheet.csv").open(encoding="utf-8", newline="") as handle:
        repair_rows = list(csv.DictReader(handle))
    assert repair_rows[0]["field"] == "task_root"

    plan_path = tmp_path / "outcome_collection_plan.json"
    write_json(
        plan_path,
        {
            "contract_version": "egab.outcome_collection_plan.v1",
            "status": "ok",
            "task_binding_slots": [
                {
                    "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
                    "profile_slug": "prompt-profile",
                    "outcome_slot": "outcome_001",
                    "required_matched_seeds": 3,
                    "required_arms": "NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF",
                    "benchmark": "",
                    "task": "",
                    "task_root": "",
                    "binding_status": "unbound",
                    "notes": "",
                }
            ],
        },
    )
    candidates = run_cli(
        "outcome-binding-candidates",
        "--plan-json",
        str(plan_path),
        "--output-dir",
        str(tmp_path / "candidates"),
        "--catalog-json",
        str(catalog_dir / "task_catalog.json"),
    )
    assert candidates.returncode == 0, candidates.stderr
    candidate_payload = json.loads(candidates.stdout)
    assert candidate_payload["candidate_binding_count"] == 0


def test_task_catalog_path_overrides_spoofed_catalog_source_type(tmp_path: Path) -> None:
    source_catalog = tmp_path / "source_catalog.json"
    template_root = tmp_path / "templates" / "spoofed"
    template_root.mkdir(parents=True)
    write_json(
        source_catalog,
        {
            "tasks": [
                {
                    "benchmark": "SpoofedBench",
                    "task": "spoofed-template-task",
                    "task_root": str(template_root),
                    "source_type": "catalog",
                    "metric": "accuracy",
                    "metric_direction": "higher",
                    "execution_mode": "prompt_or_inference",
                    "domain_pack": "dynamic_task_derived",
                }
            ]
        },
    )
    catalog_dir = tmp_path / "catalog"

    catalog_result = run_cli("task-catalog", "--output-dir", str(catalog_dir), "--catalog-json", str(source_catalog))

    assert catalog_result.returncode == 0, catalog_result.stderr
    catalog = json.loads((catalog_dir / "task_catalog.json").read_text(encoding="utf-8"))
    task = catalog["tasks"][0]
    assert task["source_type"] == "template"
    assert task["profile_status"] == "template_or_example"
    assert catalog["profile_ready_count"] == 0

    plan_path = tmp_path / "outcome_collection_plan.json"
    write_json(
        plan_path,
        {
            "contract_version": "egab.outcome_collection_plan.v1",
            "status": "ok",
            "task_binding_slots": [
                {
                    "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
                    "profile_slug": "prompt-profile",
                    "outcome_slot": "outcome_001",
                    "required_matched_seeds": 3,
                    "required_arms": "NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF",
                    "benchmark": "",
                    "task": "",
                    "task_root": "",
                    "binding_status": "unbound",
                    "notes": "",
                }
            ],
        },
    )
    candidates = run_cli(
        "outcome-binding-candidates",
        "--plan-json",
        str(plan_path),
        "--output-dir",
        str(tmp_path / "candidates"),
        "--catalog-json",
        str(catalog_dir / "task_catalog.json"),
    )
    assert candidates.returncode == 0, candidates.stderr
    candidate_payload = json.loads(candidates.stdout)
    assert candidate_payload["candidate_binding_count"] == 0
    candidates_json = json.loads((tmp_path / "candidates" / "outcome_binding_candidates.json").read_text(encoding="utf-8"))
    assert candidates_json["candidate_sources"][0]["source_type"] == "template"


def test_task_catalog_blocks_non_executable_complete_profile(tmp_path: Path) -> None:
    task_root = tmp_path / "tasks" / "blocked"
    write_task_context(
        task_root,
        {
            "benchmark": "BlockedBench",
            "task_slug": "blocked-task",
            "task_family": "Blocked task",
            "metric": "accuracy",
            "metric_direction": "higher",
            "execution_mode": "supervised_modeling",
            "domain_pack": "dynamic_task_derived",
            "direct_asset_status": "blocked-no-code",
            "risk_flags": ["source_snapshot_incomplete"],
        },
    )
    catalog_dir = tmp_path / "catalog"

    catalog_result = run_cli("task-catalog", "--output-dir", str(catalog_dir), "--task-root", str(task_root))

    assert catalog_result.returncode == 0, catalog_result.stderr
    catalog = json.loads((catalog_dir / "task_catalog.json").read_text(encoding="utf-8"))
    assert catalog["profile_ready_count"] == 0
    assert catalog["execution_blocked_count"] == 1
    task = catalog["tasks"][0]
    assert task["profile_status"] == "execution_blocked"
    assert task["execution_ready"] is False
    assert task["execution_blockers"]

    plan_path = tmp_path / "outcome_collection_plan.json"
    write_json(
        plan_path,
        {
            "contract_version": "egab.outcome_collection_plan.v1",
            "status": "ok",
            "task_binding_slots": [
                {
                    "profile_bucket": "execution_mode=supervised_modeling|domain_pack=dynamic_task_derived|metric_direction=higher",
                    "profile_slug": "supervised-profile",
                    "outcome_slot": "outcome_001",
                    "required_matched_seeds": 3,
                    "required_arms": "NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF",
                    "benchmark": "",
                    "task": "",
                    "task_root": "",
                    "binding_status": "unbound",
                    "notes": "",
                }
            ],
        },
    )
    candidates = run_cli(
        "outcome-binding-candidates",
        "--plan-json",
        str(plan_path),
        "--output-dir",
        str(tmp_path / "candidates"),
        "--catalog-json",
        str(catalog_dir / "task_catalog.json"),
    )
    assert candidates.returncode == 0, candidates.stderr
    candidate_payload = json.loads(candidates.stdout)
    assert candidate_payload["candidate_binding_count"] == 0


def test_task_root_hygiene_blocks_prior_optimization_artifacts(tmp_path: Path) -> None:
    task_root = tmp_path / "tasks" / "leaky"
    write_task_context(
        task_root,
        {
            "benchmark": "LeakBench",
            "task_slug": "leaky-task",
            "task_family": "Leaky task",
            "metric": "score",
            "metric_direction": "higher",
            "execution_mode": "prompt_or_inference",
            "domain_pack": "dynamic_task_derived",
            "budget_rounds": "50",
            "direct_asset_status": "installed",
        },
    )
    (task_root / "OPTIMIZATION.md").write_text("Best result and failed ideas from prior runs.\n", encoding="utf-8")
    (task_root / "final_patch.diff").write_text("diff --git a/model.py b/model.py\n", encoding="utf-8")
    (task_root / "AGENTS.md").write_text("First read OPTIMIZATION.md before editing.\n", encoding="utf-8")

    completed = run_cli("task-root-hygiene", "--task-root", str(task_root), "--fail-on-blocked")

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "blocked"
    kinds = {finding["kind"] for finding in payload["findings"]}
    assert "prior_optimization_report" in kinds
    assert "prior_patch_artifact" in kinds
    assert "agent_instruction_references_prior_artifact" in kinds


def test_task_catalog_blocks_leaky_profile_ready_root_from_binding(tmp_path: Path) -> None:
    task_root = tmp_path / "tasks" / "leaky"
    write_task_context(
        task_root,
        {
            "benchmark": "LeakBench",
            "task_slug": "leaky-task",
            "task_family": "Leaky task",
            "metric": "score",
            "metric_direction": "higher",
            "execution_mode": "prompt_or_inference",
            "domain_pack": "dynamic_task_derived",
            "budget_rounds": "50",
            "direct_asset_status": "installed",
        },
    )
    (task_root / "OPTIMIZATION.md").write_text("Prior best score and idea library.\n", encoding="utf-8")
    catalog_dir = tmp_path / "catalog"

    catalog_result = run_cli("task-catalog", "--output-dir", str(catalog_dir), "--task-root", str(task_root))

    assert catalog_result.returncode == 0, catalog_result.stderr
    catalog = json.loads((catalog_dir / "task_catalog.json").read_text(encoding="utf-8"))
    assert catalog["profile_ready_count"] == 0
    assert catalog["execution_blocked_count"] == 1
    task = catalog["tasks"][0]
    assert task["profile_status"] == "execution_blocked"
    assert any("hygiene=prior_optimization_report" in blocker for blocker in task["execution_blockers"])

    plan_path = tmp_path / "outcome_collection_plan.json"
    write_json(
        plan_path,
        {
            "contract_version": "egab.outcome_collection_plan.v1",
            "status": "ok",
            "task_binding_slots": [
                {
                    "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
                    "profile_slug": "prompt-profile",
                    "outcome_slot": "outcome_001",
                    "required_matched_seeds": 3,
                    "required_arms": "NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF",
                    "benchmark": "",
                    "task": "",
                    "task_root": "",
                    "binding_status": "unbound",
                    "notes": "",
                }
            ],
        },
    )
    candidates = run_cli(
        "outcome-binding-candidates",
        "--plan-json",
        str(plan_path),
        "--output-dir",
        str(tmp_path / "candidates"),
        "--catalog-json",
        str(catalog_dir / "task_catalog.json"),
    )
    assert candidates.returncode == 0, candidates.stderr
    candidate_payload = json.loads(candidates.stdout)
    assert candidate_payload["candidate_binding_count"] == 0
    candidate_json = json.loads((tmp_path / "candidates" / "outcome_binding_candidates.json").read_text(encoding="utf-8"))
    assert candidate_json["candidate_sources"][0]["execution_ready"] is False


def test_stage_clean_task_root_removes_prior_artifacts_and_sanitizes_agent_instructions(tmp_path: Path) -> None:
    source_root = tmp_path / "source"
    write_task_context(
        source_root,
        {
            "benchmark": "CleanBench",
            "task_slug": "clean-task",
            "task_family": "Clean task",
            "metric": "score",
            "metric_direction": "higher",
            "execution_mode": "prompt_or_inference",
            "domain_pack": "dynamic_task_derived",
            "budget_rounds": "50",
            "direct_asset_status": "installed",
        },
    )
    (source_root / "OPTIMIZATION.md").write_text("Prior best score.\n", encoding="utf-8")
    (source_root / "final_patch.diff").write_text("diff --git a/model.py b/model.py\n", encoding="utf-8")
    (source_root / "AGENTS.md").write_text(
        "# AGENTS\n\n"
        "1. README.md\n"
        "2. OPTIMIZATION.md\n"
        "3. json/metric_contract.json\n",
        encoding="utf-8",
    )
    (source_root / "json").mkdir()
    (source_root / "json" / "metric_contract.json").write_text("{}\n", encoding="utf-8")
    output_root = tmp_path / "clean"

    completed = run_cli(
        "task-root-stage-clean",
        "--source-root",
        str(source_root),
        "--output-root",
        str(output_root),
        "--fail-on-blocked",
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    assert (output_root / "task_context.json").is_file()
    assert not (output_root / "OPTIMIZATION.md").exists()
    assert not (output_root / "final_patch.diff").exists()
    agents_text = (output_root / "AGENTS.md").read_text(encoding="utf-8")
    assert "Clean Staging Note" in agents_text
    assert "OPTIMIZATION.md" not in agents_text
    assert "1. README.md" in agents_text
    assert "2. json/metric_contract.json" in agents_text
    assert Path(payload["staging_manifest_json"]).is_file()


def test_candidate_ranking_prefers_ready_clean_root_over_blocked_duplicate(tmp_path: Path) -> None:
    blocked_root = tmp_path / "tasks" / "blocked"
    clean_root = tmp_path / "tasks" / "clean"
    payload = {
        "benchmark": "DuplicateBench",
        "task_slug": "same-task",
        "task_family": "Duplicate task",
        "metric": "score",
        "metric_direction": "higher",
        "execution_mode": "prompt_or_inference",
        "domain_pack": "dynamic_task_derived",
        "budget_rounds": "50",
        "direct_asset_status": "installed",
    }
    write_task_context(blocked_root, payload)
    write_task_context(clean_root, payload)
    (blocked_root / "OPTIMIZATION.md").write_text("Prior best score.\n", encoding="utf-8")
    plan_path = tmp_path / "outcome_collection_plan.json"
    write_json(
        plan_path,
        {
            "contract_version": "egab.outcome_collection_plan.v1",
            "status": "ok",
            "task_binding_slots": [
                {
                    "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
                    "profile_slug": "prompt-profile",
                    "outcome_slot": "outcome_001",
                    "required_matched_seeds": 3,
                    "required_arms": "NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF",
                    "benchmark": "",
                    "task": "",
                    "task_root": "",
                    "binding_status": "unbound",
                    "notes": "",
                }
            ],
        },
    )

    completed = run_cli(
        "outcome-binding-candidates",
        "--plan-json",
        str(plan_path),
        "--output-dir",
        str(tmp_path / "candidates"),
        "--task-root",
        str(blocked_root),
        "--task-root",
        str(clean_root),
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["candidate_binding_count"] == 1
    candidate_json = json.loads((tmp_path / "candidates" / "outcome_binding_candidates.json").read_text(encoding="utf-8"))
    top = candidate_json["slots"][0]["top_candidate"]
    assert Path(top["task_root"]) == clean_root.resolve()
    assert top["execution_ready"] is True


def test_promote_candidate_bindings_writes_ready_bindings_that_validate(tmp_path: Path) -> None:
    task_root = tmp_path / "tasks" / "ready"
    write_task_context(
        task_root,
        {
            "benchmark": "ReadyBench",
            "task_slug": "ready-task",
            "task_family": "Ready task",
            "metric": "score",
            "metric_direction": "higher",
            "execution_mode": "prompt_or_inference",
            "domain_pack": "dynamic_task_derived",
            "budget_rounds": "50",
            "direct_asset_status": "installed",
        },
    )
    plan_path = tmp_path / "outcome_collection_plan.json"
    write_json(
        plan_path,
        {
            "contract_version": "egab.outcome_collection_plan.v1",
            "status": "ok",
            "task_binding_slots": [
                {
                    "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
                    "profile_slug": "prompt-profile",
                    "outcome_slot": "outcome_001",
                    "required_matched_seeds": 3,
                    "required_arms": "NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF",
                    "benchmark": "",
                    "task": "",
                    "task_root": "",
                    "binding_status": "unbound",
                    "notes": "",
                }
            ],
        },
    )
    candidates_dir = tmp_path / "candidates"
    candidates = run_cli(
        "outcome-binding-candidates",
        "--plan-json",
        str(plan_path),
        "--output-dir",
        str(candidates_dir),
        "--task-root",
        str(task_root),
    )
    assert candidates.returncode == 0, candidates.stderr

    reviewed_csv = tmp_path / "reviewed_task_bindings.csv"
    promotion = run_cli(
        "outcome-bindings-promote-candidates",
        "--candidate-bindings-csv",
        str(candidates_dir / "candidate_task_bindings.csv"),
        "--plan-json",
        str(plan_path),
        "--output-csv",
        str(reviewed_csv),
        "--output-json",
        str(tmp_path / "promotion.json"),
    )
    assert promotion.returncode == 0, promotion.stderr
    promoted_payload = json.loads(promotion.stdout)
    assert promoted_payload["promoted_row_count"] == 1
    with reviewed_csv.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert rows[0]["binding_status"] == "ready"

    validation = run_cli(
        "outcome-bindings-validate",
        "--plan-json",
        str(plan_path),
        "--bindings-csv",
        str(reviewed_csv),
    )
    assert validation.returncode == 0, validation.stderr
    validation_payload = json.loads(validation.stdout)
    assert validation_payload["status"] == "ok"
    assert validation_payload["bound_count"] == 1


def test_promote_candidate_bindings_rejects_unbound_rows(tmp_path: Path) -> None:
    candidate_csv = tmp_path / "candidate_task_bindings.csv"
    write_repair_sheet(
        candidate_csv,
        [
            {
                "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
                "profile_slug": "prompt-profile",
                "outcome_slot": "outcome_001",
                "required_matched_seeds": "3",
                "required_arms": "NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF",
                "benchmark": "",
                "task": "",
                "task_root": "",
                "binding_status": "unbound",
                "notes": "no_candidate_available",
            }
        ],
        [
            "profile_bucket",
            "profile_slug",
            "outcome_slot",
            "required_matched_seeds",
            "required_arms",
            "benchmark",
            "task",
            "task_root",
            "binding_status",
            "notes",
        ],
    )

    promotion = run_cli(
        "outcome-bindings-promote-candidates",
        "--candidate-bindings-csv",
        str(candidate_csv),
        "--output-csv",
        str(tmp_path / "reviewed.csv"),
        "--output-json",
        str(tmp_path / "promotion.json"),
    )

    assert promotion.returncode == 1
    payload = json.loads(promotion.stdout)
    assert payload["status"] == "failed"
    assert "binding_status must be candidate" in payload["errors"][0]


def test_promote_candidate_bindings_rejects_plan_invalid_task_diversity(tmp_path: Path) -> None:
    plan_path = tmp_path / "outcome_collection_plan.json"
    candidate_csv = tmp_path / "candidate_task_bindings.csv"
    repeated_root = tmp_path / "tasks" / "repeated"
    repeated_root.mkdir(parents=True)
    slots = []
    rows = []
    for index in range(1, 10):
        slot = {
            "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
            "profile_slug": "prompt-profile",
            "outcome_slot": f"outcome_{index:03d}",
            "required_matched_seeds": "3",
            "required_arms": "NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF",
            "benchmark": "",
            "task": "",
            "task_root": "",
            "binding_status": "unbound",
            "notes": "task_diversity_required: bind this outcome to a task_root not already counted toward the min_distinct_tasks gate.",
        }
        slots.append(slot)
        row = dict(slot)
        row["benchmark"] = "PromptBench"
        row["task"] = "repeated-task"
        row["task_root"] = str(repeated_root)
        row["binding_status"] = "candidate"
        rows.append(row)
    write_json(
        plan_path,
        {
            "contract_version": "egab.outcome_collection_plan.v1",
            "status": "ok",
            "requirements": {"min_distinct_tasks": 3, "min_outcomes_per_task": 3},
            "current": {"task_coverage": {"task_counts": {}}},
            "task_binding_slots": slots,
        },
    )
    write_repair_sheet(
        candidate_csv,
        rows,
        [
            "profile_bucket",
            "profile_slug",
            "outcome_slot",
            "required_matched_seeds",
            "required_arms",
            "benchmark",
            "task",
            "task_root",
            "binding_status",
            "notes",
        ],
    )

    promotion = run_cli(
        "outcome-bindings-promote-candidates",
        "--candidate-bindings-csv",
        str(candidate_csv),
        "--plan-json",
        str(plan_path),
        "--output-csv",
        str(tmp_path / "reviewed.csv"),
        "--output-json",
        str(tmp_path / "promotion.json"),
    )

    assert promotion.returncode == 1
    payload = json.loads(promotion.stdout)
    assert payload["status"] == "failed"
    assert payload["plan_validation"]["status"] == "failed"
    assert any("requires at least 3" in error for error in payload["errors"])
    assert not (tmp_path / "reviewed.csv").exists()
