#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

from scripts.score_and_balance_evidence import mechanism_only_transfer_supported


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "build_route_outcome_memory.py"
BANK_FROM_RUNS_SCRIPT = ROOT / "scripts" / "build_route_outcome_memory_bank_from_runs.py"
POLICY_SCRIPT = ROOT / "scripts" / "score_and_balance_evidence.py"
CLI = ROOT / "egab.py"


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_policy_ir(task_root: Path) -> None:
    write_json(
        task_root / "policy_ir.json",
        {
            "contract_version": "egab.policy_ir.v1",
            "task": "Improve nanoGPT train.py under equal budget.",
            "task_profile": {
                "execution_mode": "lm_training",
                "domain_pack": "lm_static_pack",
                "metric_direction": "lower",
            },
            "route_clusters": [
                {
                    "rank": 1,
                    "family": "value_embedding_optimizer",
                    "label": "Value / embedding optimizer",
                    "mechanisms": ["optimizer_or_schedule", "feature_representation"],
                    "supporting_evidence_ids": ["E_VALUE"],
                },
                {
                    "rank": 2,
                    "family": "attention_kv",
                    "label": "Attention / KV sharing",
                    "mechanisms": ["model_structure_or_head"],
                    "supporting_evidence_ids": ["E_ATTENTION"],
                },
            ],
            "evidence_cards": [{"evidence_id": "E_VALUE"}, {"evidence_id": "E_ATTENTION"}],
            "claim_boundaries": ["Evidence supports route priority only, not endpoint superiority."],
            "abstention": {"no_strong_route_available": False},
        },
    )


def write_valid_run_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["arm", "seed_base", "run_dir"]
    lines = [",".join(fields)]
    for row in rows:
        lines.append(",".join(str(row.get(field, "")) for field in fields))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_verified_run_contract(run_dir: Path, *, valid_mount_audit: bool = True) -> None:
    selected = {
        "status": "ok",
        "selected_candidate_id": "balanced_execution_packet",
        "future_only_repair_spec_audit": {
            "action_count": 1,
            "spec_count": 1,
            "required_fields_present": True,
            "missing_fields": [],
            "validation_gates": ["validate_policy_ir"],
        },
    }
    payload = {
        "contract_version": "egab.deepscientist_outcome_run.v1",
        "arm": "VERIFIED_POLICY_BRIEF",
    }
    if valid_mount_audit:
        payload["mount_audit"] = {"selected_agent_brief_candidate": selected}
    write_json(run_dir / "deepscientist_input" / "egab_run_contract.json", payload)


def test_mechanism_only_transfer_requires_minimum_historical_support() -> None:
    supported, reasons = mechanism_only_transfer_supported(
        {"family_overlap": ["optimizer_schedule"], "mechanism_overlap": []},
        {},
    )
    assert supported is True
    assert reasons == []

    supported, reasons = mechanism_only_transfer_supported(
        {"family_overlap": [], "mechanism_overlap": ["prompt_reasoning_strategy"]},
        {
            "prompt_reasoning_strategy": {
                "route_outcome_count": 1,
                "matched_seed_count_total": 1,
            }
        },
    )
    assert supported is False
    assert "mechanism-only transfer lacks minimum historical support" in reasons[0]

    supported, reasons = mechanism_only_transfer_supported(
        {"family_overlap": [], "mechanism_overlap": ["prompt_reasoning_strategy"]},
        {
            "prompt_reasoning_strategy": {
                "route_outcome_count": 1,
                "matched_seed_count_total": 4,
            }
        },
    )
    assert supported is True
    assert reasons == []


def test_route_outcome_memory_builds_leakage_safe_local_feedback(tmp_path: Path) -> None:
    task_root = tmp_path / "completed_task"
    comparison_path = tmp_path / "matched_arm_comparison.json"
    output_path = tmp_path / "route_outcome_memory.json"
    feedback_path = tmp_path / "local_feedback.json"
    write_policy_ir(task_root)
    write_json(
        comparison_path,
        {
            "contract_version": "egab.matched_arm_comparison.v1",
            "control_arm": "NO_BRIEF",
            "treatment_arm": "VERIFIED_POLICY_BRIEF",
            "comparisons": [
                {
                    "metric": "best_at_50",
                    "matched_seed_count": 4,
                    "mean_improvement": 0.0125,
                    "bootstrap_ci95_improvement": [0.001, 0.025],
                    "improvement_direction": "lower_is_better",
                }
            ],
        },
    )

    result = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--task-root",
            str(task_root),
            "--comparison-json",
            str(comparison_path),
            "--metric",
            "best_at_50",
            "--output",
            str(output_path),
            "--write-local-feedback",
            str(feedback_path),
            "--provenance",
            "completed historical pilot before current ablation",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(output_path.read_text(encoding="utf-8"))
    assert payload["contract_version"] == "egab.route_outcome_memory.v1"
    assert payload["provenance"]["leakage_safe"] is True
    assert payload["claim_boundary"] == "Route outcomes are policy-level exposure summaries, not route-causal proof."
    outcomes = {row["family"]: row for row in payload["route_family_outcomes"]}
    assert outcomes["value_embedding_optimizer"]["aggregate_outcome"] == "positive"
    assert outcomes["attention_kv"]["aggregate_outcome"] == "positive"
    assert outcomes["value_embedding_optimizer"]["mechanisms"] == ["feature_representation", "optimizer_or_schedule"]
    feedback = json.loads(feedback_path.read_text(encoding="utf-8"))
    assert feedback["leakage_safe"] is True
    assert feedback["source"] == "route_outcome_memory"
    assert all(row["attribution"] == "policy_level_route_exposure_not_route_causal_proof" for row in feedback["route_family_feedback"])


