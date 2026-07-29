from scripts.build_cmapss_fd002_fixed_prior_replication import ARMS, ARM_ORDERS, _rows


def test_replication_rows_are_balanced_and_counterordered() -> None:
    rows = _rows()

    assert len(rows) == 8
    assert [row["order"] for row in rows] == list(range(1, 9))
    for replicate_id in (2, 3):
        selected = [row for row in rows if row["replicate_id"] == replicate_id]
        assert tuple(row["arm"] for row in selected) == ARM_ORDERS[replicate_id]
        assert {row["arm"] for row in selected} == set(ARMS)
        assert all(row["rounds"] == 2 for row in selected)


def test_replication_drops_weak_permuted_control() -> None:
    assert "PERMUTED_PRIOR" not in ARMS
