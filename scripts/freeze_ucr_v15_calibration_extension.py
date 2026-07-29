#!/usr/bin/env python3
"""Freeze an outcome-blind UCR calibration extension for EGAB V15."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.build_ucr_predictive_v15_reference import _load_protocol, validate_protocol
from scripts.freeze_priorbench_v1_selection import (
    AEON_COMMIT,
    AEON_SOURCE_PATH,
    AEON_SOURCE_SHA256,
    _git_blob,
    _sha256_bytes,
    select_ucr_tasks,
)
from scripts.task_prior_contracts import atomic_write_json


CONTRACT = "egab.ucr_predictive_v15_calibration_extension.v1"
SELECTION_COUNT = 8
SELECTION_NAMESPACE = "egab-v15-ucr-calibration-extension-20260727"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def freeze_extension(
    *,
    protocol_path: Path,
    aeon_repository: Path,
    sktime_repository: Path,
    cache_root: Path,
    output: Path,
) -> dict[str, Any]:
    destination = output.expanduser().resolve()
    if destination.exists():
        raise FileExistsError(destination)
    protocol_file = protocol_path.expanduser().resolve()
    protocol = _load_protocol(protocol_file)
    errors = validate_protocol(protocol)
    if errors:
        raise ValueError("; ".join(errors))
    source = _git_blob(aeon_repository.expanduser().resolve(), AEON_COMMIT, AEON_SOURCE_PATH)
    if _sha256_bytes(source) != AEON_SOURCE_SHA256:
        raise ValueError("Aeon catalog hash mismatch")
    exclusions = {
        str(row["dataset"])
        for field in ("reference_datasets", "calibration_datasets")
        for row in protocol[field]
    }
    selected, candidate_audit = select_ucr_tasks(
        aeon_source=source,
        aeon_repository=aeon_repository,
        sktime_repository=sktime_repository,
        cache_root=cache_root,
        target_exclusions=exclusions,
        selection_count=SELECTION_COUNT,
        task_id_prefix="egab-v15-calibration",
        selection_namespace=SELECTION_NAMESPACE,
    )
    report = {
        "contract_version": CONTRACT,
        "status": "frozen_before_factor_diagnostics_or_target_profile",
        "selection_namespace": SELECTION_NAMESPACE,
        "selection_rule": "Exclude frozen reference and calibration datasets, then take the first eight eligible UCR datasets under the pre-existing PriorBench SHA256 order.",
        "protocol_path": str(protocol_file),
        "protocol_sha256": _sha256(protocol_file),
        "aeon_commit": AEON_COMMIT,
        "aeon_catalog_sha256": AEON_SOURCE_SHA256,
        "factor_diagnostics_seen": False,
        "target_profile_seen": False,
        "target_outcomes_seen": False,
        "treatment_outcomes_seen": False,
        "selection_count": len(selected),
        "selected_datasets": selected,
        "candidate_audit": candidate_audit,
    }
    if len(selected) != SELECTION_COUNT:
        raise ValueError("calibration extension selection is incomplete")
    atomic_write_json(destination, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--aeon-repository", type=Path, required=True)
    parser.add_argument("--sktime-repository", type=Path, required=True)
    parser.add_argument("--cache-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = freeze_extension(
        protocol_path=args.protocol,
        aeon_repository=args.aeon_repository,
        sktime_repository=args.sktime_repository,
        cache_root=args.cache_root,
        output=args.output,
    )
    print(json.dumps({"status": report["status"], "selected_datasets": [row["dataset"] for row in report["selected_datasets"]]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
