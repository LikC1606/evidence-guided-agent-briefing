import csv
import hashlib
import json
from pathlib import Path

import pytest

from scripts.build_external_symbolic_suite import build_suites, read_catalog


CATALOG = Path(__file__).parent / "fixtures" / "external_symbolic_source_catalog.json"
PRODUCTION_CATALOG = Path(__file__).parents[1] / "benchmarks" / "external_symbolic_policy" / "source_catalog.json"
EXPECTED_COMMIT = "7c1f4bdc00136dc2e55c87fa6b8ba6e8af6d1a68"
EXPECTED_DEVELOPMENT_IDS = [
    "pmlb-feynman_II_34_29a",
    "pmlb-feynman_II_37_1",
    "pmlb-feynman_II_3_24",
    "pmlb-feynman_I_12_4",
    "pmlb-feynman_I_13_4",
    "pmlb-feynman_I_25_13",
    "pmlb-feynman_I_39_11",
    "pmlb-feynman_I_6_2a",
    "pmlb-strogatz_bacres2",
    "pmlb-strogatz_glider2",
    "pmlb-strogatz_lv1",
    "pmlb-strogatz_shearflow2",
]


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_production_catalog_uses_explicit_split_without_random_reassignment(tmp_path: Path) -> None:
    build_suites(PRODUCTION_CATALOG, tmp_path, pilot_count=12, paper_count=30, seed=999)

    audit = read_json(tmp_path / "private" / "suite_audit.json")

    assert audit["development_problem_ids"] == EXPECTED_DEVELOPMENT_IDS
    production = read_json(PRODUCTION_CATALOG)
    assert audit["evaluation_problem_ids"] == [
        row["problem_id"] for row in production["problems"] if row["split"] == "evaluation"
    ]


def test_private_metadata_preserves_exact_source_contract(tmp_path: Path) -> None:
    build_suites(PRODUCTION_CATALOG, tmp_path, pilot_count=12, paper_count=30, seed=20260711)

    metadata = read_json(tmp_path / "pilot" / "private" / "problems" / "p000" / "source_metadata.json")

    assert metadata["source"]["source_commit"] == EXPECTED_COMMIT
    assert metadata["source"]["metadata_url"].endswith("metadata.yaml")
    assert metadata["license"]["redistribution_note"]


def test_production_public_suite_contains_no_source_or_oracle_fields(tmp_path: Path) -> None:
    build_suites(PRODUCTION_CATALOG, tmp_path, pilot_count=12, paper_count=30, seed=20260711)
    public = "\n".join(
        path.read_text(encoding="utf-8")
        for path in (tmp_path / "paper" / "public").rglob("*")
        if path.is_file()
    ).lower()

    for forbidden in ["pmlb", "feynman", "strogatz", "metadata.yaml", "canonical", "oracle", "source_family"]:
        assert forbidden not in public


