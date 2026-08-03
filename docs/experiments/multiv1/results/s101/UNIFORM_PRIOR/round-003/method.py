"""Controlled anonymous crystal-regression route: UNIFORM_PRIOR, round 3."""

from __future__ import annotations

import numpy as np
from sklearn.ensemble import ExtraTreesRegressor, RandomForestRegressor


RUN_SEED = 101
ROUND = 3
ROUTE = "uniform_ensemble"


def _species_value(site, name):
    try:
        value = getattr(site.specie, name)
        return float(value) if value is not None else 0.0
    except (AttributeError, TypeError, ValueError):
        return 0.0


def _base_features(structures):
    rows = []
    for structure in structures:
        sites = list(structure)
        zs = np.asarray([_species_value(site, "Z") for site in sites], dtype=float)
        masses = np.asarray([_species_value(site, "atomic_mass") for site in sites], dtype=float)
        electroneg = np.asarray([_species_value(site, "X") for site in sites], dtype=float)
        lattice = structure.lattice
        frac = np.asarray(structure.frac_coords, dtype=float)
        cart = np.asarray(structure.cart_coords, dtype=float)
        rows.append([
            float(len(structure)),
            float(structure.volume),
            float(structure.density),
            float(structure.composition.num_atoms),
            float(zs.mean()), float(zs.std()), float(zs.min()), float(zs.max()),
            float(masses.mean()), float(masses.std()),
            float(electroneg.mean()), float(electroneg.std()),
            *np.asarray(lattice.abc, dtype=float).tolist(),
            *np.asarray(lattice.angles, dtype=float).tolist(),
            *frac.std(axis=0).tolist(),
            *cart.std(axis=0).tolist(),
            float(structure.volume / max(len(structure), 1)),
        ])
    return np.asarray(rows, dtype=float)


def _distance_features(structures):
    rows = []
    for structure in structures:
        matrix = np.asarray(structure.distance_matrix, dtype=float)
        if len(structure) < 2:
            distances = np.asarray([0.0], dtype=float)
        else:
            distances = matrix[np.triu_indices(len(structure), k=1)]
            distances = distances[np.isfinite(distances)]
            distances = distances[distances > 1e-8]
            if not len(distances):
                distances = np.asarray([0.0], dtype=float)
        rows.append([
            float(distances.mean()), float(distances.std()),
            float(np.quantile(distances, 0.10)), float(np.quantile(distances, 0.25)),
            float(np.quantile(distances, 0.50)), float(np.quantile(distances, 0.75)),
            float(np.quantile(distances, 0.90)), float(distances.min()),
            float(distances.max()), float(1.0 / max(distances.mean(), 1e-6)),
        ])
    return np.asarray(rows, dtype=float)


def _local_features(structures):
    rows = []
    for structure in structures:
        matrix = np.asarray(structure.distance_matrix, dtype=float)
        zs = np.asarray([_species_value(site, "Z") for site in structure], dtype=float)
        nearest = []
        neighbor_z = []
        for index in range(len(structure)):
            distances = matrix[index].copy()
            distances[index] = np.inf
            order = int(np.argmin(distances))
            distance = float(distances[order])
            nearest.append(distance if np.isfinite(distance) else 0.0)
            neighbor_z.append(float(zs[order]) if np.isfinite(distance) else 0.0)
        nearest = np.asarray(nearest or [0.0], dtype=float)
        neighbor_z = np.asarray(neighbor_z or [0.0], dtype=float)
        rows.append([
            float(nearest.mean()), float(nearest.std()),
            float(nearest.min()), float(nearest.max()),
            float(neighbor_z.mean()), float(neighbor_z.std()),
            float(np.average(nearest, weights=np.maximum(zs, 1.0))) if len(zs) else 0.0,
        ])
    return np.asarray(rows, dtype=float)


