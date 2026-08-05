from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.build_llm_srbench_matsci_prior import (
    SOURCE_SPECS,
    build_matsci_prior,
)


def test_builds_open_space_matsci_prior_arms(tmp_path: Path) -> None:
    source_root = tmp_path / "sources"
    source_root.mkdir()
    spec = SOURCE_SPECS[0]
    (source_root / f"{spec['source_key']}.pdf").write_bytes(b"%PDF-1.4 fixture")
    (source_root / f"{spec['source_key']}_plain.txt").write_text(
        "Context before.\n" + spec["quote"] + "\nContext after.\n",
        encoding="utf-8",
    )
    cases = [
        {
            "task_id_sha256": hashlib.sha256(f"C{i}".encode()).hexdigest(),
            "state": "true" if i < 10 else "false",
        }
        for i in range(12)
    ]
    calibration = {
        "contract_version": "egab.llm_srbench_matsci_calibration.v2",
        "status": "admitted",
        "property_id": "P_stress_response_is_ood_nonaffine",
        "samples_sha256": "a" * 64,
        "cases_controller_private": cases,
        "prior_usability": {
            "contract_version": "egab.prior_usability_gate.v1",
            "status": "admitted",
        },
    }
    calibration_path = tmp_path / "calibration.json"
    calibration_path.write_text(json.dumps(calibration), encoding="utf-8")

    report = build_matsci_prior(
        output_root=tmp_path / "output",
        calibration_result=calibration_path,
        source_dir=source_root,
        task_id="anonymous-matsci-development-v1",
    )

    assert report["probability_true"] == pytest.approx(11 / 14)
    assert report["proposal_space"] == "open_equation_program"
    arms = tmp_path / "output" / "arms"
    card = json.loads(
        (arms / "LITERATURE_PRIOR" / "task_start_prior.json").read_text()
    )
    prop = card["properties"][0]
    assert prop["property_id"] == "P_stress_response_is_ood_nonaffine"
    assert prop["probability_true"] == pytest.approx(11 / 14)
    assert "non-affine" in prop["property"]
    assert not (arms / "NATIVE" / "task_start_prior.json").exists()
    assert not (arms / "EVIDENCE_ONLY" / "task_start_prior.json").exists()

    prior_text = json.dumps(card, ensure_ascii=False).lower()
    assert "epsilon*t" not in prior_text
    assert "johnson-cook" not in prior_text
    assert "candidate list" not in prior_text
    assert "official ood" not in prior_text
    parsed = (
        tmp_path
        / "output"
        / "prior_package"
        / "sources"
        / "L001"
        / "parsed.md"
    ).read_text(encoding="utf-8")
    evidence = json.loads(
        (tmp_path / "output" / "prior_package" / "evidence.json").read_text()
    )
    row = evidence["evidence"][0]
    locator = row["locator"]
    assert parsed[locator["character_start"] : locator["character_end"]] == row["quote"]


def test_rejects_matsci_prior_without_usable_visible_proxy(tmp_path: Path) -> None:
    calibration_path = tmp_path / "calibration.json"
    calibration_path.write_text(
        json.dumps(
            {
                "contract_version": "egab.llm_srbench_matsci_calibration.v2",
                "status": "admitted",
                "property_id": "P_stress_response_is_ood_nonaffine",
                "prior_usability": {
                    "contract_version": "egab.prior_usability_gate.v1",
                    "status": "abstain",
                },
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="predictive agent-visible proxy"):
        build_matsci_prior(
            output_root=tmp_path / "output",
            calibration_result=calibration_path,
            source_dir=tmp_path / "unused",
            task_id="anonymous-matsci-development-v1",
        )
