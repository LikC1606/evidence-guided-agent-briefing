#!/usr/bin/env python3

from __future__ import annotations

import csv
import json
import subprocess
import sys
from pathlib import Path

from test_pipeline_gate import write_reviewed_memo
from test_retrieval_quality_gate import write_strong_retrieval, write_weak_retrieval
from scripts.run_batch_pipeline_gate import missing_checks, repair_action


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "run_batch_pipeline_gate.py"
CLI = ROOT / "egab.py"


def test_batch_gate_repair_action_names_actionable_route_step() -> None:
    payload = {
        "steps": [
            {
                "name": "brief_quality",
                "status": "failed",
                "payload": {
                    "missing_checks": ["actionable_route_step"],
                    "mandatory_missing_checks": ["actionable_route_step"],
                },
            }
        ]
    }

    action = repair_action(payload)

    assert "concrete first implementation action" in action
    assert "first route item" in action
    assert "actionable route" in action.lower()


def test_batch_gate_repair_action_names_first_route_item_present() -> None:
    payload = {
        "steps": [
            {
                "name": "brief_quality",
                "status": "failed",
                "payload": {
                    "missing_checks": ["first_route_item_present"],
                    "mandatory_missing_checks": ["first_route_item_present"],
                },
            }
        ]
    }

    action = repair_action(payload)

    assert "explicit first route item" in action
    assert "bullet or numbered" in action
    assert "route section" in action


def test_batch_gate_repair_action_names_route_evidence_link() -> None:
    payload = {
        "steps": [
            {
                "name": "brief_quality",
                "status": "failed",
                "payload": {
                    "missing_checks": ["route_evidence_link"],
                    "mandatory_missing_checks": ["route_evidence_link"],
                },
            }
        ]
    }

    action = repair_action(payload)

    assert "supporting evidence IDs" in action
    assert "first route item" in action
    assert "route section" in action


def test_batch_gate_repair_action_names_route_edit_surface_link() -> None:
    payload = {
        "steps": [
            {
                "name": "brief_quality",
                "status": "failed",
                "payload": {
                    "missing_checks": ["route_edit_surface_link"],
                    "mandatory_missing_checks": ["route_edit_surface_link"],
                },
            }
        ]
    }

    action = repair_action(payload)

    assert "allowed edit surface" in action
    assert "first route item" in action
    assert "route section" in action


def test_batch_gate_repair_action_names_route_forbidden_surface_guard() -> None:
    payload = {
        "steps": [
            {
                "name": "brief_quality",
                "status": "failed",
                "payload": {
                    "missing_checks": ["route_forbidden_surface_guard"],
                    "mandatory_missing_checks": ["route_forbidden_surface_guard"],
                },
            }
        ]
    }

    action = repair_action(payload)

    assert "forbidden edit" in action
    assert "first route item" in action
    assert "route section" in action


def test_batch_gate_repair_action_names_route_budget_guard() -> None:
    payload = {
        "steps": [
            {
                "name": "brief_quality",
                "status": "failed",
                "payload": {
                    "missing_checks": ["route_budget_guard"],
                    "mandatory_missing_checks": ["route_budget_guard"],
                },
            }
        ]
    }

    action = repair_action(payload)

    assert "budget/resource guard" in action
    assert "first route item" in action
    assert "route section" in action


def test_batch_gate_repair_action_names_route_pivot_rule() -> None:
    payload = {
        "steps": [
            {
                "name": "brief_quality",
                "status": "failed",
                "payload": {
                    "missing_checks": ["route_pivot_rule"],
                    "mandatory_missing_checks": ["route_pivot_rule"],
                },
            }
        ]
    }

    action = repair_action(payload)

    assert "pivot rule" in action
    assert "first route item" in action
    assert "route section" in action


