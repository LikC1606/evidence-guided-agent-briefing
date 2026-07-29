#!/usr/bin/env python3
"""Freeze the deterministic post-rejection UCR V15 admission queue."""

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
from scripts.freeze_ucr_predictive_v15_target import REFERENCE_BUILD_CONTRACT
from scripts.task_prior_contracts import atomic_write_json


CONTRACT = "egab.ucr_predictive_v15_target_queue.v1"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _validate_screening_history(protocol: dict[str, Any]) -> None:
    history = protocol.get("screening_history")
    if not isinstance(history, list) or len(history) != 1:
        raise ValueError("V15 V4 requires the single preserved screening rejection")
    row = history[0]
    if (
        not isinstance(row, dict)
        or row.get("status") != "rejected_before_treatment"
        or row.get("treatment_outcomes_seen") is not False
        or row.get("reason_codes") != ["native_headroom_is_insufficient"]
    ):
        raise ValueError("V15 V4 screening rejection binding is invalid")
    for path_field, hash_field in (
        ("selection_path", "selection_sha256"),
        ("admission_path", "admission_sha256"),
        ("admission_audit_path", "admission_audit_sha256"),
    ):
        path = Path(str(row.get(path_field) or "")).expanduser().resolve()
        if not path.is_file() or _sha256(path) != row.get(hash_field):
            raise ValueError(f"V15 V4 screening history hash mismatch: {path_field}")
    admission = _load(Path(str(row["admission_path"])))
    audit = _load(Path(str(row["admission_audit_path"])))
    if (
        admission.get("status") != "rejected"
        or admission.get("reason_codes") != row["reason_codes"]
        or audit.get("target_agent_calls_seen") is not False
        or audit.get("hidden_metrics_computed") is not False
    ):
        raise ValueError("V15 V4 screening history artifacts are inconsistent")


def _validate_queue_freeze_history(protocol: dict[str, Any]) -> None:
    history = protocol.get("queue_freeze_history")
    if not isinstance(history, list) or len(history) != 1:
        raise ValueError("V15 V5 requires the preserved V4 queue-freeze failure")
    row = history[0]
    if not isinstance(row, dict) or row.get("status") != "queue_not_frozen":
        raise ValueError("V15 V5 queue-freeze history is invalid")
    path = Path(str(row.get("failure_audit_path") or "")).expanduser().resolve()
    if not path.is_file() or _sha256(path) != row.get("failure_audit_sha256"):
        raise ValueError("V15 V5 queue-freeze failure hash mismatch")
    failure = _load(path)
    if (
        failure.get("attempted_selection_count") != 6
        or failure.get("eligible_target_count_found_by_complete_catalog_scan") != 5
        or failure.get("target_profiles_computed") is not False
        or failure.get("target_outcomes_seen") is not False
        or failure.get("treatment_outcomes_seen") is not False
    ):
        raise ValueError("V15 V5 queue-freeze failure artifact is inconsistent")


def _validate_screening_extension_history(protocol: dict[str, Any]) -> None:
    history = protocol.get("screening_extension_history")
    if not isinstance(history, list) or len(history) != 1:
        raise ValueError("V15 V6 requires the preserved V5 screening summary")
    row = history[0]
    if not isinstance(row, dict) or row.get("status") != "queue_exhausted_before_treatment":
        raise ValueError("V15 V6 screening extension history is invalid")
    path = Path(str(row.get("screening_summary_path") or "")).expanduser().resolve()
    if not path.is_file() or _sha256(path) != row.get("screening_summary_sha256"):
        raise ValueError("V15 V6 screening summary hash mismatch")
    summary = _load(path)
    if (
        summary.get("status") != "queue_exhausted_before_treatment"
        or summary.get("admitted_target_count") != 2
        or summary.get("hidden_metrics_computed") is not False
        or summary.get("target_agent_calls_seen") is not False
        or summary.get("treatment_outcomes_seen") is not False
    ):
        raise ValueError("V15 V6 screening summary is inconsistent")


