from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from scripts.freeze_priorbench_v2_campaign import (
    CONTROL_REPLICATES,
    EXPECTED_CELL_COUNT,
    EXPECTED_TASK_COUNT,
    PRIOR_REPLICATES,
    build_cells,
)
from scripts.generate_priorbench_v2_arms import generate_priorbench_v2_arms
from scripts.reference_class_predictive_prior import (
    compile_reference_class_predictive_prior,
)
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
)
from scripts.run_priorbench_v1_campaign import (
    CAMPAIGN_CONTRACTS,
    EVALUATION_CONTRACT,
    PRIMARY_ENDPOINT,
    _arm_suite_name,
    _cell_root,
    _validate_completed_cell,
)
from scripts.task_prior_contracts import atomic_write_json
from test_generate_predictive_prior_arms import _package, _reference


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_v2_arms_expose_matched_full_probability_distributions(
    tmp_path: Path,
) -> None:
    root = tmp_path / "packages"
    task = root / "fixture-task"
    package, evidence = _package(task / "prior_package", source_count=5)
    reference = _reference(evidence, two_factors=False)
    prior = compile_reference_class_predictive_prior(reference)
    atomic_write_json(task / "reference_class_cases.json", reference)
    atomic_write_json(task / "predictive_prior.json", prior)
    atomic_write_json(
        task / "build_manifest.json",
        {
            "task_id": "fixture-task",
            "family": "fixture",
            "evaluator_sha256": "a" * 64,
        },
    )
    atomic_write_json(
        root / "OWNER_PACKAGE_SUITE.json",
        {
            "contract_version": "egab.priorbench_v1_owner_packages.v1",
            "status": "owner_packages_frozen_before_crn_manifest",
            "task_ids": ["fixture-task"],
            "target_agent_calls_seen": False,
            "target_metrics_computed": False,
            "agent_mount_allowed": False,
        },
    )

    report = generate_priorbench_v2_arms(package_root=root)

    assert report["contract_version"] == "egab.priorbench_v2_arm_suite.v1"
    assert report["probabilities_visible_to_agent"] is True
    assert report["sampled_predictive_states_used"] is False
    literature_root = task / "arms_v2" / "LITERATURE_PRIOR"
    uniform_root = task / "arms_v2" / "UNIFORM_PRIOR"
    assert _sha256(literature_root / "evidence_packet.json") == _sha256(
        uniform_root / "evidence_packet.json"
    )
    literature = json.loads(
        (literature_root / "task_start_prior.json").read_text(encoding="utf-8")
    )
    uniform = json.loads(
        (uniform_root / "task_start_prior.json").read_text(encoding="utf-8")
    )
    assert literature["factors"][0]["probability_true"] != 0.5
    assert uniform["factors"][0]["probability_true"] == 0.5
    assert literature["factors"][0]["credible_interval"]["method"] == "beta_equal_tail"
    assert uniform["factors"][0]["credible_interval"]["method"] == "neutral_control"
    assert not any((task / "arms_v2").rglob("predictive_state_card.json"))


def _campaign_fixture(root: Path) -> tuple[dict[str, object], dict[str, object]]:
    owner_tasks: list[dict[str, str]] = []
    arm_tasks: list[dict[str, object]] = []
    for task_index in range(1, EXPECTED_TASK_COUNT + 1):
        task_id = f"task-{task_index}"
        family = "rule" if task_index <= 3 else "sequence"
        task = root / task_id
        atomic_write_json(
            task / "build_manifest.json",
            {"task_id": task_id, "family": family},
        )
        atomic_write_json(
            task / "predictive_prior.json",
            {
                "factors": [
                    {
                        "factor_id": "P001",
                        "probability_true": 2 / 3 if family == "rule" else 0.3,
                    }
                ]
            },
        )
        arms: dict[str, dict[str, str]] = {}
        for arm in ("NATIVE", "EVIDENCE_ONLY", "LITERATURE_PRIOR", "UNIFORM_PRIOR"):
            manifest = task / "arms_v2" / arm / "arm_manifest.json"
            atomic_write_json(manifest, {"arm": arm, "task_id": task_id})
            arms[arm] = {"manifest_sha256": _sha256(manifest)}
        owner_tasks.append({"task_id": task_id, "family": family})
        arm_tasks.append({"task_id": task_id, "arms": arms})
    owner = {
        "tasks": owner_tasks,
        "task_ids": [row["task_id"] for row in owner_tasks],
    }
    suite = {"tasks": arm_tasks}
    return owner, suite


