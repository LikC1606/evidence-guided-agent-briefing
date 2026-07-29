from __future__ import annotations

from collections import Counter

from scripts.run_pmlb_ordered_shape_v14_deepscientist_pilot import (
    FRAMEWORK,
    select_deepscientist_crn_replicates,
)


def test_deepscientist_crn_freeze_is_deterministic_and_stratified() -> None:
    first, scanned = select_deepscientist_crn_replicates(
        task_id="anon-vector-e-v0", literature_probability=27 / 34
    )
    second, second_scanned = select_deepscientist_crn_replicates(
        task_id="anon-vector-e-v0", literature_probability=27 / 34
    )

    assert first == second
    assert scanned == second_scanned
    assert len(first) == 6
    assert {row["framework"] for row in first} == {FRAMEWORK}
    assert Counter(row["stratum"] for row in first) == {
        "shared_true": 3,
        "literature_only_true": 2,
        "shared_false": 1,
    }
    assert scanned == max(int(row["replicate_id"]) for row in first)
