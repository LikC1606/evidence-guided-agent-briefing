from __future__ import annotations

from pathlib import Path

import numpy as np

from scripts.build_pmlb_ordered_shape_prior import _load_ts, _ordered_features


def test_loads_equal_length_univariate_ts(tmp_path: Path) -> None:
    source = tmp_path / "tiny.ts"
    source.write_text(
        "@problemName tiny\n"
        "@timeStamps false\n"
        "@univariate true\n"
        "@equalLength true\n"
        "@classLabel true a b\n"
        "@data\n"
        "0,1,2,3,4,5,6,7,8,9:a\n"
        "9,8,7,6,5,4,3,2,1,0:b\n",
        encoding="utf-8",
    )

    values, labels, metadata = _load_ts(source)

    assert values.shape == (2, 10)
    assert labels == ["a", "b"]
    assert metadata["problemname"] == "tiny"


def test_ordered_features_are_translation_invariant() -> None:
    values = np.asarray(
        [
            np.linspace(0.0, 1.0, 20),
            np.concatenate((np.zeros(10), np.ones(10))),
        ]
    )

    first = _ordered_features(values)
    shifted = _ordered_features(values + np.asarray([[5.0], [-3.0]]))

    np.testing.assert_allclose(first, shifted, atol=1e-12)
    assert first.shape == (2, 38)
