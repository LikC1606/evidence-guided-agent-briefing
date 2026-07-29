from __future__ import annotations

import json
from pathlib import Path

from scripts.build_matbench_expt_gap_canary import build as build_snapshot
from scripts.build_matbench_expt_gap_fixed_prior import build


ROOT = Path(__file__).resolve().parents[1]
DATA = Path(r"D:\My work\datasets\matbench")


def test_expt_gap_prior_is_frozen_actionable_and_native_blind(tmp_path: Path) -> None:
    snapshot = tmp_path / "snapshot"
    build_snapshot(
        source=DATA / "matbench_expt_gap.json.gz",
        split_source=DATA / "matbench_v0.1_validation.json",
        output=snapshot,
        launcher=ROOT / "scripts" / "matbench_steels_owner_launcher.py",
    )
    prior_root = tmp_path / "prior"
    report = build(
        prior_root,
        snapshot=snapshot,
        metadata=DATA / "matminer_dataset_metadata.json",
        ensemble_doc=DATA / "prior_sources" / "ensemble.html",
        linear_doc=DATA / "prior_sources" / "linear_model.html",
        feature_doc=DATA / "prior_sources" / "feature_extraction.html",
    )
    factors = json.loads(
        (prior_root / "package" / "latent_prior.json").read_text(encoding="utf-8")
    )["properties"]
    source_text = "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in (prior_root / "package" / "sources").rglob("*.md")
    ).lower()

    assert report["prior_actionability"]["status"] == "ready"
    assert report["prior_actionability"]["crosses_neutral"] is True
    assert report["prior_actionability"]["probability_spread"] >= 0.15
    assert report["arm_audit"]["identical_factor_text"] is True
    assert {row["property_id"] for row in factors} == {
        "P_additive_linear_response_sufficient",
        "P_element_descriptors_material",
        "P_ensemble_variance_reduction_material",
        "P_regularization_critical",
    }
    assert "training rows: 2762" in source_text
    assert "native canary" not in source_text
    assert "extra trees" not in source_text
