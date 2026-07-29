from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts import analyze_priorbench_v2_property_calibration as module
from scripts.freeze_priorbench_v2_heldout_selection import CONTRACT


def test_posthoc_property_audit_separates_calibration_from_efficacy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    selection = {
        "contract_version": CONTRACT,
        "task_count": 6,
        "prior_calibration": {
            "ucr": {"probability_true": 0.3},
            "pmlb": {"probability_true": 2 / 3},
        },
        "families": {
            "ucr": {
                "selected_tasks": [
                    {
                        "task_id": f"sequence-{index}",
                        "dataset": f"UCR{index}",
                        "zenodo_record_id": index,
                        "train_sha256": f"train-{index}",
                        "test_sha256": f"test-{index}",
                    }
                    for index in range(1, 4)
                ]
            },
            "boolean": {
                "selected_tasks": [
                    {
                        "task_id": "rule-1",
                        "generator_family": "parity",
                        "latent_state": "true",
                    },
                    {
                        "task_id": "rule-2",
                        "generator_family": "multiplexer",
                        "latent_state": "true",
                    },
                    {
                        "task_id": "rule-3",
                        "generator_family": "additive",
                        "latent_state": "false",
                    },
                ]
            },
        },
    }
    selection_path = tmp_path / "selection.json"
    selection_path.write_text(json.dumps(selection), encoding="utf-8")

    def fake_diagnose(root: Path, spec: module.UCRSpec) -> dict[str, object]:
        index = int(spec.name.removeprefix("UCR"))
        state = "true" if index == 1 else "false"
        gain = 0.04 if state == "true" else 0.01
        return {
            "state": state,
            "train_sha256": f"train-{index}",
            "test_sha256": f"test-{index}",
            "raw_additive_auc": 0.5,
            "ordered_summary_auc": 0.5 + gain,
            "ordered_summary_gain": gain,
            "material_gain_threshold": 0.03,
            "protocol": "fixed-test-protocol",
        }

    monkeypatch.setattr(module, "_diagnose", fake_diagnose)
    report = module.analyze_property_calibration(
        selection_path=selection_path, ucr_source_root=tmp_path
    )

    assert report["status"] == "complete_post_hoc_development_only"
    assert report["target_outcomes_seen"] is True
    assert report["confirmatory_claim_eligible"] is False
    assert report["families"]["ucr_sequence"]["true_count"] == 1
    assert report["families"]["boolean_rule"]["literature_brier"] == pytest.approx(
        2 / 9
    )
    assert report["overall"]["uniform_brier"] == 0.25
    assert report["interpretation_limits"]


def test_property_audit_rejects_ucr_hash_drift(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    selection = {
        "contract_version": CONTRACT,
        "task_count": 6,
        "prior_calibration": {
            "ucr": {"probability_true": 0.3},
            "pmlb": {"probability_true": 2 / 3},
        },
        "families": {
            "ucr": {
                "selected_tasks": [
                    {
                        "task_id": f"sequence-{index}",
                        "dataset": f"UCR{index}",
                        "zenodo_record_id": index,
                        "train_sha256": "expected",
                        "test_sha256": "expected",
                    }
                    for index in range(3)
                ]
            },
            "boolean": {
                "selected_tasks": [
                    {
                        "task_id": f"rule-{index}",
                        "generator_family": "rule",
                        "latent_state": "true",
                    }
                    for index in range(3)
                ]
            },
        },
    }
    selection_path = tmp_path / "selection.json"
    selection_path.write_text(json.dumps(selection), encoding="utf-8")
    monkeypatch.setattr(
        module,
        "_diagnose",
        lambda root, spec: {
            "state": "false",
            "train_sha256": "drifted",
            "test_sha256": "expected",
        },
    )

    with pytest.raises(ValueError, match="TRAIN hash mismatch"):
        module.analyze_property_calibration(
            selection_path=selection_path, ucr_source_root=tmp_path
        )
