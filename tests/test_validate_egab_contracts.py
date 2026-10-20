#!/usr/bin/env python3

from __future__ import annotations

import sys
import csv
import json
import subprocess
import tempfile
from pathlib import Path


SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "validate_egab_contracts.py"
SCHEMA_DIR = SKILL_ROOT / "schemas"


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def evidence_pool_control() -> dict:
    return {
        "source": "same_retained_evidence_registry",
        "free_text_arm": "FREE_TEXT_BRIEF",
        "verified_policy_arm": "VERIFIED_POLICY_BRIEF",
        "require_matching_evidence_fingerprint": True,
        "purpose": "Control for evidence volume/content so the primary contrast isolates verified policy structure.",
    }


def primary_comparison() -> dict:
    return {
        "control_arm": "FREE_TEXT_BRIEF",
        "treatment_arm": "VERIFIED_POLICY_BRIEF",
        "rationale": "Isolate verified policy structure beyond equivalent prose evidence context.",
    }


def evidence_mechanism_card(evidence_id: str) -> dict:
    return {
        "contract_version": "egab.evidence_mechanism_card.v1",
        "evidence_id": evidence_id,
        "evidence_type": "support",
        "source": "arxiv",
        "title": "route evidence",
        "source_kind": "scholarly",
        "route_families": ["attention_kv"],
        "mechanisms": ["model_structure_or_head"],
        "mechanism_evidence": [
            {
                "mechanism": "model_structure_or_head",
                "support_level": "explicit_route_family_spec",
                "evidence": ["attention head geometry changes model structure"],
            }
        ],
        "applicability_conditions": ["Metric, budget, and edit surface match the task contract."],
        "metric_hypothesis": "Test whether model_structure_or_head changes the declared metric under the task contract.",
        "edit_surface_hint": "model code",
        "failure_conditions": ["Pivot if equal-budget feedback is invalid, neutral, or negative."],
        "claim_boundary": "Mechanism card is route-fit evidence, not endpoint evidence.",
    }


def route_evidence_mechanism_binding(evidence_id: str) -> dict:
    return {
        "contract_version": "egab.route_evidence_mechanism_binding.v1",
        "route_id": "attention_kv_0",
        "rank": 1,
        "family": "attention_kv",
        "label": "Attention / KV sharing",
        "supporting_evidence_ids": [evidence_id],
        "route_mechanisms": ["model_structure_or_head"],
        "linked_mechanisms": ["model_structure_or_head"],
        "evidence_links": [
            {
                "evidence_id": evidence_id,
                "status": "linked",
                "mechanisms": ["model_structure_or_head"],
                "matched_route_mechanisms": ["model_structure_or_head"],
                "metric_hypothesis": "Test whether model_structure_or_head changes the declared metric under the task contract.",
                "failure_conditions": ["Pivot if equal-budget feedback is invalid, neutral, or negative."],
            }
        ],
        "status": "ok",
        "claim_boundary": "Route-evidence mechanism bindings explain route-fit priors, not endpoint superiority.",
    }


def route_execution_contract(mode: str = "artifact_backed_experiment") -> dict:
    artifacts = {
        "model_backed_reasoning": ["model_config.json", "raw_model_outputs.jsonl", "parse_report.json"],
        "artifact_backed_experiment": ["implementation_trace.md", "validation_report.json", "result_summary.json"],
    }.get(mode, ["implementation_trace.md", "validation_report.json"])
    shortcuts = [
        "Do not claim the preferred route was executed unless the required artifacts exist.",
        "Do not change evaluator, data, metric parser, budget, or hidden-reference access rules.",
    ]
    if mode == "model_backed_reasoning":
        shortcuts.insert(0, "Do not replace required model-backed reasoning with deterministic keyword or regex rules without a downgrade record.")
    return {
        "contract_version": "egab.route_execution_contract.v1",
        "required_execution_mode": mode,
        "required_artifacts": artifacts,
        "downgrade_policy": {
            "allowed_without_review": False,
            "requires_new_route_label": True,
            "required_record_fields": [
                "original_required_execution_mode",
                "proxy_execution_mode",
                "downgrade_reason",
            ],
        },
        "forbidden_shortcuts": shortcuts,
    }


