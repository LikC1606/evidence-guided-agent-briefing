#!/usr/bin/env python3

from __future__ import annotations

import json
import csv
import subprocess
import sys
from pathlib import Path

from scripts.validate_outcome_task_bindings import normalized_task_root_identity


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "evaluate_positive_effect_probability.py"
CLI = ROOT / "egab.py"


def write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_valid_run_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = ["arm", "seed_base", "run_dir"]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fields})


def write_verified_run_contract(run_dir: Path) -> None:
    write_json(
        run_dir / "deepscientist_input" / "egab_run_contract.json",
        {
            "contract_version": "egab.deepscientist_outcome_run.v1",
            "arm": "VERIFIED_POLICY_BRIEF",
            "mount_audit": {
                "selected_agent_brief_candidate": {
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
            },
        },
    )


def test_task_root_identity_normalizes_repo_relative_paths() -> None:
    relative = "tasks/example-task"
    absolute = ROOT / relative

    assert normalized_task_root_identity(relative) == normalized_task_root_identity(absolute)


def write_memory_bank(
    path: Path,
    outcomes: list[str],
    *,
    leakage_safe: bool = True,
    uses_current_ablation_endpoint_outcomes: bool = False,
    profile_key: dict[str, str] | None = None,
    source_path: str = "synthetic_memory.json",
    matched_seed_count: int = 3,
    task_root: str = "",
) -> None:
    profile = profile_key or {
        "execution_mode": "prompt_or_inference",
        "domain_pack": "dynamic_task_derived",
        "metric_direction": "higher",
    }
    write_json(
        path,
        {
            "contract_version": "egab.route_outcome_memory_bank.v1",
            "memory_count": 1,
            "discovery": {"for_probability_claim": True},
            "profile_index": [],
            "mechanism_index": {},
            "memories": [
                {
                    "memory_id": "M001",
                    "source_path": source_path,
                    "memory": {
                        "contract_version": "egab.route_outcome_memory.v1",
                        "profile_key": profile,
                        "provenance": {
                            "label": "completed historical pilot before current ablation",
                            "leakage_safe": leakage_safe,
                            "uses_current_ablation_endpoint_outcomes": uses_current_ablation_endpoint_outcomes,
                        },
                        "sources": [
                            {
                                "source_id": f"S{index:03d}",
                                "task_root": task_root,
                                "comparison_json": f"{task_root}/comparison_{index:03d}.json" if task_root else "",
                                "metric": "score",
                                "outcome": outcome,
                                "confidence": "directional_mean_only",
                                "matched_seed_count": matched_seed_count,
                                "mean_improvement": 0.05 if outcome == "positive" else -0.01,
                            }
                            for index, outcome in enumerate(outcomes, start=1)
                        ],
                        "route_family_outcomes": [],
                    },
                }
            ],
        },
    )


def write_memory_bank_sources(path: Path, sources: list[dict[str, object]], *, source_path: str = "synthetic_memory.json") -> None:
    write_json(
        path,
        {
            "contract_version": "egab.route_outcome_memory_bank.v1",
            "memory_count": 1,
            "discovery": {"for_probability_claim": True},
            "profile_index": [],
            "mechanism_index": {},
            "memories": [
                {
                    "memory_id": "M001",
                    "source_path": source_path,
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
                        "sources": sources,
                        "route_family_outcomes": [],
                    },
                }
            ],
        },
    )


def test_positive_effect_probability_passes_only_with_strong_completed_evidence(tmp_path: Path) -> None:
    bank = tmp_path / "route_outcome_memory_bank.json"
    output = tmp_path / "effect_probability.json"
    write_memory_bank(bank, ["positive"] * 22)

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--memory-bank",
            str(bank),
            "--output",
            str(output),
            "--min-outcomes",
            "20",
            "--target-probability",
            "0.9",
            "--posterior-confidence-threshold",
            "0.9",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload["status"] == "ok"
    assert payload["passed"] is True
    assert payload["counts"]["positive"] == 22
    assert payload["coverage"]["distinct_profile_buckets"] == 1
    assert payload["posterior"]["predictive_positive_probability"] > 0.9
    assert payload["posterior"]["probability_positive_rate_ge_target"] >= 0.9
    assert payload["gap_to_target"]["additional_all_positive_outcomes_needed"] == 0
    assert payload["gap_to_target"]["additional_profile_outcomes_needed"] == 0
    assert payload["gap_to_target"]["minimum_additional_outcomes_needed"] == 0


def test_positive_effect_probability_blocks_unseen_task_claim_from_single_profile(tmp_path: Path) -> None:
    bank = tmp_path / "route_outcome_memory_bank.json"
    write_memory_bank(bank, ["positive"] * 22)

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--memory-bank",
            str(bank),
            "--min-outcomes",
            "20",
            "--target-probability",
            "0.9",
            "--posterior-confidence-threshold",
            "0.9",
            "--require-unseen-task-readiness",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "insufficient"
    assert payload["posterior"]["probability_positive_rate_ge_target"] >= 0.9
    assert payload["unseen_task_readiness"]["required"] is True
    assert payload["unseen_task_readiness"]["passed"] is False
    assert payload["unseen_task_readiness"]["qualified_profile_bucket_shortfall"] == 2
    assert payload["gap_to_target"]["additional_unseen_profile_outcomes_needed"] == 6


def test_positive_effect_probability_accepts_unseen_task_readiness_with_profile_depth(tmp_path: Path) -> None:
    prompt_bank = tmp_path / "prompt_bank.json"
    training_bank = tmp_path / "training_bank.json"
    supervised_bank = tmp_path / "supervised_bank.json"
    write_memory_bank(
        prompt_bank,
        ["positive"] * 10,
        source_path="prompt_memory.json",
        profile_key={
            "execution_mode": "prompt_or_inference",
            "domain_pack": "dynamic_task_derived",
            "metric_direction": "higher",
        },
    )
    write_memory_bank(
        training_bank,
        ["positive"] * 10,
        source_path="training_memory.json",
        profile_key={
            "execution_mode": "lm_training",
            "domain_pack": "lm_static_pack",
            "metric_direction": "lower",
        },
    )
    write_memory_bank(
        supervised_bank,
        ["positive"] * 10,
        source_path="supervised_memory.json",
        profile_key={
            "execution_mode": "supervised_modeling",
            "domain_pack": "dynamic_task_derived",
            "metric_direction": "higher",
        },
    )

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--memory-bank",
            str(prompt_bank),
            "--memory-bank",
            str(training_bank),
            "--memory-bank",
            str(supervised_bank),
            "--min-outcomes",
            "20",
            "--target-probability",
            "0.9",
            "--posterior-confidence-threshold",
            "0.9",
            "--require-unseen-task-readiness",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    assert payload["counts"]["included_outcomes"] == 30
    assert payload["unseen_task_readiness"]["passed"] is True
    assert payload["unseen_task_readiness"]["qualified_profile_buckets"] == 3
    assert payload["gap_to_target"]["additional_unseen_profile_outcomes_needed"] == 0


def test_global_generalization_claim_requires_profile_and_task_diversity(tmp_path: Path) -> None:
    bank = tmp_path / "route_outcome_memory_bank.json"
    write_memory_bank(bank, ["positive"] * 22, task_root="tasks/single-task")

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--memory-bank",
            str(bank),
            "--min-outcomes",
            "20",
            "--target-probability",
            "0.9",
            "--posterior-confidence-threshold",
            "0.9",
            "--global-generalization-claim",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "insufficient"
    assert payload["global_generalization_claim"] is True
    assert payload["require_unseen_task_readiness"] is True
    assert payload["min_distinct_tasks"] == 3
    assert payload["min_outcomes_per_task"] == 3
    assert payload["posterior"]["probability_positive_rate_ge_target"] >= 0.9
    assert payload["unseen_task_readiness"]["qualified_profile_bucket_shortfall"] == 2
    assert payload["task_coverage"]["qualified_tasks"] == 1
    assert payload["task_coverage"]["task_shortfall"] == 2
    assert payload["gap_to_target"]["additional_unseen_profile_outcomes_needed"] == 6
    assert payload["gap_to_target"]["additional_task_outcomes_needed"] == 6


