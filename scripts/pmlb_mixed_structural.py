#!/usr/bin/env python3
"""Shared mixed-feature transforms and structural probes for PMLB replication."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Iterable

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder, StandardScaler


NAMESPACE = "pmlb-mixed-structural-20260728"
TRAIN_ROWS = 96
PUBLIC_ROWS = 128
TEST_ROWS = 1024
DIAGNOSTIC_SEEDS = tuple(202607280 + index for index in range(5))
GAIN_THRESHOLD = 0.01
TREE_COUNT = 400
CATEGORICAL_TYPES = frozenset({"binary", "categorical", "nominal"})
ORDERED_TYPES = frozenset({"continuous", "ordinal"})
P001_DIAGNOSTIC_CONTRACT = "mixed_n96_additive_vs_bounded_joint_v1"
P002_DIAGNOSTIC_CONTRACT = "mixed_n96_tree_depth2_vs_depth3_crn_v1"


def _seed(*parts: str) -> int:
    digest = hashlib.sha256("|".join(parts).encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") % (2**31)


def _ordered_values(series: pd.Series) -> list[Any]:
    values = series.drop_duplicates().tolist()
    return sorted(values, key=lambda value: (type(value).__name__, repr(value)))


def _category_token(value: Any) -> str:
    if pd.isna(value):
        return "missing:"
    value_type = type(value)
    return f"{value_type.__module__}.{value_type.__qualname__}:{value!r}"


def _validate_feature_types(
    frame: pd.DataFrame, feature_types: dict[str, str]
) -> list[str]:
    if "target" not in frame:
        raise ValueError("mixed PMLB frame requires target")
    feature_names = [str(column) for column in frame if column != "target"]
    if set(feature_names) != set(feature_types):
        raise ValueError("mixed PMLB metadata feature names differ from data columns")
    unknown = sorted(
        set(feature_types.values()) - CATEGORICAL_TYPES - ORDERED_TYPES
    )
    if unknown:
        raise ValueError(f"unsupported mixed PMLB feature types: {unknown}")
    return feature_names


def _encode_binary_target(series: pd.Series) -> np.ndarray:
    if series.isna().any():
        raise ValueError("mixed PMLB target labels must be complete")
    labels = _ordered_values(series)
    if len(labels) != 2:
        raise ValueError("mixed PMLB target must be binary")
    return series.map({value: index for index, value in enumerate(labels)}).to_numpy(
        dtype=int
    )


def normalize_mixed_features(
    frame: pd.DataFrame, feature_types: dict[str, str]
) -> pd.DataFrame:
    """Represent categories explicitly and preserve ordered numeric values."""
    feature_names = _validate_feature_types(frame, feature_types)
    normalized = pd.DataFrame(index=frame.index)
    for name in feature_names:
        if feature_types[name] in CATEGORICAL_TYPES:
            normalized[name] = frame[name].map(_category_token)
            continue
        numeric = pd.to_numeric(frame[name], errors="coerce")
        invalid = frame[name].notna() & numeric.isna()
        if invalid.any():
            raise ValueError(f"ordered feature contains non-numeric values: {name}")
        finite = numeric.dropna().to_numpy(dtype=float)
        if finite.size and not np.isfinite(finite).all():
            raise ValueError(f"ordered feature contains infinite values: {name}")
        normalized[name] = numeric.astype(float)
    return normalized


def build_probe_preprocessor(feature_types: dict[str, str]) -> ColumnTransformer:
    categorical = sorted(
        name for name, value in feature_types.items() if value in CATEGORICAL_TYPES
    )
    ordered = sorted(
        name for name, value in feature_types.items() if value in ORDERED_TYPES
    )
    transformers = []
    if ordered:
        transformers.append(
            (
                "ordered",
                make_pipeline(
                    SimpleImputer(strategy="median", add_indicator=True),
                    StandardScaler(),
                ),
                ordered,
            )
        )
    if categorical:
        transformers.append(
            (
                "categorical",
                OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                categorical,
            )
        )
    return ColumnTransformer(transformers=transformers, remainder="drop")


def structure_state(gain: float, *, threshold: float = GAIN_THRESHOLD) -> str:
    return "true" if float(gain) >= threshold else "false"


def _tree_model(*, depth: int, seed: int, tree_count: int) -> ExtraTreesClassifier:
    return ExtraTreesClassifier(
        n_estimators=tree_count,
        max_depth=depth,
        min_samples_leaf=2,
        max_features=1.0,
        class_weight="balanced",
        random_state=seed,
        n_jobs=-1,
    )


def diagnose_mixed_structure(
    frame: pd.DataFrame,
    feature_types: dict[str, str],
    *,
    seeds: Iterable[int] = DIAGNOSTIC_SEEDS,
    tree_count: int = TREE_COUNT,
) -> dict[str, Any]:
    """Measure additive, joint, pairwise, and depth-three recoverability."""
    features = normalize_mixed_features(frame, feature_types)
    target = _encode_binary_target(frame["target"])
    seed_values = tuple(int(seed) for seed in seeds)
    if not seed_values or tree_count < 1:
        raise ValueError("mixed structural probe requires seeds and trees")
    if len(frame) < TRAIN_ROWS + 32:
        raise ValueError("mixed structural probe requires at least 128 rows")

    additive_values: list[float] = []
    joint_values: list[float] = []
    depth2_values: list[float] = []
    depth3_values: list[float] = []
    encoded_dimensions: list[int] = []
    for replicate, seed in enumerate(seed_values):
        train_index, test_index = train_test_split(
            np.arange(len(frame)),
            train_size=TRAIN_ROWS,
            test_size=min(TEST_ROWS, len(frame) - TRAIN_ROWS),
            stratify=target,
            random_state=seed,
        )
        preprocessor = build_probe_preprocessor(feature_types)
        train = preprocessor.fit_transform(features.iloc[train_index])
        test = preprocessor.transform(features.iloc[test_index])
        encoded_dimensions.append(int(train.shape[1]))

        additive = LogisticRegression(
            C=1.0,
            max_iter=5000,
            random_state=0,
        )
        joint = _tree_model(depth=6, seed=replicate, tree_count=tree_count)
        depth2 = _tree_model(depth=2, seed=replicate, tree_count=tree_count)
        depth3 = _tree_model(depth=3, seed=replicate, tree_count=tree_count)
        models = (additive, joint, depth2, depth3)
        values = (additive_values, joint_values, depth2_values, depth3_values)
        for model, destination in zip(models, values, strict=True):
            model.fit(train, target[train_index])
            destination.append(
                float(
                    roc_auc_score(
                        target[test_index], model.predict_proba(test)[:, 1]
                    )
                )
            )

    p001_gains = [
        joint - additive
        for additive, joint in zip(additive_values, joint_values, strict=True)
    ]
    p002_gains = [
        depth3 - depth2
        for depth2, depth3 in zip(depth2_values, depth3_values, strict=True)
    ]

    def summarize(values: list[float]) -> float:
        return round(float(np.mean(values)), 12)

    p001_gain = summarize(p001_gains)
    p002_gain = summarize(p002_gains)
    return {
        "train_rows": TRAIN_ROWS,
        "test_rows_maximum": TEST_ROWS,
        "replicate_seeds": list(seed_values),
        "tree_count": tree_count,
        "encoded_feature_dimensions": encoded_dimensions,
        "P001": {
            "diagnostic_contract": P001_DIAGNOSTIC_CONTRACT,
            "additive_auc_mean": summarize(additive_values),
            "joint_auc_mean": summarize(joint_values),
            "gain_mean": p001_gain,
            "gain_standard_deviation": round(
                float(np.std(p001_gains, ddof=1)) if len(p001_gains) > 1 else 0.0,
                12,
            ),
            "gain_threshold": GAIN_THRESHOLD,
            "state": structure_state(p001_gain),
        },
        "P002": {
            "diagnostic_contract": P002_DIAGNOSTIC_CONTRACT,
            "depth2_auc_mean": summarize(depth2_values),
            "depth3_auc_mean": summarize(depth3_values),
            "gain_mean": p002_gain,
            "gain_standard_deviation": round(
                float(np.std(p002_gains, ddof=1)) if len(p002_gains) > 1 else 0.0,
                12,
            ),
            "gain_threshold": GAIN_THRESHOLD,
            "state": structure_state(p002_gain),
        },
    }


def build_anonymous_mixed_frames(
    frame: pd.DataFrame,
    feature_types: dict[str, str],
    *,
    task_id: str,
    train_rows: int = TRAIN_ROWS,
    public_rows: int = PUBLIC_ROWS,
    minimum_hidden_rows: int = 32,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict[str, Any]]:
    """Create deterministic anonymous mixed train/public/hidden task frames."""
    feature_names = _validate_feature_types(frame, feature_types)
    target = _encode_binary_target(frame["target"])
    if train_rows < 2 or public_rows < 2 or minimum_hidden_rows < 2:
        raise ValueError("mixed PMLB split sizes must be at least two")
    if len(frame) < train_rows + public_rows + minimum_hidden_rows:
        raise ValueError("mixed PMLB target does not have enough disjoint rows")
    indices = np.arange(len(frame))
    train_indices, remainder = train_test_split(
        indices,
        train_size=train_rows,
        stratify=target,
        random_state=_seed(NAMESPACE, task_id, "train-split"),
    )
    public_indices, hidden_indices = train_test_split(
        remainder,
        train_size=public_rows,
        stratify=target[remainder],
        random_state=_seed(NAMESPACE, task_id, "public-split"),
    )
    target_flip = _seed(NAMESPACE, task_id, "target-code") % 2
    encoded_target = target ^ target_flip

    generator = np.random.default_rng(_seed(NAMESPACE, task_id, "features"))
    source_order = [
        feature_names[index] for index in generator.permutation(len(feature_names))
    ]
    encoded = pd.DataFrame(index=frame.index)
    identity_features: dict[str, dict[str, Any]] = {}
    for output_index, source_name in enumerate(source_order):
        output_name = f"f{output_index:03d}"
        feature_type = feature_types[source_name]
        if feature_type in CATEGORICAL_TYPES:
            tokens = frame[source_name].map(_category_token)
            values = _ordered_values(tokens)
            codes = generator.permutation(len(values)).tolist()
            mapping = {
                value: int(code) for value, code in zip(values, codes, strict=True)
            }
            encoded[output_name] = tokens.map(mapping).astype(int)
            identity_features[output_name] = {
                "source_name": source_name,
                "feature_type": feature_type,
                "category_mapping": mapping,
            }
            continue

        numeric = pd.to_numeric(frame[source_name], errors="coerce").astype(float)
        invalid = frame[source_name].notna() & numeric.isna()
        if invalid.any():
            raise ValueError(f"ordered feature contains non-numeric values: {source_name}")
        train_values = numeric.iloc[train_indices]
        center = float(train_values.median())
        spread = float(train_values.std(ddof=0))
        if not np.isfinite(center):
            center = 0.0
        if not np.isfinite(spread) or spread <= 0.0:
            spread = 1.0
        sign = -1.0 if int(generator.integers(0, 2)) else 1.0
        shift = float(generator.uniform(-0.5, 0.5))
        encoded[output_name] = sign * ((numeric - center) / spread) + shift
        identity_features[output_name] = {
            "source_name": source_name,
            "feature_type": feature_type,
            "train_center": center,
            "train_scale": spread,
            "sign": sign,
            "shift": shift,
        }

    def project(split: str, split_indices: np.ndarray) -> pd.DataFrame:
        projected = encoded.iloc[split_indices].reset_index(drop=True)
        prefix = {"train": "tr", "public": "pu", "hidden": "hi"}[split]
        projected.insert(
            0,
            "row_id",
            [f"{prefix}{index:06d}" for index in range(len(split_indices))],
        )
        projected["target"] = encoded_target[split_indices]
        return projected

    identity = {
        "features": identity_features,
        "target_flip": target_flip,
        "split_rule": {
            "train_rows": train_rows,
            "public_rows": public_rows,
            "minimum_hidden_rows": minimum_hidden_rows,
        },
        "split_source_indices": {
            "train": [int(value) for value in train_indices],
            "public": [int(value) for value in public_indices],
            "hidden": [int(value) for value in hidden_indices],
        },
    }
    return (
        project("train", train_indices),
        project("public", public_indices),
        project("hidden", hidden_indices),
        identity,
    )
