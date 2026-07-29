from __future__ import annotations

import hashlib
import json
from pathlib import Path

from scripts.build_heldout_fixed_prior_v12_experiment import build
from scripts.generate_fixed_prior_arms import (
    ALL_ARMS,
    DECISION_ARM_CONTRACT,
    MAIN_ARMS,
)
from scripts.run_fixed_prior_agent_round import OPEN_PROPOSAL_SKILL_SHA256


TASK_ID = "heldout-task"


def _write_json(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload) + "\n", encoding="utf-8")


def _fixture(
    tmp_path: Path, *, arms: tuple[str, ...] = ALL_ARMS
) -> tuple[Path, Path, Path]:
    snapshot = tmp_path / "snapshot"
    workspace = snapshot / "workspace_seed"
    owner = snapshot / "owner_eval"
    _write_json(
        workspace / "task_contract.json",
        {
            "task_id": TASK_ID,
            "allowed_edit_surface": ["method.py"],
            "metric_key": "rmse",
            "metric_direction": "decrease",
            "public_validation_entrypoint": "validate_public.py",
        },
    )
    workspace_files = {
        "method.py": "method.py\n",
        "program.md": "program.md\n",
        "validate_public.py": "validate_public.py\n",
        "score_public.py": "score_public.py\n",
        "public/train.csv": (
            "unit_id,cycle,sensor,target\n"
            "1,1,10,2\n"
            "1,2,11,1\n"
            "1,3,12,0\n"
            "2,1,20,1\n"
            "2,2,21,0\n"
        ),
        "public/validation_inputs.csv": (
            "unit_id,cycle,sensor\n"
            "3,1,30\n"
            "3,2,31\n"
            "4,1,40\n"
        ),
        "public/validation_labels.csv": "row_id,target\n3,4\n4,5\n",
    }
    for relative, content in workspace_files.items():
        path = workspace / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    for relative in (
        "launcher.py",
        "scorer.py",
        "public_inputs.csv",
        "public_labels.csv",
        "test_inputs.csv",
        "test_labels.csv",
    ):
        path = owner / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(relative + "\n", encoding="utf-8")
    _write_json(
        snapshot / "build_manifest.json",
        {
            "task_id": TASK_ID,
            "evaluator_code_sha256": "a" * 64,
            "split_seed": 17,
        },
    )
    baseline = tmp_path / "baseline.json"
    _write_json(
        baseline,
        {
            "status": "ok",
            "rmse": 12.5,
            "evaluator_sha256": "a" * 64,
            "prediction_count": 4,
        },
    )
    final = tmp_path / "final"
    _write_json(
        final / "FINALIZATION_DECISION.json",
        {
            "contract_version": "egab.fixed_prior_v12_finalization.v1",
            "task_id": TASK_ID,
            "admission_status": "admitted",
            "treatment_arms_generated": True,
            "arms": list(arms),
        },
    )
    for arm in arms:
        arm_root = final / "arms" / arm
        _write_json(
            arm_root / "arm_manifest.json",
            {
                "contract_version": DECISION_ARM_CONTRACT,
                "task_id": TASK_ID,
                "arm": arm,
                "proposal_space": "open",
                "online_prior_update": False,
                "evidence_packet_sha256": None if arm == "NATIVE" else "b" * 64,
                "factor_text_sha256": (
                    "c" * 64 if arm in {"UNIFORM_PRIOR", "LITERATURE_PRIOR", "PERMUTED_PRIOR"} else None
                ),
                "decision_bridge_sha256": "d" * 64,
                "admission_audit_sha256": "e" * 64,
            },
        )
        if arm == "LITERATURE_PRIOR":
            _write_json(
                arm_root / "task_start_prior.json",
                {"task_id": TASK_ID, "evidence_snapshot_sha256": "f" * 64},
            )
    return snapshot, final, baseline


