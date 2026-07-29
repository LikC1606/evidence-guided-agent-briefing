from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from scripts.pmlb_mixed_structural import (
    build_anonymous_mixed_frames,
    diagnose_mixed_structure,
    normalize_mixed_features,
    structure_state,
)


FEATURE_TYPES = {
    "numeric_signal": "continuous",
    "ordered_signal": "ordinal",
    "category_signal": "categorical",
    "binary_signal": "binary",
}


def _mixed_frame(seed: int = 7, rows: int = 360) -> pd.DataFrame:
    generator = np.random.default_rng(seed)
    numeric = generator.normal(size=rows)
    ordered = generator.integers(0, 5, size=rows).astype(float)
    category = generator.choice(["a", "b", "c"], size=rows).astype(object)
    binary = generator.integers(0, 2, size=rows)
    target = ((numeric > 0) ^ (category == "a") ^ (binary == 1)).astype(int)
    frame = pd.DataFrame(
        {
            "numeric_signal": numeric,
            "ordered_signal": ordered,
            "category_signal": category,
            "binary_signal": binary,
            "target": target,
        }
    )
    frame.loc[0, "numeric_signal"] = np.nan
    frame.loc[1, "category_signal"] = None
    return frame


def test_normalization_preserves_ordered_values_and_explicit_missing_category() -> None:
    normalized = normalize_mixed_features(_mixed_frame(), FEATURE_TYPES)
    assert normalized["numeric_signal"].isna().sum() == 1
    assert "missing:" in set(normalized["category_signal"])
    assert normalized["ordered_signal"].dtype.kind == "f"


def test_mixed_structural_probe_is_deterministic_and_finite() -> None:
    frame = _mixed_frame()
    first = diagnose_mixed_structure(
        frame, FEATURE_TYPES, seeds=(101, 102), tree_count=30
    )
    second = diagnose_mixed_structure(
        frame, FEATURE_TYPES, seeds=(101, 102), tree_count=30
    )
    assert first == second
    assert first["P001"]["state"] in {"true", "false"}
    assert first["P002"]["state"] in {"true", "false"}
    for factor in ("P001", "P002"):
        assert np.isfinite(first[factor]["gain_mean"])
        assert first[factor]["gain_threshold"] == 0.01


def test_structure_state_has_exact_frozen_boundary() -> None:
    assert structure_state(0.009999999) == "false"
    assert structure_state(0.01) == "true"


def test_anonymous_mixed_frames_are_disjoint_deterministic_and_owner_mapped() -> None:
    frame = _mixed_frame(rows=400)
    first = build_anonymous_mixed_frames(
        frame, FEATURE_TYPES, task_id="mixed-task"
    )
    second = build_anonymous_mixed_frames(
        frame, FEATURE_TYPES, task_id="mixed-task"
    )
    for left, right in zip(first[:3], second[:3], strict=True):
        pd.testing.assert_frame_equal(left, right)
    train, public, hidden, identity = first
    assert (len(train), len(public), len(hidden)) == (96, 128, 176)
    assert not set(FEATURE_TYPES) & set(train.columns)
    assert set(identity["features"]) == {
        column for column in train if column.startswith("f")
    }
    split_indices = [
        set(identity["split_source_indices"][split])
        for split in ("train", "public", "hidden")
    ]
    assert not split_indices[0] & split_indices[1]
    assert not split_indices[0] & split_indices[2]
    assert not split_indices[1] & split_indices[2]
    categorical_rows = [
        row
        for row in identity["features"].values()
        if row["feature_type"] == "categorical"
    ]
    assert categorical_rows and "missing:" in categorical_rows[0]["category_mapping"]


def test_mixed_frames_reject_metadata_column_mismatch() -> None:
    with pytest.raises(ValueError, match="metadata feature names differ"):
        normalize_mixed_features(_mixed_frame(), {"wrong": "continuous"})


def test_prospective_split_can_preserve_n96_on_small_targets() -> None:
    train, public, hidden, identity = build_anonymous_mixed_frames(
        _mixed_frame(rows=155),
        FEATURE_TYPES,
        task_id="small-prospective-task",
        public_rows=32,
        minimum_hidden_rows=20,
    )

    assert (len(train), len(public), len(hidden)) == (96, 32, 27)
    assert identity["split_rule"] == {
        "train_rows": 96,
        "public_rows": 32,
        "minimum_hidden_rows": 20,
    }
