from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest
from rdkit import Chem

from scripts.moleculenet_similarity_contract import (
    FACTOR_ID,
    LITERATURE_PROBABILITY_TRUE,
    TASKS,
    scaffold_key,
    stratum_probabilities,
    target_split,
)
from scripts.moleculenet_similarity_owner_launcher import (
    audit_candidate_source,
    score_submission,
)


def test_frozen_scaffold_hash_examples_do_not_drift() -> None:
    assert target_split("bace", "c1ccccc1") == "train"
    assert target_split("bace", "ACYCLIC:CCO") == "hidden"
    assert target_split("bace", "C1CCCCC1") == "train"


def test_acyclic_scaffolds_keep_molecule_identity() -> None:
    ethanol = Chem.MolFromSmiles("CCO")
    propanol = Chem.MolFromSmiles("CCCO")
    assert ethanol is not None and propanol is not None

    assert scaffold_key(ethanol).startswith("ACYCLIC:")
    assert scaffold_key(ethanol) != scaffold_key(propanol)


def test_prior_probability_and_natural_strata_are_frozen() -> None:
    assert FACTOR_ID == "P_global_physicochemical_burden"
    assert LITERATURE_PROBABILITY_TRUE == pytest.approx(10 / 14)
    assert stratum_probabilities(LITERATURE_PROBABILITY_TRUE) == {
        "shared_true": pytest.approx(0.5),
        "literature_only_true": pytest.approx(3 / 14),
        "shared_false": pytest.approx(4 / 14),
    }
    assert {task.valid_rows for task in TASKS.values()} == {1513, 2039}


def test_owner_scorer_requires_complete_predictions(tmp_path: Path) -> None:
    labels = tmp_path / "labels.csv"
    submission = tmp_path / "submission.csv"
    pd.DataFrame({"row_id": ["a", "b", "c", "d"], "target": [0, 0, 1, 1]}).to_csv(
        labels, index=False
    )
    pd.DataFrame(
        {
            "row_id": ["a", "b", "c", "d"],
            "prediction": [0.1, 0.2, 0.8, 0.9],
        }
    ).to_csv(submission, index=False)

    metrics = score_submission(labels, submission)

    assert metrics["submission_valid"] is True
    assert metrics["roc_auc"] == pytest.approx(1.0)
    assert metrics["average_precision"] == pytest.approx(1.0)


def test_owner_source_audit_blocks_network_and_file_escape() -> None:
    source = """import requests

def main():
    open("https://example.test", "w")
"""

    errors = audit_candidate_source(source)

    assert "forbidden_import:requests" in errors
    assert "forbidden_name:open" in errors
    assert "forbidden_string:https://" in errors