def test_v2_manifest_has_paired_192_cell_design_without_sampled_states(
    tmp_path: Path,
) -> None:
    owner, arms = _campaign_fixture(tmp_path)

    cells = build_cells(package_root=tmp_path, owner_suite=owner, arm_suite=arms)

    assert len(cells) == EXPECTED_CELL_COUNT
    assert len({row["cell_id"] for row in cells}) == EXPECTED_CELL_COUNT
    assert all(row["startup_seed"] is None for row in cells)
    assert all(row["common_random_number"] is None for row in cells)
    assert all(row["expected_sampled_state"] is None for row in cells)
    prior_rows = [row for row in cells if row["comparison"].startswith("literature")]
    control_rows = [row for row in cells if row["comparison"] == "native_vs_evidence_only"]
    assert len({row["pair_id"] for row in prior_rows}) == 72
    assert len({row["pair_id"] for row in control_rows}) == 24
    assert Counter(row["arm"] for row in prior_rows) == {
        "LITERATURE_PRIOR": EXPECTED_TASK_COUNT * 2 * PRIOR_REPLICATES,
        "UNIFORM_PRIOR": EXPECTED_TASK_COUNT * 2 * PRIOR_REPLICATES,
    }
    assert Counter(row["arm"] for row in control_rows) == {
        "NATIVE": EXPECTED_TASK_COUNT * 2 * CONTROL_REPLICATES,
        "EVIDENCE_ONLY": EXPECTED_TASK_COUNT * 2 * CONTROL_REPLICATES,
    }


def test_shared_executor_accepts_v2_and_validates_without_sampled_state(
    tmp_path: Path,
) -> None:
    assert "egab.priorbench_v2_campaign.v1" in CAMPAIGN_CONTRACTS
    assert _arm_suite_name(
        {
            "contract_version": "egab.priorbench_v2_campaign.v1",
            "arm_suite_name": "ARM_SUITE_V2.json",
        }
    ) == "ARM_SUITE_V2.json"
    cell = FixedPriorCell(
        cell_id="cell-v2",
        task_id="task-v2",
        framework="deepscientist",
        arm="LITERATURE_PRIOR",
        seed=1,
        rounds=1,
        phase="confirmatory",
        allowed_edit_surface=("method.py",),
        metric_key="roc_auc",
        baseline_metric=0.5,
        evaluator_sha256="b" * 64,
    )
    resources = FixedPriorCampaignResources(
        campaign_root=tmp_path / "campaign",
        workspace_seed=tmp_path / "seed",
        arm_bundle=tmp_path / "arm",
        codex_binary=tmp_path / "codex.exe",
        execution_codex_home=tmp_path / "codex-home",
        python=tmp_path / "python.exe",
        deepscientist_src=tmp_path / "ds",
        deepscientist_home_root=tmp_path / "ds-homes",
        deepscientist_home_template=tmp_path / "ds-template",
        autoresearch_root=tmp_path / "autoresearch",
        remote_experiment_root="local",
    )
    root = _cell_root(cell, resources.campaign_root)
    atomic_write_json(
        root / "rounds" / "round_001" / "round_manifest.json",
        {
            "startup_seed": None,
            "startup_sampled_true_ids": [],
            "startup_sampled_false_ids": [],
        },
    )
    atomic_write_json(
        root / "rounds" / "round_001" / "evaluation.json",
        {
            "contract_version": EVALUATION_CONTRACT,
            "primary_endpoint": PRIMARY_ENDPOINT,
            "evaluator_sha256": "b" * 64,
            "metric_value": 0.72,
        },
    )

    report = _validate_completed_cell(
        row={
            "execution_order": 1,
            "startup_seed": None,
            "expected_sampled_state": None,
            "factor_id": "P001",
        },
        cell=cell,
        resources=resources,
    )

    assert report["status"] == "ok"
    assert report["expected_sampled_state"] is None
    assert report["errors"] == []