def write_csv(path: Path, rows: list[dict], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def write_valid_bundle(root: Path) -> None:
    write_json(
        root / "policy_ir.json",
        {
            "contract_version": "egab.policy_ir.v1",
            "task": "Improve benchmark under equal budget.",
            "evidence_cards": [{"evidence_id": "E1", "title": "route evidence"}],
            "evidence_mechanism_cards": [evidence_mechanism_card("E1")],
            "route_evidence_mechanism_bindings": [route_evidence_mechanism_binding("E1")],
            "route_clusters": [
                {
                    "family": "attention_kv",
                    "supporting_evidence_ids": ["E1"],
                    "mechanisms": ["model_structure_or_head"],
                    "mechanism_evidence": [
                        {
                            "mechanism": "model_structure_or_head",
                            "support_level": "explicit_route_family_spec",
                            "evidence": ["attention head geometry changes model structure"],
                        }
                    ],
                    "execution_contract": route_execution_contract(),
                    "score": 0.9,
                }
            ],
            "review_actions": {},
            "route_taxonomy": {
                "mode": "lm_static_pack",
                "lm_domain_pack_used": True,
                "route_families": {"attention_kv": "Attention / KV sharing"},
            },
            "pivot_rules": ["pivot after invalid route"],
            "avoid_list": ["do not change evaluator"],
            "claim_boundaries": ["Evidence supports route priority only, not endpoint superiority."],
            "abstention": {"no_strong_route_available": False, "reason": ""},
            "generated_artifacts": {"agent_brief": "agent_brief.md"},
        },
    )
    write_json(
        root / "route_trajectory_summary.json",
        {
            "contract_version": "egab.route_trajectory.v1",
            "runs": [
                {
                    "run_dir": "/tmp/run",
                    "arm": "EGAB",
                    "seed_base": "1",
                    "rounds": 10,
                    "frontier_route_count": 2,
                    "frontier_adoption_rate": 0.7,
                    "invalid_proposal_rate": 0.1,
                    "repeat_failure_rate": 0.0,
                    "route_entropy": 1.2,
                    "time_to_best_round": 6,
                }
            ],
        },
    )
    write_json(
        root / "valid_run_summary.json",
        {
            "contract_version": "egab.valid_run_curation.v1",
            "tables": {
                "main": {
                    "claim_tier": "primary_matched",
                    "included_rows": 2,
                    "excluded_rows": 1,
                    "matched_seeds": ["1"],
                    "arms": ["CONTROL", "EGAB"],
                    "preflight_report": "/tmp/preflight_report.json",
                    "preflight_verified": True,
                }
            },
        },
    )


def test_contract_schema_files_exist() -> None:
    assert (SCHEMA_DIR / "policy_ir.schema.json").is_file()
    assert (SCHEMA_DIR / "route_trajectory.schema.json").is_file()
    assert (SCHEMA_DIR / "process_metrics_by_arm.schema.json").is_file()
    assert (SCHEMA_DIR / "endpoint_metrics_by_arm.schema.json").is_file()
    assert (SCHEMA_DIR / "matched_arm_comparison.schema.json").is_file()
    assert (SCHEMA_DIR / "experiment_report.schema.json").is_file()
    assert (SCHEMA_DIR / "valid_run_curation.schema.json").is_file()
    assert (SCHEMA_DIR / "failure_diagnosis.schema.json").is_file()
    assert (SCHEMA_DIR / "experiment_protocol.schema.json").is_file()


def test_validate_egab_contracts_accepts_valid_bundle() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)

        completed = subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--policy-ir",
                str(root / "policy_ir.json"),
                "--route-summary",
                str(root / "route_trajectory_summary.json"),
                "--valid-run-summary",
                str(root / "valid_run_summary.json"),
            ],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert result["status"] == "ok"
        assert result["validated"]["policy_ir"] == "egab.policy_ir.v1"
        assert result["validated"]["route_trajectory"] == "egab.route_trajectory.v1"
        assert result["validated"]["valid_run_curation"] == "egab.valid_run_curation.v1"


