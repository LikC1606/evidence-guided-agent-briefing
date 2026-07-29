from scripts.build_gnw_fresh_deepscientist_experiment import (
    ARMS,
    ARM_ORDERS,
    REPLICATE_IDS,
    rows,
)


def test_frozen_rows_cover_every_arm_once_per_replicate() -> None:
    frozen = rows()

    assert len(frozen) == 12
    for replicate_id in REPLICATE_IDS:
        selected = [row for row in frozen if row["replicate_id"] == replicate_id]
        selected.sort(key=lambda row: row["latin_position"])
        assert tuple(row["arm"] for row in selected) == ARM_ORDERS[replicate_id]
        assert set(row["arm"] for row in selected) == set(ARMS)
        assert all(row["rounds"] == 3 for row in selected)
