#!/usr/bin/env python3

from __future__ import annotations

import sys
import json
import subprocess
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "generate_agent_brief_candidates.py"
SELECT_SCRIPT = ROOT / "scripts" / "select_agent_brief_candidate.py"


def write_json(path: Path, payload: object) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_candidate_inputs(root: Path) -> None:
    (root / "reviewed_memo_v2.md").write_text(
        "\n".join(
            [
                "# Reviewed Memo",
                "",
                "## Route evidence",
                "- Use evidence-derived route families for the benchmark.",
                "",
                "## Failure-mode evidence",
                "- Avoid evaluator leakage.",
                "",
                "## Claim-boundary evidence",
                "- Evidence supports route priority only.",
                "",
            ]
        ),
        encoding="utf-8",
    )
    (root / "coverage_matrix.md").write_text(
        "\n".join(
            [
                "| question_id | must_answer_for_downstream | closure_status | repair_action |",
                "| --- | --- | --- | --- |",
                "| Q1 | yes | sufficient | none |",
                "",
            ]
        ),
        encoding="utf-8",
    )
    (root / "gap_audit.md").write_text("# Gap Audit\n", encoding="utf-8")


def write_bootstrap_evaluation(root: Path) -> None:
    write_json(
        root / "bootstrap_artifact_evaluation.json",
        {
            "overall": {"status": "ok"},
            "dimensions": {
                "coverage": {"score": 4},
                "execution_readiness": {"score": 4},
                "claim_discipline": {"score": 3},
                "consistency": {"score": 3},
            },
        },
    )


