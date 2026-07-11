import copy
import hashlib
import json
from pathlib import Path

import pytest

from scripts.calibrate_external_symbolic_catalog import (
    calibrate_candidates,
    load_selection_config,
    select_catalog,
    selection_audit,
)
from scripts.external_symbolic_catalog import behavior_fingerprint, expression_hash, validate_catalog_payload
from scripts.symbolic_strategy_contract import ALLOWED_FAMILIES


SOURCE_COMMIT = "7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68"
ROOT = Path(__file__).resolve().parents[1]
SELECTION_CONFIG = ROOT / "configs" / "external_symbolic_catalog_selection.json"
ORACLE_FAMILIES = ["linear", "polynomial", "product", "rational", "trigonometric", "separable", "ode_polynomial"]


def source_candidate(index: int, *, family: str = "feynman", expression: str | None = None) -> dict:
    expression = expression or f"x0 + {index + 1}*x1"
    domains = {
        "train": {"x0": [-0.6, 0.6], "x1": [-0.6, 0.6]},
        "validation": {"x0": [-0.8, 0.8], "x1": [-0.8, 0.8]},
        "hidden": {"x0": [-1.0, 1.0], "x1": [-1.0, 1.0]},
    }
    return {
        "problem_id": f"pmlb-dataset_{index:03d}",
        "source": {
            "family": family,
            "dataset_name": f"dataset_{index:03d}",
            "repository_url": "https://github.com/EpistasisLab/pmlb",
            "source_commit": SOURCE_COMMIT,
            "metadata_url": (
                "https://github.com/EpistasisLab/pmlb/blob/"
                f"{SOURCE_COMMIT}/datasets/dataset_{index:03d}/metadata.yaml"
            ),
            "metadata_sha256": hashlib.sha256(f"metadata-{index}".encode()).hexdigest(),
            "paper_url": "https://arxiv.org/abs/1905.11481",
            "official_source_url": "https://space.mit.edu/home/tegmark/aifeynman.html",
        },
        "license": {
            "name": "MIT",
            "url": f"https://github.com/EpistasisLab/pmlb/blob/{SOURCE_COMMIT}/LICENSE",
            "redistribution_note": "Generated samples only; no source rows are redistributed.",
        },
        "equation": {
            "original": f"y = {expression}",
            "canonical": expression,
            "normalization_notes": ["Renamed source variables to canonical xN names."],
        },
        "variables": [
            {"source_name": "a", "canonical_name": "x0"},
            {"source_name": "b", "canonical_name": "x1"},
        ],
        "sampling": {
            "sampler": "uniform",
            "seed": 20260711 + index,
            "target_noise": 0.0,
            "row_counts": {"train": 96, "validation": 96, "hidden": 192},
            "domain_source": "declared_metadata_ranges",
            "train_domain_fraction": 0.6,
            "validation_domain_fraction": 0.8,
            "domains": domains,
        },
        "hashes": {
            "expression_sha256": expression_hash(expression, ["x0", "x1"]),
            "behavior_sha256": behavior_fingerprint(expression, ["x0", "x1"], domains["hidden"]),
        },
        "source_tags": {"source_family": family, "operators": ["add", "multiply"], "variable_count": 2},
    }


def calibrated_candidate(index: int) -> dict:
    source_family = "strogatz" if index < 14 else "feynman"
    oracle_family = ORACLE_FAMILIES[index % len(ORACLE_FAMILIES)]
    row = source_candidate(index, family=source_family)
    family_results = []
    for family in sorted(ALLOWED_FAMILIES):
        solved = family == oracle_family or (family == "linear" and index < 8)
        family_results.append(
            {
                "family": family,
                "solved": solved,
                "hidden_nmse": 1e-12 if solved else 0.2 + index / 1000,
                "validation_nmse": 1e-12 if solved else 0.15 + index / 1000,
                "complexity": 9 if solved else 3,
                "runtime_seconds": 0.01,
                "expression": row["equation"]["canonical"] if solved else "0",
            }
        )
    row["family_results"] = family_results
    row["oracle"] = next(result for result in family_results if result["family"] == oracle_family)
    if index < 12:
        wrong_family = "trigonometric" if oracle_family != "trigonometric" else "exp_log"
        row["plausible_wrong_family"] = next(result for result in family_results if result["family"] == wrong_family)
        row["plausible_wrong_family"]["solved"] = True
        row["plausible_wrong_family"]["hidden_nmse"] = 1e-12
    else:
        row["plausible_wrong_family"] = next(result for result in family_results if not result["solved"])
    row["generic_fallback"] = copy.deepcopy(
        next(result for result in family_results if result["family"] == "polynomial")
    )
    row["generic_fallback"]["solved"] = index < 8
    row["generic_fallback"]["hidden_nmse"] = 1e-12 if index < 8 else 0.2
    row["calibration_runtime_seconds"] = 0.09
    return row


def test_calibration_labels_oracle_and_wrong_family(tmp_path: Path) -> None:
    source_audit = {
        "contract_version": "egab.external_symbolic_source_audit.v1",
        "source_commit": SOURCE_COMMIT,
        "candidates": [source_candidate(0, expression="x0**2 + x1")],
        "excluded": [],
    }
    source_path = tmp_path / "source_audit.json"
    source_path.write_text(json.dumps(source_audit), encoding="utf-8")

    report = calibrate_candidates(source_path, tmp_path / "work", seed=20260711)
    row = report["candidates"][0]

    assert row["oracle"]["solved"] is True
    assert row["oracle"]["family"] in {"polynomial", "product", "ode_polynomial"}
    assert row["oracle"]["hidden_nmse"] <= 1e-6
    assert row["plausible_wrong_family"]["family"] == "linear"
    assert row["plausible_wrong_family"]["solved"] is False


