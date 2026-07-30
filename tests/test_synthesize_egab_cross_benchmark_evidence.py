from __future__ import annotations

import json
from pathlib import Path

from scripts.synthesize_egab_cross_benchmark_evidence import synthesize


def _write(path: Path, payload: object) -> Path:
    path.write_text(json.dumps(payload), encoding="utf-8")
    return path


def _readiness(contract: str, effect_field: str) -> dict[str, object]:
    return {
        "contract_version": contract,
        "status": "complete",
        "framework_results": {
            framework: {
                effect_field: effect,
                "leave_one_hidden_case_out": {"all_positive": True},
                "leave_one_public_pair_out": {"all_estimable_positive": True},
                "leave_one_estimable_pair_out": {
                    "all_estimable_positive": False,
                    "all_estimable_family_effects_positive": True,
                },
            }
            for framework, effect in (
                ("autoresearch", 0.2),
                ("deepscientist", 0.1),
            )
        },
    }


def test_synthesis_preserves_metrics_direction_and_negative_boundary(
    tmp_path: Path,
) -> None:
    gnw = _readiness(
        "egab.gnw_fresh_state_paper_readiness.v1", "hidden_effect"
    )
    glider = _readiness(
        "egab.glider_dynamics_paper_readiness.v1", "hidden_effect"
    )
    hyperspectral = _readiness(
        "egab.hyperspectral_spatial_paper_readiness.v1",
        "hidden_family_effect",
    )
    molecule = {
        "contract_version": "egab.moleculenet_similarity_state_public_analysis.v1",
        "status": "public_gate_failed",
        "framework": "autoresearch",
        "public_gate": {"passed": False},
        "all_candidates_valid": True,
        "all_audits_passed": True,
        "family_weighted_raw_candidate_roc_auc_delta": -0.02,
    }
    report = synthesize(
        gnw_path=_write(tmp_path / "gnw.json", gnw),
        glider_path=_write(tmp_path / "glider.json", glider),
        hyperspectral_path=_write(tmp_path / "hyper.json", hyperspectral),
        moleculenet_path=_write(tmp_path / "molecule.json", molecule),
    )

    summary = report["directional_summary"]
    assert summary["hidden_confirmatory_benchmark_families"] == 3
    assert summary["positive_hidden_benchmark_families_in_both_frameworks"] == 3
    assert summary["positive_hidden_framework_benchmark_cells"] == 6
    assert summary["hidden_framework_benchmark_cells"] == 6
    assert summary["negative_public_boundary_blocks"] == 1
    assert summary["cross_metric_effect_pooling_performed"] is False
    assert summary["formal_cross_benchmark_significance_test_performed"] is False

    rows = {row["benchmark_id"]: row for row in report["benchmark_rows"]}
    assert rows["fresh_gnw"]["metric"] == "held-out AUPRC"
    assert rows["glider_dynamics"]["metric"] == "mean NMSE improvement"
    assert (
        rows["hyperspectral_spatial_state"]["metric"]
        == "hidden balanced accuracy"
    )
    assert rows["moleculenet_similarity_state"]["stage"] == "public_gate_failed"
    assert not rows["moleculenet_similarity_state"][
        "all_observed_framework_effects_positive"
    ]
    assert report["paper_decision"]["bounded_startup_prior_story_ready"]
    assert not report["paper_decision"]["multi_round_efficiency_claim_ready"]
