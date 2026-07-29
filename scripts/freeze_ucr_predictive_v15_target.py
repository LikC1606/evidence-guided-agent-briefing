#!/usr/bin/env python3
"""Freeze the first strict, unseen UCR target for EGAB V15."""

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
    _selection_key,
    _sha256_bytes,
    select_ucr_tasks,
)
from scripts.task_prior_contracts import atomic_write_json


CONTRACT = "egab.ucr_predictive_v15_target_selection.v1"
REFERENCE_BUILD_CONTRACT = "egab.ucr_predictive_v15_reference_build.v1"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def freeze_target(
    *,
    protocol_path: Path,
    reference_build_audit: Path,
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
    if protocol.get("contract_version") != "egab.ucr_predictive_v15_protocol.v3":
        raise ValueError("V15 target selection requires the admitted V3 protocol")
    build_path = reference_build_audit.expanduser().resolve()
    build = _load(build_path)
    if (
        build.get("contract_version") != REFERENCE_BUILD_CONTRACT
        or build.get("status") != "ready"
        or build.get("informative_factor_count") < 2
    ):
        raise ValueError("V15 reference/calibration build is not ready")
    if any(
        build.get(field) is not False
        for field in ("target_profile_seen", "target_outcomes_seen", "treatment_outcomes_seen")
    ):
        raise ValueError("V15 reference/calibration build contains target information")
    eligibility = protocol["target_selection"]["eligibility"]
    namespace = str(protocol["target_selection"]["namespace"])
    exclusions = set(map(str, protocol["target_selection"]["exclusions"]))
    source = _git_blob(aeon_repository.expanduser().resolve(), AEON_COMMIT, AEON_SOURCE_PATH)
    if _sha256_bytes(source) != AEON_SOURCE_SHA256:
        raise ValueError("Aeon catalog hash mismatch")
    selected, candidate_audit = select_ucr_tasks(
        aeon_source=source,
        aeon_repository=aeon_repository,
        sktime_repository=sktime_repository,
        cache_root=cache_root,
        target_exclusions=exclusions,
        selection_count=1,
        task_id_prefix="egab-v15-sequence",
        selection_namespace=namespace,
        selection_key_namespace=namespace,
        minimum_train_rows=int(eligibility["minimum_official_train_rows"]),
        minimum_test_rows=int(eligibility["minimum_official_test_rows"]),
        minimum_public_rows=int(eligibility["minimum_public_rows"]),
    )
    target = selected[0]
    expected_key = _selection_key(
        "ucr", str(target["dataset"]), AEON_COMMIT, namespace=namespace
    )
    if target["selection_key"] != expected_key:
        raise ValueError("V15 target selection key mismatch")
    report = {
        "contract_version": CONTRACT,
        "status": "frozen_before_target_factor_profile_or_agent_call",
        "protocol_path": str(protocol_file),
        "protocol_sha256": _sha256(protocol_file),
        "reference_build_audit_path": str(build_path),
        "reference_build_audit_sha256": _sha256(build_path),
        "selection_namespace": namespace,
        "selection_rule": protocol["target_selection"]["selection_rule"],
        "target_profile_computed": False,
        "target_outcomes_seen": False,
        "treatment_outcomes_seen": False,
        "selected_target": target,
        "candidate_audit": candidate_audit,
    }
    atomic_write_json(destination, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--reference-build-audit", type=Path, required=True)
    parser.add_argument("--aeon-repository", type=Path, required=True)
    parser.add_argument("--sktime-repository", type=Path, required=True)
    parser.add_argument("--cache-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = freeze_target(
        protocol_path=args.protocol,
        reference_build_audit=args.reference_build_audit,
        aeon_repository=args.aeon_repository,
        sktime_repository=args.sktime_repository,
        cache_root=args.cache_root,
        output=args.output,
    )
    target = report["selected_target"]
    print(json.dumps({"status": report["status"], "dataset": target["dataset"], "selection_key": target["selection_key"]}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