def test_batch_gate_repair_action_names_route_metric_guard() -> None:
    payload = {
        "steps": [
            {
                "name": "brief_quality",
                "status": "failed",
                "payload": {
                    "missing_checks": ["route_metric_guard"],
                    "mandatory_missing_checks": ["route_metric_guard"],
                },
            }
        ]
    }

    action = repair_action(payload)

    assert "metric/success guard" in action
    assert "first route item" in action
    assert "route section" in action


def test_batch_gate_repair_action_names_route_context_fit() -> None:
    payload = {
        "steps": [
            {
                "name": "brief_quality",
                "status": "failed",
                "payload": {
                    "missing_checks": ["route_context_fit"],
                    "mandatory_missing_checks": ["route_context_fit"],
                },
            }
        ]
    }

    action = repair_action(payload)

    assert "context fit" in action
    assert "first route item" in action
    assert "route section" in action


def test_batch_gate_repair_action_names_route_risk_control() -> None:
    payload = {
        "steps": [
            {
                "name": "brief_quality",
                "status": "failed",
                "payload": {
                    "missing_checks": ["route_risk_control"],
                    "mandatory_missing_checks": ["route_risk_control"],
                },
            }
        ]
    }

    action = repair_action(payload)

    assert "risk control" in action
    assert "first route item" in action
    assert "route section" in action



def test_batch_gate_repair_action_names_route_scope_guard() -> None:
    payload = {
        "steps": [
            {
                "name": "brief_quality",
                "status": "failed",
                "payload": {
                    "missing_checks": ["route_scope_guard"],
                    "mandatory_missing_checks": ["route_scope_guard"],
                },
            }
        ]
    }

    action = repair_action(payload)

    assert "scope guard" in action
    assert "first route item" in action
    assert "one small reversible mechanism" in action
    assert "forbids combining unrelated mechanisms" in action
    assert "route section" in action

def test_batch_gate_repair_action_names_route_claim_boundary() -> None:
    payload = {
        "steps": [
            {
                "name": "brief_quality",
                "status": "failed",
                "payload": {
                    "missing_checks": ["route_claim_boundary"],
                    "mandatory_missing_checks": ["route_claim_boundary"],
                },
            }
        ]
    }

    action = repair_action(payload)

    assert "claim boundary" in action
    assert "first route item" in action
    assert "route section" in action