def test_global_generalization_claim_passes_with_profile_and_task_depth(tmp_path: Path) -> None:
    prompt_bank = tmp_path / "prompt_bank.json"
    training_bank = tmp_path / "training_bank.json"
    supervised_bank = tmp_path / "supervised_bank.json"
    write_memory_bank(
        prompt_bank,
        ["positive"] * 10,
        source_path="prompt_memory.json",
        task_root="tasks/prompt-task",
        profile_key={
            "execution_mode": "prompt_or_inference",
            "domain_pack": "dynamic_task_derived",
            "metric_direction": "higher",
        },
    )
    write_memory_bank(
        training_bank,
        ["positive"] * 10,
        source_path="training_memory.json",
        task_root="tasks/training-task",
        profile_key={
            "execution_mode": "lm_training",
            "domain_pack": "lm_static_pack",
            "metric_direction": "lower",
        },
    )
    write_memory_bank(
        supervised_bank,
        ["positive"] * 10,
        source_path="supervised_memory.json",
        task_root="tasks/supervised-task",
        profile_key={
            "execution_mode": "supervised_modeling",
            "domain_pack": "dynamic_task_derived",
            "metric_direction": "higher",
        },
    )

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--memory-bank",
            str(prompt_bank),
            "--memory-bank",
            str(training_bank),
            "--memory-bank",
            str(supervised_bank),
            "--min-outcomes",
            "20",
            "--target-probability",
            "0.9",
            "--posterior-confidence-threshold",
            "0.9",
            "--global-generalization-claim",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    assert payload["global_generalization_claim"] is True
    assert payload["require_unseen_task_readiness"] is True
    assert payload["unseen_task_readiness"]["qualified_profile_buckets"] == 3
    assert payload["task_coverage"]["qualified_tasks"] == 3
    assert payload["profile_task_cross_coverage"]["qualified_profile_task_pairs"] == 3
    assert payload["profile_task_cross_coverage"]["one_to_one_profile_task_confounding_risk"] is True
    assert "one-to-one confounded" in payload["profile_task_cross_coverage"]["claim_risk"]
    assert payload["gap_to_target"]["minimum_additional_outcomes_needed"] == 0


def test_positive_effect_probability_blocks_global_claim_from_single_task(tmp_path: Path) -> None:
    bank = tmp_path / "route_outcome_memory_bank.json"
    write_memory_bank(bank, ["positive"] * 22, task_root="tasks/promptbench/a")

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--memory-bank",
            str(bank),
            "--min-outcomes",
            "20",
            "--target-probability",
            "0.9",
            "--posterior-confidence-threshold",
            "0.9",
            "--min-distinct-tasks",
            "2",
            "--min-outcomes-per-task",
            "3",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "insufficient"
    assert payload["posterior"]["probability_positive_rate_ge_target"] >= 0.9
    assert payload["task_coverage"]["distinct_tasks"] == 1
    assert payload["task_coverage"]["qualified_tasks"] == 1
    assert payload["task_coverage"]["task_shortfall"] == 1
    assert payload["gap_to_target"]["additional_task_outcomes_needed"] == 3


def test_positive_effect_probability_accepts_distinct_task_depth(tmp_path: Path) -> None:
    first_bank = tmp_path / "first_task_bank.json"
    second_bank = tmp_path / "second_task_bank.json"
    write_memory_bank(first_bank, ["positive"] * 11, source_path="first_memory.json", task_root="tasks/promptbench/a")
    write_memory_bank(second_bank, ["positive"] * 11, source_path="second_memory.json", task_root="tasks/promptbench/b")

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--memory-bank",
            str(first_bank),
            "--memory-bank",
            str(second_bank),
            "--min-outcomes",
            "20",
            "--target-probability",
            "0.9",
            "--posterior-confidence-threshold",
            "0.9",
            "--min-distinct-tasks",
            "2",
            "--min-outcomes-per-task",
            "3",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    assert payload["task_coverage"]["distinct_tasks"] == 2
    assert payload["task_coverage"]["qualified_tasks"] == 2
    assert payload["gap_to_target"]["additional_task_outcomes_needed"] == 0


def test_positive_effect_probability_counts_direct_comparison_task_roots(tmp_path: Path) -> None:
    first_comparison = tmp_path / "first" / "matched_arm_comparison.json"
    second_comparison = tmp_path / "second" / "matched_arm_comparison.json"
    first_task = tmp_path / "tasks" / "first"
    second_task = tmp_path / "tasks" / "second"
    first_task.mkdir(parents=True)
    second_task.mkdir(parents=True)
    write_json(
        first_task / "task_profile.json",
        {
            "execution_mode": "prompt_or_inference",
            "domain_pack": "dynamic_task_derived",
            "metric_direction": "max",
        },
    )
    write_json(
        second_task / "task_profile.json",
        {
            "execution_mode": "lm_training",
            "domain_pack": "lm_static_pack",
            "metric_direction": "min",
        },
    )
    for path in [first_comparison, second_comparison]:
        valid_csv = path.parent / "valid_runs.csv"
        write_valid_run_csv(
            valid_csv,
            [
                {"arm": "NO_BRIEF", "seed_base": "1", "run_dir": "runs/no_seed1"},
                {"arm": "VERIFIED_POLICY_BRIEF", "seed_base": "1", "run_dir": "runs/verified_seed1"},
                {"arm": "NO_BRIEF", "seed_base": "2", "run_dir": "runs/no_seed2"},
                {"arm": "VERIFIED_POLICY_BRIEF", "seed_base": "2", "run_dir": "runs/verified_seed2"},
                {"arm": "NO_BRIEF", "seed_base": "3", "run_dir": "runs/no_seed3"},
                {"arm": "VERIFIED_POLICY_BRIEF", "seed_base": "3", "run_dir": "runs/verified_seed3"},
            ],
        )
        for seed in ["1", "2", "3"]:
            write_verified_run_contract(path.parent / "runs" / f"verified_seed{seed}")
        write_json(
            path,
            {
                "contract_version": "egab.matched_arm_comparison.v1",
                "source_valid_run_csv": "valid_runs.csv",
                "control_arm": "NO_BRIEF",
                "treatment_arm": "VERIFIED_POLICY_BRIEF",
                "comparisons": [
                    {
                        "metric": "score",
                        "matched_seed_count": 3,
                        "mean_improvement": 0.05,
                        "pairs": [
                            {"seed_base": "1", "control": 0.5, "treatment": 0.55},
                            {"seed_base": "2", "control": 0.5, "treatment": 0.55},
                            {"seed_base": "3", "control": 0.5, "treatment": 0.55},
                        ],
                    }
                ],
            },
        )

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--comparison-json",
            str(first_comparison),
            "--comparison-json",
            str(second_comparison),
            "--comparison-task-root",
            str(first_task),
            "--comparison-task-root",
            str(second_task),
            "--min-outcomes",
            "2",
            "--target-probability",
            "0.5",
            "--posterior-confidence-threshold",
            "0.0",
            "--min-distinct-tasks",
            "2",
            "--min-outcomes-per-task",
            "1",
            "--min-profile-buckets",
            "2",
            "--min-outcomes-per-profile",
            "1",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    assert payload["task_coverage"]["distinct_tasks"] == 2
    assert payload["task_coverage"]["qualified_tasks"] == 2
    assert payload["coverage"]["distinct_profile_buckets"] == 2
    assert payload["coverage"]["qualified_profile_buckets"] == 2
    assert set(payload["coverage"]["profile_bucket_counts"]) == {
        "execution_mode=lm_training|domain_pack=lm_static_pack|metric_direction=lower",
        "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
    }


def test_positive_effect_probability_excludes_direct_comparison_without_provenance(tmp_path: Path) -> None:
    comparison = tmp_path / "matched_arm_comparison.json"
    write_json(
        comparison,
        {
            "contract_version": "egab.matched_arm_comparison.v1",
            "control_arm": "NO_BRIEF",
            "treatment_arm": "VERIFIED_POLICY_BRIEF",
            "comparisons": [
                {
                    "metric": "score",
                    "matched_seed_count": 3,
                    "mean_improvement": 0.05,
                }
            ],
        },
    )

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--comparison-json",
            str(comparison),
            "--min-outcomes",
            "1",
            "--target-probability",
            "0.5",
            "--posterior-confidence-threshold",
            "0.0",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["counts"]["included_outcomes"] == 0
    assert payload["outcomes"][0]["outcome"] == "unsafe_provenance"
    assert "matched comparison lacks source_valid_run_csv" in payload["outcomes"][0]["excluded_reason"]


