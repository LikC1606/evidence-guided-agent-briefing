from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.analyze_gnw_fresh_state_paper_readiness import analyze


def _write(path: Path, payload: object) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def test_paper_readiness_audits_retention_sensitivity_and_exact_reuse(
    tmp_path: Path,
) -> None:
    probabilities = {
        "shared_true": 0.5,
        "literature_only_true": 5.5 / 13.0,
        "shared_false": 1.0 / 13.0,
    }
    plan_rows = []
    hidden_pairs = []
    framework_effects = {}
    strata = [
        "shared_true",
        "shared_true",
        "shared_true",
        "literature_only_true",
        "literature_only_true",
        "shared_false",
    ]
    deltas = {
        "shared_true": 0.002,
        "literature_only_true": 0.04,
        "shared_false": 0.0,
    }
    for framework in ("deepscientist", "autoresearch"):
        for replicate_id, stratum in enumerate(strata, start=1):
            pair_id = f"fixture|replicate_id={replicate_id}"
            for arm in ("UNIFORM_PRIOR", "LITERATURE_PRIOR"):
                method_hash = f"{framework}-{arm}-{replicate_id}"
                if stratum == "shared_false" or (
                    stratum == "literature_only_true" and arm == "UNIFORM_PRIOR"
                ):
                    method_hash = "shared-baseline"
                plan_rows.append(
                    {
                        "framework": framework,
                        "arm": arm,
                        "replicate_id": replicate_id,
                        "pair_id": pair_id,
                        "stratum": stratum,
                        "method_sha256": method_hash,
                    }
                )
            for case_index in range(3):
                hidden_pairs.append(
                    {
                        "framework": framework,
                        "pair_id": pair_id,
                        "replicate_id": replicate_id,
                        "case_id": f"case-{case_index + 1}",
                        "stratum": stratum,
                        "delta_auprc": deltas[stratum] + case_index * 0.001,
                    }
                )
        framework_effects[framework] = {
            "primary_hidden_effect": (
                probabilities["shared_true"] * 0.003
                + probabilities["literature_only_true"] * 0.041
                + probabilities["shared_false"] * 0.001
            )
        }

    hidden = {
        "status": "hidden_gate_passed",
        "all_methods_valid": True,
        "framework_results": framework_effects,
        "pairs": hidden_pairs,
    }
    plan = {
        "status": "frozen_before_hidden_generation",
        "row_count": 24,
        "estimator": {"stratum_probabilities": probabilities},
        "rows": plan_rows,
    }
    public = {
        "natural_stratum_weighted_system_utility_delta": 0.02,
        "discordant_stratum_system_utility_delta": 0.045,
    }
    report = analyze(
        hidden_analysis_path=_write(tmp_path / "hidden.json", hidden),
        hidden_plan_path=_write(tmp_path / "plan.json", plan),
        deepscientist_public_path=_write(tmp_path / "deep.json", public),
        autoresearch_public_path=_write(tmp_path / "auto.json", public),
    )

    deep = report["framework_results"]["deepscientist"]
    assert deep["effect_retention_fraction"] == pytest.approx(
        framework_effects["deepscientist"]["primary_hidden_effect"] / 0.02
    )
    assert deep["leave_one_hidden_case_out"]["all_positive"]
    assert deep["leave_one_public_pair_out"]["all_estimable_positive"]
    assert len(deep["leave_one_public_pair_out"]["not_estimable_rows"]) == 1
    assert deep["discordant_method_case_wins"] == 6
    audit = report["method_dependence_audit"]
    assert audit["planned_method_rows"] == 24
    assert audit["unique_exact_method_hashes"] == 17
    assert audit["rows_in_duplicate_groups"] == 8
    assert len(audit["exact_method_hashes_shared_across_frameworks"]) == 1
    assert report["paper_decision"]["bounded_gnw_mechanism_claim_ready"]
    assert not report["paper_decision"]["general_egab_effectiveness_claim_ready"]
    assert report["paper_decision"]["another_benchmark_family_is_essential"]