def test_agent_brief_candidates_include_future_only_failure_repairs() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        (root / "reviewed_memo_v2.md").write_text(
            "\n".join(
                [
                    "# Reviewed Memo",
                    "",
                    "## Route evidence",
                    "- Use the strongest implementation route.",
                    "",
                    "## Failure-mode evidence",
                    "- Avoid repeated invalid candidates.",
                    "",
                    "## Claim-boundary evidence",
                    "- Do not claim endpoint superiority without matched evidence.",
                    "",
                ]
            ),
            encoding="utf-8",
        )
        (root / "coverage_matrix.md").write_text(
            "\n".join(
                [
                    "| question_id | must_answer_for_downstream | closure_status | repair_action |",
                    "| --- | --- | --- | --- |",
                    "| Q1 | yes | sufficient | none |",
                    "",
                ]
            ),
            encoding="utf-8",
        )
        (root / "gap_audit.md").write_text("# Gap Audit\n", encoding="utf-8")
        write_json(
            root / "failure_diagnosis.json",
            {
                "contract_version": "egab.failure_diagnosis.v1",
                "repair_actions": [
                    {
                        "action_type": "compare_control_winner_route_for_future_policy",
                        "rationale": "Audit route choice for the next run only.",
                        "execution_boundary": "Apply only to future EGAB artifacts.",
                        "leakage_safe": True,
                        "uses_current_endpoint_outcomes": False,
                        "repair_spec": {
                            "target_stage": "future_policy_review",
                            "system_change": "Compare the control-winning route against the treatment route to identify missing transferable mechanisms for future policies only.",
                            "artifact_targets": ["repair_plan.json", "future_policy_review.md"],
                            "validation_gates": ["brief_quality_future_repair_boundary", "validate_policy_ir"],
                            "next_run_signals": ["route selection change", "route adoption"],
                            "generalization_guard": "Repair must be expressed in task-profile and transferable-mechanism terms, not benchmark-name keywords.",
                            "leakage_boundary": "May inspect completed outcomes for diagnosis only; may not use them to recompile artifacts for runs already counted in the current ablation.",
                            "pre_rerun_requirement": "Run the listed validation gates before launching the next treatment arm.",
                        },
                    },
                    {
                        "action_type": "leaky_current_result_copy",
                        "rationale": "Copy the winning current run.",
                        "leakage_safe": False,
                        "uses_current_endpoint_outcomes": True,
                    },
                ],
                "outcome_comparison": {
                    "control_arm": "NO_BRIEF",
                    "treatment_arm": "VERIFIED_POLICY_BRIEF",
                    "metric": "wikitext2_ppl",
                    "direction": "lower",
                    "normalized_improvement": -0.2451,
                    "control_best": {
                        "arm": "NO_BRIEF",
                        "candidate_name": "scale_calib_continue",
                        "candidate_score": 6.7599,
                        "changed_files": ["train.py", "calibrate.py"],
                    },
                    "treatment_best": {
                        "arm": "VERIFIED_POLICY_BRIEF",
                        "candidate_name": "scale_norms_context1024",
                        "candidate_score": 7.005,
                        "changed_files": ["scale_norms.py"],
                    },
                },
            },
        )

        subprocess.run([sys.executable, str(SCRIPT), str(root)], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

        manifest = json.loads((root / "agent_brief_candidates" / "candidate_manifest.json").read_text(encoding="utf-8"))
        packet = (root / "agent_brief_candidates" / "balanced_execution_packet.md").read_text(encoding="utf-8")
        assert manifest["future_only_repair_action_count"] == 1
        assert manifest["future_only_repair_spec_count"] == 1
        assert manifest["future_only_repair_spec_required_fields_present"] is True
        assert manifest["future_only_repair_spec_missing_fields"] == []
        assert manifest["future_only_repair_spec_validation_gates"] == [
            "brief_quality_future_repair_boundary",
            "validate_policy_ir",
        ]
        assert "## Future-only outcome repairs" in packet
        assert "compare_control_winner_route_for_future_policy" in packet
        assert "compare_control_winner_route_for_future_policy repair spec" in packet
        assert "target_stage=future_policy_review" in packet
        assert "validation_gates=brief_quality_future_repair_boundary, validate_policy_ir" in packet
        assert "task-profile and transferable-mechanism" in packet
        assert "Future-only route comparison" in packet
        assert "scale_calib_continue" in packet
        assert "scale_norms_context1024" in packet
        assert "do not recompile treatment artifacts for completed runs" in packet
        assert "leaky_current_result_copy" not in packet


def test_agent_brief_candidates_include_structured_task_execution_contract() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_candidate_inputs(root)
        write_json(
            root / "task_context.json",
            {
                "task_objective": "Improve protein binding affinity regression.",
                "benchmark": "scaffold split protein binding benchmark",
                "metric": "Spearman correlation, higher is better",
                "budget": "20 rounds under the same evaluator budget",
                "task_regime": "non-LM supervised regression",
                "allowed_edits": ["featurizer", "model head", "optimizer"],
                "forbidden_edits": ["labels", "evaluator", "split", "budget"],
                "success_rule": "Beat the frozen baseline under the same split.",
            },
        )
        write_json(
            root / "policy_ir.json",
            {
                "contract_version": "egab.policy_ir.v1",
                "task_profile": {"execution_mode": "supervised_modeling"},
                "task_context": {
                    "resource_limits": "single GPU smoke budget",
                },
                "pivot_rules": ["Pivot after one invalid or worse equal-budget run."],
                "claim_boundaries": ["Endpoint claims require matched downstream runs."],
                "avoid_list": ["Do not edit forbidden task surfaces."],
            },
        )

        subprocess.run([sys.executable, str(SCRIPT), str(root)], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

        manifest = json.loads((root / "agent_brief_candidates" / "candidate_manifest.json").read_text(encoding="utf-8"))
        packet = (root / "agent_brief_candidates" / "balanced_execution_packet.md").read_text(encoding="utf-8")
        assert manifest["task_contract"]["structured_task_contract_present"] is True
        assert manifest["task_contract"]["required_for_candidate_selection"] is True
        assert "## Task execution contract" in packet
        assert "Benchmark: scaffold split protein binding benchmark" in packet
        assert "Metric: Spearman correlation, higher is better" in packet
        assert "Budget: 20 rounds under the same evaluator budget" in packet
        assert "Task regime: non-LM supervised regression" in packet
        assert "Allowed edit surfaces: featurizer, model head, optimizer" in packet
        assert "Forbidden surfaces: labels, evaluator, split, budget" in packet
        assert "Success rule: Beat the frozen baseline under the same split." in packet
        assert "Resource limits: single GPU smoke budget" in packet
        assert "Pivot rules from policy_ir.json: Pivot after one invalid or worse equal-budget run." in packet
        assert "Claim boundaries from policy_ir.json: Endpoint claims require matched downstream runs." in packet


def test_select_agent_brief_candidate_rejects_missing_structured_task_contract() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_candidate_inputs(root)
        write_bootstrap_evaluation(root)

        subprocess.run([sys.executable, str(SCRIPT), str(root)], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        result = subprocess.run([sys.executable, str(SELECT_SCRIPT), str(root)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

        assert result.returncode == 1
        assert "Structured task execution contract is missing" in result.stderr


def test_select_agent_brief_candidate_accepts_structured_task_contract() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_candidate_inputs(root)
        write_bootstrap_evaluation(root)
        write_json(
            root / "task_context.json",
            {
                "benchmark": "Protein binding scaffold split",
                "metric": "Spearman correlation",
                "budget": "20 rounds",
                "allowed_edits": ["featurizer"],
                "forbidden_edits": ["labels", "evaluator"],
            },
        )

        subprocess.run([sys.executable, str(SCRIPT), str(root)], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        result = subprocess.run([sys.executable, str(SELECT_SCRIPT), str(root)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

        assert result.returncode == 0, result.stderr
        selected = json.loads((root / "selected_agent_brief_candidate.json").read_text(encoding="utf-8"))
        assert selected["selected_candidate_id"] == "balanced_execution_packet"
        assert selected["task_contract"]["structured_task_contract_present"] is True
        assert selected["future_only_repair_spec_audit"]["action_count"] == 0
        assert (root / "selected_agent_brief.md").is_file()


def test_select_agent_brief_candidate_records_future_repair_spec_audit() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_candidate_inputs(root)
        write_bootstrap_evaluation(root)
        write_json(
            root / "task_context.json",
            {
                "benchmark": "Protein binding scaffold split",
                "metric": "Spearman correlation",
                "budget": "20 rounds",
                "allowed_edits": ["featurizer"],
                "forbidden_edits": ["labels", "evaluator"],
            },
        )
        write_json(
            root / "failure_diagnosis.json",
            {
                "repair_actions": [
                    {
                        "action_type": "compare_control_winner_route_for_future_policy",
                        "rationale": "Audit route choice for the next run only.",
                        "execution_boundary": "Apply only to future EGAB artifacts.",
                        "leakage_safe": True,
                        "uses_current_endpoint_outcomes": False,
                        "repair_spec": {
                            "target_stage": "future_policy_review",
                            "system_change": "Compare routes for future policies only.",
                            "artifact_targets": ["repair_plan.json"],
                            "validation_gates": ["validate_policy_ir"],
                            "next_run_signals": ["route adoption"],
                            "generalization_guard": "Use transferable mechanism terms.",
                            "leakage_boundary": "Do not recompile artifacts for completed runs.",
                            "pre_rerun_requirement": "Run validation gates before launching.",
                        },
                    }
                ],
            },
        )

        subprocess.run([sys.executable, str(SCRIPT), str(root)], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        result = subprocess.run([sys.executable, str(SELECT_SCRIPT), str(root)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

        assert result.returncode == 0, result.stderr
        selected = json.loads((root / "selected_agent_brief_candidate.json").read_text(encoding="utf-8"))
        audit = selected["future_only_repair_spec_audit"]
        assert audit["action_count"] == 1
        assert audit["spec_count"] == 1
        assert audit["required_fields_present"] is True
        assert audit["missing_fields"] == []
        assert audit["validation_gates"] == ["validate_policy_ir"]


def test_select_agent_brief_candidate_rejects_future_repairs_without_specs() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_candidate_inputs(root)
        write_bootstrap_evaluation(root)
        write_json(
            root / "task_context.json",
            {
                "benchmark": "Protein binding scaffold split",
                "metric": "Spearman correlation",
                "budget": "20 rounds",
                "allowed_edits": ["featurizer"],
                "forbidden_edits": ["labels", "evaluator"],
            },
        )

        subprocess.run([sys.executable, str(SCRIPT), str(root)], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        manifest_path = root / "agent_brief_candidates" / "candidate_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["future_only_repair_action_count"] = 1
        manifest["future_only_repair_spec_count"] = 0
        manifest["future_only_repair_spec_validation_gates"] = []
        write_json(manifest_path, manifest)

        result = subprocess.run([sys.executable, str(SELECT_SCRIPT), str(root)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

        assert result.returncode == 1
        assert "missing repair_spec coverage" in result.stderr


def test_select_agent_brief_candidate_rejects_incomplete_future_repair_specs() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_candidate_inputs(root)
        write_bootstrap_evaluation(root)
        write_json(
            root / "task_context.json",
            {
                "benchmark": "Protein binding scaffold split",
                "metric": "Spearman correlation",
                "budget": "20 rounds",
                "allowed_edits": ["featurizer"],
                "forbidden_edits": ["labels", "evaluator"],
            },
        )
        write_json(
            root / "failure_diagnosis.json",
            {
                "repair_actions": [
                    {
                        "action_type": "compare_control_winner_route_for_future_policy",
                        "rationale": "Audit route choice for the next run only.",
                        "execution_boundary": "Apply only to future EGAB artifacts.",
                        "leakage_safe": True,
                        "uses_current_endpoint_outcomes": False,
                        "repair_spec": {
                            "target_stage": "future_policy_review",
                            "system_change": "Compare routes for future policies only.",
                            "validation_gates": ["validate_policy_ir"],
                            "next_run_signals": ["route adoption"],
                            "generalization_guard": "Use transferable mechanism terms.",
                            "leakage_boundary": "Do not recompile artifacts for completed runs.",
                        },
                    }
                ],
            },
        )

        subprocess.run([sys.executable, str(SCRIPT), str(root)], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        result = subprocess.run([sys.executable, str(SELECT_SCRIPT), str(root)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

        assert result.returncode == 1
        assert "Future-only repair specs are incomplete" in result.stderr
        assert "artifact_targets" in result.stderr
