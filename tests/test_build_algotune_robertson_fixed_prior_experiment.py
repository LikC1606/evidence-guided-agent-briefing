from __future__ import annotations

import json

import pytest

from scripts.build_algotune_robertson_fixed_prior import TASK_ID
from scripts.build_algotune_robertson_fixed_prior_experiment import build


def test_experiment_build_rejects_non_actionable_probability_prior(tmp_path) -> None:
    prior = tmp_path / "prior"
    prior.mkdir()
    (prior / "FREEZE_AUDIT.json").write_text(
        json.dumps(
            {
                "task_id": TASK_ID,
                "prior_actionability": {
                    "status": "abstain",
                    "reasons": ["all_probabilities_on_one_side_of_neutral"],
                },
            }
        ),
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="prior is not actionable"):
        build(
            output=tmp_path / "experiment",
            prior_root=prior,
            snapshot=tmp_path / "missing-snapshot",
            remote_experiment_root="/workspace/air/egab_runs/v6",
        )
