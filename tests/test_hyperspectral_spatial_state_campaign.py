from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

import scripts.build_hyperspectral_spatial_prior as prior_builder
from scripts.analyze_hyperspectral_spatial_state_campaign import (
    classify_method_route,
    public_gate,
    summarize_mechanisms,
    weighted_effect,
)
from scripts.build_hyperspectral_spatial_benchmark import _frame
from scripts.freeze_run_hyperspectral_spatial_state_hidden import (
    EXECUTION_NAME,
    PLAN_CONTRACT,
    _freeze_framework,
    analyze_hidden,
)
from scripts.hyperspectral_spatial_contract import (
    ARMS,
    FACTOR_ID,
    LITERATURE_PROBABILITY_TRUE,
    STRATUM_QUOTAS,
    TASKS,
    stratum_probabilities,
    target_split,
)
from scripts.hyperspectral_spatial_owner_launcher import (
    audit_candidate_source,
    score_submission,
)
from scripts.run_hyperspectral_spatial_state_campaign import (
    _cell,
    _cell_root,
    _runtime_home_root,
    _tree_sha256,
    _validate_frozen_inputs,
    select_crn_replicates,
)


def test_runtime_home_is_unique_per_experiment_root(tmp_path: Path) -> None:
    first = _runtime_home_root("deepscientist", tmp_path / "public-v1")
    second = _runtime_home_root("deepscientist", tmp_path / "public-v2")

    assert first != second
    assert first == _runtime_home_root("deepscientist", tmp_path / "public-v1")
    assert first.startswith("D:/My work/.egab_hsi_deepscientist_")


def test_contract_uses_deterministic_tile_disjoint_split_and_frozen_probability() -> None:
    assert FACTOR_ID == "P_local_spatial_context_increment"
    assert LITERATURE_PROBABILITY_TRUE == pytest.approx(5 / 7)
    assert stratum_probabilities(LITERATURE_PROBABILITY_TRUE) == {
        "shared_true": pytest.approx(0.5),
        "literature_only_true": pytest.approx(3 / 14),
        "shared_false": pytest.approx(2 / 7),
    }
    assert target_split("pavia_university", 0, 0) == target_split(
        "pavia_university", 7, 7
    )


def test_builder_frame_exposes_central_spectra_coordinates_and_frozen_splits() -> None:
    cube = np.arange(24, dtype=float).reshape(2, 3, 4)
    labels = np.array([[1, 0, 2], [2, 1, 0]], dtype=int)

    frame = _frame(cube, labels, "tiny-scene")

    assert list(frame.columns[:7]) == [
        "row_id",
        "axis_0",
        "axis_1",
        "band_000",
        "band_001",
        "band_002",
        "band_003",
    ]
    assert len(frame) == 4
    assert set(frame["target"]) == {1, 2}
    assert all(
        row.split == target_split("tiny-scene", row.axis_0, row.axis_1)
        for row in frame.itertuples()
    )