def _matrix(structures, family):
    base = _base_features(structures)
    distances = _distance_features(structures)
    local = _local_features(structures)
    if family == "mass":
        return base
    if family == "geometry":
        return np.hstack([base, distances])
    if family == "coupling":
        return np.hstack([base, distances, local])
    raise ValueError(f"unknown feature family: {family}")


def _fit(train_x, train_y, test_x, seed, model_kind="extra", leaf=2):
    model_type = ExtraTreesRegressor if model_kind == "extra" else RandomForestRegressor
    model = model_type(
        n_estimators=128,
        min_samples_leaf=leaf,
        max_features=1.0,
        random_state=int(seed),
        n_jobs=-1,
    )
    model.fit(train_x, np.asarray(train_y, dtype=float))
    return model.predict(test_x)


def predict(train_structures, train_targets, test_structures, seed=0):
    effective_seed = int(seed) + RUN_SEED * 997 + ROUND * 1009
    if ROUTE == "mass":
        return _fit(_matrix(train_structures, "mass"), train_targets,
                    _matrix(test_structures, "mass"), effective_seed)
    if ROUTE == "geometry":
        return _fit(_matrix(train_structures, "geometry"), train_targets,
                    _matrix(test_structures, "geometry"), effective_seed)
    if ROUTE == "coupling":
        return _fit(_matrix(train_structures, "coupling"), train_targets,
                    _matrix(test_structures, "coupling"), effective_seed, leaf=3)
    if ROUTE == "uniform_geometry":
        return _fit(_matrix(train_structures, "geometry"), train_targets,
                    _matrix(test_structures, "geometry"), effective_seed + 17)
    if ROUTE == "uniform_ensemble":
        train_mass = _matrix(train_structures, "mass")
        test_mass = _matrix(test_structures, "mass")
        train_geo = _matrix(train_structures, "geometry")
        test_geo = _matrix(test_structures, "geometry")
        p_mass = _fit(train_mass, train_targets, test_mass, effective_seed)
        p_geo = _fit(train_geo, train_targets, test_geo, effective_seed + 1)
        return 0.5 * p_mass + 0.5 * p_geo
    if ROUTE == "multiv1_equal":
        train_mass = _matrix(train_structures, "mass")
        test_mass = _matrix(test_structures, "mass")
        train_geo = _matrix(train_structures, "geometry")
        test_geo = _matrix(test_structures, "geometry")
        train_local = _matrix(train_structures, "coupling")
        test_local = _matrix(test_structures, "coupling")
        predictions = [
            _fit(train_mass, train_targets, test_mass, effective_seed),
            _fit(train_geo, train_targets, test_geo, effective_seed + 1),
            _fit(train_local, train_targets, test_local, effective_seed + 2, leaf=3),
        ]
        return np.mean(predictions, axis=0)
    if ROUTE == "multiv1_geometry":
        train_geo = _matrix(train_structures, "geometry")
        test_geo = _matrix(test_structures, "geometry")
        train_local = _matrix(train_structures, "coupling")
        test_local = _matrix(test_structures, "coupling")
        p_geo = _fit(train_geo, train_targets, test_geo, effective_seed)
        p_local = _fit(train_local, train_targets, test_local, effective_seed + 1, leaf=3)
        return 0.4 * p_geo + 0.6 * p_local
    if ROUTE == "multiv1_balanced":
        train_mass = _matrix(train_structures, "mass")
        test_mass = _matrix(test_structures, "mass")
        train_geo = _matrix(train_structures, "geometry")
        test_geo = _matrix(test_structures, "geometry")
        train_local = _matrix(train_structures, "coupling")
        test_local = _matrix(test_structures, "coupling")
        p_mass = _fit(train_mass, train_targets, test_mass, effective_seed)
        p_geo = _fit(train_geo, train_targets, test_geo, effective_seed + 1)
        p_local = _fit(train_local, train_targets, test_local, effective_seed + 2, leaf=3)
        return 0.35 * p_mass + 0.30 * p_geo + 0.35 * p_local
    raise ValueError(f"unknown route: {ROUTE}")
