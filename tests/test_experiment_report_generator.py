#!/usr/bin/env python3

from __future__ import annotations

import sys
import json
import subprocess
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "generate_experiment_report.py"
CLI = ROOT / "egab.py"
EXPECTED = ROOT / "examples" / "minimal" / "expected"


def test_generate_experiment_report_writes_paper_facing_json_and_markdown(tmp_path: Path) -> None:
    output_dir = tmp_path / "report"

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--protocol",
            str(EXPECTED / "experiment_protocol.json"),
            "--valid-run-summary",
            str(EXPECTED / "valid_run_summary.json"),
            "--process-metrics",
            str(EXPECTED / "process_metrics_by_arm.json"),
            "--endpoint-metrics",
            str(EXPECTED / "endpoint_metrics_by_arm.json"),
            "--endpoint-comparison",
            str(EXPECTED / "endpoint_comparison" / "matched_arm_comparison.json"),
            "--process-comparison",
            str(EXPECTED / "process_comparison" / "matched_arm_comparison.json"),
            "--output-dir",
            str(output_dir),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads((output_dir / "experiment_report.json").read_text(encoding="utf-8"))
    assert payload["contract_version"] == "egab.experiment_report.v1"
    assert payload["experiment_name"] == "structure_vs_prose_minimal"
    assert payload["primary_comparison"]["control_arm"] == "FREE_TEXT_BRIEF"
    assert payload["primary_comparison"]["treatment_arm"] == "VERIFIED_POLICY_BRIEF"
    assert payload["evidence_pool_control"]["require_matching_evidence_fingerprint"] is True
    assert payload["evidence_pool_control"]["free_text_arm"] == "FREE_TEXT_BRIEF"
    assert payload["evidence_pool_control"]["verified_policy_arm"] == "VERIFIED_POLICY_BRIEF"
    assert payload["claim_status"]["proxy_review_not_human_validation"] is True
    assert payload["claim_status"]["matched_seed_count_min"] == 1
    assert "VERIFIED_POLICY_BRIEF" in payload["endpoint_arms"]
    assert "FREE_TEXT_BRIEF" in payload["endpoint_arms"]
    assert "VERIFIED_POLICY_BRIEF" in payload["process_arms"]
    assert "FREE_TEXT_BRIEF" in payload["process_arms"]
    assert any(row["metric"] == "best_at_2" for row in payload["endpoint_comparisons"])
    assert any(row["metric"] == "route_entropy" for row in payload["process_comparisons"])

    markdown = (output_dir / "experiment_report.md").read_text(encoding="utf-8")
    assert markdown.startswith("# EGAB Experiment Report")
    assert "## Primary Comparison" in markdown
    assert "`FREE_TEXT_BRIEF` -> `VERIFIED_POLICY_BRIEF`" in markdown
    assert "## Evidence Pool Control" in markdown
    assert "require_matching_evidence_fingerprint" in markdown
    assert "## Claim Boundary" in markdown
    assert "Proxy review is not independent human validation." in markdown
    assert "| best_at_2 |" in markdown
    assert "## Process Paired Comparisons" in markdown
    assert "| route_entropy |" in markdown
    assert "## Reproducibility Checklist" in markdown


def test_cli_report_dispatches_experiment_report_generator(tmp_path: Path) -> None:
    output_dir = tmp_path / "report"

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "report",
            "--protocol",
            str(EXPECTED / "experiment_protocol.json"),
            "--valid-run-summary",
            str(EXPECTED / "valid_run_summary.json"),
            "--process-metrics",
            str(EXPECTED / "process_metrics_by_arm.json"),
            "--endpoint-metrics",
            str(EXPECTED / "endpoint_metrics_by_arm.json"),
            "--endpoint-comparison",
            str(EXPECTED / "endpoint_comparison" / "matched_arm_comparison.json"),
            "--process-comparison",
            str(EXPECTED / "process_comparison" / "matched_arm_comparison.json"),
            "--output-dir",
            str(output_dir),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    assert (output_dir / "experiment_report.json").is_file()


def test_generate_experiment_report_includes_diagnostic_comparisons(tmp_path: Path) -> None:
    fixture_dir = tmp_path / "fixture"
    shutil.copytree(EXPECTED, fixture_dir)
    protocol_path = fixture_dir / "experiment_protocol.json"
    protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
    protocol["diagnostic_arms"] = [
        {
            "name": "IRRELEVANT_BRIEF",
            "artifact_contract": "Plausible but task-irrelevant negative-control brief only.",
            "analysis_role": "diagnostic_only",
            "must_not_mount": ["agent_brief.md", "policy_ir.json", "evidence_registry.json"],
        },
        {
            "name": "SEARCH_ONLY",
            "artifact_contract": "Retained evidence summaries only; no memo review, agent_brief.md, or policy_ir.json.",
            "analysis_role": "diagnostic_only",
            "must_not_mount": ["agent_brief.md", "policy_ir.json", "reviewed_memo_v2.md"],
        },
    ]
    protocol["diagnostic_comparisons"] = [
        {
            "control_arm": "SEARCH_ONLY",
            "treatment_arm": "VERIFIED_POLICY_BRIEF",
            "purpose": "Separate retrieval-only evidence from reviewed policy compilation.",
            "claim_scope": "mechanism diagnostic, not primary endpoint superiority",
        },
        {
            "control_arm": "IRRELEVANT_BRIEF",
            "treatment_arm": "VERIFIED_POLICY_BRIEF",
            "purpose": "Detect generic verbosity or placebo-brief effects.",
            "claim_scope": "mechanism diagnostic, not primary endpoint superiority",
        },
    ]
    protocol_path.write_text(json.dumps(protocol, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    output_dir = tmp_path / "report"

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--protocol",
            str(protocol_path),
            "--valid-run-summary",
            str(fixture_dir / "valid_run_summary.json"),
            "--process-metrics",
            str(fixture_dir / "process_metrics_by_arm.json"),
            "--endpoint-metrics",
            str(fixture_dir / "endpoint_metrics_by_arm.json"),
            "--endpoint-comparison",
            str(fixture_dir / "endpoint_comparison" / "matched_arm_comparison.json"),
            "--process-comparison",
            str(fixture_dir / "process_comparison" / "matched_arm_comparison.json"),
            "--output-dir",
            str(output_dir),
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    report = json.loads((output_dir / "experiment_report.json").read_text(encoding="utf-8"))
    assert report["diagnostic_arms"] == protocol["diagnostic_arms"]
    assert report["diagnostic_comparisons"] == protocol["diagnostic_comparisons"]
    assert report["claim_status"]["diagnostic_endpoint_claim_allowed"] is False

    markdown = (output_dir / "experiment_report.md").read_text(encoding="utf-8")
    assert "## Diagnostic Arms" in markdown
    assert "| SEARCH_ONLY | diagnostic_only |" in markdown
    assert "## Diagnostic Comparisons" in markdown
    assert "`SEARCH_ONLY` -> `VERIFIED_POLICY_BRIEF`" in markdown
    assert "mechanism diagnostic, not primary endpoint superiority" in markdown
