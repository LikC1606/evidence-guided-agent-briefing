from __future__ import annotations

import ast
import hashlib
import json
from pathlib import Path

import pandas as pd
import pytest

from scripts.freeze_priorbench_v1_selection import (
    _direct_zenodo_pair_metadata,
    _verified_direct_pair_cache,
    acquire_ucr_pair,
    calibration_audit,
    inspect_pmlb_truth_table,
    inspect_ucr_pair,
    parse_aeon_catalog,
    select_ucr_tasks,
    verify_reference_audit_provenance,
)


def _ts(rows: list[tuple[list[float], str]], classes: list[str]) -> bytes:
    length = len(rows[0][0])
    body = "\n".join(
        ",".join(str(value) for value in values) + ":" + label
        for values, label in rows
    )
    return (
        "@problemName fixture\n"
        "@timestamps false\n"
        "@missing false\n"
        "@univariate true\n"
        "@equalLength true\n"
        f"@seriesLength {length}\n"
        f"@classLabel true {' '.join(classes)}\n"
        "@data\n"
        f"{body}\n"
    ).encode("utf-8")


def test_parse_aeon_catalog_uses_literal_assignments() -> None:
    source = b'''\nunivariate_equal_length = ["Alpha", "Beta"]\ntsc_zenodo = {"Alpha": 101, "Beta": 202}\n'''
    assert parse_aeon_catalog(source) == [("Alpha", 101), ("Beta", 202)]
    with pytest.raises(ValueError, match="record is missing"):
        parse_aeon_catalog(
            b'univariate_equal_length = ["Alpha"]\ntsc_zenodo = {}\n'
        )


def test_ucr_inspection_accepts_small_binary_equal_length_pair() -> None:
    train = [([float(i), float(i + 1)], str(i % 2)) for i in range(20)]
    test = [([float(i + 20), float(i + 21)], str(i % 2)) for i in range(20)]
    report = inspect_ucr_pair(
        name="Fixture",
        record_id=123,
        train_content=_ts(train, ["0", "1"]),
        test_content=_ts(test, ["0", "1"]),
    )
    assert report["eligible"] is True
    assert report["train_rows"] == 20
    assert report["test_rows"] == 20
    assert report["series_length"] == 2
    assert len(report["train_sha256"]) == 64


def test_ucr_inspection_rejects_multiclass_and_missing_values() -> None:
    rows = [([float(i), float(i + 1)], str(i % 3)) for i in range(21)]
    multiclass = inspect_ucr_pair(
        name="Multi",
        record_id=456,
        train_content=_ts(rows, ["0", "1", "2"]),
        test_content=_ts(rows, ["0", "1", "2"]),
    )
    assert multiclass["eligible"] is False
    assert "not_binary" in multiclass["reasons"]

    missing = _ts(rows, ["0", "1", "2"]).replace(b"0.0,1.0:0", b"?,1.0:0")
    report = inspect_ucr_pair(
        name="Missing",
        record_id=789,
        train_content=missing,
        test_content=_ts(rows, ["0", "1", "2"]),
    )
    assert report["eligible"] is False
    assert "missing values" in report["reasons"][0]


def test_ucr_inspection_can_use_a_prospectively_expanded_length_limit() -> None:
    rows = [([float(i)] * 12, str(i % 2)) for i in range(20)]
    strict = inspect_ucr_pair(
        name="Long",
        record_id=1,
        train_content=_ts(rows, ["0", "1"]),
        test_content=_ts(rows, ["0", "1"]),
        maximum_series_length=10,
    )
    expanded = inspect_ucr_pair(
        name="Long",
        record_id=1,
        train_content=_ts(rows, ["0", "1"]),
        test_content=_ts(rows, ["0", "1"]),
        maximum_series_length=12,
    )
    assert "series_length_above_cpu_proxy" in strict["reasons"]
    assert expanded["eligible"] is True