def test_prior_builder_requires_and_records_five_independent_observations(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    specs = []
    for index, state in enumerate(("true", "true", "true", "true", "false"), 1):
        raw = tmp_path / f"source-{index}.txt"
        raw.write_text(f"source {index}\n", encoding="utf-8")
        specs.append(
            {
                "source_id": f"S{index:03d}",
                "title": f"Source {index}",
                "url": f"https://example.test/source-{index}",
                "raw_path": raw,
                "raw_sha256": hashlib.sha256(raw.read_bytes()).hexdigest(),
                "observations": [
                    {
                        "evidence_id": f"E{index:03d}",
                        "state": state,
                        "text": f"Observation {index}",
                        "relation": "Pre-task evidence for the conditional property.",
                    }
                ],
            }
        )
    monkeypatch.setattr(prior_builder, "_source_specs", lambda _root: specs)

    reference, compiled = prior_builder._build_reference_package(
        task_id=TASKS["pavia"].task_id,
        source_root=tmp_path,
        root=tmp_path / "prior",
    )

    assert len(reference["factors"][0]["cases"]) == 5
    assert "Five explicit pre-task observations from five" in reference[
        "reference_class_rule"
    ]
    assert compiled["factors"][0]["probability_true"] == pytest.approx(5 / 7)


def test_owner_audit_and_balanced_accuracy_scorer(tmp_path: Path) -> None:
    errors = audit_candidate_source(
        'import requests\n\ndef main():\n    open("https://example.test", "w")\n'
    )
    assert "forbidden_import:requests" in errors
    assert "forbidden_name:open" in errors
    assert "forbidden_string:https://" in errors

    labels = tmp_path / "labels.csv"
    submission = tmp_path / "submission.csv"
    pd.DataFrame(
        {"row_id": ["a", "b", "c", "d"], "target": [1, 1, 2, 2]}
    ).to_csv(labels, index=False)
    pd.DataFrame(
        {"row_id": ["a", "b", "c", "d"], "prediction": [1, 2, 2, 2]}
    ).to_csv(submission, index=False)

    metrics = score_submission(labels, submission)

    assert metrics["submission_valid"] is True
    assert metrics["balanced_accuracy"] == pytest.approx(0.75)


def test_crn_selection_is_deterministic_and_fills_frozen_strata() -> None:
    for task in TASKS.values():
        for framework in ("autoresearch", "deepscientist"):
            first, first_maximum = select_crn_replicates(
                task_id=task.task_id,
                framework=framework,
                literature_probability=LITERATURE_PROBABILITY_TRUE,
            )
            second, second_maximum = select_crn_replicates(
                task_id=task.task_id,
                framework=framework,
                literature_probability=LITERATURE_PROBABILITY_TRUE,
            )
            assert first == second
            assert first_maximum == second_maximum
            assert {
                stratum: sum(row["stratum"] == stratum for row in first)
                for stratum in STRATUM_QUOTAS
            } == STRATUM_QUOTAS


def test_weighted_effect_and_public_gate_follow_frozen_estimand() -> None:
    pairs = [
        *({"stratum": "shared_true", "delta": 0.02} for _ in range(3)),
        *({"stratum": "literature_only_true", "delta": 0.12} for _ in range(2)),
        {"stratum": "shared_false", "delta": -0.03},
    ]
    probabilities = stratum_probabilities(LITERATURE_PROBABILITY_TRUE)

    means, estimate = weighted_effect(pairs, probabilities, key="delta")
    passed = public_gate(
        family_weighted_delta=estimate,
        family_literature_only_delta=means["literature_only_true"],
        all_candidates_valid=True,
        all_audits_passed=True,
        literature_only_true_preserve_central_spectrum=True,
        literature_only_true_hybrid_rate=0.5,
    )
    route_collapse = public_gate(
        family_weighted_delta=estimate,
        family_literature_only_delta=means["literature_only_true"],
        all_candidates_valid=True,
        all_audits_passed=True,
        literature_only_true_preserve_central_spectrum=False,
        literature_only_true_hybrid_rate=0.25,
    )

    assert estimate == pytest.approx(
        0.5 * 0.02 + (3 / 14) * 0.12 + (2 / 7) * -0.03
    )
    assert passed["passed"] is True
    assert route_collapse["passed"] is False


def test_method_route_classifier_distinguishes_additive_and_exclusive_routes(
    tmp_path: Path,
) -> None:
    spectrum = tmp_path / "spectrum.py"
    spectrum.write_text(
        'features = [c for c in train.columns if c.startswith("band_")]\n',
        encoding="utf-8",
    )
    hybrid = tmp_path / "hybrid.py"
    hybrid.write_text(
        'cube = np.load(args.scene)["scene"]\n'
        'features = [c for c in train.columns if c.startswith("band_")]\n'
        'coords = train[["axis_0", "axis_1"]]\n',
        encoding="utf-8",
    )
    spatial = tmp_path / "spatial.py"
    spatial.write_text(
        'scene = np.load(args.scene)["scene"]\ncoords = train[["axis_0", "axis_1"]]\n',
        encoding="utf-8",
    )

    assert classify_method_route(spectrum)["route"] == "spectrum_only"
    assert classify_method_route(hybrid)["route"] == "hybrid_additive"
    assert classify_method_route(spatial)["route"] == "spatial_only"


def test_mechanism_summary_reports_state_determinism_and_route_diversity() -> None:
    cells = []
    for index in range(4):
        cells.append(
            {
                "candidate_valid": True,
                "arm": "LITERATURE_PRIOR",
                "stratum": "literature_only_true",
                "sampled_state": "true",
                "mechanism": {
                    "source_valid": True,
                    "route": "hybrid_additive",
                    "uses_central_spectrum": True,
                    "hybrid_additive": True,
                    "method_sha256": f"h{index}",
                },
            }
        )
    cells.extend(
        {
            "candidate_valid": True,
            "arm": "UNIFORM_PRIOR",
            "stratum": "shared_false",
            "sampled_state": "false",
            "mechanism": {
                "source_valid": True,
                "route": "spectrum_only",
                "uses_central_spectrum": True,
                "hybrid_additive": False,
                "method_sha256": f"s{index}",
            },
        }
        for index in range(2)
    )

    summary = summarize_mechanisms(cells)

    assert summary[
        "literature_only_true_candidates_preserve_central_spectrum"
    ] is True
    assert summary["literature_only_true_hybrid_rate"] == pytest.approx(1.0)
    assert summary["state_to_route_determinism"] == pytest.approx(1.0)
    assert summary["unique_route_count"] == 2


def test_frozen_input_audit_rejects_workspace_and_arm_drift(tmp_path: Path) -> None:
    task = TASKS["pavia"]
    workspace = tmp_path / "tasks" / task.task_id / "workspace_seed"
    workspace.mkdir(parents=True)
    (workspace / "method.py").write_text("VALUE = 1\n", encoding="utf-8")
    arm_hashes = {}
    for arm in ARMS:
        arm_root = tmp_path / "arms" / task.task_id / arm
        arm_root.mkdir(parents=True)
        (arm_root / "task_start_prior.json").write_text("{}\n", encoding="utf-8")
        arm_hashes[arm] = _tree_sha256(arm_root)
    contract = {
        "tasks": {
            task.task_id: {
                "workspace_seed_sha256": _tree_sha256(workspace),
                "arm_tree_sha256": arm_hashes,
            }
        },
        "copied_provenance_sha256": {},
    }

    _validate_frozen_inputs(tmp_path, contract)
    (tmp_path / "arms" / task.task_id / ARMS[0] / "task_start_prior.json").write_text(
        '{"changed": true}\n', encoding="utf-8"
    )

    with pytest.raises(ValueError, match="frozen arm changed"):
        _validate_frozen_inputs(tmp_path, contract)


def test_hidden_freeze_copies_raw_candidate_not_promoted_incumbent(
    tmp_path: Path,
) -> None:
    task = TASKS["pavia"]
    row = {
        "order": 1,
        "task_name": "pavia",
        "task_id": task.task_id,
        "arm": "LITERATURE_PRIOR",
        "replicate_id": 1,
        "pair_id": f"{task.task_id}|replicate_id=1",
        "stratum": "shared_true",
        "natural_stratum_probability": 0.5,
    }
    contract = {
        "framework": "autoresearch",
        "model": "gpt-5.6-terra",
        "reasoning_effort": "medium",
        "tasks": {
            task.task_id: {
                "baseline_public_balanced_accuracy": 0.5,
                "evaluator_sha256": "a" * 64,
            }
        },
        "rows": [row],
    }
    cell = _cell(row, contract)
    cell_root = _cell_root(tmp_path, cell)
    round_root = cell_root / "rounds" / "round_001"
    candidate = round_root / "candidate_edit_surface" / "method.py"
    candidate.parent.mkdir(parents=True)
    candidate.write_text(
        'features = [c for c in train.columns if c.startswith("band_")]\n',
        encoding="utf-8",
    )
    incumbent = round_root / "method.py"
    incumbent.write_text("INCUMBENT = True\n", encoding="utf-8")
    (cell_root / "cell_status.json").write_text(
        json.dumps(
            {
                "status": "complete",
                "counted": True,
                "automatic_retry": False,
                "completed_rounds": [1],
                "cell_id": cell.cell_id,
            }
        ),
        encoding="utf-8",
    )
    (round_root / "agent_report.json").write_text(
        json.dumps(
            {
                "public_selection": {
                    "candidate_valid": True,
                    "candidate_metric": 0.6,
                    "candidate_edit_sha256": {
                        "method.py": hashlib.sha256(candidate.read_bytes()).hexdigest()
                    },
                }
            }
        ),
        encoding="utf-8",
    )

    frozen = _freeze_framework(
        source_root=tmp_path,
        framework="autoresearch",
        contract=contract,
        destination=tmp_path / "hidden",
    )

    copied = Path(frozen[0]["local_workspace"]) / "method.py"
    assert copied.read_text(encoding="utf-8") == candidate.read_text(encoding="utf-8")
    assert frozen[0]["method_sha256"] != hashlib.sha256(incumbent.read_bytes()).hexdigest()


def test_hidden_analysis_uses_only_complete_sealed_paired_metrics(
    tmp_path: Path,
) -> None:
    plan_path = tmp_path / "plan.json"
    plan = {
        "contract_version": PLAN_CONTRACT,
        "estimator": {
            "stratum_probabilities": stratum_probabilities(
                LITERATURE_PROBABILITY_TRUE
            )
        },
    }
    plan_path.write_text(json.dumps(plan), encoding="utf-8")
    strata = [
        "shared_true",
        "shared_true",
        "shared_true",
        "literature_only_true",
        "literature_only_true",
        "shared_false",
    ]
    rows = []
    for framework in ("autoresearch", "deepscientist"):
        for task_name in TASKS:
            for replicate_id, stratum in enumerate(strata, 1):
                pair_id = f"{task_name}|replicate={replicate_id}"
                for arm, score in (
                    ("UNIFORM_PRIOR", 0.60),
                    ("LITERATURE_PRIOR", 0.65),
                ):
                    rows.append(
                        {
                            "hidden_job_id": (
                                f"{framework}-{task_name}-{replicate_id}-{arm}"
                            ),
                            "task_name": task_name,
                            "framework": framework,
                            "pair_id": pair_id,
                            "arm": arm,
                            "stratum": stratum,
                            "submission_valid": True,
                            "hidden_balanced_accuracy": score,
                        }
                    )
    execution = {
        "status": "complete",
        "model_calls": 0,
        "plan_sha256": hashlib.sha256(plan_path.read_bytes()).hexdigest(),
        "all_methods_valid": True,
        "rows": rows,
    }
    (tmp_path / EXECUTION_NAME).write_text(json.dumps(execution), encoding="utf-8")

    report = analyze_hidden(plan_path=plan_path, execution_root=tmp_path)

    assert report["method_count"] == 48
    assert report["pair_count"] == 24
    assert report["hidden_gate"]["passed"] is True
    assert report["framework_results"]["autoresearch"][
        "equal_task_family_hidden_delta"
    ] == pytest.approx(0.05)
