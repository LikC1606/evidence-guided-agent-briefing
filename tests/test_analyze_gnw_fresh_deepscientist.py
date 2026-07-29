from __future__ import annotations

import pytest

import scripts.analyze_gnw_fresh_deepscientist as analysis


def _cells() -> list[dict[str, object]]:
    cells: list[dict[str, object]] = []
    for replicate in analysis.REPLICATE_IDS:
        for arm in analysis.ARMS:
            candidate = 0.10
            area = 0.01
            if arm == "UNIFORM_PRIOR":
                candidate = 0.20
                area = 0.04
            if arm == "LITERATURE_PRIOR":
                candidate = 0.20 + 0.01 * replicate
                area = 0.05 + 0.01 * replicate
            cells.append(
                {
                    "replicate_id": replicate,
                    "arm": arm,
                    "rounds": [{"candidate_auprc": candidate}],
                    "normalized_best_so_far_area": area,
                }
            )
    return cells


def test_normalized_area_uses_frozen_baseline_and_best_so_far() -> None:
    result = analysis._normalized_best_so_far_area([0.2, 0.1, 0.4], 0.1)

    assert result == pytest.approx(((0.2 - 0.1) + (0.2 - 0.1) + (0.4 - 0.1)) / 2.7)


def test_paired_summary_uses_raw_round_one_candidate_metric() -> None:
    result = analysis._paired_summary(_cells())

    assert result["literature_wins"] == 3
    assert result["mean_literature_minus_uniform_round_1_auprc"] == pytest.approx(0.02)
    assert result["mean_literature_minus_uniform_normalized_area"] == pytest.approx(
        0.03
    )


def test_paired_summary_does_not_impute_an_invalid_candidate() -> None:
    cells = _cells()
    literature = next(
        cell
        for cell in cells
        if cell["replicate_id"] == 1 and cell["arm"] == "LITERATURE_PRIOR"
    )
    literature["rounds"][0]["candidate_auprc"] = None

    result = analysis._paired_summary(cells)

    assert result["primary_endpoint_complete"] is False
    assert result["mean_literature_minus_uniform_round_1_auprc"] is None
    assert result["pairs"][0]["winner"] == "INVALID"


def test_gate_requires_mapping_review_and_execution_integrity() -> None:
    paired = {
        "mean_literature_minus_uniform_round_1_auprc": 0.02,
        "literature_wins": 2,
    }
    gate = analysis._gate(
        paired=paired,
        all_candidates_valid=True,
        all_traces_valid=True,
        factor_use_count=2,
        mapping_review_passed=False,
        execution_integrity_passed=True,
    )

    assert (
        gate["checks"]["all_used_factor_hypotheses_pass_exact_mapping_review"] is False
    )
    assert gate["passed"] is False

    passed = analysis._gate(
        paired=paired,
        all_candidates_valid=True,
        all_traces_valid=True,
        factor_use_count=2,
        mapping_review_passed=True,
        execution_integrity_passed=True,
    )
    assert passed["passed"] is True
