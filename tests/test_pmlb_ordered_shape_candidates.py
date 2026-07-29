from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from scripts.build_pmlb_ordered_shape_candidates import TASKS, build_suite
from scripts.pmlb_gametes_owner_launcher import evaluator_sha256


ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path(r"D:\My work\external_benchmarks\pmlb")


def test_builds_anonymous_ordered_shape_headroom_candidates(tmp_path: Path) -> None:
    output = tmp_path / "suite"
    suite = build_suite(
        source_root=SOURCE,
        output=output,
        launcher=ROOT / "scripts" / "pmlb_gametes_owner_launcher.py",
    )

    assert suite["status"] == "ready_for_native_headroom"
    assert suite["prior_package_built"] is False
    assert suite["treatment_arms_generated"] is False
    for spec in TASKS:
        root = output / spec.task_id
        manifest = json.loads((root / "build_manifest.json").read_text())
        identity = json.loads((root / "owner_eval" / "source_identity.json").read_text())
        train = pd.read_csv(root / "agent_seed" / "public" / "train.csv")
        validation = pd.read_csv(root / "owner_eval" / "validation_labels.csv")
        hidden = pd.read_csv(root / "owner_eval" / "test_labels.csv")
        agent_text = "\n".join(
            path.read_text(encoding="utf-8")
            for path in (root / "agent_seed").rglob("*")
            if path.is_file() and path.suffix in {".md", ".json", ".py"}
        ).lower()

        assert len(train) + len(validation) + len(hidden) == 1212
        assert len(train) == 121
        assert len(validation) in {545, 546}
        assert len(hidden) in {545, 546}
        assert len([column for column in train if column.startswith("f")]) == 100
        assert set(train["row_id"]).isdisjoint(validation["row_id"])
        assert set(train["row_id"]).isdisjoint(hidden["row_id"])
        assert set(validation["row_id"]).isdisjoint(hidden["row_id"])
        assert identity["source_feature_order_preserved"] is True
        assert list(identity["feature_mapping"]) == [f"f{i:03d}" for i in range(100)]
        assert "hill" not in agent_text and "valley" not in agent_text
        assert "pmlb" not in agent_text
        assert "three research rounds" not in agent_text
        assert manifest["evaluation_regime"] == "low_label_sample_efficiency"
        assert manifest["train_fraction"] == 0.1
        assert manifest["baseline_metric"]["public"] < 0.95
        assert manifest["owner_only_ordered_shape_probe"]["public"]["roc_auc"] > 0.99
        assert manifest["owner_only_ordered_shape_probe"]["hidden"]["roc_auc"] > 0.99
        assert manifest["evaluator_sha256"] == evaluator_sha256(root / "owner_eval")
