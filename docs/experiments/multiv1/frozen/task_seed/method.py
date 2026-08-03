"""Deterministic starter model for anonymous crystal regression."""

from __future__ import annotations

import numpy as np
from sklearn.ensemble import ExtraTreesRegressor


def _features(structures):
    rows = []
    for structure in structures:
        composition = structure.composition
        zs = np.array([site.specie.Z for site in structure], dtype=float)
        rows.append([
            float(len(structure)),
            float(structure.volume),
            float(structure.density),
            float(composition.num_atoms),
            float(zs.mean()),
            float(zs.std()),
            float(zs.min()),
            float(zs.max()),
        ])
    return np.asarray(rows, dtype=float)


def predict(train_structures, train_targets, test_structures, seed=0):
    model = ExtraTreesRegressor(
        n_estimators=256,
        min_samples_leaf=2,
        max_features=1.0,
        random_state=seed,
        n_jobs=-1,
    )
    model.fit(_features(train_structures), np.asarray(train_targets, dtype=float))
    return model.predict(_features(test_structures))
