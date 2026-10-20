#!/usr/bin/env python3

from __future__ import annotations

import sys
import csv
import json
import subprocess
import tempfile
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "diagnose_egab_failures.py"


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_route_summary(path: Path, runs: list[dict]) -> None:
    write_json(path, {"contract_version": "egab.route_trajectory.v1", "runs": runs})


def write_valid_summary(path: Path, excluded_rows: int = 0) -> None:
    write_json(
        path,
        {
            "contract_version": "egab.valid_run_curation.v1",
            "tables": {
                "main": {
                    "claim_tier": "primary_matched",
                    "included_rows": 2,
                    "excluded_rows": excluded_rows,
                    "matched_seeds": ["1"],
                    "arms": ["CONTROL", "EGAB"],
                }
            },
        },
    )


def test_diagnose_flags_retrieval_mismatch_and_weak_route_compile() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_json(
            root / "policy_ir.json",
            {
                "contract_version": "egab.policy_ir.v1",
                "task": "Improve a transformer benchmark.",
                "evidence_cards": [
                    {"evidence_id": "E_BAD", "title": "Quantum protein robotics", "source": "arxiv"}
                ],
                "route_clusters": [],
                "review_actions": {},
                "pivot_rules": [],
                "avoid_list": [],
                "claim_boundaries": ["Evidence supports route priority only, not endpoint superiority."],
                "abstention": {"no_strong_route_available": True, "reason": "no strong route"},
            },
        )
        write_json(
            root / "rejected_sources.json",
            [{"title": "Quantum protein robotics", "reason": "off-task retrieval mismatch"}],
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--policy-ir", str(root / "policy_ir.json"), "--rejected-sources", str(root / "rejected_sources.json")],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = json.loads(completed.stdout)

        assert result["contract_version"] == "egab.failure_diagnosis.v1"
        failure_types = {item["type"] for item in result["failures"]}
        assert "retrieval_mismatch" in failure_types
        assert "weak_route_compilation" in failure_types
        assert result["status"] == "diagnosed"


def test_diagnose_flags_brief_ignored_and_invalid_proposal() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_json(
            root / "policy_ir.json",
            {
                "contract_version": "egab.policy_ir.v1",
                "task": "Improve benchmark.",
                "evidence_cards": [{"evidence_id": "E1"}],
                "route_clusters": [{"family": "attention_kv", "supporting_evidence_ids": ["E1"]}],
                "review_actions": {},
                "pivot_rules": ["pivot"],
                "avoid_list": ["avoid evaluator changes"],
                "claim_boundaries": ["Evidence supports route priority only, not endpoint superiority."],
                "abstention": {"no_strong_route_available": False},
            },
        )
        write_route_summary(
            root / "route_trajectory_summary.json",
            [
                {
                    "run_dir": "/tmp/treatment",
                    "arm": "EGAB",
                    "rounds": 10,
                    "frontier_route_count": 1,
                    "frontier_adoption_rate": 0.0,
                    "invalid_proposal_rate": 0.4,
                    "repeat_failure_rate": 0.3,
                    "route_entropy": 0.1,
                    "time_to_best_round": 10,
                }
            ],
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--policy-ir", str(root / "policy_ir.json"), "--route-summary", str(root / "route_trajectory_summary.json")],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = json.loads(completed.stdout)

        failure_types = {item["type"] for item in result["failures"]}
        assert "brief_ignored" in failure_types
        assert "invalid_proposal" in failure_types


def test_diagnose_flags_post_hoc_contamination_and_endpoint_variance() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_json(
            root / "local_feedback.json",
            {
                "scope": "current ablation control and treatment results",
                "summary": "Control won, so prioritize its route.",
            },
        )
        write_route_summary(
            root / "route_trajectory_summary.json",
            [
                {"run_dir": "/tmp/control", "arm": "CONTROL", "rounds": 10, "invalid_proposal_rate": 0.0, "route_entropy": 1.2, "time_to_best_round": 3},
                {"run_dir": "/tmp/egab", "arm": "EGAB", "rounds": 10, "invalid_proposal_rate": 0.0, "route_entropy": 1.2, "time_to_best_round": 9},
            ],
        )
        write_valid_summary(root / "valid_run_summary.json", excluded_rows=5)

        completed = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--route-summary",
                str(root / "route_trajectory_summary.json"),
                "--valid-run-summary",
                str(root / "valid_run_summary.json"),
                "--local-feedback",
                str(root / "local_feedback.json"),
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = json.loads(completed.stdout)

        failure_types = {item["type"] for item in result["failures"]}
        assert "post_hoc_contamination" in failure_types
        assert "endpoint_variance" in failure_types
        assert "valid_run_curation_risk" in failure_types


def test_diagnose_emits_repair_actions_for_post_run_failures() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_json(
            root / "policy_ir.json",
            {
                "contract_version": "egab.policy_ir.v1",
                "task": "Improve benchmark.",
                "evidence_cards": [{"evidence_id": "E_BAD", "title": "Quantum robotics"}],
                "route_clusters": [],
                "review_actions": {},
                "pivot_rules": [],
                "avoid_list": [],
                "claim_boundaries": ["Evidence supports route priority only, not endpoint superiority."],
                "abstention": {"no_strong_route_available": True},
            },
        )
        write_json(root / "rejected_sources.json", [{"title": "Quantum robotics", "reason": "off-task retrieval mismatch"}])
        write_route_summary(
            root / "route_trajectory_summary.json",
            [
                {
                    "run_dir": "/tmp/egab",
                    "arm": "EGAB",
                    "rounds": 5,
                    "frontier_adoption_rate": 0.0,
                    "invalid_proposal_rate": 0.4,
                    "repeat_failure_rate": 0.4,
                    "route_entropy": 0.2,
                    "time_to_best_round": 5,
                }
            ],
        )
        write_json(
            root / "local_feedback.json",
            {
                "scope": "current ablation control and treatment results",
                "summary": "Control won, so copy that route.",
            },
        )

        completed = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--policy-ir",
                str(root / "policy_ir.json"),
                "--rejected-sources",
                str(root / "rejected_sources.json"),
                "--route-summary",
                str(root / "route_trajectory_summary.json"),
                "--local-feedback",
                str(root / "local_feedback.json"),
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = json.loads(completed.stdout)

        assert result["repair_actions"]
        action_types = {action["action_type"] for action in result["repair_actions"]}
        assert "tighten_retrieval_queries" in action_types
        assert "strengthen_policy_route_clusters" in action_types
        assert "increase_brief_actionability" in action_types
        assert "add_constraint_and_pivot_rules" in action_types
        assert "quarantine_leaky_feedback" in action_types
        assert all(action["leakage_safe"] is True for action in result["repair_actions"])
        for action in result["repair_actions"]:
            spec = action["repair_spec"]
            assert spec["target_stage"]
            assert spec["system_change"]
            assert spec["artifact_targets"]
            assert spec["validation_gates"]
            assert spec["next_run_signals"]
            assert "task-profile" in spec["generalization_guard"]
            assert "completed outcomes" in spec["leakage_boundary"]
            assert "validation gates" in spec["pre_rerun_requirement"]


def test_diagnose_writes_output_file_with_repair_actions() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        output = root / "repair_plan.json"
        write_route_summary(
            root / "route_trajectory_summary.json",
            [
                {
                    "run_dir": "/tmp/egab",
                    "arm": "EGAB",
                    "rounds": 5,
                    "frontier_adoption_rate": 0.0,
                    "invalid_proposal_rate": 0.0,
                    "repeat_failure_rate": 0.0,
                    "route_entropy": 0.2,
                    "time_to_best_round": 5,
                }
            ],
        )

        completed = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--route-summary",
                str(root / "route_trajectory_summary.json"),
                "--output",
                str(output),
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        stdout_payload = json.loads(completed.stdout)
        file_payload = json.loads(output.read_text(encoding="utf-8"))

        assert output.is_file()
        assert stdout_payload["output"] == str(output)
        assert file_payload["repair_actions"] == stdout_payload["repair_actions"]
        assert file_payload["repair_actions"][0]["action_type"] == "increase_brief_actionability"


def test_diagnose_consumes_pipeline_gate_brief_quality_failures() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        report = root / "pipeline_gate_report.json"
        write_json(
            report,
            {
                "contract_version": "egab.pipeline_gate.v1",
                "status": "failed",
                "steps": [
                    {
                        "name": "brief_quality",
                        "status": "failed",
                        "payload": {
                            "missing_checks": ["actionable_route_step"],
                            "mandatory_missing_checks": ["actionable_route_step"],
                        },
                    }
                ],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--pipeline-gate-report", str(report)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = json.loads(completed.stdout)

        failure_types = {item["type"] for item in result["failures"]}
        assert "brief_not_actionable" in failure_types
        action_types = {action["action_type"] for action in result["repair_actions"]}
        assert "increase_brief_actionability" in action_types
        assert any("actionable_route_step" in item["evidence"] for item in result["failures"])


def test_diagnose_consumes_pipeline_gate_first_route_item_failures() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        report = root / "pipeline_gate_report.json"
        write_json(
            report,
            {
                "contract_version": "egab.pipeline_gate.v1",
                "status": "failed",
                "steps": [
                    {
                        "name": "brief_quality",
                        "status": "failed",
                        "payload": {
                            "missing_checks": ["first_route_item_present"],
                            "mandatory_missing_checks": ["first_route_item_present"],
                        },
                    }
                ],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--pipeline-gate-report", str(report)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = json.loads(completed.stdout)

        failure_types = {item["type"] for item in result["failures"]}
        assert "brief_not_actionable" in failure_types
        assert any("first_route_item_present" in item["evidence"] for item in result["failures"])


def test_diagnose_flags_treatment_outcome_underperforming_control() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        no_brief = root / "no_brief_outcome.json"
        verified = root / "verified_outcome.json"
        write_json(
            no_brief,
            {
                "arm": "NO_BRIEF",
                "valid": True,
                "metric": "wikitext2_ppl",
                "metric_direction": "min",
                "baseline_score": 7.17,
                "best_score": 6.7599,
                "best_candidate": "scale_calib_continue",
                "candidate_scores": [
                    {"name": "scale_calib_continue", "wikitext2_ppl": 6.7599, "source": "stdout"}
                ],
            },
        )
        write_json(
            verified,
            {
                "arm": "VERIFIED_POLICY_BRIEF",
                "valid": True,
                "metric": "wikitext2_ppl",
                "metric_direction": "min",
                "baseline_score": 7.17,
                "best_score": 7.005,
                "candidates": [
                    {"name": "scale_norms_context1024", "score": 7.005, "command": "python calibrate_scales_v2.py"}
                ],
            },
        )

        completed = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--outcome-result",
                str(no_brief),
                "--outcome-result",
                str(verified),
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = json.loads(completed.stdout)

        failure_types = {item["type"] for item in result["failures"]}
        assert "treatment_underperformed_control" in failure_types
        assert "negative_endpoint_effect" in failure_types
        assert result["outcome_comparison"]["control_best"]["candidate_name"] == "scale_calib_continue"
        assert result["outcome_comparison"]["treatment_best"]["candidate_name"] == "scale_norms_context1024"
        assert "control_candidate=scale_calib_continue" in " ".join(item["evidence"] for item in result["failures"])
        action_types = {action["action_type"] for action in result["repair_actions"]}
        assert "compare_control_winner_route_for_future_policy" in action_types
        assert "open_future_only_outcome_failure_review" in action_types
        assert all("completed runs" in action["execution_boundary"] for action in result["repair_actions"])
        future_policy = next(action for action in result["repair_actions"] if action["action_type"] == "compare_control_winner_route_for_future_policy")
        assert future_policy["repair_spec"]["target_stage"] == "future_policy_review"
        assert "future policies only" in future_policy["repair_spec"]["system_change"]
        assert "validate_policy_ir" in future_policy["repair_spec"]["validation_gates"]
        assert "completed outcomes" in future_policy["repair_spec"]["leakage_boundary"]


def test_diagnose_consumes_pipeline_gate_route_evidence_link_failures() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        report = root / "pipeline_gate_report.json"
        write_json(
            report,
            {
                "contract_version": "egab.pipeline_gate.v1",
                "status": "failed",
                "steps": [
                    {
                        "name": "brief_quality",
                        "status": "failed",
                        "payload": {
                            "missing_checks": ["route_evidence_link"],
                            "mandatory_missing_checks": ["route_evidence_link"],
                        },
                    }
                ],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--pipeline-gate-report", str(report)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = json.loads(completed.stdout)

        failure_types = {item["type"] for item in result["failures"]}
        assert "brief_not_actionable" in failure_types
        assert any("route_evidence_link" in item["evidence"] for item in result["failures"])


def test_diagnose_consumes_pipeline_gate_route_edit_surface_failures() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        report = root / "pipeline_gate_report.json"
        write_json(
            report,
            {
                "contract_version": "egab.pipeline_gate.v1",
                "status": "failed",
                "steps": [
                    {
                        "name": "brief_quality",
                        "status": "failed",
                        "payload": {
                            "missing_checks": ["route_edit_surface_link"],
                            "mandatory_missing_checks": ["route_edit_surface_link"],
                        },
                    }
                ],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--pipeline-gate-report", str(report)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = json.loads(completed.stdout)

        failure_types = {item["type"] for item in result["failures"]}
        assert "brief_not_actionable" in failure_types
        assert any("route_edit_surface_link" in item["evidence"] for item in result["failures"])


def test_diagnose_consumes_pipeline_gate_route_forbidden_surface_failures() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        report = root / "pipeline_gate_report.json"
        write_json(
            report,
            {
                "contract_version": "egab.pipeline_gate.v1",
                "status": "failed",
                "steps": [
                    {
                        "name": "brief_quality",
                        "status": "failed",
                        "payload": {
                            "missing_checks": ["route_forbidden_surface_guard"],
                            "mandatory_missing_checks": ["route_forbidden_surface_guard"],
                        },
                    }
                ],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--pipeline-gate-report", str(report)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = json.loads(completed.stdout)

        failure_types = {item["type"] for item in result["failures"]}
        assert "brief_not_actionable" in failure_types
        assert any("route_forbidden_surface_guard" in item["evidence"] for item in result["failures"])


def test_diagnose_consumes_pipeline_gate_route_budget_guard_failures() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        report = root / "pipeline_gate_report.json"
        write_json(
            report,
            {
                "contract_version": "egab.pipeline_gate.v1",
                "status": "failed",
                "steps": [
                    {
                        "name": "brief_quality",
                        "status": "failed",
                        "payload": {
                            "missing_checks": ["route_budget_guard"],
                            "mandatory_missing_checks": ["route_budget_guard"],
                        },
                    }
                ],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--pipeline-gate-report", str(report)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = json.loads(completed.stdout)

        failure_types = {item["type"] for item in result["failures"]}
        assert "brief_not_actionable" in failure_types
        assert any("route_budget_guard" in item["evidence"] for item in result["failures"])


def test_diagnose_consumes_pipeline_gate_route_pivot_rule_failures() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        report = root / "pipeline_gate_report.json"
        write_json(
            report,
            {
                "contract_version": "egab.pipeline_gate.v1",
                "status": "failed",
                "steps": [
                    {
                        "name": "brief_quality",
                        "status": "failed",
                        "payload": {
                            "missing_checks": ["route_pivot_rule"],
                            "mandatory_missing_checks": ["route_pivot_rule"],
                        },
                    }
                ],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--pipeline-gate-report", str(report)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = json.loads(completed.stdout)

        failure_types = {item["type"] for item in result["failures"]}
        assert "brief_not_actionable" in failure_types
        assert any("route_pivot_rule" in item["evidence"] for item in result["failures"])


def test_diagnose_consumes_pipeline_gate_route_metric_guard_failures() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        report = root / "pipeline_gate_report.json"
        write_json(
            report,
            {
                "contract_version": "egab.pipeline_gate.v1",
                "status": "failed",
                "steps": [
                    {
                        "name": "brief_quality",
                        "status": "failed",
                        "payload": {
                            "missing_checks": ["route_metric_guard"],
                            "mandatory_missing_checks": ["route_metric_guard"],
                        },
                    }
                ],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--pipeline-gate-report", str(report)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = json.loads(completed.stdout)

        failure_types = {item["type"] for item in result["failures"]}
        assert "brief_not_actionable" in failure_types
        assert any("route_metric_guard" in item["evidence"] for item in result["failures"])



def test_diagnose_consumes_pipeline_gate_route_scope_guard_failures() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        report = root / "pipeline_gate_report.json"
        write_json(
            report,
            {
                "contract_version": "egab.pipeline_gate.v1",
                "status": "failed",
                "steps": [
                    {
                        "name": "brief_quality",
                        "status": "failed",
                        "payload": {
                            "missing_checks": ["route_scope_guard"],
                            "mandatory_missing_checks": ["route_scope_guard"],
                        },
                    }
                ],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--pipeline-gate-report", str(report)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = json.loads(completed.stdout)

        failure_types = {item["type"] for item in result["failures"]}
        assert "brief_not_actionable" in failure_types
        assert any("route_scope_guard" in item["evidence"] for item in result["failures"])

def test_diagnose_consumes_pipeline_gate_route_risk_control_failures() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        report = root / "pipeline_gate_report.json"
        write_json(
            report,
            {
                "contract_version": "egab.pipeline_gate.v1",
                "status": "failed",
                "steps": [
                    {
                        "name": "brief_quality",
                        "status": "failed",
                        "payload": {
                            "missing_checks": ["route_risk_control"],
                            "mandatory_missing_checks": ["route_risk_control"],
                        },
                    }
                ],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--pipeline-gate-report", str(report)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = json.loads(completed.stdout)

        failure_types = {item["type"] for item in result["failures"]}
        assert "brief_not_actionable" in failure_types
        assert any("route_risk_control" in item["evidence"] for item in result["failures"])


def test_diagnose_consumes_pipeline_gate_route_claim_boundary_failures() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        report = root / "pipeline_gate_report.json"
        write_json(
            report,
            {
                "contract_version": "egab.pipeline_gate.v1",
                "status": "failed",
                "steps": [
                    {
                        "name": "brief_quality",
                        "status": "failed",
                        "payload": {
                            "missing_checks": ["route_claim_boundary"],
                            "mandatory_missing_checks": ["route_claim_boundary"],
                        },
                    }
                ],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--pipeline-gate-report", str(report)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = json.loads(completed.stdout)

        failure_types = {item["type"] for item in result["failures"]}
        assert "brief_not_actionable" in failure_types
        assert any("route_claim_boundary" in item["evidence"] for item in result["failures"])


def test_diagnose_consumes_pipeline_gate_route_context_fit_failures() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        report = root / "pipeline_gate_report.json"
        write_json(
            report,
            {
                "contract_version": "egab.pipeline_gate.v1",
                "status": "failed",
                "steps": [
                    {
                        "name": "brief_quality",
                        "status": "failed",
                        "payload": {
                            "missing_checks": ["route_context_fit"],
                            "mandatory_missing_checks": ["route_context_fit"],
                        },
                    }
                ],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--pipeline-gate-report", str(report)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        result = json.loads(completed.stdout)

        failure_types = {item["type"] for item in result["failures"]}
        assert "brief_not_actionable" in failure_types
        assert any("route_context_fit" in item["evidence"] for item in result["failures"])