def test_positive_effect_probability_uses_source_level_memory_profile_keys(tmp_path: Path) -> None:
    bank = tmp_path / "route_outcome_memory_bank.json"
    write_memory_bank_sources(
        bank,
        [
            {
                "source_id": "S001",
                "task_root": "tasks/prompt/a",
                "comparison_json": "tasks/prompt/a/comparison.json",
                "metric": "score",
                "outcome": "positive",
                "confidence": "directional_mean_only",
                "matched_seed_count": 3,
                "mean_improvement": 0.05,
                "profile_key": {
                    "execution_mode": "prompt_or_inference",
                    "domain_pack": "dynamic_task_derived",
                    "metric_direction": "higher",
                },
            },
            {
                "source_id": "S002",
                "task_root": "tasks/lm/b",
                "comparison_json": "tasks/lm/b/comparison.json",
                "metric": "loss",
                "outcome": "positive",
                "confidence": "directional_mean_only",
                "matched_seed_count": 3,
                "mean_improvement": 0.04,
                "profile_key": {
                    "execution_mode": "lm_training",
                    "domain_pack": "lm_static_pack",
                    "metric_direction": "lower",
                },
            },
        ],
    )

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--memory-bank",
            str(bank),
            "--min-outcomes",
            "2",
            "--target-probability",
            "0.5",
            "--posterior-confidence-threshold",
            "0.0",
            "--min-profile-buckets",
            "2",
            "--min-outcomes-per-profile",
            "1",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["coverage"]["distinct_profile_buckets"] == 2
    assert set(payload["coverage"]["profile_bucket_counts"]) == {
        "execution_mode=lm_training|domain_pack=lm_static_pack|metric_direction=lower",
        "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
    }


def test_positive_effect_probability_reports_insufficient_when_sample_is_small(tmp_path: Path) -> None:
    bank = tmp_path / "route_outcome_memory_bank.json"
    write_memory_bank(bank, ["positive"] * 3)

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "effect-probability",
            "--memory-bank",
            str(bank),
            "--min-outcomes",
            "20",
            "--target-probability",
            "0.9",
            "--posterior-confidence-threshold",
            "0.9",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "insufficient"
    assert payload["passed"] is False
    assert payload["counts"]["included_outcomes"] == 3
    assert payload["gap_to_target"]["min_outcomes_shortfall"] == 17
    assert payload["gap_to_target"]["additional_all_positive_outcomes_needed"] == 18


def test_positive_effect_probability_excludes_unsafe_memory_provenance(tmp_path: Path) -> None:
    bank = tmp_path / "route_outcome_memory_bank.json"
    write_memory_bank(bank, ["positive"] * 22, leakage_safe=False)

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "effect-probability",
            "--memory-bank",
            str(bank),
            "--min-outcomes",
            "1",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "insufficient"
    assert payload["counts"]["included_outcomes"] == 0
    assert payload["counts"]["excluded"] == 1
    assert payload["outcomes"][0]["outcome"] == "unsafe_provenance"
    assert payload["outcomes"][0]["excluded_reason"] == "provenance.leakage_safe is not true"


def test_positive_effect_probability_excludes_unclaimed_memory_bank_provenance(tmp_path: Path) -> None:
    bank = tmp_path / "route_outcome_memory_bank.json"
    write_memory_bank(bank, ["positive"] * 22)
    payload = json.loads(bank.read_text(encoding="utf-8"))
    payload.pop("discovery")
    write_json(bank, payload)

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--memory-bank",
            str(bank),
            "--min-outcomes",
            "1",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["counts"]["included_outcomes"] == 0
    assert payload["outcomes"][0]["outcome"] == "unsafe_provenance"
    assert payload["outcomes"][0]["excluded_reason"] == (
        "memory bank was not built with outcome-bank-from-runs --for-probability-claim"
    )


def test_positive_effect_probability_excludes_direct_memory_input(tmp_path: Path) -> None:
    memory = tmp_path / "route_outcome_memory.json"
    write_json(
        memory,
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
            "sources": [
                {
                    "source_id": "S001",
                    "metric": "score",
                    "outcome": "positive",
                    "confidence": "directional_mean_only",
                    "matched_seed_count": 3,
                    "mean_improvement": 0.05,
                }
            ],
            "route_family_outcomes": [],
        },
    )

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--memory",
            str(memory),
            "--min-outcomes",
            "1",
            "--target-probability",
            "0.5",
            "--posterior-confidence-threshold",
            "0.0",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["counts"]["included_outcomes"] == 0
    assert payload["outcomes"][0]["outcome"] == "unsafe_provenance"
    assert "direct --memory inputs are not accepted" in payload["outcomes"][0]["excluded_reason"]


def test_positive_effect_probability_excludes_current_ablation_memory(tmp_path: Path) -> None:
    bank = tmp_path / "route_outcome_memory_bank.json"
    write_memory_bank(
        bank,
        ["positive"] * 22,
        leakage_safe=True,
        uses_current_ablation_endpoint_outcomes=True,
    )

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--memory-bank",
            str(bank),
            "--min-outcomes",
            "1",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["counts"]["included_outcomes"] == 0
    assert payload["outcomes"][0]["excluded_reason"] == "uses current ablation endpoint outcomes"


def test_positive_effect_probability_excludes_low_seed_memory_outcomes(tmp_path: Path) -> None:
    bank = tmp_path / "route_outcome_memory_bank.json"
    write_memory_bank(bank, ["positive"] * 3, matched_seed_count=1)

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--memory-bank",
            str(bank),
            "--min-outcomes",
            "1",
            "--min-matched-seeds",
            "2",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "insufficient"
    assert payload["counts"]["included_outcomes"] == 0
    assert payload["counts"]["excluded"] == 3
    assert {row["excluded_reason"] for row in payload["outcomes"]} == {"insufficient_matched_seeds"}


def test_positive_effect_probability_deduplicates_repeated_memory_bank_input(tmp_path: Path) -> None:
    bank = tmp_path / "route_outcome_memory_bank.json"
    write_memory_bank(bank, ["positive"] * 11)

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "effect-probability",
            "--memory-bank",
            str(bank),
            "--memory-bank",
            str(bank),
            "--min-outcomes",
            "20",
            "--target-probability",
            "0.9",
            "--posterior-confidence-threshold",
            "0.9",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "insufficient"
    assert payload["counts"]["raw_outcomes"] == 22
    assert payload["counts"]["unique_outcome_identities"] == 11
    assert payload["counts"]["included_outcomes"] == 11
    assert payload["counts"]["duplicate_excluded"] == 11
    assert payload["gap_to_target"]["min_outcomes_shortfall"] == 9
    assert payload["gap_to_target"]["additional_all_positive_outcomes_needed"] == 10


def test_positive_effect_probability_can_require_profile_diversity(tmp_path: Path) -> None:
    bank = tmp_path / "route_outcome_memory_bank.json"
    write_memory_bank(bank, ["positive"] * 22)

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "effect-probability",
            "--memory-bank",
            str(bank),
            "--min-outcomes",
            "20",
            "--min-profile-buckets",
            "2",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "insufficient"
    assert payload["passed"] is False
    assert payload["coverage"]["distinct_profile_buckets"] == 1
    assert payload["coverage"]["profile_bucket_shortfall"] == 1
    assert payload["gap_to_target"]["profile_bucket_shortfall"] == 1
    assert payload["gap_to_target"]["additional_profile_outcomes_needed"] == 1
    assert payload["gap_to_target"]["minimum_additional_outcomes_needed"] == 1


def test_positive_effect_probability_accepts_distinct_profile_buckets(tmp_path: Path) -> None:
    prompt_bank = tmp_path / "prompt_bank.json"
    training_bank = tmp_path / "training_bank.json"
    write_memory_bank(
        prompt_bank,
        ["positive"] * 11,
        source_path="prompt_memory.json",
        profile_key={
            "execution_mode": "prompt_or_inference",
            "domain_pack": "dynamic_task_derived",
            "metric_direction": "higher",
        },
    )
    write_memory_bank(
        training_bank,
        ["positive"] * 11,
        source_path="training_memory.json",
        profile_key={
            "execution_mode": "lm_training",
            "domain_pack": "lm_static_pack",
            "metric_direction": "lower",
        },
    )

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--memory-bank",
            str(prompt_bank),
            "--memory-bank",
            str(training_bank),
            "--min-outcomes",
            "20",
            "--min-profile-buckets",
            "2",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads(completed.stdout)
    assert payload["status"] == "ok"
    assert payload["coverage"]["distinct_profile_buckets"] == 2
    assert payload["coverage"]["qualified_profile_buckets"] == 2
    assert payload["coverage"]["profile_bucket_shortfall"] == 0
    assert payload["gap_to_target"]["additional_profile_outcomes_needed"] == 0