def write_non_lm_mismatched_memo(task_root: Path) -> None:
    (task_root / "task_context.json").write_text(
        json.dumps(
            {
                "task_objective": "Improve protein binding affinity regression.",
                "benchmark": "protein binding scaffold split",
                "metric": "Spearman correlation, higher is better",
                "task_regime": "non-LM supervised regression",
                "allowed_edits": ["featurizer", "model head", "optimizer"],
                "forbidden_edits": ["labels", "evaluator", "split", "budget"],
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (task_root / "evidence_registry.json").write_text(
        json.dumps(
            [{"evidence_id": "E_ROUTE", "source": "scholarly", "title": "Protein binding route evidence"}],
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (task_root / "reviewed_memo_v2.md").write_text(
        "# Reviewed Memo v2\n\n"
        "## Recommended route candidates\n\n"
        "- Start with a reversible transformer attention route.\n\n"
        "## Route evidence\n\n"
        "- E_ROUTE supports attention/KV changes under fixed-budget transformer training.\n\n"
        "## Claim-boundary evidence\n\n"
        "- Evidence supports route priority only, not endpoint superiority.\n",
        encoding="utf-8",
    )


def test_batch_gate_runs_multiple_task_roots_and_writes_summary(tmp_path: Path) -> None:
    tasks_root = tmp_path / "tasks"
    good = tasks_root / "good-task"
    weak = tasks_root / "weak-task"
    write_strong_retrieval(good)
    write_reviewed_memo(good)
    write_weak_retrieval(weak)
    write_reviewed_memo(weak)
    output_dir = tmp_path / "batch-report"

    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(tasks_root), "--output-dir", str(output_dir), "--overwrite"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["status"] == "failed"
    assert payload["task_count"] == 2
    assert payload["pass_count"] == 1
    assert payload["fail_count"] == 1
    rows = {Path(row["task_root"]).name: row for row in payload["tasks"]}
    assert rows["good-task"]["status"] == "ok"
    assert rows["good-task"]["route_taxonomy_status"] == "ok"
    assert rows["good-task"]["evidence_pool_status"] == "ok"
    assert rows["good-task"]["no_brief_isolation_status"] == "ok"
    assert rows["good-task"]["arm_manifest_schema_status"] == "ok"
    assert rows["good-task"]["first_route_contract_source"] == "first_route_item"
    assert rows["good-task"]["first_route_contract_complete"] is True
    assert rows["good-task"]["first_route_required_evidence_ids"] == ["E_IMPL", "E_ROUTE"]
    assert rows["good-task"]["first_route_missing_checks"] == []
    assert rows["good-task"]["route_taxonomy_mode"] == "lm_static_pack"
    assert rows["good-task"]["lm_domain_pack_used"] is True
    assert rows["good-task"]["explicit_non_lm_task"] is False
    assert "reviewed_memo_route" in rows["good-task"]["route_families"]
    assert rows["weak-task"]["status"] == "failed"
    assert rows["weak-task"]["route_taxonomy_status"] == ""
    assert "repair_action" in rows["weak-task"]
    assert "retrieval" in rows["weak-task"]["repair_action"].lower()
    assert rows["weak-task"]["priority"] == "P0"
    assert rows["weak-task"]["repair_cost"] == "medium"
    assert rows["weak-task"]["gate_score"] < 0.75
    assert "task_relevance" in rows["weak-task"]["missing_checks"]
    assert payload["tasks"][0]["task_name"] == "weak-task"
    assert payload["repair_template_coverage"]["covered_count"] == 6
    assert payload["repair_template_coverage"]["total_failed_missing_check_count"] == 6
    assert payload["repair_template_coverage"]["coverage_ratio"] == 1.0
    assert payload["repair_template_coverage"]["uncovered_missing_checks"] == []
    assert (output_dir / "batch_pipeline_gate_report.json").is_file()
    assert (output_dir / "batch_pipeline_gate_report.md").is_file()
    assert Path(payload["report_jsonl_path"]).name == "batch_pipeline_gate_tasks.jsonl"
    assert Path(payload["report_csv_path"]).name == "batch_pipeline_gate_tasks.csv"
    jsonl_rows = [
        json.loads(line)
        for line in (output_dir / "batch_pipeline_gate_tasks.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert [row["task_name"] for row in jsonl_rows] == ["weak-task", "good-task"]
    assert "task_relevance" in jsonl_rows[0]["missing_checks"]
    with (output_dir / "batch_pipeline_gate_tasks.csv").open(encoding="utf-8", newline="") as handle:
        csv_rows = list(csv.DictReader(handle))
    assert [row["task_name"] for row in csv_rows] == ["weak-task", "good-task"]
    assert "task_relevance" in csv_rows[0]["missing_checks"]
    assert csv_rows[1]["evidence_pool_status"] == "ok"
    assert csv_rows[1]["no_brief_isolation_status"] == "ok"
    assert csv_rows[1]["arm_manifest_schema_status"] == "ok"
    assert csv_rows[1]["first_route_contract_source"] == "first_route_item"
    assert csv_rows[1]["first_route_contract_complete"] == "true"
    assert csv_rows[1]["first_route_required_evidence_ids"] == "E_IMPL;E_ROUTE"
    assert csv_rows[1]["first_route_missing_checks"] == ""
    report_md = (output_dir / "batch_pipeline_gate_report.md").read_text(encoding="utf-8")
    assert "# Batch Pipeline Gate Report" in report_md
    assert "| good-task | ok |" in report_md
    assert "| weak-task | failed | P0 | medium | retrieval_quality |" in report_md
    assert "Score" in report_md
    assert "Missing checks" in report_md
    assert "task_relevance" in report_md
    assert "Priority" in report_md
    assert "Repair cost" in report_md
    assert "Repair action" in report_md
    assert "First route" in report_md
    assert "## Route Taxonomy Summary" in report_md
    assert "## Evidence Pool Summary" in report_md
    assert "## No-Brief Isolation Summary" in report_md
    assert "## Arm Manifest Schema Summary" in report_md
    assert "- Audited tasks: `1`" in report_md
    assert "- LM static pack tasks: `1`" in report_md
    assert "Taxonomy" in report_md
    assert "| good-task | ok | P3 | none |  |  |  |  | ok / lm_static_pack / LM=true | ok / match=true | ok | ok |" in report_md


def test_batch_gate_forwards_optional_diagnostic_arms(tmp_path: Path) -> None:
    tasks_root = tmp_path / "tasks"
    good = tasks_root / "good-task"
    write_strong_retrieval(good)
    write_reviewed_memo(good)
    output_dir = tmp_path / "batch-report"

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            str(tasks_root),
            "--output-dir",
            str(output_dir),
            "--overwrite",
            "--diagnostic-arms",
            "IRRELEVANT_BRIEF,SEARCH_ONLY",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["diagnostic_arms"] == ["IRRELEVANT_BRIEF", "SEARCH_ONLY"]
    row = payload["tasks"][0]
    assert row["diagnostic_arm_status"] == "ok"
    assert row["diagnostic_arms"] == ["IRRELEVANT_BRIEF", "SEARCH_ONLY"]
    assert (good / "arm_artifacts" / "IRRELEVANT_BRIEF" / "irrelevant_brief.md").is_file()
    assert (good / "arm_artifacts" / "SEARCH_ONLY" / "search_only_brief.md").is_file()
    report_md = (output_dir / "batch_pipeline_gate_report.md").read_text(encoding="utf-8")
    assert "## Diagnostic Arm Summary" in report_md
    assert "- Requested diagnostic arms: `IRRELEVANT_BRIEF, SEARCH_ONLY`" in report_md
    assert "- Diagnostic-arm failures: `0`" in report_md
    with (output_dir / "batch_pipeline_gate_tasks.csv").open(encoding="utf-8", newline="") as handle:
        csv_row = next(csv.DictReader(handle))
    assert csv_row["diagnostic_arm_status"] == "ok"
    assert csv_row["diagnostic_arms"] == "IRRELEVANT_BRIEF;SEARCH_ONLY"


def test_cli_batch_gate_forwards_to_script(tmp_path: Path) -> None:
    tasks_root = tmp_path / "tasks"
    good = tasks_root / "good-task"
    write_strong_retrieval(good)
    write_reviewed_memo(good)

    result = subprocess.run(
        [sys.executable, str(CLI), "batch-gate", str(tasks_root), "--overwrite"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["task_count"] == 1
    assert payload["pass_count"] == 1


def test_batch_gate_can_export_only_failed_priority_rows(tmp_path: Path) -> None:
    tasks_root = tmp_path / "tasks"
    good = tasks_root / "good-task"
    weak = tasks_root / "weak-task"
    write_strong_retrieval(good)
    write_reviewed_memo(good)
    write_weak_retrieval(weak)
    write_reviewed_memo(weak)
    output_dir = tmp_path / "batch-report"

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            str(tasks_root),
            "--output-dir",
            str(output_dir),
            "--overwrite",
            "--only-failed",
            "--min-priority",
            "P0",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["filter"] == {"only_failed": True, "min_priority": "P0"}
    assert payload["discovered_task_count"] == 2
    assert payload["included_task_count"] == 1
    assert payload["task_count"] == 1
    assert payload["pass_count"] == 0
    assert payload["fail_count"] == 1
    assert [row["task_name"] for row in payload["tasks"]] == ["weak-task"]
    jsonl_rows = [
        json.loads(line)
        for line in (output_dir / "batch_pipeline_gate_tasks.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert [row["task_name"] for row in jsonl_rows] == ["weak-task"]
    with (output_dir / "batch_pipeline_gate_tasks.csv").open(encoding="utf-8", newline="") as handle:
        csv_rows = list(csv.DictReader(handle))
    assert [row["task_name"] for row in csv_rows] == ["weak-task"]


def test_batch_gate_writes_repair_plan_grouped_by_missing_check(tmp_path: Path) -> None:
    tasks_root = tmp_path / "tasks"
    good = tasks_root / "good-task"
    weak = tasks_root / "weak-task"
    write_strong_retrieval(good)
    write_reviewed_memo(good)
    write_weak_retrieval(weak)
    write_reviewed_memo(weak)
    output_dir = tmp_path / "batch-report"

    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(tasks_root), "--output-dir", str(output_dir), "--overwrite"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert Path(payload["repair_plan_path"]).name == "repair_plan.md"
    repair_plan = (output_dir / "repair_plan.md").read_text(encoding="utf-8")
    assert "# Batch Repair Plan" in repair_plan
    assert "## task_relevance" in repair_plan
    assert "weak-task" in repair_plan
    assert "P0" in repair_plan
    assert "rewrite retrieval queries" in repair_plan
    assert "Template:" in repair_plan
    assert "benchmark + metric + route terms" in repair_plan
    assert "Repair-template coverage:" in repair_plan
    assert "`6/6`" in repair_plan


def test_batch_gate_auto_repairs_non_lm_taxonomy_mismatch(tmp_path: Path) -> None:
    tasks_root = tmp_path / "tasks"
    mismatched = tasks_root / "taxonomy-mismatch"
    write_strong_retrieval(mismatched)
    write_non_lm_mismatched_memo(mismatched)
    output_dir = tmp_path / "batch-report"

    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(tasks_root), "--output-dir", str(output_dir), "--overwrite"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0
    payload = json.loads(result.stdout)
    row = payload["tasks"][0]
    assert row["task_name"] == "taxonomy-mismatch"
    assert row["failed_step"] == ""
    assert row["route_taxonomy_status"] == "ok"
    assert row["route_taxonomy_mode"] == "dynamic_task_derived"
    assert row["explicit_non_lm_task"] is True
    assert "route_taxonomy_mismatch" not in row["missing_checks"]
    assert row["repair_action"] == ""
    assert payload["repair_template_coverage"]["covered_missing_checks"] == []
    report_md = (output_dir / "batch_pipeline_gate_report.md").read_text(encoding="utf-8")
    assert "- Taxonomy failures: `0`" in report_md
    repair_plan = (output_dir / "repair_plan.md").read_text(encoding="utf-8")
    assert "No actionable failed tasks" in repair_plan
    assert "## route_taxonomy_mismatch" not in repair_plan


def test_batch_gate_names_route_taxonomy_repair_action() -> None:
    payload = {
        "steps": [
            {
                "name": "verify_policy_ir",
                "status": "failed",
                "payload": {
                    "route_taxonomy": {
                        "errors": ["route taxonomy uses LM static pack for an explicit non-LM task"],
                    }
                },
            }
        ]
    }

    assert missing_checks(payload) == ["route_taxonomy_mismatch"]
    assert "repair route taxonomy" in repair_action(payload).lower()


def test_batch_gate_can_use_external_repair_template_file(tmp_path: Path) -> None:
    tasks_root = tmp_path / "tasks"
    weak = tasks_root / "weak-task"
    write_weak_retrieval(weak)
    write_reviewed_memo(weak)
    templates_path = tmp_path / "repair_templates.json"
    templates_path.write_text(
        json.dumps({"task_relevance": "Template: custom collaborator query guidance."}, ensure_ascii=False),
        encoding="utf-8",
    )
    output_dir = tmp_path / "batch-report"

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            str(tasks_root),
            "--output-dir",
            str(output_dir),
            "--overwrite",
            "--repair-templates",
            str(templates_path),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["repair_templates_path"] == str(templates_path.resolve())
    repair_plan = (output_dir / "repair_plan.md").read_text(encoding="utf-8")
    assert "Template: custom collaborator query guidance." in repair_plan
    assert "benchmark + metric + route terms" not in repair_plan


def test_batch_gate_can_initialize_editable_repair_templates(tmp_path: Path) -> None:
    target = tmp_path / "my_repair_templates.json"

    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--init-repair-templates", str(target)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["repair_templates_path"] == str(target.resolve())
    copied = json.loads(target.read_text(encoding="utf-8"))
    assert "task_relevance" in copied
    assert "benchmark + metric + route terms" in copied["task_relevance"]


def test_batch_gate_can_print_config_example() -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--print-config-example"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["repair_templates"]["task_relevance"].startswith("Template:")
    assert "recommended_repair_template_keys" in payload["missing_check_registry"]
    assert "task_relevance" in payload["missing_check_registry"]["recommended_repair_template_keys"]


def test_batch_gate_can_validate_repair_templates(tmp_path: Path) -> None:
    valid_path = tmp_path / "valid_templates.json"
    valid_path.write_text(
        json.dumps(
            {
                "actionable_route_step": "Template: custom actionable route guidance.",
                "arm_manifest_schema": "Template: custom arm manifest schema guidance.",
                "good_rounds": "Template: custom good-round guidance.",
                "implementation_coverage": "Template: custom implementation guidance.",
                "multi_source_coverage": "Template: custom source guidance.",
                "negative_or_failure_coverage": "Template: custom negative-evidence guidance.",
                "no_brief_contamination": "Template: custom no-brief isolation guidance.",
                "not_too_thin": "Template: custom thickness guidance.",
                "first_route_item_present": "Template: custom first-route item guidance.",
                "retrieval_artifacts_present": "Template: custom artifact guidance.",
                "route_budget_guard": "Template: custom budget guard guidance.",
                "route_claim_boundary": "Template: custom route-claim guidance.",
                "route_context_fit": "Template: custom context-fit guidance.",
                "route_edit_surface_link": "Template: custom route edit-surface guidance.",
                "route_evidence_link": "Template: custom route evidence-link guidance.",
                "route_forbidden_surface_guard": "Template: custom forbidden-surface guidance.",
                "route_metric_guard": "Template: custom metric guard guidance.",
                "route_pivot_rule": "Template: custom route-pivot guidance.",
                "route_risk_control": "Template: custom route-risk guidance.",
                "route_scope_guard": "Template: custom route-scope guidance.",
                "evidence_pool_mismatch": "Template: custom evidence-pool repair guidance.",
                "route_taxonomy_mismatch": "Template: custom taxonomy repair guidance.",
                "task_relevance": "Template: custom collaborator query guidance.",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--validate-repair-templates", str(valid_path)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["template_count"] == 23
    assert payload["repair_templates_path"] == str(valid_path.resolve())
    assert payload["warnings"] == []


def test_batch_gate_rejects_invalid_repair_templates(tmp_path: Path) -> None:
    invalid_path = tmp_path / "invalid_templates.json"
    invalid_path.write_text(json.dumps({"task_relevance": ""}, ensure_ascii=False), encoding="utf-8")

    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--validate-repair-templates", str(invalid_path)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["status"] == "failed"
    assert "empty template for task_relevance" in payload["findings"]


def test_batch_gate_warns_about_missing_and_unknown_repair_template_keys(tmp_path: Path) -> None:
    templates_path = tmp_path / "partial_templates.json"
    templates_path.write_text(
        json.dumps(
            {
                "task_relevance": "Template: custom collaborator query guidance.",
                "custom_check": "Template: custom experimental guidance.",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--validate-repair-templates", str(templates_path)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert "missing recommended template key: implementation_coverage" in payload["warnings"]
    assert "missing recommended template key: route_taxonomy_mismatch" in payload["warnings"]
    assert "unknown template key: custom_check" in payload["warnings"]


def test_batch_gate_validates_repair_templates_against_missing_check_registry(tmp_path: Path) -> None:
    registry_path = tmp_path / "missing_check_registry.json"
    registry_path.write_text(
        json.dumps({"recommended_repair_template_keys": ["task_relevance", "custom_check"]}, ensure_ascii=False),
        encoding="utf-8",
    )
    templates_path = tmp_path / "templates.json"
    templates_path.write_text(
        json.dumps({"task_relevance": "Template: relevance guidance."}, ensure_ascii=False),
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--validate-repair-templates",
            str(templates_path),
            "--missing-check-registry",
            str(registry_path),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["missing_check_registry_path"] == str(registry_path.resolve())
    assert "missing recommended template key: custom_check" in payload["warnings"]
    assert "missing recommended template key: implementation_coverage" not in payload["warnings"]


def test_batch_gate_rejects_invalid_missing_check_registry_keys(tmp_path: Path) -> None:
    registry_path = tmp_path / "missing_check_registry.json"
    registry_path.write_text(
        json.dumps({"recommended_repair_template_keys": ["task_relevance", "", "task_relevance"]}, ensure_ascii=False),
        encoding="utf-8",
    )
    templates_path = tmp_path / "templates.json"
    templates_path.write_text(
        json.dumps({"task_relevance": "Template: relevance guidance."}, ensure_ascii=False),
        encoding="utf-8",
    )

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--validate-repair-templates",
            str(templates_path),
            "--missing-check-registry",
            str(registry_path),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["status"] == "failed"
    assert "empty recommended repair template key" in payload["findings"]
    assert "duplicate recommended repair template key: task_relevance" in payload["findings"]


def test_batch_gate_prechecks_repair_templates_before_running_tasks(tmp_path: Path) -> None:
    tasks_root = tmp_path / "tasks"
    weak = tasks_root / "weak-task"
    write_weak_retrieval(weak)
    write_reviewed_memo(weak)
    invalid_path = tmp_path / "invalid_templates.json"
    invalid_path.write_text(json.dumps({"task_relevance": ""}, ensure_ascii=False), encoding="utf-8")
    output_dir = tmp_path / "batch-report"

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            str(tasks_root),
            "--output-dir",
            str(output_dir),
            "--overwrite",
            "--repair-templates",
            str(invalid_path),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["status"] == "failed"
    assert payload["failed_step"] == "validate_repair_templates"
    assert "empty template for task_relevance" in payload["findings"]
    assert not output_dir.exists()


def test_batch_gate_can_fail_on_min_repair_template_coverage(tmp_path: Path) -> None:
    tasks_root = tmp_path / "tasks"
    weak = tasks_root / "weak-task"
    write_weak_retrieval(weak)
    write_reviewed_memo(weak)
    templates_path = tmp_path / "partial_templates.json"
    templates_path.write_text(
        json.dumps({"task_relevance": "Template: custom collaborator query guidance."}, ensure_ascii=False),
        encoding="utf-8",
    )
    output_dir = tmp_path / "batch-report"

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            str(tasks_root),
            "--output-dir",
            str(output_dir),
            "--overwrite",
            "--repair-templates",
            str(templates_path),
            "--min-repair-template-coverage",
            "1.0",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["failed_step"] == "repair_template_coverage"
    assert payload["repair_template_coverage"]["coverage_ratio"] < 1.0
    assert payload["repair_template_coverage"]["min_required_coverage_ratio"] == 1.0
    assert "multi_source_coverage" in payload["repair_template_coverage"]["uncovered_missing_checks"]
    assert (output_dir / "batch_pipeline_gate_report.json").is_file()
