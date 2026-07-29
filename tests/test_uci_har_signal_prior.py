from __future__ import annotations

import numpy as np
import pytest

from scripts.build_uci_har_signal_prior import signal_dynamics_features


def test_signal_dynamics_features_are_finite_and_fixed_width() -> None:
    rows = np.vstack(
        (
            np.sin(np.linspace(0.0, 4.0 * np.pi, 128)),
            np.cos(np.linspace(0.0, 8.0 * np.pi, 128)),
            np.linspace(-1.0, 1.0, 128),
        )
    )

    features = signal_dynamics_features(rows)

    assert features.shape == (3, 41)
    assert np.isfinite(features).all()
    assert not np.allclose(features[0], features[1])


def test_signal_dynamics_features_require_ordered_samples() -> None:
    with pytest.raises(ValueError, match="at least 16"):
        signal_dynamics_features(np.ones((2, 8)))