def test_strogatz_polynomial_prefers_dynamics_oracle_over_broader_family(tmp_path: Path) -> None:
    source_audit = {
        "contract_version": "egab.external_symbolic_source_audit.v1",
        "source_commit": SOURCE_COMMIT,
        "candidates": [source_candidate(1, family="strogatz", expression="x0**2 + x0*x1 + x1")],
        "excluded": [],
    }

    report = calibrate_candidates(source_audit, tmp_path / "work", seed=20260711)

    assert report["candidates"][0]["oracle"]["family"] == "ode_polynomial"


def test_calibration_retains_generic_anchor_for_catalog_level_ceiling_gate(tmp_path: Path) -> None:
    source_audit = {
        "contract_version": "egab.external_symbolic_source_audit.v1",
        "source_commit": SOURCE_COMMIT,
        "candidates": [source_candidate(2, expression="2*x0 - 0.5*x1")],
        "excluded": [],
    }

    report = calibrate_candidates(source_audit, tmp_path / "work", seed=20260711)

    assert report["candidate_count"] == 1
    assert report["candidates"][0]["generic_fallback"]["solved"] is True


def test_selection_is_deterministic_and_exactly_12_30() -> None:
    calibration = {
        "contract_version": "egab.external_symbolic_calibration.v1",
        "source_commit": SOURCE_COMMIT,
        "candidates": [calibrated_candidate(index) for index in range(42)],
        "excluded": [],
    }
    config = load_selection_config(SELECTION_CONFIG)

    first = select_catalog(calibration, config)
    second = select_catalog(calibration, config)

    assert first == second
    assert sum(row["split"] == "development" for row in first["problems"]) == 12
    assert sum(row["split"] == "evaluation" for row in first["problems"]) == 30
    assert sum(row["source"]["family"] == "strogatz" for row in first["problems"]) == 14
    assert validate_catalog_payload(first, require_production_counts=True) == []


def test_selection_fails_instead_of_relaxing_family_gate() -> None:
    calibration = {
        "contract_version": "egab.external_symbolic_calibration.v1",
        "source_commit": SOURCE_COMMIT,
        "candidates": [calibrated_candidate(index) for index in range(42)],
        "excluded": [],
    }
    for row in calibration["candidates"]:
        row["oracle"] = next(result for result in row["family_results"] if result["family"] == "linear")
        row["oracle"]["solved"] = True
    config = load_selection_config(SELECTION_CONFIG)

    with pytest.raises(ValueError, match="at least four executor families"):
        select_catalog(calibration, config)


def test_selection_rejects_symbolic_duplicates() -> None:
    candidates = [calibrated_candidate(index) for index in range(42)]
    candidates[-1]["hashes"] = copy.deepcopy(candidates[0]["hashes"])
    calibration = {
        "contract_version": "egab.external_symbolic_calibration.v1",
        "source_commit": SOURCE_COMMIT,
        "candidates": candidates,
        "excluded": [],
    }

    with pytest.raises(ValueError, match="insufficient unique eligible candidates"):
        select_catalog(calibration, load_selection_config(SELECTION_CONFIG))


def test_selection_uses_ranked_reserves_to_pass_fixed_family_ceiling() -> None:
    candidates = [calibrated_candidate(index) for index in range(47)]
    for row in candidates:
        separable = next(result for result in row["family_results"] if result["family"] == "separable")
        separable["solved"] = row["source"]["family"] == "strogatz" or int(row["source"]["dataset_name"].split("_")[-1]) < 30
    calibration = {
        "contract_version": "egab.external_symbolic_calibration.v1",
        "source_commit": SOURCE_COMMIT,
        "candidates": candidates,
        "excluded": [],
    }

    catalog = select_catalog(calibration, load_selection_config(SELECTION_CONFIG))

    selected_ids = {row["source"]["dataset_name"] for row in catalog["problems"]}
    selected_rows = [row for row in candidates if row["source"]["dataset_name"] in selected_ids]
    separable_solved = sum(
        next(result for result in row["family_results"] if result["family"] == "separable")["solved"]
        for row in selected_rows
    )
    assert separable_solved / 42 <= 0.70
    assert any(f"dataset_{index:03d}" in selected_ids for index in range(42, 47))


def test_selection_config_freezes_paper_gates() -> None:
    config = load_selection_config(SELECTION_CONFIG)

    assert config["target_counts"] == {
        "development": 12,
        "evaluation": 30,
        "feynman": 28,
        "strogatz": 14,
    }
    assert config["limits"]["max_features"] == 256
    assert config["calibration"]["family_discriminative_rate_min"] == 0.60


def test_selection_audit_exposes_all_predeclared_gates_and_split_summary() -> None:
    calibration = {
        "contract_version": "egab.external_symbolic_calibration.v1",
        "source_commit": SOURCE_COMMIT,
        "candidates": [calibrated_candidate(index) for index in range(42)],
        "excluded": [{"dataset_name": "excluded-source", "reason": "oracle_unsolved"}],
    }
    config = load_selection_config(SELECTION_CONFIG)
    catalog = select_catalog(calibration, config)

    audit = selection_audit(calibration, catalog, config)

    assert audit["status"] == "passed"
    assert audit["gates"] and all(audit["gates"].values())
    assert audit["split_summary"]["development_count"] == 12
    assert audit["split_summary"]["evaluation_count"] == 30
    assert audit["exclusions"] == calibration["excluded"]
    assert audit["replacement_count"] == 0
    assert 0.6 <= audit["metrics"]["family_discriminative_rate"] < 1.0