def test_positive_effect_probability_requires_profile_bucket_depth(tmp_path: Path) -> None:
    prompt_bank = tmp_path / "prompt_bank.json"
    training_bank = tmp_path / "training_bank.json"
    write_memory_bank(
        prompt_bank,
        ["positive"] * 21,
        source_path="prompt_memory.json",
        profile_key={
            "execution_mode": "prompt_or_inference",
            "domain_pack": "dynamic_task_derived",
            "metric_direction": "higher",
        },
    )
    write_memory_bank(
        training_bank,
        ["positive"],
        source_path="training_memory.json",
        profile_key={
            "execution_mode": "lm_training",
            "domain_pack": "lm_static_pack",
            "metric_direction": "lower",
        },
    )

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--memory-bank",
            str(prompt_bank),
            "--memory-bank",
            str(training_bank),
            "--min-outcomes",
            "20",
            "--min-profile-buckets",
            "2",
            "--min-outcomes-per-profile",
            "5",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "insufficient"
    assert payload["counts"]["included_outcomes"] == 22
    assert payload["coverage"]["distinct_profile_buckets"] == 2
    assert payload["coverage"]["qualified_profile_buckets"] == 1
    assert payload["coverage"]["qualified_profile_bucket_shortfall"] == 1
    assert payload["gap_to_target"]["profile_bucket_shortfall"] == 1
    assert payload["gap_to_target"]["additional_profile_outcomes_needed"] == 4
    assert payload["gap_to_target"]["minimum_additional_outcomes_needed"] == 4


def test_positive_effect_probability_deduplicates_same_source_identity(tmp_path: Path) -> None:
    bank = tmp_path / "route_outcome_memory_bank.json"
    source = {
        "source_id": "S001",
        "metric": "score",
        "outcome": "positive",
        "confidence": "directional_mean_only",
        "matched_seed_count": 3,
        "mean_improvement": 0.05,
    }
    write_memory_bank_sources(bank, [source, dict(source)])

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--memory-bank",
            str(bank),
            "--min-outcomes",
            "1",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "failed"
    assert payload["counts"]["raw_outcomes"] == 2
    assert payload["counts"]["unique_outcome_identities"] == 1
    assert payload["counts"]["included_outcomes"] == 1
    assert payload["counts"]["duplicate_excluded"] == 1


def test_positive_effect_probability_keeps_distinct_source_identities(tmp_path: Path) -> None:
    bank = tmp_path / "route_outcome_memory_bank.json"
    write_memory_bank_sources(
        bank,
        [
            {
                "source_id": "S001",
                "metric": "score",
                "outcome": "positive",
                "confidence": "directional_mean_only",
                "matched_seed_count": 3,
                "mean_improvement": 0.05,
            },
            {
                "source_id": "S002",
                "metric": "score",
                "outcome": "positive",
                "confidence": "directional_mean_only",
                "matched_seed_count": 3,
                "mean_improvement": 0.04,
            },
        ],
    )

    completed = subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--memory-bank",
            str(bank),
            "--min-outcomes",
            "2",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["counts"]["unique_outcome_identities"] == 2
    assert payload["counts"]["included_outcomes"] == 2
    assert payload["counts"]["duplicate_excluded"] == 0


def test_outcome_plan_allocates_empty_gap_across_profile_targets(tmp_path: Path) -> None:
    effect_path = tmp_path / "effect_probability.json"
    output_dir = tmp_path / "plan"
    write_json(
        effect_path,
        {
            "contract_version": "egab.positive_effect_probability.v1",
            "status": "insufficient",
            "passed": False,
            "target_probability": 0.9,
            "posterior_confidence_threshold": 0.9,
            "min_outcomes": 20,
            "min_profile_buckets": 3,
            "min_outcomes_per_profile": 5,
            "counts": {"included_outcomes": 0, "positive": 0, "nonpositive": 0},
            "coverage": {
                "distinct_profile_buckets": 0,
                "qualified_profile_buckets": 0,
                "min_profile_buckets": 3,
                "min_outcomes_per_profile": 5,
                "profile_bucket_counts": {},
            },
            "gap_to_target": {
                "additional_all_positive_outcomes_needed": 21,
                "additional_profile_outcomes_needed": 15,
                "minimum_additional_outcomes_needed": 21,
                "min_outcomes_shortfall": 20,
                "profile_bucket_shortfall": 3,
            },
        },
    )

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-plan",
            "--effect-probability-json",
            str(effect_path),
            "--output-dir",
            str(output_dir),
            "--profile-bucket",
            "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
            "--profile-bucket",
            "execution_mode=lm_training|domain_pack=lm_static_pack|metric_direction=lower",
            "--profile-bucket",
            "execution_mode=supervised_modeling|domain_pack=dynamic_task_derived|metric_direction=higher",
            "--devices",
            "0,1",
            "--max-parallel",
            "2",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert result["planned_additional_outcomes"] == 21
    assert result["planned_downstream_runs"] == 189
    assert result["run_slot_count"] == 189
    assert result["task_binding_slot_count"] == 21
    assert result["profile_target_count"] == 3
    plan = json.loads((output_dir / "outcome_collection_plan.json").read_text(encoding="utf-8"))
    assert [row["additional_outcomes"] for row in plan["profile_targets"]] == [7, 7, 7]
    assert [row["planned_downstream_runs"] for row in plan["profile_targets"]] == [63, 63, 63]
    assert [row["profile_bucket"] for row in plan["profile_targets"]] == [
        "execution_mode=lm_training|domain_pack=lm_static_pack|metric_direction=lower",
        "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
        "execution_mode=supervised_modeling|domain_pack=dynamic_task_derived|metric_direction=higher",
    ]
    assert all(row["role"] == "new_profile_bucket_for_coverage" for row in plan["profile_targets"])
    assert len(plan["task_binding_slots"]) == 21
    assert plan["task_binding_slots"][0]["binding_status"] == "unbound"
    assert len(plan["run_slots"]) == 189
    assert plan["run_slots"][0]["status"] == "planned_task_unbound"
    assert plan["run_slots"][0]["assigned_device"] == "0"
    assert plan["run_slots"][1]["assigned_device"] == "1"
    assert plan["execution_requirements"]["estimated_launch_waves"] == 95
    assert (output_dir / "outcome_collection_plan.md").is_file()
    bindings_csv = output_dir / "outcome_collection_task_bindings.csv"
    assert len(bindings_csv.read_text(encoding="utf-8").splitlines()) == 22
    assert len((output_dir / "outcome_collection_run_slots.csv").read_text(encoding="utf-8").splitlines()) == 190

    unbound_check = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-bindings-validate",
            "--plan-json",
            str(output_dir / "outcome_collection_plan.json"),
            "--bindings-csv",
            str(bindings_csv),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert unbound_check.returncode == 1
    unbound_payload = json.loads(unbound_check.stdout)
    assert unbound_payload["status"] == "failed"
    assert unbound_payload["unbound_count"] == 21

    bound_csv = output_dir / "bound_task_bindings.csv"
    with bindings_csv.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
        fieldnames = list(rows[0])
    for index, row in enumerate(rows, start=1):
        task_root = tmp_path / "bound_tasks" / f"task-{index:03d}"
        task_root.mkdir(parents=True)
        row["benchmark"] = "SyntheticBench"
        row["task"] = f"task-{index:03d}"
        row["task_root"] = str(task_root)
        row["binding_status"] = "bound"
    with bound_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    bound_check = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-bindings-validate",
            "--plan-json",
            str(output_dir / "outcome_collection_plan.json"),
            "--bindings-csv",
            str(bound_csv),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert bound_check.returncode == 0, bound_check.stderr
    bound_payload = json.loads(bound_check.stdout)
    assert bound_payload["status"] == "ok"
    assert bound_payload["bound_count"] == 21

    matrix_dir = tmp_path / "outcome_bound_matrix"
    matrix_result = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-bound-matrix",
            "--plan-json",
            str(output_dir / "outcome_collection_plan.json"),
            "--bindings-csv",
            str(bound_csv),
            "--output-dir",
            str(matrix_dir),
            "--budget",
            "50 rounds",
            "--model-backend",
            "test-backend",
            "--agent",
            "test-agent",
            "--overwrite",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert matrix_result.returncode == 0, matrix_result.stderr
    matrix_payload = json.loads(matrix_result.stdout)
    assert matrix_payload["run_count"] == 189
    assert matrix_payload["binding_slot_count"] == 21
    matrix = json.loads((matrix_dir / "outcome_bound_benchmark_run_matrix.json").read_text(encoding="utf-8"))
    assert matrix["contract_version"] == "egab.outcome_bound_benchmark_run_matrix.v1"
    assert matrix["runs"][0]["profile_bucket"]
    assert Path(matrix["runs"][0]["workspace"], "run_manifest.json").is_file()


