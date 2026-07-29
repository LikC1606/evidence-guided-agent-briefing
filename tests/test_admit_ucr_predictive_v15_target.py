from __future__ import annotations

import pandas as pd
import pytest

from scripts.admit_ucr_predictive_v15_target import exact_feature_overlap


def test_exact_feature_overlap_ignores_row_ids_and_labels() -> None:
    train = pd.DataFrame(
        {
            "row_id": ["tr0", "tr1"],
            "f000": [1.0, 2.0],
            "f001": [3.0, 4.0],
            "target": [0, 1],
        }
    )
    validation = pd.DataFrame(
        {
            "row_id": ["pu0", "pu1"],
            "f000": [1.0, 9.0],
            "f001": [3.0, 9.0],
        }
    )
    assert exact_feature_overlap(train, validation) == pytest.approx(0.5)
