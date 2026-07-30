from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.analyze_glider_dynamics_paper_readiness import analyze


def _write(path: Path, payload: object) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_glider_readiness_detects_pair_sensitivity(tmp_path: Path) -> None:
    probabilities = {
        "shared_true": 0.5,
        "literature_only_true": 0.25,
        "shared_false": 0.25,
    }
    strata = [
        "shared_true",
        "shared_true",
        "shared_true",
        "literature_only_true",
        "literature_only_true",
        "shared_false",
    ]
    deltas = [0.0, -0.1, -0.2, 1.0, 0.0, 0.0]
    pairs = []
    plan_rows = []
    framework_results = {}
    for framework in ("deepscientist", "autoresearch"):
        for replicate_id, (stratum, delta) in enumerate(zip(strata, deltas), start=1):
            pair_id = f"fixture|replicate_id={replicate_id}"
            pairs.append(
                {
                    "framework": framework,
                    "pair_id": pair_id,
                    "replicate_id": replicate_id,
                    "stratum": stratum,
                    "delta_mean_nmse": delta,
                }
            )
            for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR"):
                plan_rows.append(
                    {
                        "framework": framework,
                        "arm": arm,
                        "pair_id": pair_id,
                        "replicate_id": replicate_id,
                        "stratum": stratum,
                        "method_sha256": (
                            "shared-baseline"
                            if replicate_id in {4, 5, 6} and arm == "UNIFORM_PRIOR"
                            else f"{framework}-{arm}-{replicate_id}"
                        ),
                    }
                )
        effect = 0.5 * (-0.1) + 0.25 * 0.5 + 0.25 * 0.0
        framework_results[framework] = {"primary_hidden_effect": effect}

    hidden = {
        "status": "hidden_gate_passed",
        "all_methods_valid": True,
        "framework_results": framework_results,
        "pairs": pairs,
    }
    plan = {
        "status": "frozen_before_hidden_evaluation",
        "row_count": 24,
        "estimator": {"stratum_probabilities": probabilities},
        "rows": plan_rows,
    }
    deep_public = {
        "metric_surface": {
            "weighted_literature_minus_uniform_system_utility_nmse_improvement": 0.1,
            "discordant_literature_minus_uniform_system_utility_nmse_improvement": 0.5,
        }
    }
    auto_public = {
        "weighted_literature_minus_uniform_system_utility_nmse_improvement": 0.1,
        "discordant_literature_minus_uniform_system_utility_nmse_improvement": 0.5,
    }
    report = analyze(
        hidden_analysis_path=_write(tmp_path / "hidden.json", hidden),
        hidden_plan_path=_write(tmp_path / "plan.json", plan),
        deepscientist_public_path=_write(tmp_path / "deep.json", deep_public),
        autoresearch_public_path=_write(tmp_path / "auto.json", auto_public),
    )

    sensitivity = report["framework_results"]["deepscientist"][
        "leave_one_estimable_pair_out"
    ]
    assert sensitivity["estimable_count"] == 5
    assert sensitivity["positive_count"] < sensitivity["estimable_count"]
    assert sensitivity["minimum_effect"] < 0.0
    assert report["paper_decision"]["bounded_expected_utility_claim_ready"] is True
    assert report["paper_decision"]["pair_robustness_claim_ready"] is False
    assert report["paper_decision"]["next_route"] == "new_independent_task_blocks"
    assert report["framework_results"]["deepscientist"][
        "hidden_effect"
    ] == pytest.approx(0.075)
