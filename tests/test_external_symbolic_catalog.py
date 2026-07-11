import copy
import hashlib
import json
from pathlib import Path

import pytest

from scripts.external_symbolic_catalog import (
    CATALOG_VERSION,
    behavior_fingerprint,
    expression_hash,
    load_catalog,
    validate_catalog_payload,
)


SOURCE_COMMIT = "7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68"


def make_problem(index: int, split: str) -> dict:
    expression = f"x0 + {index + 1}*x1"
    domains = {
        "train": {"x0": [-0.6, 0.6], "x1": [-0.6, 0.6]},
        "validation": {"x0": [-0.8, 0.8], "x1": [-0.8, 0.8]},
        "hidden": {"x0": [-1.0, 1.0], "x1": [-1.0, 1.0]},
    }
    return {
        "problem_id": f"src-{index:03d}",
        "split": split,
        "source": {
            "family": "feynman" if index % 2 == 0 else "strogatz",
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
            "url": "https://github.com/EpistasisLab/pmlb/blob/"
            f"{SOURCE_COMMIT}/LICENSE",
            "redistribution_note": "Generated samples only; no source rows are redistributed.",
        },
        "equation": {
            "original": f"y = {expression}",
            "canonical": expression,
            "normalization_notes": ["Renamed source variables to x0 and x1."],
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
            "domains": domains,
        },
        "hashes": {
            "expression_sha256": expression_hash(expression, ["x0", "x1"]),
            "behavior_sha256": behavior_fingerprint(expression, ["x0", "x1"], domains["hidden"]),
        },
        "tags": {
            "source_family": "feynman" if index % 2 == 0 else "strogatz",
            "executor_family": "linear",
            "difficulty": "anchor" if index % 3 == 0 else "discriminative",
            "operators": ["add", "multiply"],
            "variable_count": 2,
        },
        "oracle": {
            "strategy_id": "oracle-linear-v1",
            "family": "linear",
            "calibration_status": "passed",
        },
    }


@pytest.fixture
def valid_catalog() -> dict:
    return {
        "catalog_version": CATALOG_VERSION,
        "source_repository": {
            "url": "https://github.com/EpistasisLab/pmlb",
            "commit": SOURCE_COMMIT,
            "license": "MIT",
            "license_url": f"https://github.com/EpistasisLab/pmlb/blob/{SOURCE_COMMIT}/LICENSE",
        },
        "selection": {
            "contract_version": "egab.external_symbolic_selection.v1",
            "seed": 20260711,
            "development_count": 12,
            "evaluation_count": 30,
        },
        "problems": [
            make_problem(index, "development" if index < 12 else "evaluation") for index in range(42)
        ],
    }


def test_production_catalog_requires_exact_12_30_split(valid_catalog: dict) -> None:
    valid_catalog["problems"][-1]["split"] = "development"

    errors = validate_catalog_payload(valid_catalog, require_production_counts=True)

    assert "expected 12 development and 30 evaluation problems" in errors


def test_complete_production_catalog_has_no_validation_errors(valid_catalog: dict) -> None:
    assert validate_catalog_payload(valid_catalog, require_production_counts=True) == []


def test_catalog_rejects_broad_source_url(valid_catalog: dict) -> None:
    valid_catalog["problems"][0]["source"]["metadata_url"] = "https://github.com/EpistasisLab/pmlb"

    errors = validate_catalog_payload(valid_catalog, require_production_counts=False)

    assert any("metadata_url must pin source_commit and metadata.yaml" in error for error in errors)


def test_catalog_rejects_symbolic_and_behavior_duplicates(valid_catalog: dict) -> None:
    duplicate = copy.deepcopy(valid_catalog["problems"][0])
    duplicate["problem_id"] = "duplicate"
    valid_catalog["problems"].append(duplicate)

    errors = validate_catalog_payload(valid_catalog, require_production_counts=False)

    assert any("duplicate expression_sha256" in error for error in errors)
    assert any("duplicate behavior_sha256" in error for error in errors)


def test_expression_hash_canonicalizes_commutative_order() -> None:
    assert expression_hash("x0 + 2*x1", ["x0", "x1"]) == expression_hash(
        "2*x1 + x0", ["x0", "x1"]
    )


def test_behavior_fingerprint_is_deterministic_and_domain_sensitive() -> None:
    first_domain = {"x0": [-1.0, 1.0], "x1": [-2.0, 2.0]}
    second_domain = {"x0": [-1.0, 1.0], "x1": [-3.0, 3.0]}

    first = behavior_fingerprint("sin(x0) + x1", ["x0", "x1"], first_domain)

    assert first == behavior_fingerprint("sin(x0) + x1", ["x0", "x1"], first_domain)
    assert first != behavior_fingerprint("sin(x0) + x1", ["x0", "x1"], second_domain)


def test_catalog_rejects_unknown_expression_syntax(valid_catalog: dict) -> None:
    problem = valid_catalog["problems"][0]
    problem["equation"]["canonical"] = "tan(x0) + x1"
    problem["hashes"]["expression_sha256"] = "0" * 64

    errors = validate_catalog_payload(valid_catalog, require_production_counts=False)

    assert any("unsupported expression syntax" in error for error in errors)


def test_load_catalog_raises_with_stable_errors(tmp_path: Path, valid_catalog: dict) -> None:
    valid_catalog["problems"][0]["license"]["redistribution_note"] = ""
    path = tmp_path / "catalog.json"
    path.write_text(json.dumps(valid_catalog), encoding="utf-8")

    with pytest.raises(ValueError, match="redistribution_note"):
        load_catalog(path, require_production_counts=True)


def test_catalog_schema_file_is_checked_in() -> None:
    schema = Path(__file__).parents[1] / "schemas" / "external_symbolic_source_catalog.schema.json"

    assert schema.is_file()
    payload = json.loads(schema.read_text(encoding="utf-8"))
    assert payload["properties"]["catalog_version"]["const"] == CATALOG_VERSION
