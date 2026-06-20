#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "evaluate_generalization_suite.py"
CLI = ROOT / "egab.py"


def test_generalization_suite_passes_cross_domain_policy_gates(tmp_path: Path) -> None:
    output = tmp_path / "generalization_suite_report.json"
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "--output", str(output)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["passed"] is True
    assert payload["pass_rate"] >= 0.9
    assert payload["task_count"] >= 11
    assert payload["outcome_evidence_boundary"]["estimates_positive_effect_probability"] is False
    assert payload["outcome_evidence_boundary"]["supports_90_percent_positive_effect_claim"] is False
    assert "does not execute benchmarks" in payload["claim_boundary"]
    assert output.is_file()
    task_ids = {row["task_id"] for row in payload["tasks"]}
    assert {
        "lm_training_nanogpt",
        "vision_transformer_classification",
        "llm_prompt_classification",
        "protein_binding_regression",
        "program_solver_patch",
        "tabular_churn_classification",
        "time_series_forecasting",
        "rl_control_policy",
        "data_cleaning_pipeline",
        "tool_use_agent_benchmark",
        "agent_failure_attribution",
    }.issubset(task_ids)
    for row in payload["tasks"]:
        assert row["status"] == "ok", row
        assert row["checks"]["all_gates_ok"] is True
        assert row["checks"]["profile_matches_expected"] is True
        assert row["checks"]["forbidden_terms_absent"] is True
        assert row["checks"]["profile_complete"] is True
        assert row["checks"]["mechanism_audit_ok"] is True
        assert row["mechanism_audit"]["status"] == "ok"


def test_cli_generalization_suite_forwards_to_evaluator() -> None:
    result = subprocess.run(
        [sys.executable, str(CLI), "generalization-suite", "--pass-threshold", "0.9"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert payload["pass_rate"] >= 0.9
