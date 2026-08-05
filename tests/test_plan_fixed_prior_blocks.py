from __future__ import annotations

from scripts.plan_fixed_prior_blocks import build_randomized_replicate_blocks


def test_randomized_blocks_are_complete_reproducible_and_not_model_seeds() -> None:
    arms = ["EVIDENCE_ONLY", "UNIFORM_PRIOR", "LITERATURE_PRIOR", "PERMUTED_PRIOR"]

    first = build_randomized_replicate_blocks(
        arms=arms,
        replicate_ids=["r01", "r02", "r03"],
        randomization_seed=20260722,
    )
    second = build_randomized_replicate_blocks(
        arms=arms,
        replicate_ids=["r01", "r02", "r03"],
        randomization_seed=20260722,
    )

    assert first == second
    assert len(first) == 12
    for replicate_id in ("r01", "r02", "r03"):
        block = [row for row in first if row["replicate_id"] == replicate_id]
        assert {row["arm"] for row in block} == set(arms)
        assert [row["block_position"] for row in block] == [1, 2, 3, 4]
        assert all(row["model_sampling_seed"] is None for row in block)
        assert all(row["block_id"] == replicate_id for row in block)
        assert all(row["paired_model_seeds"] is False for row in block)
        assert all(row["common_random_numbers"] is False for row in block)
    assert len({tuple(row["arm"] for row in first[index:index + 4]) for index in range(0, 12, 4)}) > 1