def test_build_suites_is_deterministic_and_disjoint(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    build_suites(CATALOG, first, pilot_count=3, paper_count=6, seed=20260711)
    build_suites(CATALOG, second, pilot_count=3, paper_count=6, seed=20260711)

    first_audit = json.loads((first / "private" / "suite_audit.json").read_text(encoding="utf-8"))
    second_audit = json.loads((second / "private" / "suite_audit.json").read_text(encoding="utf-8"))
    assert first_audit == second_audit
    assert set(first_audit["pilot_source_ids"]).isdisjoint(first_audit["paper_source_ids"])
    assert set(first_audit["pilot_expression_hashes"]).isdisjoint(first_audit["paper_expression_hashes"])
    assert first_audit["pilot_count"] == 3
    assert first_audit["paper_count"] == 6
    assert set(first_audit["pilot_category_counts"]) == {"algebraic", "dynamics", "transcendental"}
    assert set(first_audit["paper_category_counts"]) == {"algebraic", "dynamics", "transcendental"}


def test_public_files_do_not_expose_private_fields_or_values(tmp_path: Path) -> None:
    build_suites(CATALOG, tmp_path, pilot_count=3, paper_count=6, seed=20260711)
    catalog_rows = read_catalog(CATALOG)

    for suite in ["pilot", "paper"]:
        public_text = "\n".join(
            path.read_text(encoding="utf-8")
            for path in sorted((tmp_path / suite / "public").rglob("*"))
            if path.is_file()
        )
        for forbidden in ["source_id", "true_expression", "mapped_expression", "test_y", "source_url"]:
            assert forbidden not in public_text
        for row in catalog_rows:
            assert row["source_id"] not in public_text
            assert row["true_expression"] not in public_text
            assert row["source_url"] not in public_text


def test_each_problem_has_frozen_public_sizes_and_private_hidden_labels(tmp_path: Path) -> None:
    build_suites(CATALOG, tmp_path, pilot_count=3, paper_count=6, seed=20260711)

    for suite, expected_problem_count in [("pilot", 3), ("paper", 6)]:
        manifest = json.loads((tmp_path / suite / "public" / "manifest.json").read_text(encoding="utf-8"))
        assert manifest["problem_count"] == expected_problem_count
        assert len(manifest["problems"]) == expected_problem_count
        for problem in manifest["problems"]:
            formula_id = problem["formula_id"]
            public_problem = tmp_path / suite / "public" / "problems" / formula_id
            private_problem = tmp_path / suite / "private" / "problems" / formula_id
            train = read_csv(public_problem / "train.csv")
            validation = read_csv(public_problem / "validation.csv")
            hidden_inputs = read_csv(public_problem / "hidden_inputs.csv")
            hidden_labels = read_csv(private_problem / "hidden_labels.csv")
            assert len(train) == 96
            assert len(validation) == 96
            assert len(hidden_inputs) == 192
            assert len(hidden_labels) == 192
            assert "y" in train[0] and "y" in validation[0]
            assert "y" not in hidden_inputs[0]
            assert set(hidden_labels[0]) == {"row_id", "y"}
            metadata = json.loads((private_problem / "source_metadata.json").read_text(encoding="utf-8"))
            assert metadata["formula_id"] == formula_id
            assert metadata["source_id"]
            assert metadata["source_url"].startswith("https://")
            assert metadata["true_expression"]
            assert metadata["solve_nmse_threshold"] == 1e-6
            assert metadata["complexity_threshold"] == 120


def test_audit_hashes_cover_every_generated_file_except_the_audit(tmp_path: Path) -> None:
    build_suites(CATALOG, tmp_path, pilot_count=3, paper_count=6, seed=20260711)
    audit_path = tmp_path / "private" / "suite_audit.json"
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    actual_paths = {
        path.relative_to(tmp_path).as_posix()
        for path in tmp_path.rglob("*")
        if path.is_file() and path != audit_path
    }
    assert set(audit["artifact_sha256"]) == actual_paths
    for relative_path, expected_hash in audit["artifact_sha256"].items():
        digest = hashlib.sha256((tmp_path / relative_path).read_bytes()).hexdigest()
        assert digest == expected_hash


def test_private_answer_key_indexes_all_hidden_problem_files(tmp_path: Path) -> None:
    build_suites(CATALOG, tmp_path, pilot_count=3, paper_count=6, seed=20260711)

    for suite, expected_count in [("pilot", 3), ("paper", 6)]:
        answer_key = json.loads(
            (tmp_path / suite / "private" / "answer_key.json").read_text(encoding="utf-8")
        )
        assert answer_key["contract_version"] == "egab.symbolic_answer_key.v1"
        assert len(answer_key["problems"]) == expected_count
        for row in answer_key["problems"]:
            assert (tmp_path / suite / "private" / row["hidden_labels_path"]).is_file()
            assert (tmp_path / suite / "private" / row["source_metadata_path"]).is_file()


def test_catalog_rejects_duplicate_private_identifiers(tmp_path: Path) -> None:
    payload = json.loads(CATALOG.read_text(encoding="utf-8"))
    payload["problems"][1]["source_id"] = payload["problems"][0]["source_id"]
    path = tmp_path / "duplicate.json"
    path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="duplicate source_id"):
        build_suites(path, tmp_path / "output", pilot_count=3, paper_count=6, seed=20260711)
