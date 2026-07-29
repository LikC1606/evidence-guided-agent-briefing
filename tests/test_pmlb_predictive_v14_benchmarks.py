from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from scripts.build_pmlb_predictive_v14_benchmarks import TASKS, build_suite
from scripts.pmlb_gametes_owner_launcher import evaluator_sha256
from scripts.reference_class_predictive_prior import (
    compile_reference_class_predictive_prior,
)


ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(r"D:\My work\external_benchmarks\pmlb")


def _load(path: Path) -> dict[str, object]:
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(payload, dict)
    return payload


def test_builds_frozen_anonymous_v14_tasks_from_empirical_reference_class(
    tmp_path: Path,
) -> None:
    output = tmp_path / "suite"
    suite = build_suite(
        source_root=SOURCE,
        output=output,
        launcher=ROOT / "scripts" / "pmlb_gametes_owner_launcher.py",
    )

    assert suite["status"] == "ready_for_native_headroom"
    assert suite["treatment_outcomes_seen"] is False
    assert suite["treatment_arms_generated"] is False
    assert suite["reference_prior_probability"] == pytest.approx(2 / 3)
    assert suite["task_ids"] == [spec.task_id for spec in TASKS]
    for spec in TASKS:
        root = output / spec.task_id
        manifest = _load(root / "build_manifest.json")
        contract = _load(root / "agent_seed" / "task_contract.json")
        identity = _load(root / "owner_eval" / "source_identity.json")
        protocol = _load(root / "reference_diagnostic_protocol.json")
        reference = _load(root / "reference_class_cases.json")
        compiled = compile_reference_class_predictive_prior(reference)
        train = pd.read_csv(root / "agent_seed" / "public" / "train.csv")
        validation = pd.read_csv(root / "owner_eval" / "validation_labels.csv")
        hidden = pd.read_csv(root / "owner_eval" / "test_labels.csv")
        agent_text = "\n".join(
            path.read_text(encoding="utf-8")
            for path in (root / "agent_seed").rglob("*")
            if path.is_file() and path.suffix in {".md", ".json", ".py", ".csv"}
        ).lower()

        assert contract["proposal_space"] == "open_python_binary_classifier"
        assert contract["round_budget"] == 3
        assert len(train) + len(validation) + len(hidden) == spec.expected_rows
        assert set(train["row_id"]).isdisjoint(validation["row_id"])
        assert set(train["row_id"]).isdisjoint(hidden["row_id"])
        assert set(validation["row_id"]).isdisjoint(hidden["row_id"])
        assert all(
            column in {"row_id", "target"} or column.startswith("f")
            for column in train
        )
        assert len(identity["feature_mapping"]) == spec.expected_features
        assert len(identity["source_row_order"]) == spec.expected_rows
        assert spec.source_dataset not in agent_text
        assert "pmlb" not in agent_text
        assert protocol["target_datasets_excluded"] == ["xd6", "monk2"]
        assert protocol["treatment_outcomes_seen"] is False
        assert protocol["matched_true_count"] == 7
        assert protocol["matched_false_count"] == 3
        assert compiled["prior_readiness"] == "ready"
        assert compiled["factors"][0]["probability_true"] == pytest.approx(2 / 3)
        assert compiled["factors"][0]["leave_one_source_out"]["direction_stable"]
        assert manifest["treatment_arms_generated"] is False
        assert manifest["treatment_outcomes_seen"] is False
        assert manifest["agent_source_identity_hidden"] is True
        assert manifest["row_feature_value_obfuscation"] is True
        assert manifest["baseline_metric"]["public"] < 0.9
        assert manifest["evaluator_sha256"] == evaluator_sha256(root / "owner_eval")


def test_v14_owner_launcher_reproduces_starter_baseline(tmp_path: Path) -> None:
    output = tmp_path / "suite"
    build_suite(
        source_root=SOURCE,
        output=output,
        launcher=ROOT / "scripts" / "pmlb_gametes_owner_launcher.py",
    )
    for spec in TASKS:
        root = output / spec.task_id
        result = tmp_path / f"eval-{spec.task_id}"
        completed = subprocess.run(
            [
                sys.executable,
                str(root / "owner_eval" / "launcher.py"),
                "--task-id",
                spec.task_id,
                "--phase",
                "smoke",
                "--experiment-root",
                str(tmp_path),
                "--owner-evaluator-root",
                str(root / "owner_eval"),
                "--workspace",
                str(root / "agent_seed"),
                "--output-dir",
                str(result),
            ],
            capture_output=True,
            text=True,
            check=False,
            timeout=120,
        )
        metrics = _load(result / "metrics.json")
        manifest = _load(root / "build_manifest.json")
        assert completed.returncode == 0, completed.stderr
        assert metrics["status"] == "ok"
        assert metrics["roc_auc"] == manifest["baseline_metric"]["public"]
