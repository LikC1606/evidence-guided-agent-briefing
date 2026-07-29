from __future__ import annotations

from pathlib import Path

import pandas as pd
from rdkit import Chem

from scripts.build_moleculenet_esol_canary import _split_scaffolds
from scripts.moleculenet_esol_owner_launcher import (
    audit_candidate_source,
    score_submission,
)


def test_scaffold_split_is_complete_and_disjoint() -> None:
    molecules = [
        Chem.MolFromSmiles(value)
        for value in (
            "c1ccccc1",
            "Cc1ccccc1",
            "c1ccncc1",
            "Cc1ccncc1",
            "C1CCCCC1",
            "CC1CCCCC1",
            "CCO",
            "CCN",
            "CCCC",
            "CC(=O)O",
        )
    ]

    split = _split_scaffolds(molecules)

    observed = [index for values in split.values() for index in values]
    assert sorted(observed) == list(range(len(molecules)))
    assert all(split.values())


def test_owner_audit_allows_rdkit_but_rejects_filesystem_import() -> None:
    allowed = "from rdkit import Chem\n\ndef main():\n    return Chem.MolFromSmiles('CCO')\n"
    forbidden = "import os\n\ndef main():\n    return 0\n"

    assert audit_candidate_source(allowed) == []
    assert "forbidden_import:os" in audit_candidate_source(forbidden)


def test_owner_scores_regression_submission(tmp_path: Path) -> None:
    labels = tmp_path / "labels.csv"
    submission = tmp_path / "submission.csv"
    pd.DataFrame({"row_id": ["a", "b"], "target": [1.0, 3.0]}).to_csv(
        labels, index=False
    )
    pd.DataFrame({"row_id": ["a", "b"], "prediction": [2.0, 2.0]}).to_csv(
        submission, index=False
    )

    metrics = score_submission(labels, submission)

    assert metrics["rmse"] == 1.0
    assert metrics["mae"] == 1.0
    assert metrics["r2"] == 0.0
