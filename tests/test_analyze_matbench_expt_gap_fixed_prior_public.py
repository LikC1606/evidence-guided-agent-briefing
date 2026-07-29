from __future__ import annotations

import pytest

from scripts.analyze_matbench_steels_fixed_prior_public import _expected_public_rows


def test_public_row_count_comes_from_frozen_manifest() -> None:
    assert _expected_public_rows({"public_row_count": 921}) == 921
    assert _expected_public_rows({}, legacy_default=62) == 62


@pytest.mark.parametrize("value", [None, True, 0, -1, 921.0, "921"])
def test_public_row_count_rejects_unfrozen_or_invalid_values(value: object) -> None:
    with pytest.raises(ValueError, match="positive public_row_count"):
        _expected_public_rows({"public_row_count": value})
