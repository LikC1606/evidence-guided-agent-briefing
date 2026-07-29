from __future__ import annotations

from collections import Counter

from scripts.freeze_priorbench_v1_campaign import (
    STRATUM_QUOTAS,
    _stratum_probability,
    select_crn_pairs,
)


def test_crn_pairs_fill_preregistered_strata_for_both_prior_directions() -> None:
    for task_id, probability in (
        ("priorbench-sequence-01-v1", 0.3),
        ("priorbench-rule-01-v1", 2 / 3),
    ):
        rows = select_crn_pairs(
            task_id=task_id,
            framework="autoresearch",
            literature_probability=probability,
        )
        assert Counter(str(row["stratum"]) for row in rows) == STRATUM_QUOTAS
        assert len({row["startup_seed"] for row in rows}) == 6
        for row in rows:
            draw = float(row["common_random_number"])
            assert row["literature_sampled_state"] == (
                "true" if draw < probability else "false"
            )
            assert row["uniform_sampled_state"] == (
                "true" if draw < 0.5 else "false"
            )
            if row["stratum"] == "discordant":
                assert row["literature_sampled_state"] != row["uniform_sampled_state"]


def test_natural_stratum_probabilities_sum_to_one() -> None:
    for probability in (0.3, 2 / 3):
        total = sum(
            _stratum_probability(stratum, probability)
            for stratum in STRATUM_QUOTAS
        )
        assert abs(total - 1.0) < 1e-12