def test_outcome_plan_rejects_global_claim_without_structured_profile_targets(tmp_path: Path) -> None:
    effect_path = tmp_path / "effect_probability.json"
    output_dir = tmp_path / "plan"
    write_json(
        effect_path,
        {
            "contract_version": "egab.positive_effect_probability.v1",
            "status": "insufficient",
            "passed": False,
            "global_generalization_claim": True,
            "require_unseen_task_readiness": True,
            "target_probability": 0.9,
            "posterior_confidence_threshold": 0.9,
            "min_outcomes": 20,
            "min_distinct_tasks": 3,
            "min_outcomes_per_task": 3,
            "counts": {"included_outcomes": 0, "positive": 0, "nonpositive": 0},
            "coverage": {
                "distinct_profile_buckets": 0,
                "qualified_profile_buckets": 0,
                "min_profile_buckets": 0,
                "min_outcomes_per_profile": 0,
                "profile_bucket_counts": {},
            },
            "unseen_task_readiness": {
                "required": True,
                "passed": False,
                "min_profile_buckets": 3,
                "min_outcomes_per_profile": 3,
                "qualified_profile_buckets": 0,
                "additional_profile_outcomes_needed": 9,
            },
            "task_coverage": {
                "distinct_tasks": 0,
                "qualified_tasks": 0,
                "min_distinct_tasks": 3,
                "min_outcomes_per_task": 3,
                "additional_task_outcomes_needed": 9,
            },
            "gap_to_target": {
                "additional_all_positive_outcomes_needed": 21,
                "additional_profile_outcomes_needed": 0,
                "additional_task_outcomes_needed": 9,
                "additional_unseen_profile_outcomes_needed": 9,
                "minimum_additional_outcomes_needed": 21,
                "min_outcomes_shortfall": 20,
                "profile_bucket_shortfall": 0,
            },
        },
    )

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-plan",
            "--effect-probability-json",
            str(effect_path),
            "--output-dir",
            str(output_dir),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 1
    payload = json.loads(completed.stdout)
    assert payload["status"] == "failed"
    assert payload["reason"] == "insufficient_structured_profile_buckets"
    assert payload["needed_new_profile_buckets"] == 3
    assert payload["structured_preferred_profile_buckets"] == 0
    assert not (output_dir / "outcome_collection_plan.json").exists()


def test_outcome_plan_uses_unseen_task_readiness_gap(tmp_path: Path) -> None:
    effect_path = tmp_path / "effect_probability.json"
    output_dir = tmp_path / "plan"
    existing_bucket = "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher"
    write_json(
        effect_path,
        {
            "contract_version": "egab.positive_effect_probability.v1",
            "status": "insufficient",
            "passed": False,
            "target_probability": 0.9,
            "posterior_confidence_threshold": 0.9,
            "min_outcomes": 20,
            "min_profile_buckets": 0,
            "min_outcomes_per_profile": 0,
            "require_unseen_task_readiness": True,
            "counts": {"included_outcomes": 22, "positive": 22, "nonpositive": 0},
            "coverage": {
                "distinct_profile_buckets": 1,
                "qualified_profile_buckets": 1,
                "min_profile_buckets": 0,
                "min_outcomes_per_profile": 0,
                "profile_bucket_counts": {existing_bucket: 22},
            },
            "unseen_task_readiness": {
                "required": True,
                "passed": False,
                "min_profile_buckets": 3,
                "min_outcomes_per_profile": 3,
                "qualified_profile_buckets": 1,
                "qualified_profile_bucket_shortfall": 2,
                "additional_profile_outcomes_needed": 6,
            },
            "gap_to_target": {
                "additional_all_positive_outcomes_needed": 0,
                "additional_profile_outcomes_needed": 0,
                "additional_unseen_profile_outcomes_needed": 6,
                "minimum_additional_outcomes_needed": 6,
                "min_outcomes_shortfall": 0,
                "profile_bucket_shortfall": 0,
            },
        },
    )

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-plan",
            "--effect-probability-json",
            str(effect_path),
            "--output-dir",
            str(output_dir),
            "--profile-bucket",
            "execution_mode=lm_training|domain_pack=lm_static_pack|metric_direction=lower",
            "--profile-bucket",
            "execution_mode=supervised_modeling|domain_pack=dynamic_task_derived|metric_direction=higher",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert result["planned_additional_outcomes"] == 6
    assert result["task_binding_slot_count"] == 6
    assert result["run_slot_count"] == 54
    plan = json.loads((output_dir / "outcome_collection_plan.json").read_text(encoding="utf-8"))
    assert plan["requirements"]["require_unseen_task_readiness"] is True
    assert plan["requirements"]["min_profile_buckets"] == 3
    assert plan["requirements"]["min_outcomes_per_profile"] == 3
    targets = [row for row in plan["profile_targets"] if row["additional_outcomes"] > 0]
    assert [row["additional_outcomes"] for row in targets] == [3, 3]
    assert all(row["role"] == "new_profile_bucket_for_coverage" for row in targets)


def test_outcome_plan_annotates_task_diversity_gap(tmp_path: Path) -> None:
    effect_path = tmp_path / "effect_probability.json"
    output_dir = tmp_path / "plan"
    existing_bucket = "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher"
    write_json(
        effect_path,
        {
            "contract_version": "egab.positive_effect_probability.v1",
            "status": "insufficient",
            "passed": False,
            "target_probability": 0.9,
            "posterior_confidence_threshold": 0.9,
            "min_outcomes": 20,
            "min_profile_buckets": 0,
            "min_outcomes_per_profile": 0,
            "min_distinct_tasks": 2,
            "min_outcomes_per_task": 3,
            "counts": {"included_outcomes": 22, "positive": 22, "nonpositive": 0},
            "coverage": {
                "distinct_profile_buckets": 1,
                "qualified_profile_buckets": 1,
                "min_profile_buckets": 0,
                "min_outcomes_per_profile": 0,
                "profile_bucket_counts": {existing_bucket: 22},
            },
            "task_coverage": {
                "distinct_tasks": 1,
                "qualified_tasks": 1,
                "min_distinct_tasks": 2,
                "min_outcomes_per_task": 3,
                "task_shortfall": 1,
                "additional_task_outcomes_needed": 3,
                "task_counts": {"tasks/promptbench/a": 22},
            },
            "gap_to_target": {
                "additional_all_positive_outcomes_needed": 0,
                "additional_profile_outcomes_needed": 0,
                "additional_task_outcomes_needed": 3,
                "additional_unseen_profile_outcomes_needed": 0,
                "minimum_additional_outcomes_needed": 3,
                "min_outcomes_shortfall": 0,
                "profile_bucket_shortfall": 0,
            },
        },
    )

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-plan",
            "--effect-probability-json",
            str(effect_path),
            "--output-dir",
            str(output_dir),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert result["planned_additional_outcomes"] == 3
    assert result["task_binding_slot_count"] == 3
    assert result["run_slot_count"] == 27
    plan = json.loads((output_dir / "outcome_collection_plan.json").read_text(encoding="utf-8"))
    assert plan["requirements"]["min_distinct_tasks"] == 2
    assert plan["requirements"]["min_outcomes_per_task"] == 3
    assert plan["current"]["task_coverage"]["task_shortfall"] == 1
    assert all("task_diversity_required" in row["notes"] for row in plan["task_binding_slots"])
    plan_md = (output_dir / "outcome_collection_plan.md").read_text(encoding="utf-8")
    assert "Minimum distinct tasks: `2`" in plan_md
    assert "Minimum outcomes per task: `3`" in plan_md
    assert "Task-diversity binding slots: `3`" in plan_md


