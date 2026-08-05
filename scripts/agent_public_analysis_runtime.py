#!/usr/bin/env python3
"""Task-agnostic helpers for one bounded public-data analysis command."""

from __future__ import annotations

import hashlib
import ast
import json
import math
import platform
import sys
from pathlib import Path
from typing import Any, Iterable

import numpy as np


RUNTIME_CONTRACT = "egab.public_analysis_runtime.v1"
METHOD_CANDIDATE_CONTRACT = "egab.analysis_method_candidate.v2"
METHOD_CANDIDATE_PREFIX = "EGAB_METHOD_CANDIDATE_JSON="
VALIDATION_KINDS = {
    "heldout",
    "support_edge",
    "cross_validation",
    "leave_one_out",
    "bootstrap_oob",
    "information_criterion",
}
PRIOR_TEST_OUTCOMES = {"supports", "rejects", "inconclusive", "not_available"}


def _public_path(path: str | Path, *, suffix: str) -> Path:
    root = Path.cwd().resolve()
    candidate = (root / Path(path)).resolve()
    try:
        relative = candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("public input must remain inside the round workspace") from exc
    blocked = {".ds", "owner", "owner_eval", "hidden"}
    if any(part.lower() in blocked for part in relative.parts):
        raise ValueError("owner, hidden, and framework-runtime paths are forbidden")
    if candidate.suffix.lower() != suffix:
        raise ValueError(f"expected a {suffix} public input")
    if not candidate.is_file():
        raise FileNotFoundError(candidate)
    return candidate


def sha256_file(path: str | Path) -> str:
    candidate = (Path.cwd() / Path(path)).resolve()
    root = Path.cwd().resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("hashed file must remain inside the round workspace") from exc
    return hashlib.sha256(candidate.read_bytes()).hexdigest()


def load_json(path: str | Path) -> Any:
    candidate = _public_path(path, suffix=".json")
    return json.loads(candidate.read_text(encoding="utf-8"))


def load_npz(path: str | Path) -> dict[str, np.ndarray]:
    candidate = _public_path(path, suffix=".npz")
    with np.load(candidate, allow_pickle=False) as archive:
        return {name: np.asarray(archive[name]).copy() for name in archive.files}


def array_span(values: Any, axis: int | tuple[int, ...] | None = None) -> Any:
    """NumPy-2-compatible range helper."""
    return np.ptp(np.asarray(values), axis=axis)


def array_summary(values: Any) -> dict[str, Any]:
    array = np.asarray(values)
    report: dict[str, Any] = {
        "shape": list(array.shape),
        "dtype": str(array.dtype),
        "size": int(array.size),
    }
    if array.size == 0 or not (
        np.issubdtype(array.dtype, np.number)
        or np.issubdtype(array.dtype, np.bool_)
    ):
        return report
    numeric = array.astype(float, copy=False)
    finite = numeric[np.isfinite(numeric)]
    report["finite_count"] = int(finite.size)
    if finite.size:
        report.update(
            {
                "min": float(np.min(finite)),
                "max": float(np.max(finite)),
                "mean": float(np.mean(finite)),
                "std": float(np.std(finite)),
                "ptp": float(np.ptp(finite)),
            }
        )
    return report


def runtime_report(details: dict[str, Any] | None = None) -> dict[str, Any]:
    try:
        import scipy

        scipy_version: str | None = scipy.__version__
    except ImportError:
        scipy_version = None
    report = {
        "contract_version": RUNTIME_CONTRACT,
        "python": platform.python_version(),
        "python_executable": sys.executable,
        "numpy": np.__version__,
        "scipy": scipy_version,
    }
    if details is not None:
        if not isinstance(details, dict):
            raise TypeError("runtime_report details must be a dictionary")
        report["analysis"] = details
    return report