def test_validate_egab_contracts_rejects_valid_run_summary_missing_preflight_fields() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        summary = json.loads((root / "valid_run_summary.json").read_text(encoding="utf-8"))
        del summary["tables"]["main"]["preflight_report"]
        del summary["tables"]["main"]["preflight_verified"]
        write_json(root / "valid_run_summary.json", summary)

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--valid-run-summary", str(root / "valid_run_summary.json")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("preflight" in error for error in result["errors"])


def test_validate_egab_contracts_rejects_missing_required_field() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        del policy["claim_boundaries"]
        write_json(root / "policy_ir.json", policy)

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--policy-ir", str(root / "policy_ir.json")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("claim_boundaries" in error for error in result["errors"])


def test_validate_egab_contracts_rejects_policy_ir_without_route_taxonomy() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        del policy["route_taxonomy"]
        write_json(root / "policy_ir.json", policy)

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--policy-ir", str(root / "policy_ir.json")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("route_taxonomy" in error for error in result["errors"])


def test_validate_egab_contracts_rejects_policy_ir_without_transferable_mechanism() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy["route_clusters"][0]["mechanisms"] = ["task_specific_mechanism"]
        policy["route_clusters"][0]["mechanism_evidence"] = [
            {
                "mechanism": "task_specific_mechanism",
                "support_level": "keyword_overlap",
                "evidence": ["route words overlap task words"],
            }
        ]
        write_json(root / "policy_ir.json", policy)

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--policy-ir", str(root / "policy_ir.json")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("transferable mechanism" in error for error in result["errors"])


def test_validate_egab_contracts_rejects_legacy_route_cluster_without_mechanisms() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        del policy["route_clusters"][0]["mechanisms"]
        del policy["route_clusters"][0]["mechanism_evidence"]
        write_json(root / "policy_ir.json", policy)

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--policy-ir", str(root / "policy_ir.json")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("missing mechanisms" in error for error in result["errors"])
        assert any("missing mechanism_evidence" in error for error in result["errors"])


def test_validate_egab_contracts_rejects_route_without_execution_contract() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        del policy["route_clusters"][0]["execution_contract"]
        write_json(root / "policy_ir.json", policy)

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--policy-ir", str(root / "policy_ir.json")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("missing execution_contract" in error for error in result["errors"])


def test_validate_egab_contracts_rejects_model_route_without_raw_artifact_guard() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy["route_clusters"][0]["mechanisms"] = ["prompt_reasoning_strategy"]
        policy["route_clusters"][0]["mechanism_evidence"] = [
            {
                "mechanism": "prompt_reasoning_strategy",
                "support_level": "explicit_route_family_spec",
                "evidence": ["prompted reasoning changes route behavior"],
            }
        ]
        policy["route_clusters"][0]["execution_contract"] = route_execution_contract("model_backed_reasoning")
        policy["route_clusters"][0]["execution_contract"]["required_artifacts"] = ["predictions.jsonl"]
        write_json(root / "policy_ir.json", policy)

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--policy-ir", str(root / "policy_ir.json")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("model_backed_reasoning must require raw model/config/parse artifacts" in error for error in result["errors"])