def test_builds_label_isolated_randomized_v12_experiment(tmp_path: Path) -> None:
    snapshot, final, baseline = _fixture(tmp_path)
    output = tmp_path / "experiment"

    audit = build(
        output=output,
        finalization_root=final,
        snapshot=snapshot,
        baseline_metrics=baseline,
        protocol_id="egab-heldout-test-v12",
        remote_experiment_root="/workspace/air/egab_runs/heldout-test-v12",
        replicate_ids=(1, 2, 3),
        rounds=3,
        randomization_seed=91,
    )

    assert audit["status"] == "ok"
    assert not (
        output
        / "tasks"
        / TASK_ID
        / "workspace_seed"
        / "public"
        / "validation_labels.csv"
    ).exists()
    assert not (
        output / "remote_snapshot" / "agent_seed" / "public" / "validation_labels.csv"
    ).exists()
    assert (output / "remote_snapshot" / "owner_eval" / "public_labels.csv").is_file()
    plan = json.loads((output / "CONFIRMATORY_PLAN.json").read_text())
    assert len(plan["rows"]) == 15
    for replicate_id in ("1", "2", "3"):
        assert {
            row["arm"] for row in plan["rows"] if row["replicate_id"] == replicate_id
        } == set(ALL_ARMS)
    execution = json.loads((output / "execution_manifest.json").read_text())
    assert execution["formal_rounds"] == 3
    assert execution["formal_phase"] == "confirmatory"
    assert execution["hidden_evaluation_allowed"] is True
    assert execution["baseline_metric"] == {TASK_ID: 12.5}
    assert execution["agent_public_evaluation_budget"] == 0
    assert execution["invalid_candidate_policy"] == (
        "one_metric_blind_implementation_repair_then_restore_incumbent_"
        "zero_public_utility_continue"
    )
    assert execution["agent_process_failure_policy"] == "fatal_no_automatic_retry"
    assert execution["open_proposal_skill_sha256"] == OPEN_PROPOSAL_SKILL_SHA256
    task_contract = json.loads(
        (output / "tasks" / TASK_ID / "workspace_seed" / "task_contract.json").read_text()
    )
    assert task_contract["round_budget"] == 3
    assert task_contract["agent_context_files"] == ["public_data_profile.json"]
    profile_path = (
        output / "tasks" / TASK_ID / "workspace_seed" / "public_data_profile.json"
    )
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    assert profile["contract_version"] == "egab.public_data_profile.v1"
    assert profile["visibility"] == "shared_with_all_arms"
    assert profile["counts"] == {
        "train_rows": 5,
        "validation_rows": 3,
        "train_units": 2,
        "validation_units": 2,
    }
    assert profile["training_target"] == {
        "column": "target",
        "minimum": 0.0,
        "maximum": 2.0,
        "maximum_frequency": {"count": 1, "fraction": 0.2},
    }
    assert profile["terminal_cycle_ranges"]["train"] == {
        "unit_count": 2,
        "minimum": 2.0,
        "maximum": 3.0,
    }
    assert profile["terminal_cycle_ranges"]["validation"] == {
        "unit_count": 2,
        "minimum": 1.0,
        "maximum": 2.0,
    }
    remote_profile = output / "remote_snapshot" / "agent_seed" / "public_data_profile.json"
    assert remote_profile.read_bytes() == profile_path.read_bytes()


def test_builds_four_core_arms_when_permutation_is_not_actionable(
    tmp_path: Path,
) -> None:
    snapshot, final, baseline = _fixture(tmp_path, arms=MAIN_ARMS)
    output = tmp_path / "experiment"

    audit = build(
        output=output,
        finalization_root=final,
        snapshot=snapshot,
        baseline_metrics=baseline,
        protocol_id="egab-heldout-core-test-v12",
        remote_experiment_root="/workspace/air/egab_runs/heldout-core-test-v12",
        replicate_ids=(1, 2, 3),
        rounds=3,
        randomization_seed=91,
    )

    plan = json.loads((output / "CONFIRMATORY_PLAN.json").read_text())
    execution = json.loads((output / "execution_manifest.json").read_text())

    assert audit["cell_count"] == 12
    assert set(audit["arm_sha256"]) == set(MAIN_ARMS)
    assert len(plan["rows"]) == 12
    assert {row["arm"] for row in plan["rows"]} == set(MAIN_ARMS)
    assert execution["arms"] == list(MAIN_ARMS)
    assert not (output / "arms" / TASK_ID / "PERMUTED_PRIOR").exists()