def test_outcome_plan_annotates_profile_task_cross_coverage_gap(tmp_path: Path) -> None:
    effect_path = tmp_path / "effect_probability.json"
    output_dir = tmp_path / "plan"
    prompt_bucket = "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher"
    lm_bucket = "execution_mode=lm_training|domain_pack=lm_static_pack|metric_direction=lower"
    supervised_bucket = "execution_mode=supervised_modeling|domain_pack=dynamic_task_derived|metric_direction=higher"
    write_json(
        effect_path,
        {
            "contract_version": "egab.positive_effect_probability.v1",
            "status": "ok",
            "passed": True,
            "global_generalization_claim": True,
            "require_unseen_task_readiness": True,
            "target_probability": 0.9,
            "posterior_confidence_threshold": 0.9,
            "min_outcomes": 20,
            "min_profile_buckets": 0,
            "min_outcomes_per_profile": 0,
            "min_distinct_tasks": 3,
            "min_outcomes_per_task": 3,
            "counts": {"included_outcomes": 30, "positive": 30, "nonpositive": 0},
            "coverage": {
                "distinct_profile_buckets": 3,
                "qualified_profile_buckets": 3,
                "min_profile_buckets": 0,
                "min_outcomes_per_profile": 0,
                "profile_bucket_counts": {prompt_bucket: 10, lm_bucket: 10, supervised_bucket: 10},
            },
            "task_coverage": {
                "distinct_tasks": 3,
                "qualified_tasks": 3,
                "min_distinct_tasks": 3,
                "min_outcomes_per_task": 3,
                "additional_task_outcomes_needed": 0,
                "task_counts": {"tasks/promptbench/a": 10, "tasks/lm/b": 10, "tasks/supervised/c": 10},
            },
            "profile_task_cross_coverage": {
                "one_to_one_profile_task_confounding_risk": True,
                "qualified_profile_task_pairs": 3,
                "claim_risk": "Profile and task evidence are one-to-one confounded.",
            },
            "unseen_task_readiness": {
                "required": True,
                "passed": True,
                "min_profile_buckets": 3,
                "min_outcomes_per_profile": 3,
                "qualified_profile_buckets": 3,
                "additional_profile_outcomes_needed": 0,
            },
            "gap_to_target": {
                "additional_all_positive_outcomes_needed": 0,
                "additional_profile_outcomes_needed": 0,
                "additional_task_outcomes_needed": 0,
                "additional_unseen_profile_outcomes_needed": 0,
                "minimum_additional_outcomes_needed": 0,
                "min_outcomes_shortfall": 0,
                "profile_bucket_shortfall": 0,
            },
        },
    )

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-plan",
            "--effect-probability-json",
            str(effect_path),
            "--output-dir",
            str(output_dir),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert result["planned_additional_outcomes"] == 3
    plan = json.loads((output_dir / "outcome_collection_plan.json").read_text(encoding="utf-8"))
    assert plan["requirements"]["profile_task_cross_coverage_required"] is True
    assert plan["requirements"]["additional_profile_task_cross_coverage_outcomes_needed"] == 3
    assert sum("profile_task_cross_coverage_required" in row["notes"] for row in plan["task_binding_slots"]) == 3
    plan_md = (output_dir / "outcome_collection_plan.md").read_text(encoding="utf-8")
    assert "Profile-task cross-coverage slots: `3`" in plan_md


def test_outcome_binding_candidates_rank_by_profile_without_binding(tmp_path: Path) -> None:
    plan_path = tmp_path / "outcome_collection_plan.json"
    slots = [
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
        },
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
        },
    ]
    write_json(
        plan_path,
        {
            "contract_version": "egab.outcome_collection_plan.v1",
            "status": "ok",
            "task_binding_slots": slots,
        },
    )
    prompt_root = tmp_path / "tasks" / "prompt_task"
    lm_root = tmp_path / "tasks" / "lm_task"
    write_json(
        prompt_root / "task_context.json",
        {
            "benchmark": "PromptBench",
            "task_slug": "prompt-route-task",
            "task_family": "Prompt route optimization",
            "metric": "score",
            "metric_direction": "max",
            "budget_rounds": "50",
            "execution_mode": "prompt_or_inference",
            "domain_pack": "dynamic_task_derived",
            "direct_asset_status": "installed",
        },
    )
    write_json(
        lm_root / "task_context.json",
        {
            "benchmark": "LanguageModelBench",
            "task_slug": "lm-loss-task",
            "task_family": "Language model training",
            "metric": "validation loss",
            "metric_direction": "min",
            "budget_rounds": "50",
            "execution_mode": "lm_training",
            "domain_pack": "lm_static_pack",
            "direct_asset_status": "installed",
        },
    )
    output_dir = tmp_path / "binding_candidates"

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-binding-candidates",
            "--plan-json",
            str(plan_path),
            "--output-dir",
            str(output_dir),
            "--task-root",
            str(prompt_root),
            "--task-root",
            str(lm_root),
            "--max-candidates-per-slot",
            "2",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert result["slot_count"] == 2
    assert result["candidate_source_count"] == 2
    assert result["candidate_binding_count"] == 2
    payload = json.loads((output_dir / "outcome_binding_candidates.json").read_text(encoding="utf-8"))
    assert payload["slots"][0]["top_candidate"]["candidate_id"] == "promptbench__prompt-route-task"
    assert payload["slots"][0]["top_candidate"]["candidate_status"] == "exact_profile_candidate"
    assert payload["slots"][1]["top_candidate"]["candidate_id"] == "languagemodelbench__lm-loss-task"
    assert payload["slots"][1]["top_candidate"]["profile_score"] == 1.0

    with (output_dir / "candidate_task_bindings.csv").open(encoding="utf-8", newline="") as handle:
        binding_rows = list(csv.DictReader(handle))
    assert {row["binding_status"] for row in binding_rows} == {"candidate"}

    validation = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-bindings-validate",
            "--plan-json",
            str(plan_path),
            "--bindings-csv",
            str(output_dir / "candidate_task_bindings.csv"),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert validation.returncode == 1
    validation_payload = json.loads(validation.stdout)
    assert validation_payload["status"] == "failed"
    assert validation_payload["bound_count"] == 0
    assert any("binding_status must be `bound` or `ready`" in error for error in validation_payload["errors"])


def test_outcome_binding_candidates_leave_unprofiled_sources_unbound(tmp_path: Path) -> None:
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
    task_root = tmp_path / "tasks" / "unprofiled"
    write_json(
        task_root / "task_context.json",
        {
            "benchmark": "UnprofiledBench",
            "task_slug": "unprofiled-task",
            "task_family": "Unprofiled task",
            "metric": "score",
            "budget_rounds": "50",
        },
    )
    output_dir = tmp_path / "binding_candidates"

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-binding-candidates",
            "--plan-json",
            str(plan_path),
            "--output-dir",
            str(output_dir),
            "--task-root",
            str(task_root),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert result["candidate_source_count"] == 1
    assert result["candidate_binding_count"] == 0
    assert result["unbound_candidate_slot_count"] == 1
    payload = json.loads((output_dir / "outcome_binding_candidates.json").read_text(encoding="utf-8"))
    assert payload["slots"][0]["top_candidate"]["candidate_status"] == "unprofiled_candidate"
    with (output_dir / "candidate_task_bindings.csv").open(encoding="utf-8", newline="") as handle:
        binding_rows = list(csv.DictReader(handle))
    assert binding_rows[0]["binding_status"] == "unbound"
    assert "top_candidate_below_binding_threshold" in binding_rows[0]["notes"]


def test_outcome_binding_candidates_do_not_bind_template_sources_by_default(tmp_path: Path) -> None:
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
    task_root = tmp_path / "templates" / "exact_profile_template"
    write_json(
        task_root / "task_context.json",
        {
            "benchmark": "TemplateBench",
            "task_slug": "template-task",
            "task_family": "Template task",
            "metric": "validation loss",
            "metric_direction": "min",
            "budget_rounds": "50",
            "execution_mode": "lm_training",
            "domain_pack": "lm_static_pack",
        },
    )
    output_dir = tmp_path / "binding_candidates"

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-binding-candidates",
            "--plan-json",
            str(plan_path),
            "--output-dir",
            str(output_dir),
            "--task-root",
            str(task_root),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert result["candidate_source_count"] == 1
    assert result["candidate_binding_count"] == 0
    payload = json.loads((output_dir / "outcome_binding_candidates.json").read_text(encoding="utf-8"))
    top = payload["slots"][0]["top_candidate"]
    assert top["candidate_status"] == "exact_profile_candidate_from_template"
    assert payload["binding_threshold"]["allow_template_bindings"] is False
    with (output_dir / "candidate_task_bindings.csv").open(encoding="utf-8", newline="") as handle:
        binding_rows = list(csv.DictReader(handle))
    assert binding_rows[0]["binding_status"] == "unbound"
    assert "top_candidate_below_binding_threshold" in binding_rows[0]["notes"]


