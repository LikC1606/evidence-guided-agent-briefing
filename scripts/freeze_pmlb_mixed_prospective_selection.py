#!/usr/bin/env python3
"""Freeze fresh mixed-PMLB targets before any target diagnostics or agent calls."""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_prior_contracts import atomic_write_json


CONTRACT_VERSION = "egab.pmlb_mixed_prospective_selection.v1"
NAMESPACE = "egab-pmlb-mixed-prospective-20260728"
MIN_INSTANCES = 150
MAX_INSTANCES = 20_000
MIN_FEATURES = 4
MAX_FEATURES = 100
MAX_IMBALANCE = 0.4
PILOT_SOURCE_FAMILY_COUNT = 3
SUPPORTED_FEATURE_TYPES = frozenset(
    {"binary", "categorical", "continuous", "nominal", "ordinal"}
)

EARLIER_REFERENCE_DATASETS = frozenset(
    {
        "GAMETES_Epistasis_2_Way_20atts_0.1H_EDM_1_1",
        "GAMETES_Epistasis_2_Way_20atts_0.4H_EDM_1_1",
        "GAMETES_Epistasis_3_Way_20atts_0.2H_EDM_1_1",
        "GAMETES_Heterogeneity_20atts_1600_Het_0.4_0.2_50_EDM_2_001",
        "GAMETES_Heterogeneity_20atts_1600_Het_0.4_0.2_75_EDM_2_001",
        "breast_cancer_wisconsin_original",
        "monk1",
        "monk2",
        "monk3",
        "parity5+5",
        "threeOf9",
        "tic_tac_toe",
        "xd6",
    }
)

EXPECTED_DATASETS = frozenset(
    {
        "biomed",
        "breast_cancer",
        "corral",
        "glass2",
        "heart_disease_hungarian",
        "heart_disease_va_long_beach",
        "hepatitis",
        "Hill_Valley_with_noise",
        "Hill_Valley_without_noise",
        "magic",
        "prnn_crabs",
        "sonar",
        "spambase",
        "spect",
    }
)


