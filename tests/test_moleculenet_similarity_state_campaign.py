from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from scripts.analyze_moleculenet_similarity_state_campaign import (
    public_gate,
    weighted_effect,
)
from scripts.moleculenet_similarity_contract import (
    ARMS,
    LITERATURE_PROBABILITY_TRUE,
    STRATUM_QUOTAS,
    TASKS,
    stratum_probabilities,
)
from scripts.run_moleculenet_similarity_state_campaign import (
    _cell,
    _cell_root,
    _tree_sha256,
    _validate_frozen_inputs,
    select_crn_replicates,
)
from scripts.freeze_run_moleculenet_similarity_state_hidden import (
    EXECUTION_NAME,
    PLAN_CONTRACT,
    _freeze_framework,
    analyze_hidden,
)


def test_crn_selection_is_deterministic_and_fills_every_frozen_stratum() -> None:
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
            assert len(first) == sum(STRATUM_QUOTAS.values())
            assert len({row["replicate_id"] for row in first}) == len(first)
            assert {
                stratum: sum(row["stratum"] == stratum for row in first)
                for stratum in STRATUM_QUOTAS
            } == STRATUM_QUOTAS


def test_weighted_effect_uses_natural_stratum_probabilities() -> None:
    pairs = [
        *({"stratum": "shared_true", "delta": 0.02} for _ in range(3)),
        *({"stratum": "literature_only_true", "delta": 0.12} for _ in range(2)),
        {"stratum": "shared_false", "delta": -0.03},
    ]
    probabilities = stratum_probabilities(LITERATURE_PROBABILITY_TRUE)

    means, estimate = weighted_effect(pairs, probabilities, key="delta")

    assert means == {
        "shared_true": pytest.approx(0.02),
        "literature_only_true": pytest.approx(0.12),
        "shared_false": pytest.approx(-0.03),
    }
    assert estimate == pytest.approx(
        0.5 * 0.02
        + (LITERATURE_PROBABILITY_TRUE - 0.5) * 0.12
        + (1.0 - LITERATURE_PROBABILITY_TRUE) * -0.03
    )


def test_public_gate_requires_positive_family_effect_validity_and_audits() -> None:
    passed = public_gate(
        family_weighted_delta=0.01,
        family_literature_only_delta=0.03,
        all_candidates_valid=True,
        all_audits_passed=True,
    )
    invalid = public_gate(
        family_weighted_delta=0.01,
        family_literature_only_delta=0.03,
        all_candidates_valid=False,
        all_audits_passed=True,
    )
    replaced = public_gate(
        family_weighted_delta=0.01,
        family_literature_only_delta=0.03,
        all_candidates_valid=True,
        all_audits_passed=True,
        outcome_based_task_replacement=True,
    )

    assert passed["passed"] is True
    assert invalid["passed"] is False
    assert replaced["passed"] is False


def test_frozen_input_audit_rejects_workspace_and_arm_drift(tmp_path: Path) -> None:
    task = TASKS["bace"]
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


def test_hidden_analysis_uses_only_sealed_paired_metrics(tmp_path: Path) -> None:
    plan_path = tmp_path / "plan.json"
    plan = {
        "contract_version": PLAN_CONTRACT,
        "estimator": {
            "stratum_probabilities": stratum_probabilities(LITERATURE_PROBABILITY_TRUE)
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
                            "task_name": task_name,
                            "framework": framework,
                            "pair_id": pair_id,
                            "arm": arm,
                            "stratum": stratum,
                            "submission_valid": True,
                            "hidden_roc_auc": score,
                        }
                    )
    execution_root = tmp_path / "execution"
    execution_root.mkdir()
    execution = {
        "status": "complete",
        "model_calls": 0,
        "plan_sha256": hashlib.sha256(plan_path.read_bytes()).hexdigest(),
        "all_methods_valid": True,
        "rows": rows,
    }
    (execution_root / EXECUTION_NAME).write_text(
        json.dumps(execution), encoding="utf-8"
    )

    report = analyze_hidden(plan_path=plan_path, execution_root=execution_root)

    assert report["method_count"] == 48
    assert report["pair_count"] == 24
    assert report["model_calls"] == 0
    assert report["framework_results"]["autoresearch"][
        "equal_task_family_hidden_delta"
    ] == pytest.approx(0.05)


def test_hidden_freeze_copies_raw_candidate_not_promoted_incumbent(
    tmp_path: Path,
) -> None:
    task = TASKS["bace"]
    row = {
        "order": 1,
        "task_name": "bace",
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
                "baseline_public_roc_auc": 0.5,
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
    candidate.write_text("CANDIDATE = True\n", encoding="utf-8")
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
                    "final_edit_sha256": {
                        "method.py": hashlib.sha256(incumbent.read_bytes()).hexdigest()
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
    assert copied.read_text(encoding="utf-8") == "CANDIDATE = True\n"
    assert (
        frozen[0]["method_sha256"] != hashlib.sha256(incumbent.read_bytes()).hexdigest()
    )