def test_builds_non_csv_metric_with_hidden_deferred_until_complete_block(
    tmp_path: Path,
) -> None:
    snapshot, final, baseline = _fixture(tmp_path, arms=MAIN_ARMS)
    workspace = snapshot / "workspace_seed"
    for name in ("train.csv", "validation_inputs.csv", "validation_labels.csv"):
        (workspace / "public" / name).unlink()
    (workspace / "public" / "train.tsv").write_text(
        "sample_id\tX001\tX002\tlabel\n"
        "0\t1\t10\tA\n"
        "1\t3\t14\tB\n"
        "2\t5\t18\tA\n",
        encoding="utf-8",
    )
    cases = workspace / "public" / "cases"
    cases.mkdir()
    (cases / "case-001.tsv").write_text(
        "sample_id\tX001\tX002\n"
        "0\t2\t12\n"
        "1\t4\t20\n",
        encoding="utf-8",
    )
    contract_path = workspace / "task_contract.json"
    contract = json.loads(contract_path.read_text(encoding="utf-8"))
    contract["metric_key"] = "balanced_accuracy"
    contract["metric_direction"] = "increase"
    _write_json(contract_path, contract)
    _write_json(
        baseline,
        {
            "status": "ok",
            "balanced_accuracy": 0.4,
            "evaluator_sha256": "a" * 64,
        },
    )
    owner = snapshot / "owner_eval"
    manifest_path = snapshot / "build_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["owner_evaluator_sha256"] = {
        path.relative_to(owner).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(owner.rglob("*"))
        if path.is_file()
    }
    _write_json(manifest_path, manifest)
    output = tmp_path / "experiment"

    audit = build(
        output=output,
        finalization_root=final,
        snapshot=snapshot,
        baseline_metrics=baseline,
        protocol_id="egab-heldout-classification-test-v12",
        remote_experiment_root="/workspace/air/egab_runs/heldout-classification-test-v12",
        replicate_ids=(1, 2, 3),
        rounds=4,
        randomization_seed=92,
        defer_hidden_until_block_complete=True,
        frameworks=("deepscientist",),
    )

    execution = json.loads((output / "execution_manifest.json").read_text())
    assert audit["metric_key"] == "balanced_accuracy"
    assert audit["hidden_evaluation_deferred_until_block_complete"] is True
    assert execution["baseline_metric"] == {TASK_ID: 0.4}
    assert execution["formal_phase"] == "development"
    assert execution["frameworks"] == ["deepscientist"]
    assert execution["hidden_evaluation_allowed"] is False
    assert (output / "PUBLIC_DEVELOPMENT_PLAN.json").is_file()
    plan = json.loads((output / "PUBLIC_DEVELOPMENT_PLAN.json").read_text())
    assert {row["framework"] for row in plan["rows"]} == {"deepscientist"}
    assert not (output / "CONFIRMATORY_PLAN.json").exists()
    task_root = output / "tasks" / TASK_ID / "workspace_seed"
    task_contract = json.loads((task_root / "task_contract.json").read_text())
    assert task_contract["agent_context_files"] == ["public_data_profile.json"]
    profile = json.loads((task_root / "public_data_profile.json").read_text())
    assert profile["profile_type"] == "multidomain_tabular_classification"
    assert profile["counts"] == {
        "train_rows": 3,
        "case_rows": {"case-001": 2},
    }
    assert profile["training_labels"] == {
        "column": "label",
        "class_count": 2,
        "counts": {"A": 2, "B": 1},
    }
    assert profile["schema"]["feature_columns"] == ["X001", "X002"]
    assert "feature_groups" not in profile
    features = {row["name"]: row for row in profile["feature_marginals"]}
    assert features["X001"]["source"] == {"mean": 3.0, "std": 1.63299316}
    assert features["X001"]["cases"]["case-001"] == {
        "mean": 3.0,
        "std": 1.0,
        "standardized_mean_shift": 0.0,
        "log_scale_ratio": -0.49041463,
    }
    assert features["X002"]["cases"]["case-001"] == {
        "mean": 16.0,
        "std": 4.0,
        "standardized_mean_shift": 0.61237244,
        "log_scale_ratio": 0.20273255,
    }