def _load(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"JSON object required: {path}")
    return value


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _source_commit(source: Path) -> str:
    completed = subprocess.run(
        ["git", "-C", str(source), "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def canonical_source_family(dataset: str) -> str:
    lowered = dataset.casefold()
    if lowered in {
        "breast_cancer",
        "breast_cancer_wisconsin_diagnostic",
        "breast_cancer_wisconsin_original",
    }:
        return "pmlb-breast-cancer-family"
    if lowered.startswith("heart_disease_"):
        return "pmlb-heart-disease-family"
    if lowered.startswith("hill_valley_"):
        return "pmlb-hill-valley-family"
    if lowered in {"spect", "spectf"}:
        return "pmlb-spect-family"
    return f"pmlb-{dataset}"


def parse_feature_types(
    metadata: dict[str, Any], *, expected_count: int
) -> dict[str, str]:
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


def is_eligible(
    dataset: str,
    summary: dict[str, str],
    *,
    excluded_datasets: set[str],
) -> bool:
    return (
        not dataset.startswith("_deprecated_")
        and dataset not in excluded_datasets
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


def _summary(path: Path) -> dict[str, str]:
    rows = pd.read_csv(path, sep="\t").to_dict(orient="records")
    if len(rows) != 1:
        raise ValueError(f"one summary row required: {path}")
    return {str(key): str(value) for key, value in rows[0].items()}


def enumerate_fresh_candidates(
    source_root: Path,
    *,
    reference_selection: dict[str, Any],
) -> list[dict[str, Any]]:
    excluded = {
        str(row["dataset"]) for row in reference_selection.get("tasks", [])
    } | set(EARLIER_REFERENCE_DATASETS)
    candidates: list[dict[str, Any]] = []
    for root in sorted(
        (path for path in (source_root / "datasets").iterdir() if path.is_dir()),
        key=lambda path: path.name.casefold(),
    ):
        summary_path = root / "summary_stats.tsv"
        metadata_path = root / "metadata.yaml"
        data_path = root / f"{root.name}.tsv.gz"
        if not (
            summary_path.is_file()
            and metadata_path.is_file()
            and data_path.is_file()
        ):
            continue
        summary = _summary(summary_path)
        if not is_eligible(root.name, summary, excluded_datasets=excluded):
            continue
        metadata = yaml.safe_load(metadata_path.read_text(encoding="utf-8"))
        if not isinstance(metadata, dict):
            raise ValueError(f"metadata object required: {metadata_path}")
        feature_types = parse_feature_types(
            metadata, expected_count=int(summary["n_features"])
        )
        type_counts = {
            feature_type: sum(
                value == feature_type for value in feature_types.values()
            )
            for feature_type in sorted(set(feature_types.values()))
        }
        candidates.append(
            {
                "dataset": root.name,
                "canonical_source_family": canonical_source_family(root.name),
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


def _family_partition(candidates: list[dict[str, Any]]) -> dict[str, str]:
    families = sorted({str(row["canonical_source_family"]) for row in candidates})
    ranked = sorted(
        families,
        key=lambda family: hashlib.sha256(
            f"{NAMESPACE}|{family}".encode("utf-8")
        ).hexdigest(),
    )
    pilot = set(ranked[:PILOT_SOURCE_FAMILY_COUNT])
    return {
        family: "pilot" if family in pilot else "confirmatory"
        for family in families
    }


def freeze_selection(
    *,
    source_root: Path,
    reference_selection_path: Path,
    output: Path,
) -> dict[str, Any]:
    source = source_root.expanduser().resolve()
    reference_path = reference_selection_path.expanduser().resolve()
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    reference = _load(reference_path)
    if reference.get("status") != (
        "metadata_only_selection_frozen_before_structural_diagnostics"
    ):
        raise ValueError("reference selection is not frozen")
    source_commit = _source_commit(source)
    if source_commit != reference.get("source_commit"):
        raise ValueError("fresh and reference PMLB commits differ")
    candidates = enumerate_fresh_candidates(
        source, reference_selection=reference
    )
    observed = {str(row["dataset"]) for row in candidates}
    if observed != EXPECTED_DATASETS:
        missing = sorted(EXPECTED_DATASETS - observed)
        extra = sorted(observed - EXPECTED_DATASETS)
        raise ValueError(
            f"prospective metadata set changed; missing={missing}; extra={extra}"
        )
    partition = _family_partition(candidates)
    reference_rows = list(reference["tasks"])
    tasks: list[dict[str, Any]] = []
    for index, row in enumerate(candidates, start=23):
        family = str(row["canonical_source_family"])
        excluded_reference = [
            {
                "source_id": f"S{reference_index:03d}",
                "dataset": str(reference_row["dataset"]),
                "source_family": str(reference_row["source_family"]),
            }
            for reference_index, reference_row in enumerate(reference_rows, start=1)
            if canonical_source_family(str(reference_row["dataset"])) == family
        ]
        tasks.append(
            {
                "task_id": f"priorbench-pmlb-mixed-{index:02d}-v1",
                **row,
                "phase": partition[family],
                "excluded_reference_sources": excluded_reference,
                "selection_key": hashlib.sha256(
                    f"{NAMESPACE}|{row['dataset']}|{source_commit}".encode("utf-8")
                ).hexdigest(),
            }
        )
    pilot_families = sorted(
        family for family, phase in partition.items() if phase == "pilot"
    )
    report = {
        "contract_version": CONTRACT_VERSION,
        "status": "frozen_before_target_tables_diagnostics_or_agent_calls",
        "namespace": NAMESPACE,
        "source_commit": source_commit,
        "reference_selection": str(reference_path),
        "reference_selection_sha256": _sha256(reference_path),
        "eligibility_rule": {
            "task": "binary_classification",
            "n_instances": [MIN_INSTANCES, MAX_INSTANCES],
            "n_features": [MIN_FEATURES, MAX_FEATURES],
            "maximum_imbalance": MAX_IMBALANCE,
            "earlier_reference_datasets_excluded": True,
            "old_22_targets_excluded": True,
        },
        "partition_rule": (
            "Group by conservative canonical source family, rank family SHA-256 "
            "of frozen namespace and family, and assign the first three families "
            "to development pilot before any target table is opened."
        ),
        "pilot_source_families": pilot_families,
        "task_count": len(tasks),
        "pilot_task_count": sum(row["phase"] == "pilot" for row in tasks),
        "confirmatory_task_count": sum(
            row["phase"] == "confirmatory" for row in tasks
        ),
        "source_family_count": len(partition),
        "tasks": tasks,
        "dataset_tables_opened_for_selection": False,
        "target_structural_states_seen": False,
        "target_agent_calls_seen": False,
        "target_treatment_outcomes_seen": False,
        "prior_model_fitted_on_fresh_targets": False,
    }
    destination.mkdir(parents=True)
    atomic_write_json(destination / "PMLB_MIXED_PROSPECTIVE_SELECTION.json", report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--reference-selection", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = freeze_selection(
        source_root=args.source_root,
        reference_selection_path=args.reference_selection,
        output=args.output,
    )
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
