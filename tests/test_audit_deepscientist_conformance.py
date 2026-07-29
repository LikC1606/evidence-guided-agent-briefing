from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.audit_deepscientist_conformance import (
    SUITE_CONTRACT,
    audit_conformance,
)


def _write_json(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload) + "\n", encoding="utf-8")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _cell(root: Path, index: int, *, valid: bool = True) -> dict[str, str]:
    artifact_root = root / f"cell-{index:02d}" / "round"
    hypothesis = {
        "contract_version": "egab.scientific_hypothesis.v1",
        "hypothesis_id": f"H{index:02d}",
    }
    evidence = {"contract_version": "egab.evidence_use_trace.v3"}
    _write_json(artifact_root / "scientific_hypothesis.json", hypothesis)
    _write_json(artifact_root / "evidence_use_trace.json", evidence)
    _write_json(
        artifact_root / "implementation_trace.json",
        {
            "contract_version": "egab.frozen_hypothesis_implementation.v1",
            "hypothesis_id": hypothesis["hypothesis_id"],
            "hypothesis_sha256": _sha256(
                artifact_root / "scientific_hypothesis.json"
            ),
            "mechanism_preserved": valid,
            "implementation_summary": "Implemented the frozen mechanism.",
        },
    )
    status_path = artifact_root / "fixed_prior_agent_round_status.json"
    _write_json(
        status_path,
        {
            "framework": "deepscientist",
            "status": "ok",
            "errors": [],
            "deepscientist_setup": {"status": "ok"},
            "open-proposal_tool_audit": {"status": "ok", "violations": []},
            "frozen-hypothesis-execution_tool_audit": {
                "status": "ok",
                "violations": [],
            },
            "frozen_hypothesis_sha256": _sha256(
                artifact_root / "scientific_hypothesis.json"
            ),
            "frozen_evidence_use_trace_sha256": _sha256(
                artifact_root / "evidence_use_trace.json"
            ),
        },
    )
    return {
        "cell_id": f"cell-{index:02d}",
        "status_path": str(status_path.relative_to(root)),
        "artifact_root": str(artifact_root.relative_to(root)),
    }


def _manifest(root: Path, cells: list[dict[str, str]]) -> Path:
    path = root / "CONFORMANCE_SUITE.json"
    _write_json(
        path,
        {
            "contract_version": SUITE_CONTRACT,
            "framework": "deepscientist",
            "public_only": True,
            "hidden_evaluator_invocations": 0,
            "cell_count": len(cells),
            "cells": cells,
        },
    )
    return path


def test_conformance_gate_passes_twenty_valid_public_only_cells(tmp_path: Path) -> None:
    report = audit_conformance(
        _manifest(tmp_path, [_cell(tmp_path, index) for index in range(20)])
    )

    assert report["status"] == "passed"
    assert report["valid_rate"] == 1.0
    assert report["next_action"] == "counted_block_allowed"


def test_conformance_gate_requires_sample_size_and_ninety_five_percent(
    tmp_path: Path,
) -> None:
    too_small = audit_conformance(
        _manifest(tmp_path / "small", [_cell(tmp_path / "small", index) for index in range(19)])
    )
    assert too_small["status"] == "failed"
    assert too_small["cell_count_gate_passed"] is False

    mixed_root = tmp_path / "mixed"
    cells = [
        _cell(mixed_root, index, valid=index not in {0, 1}) for index in range(20)
    ]
    mixed = audit_conformance(_manifest(mixed_root, cells))
    assert mixed["valid_rate"] == 0.9
    assert mixed["status"] == "failed"
    assert mixed["failure_reason_counts"] == {
        "implementation_did_not_preserve_mechanism": 2
    }


def test_conformance_gate_rejects_hidden_evaluator_manifest(tmp_path: Path) -> None:
    manifest = _manifest(tmp_path, [_cell(tmp_path, 0)])
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["hidden_evaluator_invocations"] = 1
    _write_json(manifest, payload)

    with pytest.raises(ValueError, match="cannot invoke a hidden evaluator"):
        audit_conformance(manifest)
