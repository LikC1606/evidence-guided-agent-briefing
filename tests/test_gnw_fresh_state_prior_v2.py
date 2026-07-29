from __future__ import annotations

import pytest

from scripts.analyze_gnw_fresh_state_deepscientist import _gate, weighted_effect
from scripts.audit_gnw_fresh_state_deepscientist_erratum import (
    KNOWN_ANALYZER_ERRORS,
    narrow_erratum_applicable,
)
from scripts.build_gnw_fresh_prior import TASK_ID
from scripts.run_gnw_fresh_state_deepscientist import (
    STRATUM_QUOTAS,
    select_crn_replicates,
    stratum_probabilities,
)


LITERATURE_PROBABILITY = 0.923076923077


def test_crn_selection_is_deterministic_and_fills_predeclared_strata() -> None:
    rows, maximum_scanned = select_crn_replicates(
        task_id=TASK_ID, literature_probability=LITERATURE_PROBABILITY
    )

    assert maximum_scanned == 8
    assert [row["replicate_id"] for row in rows] == [1, 2, 4, 5, 6, 8]
    assert {
        stratum: sum(row["stratum"] == stratum for row in rows)
        for stratum in STRATUM_QUOTAS
    } == STRATUM_QUOTAS


def test_natural_stratum_weighted_effect_uses_predeclared_probabilities() -> None:
    pairs = []
    values = {
        "shared_true": [0.01, 0.01, 0.01],
        "literature_only_true": [0.10, 0.10],
        "shared_false": [-0.02],
    }
    for stratum, deltas in values.items():
        for delta in deltas:
            pairs.append({"stratum": stratum, "delta": delta})

    means, estimate = weighted_effect(
        pairs,
        stratum_probabilities(LITERATURE_PROBABILITY),
        key="delta",
    )

    assert means == {
        "shared_true": pytest.approx(0.01),
        "literature_only_true": pytest.approx(0.10),
        "shared_false": pytest.approx(-0.02),
    }
    assert estimate == pytest.approx(
        0.5 * 0.01
        + (LITERATURE_PROBABILITY - 0.5) * 0.10
        + (1.0 - LITERATURE_PROBABILITY) * -0.02
    )


def test_public_gate_requires_effect_reliability_and_audit_integrity() -> None:
    passed = _gate(
        weighted_utility_delta=0.01,
        discordant_utility_delta=0.02,
        literature_invalid_or_failed=1,
        uniform_invalid_or_failed=1,
        all_audits_passed=True,
    )
    failed = _gate(
        weighted_utility_delta=0.01,
        discordant_utility_delta=0.02,
        literature_invalid_or_failed=2,
        uniform_invalid_or_failed=1,
        all_audits_passed=True,
    )

    assert passed["passed"] is True
    assert failed["passed"] is False


def test_erratum_is_limited_to_the_known_state_card_validator_mismatch() -> None:
    expected = [
        {
            "trace_errors": sorted(KNOWN_ANALYZER_ERRORS),
            "execution_audit_passed": True,
        }
    ]
    unexpected = [
        {
            "trace_errors": ["citation mismatch"],
            "execution_audit_passed": True,
        }
    ]

    assert narrow_erratum_applicable(expected) is True
    assert narrow_erratum_applicable(unexpected) is False
