from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.analyze_hyperspectral_spatial_paper_readiness import analyze


def _write(path: Path, payload: object) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_hyperspectral_readiness_reproduces_and_audits_two_task_result(
    tmp_path: Path,
) -> None:
    probabilities = {
        "shared_true": 0.5,
        "literature_only_true": 3.0 / 14.0,
        "shared_false": 2.0 / 7.0,
    }
    strata = [
        "literature_only_true",
        "shared_true",
        "shared_false",
        "shared_true",
        "literature_only_true",
        "shared_true",
    ]
    plan_rows = []
    hidden_pairs = []
    framework_results = {}
    methods_manifest = {}
    task_delta = {"pavia": 0.01, "salinas": 0.02}
    for framework in ("autoresearch", "deepscientist"):
        framework_results[framework] = {"task_results": {}}
        task_effects = []
        for task_name in ("pavia", "salinas"):
            for replicate_id, stratum in enumerate(strata, start=1):
                pair_id = f"{task_name}|replicate_id={replicate_id}"
                hidden_pairs.append(
                    {
                        "framework": framework,
                        "task_name": task_name,
                        "pair_id": pair_id,
                        "stratum": stratum,
                        "literature_minus_uniform_hidden_balanced_accuracy": task_delta[
                            task_name
                        ],
                    }
                )
                for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR"):
                    method_hash = f"{framework}-{task_name}-{arm}-{replicate_id}"
                    plan_rows.append(
                        {
                            "framework": framework,
                            "task_name": task_name,
                            "arm": arm,
                            "pair_id": pair_id,
                            "stratum": stratum,
                            "method_sha256": method_hash,
                        }
                    )
                    methods_manifest[
                        f"{framework}/{task_name}/{arm}/{replicate_id}/method.py"
                    ] = method_hash
            task_effects.append(task_delta[task_name])
            framework_results[framework]["task_results"][task_name] = {
                "natural_stratum_weighted_hidden_delta": task_delta[task_name],
                "stratum_mean_hidden_deltas": {
                    stratum: task_delta[task_name] for stratum in probabilities
                },
            }
        framework_results[framework]["equal_task_family_hidden_delta"] = sum(
            task_effects
        ) / len(task_effects)

    hidden = {
        "status": "hidden_gate_passed",
        "all_methods_valid": True,
        "hidden_gate": {"passed": True},
        "method_count": 48,
        "pair_count": 24,
        "model_calls": 0,
        "framework_results": framework_results,
        "pairs": hidden_pairs,
    }
    plan = {
        "status": "frozen_after_both_public_gates_before_hidden_execution",
        "row_count": 48,
        "model_calls_allowed": False,
        "selective_rerun_allowed": False,
        "automatic_retry": False,
        "frameworks": ["autoresearch", "deepscientist"],
        "task_names": ["pavia", "salinas"],
        "estimator": {"stratum_probabilities": probabilities},
        "methods_sha256": methods_manifest,
        "rows": plan_rows,
    }

    def public(framework: str) -> dict[str, object]:
        return {
            "status": "public_gate_passed",
            "framework": framework,
            "public_gate": {"passed": True},
            "all_candidates_valid": True,
            "all_audits_passed": True,
            "family_weighted_raw_candidate_balanced_accuracy_delta": 0.03,
            "task_results": {
                task_name: {
                    "natural_stratum_weighted_raw_candidate_delta": 2.0 * delta
                }
                for task_name, delta in task_delta.items()
            },
        }

    report = analyze(
        hidden_analysis_path=_write(tmp_path / "hidden.json", hidden),
        hidden_plan_path=_write(tmp_path / "plan.json", plan),
        deepscientist_public_path=_write(
            tmp_path / "deep.json", public("deepscientist")
        ),
        autoresearch_public_path=_write(
            tmp_path / "auto.json", public("autoresearch")
        ),
    )

    auto = report["framework_results"]["autoresearch"]
    assert auto["hidden_family_effect"] == pytest.approx(0.015)
    assert auto["public_to_hidden_retention_fraction"] == pytest.approx(0.5)
    sensitivity = auto["leave_one_estimable_pair_out"]
    assert sensitivity["estimable_count"] == 10
    assert sensitivity["not_estimable_count"] == 2
    assert {
        row["task_name"] for row in sensitivity["not_estimable_rows"]
    } == {"pavia", "salinas"}
    assert all(
        row["stratum"] == "shared_false"
        for row in sensitivity["not_estimable_rows"]
    )
    assert sensitivity["all_estimable_task_effects_positive"]
    assert sensitivity["all_estimable_family_effects_positive"]
    assert auto["leave_one_task_out"]["all_remaining_task_effects_positive"]
    assert auto["literature_only_true_consistency"]["all_tasks_positive"]

    audit = report["method_dependence_audit"]
    assert audit["planned_method_rows"] == 48
    assert audit["paired_framework_task_comparisons"] == 24
    assert audit["unique_task_pair_ids"] == 12
    assert audit["task_pair_ids_shared_across_frameworks"] == 12
    assert audit["unique_exact_method_hashes"] == 48
    assert audit["duplicate_exact_method_hash_groups"] == 0
    assert audit["methods_manifest_matches_rows"]
    assert report["paper_decision"]["bounded_hyperspectral_claim_ready"]
    assert not report["paper_decision"]["formal_significance_claim_ready"]
