#!/usr/bin/env python3
"""Gate counted EGAB runs on public-only DeepScientist artifact conformance."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any

if __package__ in {None, ""}:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.task_prior_contracts import atomic_write_json


SUITE_CONTRACT = "egab.deepscientist_conformance_suite.v1"
AUDIT_CONTRACT = "egab.deepscientist_conformance_gate.v1"
MINIMUM_CELL_COUNT = 20
MINIMUM_VALID_RATE = 0.95
HYPOTHESIS_CONTRACT = "egab.scientific_hypothesis.v1"
IMPLEMENTATION_CONTRACT = "egab.frozen_hypothesis_implementation.v1"


def _load(path: Path) -> dict[str, Any]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON object required: {path}")
    return payload


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sha256_value(value: object) -> bool:
    return isinstance(value, str) and len(value) == 64 and all(
        char in "0123456789abcdef" for char in value
    )


def _resolve(base: Path, value: object) -> Path:
    if not isinstance(value, str) or not value.strip():
        raise ValueError("conformance path must be a non-empty string")
    path = Path(value).expanduser()
    return path.resolve() if path.is_absolute() else (base / path).resolve()


def _audit_cell(base: Path, row: dict[str, Any]) -> dict[str, object]:
    cell_id = str(row.get("cell_id") or "")
    errors: list[str] = []
    try:
        status_path = _resolve(base, row.get("status_path"))
        artifact_root = _resolve(base, row.get("artifact_root"))
    except ValueError as exc:
        return {"cell_id": cell_id, "status": "invalid", "errors": [str(exc)]}
    try:
        status = _load(status_path)
    except (OSError, ValueError, json.JSONDecodeError):
        return {
            "cell_id": cell_id,
            "status": "invalid",
            "errors": ["missing_or_invalid_round_status"],
        }
    if status.get("framework") != "deepscientist":
        errors.append("framework_is_not_deepscientist")
    if status.get("status") != "ok":
        errors.append("round_status_is_not_ok")
    if status.get("errors") != []:
        errors.extend(str(value) for value in status.get("errors") or [])
    setup = status.get("deepscientist_setup")
    if not isinstance(setup, dict) or setup.get("status") != "ok":
        errors.append("deepscientist_setup_not_ok")
    for field in (
        "open-proposal_tool_audit",
        "frozen-hypothesis-execution_tool_audit",
    ):
        tool_audit = status.get(field)
        if not isinstance(tool_audit, dict) or tool_audit.get("status") != "ok":
            errors.append(f"{field}_not_ok")
        elif tool_audit.get("violations") != []:
            errors.append(f"{field}_has_violations")

    paths = {
        "hypothesis": artifact_root / "scientific_hypothesis.json",
        "evidence": artifact_root / "evidence_use_trace.json",
        "implementation": artifact_root / "implementation_trace.json",
    }
    artifacts: dict[str, dict[str, Any]] = {}
    for name, path in paths.items():
        try:
            artifacts[name] = _load(path)
        except (OSError, ValueError, json.JSONDecodeError):
            errors.append(f"missing_or_invalid_{name}_artifact")
    hypothesis = artifacts.get("hypothesis", {})
    evidence = artifacts.get("evidence", {})
    implementation = artifacts.get("implementation", {})
    if hypothesis and hypothesis.get("contract_version") != HYPOTHESIS_CONTRACT:
        errors.append("invalid_hypothesis_contract")
    evidence_contract = evidence.get("contract_version") if evidence else None
    if not isinstance(evidence_contract, str) or not evidence_contract.startswith(
        "egab.evidence_use_trace.v"
    ):
        errors.append("invalid_evidence_trace_contract")
    if implementation and implementation.get("contract_version") != IMPLEMENTATION_CONTRACT:
        errors.append("invalid_implementation_trace_contract")
    if hypothesis:
        expected = status.get("frozen_hypothesis_sha256")
        if not _sha256_value(expected) or _sha256(paths["hypothesis"]) != expected:
            errors.append("frozen_hypothesis_hash_mismatch")
    if evidence:
        expected = status.get("frozen_evidence_use_trace_sha256")
        if not _sha256_value(expected) or _sha256(paths["evidence"]) != expected:
            errors.append("frozen_evidence_trace_hash_mismatch")
    if hypothesis and implementation:
        if implementation.get("hypothesis_id") != hypothesis.get("hypothesis_id"):
            errors.append("implementation_hypothesis_id_mismatch")
        if implementation.get("hypothesis_sha256") != _sha256(paths["hypothesis"]):
            errors.append("implementation_hypothesis_hash_mismatch")
        if implementation.get("mechanism_preserved") is not True:
            errors.append("implementation_did_not_preserve_mechanism")
        if not str(implementation.get("implementation_summary") or "").strip():
            errors.append("implementation_summary_missing")
    unique_errors = list(dict.fromkeys(errors))
    return {
        "cell_id": cell_id,
        "status": "valid" if not unique_errors else "invalid",
        "errors": unique_errors,
    }


def audit_conformance(manifest_path: Path) -> dict[str, object]:
    manifest_file = manifest_path.expanduser().resolve()
    manifest = _load(manifest_file)
    if manifest.get("contract_version") != SUITE_CONTRACT:
        raise ValueError("invalid DeepScientist conformance suite contract")
    if manifest.get("framework") != "deepscientist":
        raise ValueError("conformance suite must use DeepScientist")
    if manifest.get("public_only") is not True:
        raise ValueError("conformance suite must be public-only")
    if manifest.get("hidden_evaluator_invocations") != 0:
        raise ValueError("conformance suite cannot invoke a hidden evaluator")
    cells = manifest.get("cells")
    if not isinstance(cells, list) or not cells:
        raise ValueError("conformance suite cells must be non-empty")
    if manifest.get("cell_count") != len(cells):
        raise ValueError("conformance suite cell count mismatch")
    cell_ids = [str(row.get("cell_id") or "") for row in cells if isinstance(row, dict)]
    if len(cell_ids) != len(cells) or any(not value for value in cell_ids):
        raise ValueError("conformance suite cell IDs are invalid")
    if len(cell_ids) != len(set(cell_ids)):
        raise ValueError("conformance suite cell IDs must be unique")

    rows = [_audit_cell(manifest_file.parent, row) for row in cells]
    valid_count = sum(row["status"] == "valid" for row in rows)
    valid_rate = valid_count / len(rows)
    reason_counts = Counter(
        reason for row in rows for reason in row.get("errors", [])
    )
    enough_cells = len(rows) >= MINIMUM_CELL_COUNT
    rate_passed = valid_rate >= MINIMUM_VALID_RATE
    gate_passed = enough_cells and rate_passed
    return {
        "contract_version": AUDIT_CONTRACT,
        "status": "passed" if gate_passed else "failed",
        "purpose": "execution_conformance_only_not_agent_efficacy",
        "suite_manifest_sha256": _sha256(manifest_file),
        "public_only": True,
        "hidden_evaluator_invocations": 0,
        "minimum_cell_count": MINIMUM_CELL_COUNT,
        "minimum_valid_rate": MINIMUM_VALID_RATE,
        "cell_count": len(rows),
        "valid_count": valid_count,
        "invalid_count": len(rows) - valid_count,
        "valid_rate": round(valid_rate, 12),
        "cell_count_gate_passed": enough_cells,
        "valid_rate_gate_passed": rate_passed,
        "failure_reason_counts": dict(sorted(reason_counts.items())),
        "cells": rows,
        "next_action": (
            "counted_block_allowed"
            if gate_passed
            else "repair_and_repeat_public_only_conformance"
        ),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    report = audit_conformance(args.manifest)
    output = args.output.expanduser().resolve()
    if output.exists():
        raise FileExistsError(output)
    atomic_write_json(output, report)
    print(json.dumps(report, ensure_ascii=True, indent=2, sort_keys=True))
    return 0 if report["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
