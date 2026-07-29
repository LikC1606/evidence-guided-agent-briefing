from __future__ import annotations

import json
from pathlib import Path

from scripts.build_pmlb_mixed_structural_reference import build_reference
from scripts.pmlb_gametes_owner_launcher import (
    audit_candidate_source,
    is_supported_task_id,
)
from scripts.prepare_pmlb_mixed_loo_gate import (
    MIXED_STARTER,
    build_loo_reference,
)
from tests.test_build_pmlb_mixed_structural_reference import _fixtures


def test_mixed_task_id_and_starter_are_owner_launcher_compatible() -> None:
    assert is_supported_task_id("priorbench-pmlb-mixed-01-v1")
    assert is_supported_task_id("priorbench-pmlb-mixed-99-v1")
    assert not is_supported_task_id("priorbench-pmlb-mixed-x-v1")
    assert audit_candidate_source(MIXED_STARTER) == []


def test_mixed_loo_reference_excludes_complete_source_family(tmp_path: Path) -> None:
    selection, diagnostics = _fixtures(tmp_path)
    reference_root = tmp_path / "reference"
    build_reference(
        selection_path=selection,
        diagnostics_path=diagnostics,
        output=reference_root,
    )

    report = build_loo_reference(
        reference_root=reference_root,
        output=tmp_path / "loo",
        task_id="target-task",
        excluded_source_ids={"S001", "S002"},
        excluded_source_family="family-pair",
    )

    assert report["excluded_source_ids"] == ["S001", "S002"]
    assert report["target_structural_state_used_to_compile_prior"] is False
    evidence = json.loads(
        (tmp_path / "loo" / "prior_package" / "evidence.json").read_text()
    )
    assert {row["source_id"] for row in evidence["sources"]}.isdisjoint(
        {"S001", "S002"}
    )
    prior = json.loads((tmp_path / "loo" / "predictive_prior.json").read_text())
    assert [row["factor_id"] for row in prior["factors"]] == ["P001"]