def test_cli_outcome_memory_forwards_to_builder(tmp_path: Path) -> None:
    task_root = tmp_path / "completed_task"
    comparison_path = tmp_path / "matched_arm_comparison.json"
    output_path = tmp_path / "route_outcome_memory.json"
    write_policy_ir(task_root)
    write_json(
        comparison_path,
        {
            "contract_version": "egab.matched_arm_comparison.v1",
            "comparisons": [{"metric": "auc_at_20", "matched_seed_count": 2, "mean_improvement": -0.01}],
        },
    )

    result = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-memory",
            "--task-root",
            str(task_root),
            "--comparison-json",
            str(comparison_path),
            "--output",
            str(output_path),
            "--provenance",
            "completed historical pilot before current ablation",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["status"] == "ok"
    assert output_path.is_file()


def test_cli_memory_bank_builds_profile_index(tmp_path: Path) -> None:
    memory_path = tmp_path / "route_outcome_memory.json"
    output_path = tmp_path / "route_outcome_memory_bank.json"
    write_json(
        memory_path,
        {
            "contract_version": "egab.route_outcome_memory.v1",
            "profile_key": {
                "execution_mode": "lm_training",
                "domain_pack": "lm_static_pack",
                "metric_direction": "lower",
            },
            "provenance": {"label": "completed historical pilot before current ablation", "leakage_safe": True},
            "route_family_outcomes": [
                {"family": "value_embedding_optimizer", "mechanisms": ["optimizer_or_schedule"], "aggregate_outcome": "positive"},
                {"family": "attention_kv", "mechanisms": ["model_structure_or_head"], "aggregate_outcome": "negative"},
            ],
            "local_feedback": {
                "schema_version": 1,
                "source": "route_outcome_memory",
                "leakage_safe": True,
                "route_family_feedback": [
                    {"family": "value_embedding_optimizer", "outcome": "historical_positive", "instruction": "Prefer value embedding."}
                ],
            },
        },
    )

    result = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "memory-bank",
            "--memory",
            str(memory_path),
            "--output",
            str(output_path),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(output_path.read_text(encoding="utf-8"))
    assert payload["contract_version"] == "egab.route_outcome_memory_bank.v1"
    assert payload["memory_count"] == 1
    assert payload["profile_index"][0]["profile_key"]["execution_mode"] == "lm_training"
    assert payload["profile_index"][0]["route_families"] == ["attention_kv", "value_embedding_optimizer"]
    assert payload["profile_index"][0]["route_mechanisms"] == ["model_structure_or_head", "optimizer_or_schedule"]
    assert payload["mechanism_index"]["optimizer_or_schedule"]["positive_count"] == 1
    assert payload["mechanism_index"]["optimizer_or_schedule"]["reliability_score"] == 1.0
    assert payload["mechanism_index"]["model_structure_or_head"]["negative_count"] == 1
    assert payload["mechanism_index"]["model_structure_or_head"]["reliability_score"] == -1.0