def freeze_queue(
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
    contract = protocol.get("contract_version")
    if contract not in {
        "egab.ucr_predictive_v15_protocol.v5",
        "egab.ucr_predictive_v15_protocol.v6",
    }:
        raise ValueError("V15 queue selection requires the V5 or V6 amendment")
    _validate_screening_history(protocol)
    _validate_queue_freeze_history(protocol)
    if contract == "egab.ucr_predictive_v15_protocol.v6":
        _validate_screening_extension_history(protocol)
    sequence = protocol.get("sequential_admission")
    selection = protocol.get("target_selection")
    if not isinstance(sequence, dict) or not isinstance(selection, dict):
        raise ValueError("V15 V4 queue contracts are missing")
    selection_count = int(selection.get("selection_count", 0))
    if (
        selection_count != int(sequence.get("maximum_screened_targets", 0))
        or not 1
        <= int(sequence.get("required_admitted_targets", 0))
        <= selection_count
        or sequence.get("admission_thresholds_unchanged") is not True
    ):
        raise ValueError("V15 V4 sequential admission contract is invalid")
    build_path = reference_build_audit.expanduser().resolve()
    build = _load(build_path)
    if (
        build.get("contract_version") != REFERENCE_BUILD_CONTRACT
        or build.get("status") != "ready"
        or build.get("informative_factor_count") < 2
        or any(
            build.get(field) is not False
            for field in (
                "target_profile_seen",
                "target_outcomes_seen",
                "treatment_outcomes_seen",
            )
        )
    ):
        raise ValueError("V15 reference/calibration build is not ready")
    namespace = str(selection["namespace"])
    source = _git_blob(
        aeon_repository.expanduser().resolve(), AEON_COMMIT, AEON_SOURCE_PATH
    )
    if _sha256_bytes(source) != AEON_SOURCE_SHA256:
        raise ValueError("Aeon catalog hash mismatch")
    eligibility = selection["eligibility"]
    selected, candidate_audit = select_ucr_tasks(
        aeon_source=source,
        aeon_repository=aeon_repository,
        sktime_repository=sktime_repository,
        cache_root=cache_root,
        target_exclusions=set(map(str, selection["exclusions"])),
        selection_count=selection_count,
        task_id_prefix=str(selection.get("task_id_prefix", "egab-v15q-sequence")),
        selection_namespace=namespace,
        selection_key_namespace=namespace,
        minimum_train_rows=int(eligibility["minimum_official_train_rows"]),
        minimum_test_rows=int(eligibility["minimum_official_test_rows"]),
        minimum_public_rows=int(eligibility["minimum_public_rows"]),
        maximum_series_length=int(eligibility["maximum_series_length"]),
    )
    for target in selected:
        expected = _selection_key(
            "ucr", str(target["dataset"]), AEON_COMMIT, namespace=namespace
        )
        if target["selection_key"] != expected:
            raise ValueError("V15 queue selection key mismatch")
    report = {
        "contract_version": CONTRACT,
        "status": "frozen_before_any_queue_target_profile_or_agent_call",
        "protocol_path": str(protocol_file),
        "protocol_sha256": _sha256(protocol_file),
        "reference_build_audit_path": str(build_path),
        "reference_build_audit_sha256": _sha256(build_path),
        "selection_namespace": namespace,
        "selection_rule": selection["selection_rule"],
        "required_admitted_targets": sequence["required_admitted_targets"],
        "maximum_screened_targets": sequence["maximum_screened_targets"],
        "target_profiles_computed": False,
        "target_outcomes_seen": False,
        "treatment_outcomes_seen": False,
        "selected_targets": selected,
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
    report = freeze_queue(
        protocol_path=args.protocol,
        reference_build_audit=args.reference_build_audit,
        aeon_repository=args.aeon_repository,
        sktime_repository=args.sktime_repository,
        cache_root=args.cache_root,
        output=args.output,
    )
    print(
        json.dumps(
            {
                "status": report["status"],
                "targets": [
                    {
                        "task_id": row["task_id"],
                        "dataset": row["dataset"],
                        "selection_key": row["selection_key"],
                    }
                    for row in report["selected_targets"]
                ],
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
