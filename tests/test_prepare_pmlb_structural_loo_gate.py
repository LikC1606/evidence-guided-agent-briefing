from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from scripts.build_structural_pmlb_reference import (
    BUILD_CONTRACT as STRUCTURAL_REFERENCE_CONTRACT,
    HIGHER_ORDER_PROPERTY_TEXT,
)
from scripts.local_evidence_store import build_local_evidence_store
from scripts.prepare_pmlb_structural_loo_gate import (
    build_loo_reference,
    build_target_frames,
    prepare,
)
from scripts.priorbench_v5_bayes import STRUCTURE_PROPERTY_TEXT
from scripts.reference_class_predictive_prior import (
    REFERENCE_CASES_CONTRACT,
    compile_reference_class_predictive_prior,
)
from scripts.task_belief_contracts import canonical_sha256
from scripts.task_prior_contracts import atomic_write_json


P001_STATES = ("true", "true", "true", "true", "true", "true", "false", "false")
P002_STATES = ("true", "false", "true", "false", "false", "false", "false", "false")
GROUPS = ("G1", "G1", "G2", "G2", "G3", "G4", "G3", "G4")


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _target_frame(seed: int, rows: int = 320) -> pd.DataFrame:
    generator = np.random.default_rng(seed)
    values = generator.integers(0, 3, size=(rows, 5), dtype=np.int64)
    target = ((values[:, 0] == values[:, 1]) ^ (values[:, 2] == 2)).astype(int)
    frame = pd.DataFrame(
        values, columns=[f"source_feature_{index}" for index in range(5)]
    )
    frame["target"] = target
    return frame


def _reference_fixture(root: Path) -> tuple[Path, Path]:
    package = root / "reference" / "prior_package"
    source_repo = root / "pmlb"
    sources: list[dict[str, object]] = []
    evidence_rows: list[dict[str, object]] = []
    p001_cases: list[dict[str, object]] = []
    p002_cases: list[dict[str, object]] = []
    diagnostics: list[dict[str, object]] = []
    for index, (p001_state, p002_state, group) in enumerate(
        zip(P001_STATES, P002_STATES, GROUPS, strict=True), start=1
    ):
        source_id = f"S{index:03d}"
        dataset = f"dataset_{index:02d}"
        first = f"P001 frozen state {p001_state} for {dataset}."
        second = f"P002 frozen state {p002_state} for {dataset}."
        text = first + "\n" + second + "\n"
        source_dir = package / "sources" / source_id
        source_dir.mkdir(parents=True)
        parsed = source_dir / "parsed.md"
        parsed.write_text(text, encoding="utf-8")
        source = {
            "source_id": source_id,
            "status": "retained",
            "artifact": "parsed.md",
            "sha256": _sha256(parsed),
            "acquisition_kind": "frozen_external_benchmark_case",
        }
        sources.append(source)
        atomic_write_json(source_dir / "source.json", source)
        first_locator = {
            "artifact": "parsed.md",
            "character_start": 0,
            "character_end": len(first),
        }
        second_start = len(first) + 1
        second_locator = {
            "artifact": "parsed.md",
            "character_start": second_start,
            "character_end": second_start + len(second),
        }
        for evidence_id, state, quote, locator, factor_id in (
            (f"E{index:03d}", p001_state, first, first_locator, "P001"),
            (f"E{100 + index:03d}", p002_state, second, second_locator, "P002"),
        ):
            evidence_rows.append(
                {
                    "evidence_id": evidence_id,
                    "source_id": source_id,
                    "evidence_kind": "fact",
                    "claim": f"{factor_id} state {state}.",
                    "quote": quote,
                    "locator": locator,
                    "task_relation": "Same frozen discrete n96 reference class.",
                    "route_implication": "No algorithm directive.",
                    "limitations": [],
                    "confidence": "high",
                    "review_status": "accepted",
                }
            )
        common = {
            "source_id": source_id,
            "context_match": True,
            "explicit_support": True,
        }
        p001_cases.append(
            {
                "case_id": f"RC-{index:03d}",
                "state": p001_state,
                "evidence_id": f"E{index:03d}",
                "locator": first_locator,
                **common,
            }
        )
        p002_cases.append(
            {
                "case_id": f"HO-RC-{index:03d}",
                "state": p002_state,
                "evidence_id": f"E{100 + index:03d}",
                "locator": second_locator,
                **common,
            }
        )
        dataset_dir = source_repo / "datasets" / dataset
        dataset_dir.mkdir(parents=True)
        dataset_path = dataset_dir / f"{dataset}.tsv.gz"
        _target_frame(index).to_csv(
            dataset_path, sep="\t", index=False, compression="gzip"
        )
        diagnostics.append(
            {
                "base_case_id": f"RC-{index:03d}",
                "dataset": dataset,
                "dataset_sha256": _sha256(dataset_path),
                "source_id": source_id,
                "source_group": group,
            }
        )
    evidence = {
        "contract_version": "egab.task_prior_evidence.v1",
        "sources": sources,
        "evidence": evidence_rows,
    }
    atomic_write_json(package / "evidence.json", evidence)
    atomic_write_json(
        package / "evidence_store.json", build_local_evidence_store(package, evidence)
    )
    scope = ["Binary classification with discrete features and 96 training labels."]
    reference = {
        "contract_version": REFERENCE_CASES_CONTRACT,
        "task_id": "fixture-structural-reference",
        "evidence_snapshot_sha256": canonical_sha256(evidence),
        "target_context": {"protocol": "n96"},
        "reference_class_rule": "Frozen fixture source groups.",
        "factors": [
            {
                "factor_id": "P001",
                **STRUCTURE_PROPERTY_TEXT,
                "scope_conditions": scope,
                "cases": p001_cases,
            },
            {
                **HIGHER_ORDER_PROPERTY_TEXT,
                "scope_conditions": scope,
                "cases": p002_cases,
            },
        ],
    }
    prior = compile_reference_class_predictive_prior(reference)
    reference_root = root / "reference"
    atomic_write_json(reference_root / "reference_class_cases.json", reference)
    atomic_write_json(reference_root / "predictive_prior.json", prior)
    atomic_write_json(
        reference_root / "STRUCTURAL_REFERENCE_BUILD.json",
        {
            "contract_version": STRUCTURAL_REFERENCE_CONTRACT,
            "status": "frozen_structural_reference_ready_before_new_target_tasks",
            "source_commit": "fixture-commit",
            "diagnostics": diagnostics,
            "reference_class_cases_sha256": canonical_sha256(reference),
            "predictive_prior_sha256": canonical_sha256(prior),
            "target_agent_calls_seen": False,
            "target_outcomes_seen": False,
            "treatment_outcomes_seen": False,
        },
    )
    return reference_root, source_repo


