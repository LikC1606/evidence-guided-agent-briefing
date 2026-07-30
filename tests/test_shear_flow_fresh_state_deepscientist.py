from __future__ import annotations

import pytest

from scripts.analyze_shear_flow_fresh_state_deepscientist import (
    _gate,
    weighted_effect,
)
from scripts.build_shear_flow_fresh_state_prior import (
    EXPECTED_LITERATURE_PROBABILITY,
    TASK_ID,
)
from scripts.run_shear_flow_fresh_state_deepscientist import (
    STRATUM_QUOTAS,
    select_crn_replicates,
    stratum_probabilities,
)


def test_crn_selection_is_deterministic_and_fills_frozen_strata() -> None:
    rows, maximum_scanned = select_crn_replicates(
        task_id=TASK_ID,
        literature_probability=EXPECTED_LITERATURE_PROBABILITY,
    )

    assert maximum_scanned == 7
    assert [row["replicate_id"] for row in rows] == [1, 2, 3, 4, 6, 7]
    assert {
        stratum: sum(row["stratum"] == stratum for row in rows)
        for stratum in STRATUM_QUOTAS
    } == STRATUM_QUOTAS


def test_nmse_improvement_estimator_uses_natural_stratum_weights() -> None:
    pairs = []
    values = {
        "shared_true": [1.0, 1.0, 1.0],
        "literature_only_true": [10.0, 10.0],
        "shared_false": [-2.0],
    }
    for stratum, improvements in values.items():
        for improvement in improvements:
            pairs.append({"stratum": stratum, "improvement": improvement})

    means, estimate = weighted_effect(
        pairs,
        stratum_probabilities(EXPECTED_LITERATURE_PROBABILITY),
        key="improvement",
    )

    assert means == {
        "shared_true": pytest.approx(1.0),
        "literature_only_true": pytest.approx(10.0),
        "shared_false": pytest.approx(-2.0),
    }
    assert estimate == pytest.approx(
        0.5 * 1.0
        + (EXPECTED_LITERATURE_PROBABILITY - 0.5) * 10.0
        + (1.0 - EXPECTED_LITERATURE_PROBABILITY) * -2.0
    )


def test_public_gate_requires_positive_nmse_improvement_and_clean_audits() -> None:
    passed = _gate(
        weighted_nmse_improvement=1.0,
        discordant_nmse_improvement=2.0,
        literature_invalid_or_failed=1,
        uniform_invalid_or_failed=1,
        all_audits_passed=True,
    )
    failed = _gate(
        weighted_nmse_improvement=1.0,
        discordant_nmse_improvement=-0.1,
        literature_invalid_or_failed=1,
        uniform_invalid_or_failed=1,
        all_audits_passed=True,
    )

    assert passed["passed"] is True
    assert failed["passed"] is False
