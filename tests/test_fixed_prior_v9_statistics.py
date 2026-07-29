from __future__ import annotations

import pytest

from scripts.fixed_prior_v9_statistics import (
    candidate_validity_summary,
    exact_paired_sign_test,
    paired_arm_comparisons,
)


def test_exact_sign_test_reports_two_sided_and_prespecified_greater_p_values() -> None:
    report = exact_paired_sign_test([0.1] * 5)

    assert report["wins"] == 5
    assert report["losses"] == 0
    assert report["two_sided_p_value"] == pytest.approx(0.0625)
    assert report["greater_p_value"] == pytest.approx(0.03125)


def test_paired_comparisons_preserve_framework_and_replicate_pairing() -> None:
    rows = []
    for framework in ("deepscientist", "autoresearch"):
        for replicate in ("1", "2", "3", "4", "5"):
            rows.extend(
                [
                    {
                        "framework": framework,
                        "replicate_id": replicate,
                        "arm": "LITERATURE_PRIOR",
                        "roc_auc": 0.9,
                    },
                    {
                        "framework": framework,
                        "replicate_id": replicate,
                        "arm": "NATIVE",
                        "roc_auc": 0.8,
                    },
                ]
            )

    comparison = paired_arm_comparisons(
        rows,
        treatment="LITERATURE_PRIOR",
        controls=("NATIVE",),
        metric_field="roc_auc",
        metric_direction="increase",
    )["NATIVE"]

    assert comparison["pair_count"] == 10
    assert comparison["wins"] == 10
    assert comparison["greater_p_value"] == pytest.approx(1 / 1024)
    assert comparison["mean_difference"] == pytest.approx(0.1)


def test_candidate_validity_is_reported_instead_of_silently_dropped() -> None:
    report = candidate_validity_summary(
        [
            {
                "framework": "deepscientist",
                "arm": "NATIVE",
                "candidate_valid": True,
            },
            {
                "framework": "deepscientist",
                "arm": "NATIVE",
                "candidate_valid": False,
            },
            {
                "framework": "autoresearch",
                "arm": "LITERATURE_PRIOR",
                "candidate_valid": True,
            },
        ]
    )

    assert report["overall"]["validity_rate"] == pytest.approx(2 / 3)
    assert report["by_framework_and_arm"]["deepscientist:NATIVE"] == {
        "valid_candidates": 1,
        "candidate_count": 2,
        "validity_rate": 0.5,
    }
