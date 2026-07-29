#!/usr/bin/env python3
"""Freeze a metadata-only mixed-tabular PMLB replication selection."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

if __package__ in {None, ""}:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_budget_matched_pmlb_reference import (
    EXPECTED_DATASETS as UNBLINDED_DATASETS,
)
from scripts.task_prior_contracts import atomic_write_json


CONTRACT_VERSION = "egab.pmlb_mixed_replication_selection.v1"
NAMESPACE = "pmlb-mixed-replication-20260728"
MIN_INSTANCES = 300
MAX_INSTANCES = 10_000
MIN_FEATURES = 4
MAX_FEATURES = 50
MAX_IMBALANCE = 0.4
SUPPORTED_FEATURE_TYPES = {
    "binary",
    "categorical",
    "continuous",
    "nominal",
    "ordinal",
}

# These are known aliases or datasets generated in the same benchmark family.
# Keeping them in one experimental unit is conservative for the exact test.
SOURCE_FAMILY_OVERRIDES = {
    "agaricus_lepiota": "pmlb-mushroom-family",
    "mushroom": "pmlb-mushroom-family",
    "chess": "pmlb-kr-vs-kp-family",
    "kr_vs_kp": "pmlb-kr-vs-kp-family",
    "ring": "pmlb-breiman-synthetic-family",
    "twonorm": "pmlb-breiman-synthetic-family",
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_summary(path: Path) -> dict[str, str]:
    rows = pd.read_csv(path, sep="\t").to_dict(orient="records")
    if len(rows) != 1:
        raise ValueError(f"one summary row required: {path}")
    return {str(key): str(value) for key, value in rows[0].items()}


def _load_metadata(path: Path) -> dict[str, Any]:
    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"metadata object required: {path}")
    return value


def _verify_source(source: Path) -> str:
    completed = subprocess.run(
        ["git", "-C", str(source), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def is_eligible(dataset: str, summary: dict[str, str]) -> bool:
    """Apply the frozen rule without loading labels or feature values."""
    return (
        not dataset.startswith("_deprecated_")
        and dataset not in set(UNBLINDED_DATASETS)
        and summary.get("task") == "classification"
        and float(summary.get("n_classes", "nan")) == 2.0
        and MIN_INSTANCES
        <= int(summary.get("n_instances", -1))
        <= MAX_INSTANCES
        and MIN_FEATURES
        <= int(summary.get("n_features", -1))
        <= MAX_FEATURES
        and float(summary.get("imbalance", "inf")) <= MAX_IMBALANCE
    )


def parse_feature_types(
    metadata: dict[str, Any], *, expected_count: int
) -> dict[str, str]:
    """Return metadata feature types without opening the dataset table."""
    rows = metadata.get("features")
    if not isinstance(rows, list) or len(rows) != expected_count:
        raise ValueError("metadata feature count does not match summary statistics")
    result: dict[str, str] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise ValueError("metadata feature entries must be objects")
        name = str(row.get("name", "")).strip()
        feature_type = str(row.get("type", "")).strip().casefold()
        if not name or name in result:
            raise ValueError("metadata feature names must be unique and non-empty")
        if feature_type not in SUPPORTED_FEATURE_TYPES:
            raise ValueError(f"unsupported PMLB feature type: {feature_type}")
        result[name] = feature_type
    return result


def source_family(dataset: str) -> str:
    return SOURCE_FAMILY_OVERRIDES.get(dataset, f"pmlb-{dataset}")


def enumerate_candidates(source_root: Path) -> list[dict[str, Any]]:
    """Enumerate candidates using metadata files only, never target outcomes."""
    source = source_root.expanduser().resolve()
    candidates: list[dict[str, Any]] = []
    for dataset_root in sorted(
        (path for path in (source / "datasets").iterdir() if path.is_dir()),
        key=lambda path: path.name.casefold(),
    ):
        summary_path = dataset_root / "summary_stats.tsv"
        metadata_path = dataset_root / "metadata.yaml"
        data_path = dataset_root / f"{dataset_root.name}.tsv.gz"
        if not summary_path.is_file() or not metadata_path.is_file() or not data_path.is_file():
            continue
        summary = _load_summary(summary_path)
        if not is_eligible(dataset_root.name, summary):
            continue
        metadata = _load_metadata(metadata_path)
        feature_types = parse_feature_types(
            metadata, expected_count=int(summary["n_features"])
        )
        type_counts = {
            feature_type: sum(value == feature_type for value in feature_types.values())
            for feature_type in sorted(set(feature_types.values()))
        }
        candidates.append(
            {
                "dataset": dataset_root.name,
                "source_family": source_family(dataset_root.name),
                "n_instances": int(summary["n_instances"]),
                "n_features": int(summary["n_features"]),
                "imbalance": float(summary["imbalance"]),
                "feature_type_counts": type_counts,
                "feature_types": feature_types,
                "metadata_source": metadata.get("source"),
                "summary_stats_sha256": _sha256(summary_path),
                "metadata_sha256": _sha256(metadata_path),
                "dataset_file_sha256": _sha256(data_path),
            }
        )
    return candidates


def freeze_selection(*, source_root: Path, output: Path) -> dict[str, Any]:
    source = source_root.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    source_commit = _verify_source(source)
    candidates = enumerate_candidates(source)
    if not candidates:
        raise ValueError("metadata-only selection produced no candidates")
    families = sorted({str(row["source_family"]) for row in candidates})
    tasks = []
    for index, row in enumerate(candidates, start=1):
        tasks.append(
            {
                "task_id": f"priorbench-pmlb-mixed-{index:02d}-v1",
                **row,
                "selection_key": hashlib.sha256(
                    f"{NAMESPACE}|{row['dataset']}|{source_commit}".encode("utf-8")
                ).hexdigest(),
            }
        )
    report = {
        "contract_version": CONTRACT_VERSION,
        "status": "metadata_only_selection_frozen_before_structural_diagnostics",
        "namespace": NAMESPACE,
        "source_commit": source_commit,
        "selection_rule": {
            "task": "binary_classification",
            "n_instances": [MIN_INSTANCES, MAX_INSTANCES],
            "n_features": [MIN_FEATURES, MAX_FEATURES],
            "maximum_imbalance": MAX_IMBALANCE,
            "deprecated_datasets_excluded": True,
            "previously_unblinded_datasets_excluded": sorted(UNBLINDED_DATASETS),
            "supported_feature_types": sorted(SUPPORTED_FEATURE_TYPES),
        },
        "source_family_rule": (
            "Known aliases and same-generator synthetic datasets share a family; "
            "all other datasets are separate metadata source families."
        ),
        "source_family_overrides": SOURCE_FAMILY_OVERRIDES,
        "task_count": len(tasks),
        "source_family_count": len(families),
        "source_families": families,
        "tasks": tasks,
        "dataset_tables_opened_for_selection": False,
        "structural_diagnostics_computed": False,
        "target_states_seen": False,
        "agent_calls_seen": False,
        "treatment_outcomes_seen": False,
    }
    destination.mkdir(parents=True)
    atomic_write_json(destination / "PMLB_MIXED_SELECTION.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = freeze_selection(source_root=args.source_root, output=args.output)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