def test_outcome_binding_candidates_block_task_diversity_when_distinct_roots_are_insufficient(tmp_path: Path) -> None:
    plan_path = tmp_path / "outcome_collection_plan.json"
    task_root = tmp_path / "tasks" / "only"
    slots = []
    for index in range(1, 10):
        slots.append(
            {
                "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
                "profile_slug": "prompt-profile",
                "outcome_slot": f"outcome_{index:03d}",
                "required_matched_seeds": 3,
                "required_arms": "NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF",
                "benchmark": "",
                "task": "",
                "task_root": "",
                "binding_status": "unbound",
                "notes": "task_diversity_required: bind this outcome to a task_root not already counted toward the min_distinct_tasks gate.",
            }
        )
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
    write_json(
        task_root / "task_context.json",
        {
            "benchmark": "PromptBench",
            "task_slug": "only-task",
            "task_family": "Prompt task",
            "metric": "score",
            "metric_direction": "max",
            "budget_rounds": "50",
            "execution_mode": "prompt_or_inference",
            "domain_pack": "dynamic_task_derived",
            "direct_asset_status": "installed",
        },
    )
    output_dir = tmp_path / "binding_candidates"

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-binding-candidates",
            "--plan-json",
            str(plan_path),
            "--output-dir",
            str(output_dir),
            "--task-root",
            str(task_root),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert result["candidate_binding_count"] == 0
    assert result["unbound_candidate_slot_count"] == 9
    payload = json.loads((output_dir / "outcome_binding_candidates.json").read_text(encoding="utf-8"))
    assert payload["task_diversity_candidate_check"]["required_new_task_roots"] == 3
    assert payload["task_diversity_candidate_check"]["available_new_task_roots"] == 1
    with (output_dir / "candidate_task_bindings.csv").open(encoding="utf-8", newline="") as handle:
        binding_rows = list(csv.DictReader(handle))
    assert {row["binding_status"] for row in binding_rows} == {"unbound"}
    assert all("insufficient_distinct_task_candidates_for_task_diversity" in row["notes"] for row in binding_rows)


def test_outcome_binding_candidates_distribute_task_diversity_across_distinct_roots(tmp_path: Path) -> None:
    plan_path = tmp_path / "outcome_collection_plan.json"
    slots = []
    for index in range(1, 10):
        slots.append(
            {
                "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
                "profile_slug": "prompt-profile",
                "outcome_slot": f"outcome_{index:03d}",
                "required_matched_seeds": 3,
                "required_arms": "NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF",
                "benchmark": "",
                "task": "",
                "task_root": "",
                "binding_status": "unbound",
                "notes": "task_diversity_required: bind this outcome to a task_root not already counted toward the min_distinct_tasks gate.",
            }
        )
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
    task_roots = []
    for index in range(1, 4):
        task_root = tmp_path / "tasks" / f"task-{index}"
        task_roots.append(task_root)
        write_json(
            task_root / "task_context.json",
            {
                "benchmark": "PromptBench",
                "task_slug": f"task-{index}",
                "task_family": "Prompt task",
                "metric": "score",
                "metric_direction": "max",
                "budget_rounds": "50",
                "execution_mode": "prompt_or_inference",
                "domain_pack": "dynamic_task_derived",
                "direct_asset_status": "installed",
            },
        )
    output_dir = tmp_path / "binding_candidates"

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-binding-candidates",
            "--plan-json",
            str(plan_path),
            "--output-dir",
            str(output_dir),
            "--task-root",
            str(task_roots[0]),
            "--task-root",
            str(task_roots[1]),
            "--task-root",
            str(task_roots[2]),
            "--max-candidates-per-slot",
            "3",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads((output_dir / "outcome_binding_candidates.json").read_text(encoding="utf-8"))
    assert payload["task_diversity_candidate_check"]["shortfall"] == 0
    with (output_dir / "candidate_task_bindings.csv").open(encoding="utf-8", newline="") as handle:
        binding_rows = list(csv.DictReader(handle))
    roots = [row["task_root"] for row in binding_rows]
    assert {roots.count(str(task_root)) for task_root in task_roots} == {3}


def test_outcome_binding_candidates_block_cross_coverage_when_no_new_root_is_available(tmp_path: Path) -> None:
    plan_path = tmp_path / "outcome_collection_plan.json"
    existing_root = tmp_path / "tasks" / "existing"
    existing_root.mkdir(parents=True)
    slots = []
    for index in range(1, 4):
        slots.append(
            {
                "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
                "profile_slug": "prompt-profile",
                "outcome_slot": f"outcome_{index:03d}",
                "required_matched_seeds": 3,
                "required_arms": "NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF",
                "benchmark": "",
                "task": "",
                "task_root": "",
                "binding_status": "unbound",
                "notes": "profile_task_cross_coverage_required: bind this outcome to a task_root that reduces profile/task one-to-one confounding.",
            }
        )
    write_json(
        plan_path,
        {
            "contract_version": "egab.outcome_collection_plan.v1",
            "status": "ok",
            "requirements": {"min_distinct_tasks": 3, "min_outcomes_per_task": 3},
            "current": {"task_coverage": {"task_counts": {str(existing_root): 30}}},
            "task_binding_slots": slots,
        },
    )
    write_json(
        existing_root / "task_context.json",
        {
            "benchmark": "PromptBench",
            "task_slug": "existing-task",
            "task_family": "Prompt task",
            "metric": "score",
            "metric_direction": "max",
            "budget_rounds": "50",
            "execution_mode": "prompt_or_inference",
            "domain_pack": "dynamic_task_derived",
            "direct_asset_status": "installed",
        },
    )
    output_dir = tmp_path / "binding_candidates"

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-binding-candidates",
            "--plan-json",
            str(plan_path),
            "--output-dir",
            str(output_dir),
            "--task-root",
            str(existing_root),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads((output_dir / "outcome_binding_candidates.json").read_text(encoding="utf-8"))
    assert payload["profile_task_cross_coverage_candidate_check"]["required_new_task_roots"] == 1
    assert payload["profile_task_cross_coverage_candidate_check"]["available_new_task_roots"] == 0
    with (output_dir / "candidate_task_bindings.csv").open(encoding="utf-8", newline="") as handle:
        binding_rows = list(csv.DictReader(handle))
    assert {row["binding_status"] for row in binding_rows} == {"unbound"}
    assert all(
        "insufficient_distinct_task_candidates_for_profile_task_cross_coverage" in row["notes"]
        for row in binding_rows
    )


def test_outcome_binding_candidates_assign_cross_coverage_to_new_root(tmp_path: Path) -> None:
    plan_path = tmp_path / "outcome_collection_plan.json"
    existing_root = tmp_path / "tasks" / "existing"
    new_root = tmp_path / "tasks" / "new"
    existing_root.mkdir(parents=True)
    slots = []
    for index in range(1, 4):
        slots.append(
            {
                "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
                "profile_slug": "prompt-profile",
                "outcome_slot": f"outcome_{index:03d}",
                "required_matched_seeds": 3,
                "required_arms": "NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF",
                "benchmark": "",
                "task": "",
                "task_root": "",
                "binding_status": "unbound",
                "notes": "profile_task_cross_coverage_required: bind this outcome to a task_root that reduces profile/task one-to-one confounding.",
            }
        )
    write_json(
        plan_path,
        {
            "contract_version": "egab.outcome_collection_plan.v1",
            "status": "ok",
            "requirements": {"min_distinct_tasks": 3, "min_outcomes_per_task": 3},
            "current": {"task_coverage": {"task_counts": {str(existing_root): 30}}},
            "task_binding_slots": slots,
        },
    )
    for task_root, slug in [(existing_root, "existing-task"), (new_root, "new-task")]:
        write_json(
            task_root / "task_context.json",
            {
                "benchmark": "PromptBench",
                "task_slug": slug,
                "task_family": "Prompt task",
                "metric": "score",
                "metric_direction": "max",
                "budget_rounds": "50",
                "execution_mode": "prompt_or_inference",
                "domain_pack": "dynamic_task_derived",
                "direct_asset_status": "installed",
            },
        )
    output_dir = tmp_path / "binding_candidates"

    completed = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-binding-candidates",
            "--plan-json",
            str(plan_path),
            "--output-dir",
            str(output_dir),
            "--task-root",
            str(existing_root),
            "--task-root",
            str(new_root),
            "--max-candidates-per-slot",
            "2",
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert completed.returncode == 0, completed.stderr
    payload = json.loads((output_dir / "outcome_binding_candidates.json").read_text(encoding="utf-8"))
    assert payload["profile_task_cross_coverage_candidate_check"]["shortfall"] == 0
    with (output_dir / "candidate_task_bindings.csv").open(encoding="utf-8", newline="") as handle:
        binding_rows = list(csv.DictReader(handle))
    assert {row["binding_status"] for row in binding_rows} == {"candidate"}
    assert {row["task_root"] for row in binding_rows} == {str(new_root)}


