from __future__ import annotations

import json
import sys

from scripts.run_deepscientist_conformance_suite import _public_only_validation
from scripts.run_deepscientist_conformance_suite import _public_only_no_score
from scripts.run_fixed_prior_campaign import FixedPriorEvaluationPlan


def test_conformance_evaluator_never_invokes_hidden_scoring(tmp_path) -> None:
    report = _public_only_no_score(
        FixedPriorEvaluationPlan(
            task_id="fixture",
            cell_id="cell",
            phase="development",
            round_index=1,
            workspace=tmp_path,
            output_directory=tmp_path / "out",
            allowed_edit_surface=("method.py",),
            metric_key="roc_auc",
            evaluator_sha256="0" * 64,
            remote_experiment_root="unused",
            timeout_seconds=1,
        )
    )

    assert report["public_only"] is True
    assert report["hidden_evaluator_invocations"] == 0
    assert report["metric_value"] == 0.0


def test_conformance_public_validation_executes_check_without_scoring(tmp_path) -> None:
    result = _public_only_validation(
        [sys.executable, "-c", "print('valid')"],
        cwd=tmp_path,
        env={},
        timeout=5,
        stage="public-validation",
    )

    assert result.return_code == 0
    payload = json.loads(result.stdout)
    assert payload["submission_valid"] is True
    assert payload["roc_auc"] == 0.0
    assert payload["purpose"] == "execution_conformance_only"


def test_conformance_public_validation_preserves_failure(tmp_path) -> None:
    result = _public_only_validation(
        [sys.executable, "-c", "raise SystemExit(3)"],
        cwd=tmp_path,
        env={},
        timeout=5,
        stage="public-validation",
    )

    assert result.return_code == 3
