#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from test_retrieval_quality_gate import write_strong_retrieval, write_weak_retrieval
from scripts.run_pipeline_gate import render_markdown


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "run_pipeline_gate.py"
CLI = ROOT / "egab.py"


def write_reviewed_memo(task_root: Path) -> None:
    (task_root / "evidence_registry.json").write_text(
        json.dumps(
            [
                {"evidence_id": "E_ROUTE", "source": "scholarly", "title": "Route evidence"},
                {"evidence_id": "E_IMPL", "source": "github", "title": "Implementation evidence"},
            ],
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
        "- E_ROUTE supports attention/KV changes under fixed-budget transformer training.\n"
        "- E_IMPL supports implementation feasibility with small reversible patches.\n\n"
        "## Failure-mode evidence\n\n"
        "- E_ROUTE warns that aggressive changes can cause instability or OOM.\n\n"
        "## Claim-boundary evidence\n\n"
        "- Evidence supports route priority only, not endpoint superiority.\n",
        encoding="utf-8",
    )


def test_pipeline_gate_compiles_and_passes_clean_task(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    write_strong_retrieval(task_root)
    write_reviewed_memo(task_root)

    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(task_root), "--overwrite"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["passed"] is True
    assert [step["name"] for step in payload["steps"]] == [
        "retrieval_quality",
        "compile_reviewed_memo",
        "arm_artifacts",
        "verify_policy_ir",
        "brief_quality",
    ]
    assert all(step["status"] == "ok" for step in payload["steps"])
    assert (task_root / "agent_brief.md").is_file()
    assert (task_root / "agent_brief_audit.md").is_file()
    assert (task_root / "policy_ir.json").is_file()
    brief_text = (task_root / "agent_brief.md").read_text(encoding="utf-8")
    audit_text = (task_root / "agent_brief_audit.md").read_text(encoding="utf-8")
    assert "## Evidence mechanism cards" not in brief_text
    assert "## Evidence mechanism cards" in audit_text
    assert "Metric hypothesis:" in audit_text
    assert (task_root / "arm_artifacts" / "artifact_hashes.csv").is_file()
    free_manifest = json.loads(
        (task_root / "arm_artifacts" / "FREE_TEXT_BRIEF" / "mount_manifest.json").read_text(encoding="utf-8")
    )
    verified_manifest = json.loads(
        (task_root / "arm_artifacts" / "VERIFIED_POLICY_BRIEF" / "mount_manifest.json").read_text(encoding="utf-8")
    )
    no_brief_declaration = json.loads(
        (task_root / "arm_artifacts" / "NO_BRIEF" / "empty_artifact_declaration.json").read_text(encoding="utf-8")
    )
    assert free_manifest["artifact_bundle_hash"].startswith("sha256:")
    assert verified_manifest["artifact_bundle_hash"].startswith("sha256:")
    assert no_brief_declaration["artifact_bundle_hash"] == "NO_ARTIFACTS"
    assert (task_root / "pipeline_gate_report.json").is_file()
    assert (task_root / "pipeline_gate_report.md").is_file()
    report_md = (task_root / "pipeline_gate_report.md").read_text(encoding="utf-8")
    assert "# Pipeline Gate Report" in report_md
    assert "| retrieval_quality | ok |" in report_md
    assert "| compile_reviewed_memo | ok |" in report_md
    assert "| arm_artifacts | ok |" in report_md
    assert "| verify_policy_ir | ok |" in report_md
    assert "| brief_quality | ok |" in report_md
    assert "## Route Taxonomy Audit" in report_md
    assert "- Mode: `lm_static_pack`" in report_md
    assert "- LM domain pack used: `true`" in report_md
    verify_payload = next(step["payload"] for step in payload["steps"] if step["name"] == "verify_policy_ir")
    assert verify_payload["route_taxonomy_status"] == "ok"
    assert verify_payload["route_taxonomy"]["mode"] == "lm_static_pack"
    assert verify_payload["evidence_pool_status"] == "ok"
    assert verify_payload["no_brief_isolation_status"] == "ok"
    assert verify_payload["arm_manifest_schema_status"] == "ok"
    assert "- Status: `ok`" in report_md
    assert "## Evidence Pool Audit" in report_md
    assert "## No-Brief Isolation Audit" in report_md
    assert "## Arm Manifest Schema Audit" in report_md
    assert "## First Route Contract Audit" in report_md
    assert "- Complete: `true`" in report_md
    assert "- Source: `first_route_item`" in report_md
    assert "- Required evidence IDs: `E_IMPL, E_ROUTE`" in report_md
    assert "- Required pivot rules: `" in report_md
    assert "equal-budget validation" in report_md
    assert "- Required claim boundaries: `Evidence supports route priority only, not endpoint superiority.`" in report_md
    assert "- Evidence IDs: `E_IMPL, E_ROUTE`" in report_md
    assert "- Missing checks: `<none>`" in report_md


def test_pipeline_gate_can_generate_optional_diagnostic_arms(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    write_strong_retrieval(task_root)
    write_reviewed_memo(task_root)

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            str(task_root),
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
    arm_artifacts_payload = next(step["payload"] for step in payload["steps"] if step["name"] == "arm_artifacts")
    assert arm_artifacts_payload["arms"] == [
        "NO_BRIEF",
        "FREE_TEXT_BRIEF",
        "VERIFIED_POLICY_BRIEF",
        "IRRELEVANT_BRIEF",
        "SEARCH_ONLY",
    ]
    verify_payload = next(step["payload"] for step in payload["steps"] if step["name"] == "verify_policy_ir")
    assert verify_payload["diagnostic_arm_status"] == "ok"
    assert (task_root / "arm_artifacts" / "IRRELEVANT_BRIEF" / "irrelevant_brief.md").is_file()
    assert (task_root / "arm_artifacts" / "SEARCH_ONLY" / "search_only_brief.md").is_file()
    report_md = (task_root / "pipeline_gate_report.md").read_text(encoding="utf-8")
    assert "## Diagnostic Arm Audit" in report_md
    assert "- Diagnostic arms requested: `IRRELEVANT_BRIEF, SEARCH_ONLY`" in report_md
    assert "- Status: `ok`" in report_md


def test_pipeline_gate_stops_before_compile_when_retrieval_is_weak(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    write_weak_retrieval(task_root)
    write_reviewed_memo(task_root)

    result = subprocess.run(
        [sys.executable, str(SCRIPT), str(task_root), "--overwrite"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["status"] == "failed"
    assert payload["passed"] is False
    assert [step["name"] for step in payload["steps"]] == ["retrieval_quality"]
    assert payload["steps"][0]["status"] == "failed"
    assert not (task_root / "agent_brief.md").exists()
    report_md = (task_root / "pipeline_gate_report.md").read_text(encoding="utf-8")
    assert "# Pipeline Gate Report" in report_md
    assert "- Status: `failed`" in report_md
    assert "| retrieval_quality | failed |" in report_md


def test_cli_pipeline_gate_forwards_to_script(tmp_path: Path) -> None:
    task_root = tmp_path / "task"
    write_strong_retrieval(task_root)
    write_reviewed_memo(task_root)

    result = subprocess.run(
        [sys.executable, str(CLI), "pipeline-gate", str(task_root), "--overwrite"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["passed"] is True


def test_pipeline_report_renders_route_evidence_binding_quality() -> None:
    report = render_markdown(
        {
            "status": "ok",
            "passed": True,
            "task_root": "/tmp/task",
            "checked_at_utc": "2026-06-18T00:00:00+00:00",
            "steps": [
                {
                    "name": "profile_quality",
                    "status": "ok",
                    "payload": {
                        "status": "ok",
                        "score": 1.0,
                        "profile_summary": {
                            "execution_mode": "supervised_modeling",
                            "domain_pack": "dynamic_task_derived",
                        },
                        "repair_status": "ok",
                        "missing_checks": [],
                        "mandatory_missing_checks": [],
                        "route_evidence_mechanism_binding_quality": {
                            "status": "ok",
                            "score": 0.92,
                            "route_count": 2,
                            "ok_route_count": 2,
                            "weak_route_count": 0,
                            "failed_route_count": 0,
                            "routes": [],
                        },
                    },
                }
            ],
            "diagnostic_arms": [],
        }
    )

    assert "## Route-Evidence Binding Quality" in report
    assert "- Status: `ok`" in report
    assert "- Score: `0.92`" in report
    assert "- Non-ok route summary: `<none>`" in report
