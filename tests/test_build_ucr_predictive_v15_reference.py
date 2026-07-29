from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from scripts.build_ucr_predictive_v15_reference import (
    _load_protocol,
    diagnose_arrays,
    validate_protocol,
)
from scripts.freeze_priorbench_v1_selection import AEON_COMMIT, _selection_key


def _protocol() -> dict[str, object]:
    return {
        "contract_version": "egab.ucr_predictive_v15_protocol.v1",
        "status": "frozen_before_target_profile_or_target_agent_call",
        "reference_datasets": [{"dataset": "R1", "zenodo_record_id": 1}],
        "calibration_datasets": [{"dataset": "C1", "zenodo_record_id": 2}],
        "factors": [
            {"factor_id": "P001", "material_gain_threshold": 0.03},
            {"factor_id": "P002", "material_gain_threshold": 0.03},
        ],
        "target_selection": {"exclusions": ["R1", "C1"]},
        "experiment": {
            "target_profile_seen": False,
            "target_outcomes_seen": False,
            "treatment_outcomes_seen": False,
        },
    }


def test_protocol_rejects_source_overlap() -> None:
    protocol = _protocol()
    protocol["calibration_datasets"] = [{"dataset": "R1", "zenodo_record_id": 2}]
    assert "reference and calibration datasets overlap" in validate_protocol(protocol)


def test_protocol_rejects_target_information() -> None:
    protocol = _protocol()
    protocol["experiment"]["target_profile_seen"] = True
    assert "UCR V15 protocol contains target information" in validate_protocol(protocol)


def test_diagnostics_are_deterministic_and_expose_nonlinearity() -> None:
    generator = np.random.default_rng(7)
    train = generator.normal(size=(240, 40))
    test = generator.normal(size=(160, 40))
    train_y = ((train[:, 0] * train[:, 1]) > 0).astype(int)
    test_y = ((test[:, 0] * test[:, 1]) > 0).astype(int)
    first = diagnose_arrays(train, train_y, test, test_y)
    second = diagnose_arrays(train, train_y, test, test_y)
    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)
    assert first["P002"]["state_gain"] > 0.03
    assert first["P002"]["state"] == "true"
    assert isinstance(first["P001"]["signal_present"], bool)


def test_protocol_file_remains_outcome_blind() -> None:
    path = Path(__file__).parents[1] / "docs" / "egab-v15-ucr-prospective-protocol.json"
    protocol = _load_protocol(path)
    assert validate_protocol(protocol) == []


def test_v4_queue_protocol_is_frozen_before_new_target_access() -> None:
    path = (
        Path(__file__).parents[1]
        / "docs"
        / "egab-v15-ucr-prospective-protocol-v4.json"
    )
    protocol = _load_protocol(path)
    assert validate_protocol(protocol) == []
    assert protocol["target_selection"]["selection_count"] == 6
    assert protocol["sequential_admission"]["required_admitted_targets"] == 3
    assert protocol["experiment"]["treatment_outcomes_seen"] is False


def test_v5_queue_protocol_binds_the_metadata_only_v4_failure() -> None:
    path = (
        Path(__file__).parents[1]
        / "docs"
        / "egab-v15-ucr-prospective-protocol-v5.json"
    )
    protocol = _load_protocol(path)
    assert validate_protocol(protocol) == []
    assert protocol["target_selection"]["selection_count"] == 5
    assert protocol["sequential_admission"]["maximum_screened_targets"] == 5
    assert protocol["experiment"]["target_profile_seen"] is False


def test_v6_extension_changes_only_the_resource_envelope() -> None:
    path = (
        Path(__file__).parents[1]
        / "docs"
        / "egab-v15-ucr-prospective-protocol-v6.json"
    )
    protocol = _load_protocol(path)
    assert validate_protocol(protocol) == []
    eligibility = protocol["target_selection"]["eligibility"]
    assert eligibility["minimum_official_train_rows"] == 100
    assert eligibility["minimum_public_rows"] == 20
    assert eligibility["minimum_official_test_rows"] == 50
    assert eligibility["maximum_series_length"] == 2048
    assert protocol["sequential_admission"]["required_admitted_targets"] == 1


def test_v15_selection_namespace_changes_the_hash_key() -> None:
    native = _selection_key("ucr", "Example", AEON_COMMIT)
    v15 = _selection_key(
        "ucr",
        "Example",
        AEON_COMMIT,
        namespace="egab-v15-ucr-core-20260727",
    )
    assert native != v15
    assert v15 == "cabd67bd9dbdbebfe967ebad049ccb6d1649f69f7147357e18a47b1699dc5bbb"