def test_target_frames_are_deterministic_disjoint_and_anonymous() -> None:
    frame = _target_frame(17)
    frame.loc[0, "source_feature_0"] = np.nan

    first = build_target_frames(frame, task_id="loo-task")
    second = build_target_frames(frame, task_id="loo-task")

    for left, right in zip(first[:3], second[:3], strict=True):
        pd.testing.assert_frame_equal(left, right)
    train, public, hidden, identity = first
    assert (len(train), len(public), len(hidden)) == (96, 128, 96)
    assert (
        set(train["target"]) == set(public["target"]) == set(hidden["target"]) == {0, 1}
    )
    assert all(
        column == "row_id" or column == "target" or column.startswith("f")
        for column in train
    )
    split_indices = [
        set(identity["split_source_indices"][split])
        for split in ("train", "public", "hidden")
    ]
    assert not split_indices[0] & split_indices[1]
    assert not split_indices[0] & split_indices[2]
    assert not split_indices[1] & split_indices[2]
    assert not pd.concat([train, public, hidden]).isna().any().any()
    assert any(
        "missing:" in mapping for mapping in identity["category_mappings"].values()
    )


def test_target_frames_reject_missing_target_labels() -> None:
    frame = _target_frame(23)
    frame.loc[0, "target"] = np.nan

    with pytest.raises(ValueError, match="target labels must be complete"):
        build_target_frames(frame, task_id="loo-task")


def test_loo_reference_excludes_the_complete_source_group(tmp_path: Path) -> None:
    reference_root, _ = _reference_fixture(tmp_path)

    result = build_loo_reference(
        reference_root=reference_root,
        output=tmp_path / "loo",
        task_id="target-task",
        excluded_source_ids={"S003", "S004"},
        excluded_source_group="G2",
    )

    assert result["excluded_source_ids"] == ["S003", "S004"]
    assert result["factor_probabilities"] == {"P001": 0.625, "P002": 0.25}
    evidence = json.loads(
        (tmp_path / "loo" / "prior_package" / "evidence.json").read_text()
    )
    assert {row["source_id"] for row in evidence["sources"]}.isdisjoint(
        {"S003", "S004"}
    )
    assert not (tmp_path / "loo" / "prior_package" / "sources" / "S003").exists()
    prior = json.loads((tmp_path / "loo" / "predictive_prior.json").read_text())
    assert all(
        row["source_id"] not in {"S003", "S004"}
        for factor in prior["factors"]
        for row in factor["source_refs"]
    )


def test_prepare_freezes_source_matched_group_loo_suite(
    tmp_path: Path, monkeypatch
) -> None:
    reference_root, source_repo = _reference_fixture(tmp_path)
    monkeypatch.setattr(
        "scripts.prepare_pmlb_structural_loo_gate._verify_source_commit",
        lambda source, expected: None,
    )
    launcher = tmp_path / "launcher.py"
    launcher.write_text("def main():\n    return 0\n", encoding="utf-8")

    report = prepare(
        source_root=source_repo,
        reference_root=reference_root,
        launcher=launcher,
        output=tmp_path / "suite",
    )

    assert report["task_count"] == 8
    assert report["experimental_role"] == "source_matched_cross_source_group_main_gate"
    assert report["target_agent_calls_seen"] is False
    protocol = json.loads(
        (tmp_path / "suite" / "PMLB_STRUCTURAL_LOO_PROTOCOL.json").read_text()
    )
    assert protocol["experimental_unit"] == "source_group"
    assert protocol["statistical_test"] == (
        "one_sided_exact_paired_sign_flip_over_source_group_mean_deltas"
    )
    suite = json.loads(
        (tmp_path / "suite" / "PMLB_STRUCTURAL_LOO_SUITE.json").read_text()
    )
    for task in suite["tasks"]:
        task_root = tmp_path / "suite" / task["task_id"]
        packet = json.loads(
            (
                task_root / "arms_loo" / "LITERATURE_PRIOR" / "evidence_packet.json"
            ).read_text()
        )
        assert len(packet["results"]) == 4
        assert task["target_source_id"] in task["excluded_source_ids"]
        assert task["target_source_group_excluded"] is True
        assert task["probability_arm_evidence_hash_matched"] is True
        assert task["maximum_startup_knowledge_bytes"] <= 12_000
