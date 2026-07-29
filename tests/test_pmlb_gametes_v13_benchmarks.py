from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from scripts.build_pmlb_gametes_v13_benchmarks import TASKS, build_suite
from scripts.pmlb_gametes_owner_launcher import evaluator_sha256
from scripts.reference_class_predictive_prior import (
    compile_reference_class_predictive_prior,
)


ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(r"D:\My work\external_benchmarks\pmlb")


def test_builds_two_anonymous_fast_v13_candidates(tmp_path: Path) -> None:
    output = tmp_path / "suite"
    suite = build_suite(
        source_root=SOURCE,
        output=output,
        launcher=ROOT / "scripts" / "pmlb_gametes_owner_launcher.py",
    )

    assert suite["status"] == "ready_for_native_headroom"
    assert suite["treatment_outcomes_seen"] is False
    assert suite["treatment_arms_generated"] is False
    assert suite["task_ids"] == [spec.task_id for spec in TASKS]
    for spec in TASKS:
        root = output / spec.task_id
        manifest = json.loads((root / "build_manifest.json").read_text())
        contract = json.loads(
            (root / "agent_seed" / "task_contract.json").read_text()
        )
        train = pd.read_csv(root / "agent_seed" / "public" / "train.csv")
        validation = pd.read_csv(root / "owner_eval" / "validation_labels.csv")
        hidden = pd.read_csv(root / "owner_eval" / "test_labels.csv")
        agent_text = "\n".join(
            path.read_text(encoding="utf-8")
            for path in (root / "agent_seed").rglob("*")
            if path.is_file() and path.suffix in {".md", ".json", ".py"}
        ).lower()
        reference = json.loads(
            (root / "reference_class_cases.json").read_text(encoding="utf-8")
        )
        compiled = compile_reference_class_predictive_prior(reference)
        heterogeneous_dossiers = [
            path.read_text(encoding="utf-8")
            for path in (root / "prior_package" / "sources").glob("S*/parsed.md")
            if "GAMETES_Heterogeneity_" in path.read_text(encoding="utf-8")
        ]

        assert contract["proposal_space"] == "open_python_binary_classifier"
        assert contract["round_budget"] == 3
        assert len(train) == 960 and len(validation) == 320 and len(hidden) == 320
        assert set(train["row_id"]).isdisjoint(validation["row_id"])
        assert set(train["row_id"]).isdisjoint(hidden["row_id"])
        assert set(validation["row_id"]).isdisjoint(hidden["row_id"])
        assert all(column in {"row_id", "target"} or column.startswith("f") for column in train)
        assert "gametes" not in agent_text
        assert len(reference["factors"][0]["cases"]) == 5
        assert len(heterogeneous_dossiers) == 2
        assert all(
            "combine separately generated model tables" in dossier
            and "SnpGenSimulator.java" in dossier
            for dossier in heterogeneous_dossiers
        )
        assert compiled["prior_readiness"] == "ready"
        assert compiled["factors"][0]["probability_true"] > 0.8
        assert compiled["factors"][0]["leave_one_source_out"]["direction_stable"]
        assert manifest["treatment_arms_generated"] is False
        assert manifest["baseline_metric"]["public"] < 0.65
        assert manifest["evaluator_sha256"] == evaluator_sha256(root / "owner_eval")