def emit_method_candidate(
    method_source: str,
    candidate_metric: float | None = None,
    reference_metric: float | None = None,
    prior_test_outcome: str | None = None,
    *,
    validation_kind: str = "cross_validation",
    public_generalization_metric: float | None = None,
    matched_reference_metric: float | None = None,
    # Accepted for compatibility with the verbose v1 API. The v2 binding derives
    # duplicated hypothesis metadata from the submitted audit artifact.
    hypothesis_id: str | None = None,
    metric_key: str | None = None,
    metric_direction: str | None = None,
    parameter_source: str | None = None,
    prior_property_id: str | None = None,
) -> dict[str, Any]:
    """Bind public validation to source with a small, agent-friendly API."""
    if not isinstance(method_source, str) or not method_source.strip():
        raise ValueError("method_source must be non-empty")
    if len(method_source.encode("utf-8")) > 64 * 1024:
        raise ValueError("method_source exceeds the bounded analysis contract")
    ast.parse(method_source)
    if validation_kind not in VALIDATION_KINDS:
        raise ValueError("validation_kind must estimate public generalization")
    if candidate_metric is not None and public_generalization_metric is not None:
        raise ValueError("candidate metric was supplied twice")
    if reference_metric is not None and matched_reference_metric is not None:
        raise ValueError("reference metric was supplied twice")
    if candidate_metric is None:
        candidate_metric = public_generalization_metric
    if reference_metric is None:
        reference_metric = matched_reference_metric
    metrics = (candidate_metric, reference_metric)
    if any(
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(float(value))
        for value in metrics
    ):
        raise ValueError("candidate and reference metrics must be finite numbers")
    if prior_test_outcome not in PRIOR_TEST_OUTCOMES:
        raise ValueError("invalid prior_test_outcome")

    payload = {
        "contract_version": METHOD_CANDIDATE_CONTRACT,
        "method_sha256": hashlib.sha256(method_source.encode("utf-8")).hexdigest(),
        "method_source": method_source,
        "validation_kind": validation_kind,
        "candidate_metric": float(candidate_metric),
        "reference_metric": float(reference_metric),
        "prior_test_outcome": prior_test_outcome,
    }
    print(METHOD_CANDIDATE_PREFIX + json.dumps(payload, separators=(",", ":")))
    return payload


def emit_method_file_candidate(
    path: str | Path,
    candidate_metric: float | None = None,
    reference_metric: float | None = None,
    prior_test_outcome: str | None = None,
    *,
    validation_kind: str = "cross_validation",
    public_generalization_metric: float | None = None,
    matched_reference_metric: float | None = None,
    hypothesis_id: str | None = None,
    metric_key: str | None = None,
    metric_direction: str | None = None,
    parameter_source: str | None = None,
    prior_property_id: str | None = None,
) -> dict[str, Any]:
    """Bind public validation to the exact final method bytes already on disk."""
    root = Path.cwd().resolve()
    candidate = (root / Path(path)).resolve()
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("method file must remain inside the round workspace") from exc
    if not candidate.is_file():
        raise FileNotFoundError(candidate)
    raw = candidate.read_bytes()
    try:
        method_source = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError("method file must be UTF-8") from exc
    if method_source.encode("utf-8") != raw:
        raise ValueError("method file is not canonical UTF-8")
    return emit_method_candidate(
        method_source,
        candidate_metric=candidate_metric,
        reference_metric=reference_metric,
        prior_test_outcome=prior_test_outcome,
        validation_kind=validation_kind,
        public_generalization_metric=public_generalization_metric,
        matched_reference_metric=matched_reference_metric,
        hypothesis_id=hypothesis_id,
        metric_key=metric_key,
        metric_direction=metric_direction,
        parameter_source=parameter_source,
        prior_property_id=prior_property_id,
    )


def describe_public_inputs(
    *,
    json_paths: Iterable[str | Path] = (),
    npz_paths: Iterable[str | Path] = (),
) -> dict[str, Any]:
    json_reports: dict[str, Any] = {}
    for path in json_paths:
        payload = load_json(path)
        json_reports[str(path)] = {
            "sha256": sha256_file(path),
            "root_type": type(payload).__name__,
            "top_level_keys": sorted(payload) if isinstance(payload, dict) else None,
        }
    npz_reports: dict[str, Any] = {}
    for path in npz_paths:
        arrays = load_npz(path)
        npz_reports[str(path)] = {
            "sha256": sha256_file(path),
            "arrays": {name: array_summary(value) for name, value in arrays.items()},
        }
    return {
        "runtime": runtime_report(),
        "json": json_reports,
        "npz": npz_reports,
    }