def test_ucr_selection_audits_catalog_entry_missing_from_both_repositories(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    train = _ts([([float(i)], str(i % 2)) for i in range(20)], ["0", "1"])
    test = _ts([([float(i + 20)], str(i % 2)) for i in range(20)], ["0", "1"])
    monkeypatch.setattr(
        "scripts.freeze_priorbench_v1_selection.parse_aeon_catalog",
        lambda _source: [("Missing", 1), ("Fixture", 2)],
    )
    monkeypatch.setattr(
        "scripts.freeze_priorbench_v1_selection._selection_key",
        lambda _family, name, _commit, **_kwargs: {
            "Missing": "0",
            "Fixture": "1",
        }[name],
    )
    monkeypatch.setattr(
        "scripts.freeze_priorbench_v1_selection._git_lfs_pointer",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(ValueError("missing")),
    )

    def frozen_aeon_blob(_repository: Path, _commit: str, path: str) -> bytes:
        if "Missing" in path:
            raise ValueError("missing")
        return train if path.endswith("_TRAIN.ts") else test

    monkeypatch.setattr(
        "scripts.freeze_priorbench_v1_selection._git_blob", frozen_aeon_blob
    )
    selected, audit = select_ucr_tasks(
        aeon_source=b"unused",
        aeon_repository=tmp_path / "aeon",
        sktime_repository=tmp_path / "sktime",
        cache_root=tmp_path / "cache",
        target_exclusions=set(),
        selection_count=1,
    )

    assert selected[0]["dataset"] == "Fixture"
    assert audit[0]["dataset"] == "Missing"
    assert audit[0]["reasons"] == ["source_unavailable_at_frozen_commits"]
    assert len(audit[0]["source_acquisition"]["attempted_sources"]) == 2


def test_direct_zenodo_pair_cache_is_checksum_verified(tmp_path: Path) -> None:
    train = _ts([([float(i)], str(i % 2)) for i in range(20)], ["0", "1"])
    test = _ts([([float(i + 20)], str(i % 2)) for i in range(20)], ["0", "1"])
    cache = tmp_path / "Fixture"
    cache.mkdir()
    (cache / "Fixture_TRAIN.ts").write_bytes(train)
    (cache / "Fixture_TEST.ts").write_bytes(test)
    metadata = {
        "layout": "direct_ts_pair",
        "files": {
            "train": {
                "checksum": f"md5:{hashlib.md5(train, usedforsecurity=False).hexdigest()}",
                "download_url": "unused",
            },
            "test": {
                "checksum": f"md5:{hashlib.md5(test, usedforsecurity=False).hexdigest()}",
                "download_url": "unused",
            },
        },
    }
    loaded_train, loaded_test, acquisition = acquire_ucr_pair(
        name="Fixture", record_id=1, cache_root=tmp_path, archive=metadata
    )
    assert loaded_train == train
    assert loaded_test == test
    assert acquisition["cache_hit"] is True


def test_direct_zenodo_urls_do_not_depend_on_record_metadata_api() -> None:
    metadata = _direct_zenodo_pair_metadata(11197968, "Fixture Name")
    assert metadata["layout"] == "direct_ts_pair"
    assert metadata["files"]["train"]["download_url"] == (
        "https://zenodo.org/records/11197968/files/"
        "Fixture%20Name_TRAIN.ts?download=1"
    )
    assert metadata["files"]["train"]["api_content_url"].endswith(
        "Fixture%20Name_TRAIN.ts/content"
    )
    assert metadata["files"]["test"]["checksum"] == ""


def test_direct_pair_without_api_checksum_uses_integrity_sidecar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    train = _ts([([float(i)], str(i % 2)) for i in range(20)], ["0", "1"])
    test = _ts([([float(i + 20)], str(i % 2)) for i in range(20)], ["0", "1"])
    payloads = iter((train, test))
    monkeypatch.setattr(
        "scripts.freeze_priorbench_v1_selection._request_bytes",
        lambda _url, **_kwargs: next(payloads),
    )
    metadata = _direct_zenodo_pair_metadata(123, "Fixture")
    _, _, first = acquire_ucr_pair(
        name="Fixture", record_id=123, cache_root=tmp_path, archive=metadata
    )
    assert first["cache_hit"] is False

    monkeypatch.setattr(
        "scripts.freeze_priorbench_v1_selection._request_bytes",
        lambda _url, **_kwargs: pytest.fail("verified cache should avoid network"),
    )
    loaded_train, loaded_test, second = acquire_ucr_pair(
        name="Fixture", record_id=123, cache_root=tmp_path, archive=metadata
    )
    assert loaded_train == train
    assert loaded_test == test
    assert second["cache_hit"] is True
    assert _verified_direct_pair_cache(tmp_path, name="Fixture", record_id=123)


def test_verified_direct_pair_cache_rejects_modified_bytes(tmp_path: Path) -> None:
    train = _ts([([float(i)], str(i % 2)) for i in range(20)], ["0", "1"])
    test = _ts([([float(i + 20)], str(i % 2)) for i in range(20)], ["0", "1"])
    cache = tmp_path / "Fixture"
    cache.mkdir()
    (cache / "Fixture_TRAIN.ts").write_bytes(train)
    (cache / "Fixture_TEST.ts").write_bytes(test)
    (cache / "SOURCE_INTEGRITY.json").write_text(
        json.dumps(
            {
                "record_id": 123,
                "train_sha256": hashlib.sha256(train).hexdigest(),
                "test_sha256": hashlib.sha256(test).hexdigest(),
            }
        ),
        encoding="utf-8",
    )
    assert _verified_direct_pair_cache(tmp_path, name="Fixture", record_id=123)
    (cache / "Fixture_TEST.ts").write_bytes(test + b"changed")
    assert not _verified_direct_pair_cache(tmp_path, name="Fixture", record_id=123)


def test_pmlb_truth_table_requires_complete_deterministic_binary_map() -> None:
    frame = pd.DataFrame(
        [
            {"a": a, "b": b, "target": a ^ b}
            for a in (0, 1)
            for b in (0, 1)
        ]
    )
    accepted = inspect_pmlb_truth_table(frame, dataset="xor")
    assert accepted["eligible"] is True
    assert accepted["unique_inputs"] == 4

    incomplete = inspect_pmlb_truth_table(frame.iloc[:-1], dataset="incomplete")
    assert incomplete["eligible"] is False
    assert "not_complete_binary_truth_table" in incomplete["reasons"]

    conflicting = pd.concat(
        [frame, pd.DataFrame([{"a": 0, "b": 0, "target": 1}])],
        ignore_index=True,
    )
    rejected = inspect_pmlb_truth_table(conflicting, dataset="conflicting")
    assert rejected["eligible"] is False
    assert "conflicting_labels_for_same_input" in rejected["reasons"]


@pytest.mark.parametrize(
    ("states", "probability", "direction", "minimum", "maximum"),
    [
        (["true"] * 2 + ["false"] * 6, 0.3, "below_half", 2 / 9, 3 / 9),
        (["true"] * 7 + ["false"] * 3, 2 / 3, "above_half", 7 / 11, 8 / 11),
    ],
)
def test_calibration_audit_reports_beta_loo_stability_and_brier(
    states: list[str],
    probability: float,
    direction: str,
    minimum: float,
    maximum: float,
) -> None:
    diagnostics = [
        {"dataset": f"source-{index}", "state": state}
        for index, state in enumerate(states)
    ]
    audit = calibration_audit(diagnostics)
    assert audit["probability_true"] == pytest.approx(probability)
    assert audit["direction"] == direction
    assert audit["non_neutral"] is True
    assert audit["leave_one_source_direction_stable"] is True
    assert audit["leave_one_source_probability_min"] == pytest.approx(minimum)
    assert audit["leave_one_source_probability_max"] == pytest.approx(maximum)
    assert 0.0 <= audit["leave_one_source_brier"] <= 1.0
    assert 0.0 <= audit["leave_one_source_reliability_gap"] <= 1.0


def test_reference_audit_is_bound_to_frozen_case_states(tmp_path: Path) -> None:
    source = tmp_path / "reference_class_cases.json"
    source.write_text(
        json.dumps(
            {
                "factors": [
                    {
                        "cases": [
                            {"source_id": "S001", "state": "true"},
                            {"source_id": "S002", "state": "false"},
                        ]
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    audit = {
        "target_agent_outcomes_seen": False,
        "source_reference_class_cases": str(source),
        "source_reference_class_cases_sha256": hashlib.sha256(
            source.read_bytes()
        ).hexdigest(),
        "diagnostics": [
            {"source_id": "S001", "state": "true"},
            {"source_id": "S002", "state": "false"},
        ],
    }
    verify_reference_audit_provenance(audit)
    audit["diagnostics"][1]["state"] = "true"
    with pytest.raises(ValueError, match="states differ"):
        verify_reference_audit_provenance(audit)


def test_test_module_does_not_import_target_outcome_code() -> None:
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    imported = {
        alias.name
        for node in ast.walk(tree)
        if isinstance(node, ast.Import)
        for alias in node.names
    }
    assert not {name for name in imported if "analyze" in name or "result" in name}
