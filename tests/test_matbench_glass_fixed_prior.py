from __future__ import annotations

import json
from pathlib import Path

from scripts.build_matbench_glass_canary import build as build_snapshot
from scripts.build_matbench_glass_fixed_prior import build


ROOT = Path(__file__).resolve().parents[1]
DATA = Path(r"D:\My work\datasets\matbench")


def test_glass_prior_is_actionable_source_grounded_and_native_blind(
    tmp_path: Path,
) -> None:
    snapshot = tmp_path / "snapshot"
    build_snapshot(
        source=DATA / "matbench_glass.json.gz",
        split_source=DATA / "matbench_v0.1_validation.json",
        output=snapshot,
        launcher=ROOT / "scripts" / "matbench_classification_owner_launcher.py",
    )
    prior_root = tmp_path / "prior"
    report = build(
        prior_root,
        snapshot=snapshot,
        metadata=DATA / "matminer_dataset_metadata.json",
        matbench_doc=DATA / "prior_sources" / "matbench_paper.html",
        ward_doc=DATA / "prior_sources" / "ward2016.html",
        ensemble_doc=DATA / "prior_sources" / "ensemble.html",
        linear_doc=DATA / "prior_sources" / "linear_model.html",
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
        "P_additive_element_effects_sufficient",
        "P_elemental_descriptors_informative",
        "P_nonlinear_composition_response_material",
        "P_sample_balance_intervention_critical",
    }
    assert "training rows: 3408" in source_text
    assert "native canary" not in source_text
    assert "pairwise elemental co-occurrence" not in source_text
    assert "0.862" not in source_text