def test_outcome_bindings_validate_enforces_task_diversity_required_slots(tmp_path: Path) -> None:
    plan_path = tmp_path / "outcome_collection_plan.json"
    invalid_csv = tmp_path / "invalid_bindings.csv"
    valid_csv = tmp_path / "valid_bindings.csv"
    existing_root = tmp_path / "tasks" / "existing"
    new_root = tmp_path / "tasks" / "new"
    existing_root.mkdir(parents=True)
    new_root.mkdir(parents=True)
    slots = []
    for index in range(1, 4):
        slots.append(
            {
                "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
                "profile_slug": "prompt-profile",
                "outcome_slot": f"outcome_{index:03d}",
                "required_matched_seeds": 3,
                "required_arms": "NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF",
                "benchmark": "",
                "task": "",
                "task_root": "",
                "binding_status": "unbound",
                "notes": "task_diversity_required: bind this outcome to a task_root not already counted toward the min_distinct_tasks gate.",
            }
        )
    write_json(
        plan_path,
        {
            "contract_version": "egab.outcome_collection_plan.v1",
            "status": "ok",
            "requirements": {"min_distinct_tasks": 2, "min_outcomes_per_task": 3},
            "current": {"task_coverage": {"task_counts": {str(existing_root): 22}}},
            "task_binding_slots": slots,
        },
    )

    invalid_rows = []
    for slot in slots:
        row = dict(slot)
        row["benchmark"] = "PromptBench"
        row["task"] = "existing-task"
        row["task_root"] = str(existing_root)
        row["binding_status"] = "bound"
        invalid_rows.append(row)
    with invalid_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(invalid_rows[0]))
        writer.writeheader()
        writer.writerows(invalid_rows)

    invalid_result = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-bindings-validate",
            "--plan-json",
            str(plan_path),
            "--bindings-csv",
            str(invalid_csv),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert invalid_result.returncode == 1
    invalid_payload = json.loads(invalid_result.stdout)
    assert any("task_diversity_required slot reuses existing task_root" in error for error in invalid_payload["errors"])

    valid_rows = []
    for slot in slots:
        row = dict(slot)
        row["benchmark"] = "PromptBench"
        row["task"] = "new-task"
        row["task_root"] = str(new_root)
        row["binding_status"] = "bound"
        valid_rows.append(row)
    with valid_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(valid_rows[0]))
        writer.writeheader()
        writer.writerows(valid_rows)

    valid_result = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-bindings-validate",
            "--plan-json",
            str(plan_path),
            "--bindings-csv",
            str(valid_csv),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert valid_result.returncode == 0, valid_result.stderr
    valid_payload = json.loads(valid_result.stdout)
    assert valid_payload["status"] == "ok"


def test_outcome_bindings_validate_requires_enough_distinct_new_task_roots(tmp_path: Path) -> None:
    plan_path = tmp_path / "outcome_collection_plan.json"
    invalid_csv = tmp_path / "invalid_bindings.csv"
    repeated_root = tmp_path / "tasks" / "repeated"
    repeated_root.mkdir(parents=True)
    slots = []
    for index in range(1, 10):
        slots.append(
            {
                "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
                "profile_slug": "prompt-profile",
                "outcome_slot": f"outcome_{index:03d}",
                "required_matched_seeds": 3,
                "required_arms": "NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF",
                "benchmark": "",
                "task": "",
                "task_root": "",
                "binding_status": "unbound",
                "notes": "task_diversity_required: bind this outcome to a task_root not already counted toward the min_distinct_tasks gate.",
            }
        )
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

    invalid_rows = []
    for slot in slots:
        row = dict(slot)
        row["benchmark"] = "PromptBench"
        row["task"] = "repeated-task"
        row["task_root"] = str(repeated_root)
        row["binding_status"] = "bound"
        invalid_rows.append(row)
    with invalid_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(invalid_rows[0]))
        writer.writeheader()
        writer.writerows(invalid_rows)

    invalid_result = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-bindings-validate",
            "--plan-json",
            str(plan_path),
            "--bindings-csv",
            str(invalid_csv),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert invalid_result.returncode == 1
    invalid_payload = json.loads(invalid_result.stdout)
    assert any(
        "task_diversity_required has 1 qualified new task_root(s), requires at least 3" in error
        for error in invalid_payload["errors"]
    )


def test_outcome_bindings_validate_enforces_profile_task_cross_coverage_slots(tmp_path: Path) -> None:
    plan_path = tmp_path / "outcome_collection_plan.json"
    invalid_csv = tmp_path / "invalid_bindings.csv"
    existing_root = tmp_path / "tasks" / "existing"
    existing_root.mkdir(parents=True)
    slots = []
    for index in range(1, 4):
        slots.append(
            {
                "profile_bucket": "execution_mode=prompt_or_inference|domain_pack=dynamic_task_derived|metric_direction=higher",
                "profile_slug": "prompt-profile",
                "outcome_slot": f"outcome_{index:03d}",
                "required_matched_seeds": 3,
                "required_arms": "NO_BRIEF,FREE_TEXT_BRIEF,VERIFIED_POLICY_BRIEF",
                "benchmark": "",
                "task": "",
                "task_root": "",
                "binding_status": "unbound",
                "notes": "profile_task_cross_coverage_required: bind this outcome to a task_root that reduces profile/task one-to-one confounding.",
            }
        )
    write_json(
        plan_path,
        {
            "contract_version": "egab.outcome_collection_plan.v1",
            "status": "ok",
            "requirements": {"min_distinct_tasks": 3, "min_outcomes_per_task": 3},
            "current": {"task_coverage": {"task_counts": {str(existing_root): 30}}},
            "task_binding_slots": slots,
        },
    )

    invalid_rows = []
    for slot in slots:
        row = dict(slot)
        row["benchmark"] = "PromptBench"
        row["task"] = "existing-task"
        row["task_root"] = str(existing_root)
        row["binding_status"] = "bound"
        invalid_rows.append(row)
    with invalid_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(invalid_rows[0]))
        writer.writeheader()
        writer.writerows(invalid_rows)

    invalid_result = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-bindings-validate",
            "--plan-json",
            str(plan_path),
            "--bindings-csv",
            str(invalid_csv),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert invalid_result.returncode == 1
    invalid_payload = json.loads(invalid_result.stdout)
    assert any(
        "profile_task_cross_coverage_required slot reuses existing task_root" in error
        for error in invalid_payload["errors"]
    )


def test_outcome_bindings_validate_rejects_missing_task_root_directory(tmp_path: Path) -> None:
    plan_path = tmp_path / "outcome_collection_plan.json"
    bindings_csv = tmp_path / "bindings.csv"
    slot = {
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
    write_json(
        plan_path,
        {
            "contract_version": "egab.outcome_collection_plan.v1",
            "status": "ok",
            "task_binding_slots": [slot],
        },
    )
    row = dict(slot)
    row["benchmark"] = "SyntheticBench"
    row["task"] = "missing-root-task"
    row["task_root"] = str(tmp_path / "does_not_exist")
    row["binding_status"] = "bound"
    with bindings_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(row)

    result = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-bindings-validate",
            "--plan-json",
            str(plan_path),
            "--bindings-csv",
            str(bindings_csv),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["status"] == "failed"
    assert any("task_root must exist and be a directory" in error for error in payload["errors"])


def test_outcome_bindings_validate_rejects_template_task_root_directory(tmp_path: Path) -> None:
    plan_path = tmp_path / "outcome_collection_plan.json"
    bindings_csv = tmp_path / "bindings.csv"
    template_root = tmp_path / "templates" / "task"
    template_root.mkdir(parents=True)
    slot = {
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
    write_json(
        plan_path,
        {
            "contract_version": "egab.outcome_collection_plan.v1",
            "status": "ok",
            "task_binding_slots": [slot],
        },
    )
    row = dict(slot)
    row["benchmark"] = "SyntheticBench"
    row["task"] = "template-task"
    row["task_root"] = str(template_root)
    row["binding_status"] = "bound"
    with bindings_csv.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(row)

    result = subprocess.run(
        [
            sys.executable,
            str(CLI),
            "outcome-bindings-validate",
            "--plan-json",
            str(plan_path),
            "--bindings-csv",
            str(bindings_csv),
        ],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 1
    payload = json.loads(result.stdout)
    assert payload["status"] == "failed"
    assert any("task_root must not be under templates/ or examples/" in error for error in payload["errors"])