def test_validate_egab_contracts_rejects_incomplete_metric_priority_policy() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy["diagnostic_prior"] = {
            "contract_version": "egab.diagnostic_prior.v1",
            "metric_priority_policy": {
                "contract_version": "egab.metric_priority_policy.v1",
                "primary_metric": "accuracy",
                "metric_direction": "higher_is_better",
                "auxiliary_metric_policy": "",
                "conflict_resolution_rules": [],
                "required_feedback_fields": [],
            },
        }
        write_json(root / "policy_ir.json", policy)

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--policy-ir", str(root / "policy_ir.json")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("metric_priority_policy.auxiliary_metric_policy" in error for error in result["errors"])
        assert any("metric_priority_policy.conflict_resolution_rules" in error for error in result["errors"])


def test_validate_egab_contracts_rejects_incomplete_trajectory_control() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy["diagnostic_prior"] = {
            "contract_version": "egab.diagnostic_prior.v1",
            "trajectory_control": {
                "contract_version": "egab.trajectory_control.v1",
                "free_route_requires_label": False,
                "required_round_record_fields": [],
                "adherence_checks": [],
                "drift_conditions": [],
                "correction_actions": [],
            },
        }
        write_json(root / "policy_ir.json", policy)

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--policy-ir", str(root / "policy_ir.json")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("trajectory_control.free_route_requires_label" in error for error in result["errors"])
        assert any("trajectory_control.drift_conditions" in error for error in result["errors"])


def test_validate_egab_contracts_rejects_non_abstaining_empty_routes() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy["route_clusters"] = []
        policy["abstention"] = {"no_strong_route_available": False, "reason": ""}
        write_json(root / "policy_ir.json", policy)

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--policy-ir", str(root / "policy_ir.json")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("does not abstain" in error and "route_clusters is empty" in error for error in result["errors"])


def test_validate_egab_contracts_rejects_abstaining_nonempty_routes() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_bundle(root)
        policy = json.loads((root / "policy_ir.json").read_text(encoding="utf-8"))
        policy["abstention"] = {"no_strong_route_available": True, "reason": "no route"}
        write_json(root / "policy_ir.json", policy)

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--policy-ir", str(root / "policy_ir.json")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("abstains" in error and "route_clusters is non-empty" in error for error in result["errors"])


