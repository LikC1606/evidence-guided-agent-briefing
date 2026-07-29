from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.build_matbench_glass_canary import TASK_ID, build as build_snapshot
from scripts.build_matbench_glass_fixed_prior_v9_experiment import (
    _validate_probability_arms,
    build,
)
from test_task_prior_end_to_end import (
    prepare_latent_compiler_replay,
    run_fixture_pipeline,
)


ROOT = Path(__file__).resolve().parents[1]
DATA = Path(r"D:\My work\datasets\matbench")


def _inputs(tmp_path: Path) -> tuple[Path, Path]:
    replay = prepare_latent_compiler_replay(tmp_path)
    run = run_fixture_pipeline(
        tmp_path / "prior-run",
        prior_mode="latent-scientific-prior",
        compiler_replay_dir=replay,
        task_id=TASK_ID,
    )
    prior = Path(str(run["output_root"]))
    snapshot = tmp_path / "snapshot"
    build_snapshot(
        source=DATA / "matbench_glass.json.gz",
        split_source=DATA / "matbench_v0.1_validation.json",
        output=snapshot,
        launcher=ROOT / "scripts" / "matbench_classification_owner_launcher.py",
        hidden_fold=4,
        public_fold=3,
    )
    return prior, snapshot


def test_v9_builds_five_by_five_for_both_agents_with_three_rounds(
    tmp_path: Path,
) -> None:
    prior, snapshot = _inputs(tmp_path)
    experiment = tmp_path / "experiment"

    audit = build(
        output=experiment,
        prior_root=prior,
        snapshot=snapshot,
        remote_experiment_root="/workspace/air/egab_runs/test-glass-v9",
    )

    execution = json.loads(
        (experiment / "execution_manifest.json").read_text(encoding="utf-8")
    )
    plan = json.loads(
        (experiment / "PUBLIC_DEVELOPMENT_PLAN.json").read_text(encoding="utf-8")
    )
    contract = json.loads(
        (
            experiment
            / "tasks"
            / TASK_ID
            / "workspace_seed"
            / "task_contract.json"
        ).read_text(encoding="utf-8")
    )

    assert audit["status"] == "ok"
    assert audit["cell_count"] == 50
    assert audit["robust_factor_count"] == 2
    assert execution["arms"] == [
        "NATIVE",
        "EVIDENCE_ONLY",
        "UNIFORM_PRIOR",
        "LITERATURE_PRIOR",
        "PERMUTED_PRIOR",
    ]
    assert execution["frameworks"] == ["deepscientist", "autoresearch"]
    assert execution["formal_replicate_ids"] == [1, 2, 3, 4, 5]
    assert execution["formal_rounds"] == 3
    assert execution["prior_use_policy"] == "soft_full_vector_no_global_map"
    assert len(execution["campaign_code_sha256"]) == 64
    assert audit["campaign_code_sha256"] == execution["campaign_code_sha256"]
    assert contract["round_budget"] == 3
    assert len(plan["rows"]) == 50
    assert {
        (row["framework"], row["arm"], row["replicate_id"])
        for row in plan["rows"]
    } == {
        (framework, arm, replicate)
        for framework in execution["frameworks"]
        for arm in execution["arms"]
        for replicate in ("1", "2", "3", "4", "5")
    }


def test_v9_accepts_the_prespecified_one_round_ablation(tmp_path: Path) -> None:
    prior, snapshot = _inputs(tmp_path)

    audit = build(
        output=tmp_path / "one-round",
        prior_root=prior,
        snapshot=snapshot,
        remote_experiment_root="/workspace/air/egab_runs/test-glass-v9-r1",
        rounds=1,
        frameworks=("deepscientist",),
    )

    assert audit["round_budget"] == 1
    assert audit["cell_count"] == 25


def test_v9_rejects_non_prespecified_round_budget(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="round budget must be 1 or 3"):
        build(
            output=tmp_path / "invalid",
            prior_root=tmp_path / "missing-prior",
            snapshot=tmp_path / "missing-snapshot",
            remote_experiment_root="/workspace/air/egab_runs/test-glass-v9-r2",
            rounds=2,
        )


def test_v9_rejects_replicate_ids_the_launcher_cannot_execute(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="replicate IDs must be non-negative integers"):
        build(
            output=tmp_path / "invalid",
            prior_root=tmp_path / "missing-prior",
            snapshot=tmp_path / "missing-snapshot",
            remote_experiment_root="/workspace/air/egab_runs/test-glass-v9",
            replicate_ids=("replicate-a",),
        )


def test_v9_probability_arm_gate_rejects_a_corrupted_permutation(
    tmp_path: Path,
) -> None:
    prior, _ = _inputs(tmp_path)
    arm_root = prior / "arm_artifacts"

    audit = _validate_probability_arms(arm_root)
    permuted_path = arm_root / "PERMUTED_PRIOR" / "task_start_prior.json"
    permuted = json.loads(permuted_path.read_text(encoding="utf-8"))
    permuted["factors"][0]["probability_true"] = 0.51
    permuted["factors"][0]["probability_false"] = 0.49
    permuted_path.write_text(json.dumps(permuted), encoding="utf-8")

    assert audit["permuted_preserves_multiset"] is True
    with pytest.raises(ValueError, match="probability arm audit failed"):
        _validate_probability_arms(arm_root)
