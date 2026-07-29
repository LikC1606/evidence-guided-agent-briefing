from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from scripts.audit_priorbench_v6_property_alignment import audit
from scripts.task_prior_contracts import atomic_write_json


def _frame(rows: int, seed: int, prefix: str) -> pd.DataFrame:
    generator = np.random.default_rng(seed)
    features = generator.integers(0, 2, size=(rows, 6), dtype=np.int64)
    target = np.bitwise_xor(features[:, 0], features[:, 1])
    frame = pd.DataFrame(features, columns=[f"f{index:03d}" for index in range(6)])
    frame.insert(0, "row_id", [f"{prefix}{index:06d}" for index in range(rows)])
    frame["target"] = target
    return frame


def test_owner_audit_uses_measured_property_instead_of_generator_label(
    tmp_path: Path,
) -> None:
    package = tmp_path / "package"
    output = tmp_path / "output"
    task_id = "priorbench-posterior-rule-99-v1"
    task = package / task_id
    (task / "agent_seed" / "public").mkdir(parents=True)
    (task / "owner_eval").mkdir()
    train = _frame(96, 1, "tr")
    hidden = _frame(1024, 2, "hi")
    train.to_csv(task / "agent_seed" / "public" / "train.csv", index=False)
    hidden.drop(columns=["target"]).to_csv(
        task / "owner_eval" / "test_inputs.csv", index=False
    )
    hidden[["row_id", "target"]].to_csv(
        task / "owner_eval" / "test_labels.csv", index=False
    )
    atomic_write_json(
        task / "owner_eval" / "source_identity.json",
        {"generator_family": "misnamed_false_generator", "latent_state": "false"},
    )
    for filename, probability in (
        ("literature_posterior.json", 0.7),
        ("uniform_posterior.json", 0.4),
    ):
        atomic_write_json(
            task / filename, {"factors": [{"probability_true": probability}]}
        )
    atomic_write_json(
        package / "PRIORBENCH_V6_SELECTION.json", {"selected_task_ids": [task_id]}
    )
    downstream_path = tmp_path / "downstream.json"
    atomic_write_json(
        downstream_path,
        {
            "decision": "fail",
            "literature_minus_uniform_mean": 0.0,
            "pair_win_count": 0,
            "semantic_family_separation_count": 0,
        },
    )

    report = audit(
        package_root=package,
        downstream_analysis_path=downstream_path,
        output=output,
    )

    assert report["measured_true_count"] == 1
    assert report["latent_label_alignment_count"] == 0
    assert report["generator_to_property_mapping_valid"] is False
    assert report["property_probability_scores"]["literature_mean_brier"] < report[
        "property_probability_scores"
    ]["uniform_mean_brier"]
    assert json.loads((output / "PRIORBENCH_V6_PROPERTY_AUDIT.json").read_text())[
        "decision"
    ]["rerun_v6"] == "no_go"
    assert (output / "PRIORBENCH_V6_DIAGNOSIS.md").is_file()