def test_validate_egab_contracts_accepts_csv_valid_run_summary() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_csv(
            root / "main_valid_runs.csv",
            [
                {
                    "claim_tier": "primary_matched",
                    "include_reason": "matched_complete_main",
                    "run_root": "/x/formal",
                    "run_dir": "/x/control_seed1",
                    "arm": "CONTROL",
                    "seed_base": "1",
                    "status": "complete",
                    "candidate_runs": "10",
                    "max_runs": "10",
                    "context_contract_ok": "true",
                }
            ],
            [
                "claim_tier",
                "include_reason",
                "run_root",
                "run_dir",
                "arm",
                "seed_base",
                "status",
                "candidate_runs",
                "max_runs",
                "context_contract_ok",
            ],
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--valid-run-csv", str(root / "main_valid_runs.csv")],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert result["status"] == "ok"
        assert result["validated"]["valid_run_csv"] == "egab.valid_run_curation.v1"


def test_validate_egab_contracts_accepts_failure_diagnosis() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_json(
            root / "failure_diagnosis.json",
            {
                "contract_version": "egab.failure_diagnosis.v1",
                "status": "diagnosed",
                "failure_count": 1,
                "failures": [
                    {
                        "type": "brief_ignored",
                        "severity": "high",
                        "evidence": "EGAB frontier_adoption_rate=0.0",
                    }
                ],
                "diagnostic_boundary": "Heuristic post-run diagnosis. Use for failure analysis, not as proof of endpoint causality.",
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--failure-diagnosis", str(root / "failure_diagnosis.json")],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert result["status"] == "ok"
        assert result["validated"]["failure_diagnosis"] == "egab.failure_diagnosis.v1"


def test_validate_egab_contracts_accepts_process_metrics_by_arm() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_json(
            root / "process_metrics_by_arm.json",
            {
                "contract_version": "egab.process_metrics_by_arm.v1",
                "source_route_summary": "/tmp/route_trajectory_summary.json",
                "arms": [
                    {
                        "arm": "VERIFIED_POLICY_BRIEF",
                        "n_runs": 2,
                        "seed_bases": ["11", "13"],
                        "metrics": {
                            "frontier_adoption_rate": {"n": 2, "mean": 0.9, "min": 0.8, "max": 1.0},
                            "invalid_proposal_rate": {"n": 2, "mean": 0.05, "min": 0.0, "max": 0.1},
                        },
                    }
                ],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--process-metrics-by-arm", str(root / "process_metrics_by_arm.json")],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert result["status"] == "ok"
        assert result["validated"]["process_metrics_by_arm"] == "egab.process_metrics_by_arm.v1"


def test_validate_egab_contracts_accepts_endpoint_metrics_by_arm() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_json(
            root / "endpoint_metrics_by_arm.json",
            {
                "contract_version": "egab.endpoint_metrics_by_arm.v1",
                "source_valid_run_csv": "/tmp/main_valid_runs.csv",
                "score_direction": "min",
                "horizons": [10, 20],
                "arms": [
                    {
                        "arm": "VERIFIED_POLICY_BRIEF",
                        "n_runs": 2,
                        "seed_bases": ["11", "13"],
                        "metrics": {
                            "best_at_10": {"n": 2, "mean": 0.7, "min": 0.6, "max": 0.8},
                            "auc_at_10": {"n": 2, "mean": 0.8, "min": 0.7, "max": 0.9},
                        },
                    }
                ],
                "runs": [
                    {
                        "arm": "VERIFIED_POLICY_BRIEF",
                        "seed_base": "11",
                        "run_dir": "/tmp/run",
                        "rounds_observed": 10,
                        "metrics": {"best_at_10": 0.6, "auc_at_10": 0.7},
                    }
                ],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--endpoint-metrics-by-arm", str(root / "endpoint_metrics_by_arm.json")],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert result["status"] == "ok"
        assert result["validated"]["endpoint_metrics_by_arm"] == "egab.endpoint_metrics_by_arm.v1"


def test_validate_egab_contracts_accepts_matched_arm_comparison() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_json(
            root / "matched_arm_comparison.json",
            {
                "contract_version": "egab.matched_arm_comparison.v1",
                "source": "/tmp/endpoint_metrics_by_arm.json",
                "source_contract_version": "egab.endpoint_metrics_by_arm.v1",
                "control_arm": "NO_BRIEF",
                "treatment_arm": "VERIFIED_POLICY_BRIEF",
                "bootstrap_samples": 100,
                "bootstrap_seed": 0,
                "comparisons": [
                    {
                        "metric": "best_at_10",
                        "control_arm": "NO_BRIEF",
                        "treatment_arm": "VERIFIED_POLICY_BRIEF",
                        "improvement_direction": "lower_is_better",
                        "matched_seed_count": 2,
                        "mean_delta_treatment_minus_control": -0.1,
                        "mean_improvement": 0.1,
                        "bootstrap_ci95_improvement": [0.05, 0.15],
                        "pairs": [],
                    }
                ],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--matched-arm-comparison", str(root / "matched_arm_comparison.json")],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert result["status"] == "ok"
        assert result["validated"]["matched_arm_comparison"] == "egab.matched_arm_comparison.v1"


def test_validate_egab_contracts_accepts_experiment_report() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_json(
            root / "experiment_report.json",
            {
                "contract_version": "egab.experiment_report.v1",
                "experiment_name": "demo",
                "objective": "Test EGAB report packaging.",
                "artifacts": {"protocol": "experiment_protocol.json"},
                "primary_comparison": {
                    "control_arm": "FREE_TEXT_BRIEF",
                    "treatment_arm": "VERIFIED_POLICY_BRIEF",
                    "rationale": "Isolate verified policy structure beyond equivalent prose evidence context.",
                },
                "evidence_pool_control": evidence_pool_control(),
                "claim_boundaries": ["Endpoint claims require matched equal-budget runs."],
                "claim_status": {"proxy_review_not_human_validation": True},
                "endpoint_comparisons": [],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--experiment-report", str(root / "experiment_report.json")],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert result["status"] == "ok"
        assert result["validated"]["experiment_report"] == "egab.experiment_report.v1"


def test_validate_egab_contracts_accepts_experiment_report_with_diagnostics() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_json(
            root / "experiment_report.json",
            {
                "contract_version": "egab.experiment_report.v1",
                "experiment_name": "structure_vs_prose",
                "objective": "test",
                "artifacts": {"protocol": "experiment_protocol.json"},
                "primary_comparison": primary_comparison(),
                "evidence_pool_control": evidence_pool_control(),
                "diagnostic_arms": [
                    {
                        "name": "SEARCH_ONLY",
                        "artifact_contract": "retained evidence summaries only",
                        "analysis_role": "diagnostic_only",
                        "must_not_mount": ["agent_brief.md", "policy_ir.json", "reviewed_memo_v2.md"],
                    }
                ],
                "diagnostic_comparisons": [
                    {
                        "control_arm": "SEARCH_ONLY",
                        "treatment_arm": "VERIFIED_POLICY_BRIEF",
                        "purpose": "Separate retrieval-only evidence from reviewed policy compilation.",
                        "claim_scope": "mechanism diagnostic, not primary endpoint superiority",
                    }
                ],
                "claim_boundaries": ["Proxy review is not independent human validation."],
                "claim_status": {
                    "proxy_review_not_human_validation": True,
                    "diagnostic_endpoint_claim_allowed": False,
                },
                "endpoint_comparisons": [],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--experiment-report", str(root / "experiment_report.json")],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert result["status"] == "ok"


def test_validate_egab_contracts_rejects_experiment_report_diagnostic_endpoint_claim() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_json(
            root / "experiment_report.json",
            {
                "contract_version": "egab.experiment_report.v1",
                "experiment_name": "structure_vs_prose",
                "objective": "test",
                "artifacts": {"protocol": "experiment_protocol.json"},
                "primary_comparison": primary_comparison(),
                "evidence_pool_control": evidence_pool_control(),
                "diagnostic_arms": [
                    {
                        "name": "SEARCH_ONLY",
                        "artifact_contract": "retained evidence summaries only",
                        "analysis_role": "diagnostic_only",
                        "must_not_mount": ["agent_brief.md", "policy_ir.json", "reviewed_memo_v2.md"],
                    }
                ],
                "diagnostic_comparisons": [
                    {
                        "control_arm": "SEARCH_ONLY",
                        "treatment_arm": "VERIFIED_POLICY_BRIEF",
                        "purpose": "Separate retrieval-only evidence from reviewed policy compilation.",
                        "claim_scope": "endpoint superiority",
                    }
                ],
                "claim_boundaries": ["Proxy review is not independent human validation."],
                "claim_status": {
                    "proxy_review_not_human_validation": True,
                    "diagnostic_endpoint_claim_allowed": True,
                },
                "endpoint_comparisons": [],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--experiment-report", str(root / "experiment_report.json")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("diagnostic_endpoint_claim_allowed" in error for error in result["errors"])


def test_validate_egab_contracts_rejects_experiment_report_without_claim_boundary() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_json(
            root / "experiment_report.json",
            {
                "contract_version": "egab.experiment_report.v1",
                "experiment_name": "demo",
                "objective": "Test EGAB report packaging.",
                "artifacts": {"protocol": "experiment_protocol.json"},
                "claim_status": {"proxy_review_not_human_validation": True},
                "endpoint_comparisons": [],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--experiment-report", str(root / "experiment_report.json")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("claim_boundaries" in error for error in result["errors"])


def test_validate_egab_contracts_rejects_experiment_report_without_primary_comparison() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_json(
            root / "experiment_report.json",
            {
                "contract_version": "egab.experiment_report.v1",
                "experiment_name": "demo",
                "objective": "Test EGAB report packaging.",
                "artifacts": {"protocol": "experiment_protocol.json"},
                "claim_boundaries": ["Endpoint claims require matched equal-budget runs."],
                "claim_status": {"proxy_review_not_human_validation": True},
                "endpoint_comparisons": [],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--experiment-report", str(root / "experiment_report.json")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("primary_comparison" in error for error in result["errors"])


def test_validate_egab_contracts_rejects_experiment_report_proxy_review_marked_human() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_json(
            root / "experiment_report.json",
            {
                "contract_version": "egab.experiment_report.v1",
                "experiment_name": "demo",
                "objective": "Test EGAB report packaging.",
                "artifacts": {"protocol": "experiment_protocol.json"},
                "claim_boundaries": ["Proxy review is not independent human validation."],
                "claim_status": {"proxy_review_not_human_validation": False},
                "endpoint_comparisons": [],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--experiment-report", str(root / "experiment_report.json")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("proxy_review_not_human_validation" in error for error in result["errors"])


def test_validate_egab_contracts_rejects_experiment_report_malformed_comparison_row() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_json(
            root / "experiment_report.json",
            {
                "contract_version": "egab.experiment_report.v1",
                "experiment_name": "demo",
                "objective": "Test EGAB report packaging.",
                "artifacts": {"protocol": "experiment_protocol.json"},
                "claim_boundaries": ["Endpoint claims require matched equal-budget runs."],
                "claim_status": {"proxy_review_not_human_validation": True},
                "endpoint_comparisons": [
                    {
                        "metric": "best_at_50",
                        "improvement_direction": "lower_is_better",
                        "matched_seed_count": 3,
                        "mean_delta_treatment_minus_control": -0.1,
                        "bootstrap_ci95_improvement": [0.01, 0.2],
                    }
                ],
            },
        )

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--experiment-report", str(root / "experiment_report.json")],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("mean_improvement" in error for error in result["errors"])


def write_valid_experiment_protocol(path: Path) -> None:
    write_json(
        path,
        {
            "contract_version": "egab.experiment_protocol.v1",
            "experiment_name": "structure_vs_prose",
            "objective": "Isolate whether verified policy control helps beyond free-text evidence context.",
            "arms": [
                {"name": "NO_BRIEF", "artifact_contract": "no EGAB artifact mounted"},
                {"name": "FREE_TEXT_BRIEF", "artifact_contract": "unverified prose brief only"},
                {"name": "VERIFIED_POLICY_BRIEF", "artifact_contract": "agent_brief.md backed by verified policy_ir.json"},
            ],
            "primary_comparison": {
                "control_arm": "FREE_TEXT_BRIEF",
                "treatment_arm": "VERIFIED_POLICY_BRIEF",
                "rationale": "Isolate verified policy structure beyond equivalent prose evidence context.",
            },
            "evidence_pool_control": evidence_pool_control(),
            "secondary_comparisons": [
                {
                    "control_arm": "NO_BRIEF",
                    "treatment_arm": "FREE_TEXT_BRIEF",
                    "purpose": "Estimate the effect of adding unverified evidence context.",
                }
            ],
            "matched_factors": {
                "agent": "same downstream agent",
                "model_backend": "same model and API backend",
                "task": "same benchmark task",
                "seed_set": [1, 2, 3],
                "budget": "same round/token/time budget",
                "evaluator": "same evaluator",
                "allowed_edit_surface": "same editable files"
            },
            "primary_process_metrics": [
                "verifier_pass_rate",
                "frontier_adoption_rate",
                "invalid_proposal_rate",
                "repeat_failure_rate",
                "pivot_latency",
                "route_entropy",
                "time_to_best"
            ],
            "endpoint_metrics": ["best_score", "auc_over_rounds", "best_at_10", "best_at_20"],
            "inclusion_criteria": ["complete runs", "matched seeds", "equal budget"],
            "exclusion_criteria": ["partial runs", "unmatched seeds", "contaminated context"],
            "claim_boundaries": [
                "Primary claim is structure-vs-prose process control, not universal endpoint superiority."
            ]
        },
    )


def test_validate_egab_contracts_accepts_experiment_protocol() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        write_valid_experiment_protocol(root / "experiment_protocol.json")

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--experiment-protocol", str(root / "experiment_protocol.json")],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert result["status"] == "ok"
        assert result["validated"]["experiment_protocol"] == "egab.experiment_protocol.v1"


def test_validate_egab_contracts_accepts_experiment_protocol_with_diagnostic_arms() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        path = root / "experiment_protocol.json"
        write_valid_experiment_protocol(path)
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["diagnostic_arms"] = [
            {
                "name": "IRRELEVANT_BRIEF",
                "artifact_contract": "plausible but task-irrelevant negative-control brief only",
                "analysis_role": "diagnostic_only",
                "must_not_mount": ["agent_brief.md", "policy_ir.json", "evidence_registry.json"],
            },
            {
                "name": "SEARCH_ONLY",
                "artifact_contract": "retained evidence summaries only; no memo review or policy compilation",
                "analysis_role": "diagnostic_only",
                "must_not_mount": ["agent_brief.md", "policy_ir.json", "reviewed_memo_v2.md"],
            },
        ]
        payload["diagnostic_comparisons"] = [
            {
                "control_arm": "SEARCH_ONLY",
                "treatment_arm": "VERIFIED_POLICY_BRIEF",
                "purpose": "Separate retrieval-only evidence from reviewed policy compilation.",
                "claim_scope": "mechanism diagnostic, not primary endpoint superiority",
            }
        ]
        write_json(path, payload)

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--experiment-protocol", str(path)],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert result["status"] == "ok"


def test_validate_egab_contracts_rejects_malformed_diagnostic_protocol_arm() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        path = root / "experiment_protocol.json"
        write_valid_experiment_protocol(path)
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["diagnostic_arms"] = [
            {
                "name": "SEARCH_ONLY",
                "artifact_contract": "search evidence plus leaked policy",
                "analysis_role": "diagnostic_only",
                "must_not_mount": ["reviewed_memo_v2.md"],
            }
        ]
        write_json(path, payload)

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--experiment-protocol", str(path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("SEARCH_ONLY" in error and "policy_ir.json" in error for error in result["errors"])


def test_validate_egab_contracts_rejects_experiment_protocol_without_three_arms() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        path = root / "experiment_protocol.json"
        write_valid_experiment_protocol(path)
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["arms"] = payload["arms"][:2]
        write_json(path, payload)

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--experiment-protocol", str(path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("NO_BRIEF, FREE_TEXT_BRIEF, VERIFIED_POLICY_BRIEF" in error for error in result["errors"])


def test_validate_egab_contracts_rejects_experiment_protocol_without_free_text_primary_control() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        path = root / "experiment_protocol.json"
        write_valid_experiment_protocol(path)
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload["primary_comparison"]["control_arm"] = "NO_BRIEF"
        write_json(path, payload)

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--experiment-protocol", str(path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("FREE_TEXT_BRIEF" in error and "primary_comparison" in error for error in result["errors"])


def test_validate_egab_contracts_rejects_protocol_without_evidence_pool_control() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        root = Path(tmpdir)
        path = root / "experiment_protocol.json"
        write_valid_experiment_protocol(path)
        payload = json.loads(path.read_text(encoding="utf-8"))
        payload.pop("evidence_pool_control")
        write_json(path, payload)

        completed = subprocess.run(
            [sys.executable, str(SCRIPT), "--experiment-protocol", str(path)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )

        result = json.loads(completed.stdout)
        assert completed.returncode == 1
        assert result["status"] == "failed"
        assert any("evidence_pool_control" in error for error in result["errors"])
