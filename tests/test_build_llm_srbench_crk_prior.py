from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.build_llm_srbench_crk_prior import SOURCE_SPECS, build_crk_prior


def test_builds_separated_direct_probability_arms(tmp_path: Path) -> None:
    source_root = tmp_path / "sources"
    source_root.mkdir()
    for spec in SOURCE_SPECS:
        xml = (
            "<article><body><sec><p>Context before.</p><p>"
            + spec["quote"]
            + "</p></sec></body></article>"
        )
        (source_root / f"{spec['pmcid']}.xml").write_text(xml, encoding="utf-8")
    cases = [
        {
            "task_id_sha256": hashlib.sha256(f"C{i}".encode()).hexdigest(),
            "state": "true" if i < 17 else "false",
        }
        for i in range(18)
    ]
    calibration = {
        "contract_version": "egab.llm_srbench_crk_calibration.v1",
        "status": "admitted",
        "property_id": "P_standard_mass_action_is_ood_insufficient",
        "samples_sha256": "a" * 64,
        "cases_controller_private": cases,
        "prior_usability": {
            "contract_version": "egab.prior_usability_gate.v1",
            "status": "admitted",
        },
    }
    calibration_path = tmp_path / "calibration.json"
    calibration_path.write_text(json.dumps(calibration), encoding="utf-8")

    report = build_crk_prior(
        output_root=tmp_path / "output",
        calibration_result=calibration_path,
        source_xml_dir=source_root,
        task_id="anonymous-crk-development-v1",
    )

    assert report["probability_true"] == pytest.approx(18 / 20)
    assert report["prior_delivery_mode"] == "direct_probability"
    arms = tmp_path / "output" / "arms"
    prior = json.loads(
        (arms / "LITERATURE_PRIOR" / "task_start_prior.json").read_text()
    )
    assert prior["properties"][0]["probability_true"] == pytest.approx(18 / 20)
    assert not (arms / "NATIVE" / "task_start_prior.json").exists()
    assert not (arms / "EVIDENCE_ONLY" / "task_start_prior.json").exists()
    reference = json.loads(
        (tmp_path / "output" / "prior_package" / "reference_class_cases.json").read_text()
    )
    assert "chem_react generation process" in reference["reference_class_rule"]
    scope = json.loads(
        (
            tmp_path
            / "output"
            / "prior_package"
            / "empirical_calibration_scope.json"
        ).read_text()
    )
    assert scope["reference_class_id"] == "lsr-synth-chem-react-v1"
    public_text = "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in arms.rglob("*")
        if path.is_file() and "_controller" not in path.parts
    )
    assert "PRIVATE-" not in public_text
    assert "C0" not in public_text


def test_rejects_crk_prior_without_usable_visible_proxy(tmp_path: Path) -> None:
    calibration_path = tmp_path / "calibration.json"
    calibration_path.write_text(
        json.dumps(
            {
                "contract_version": "egab.llm_srbench_crk_calibration.v1",
                "status": "admitted",
                "property_id": "P_standard_mass_action_is_ood_insufficient",
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="predictive agent-visible proxy"):
        build_crk_prior(
            output_root=tmp_path / "output",
            calibration_result=calibration_path,
            source_xml_dir=tmp_path / "unused",
            task_id="must-not-build",
        )