def test_outcome_memory_bank_from_runs_discovers_eligible_completed_runs(tmp_path: Path) -> None:
    task_root = tmp_path / "completed" / "task"
    comparison_path = task_root / "endpoint_comparison" / "matched_arm_comparison.json"
    output = tmp_path / "route_outcome_memory_bank.json"
    write_json(
        task_root / "policy_ir.json",
        {
            "contract_version": "egab.policy_ir.v1",
            "task": "Improve prompt classification.",
            "task_profile": {
                "execution_mode": "prompt_or_inference",
                "domain_pack": "dynamic_task_derived",
                "metric_direction": "higher",
            },
            "route_clusters": [
                {
                    "rank": 1,
                    "family": "prompt_calibration",
                    "label": "Prompt calibration",
                    "mechanisms": ["prompt_reasoning_strategy"],
                    "supporting_evidence_ids": ["E_PROMPT"],
                }
            ],
            "evidence_cards": [{"evidence_id": "E_PROMPT"}],
            "review_actions": {},
            "pivot_rules": ["pivot if invalid"],
            "avoid_list": ["do not edit labels"],
            "claim_boundaries": ["Evidence supports route priority only, not endpoint superiority."],
            "abstention": {"no_strong_route_available": False, "reason": ""},
        },
    )
    write_json(
        comparison_path,
        {
            "contract_version": "egab.matched_arm_comparison.v1",
            "control_arm": "NO_BRIEF",
            "treatment_arm": "VERIFIED_POLICY_BRIEF",
            "comparisons": [
                {
                    "metric": "step_accuracy_percent",
                    "matched_seed_count": 3,
                    "mean_improvement": 0.08,
                    "bootstrap_ci95_improvement": [0.01, 0.14],
                    "improvement_direction": "higher_is_better",
                }
            ],
        },
    )

    result = subprocess.run(
        [
            sys.executable,
            str(BANK_FROM_RUNS_SCRIPT),
            "--root",
            str(tmp_path),
            "--output",
            str(output),
            "--provenance",
            "completed historical pilot before current ablation",
            "--min-matched-seeds",
            "2",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    result_payload = json.loads(result.stdout)
    assert result_payload["status"] == "ok"
    assert result_payload["memory_count"] == 1
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["contract_version"] == "egab.route_outcome_memory_bank.v1"
    assert payload["discovery"]["eligible_count"] == 1
    assert payload["discovery"]["skipped_count"] == 0
    assert payload["profile_index"][0]["profile_key"]["execution_mode"] == "prompt_or_inference"
    assert payload["mechanism_index"]["prompt_reasoning_strategy"]["positive_count"] == 1
    assert payload["memories"][0]["memory"]["local_feedback"]["leakage_safe"] is True
    assert Path(result_payload["memory_output_dir"]).is_dir()


def test_outcome_memory_bank_probability_claim_requires_verified_mount_audit(tmp_path: Path) -> None:
    task_root = tmp_path / "completed" / "task"
    comparison_path = task_root / "endpoint_comparison" / "matched_arm_comparison.json"
    valid_csv = task_root / "valid_runs.csv"
    output = tmp_path / "route_outcome_memory_bank.json"
    write_policy_ir(task_root)
    write_valid_run_csv(
        valid_csv,
        [
            {"arm": "NO_BRIEF", "seed_base": "1", "run_dir": "runs/no_seed1"},
            {"arm": "VERIFIED_POLICY_BRIEF", "seed_base": "1", "run_dir": "runs/verified_seed1"},
            {"arm": "NO_BRIEF", "seed_base": "2", "run_dir": "runs/no_seed2"},
            {"arm": "VERIFIED_POLICY_BRIEF", "seed_base": "2", "run_dir": "runs/verified_seed2"},
        ],
    )
    write_verified_run_contract(task_root / "runs" / "verified_seed1")
    write_verified_run_contract(task_root / "runs" / "verified_seed2")
    write_json(
        comparison_path,
        {
            "contract_version": "egab.matched_arm_comparison.v1",
            "source_valid_run_csv": "valid_runs.csv",
            "control_arm": "NO_BRIEF",
            "treatment_arm": "VERIFIED_POLICY_BRIEF",
            "comparisons": [
                {
                    "metric": "best_at_3",
                    "matched_seed_count": 2,
                    "mean_improvement": 0.05,
                    "bootstrap_ci95_improvement": [0.01, 0.08],
                    "improvement_direction": "lower_is_better",
                    "pairs": [
                        {"seed_base": "1", "control": 0.6, "treatment": 0.55},
                        {"seed_base": "2", "control": 0.7, "treatment": 0.65},
                    ],
                }
            ],
        },
    )

    result = subprocess.run(
        [
            sys.executable,
            str(BANK_FROM_RUNS_SCRIPT),
            "--root",
            str(tmp_path),
            "--output",
            str(output),
            "--provenance",
            "completed historical pilot before current ablation",
            "--min-matched-seeds",
            "2",
            "--for-probability-claim",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    result_payload = json.loads(result.stdout)
    assert result_payload["status"] == "ok"
    assert result_payload["memory_count"] == 1
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["discovery"]["for_probability_claim"] is True
    assert payload["discovery"]["eligible_count"] == 1


def test_outcome_memory_bank_probability_claim_rejects_missing_verified_mount_audit(tmp_path: Path) -> None:
    task_root = tmp_path / "completed" / "task"
    comparison_path = task_root / "endpoint_comparison" / "matched_arm_comparison.json"
    valid_csv = task_root / "valid_runs.csv"
    output = tmp_path / "route_outcome_memory_bank.json"
    write_policy_ir(task_root)
    write_valid_run_csv(
        valid_csv,
        [
            {"arm": "NO_BRIEF", "seed_base": "1", "run_dir": "runs/no_seed1"},
            {"arm": "VERIFIED_POLICY_BRIEF", "seed_base": "1", "run_dir": "runs/verified_seed1"},
            {"arm": "NO_BRIEF", "seed_base": "2", "run_dir": "runs/no_seed2"},
            {"arm": "VERIFIED_POLICY_BRIEF", "seed_base": "2", "run_dir": "runs/verified_seed2"},
        ],
    )
    write_verified_run_contract(task_root / "runs" / "verified_seed1", valid_mount_audit=False)
    write_verified_run_contract(task_root / "runs" / "verified_seed2")
    write_json(
        comparison_path,
        {
            "contract_version": "egab.matched_arm_comparison.v1",
            "source_valid_run_csv": "valid_runs.csv",
            "control_arm": "NO_BRIEF",
            "treatment_arm": "VERIFIED_POLICY_BRIEF",
            "comparisons": [
                {
                    "metric": "best_at_3",
                    "matched_seed_count": 2,
                    "mean_improvement": 0.05,
                    "bootstrap_ci95_improvement": [0.01, 0.08],
                    "improvement_direction": "lower_is_better",
                    "pairs": [
                        {"seed_base": "1", "control": 0.6, "treatment": 0.55},
                        {"seed_base": "2", "control": 0.7, "treatment": 0.65},
                    ],
                }
            ],
        },
    )

    result = subprocess.run(
        [
            sys.executable,
            str(BANK_FROM_RUNS_SCRIPT),
            "--root",
            str(tmp_path),
            "--output",
            str(output),
            "--provenance",
            "completed historical pilot before current ablation",
            "--min-matched-seeds",
            "2",
            "--for-probability-claim",
            "--allow-empty",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    result_payload = json.loads(result.stdout)
    assert result_payload["memory_count"] == 0
    payload = json.loads(output.read_text(encoding="utf-8"))
    reasons = " ".join(payload["discovery"]["skipped"][0]["reasons"])
    assert "VERIFIED run contract missing mount_audit" in reasons


def test_outcome_memory_bank_from_runs_excludes_fixture_paths_by_default(tmp_path: Path) -> None:
    task_root = tmp_path / "examples" / "completed" / "task"
    comparison_path = task_root / "endpoint_comparison" / "matched_arm_comparison.json"
    output = tmp_path / "route_outcome_memory_bank.json"
    include_output = tmp_path / "include_examples" / "route_outcome_memory_bank.json"
    write_policy_ir(task_root)
    write_json(
        comparison_path,
        {
            "contract_version": "egab.matched_arm_comparison.v1",
            "control_arm": "NO_BRIEF",
            "treatment_arm": "VERIFIED_POLICY_BRIEF",
            "comparisons": [
                {
                    "metric": "score",
                    "matched_seed_count": 3,
                    "mean_improvement": 0.08,
                    "bootstrap_ci95_improvement": [0.01, 0.14],
                    "improvement_direction": "higher_is_better",
                }
            ],
        },
    )

    result = subprocess.run(
        [
            sys.executable,
            str(BANK_FROM_RUNS_SCRIPT),
            "--root",
            str(tmp_path),
            "--output",
            str(output),
            "--provenance",
            "completed historical pilot before current ablation",
            "--allow-empty",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["memory_count"] == 0
    assert payload["discovery"]["eligible_count"] == 0
    assert payload["discovery"]["skipped_count"] == 1
    assert "examples/templates fixture path" in payload["discovery"]["skipped"][0]["reasons"][0]

    include_result = subprocess.run(
        [
            sys.executable,
            str(BANK_FROM_RUNS_SCRIPT),
            "--root",
            str(tmp_path),
            "--output",
            str(include_output),
            "--provenance",
            "completed historical pilot before current ablation",
            "--include-examples",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert include_result.returncode == 0, include_result.stderr
    include_payload = json.loads(include_output.read_text(encoding="utf-8"))
    assert include_payload["memory_count"] == 1
    assert include_payload["discovery"]["include_examples"] is True


def test_outcome_memory_bank_from_runs_probability_claim_mode_rejects_unsafe_discovery(tmp_path: Path) -> None:
    output = tmp_path / "route_outcome_memory_bank.json"

    include_examples = subprocess.run(
        [
            sys.executable,
            str(BANK_FROM_RUNS_SCRIPT),
            "--root",
            str(tmp_path),
            "--output",
            str(output),
            "--provenance",
            "completed historical pilot before current ablation",
            "--include-examples",
            "--for-probability-claim",
            "--allow-empty",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert include_examples.returncode == 1
    include_payload = json.loads(include_examples.stdout)
    assert include_payload["reason"] == "probability_claim_safety_check_failed"
    assert "--include-examples is not allowed for probability claims" in include_payload["errors"]

    unsafe_provenance = subprocess.run(
        [
            sys.executable,
            str(BANK_FROM_RUNS_SCRIPT),
            "--root",
            str(tmp_path),
            "--output",
            str(output),
            "--provenance",
            "current ablation endpoint analysis",
            "--for-probability-claim",
            "--allow-empty",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert unsafe_provenance.returncode == 1
    unsafe_payload = json.loads(unsafe_provenance.stdout)
    assert "provenance is not leakage-safe for probability claims" in unsafe_payload["errors"]


def test_outcome_memory_bank_from_runs_rejects_incomplete_completed_run_inputs(tmp_path: Path) -> None:
    task_root = tmp_path / "completed" / "task"
    comparison_path = task_root / "endpoint_comparison" / "matched_arm_comparison.json"
    output = tmp_path / "route_outcome_memory_bank.json"
    write_json(
        task_root / "policy_ir.json",
        {
            "contract_version": "egab.policy_ir.v1",
            "task": "Legacy task without profile.",
            "route_clusters": [{"rank": 1, "family": "legacy_route", "supporting_evidence_ids": ["E_LEGACY"]}],
            "evidence_cards": [{"evidence_id": "E_LEGACY"}],
            "abstention": {"no_strong_route_available": False},
        },
    )
    write_json(
        comparison_path,
        {
            "contract_version": "egab.matched_arm_comparison.v1",
            "comparisons": [
                {
                    "metric": "score",
                    "matched_seed_count": 3,
                    "mean_improvement": 0.1,
                    "bootstrap_ci95_improvement": [0.02, 0.2],
                }
            ],
        },
    )

    result = subprocess.run(
        [
            sys.executable,
            str(BANK_FROM_RUNS_SCRIPT),
            "--root",
            str(tmp_path),
            "--output",
            str(output),
            "--provenance",
            "completed historical pilot before current ablation",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["status"] == "failed"
    reasons = " ".join(payload["discovery"]["skipped"][0]["reasons"])
    assert "policy_ir.task_profile missing" in reasons
    assert "legacy_route lacks mechanism tags" in reasons


def test_policy_bundle_consumes_route_outcome_memory_when_local_feedback_absent(tmp_path: Path) -> None:
    task_root = tmp_path / "new_task"
    write_json(
        task_root / "evidence_registry.json",
        [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "nanoGPT benchmark contract",
                "abstract": "train.py validation bpb metric seed tokenizer evaluator budget attention optimizer embedding.",
            },
            {
                "evidence_id": "E_ATTENTION",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Attention head geometry for transformer language model training",
                "abstract": "Transformer language model training attention head geometry grouped query attention kv sharing validation loss bpb.",
            },
            {
                "evidence_id": "E_VALUE",
                "source": "github_project_page",
                "evidence_type": "project_documentation",
                "title": "Value embedding optimizer parameter groups",
                "abstract": "nanoGPT train.py value embedding optimizer parameter group AdamW Muon matrix optimizer validation bpb.",
            },
        ],
    )
    write_json(
        task_root / "route_outcome_memory.json",
        {
            "contract_version": "egab.route_outcome_memory.v1",
            "profile_key": {
                "execution_mode": "lm_training",
                "domain_pack": "lm_static_pack",
                "metric_direction": "lower",
            },
            "provenance": {
                "label": "completed historical pilot before current ablation",
                "leakage_safe": True,
                "uses_current_ablation_endpoint_outcomes": False,
            },
            "local_feedback": {
                "schema_version": 1,
                "source": "route_outcome_memory",
                "leakage_safe": True,
                "provenance": "completed historical pilot before current ablation",
                "summary": "Historical policy exposure favored value embedding and demoted generic attention.",
                "route_family_feedback": [
                    {
                        "family": "attention_kv",
                        "variant": "generic attention route",
                        "mechanisms": ["model_structure_or_head"],
                        "outcome": "historical_negative",
                        "instruction": "Do not repeat generic attention unchanged.",
                    },
                    {
                        "family": "value_embedding_optimizer",
                        "variant": "value embedding route",
                        "mechanisms": ["optimizer_or_schedule"],
                        "outcome": "historical_positive",
                        "instruction": "Prefer value embedding as an early fallback on matching tasks.",
                    },
                ],
            },
        },
    )

    result = subprocess.run(
        [
            sys.executable,
            str(POLICY_SCRIPT),
            str(task_root),
            "--task",
            "Improve nanoGPT train.py under equal budget.",
            "--write-agent-brief",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    brief = (task_root / "agent_brief.md").read_text(encoding="utf-8")
    policy_ir = json.loads((task_root / "policy_ir.json").read_text(encoding="utf-8"))
    primary_section = brief[brief.index("### Primary route") : brief.index("### Secondary routes")]
    assert "Value / embedding optimizer" in primary_section
    assert "Attention / KV sharing" not in primary_section
    assert "Historical policy exposure favored value embedding" in brief
    assert policy_ir["local_feedback"]["present"] is True
    assert policy_ir["local_feedback"]["leakage_safe"] is True
    diagnostics = policy_ir["negative_transfer_diagnostics"]
    assert diagnostics["status"] == "active"
    attention_diag = next(row for row in diagnostics["diagnostics"] if row["target_family"] == "attention_kv")
    assert attention_diag["classification"] == "suppressed_by_negative_history"
    assert attention_diag["scaled_delta"] < 0
    assert (task_root / "negative_transfer_diagnostics.json").is_file()


def test_policy_bundle_selects_matching_route_outcome_memory_bank_entry(tmp_path: Path) -> None:
    task_root = tmp_path / "new_task"
    write_json(
        task_root / "evidence_registry.json",
        [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "nanoGPT benchmark contract",
                "abstract": "train.py validation bpb metric seed tokenizer evaluator budget attention optimizer embedding.",
            },
            {
                "evidence_id": "E_ATTENTION",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Attention head geometry for transformer language model training",
                "abstract": "Transformer language model training attention head geometry grouped query attention kv sharing validation loss bpb.",
            },
            {
                "evidence_id": "E_VALUE",
                "source": "github_project_page",
                "evidence_type": "project_documentation",
                "title": "Value embedding optimizer parameter groups",
                "abstract": "nanoGPT train.py value embedding optimizer parameter group AdamW Muon matrix optimizer validation bpb.",
            },
        ],
    )
    lm_memory = {
        "contract_version": "egab.route_outcome_memory.v1",
        "profile_key": {
            "execution_mode": "lm_training",
            "domain_pack": "lm_static_pack",
            "metric_direction": "lower",
        },
        "provenance": {
            "label": "completed historical pilot before current ablation",
            "leakage_safe": True,
            "uses_current_ablation_endpoint_outcomes": False,
        },
        "route_family_outcomes": [
            {"family": "attention_kv", "mechanisms": ["model_structure_or_head"], "aggregate_outcome": "negative"},
            {"family": "value_embedding_optimizer", "mechanisms": ["optimizer_or_schedule"], "aggregate_outcome": "positive"},
        ],
        "local_feedback": {
            "schema_version": 1,
            "source": "route_outcome_memory",
            "leakage_safe": True,
            "provenance": "completed historical pilot before current ablation",
            "summary": "LM historical memory favored value embedding over generic attention.",
            "route_family_feedback": [
                {
                    "family": "attention_kv",
                    "variant": "generic attention route",
                    "mechanisms": ["model_structure_or_head"],
                    "outcome": "historical_negative",
                    "instruction": "Do not repeat generic attention unchanged.",
                },
                {
                    "family": "value_embedding_optimizer",
                    "variant": "value embedding route",
                    "mechanisms": ["optimizer_or_schedule"],
                    "outcome": "historical_positive",
                    "instruction": "Prefer value embedding as an early fallback on matching tasks.",
                },
            ],
        },
    }
    prompt_memory = {
        **lm_memory,
        "profile_key": {
            "execution_mode": "prompt_or_inference",
            "domain_pack": "dynamic_task_derived",
            "metric_direction": "higher",
        },
        "local_feedback": {
            **lm_memory["local_feedback"],
            "summary": "Prompt memory should not be selected for LM training.",
        },
    }
    write_json(
        task_root / "route_outcome_memory_bank.json",
        {
            "contract_version": "egab.route_outcome_memory_bank.v1",
            "memory_count": 2,
            "memories": [
                {"memory_id": "M_PROMPT", "source_path": "prompt.json", "memory": prompt_memory},
                {"memory_id": "M_LM", "source_path": "lm.json", "memory": lm_memory},
            ],
        },
    )

    result = subprocess.run(
        [
            sys.executable,
            str(POLICY_SCRIPT),
            str(task_root),
            "--task",
            "Improve nanoGPT train.py under equal budget.",
            "--write-agent-brief",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    brief = (task_root / "agent_brief.md").read_text(encoding="utf-8")
    policy_ir = json.loads((task_root / "policy_ir.json").read_text(encoding="utf-8"))
    primary_section = brief[brief.index("### Primary route") : brief.index("### Secondary routes")]
    assert "Value / embedding optimizer" in primary_section
    assert "Attention / KV sharing" not in primary_section
    assert "Selected route_outcome_memory_bank entry `M_LM`" in brief
    assert "Prompt memory should not be selected" not in brief
    assert policy_ir["local_feedback"]["present"] is True
    assert policy_ir["local_feedback"]["leakage_safe"] is True
    assert "M_LM" in policy_ir["local_feedback"]["summary"]


def test_policy_bundle_transfers_memory_by_canonical_mechanism_overlap(tmp_path: Path) -> None:
    task_root = tmp_path / "prompt_task"
    write_json(
        task_root / "task_context.json",
        {
            "task_objective": "Improve failure attribution from sanitized multi-agent traces.",
            "benchmark": "Who&When Agent Failure Attribution prompt-inference benchmark.",
            "metric": "step_accuracy_percent, higher is better.",
            "budget": "50 rounds under the same API/local inference budget.",
            "task_regime": "prompt inference and output parsing, not model training.",
            "allowed_edits": ["prompting strategy", "prediction parser", "split-specific inference script"],
            "forbidden_edits": ["hidden labels", "evaluator", "data files", "budget"],
            "success_rule": "Beat the frozen no-brief target under matched budget.",
        },
    )
    write_json(
        task_root / "evidence_registry.json",
        [
            {
                "evidence_id": "E_TASK",
                "source": "local_artifact",
                "evidence_type": "benchmark_documentation",
                "title": "Who&When benchmark contract",
                "abstract": "Predict responsible agent and decisive error step from sanitized failed traces. step_accuracy_percent higher is better.",
            },
            {
                "evidence_id": "E_A2P",
                "source": "github_project_page",
                "evidence_type": "official_documentation",
                "title": "Split-specific A2P causal verifier for Who&When",
                "abstract": "A2P uses abduction, action, and prediction prompts to improve failure attribution reasoning.",
                "route_implication": "Use a split-specific A2P causal verifier as the primary prompt reasoning route.",
            },
        ],
    )
    write_json(
        task_root / "route_outcome_memory_bank.json",
        {
            "contract_version": "egab.route_outcome_memory_bank.v1",
            "memory_count": 1,
            "mechanism_index": {
                "prompt_reasoning_strategy": {
                    "mechanism": "prompt_reasoning_strategy",
                    "route_outcome_count": 1,
                    "positive_count": 1,
                    "negative_count": 0,
                    "mixed_count": 0,
                    "insufficient_count": 0,
                    "matched_seed_count_total": 4,
                    "positive_rate": 1.0,
                    "negative_rate": 0.0,
                    "reliability_score": 1.0,
                    "mean_weighted_improvement": 0.08,
                    "source_memory_ids": ["M_PROMPT_CAL"],
                }
            },
            "memories": [
                {
                    "memory_id": "M_PROMPT_CAL",
                    "source_path": "prompt_calibration_memory.json",
                    "memory": {
                        "contract_version": "egab.route_outcome_memory.v1",
                        "profile_key": {
                            "execution_mode": "prompt_or_inference",
                            "domain_pack": "dynamic_task_derived",
                            "metric_direction": "higher",
                        },
                        "provenance": {
                            "label": "completed historical pilot before current ablation",
                            "leakage_safe": True,
                            "uses_current_ablation_endpoint_outcomes": False,
                        },
                        "route_family_outcomes": [
                            {
                                "family": "prompt_calibration_large_language",
                                "label": "Prompt calibration",
                                "mechanisms": ["prompt_reasoning_strategy"],
                                "aggregate_outcome": "positive",
                            }
                        ],
                        "local_feedback": {
                            "schema_version": 1,
                            "source": "route_outcome_memory",
                            "leakage_safe": True,
                            "provenance": "completed historical pilot before current ablation",
                            "summary": "Prompt-strategy memory was positive on a prior prompt-inference benchmark.",
                            "route_family_feedback": [
                                {
                                    "family": "prompt_calibration_large_language",
                                    "variant": "prompt calibration",
                                    "mechanisms": ["prompt_reasoning_strategy"],
                                    "outcome": "historical_positive",
                                    "instruction": "Prefer prompt reasoning strategies early on matching prompt-inference tasks.",
                                }
                            ],
                        },
                    },
                }
            ],
        },
    )

    result = subprocess.run(
        [
            sys.executable,
            str(POLICY_SCRIPT),
            str(task_root),
            "--task",
            "Improve Who&When Agent Failure Attribution under a fixed 50-round prompt-inference budget.",
            "--write-agent-brief",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    brief = (task_root / "agent_brief.md").read_text(encoding="utf-8")
    policy_ir = json.loads((task_root / "policy_ir.json").read_text(encoding="utf-8"))
    assert "Selected route_outcome_memory_bank entry `M_PROMPT_CAL`" in brief
    assert "mechanism_reliability=1.0" in brief
    assert "mechanism_overlap=prompt_reasoning_strategy" in policy_ir["local_feedback"]["summary"]
    assert policy_ir["route_clusters"][0]["adjustments"]["local_feedback"] > 30
    assert "prompt_reasoning_strategy" in policy_ir["route_clusters"][0]["mechanisms"]


def test_policy_bundle_reports_positive_feedback_downweighted_by_negative_mechanism_reliability(tmp_path: Path) -> None:
    task_root = tmp_path / "prompt_task"
    write_json(
        task_root / "task_context.json",
        {
            "task_objective": "Improve failure attribution from sanitized multi-agent traces.",
            "benchmark": "Who&When Agent Failure Attribution prompt-inference benchmark.",
            "metric": "step_accuracy_percent, higher is better.",
            "budget": "50 rounds under the same API/local inference budget.",
            "task_regime": "prompt inference and output parsing, not model training.",
            "allowed_edits": ["prompting strategy", "prediction parser", "split-specific inference script"],
            "forbidden_edits": ["hidden labels", "evaluator", "data files", "budget"],
            "success_rule": "Beat the frozen no-brief target under matched budget.",
        },
    )
    write_json(
        task_root / "evidence_registry.json",
        [
            {
                "evidence_id": "E_TASK",
                "source": "local_artifact",
                "evidence_type": "benchmark_documentation",
                "title": "Who&When benchmark contract",
                "abstract": "Predict responsible agent and decisive error step from sanitized failed traces. step_accuracy_percent higher is better.",
            },
            {
                "evidence_id": "E_A2P",
                "source": "github_project_page",
                "evidence_type": "official_documentation",
                "title": "Split-specific A2P causal verifier for Who&When",
                "abstract": "A2P uses abduction, action, and prediction prompts to improve failure attribution reasoning.",
                "route_implication": "Use a split-specific A2P causal verifier as the primary prompt reasoning route.",
            },
        ],
    )
    write_json(
        task_root / "route_outcome_memory_bank.json",
        {
            "contract_version": "egab.route_outcome_memory_bank.v1",
            "memory_count": 1,
            "mechanism_index": {
                "prompt_reasoning_strategy": {
                    "mechanism": "prompt_reasoning_strategy",
                    "route_outcome_count": 4,
                    "positive_count": 0,
                    "negative_count": 4,
                    "mixed_count": 0,
                    "insufficient_count": 0,
                    "matched_seed_count_total": 16,
                    "positive_rate": 0.0,
                    "negative_rate": 1.0,
                    "reliability_score": -1.0,
                    "mean_weighted_improvement": -0.08,
                    "source_memory_ids": ["M_PROMPT_CAL"],
                }
            },
            "memories": [
                {
                    "memory_id": "M_PROMPT_CAL",
                    "source_path": "prompt_calibration_memory.json",
                    "memory": {
                        "contract_version": "egab.route_outcome_memory.v1",
                        "profile_key": {
                            "execution_mode": "prompt_or_inference",
                            "domain_pack": "dynamic_task_derived",
                            "metric_direction": "higher",
                        },
                        "provenance": {
                            "label": "completed historical pilot before current ablation",
                            "leakage_safe": True,
                            "uses_current_ablation_endpoint_outcomes": False,
                        },
                        "route_family_outcomes": [
                            {
                                "family": "prompt_calibration_large_language",
                                "label": "Prompt calibration",
                                "mechanisms": ["prompt_reasoning_strategy"],
                                "aggregate_outcome": "positive",
                            }
                        ],
                        "local_feedback": {
                            "schema_version": 1,
                            "source": "route_outcome_memory",
                            "leakage_safe": True,
                            "provenance": "completed historical pilot before current ablation",
                            "summary": "Prompt-strategy memory row is positive but mechanism reliability is negative.",
                            "route_family_feedback": [
                                {
                                    "family": "prompt_calibration_large_language",
                                    "variant": "prompt calibration",
                                    "mechanisms": ["prompt_reasoning_strategy"],
                                    "outcome": "historical_positive",
                                    "instruction": "Prefer prompt reasoning strategies early on matching prompt-inference tasks.",
                                }
                            ],
                        },
                    },
                }
            ],
        },
    )

    result = subprocess.run(
        [
            sys.executable,
            str(POLICY_SCRIPT),
            str(task_root),
            "--task",
            "Improve Who&When Agent Failure Attribution under a fixed 50-round prompt-inference budget.",
            "--write-agent-brief",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    policy_ir = json.loads((task_root / "policy_ir.json").read_text(encoding="utf-8"))
    diagnostics = policy_ir["negative_transfer_diagnostics"]
    assert diagnostics["status"] == "active"
    downweighted = next(
        row
        for row in diagnostics["diagnostics"]
        if row["classification"] == "positive_feedback_downweighted_by_negative_mechanism_reliability"
    )
    assert downweighted["mechanism_reliability_score"] == -1.0
    assert downweighted["reliability_weight"] == 0.25
    assert downweighted["scaled_delta"] == 6.5
    assert policy_ir["route_clusters"][0]["adjustments"]["local_feedback"] == 6.5


def test_policy_bundle_ignores_route_outcome_memory_for_mismatched_profile(tmp_path: Path) -> None:
    task_root = tmp_path / "new_task"
    write_json(
        task_root / "evidence_registry.json",
        [
            {
                "evidence_id": "E_LOCAL",
                "source": "local_artifact",
                "evidence_type": "local_artifact",
                "title": "nanoGPT benchmark contract",
                "abstract": "train.py validation bpb metric seed tokenizer evaluator budget attention optimizer embedding.",
            },
            {
                "evidence_id": "E_ATTENTION",
                "source": "arxiv",
                "evidence_type": "scholarly",
                "title": "Attention head geometry for transformer language model training",
                "abstract": "Transformer language model training attention head geometry grouped query attention kv sharing validation loss bpb.",
            },
            {
                "evidence_id": "E_VALUE",
                "source": "github_project_page",
                "evidence_type": "project_documentation",
                "title": "Value embedding optimizer parameter groups",
                "abstract": "nanoGPT train.py value embedding optimizer parameter group AdamW Muon matrix optimizer validation bpb.",
            },
        ],
    )
    write_json(
        task_root / "route_outcome_memory.json",
        {
            "contract_version": "egab.route_outcome_memory.v1",
            "profile_key": {
                "execution_mode": "prompt_or_inference",
                "domain_pack": "dynamic_task_derived",
                "metric_direction": "higher",
            },
            "provenance": {
                "label": "completed historical pilot before current ablation",
                "leakage_safe": True,
                "uses_current_ablation_endpoint_outcomes": False,
            },
            "local_feedback": {
                "schema_version": 1,
                "source": "route_outcome_memory",
                "leakage_safe": True,
                "provenance": "completed historical pilot before current ablation",
                "summary": "Mismatched prompt-task memory should not change an LM-training route order.",
                "route_family_feedback": [
                    {
                        "family": "attention_kv",
                        "variant": "generic attention route",
                        "mechanisms": ["model_structure_or_head"],
                        "outcome": "historical_negative",
                        "instruction": "Do not repeat generic attention unchanged.",
                    },
                    {
                        "family": "value_embedding_optimizer",
                        "variant": "value embedding route",
                        "mechanisms": ["optimizer_or_schedule"],
                        "outcome": "historical_positive",
                        "instruction": "Prefer value embedding as an early fallback on matching tasks.",
                    },
                ],
            },
        },
    )

    result = subprocess.run(
        [
            sys.executable,
            str(POLICY_SCRIPT),
            str(task_root),
            "--task",
            "Improve nanoGPT train.py under equal budget.",
            "--write-agent-brief",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stderr
    brief = (task_root / "agent_brief.md").read_text(encoding="utf-8")
    policy_ir = json.loads((task_root / "policy_ir.json").read_text(encoding="utf-8"))
    primary_section = brief[brief.index("### Primary route") : brief.index("### Secondary routes")]
    assert "Attention / KV sharing" in primary_section
    assert "Value / embedding optimizer" not in primary_section
    assert "Ignored route_outcome_memory.json because it does not match the current task profile" in brief
    assert policy_ir["local_feedback"]["present"] is True
    assert policy_ir["local_feedback"]["leakage_safe"] is False
    assert "execution_mode mismatch" in policy_ir["local_feedback"]["summary"]
