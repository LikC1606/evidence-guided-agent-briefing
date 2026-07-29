from __future__ import annotations

import scripts.analyze_matbench_phonons_anonymous_development as analysis


def test_paired_summary_uses_lower_mae_as_a_literature_win() -> None:
    result = analysis._paired_summary(
        {
            "UNIFORM_PRIOR": {101: 2.0, 202: 2.0, 303: 2.0},
            "LITERATURE_PRIOR": {101: 1.0, 202: 3.0, 303: 2.0},
        }
    )

    assert result["literature_wins"] == 1
    assert result["uniform_wins"] == 1
    assert result["ties"] == 1
    assert result["mean_literature_minus_uniform_mae"] == 0.0


def test_missing_candidate_metric_is_not_coerced_to_zero() -> None:
    assert analysis._finite(None) is False
    assert analysis._validation_payload({"stdout": ""}) is None
    assert analysis._submission_valid(None) is False


def test_gate_requires_no_disqualifying_integrity_failure() -> None:
    gate = analysis._decision_gate(
        arm_summary={
            "UNIFORM_PRIOR": {"mean_final_mae": 10.0},
            "LITERATURE_PRIOR": {"mean_final_mae": 9.0},
        },
        paired={"literature_wins": 2},
        baseline_mae=11.0,
        accepted_literature_mass_implementations=1,
        execution_integrity={"gate_clean_execution": False},
    )

    assert gate["checks"]["no_disqualifying_integrity_failure"] is False
    assert gate["passed"] is False


def test_mechanism_tags_detect_mass_and_local_geometry() -> None:
    tags = analysis._mechanism_tags(
        "composition-weighted atomic-mass moments",
        "periodic nearest-neighbor coordination shells",
    )

    assert "mass_sensitive" in tags
    assert "local_structure" in tags
    assert "periodic_pair_geometry" in tags
