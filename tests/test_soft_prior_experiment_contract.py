from argparse import Namespace
import json
from pathlib import Path

from scripts.curate_valid_runs import (
    EXCLUDED_FIELDS,
    OUTPUT_FIELDS,
    artifact_contract_errors,
    curate,
)
from scripts.generate_benchmark_run_matrix import build_matrix
from scripts.generate_experiment_protocol import build_protocol, parse_args
from scripts.validate_egab_contracts import validate_experiment_protocol


def test_soft_prior_protocol_uses_three_new_arms_and_shared_evidence_snapshot() -> None:
    args = parse_args(
        [
            "task-root",
            "--experiment-name",
            "soft-prior-fixture",
            "--objective",
            "Improve score",
            "--seed",
            "11",
            "--seed",
            "22",
            "--budget",
            "20 rounds",
            "--task",
            "fixture-task",
            "--metric",
            "score",
            "--framework",
            "deepscientist",
            "--framework",
            "autoresearch",
            "--prior-mode",
            "soft-prior",
        ]
    )

    protocol = build_protocol(args)

    assert [row["name"] for row in protocol["arms"]] == [
        "NO_PRIOR",
        "EVIDENCE_ONLY",
        "SOFT_PRIOR",
    ]
    assert protocol["primary_comparison"]["control_arm"] == "EVIDENCE_ONLY"
    assert protocol["primary_comparison"]["treatment_arm"] == "SOFT_PRIOR"
    assert protocol["secondary_comparisons"][0]["control_arm"] == "NO_PRIOR"
    assert protocol["secondary_comparisons"][0]["treatment_arm"] == "EVIDENCE_ONLY"
    assert protocol["evidence_snapshot_control"]["required_equal_arms"] == [
        "EVIDENCE_ONLY",
        "SOFT_PRIOR",
    ]
    assert "benchmark_native_final_endpoint" in protocol["endpoint_metrics"]
    assert "prior_read_rate" in protocol["mechanism_metrics"]


def test_validator_accepts_generated_soft_prior_protocol(tmp_path: Path) -> None:
    args = parse_args(
        [
            "task-root",
            "--experiment-name",
            "soft-prior-validation",
            "--objective",
            "Improve score",
            "--seed",
            "11",
            "--budget",
            "8 rounds",
            "--task",
            "fixture-task",
            "--metric",
            "score",
            "--framework",
            "deepscientist",
            "--prior-mode",
            "soft-prior",
        ]
    )
    path = tmp_path / "protocol.json"
    path.write_text(json.dumps(build_protocol(args)), encoding="utf-8")

    version, errors = validate_experiment_protocol(path)

    assert version == "egab.experiment_protocol.v1"
    assert errors == []


def bayesian_protocol_args() -> list[str]:
    return [
        "task-root",
        "--experiment-name",
        "bayesian-prior-fixture",
        "--objective",
        "Improve early search utility",
        "--seed",
        "11",
        "--seed",
        "22",
        "--budget",
        "10 rounds",
        "--task",
        "fixture-task",
        "--metric",
        "normalized utility",
        "--framework",
        "deepscientist",
        "--framework",
        "autoresearch",
        "--prior-mode",
        "bayesian-prior",
    ]


def test_bayesian_protocol_registers_four_arms_and_two_primary_contrasts() -> None:
    protocol = build_protocol(parse_args(bayesian_protocol_args()))

    assert [row["name"] for row in protocol["arms"]] == [
        "NO_PRIOR",
        "EVIDENCE_ONLY",
        "UNIFORM_PRIOR",
        "EGAB_PRIOR",
    ]
    comparisons = {
        (row["control_arm"], row["treatment_arm"])
        for row in protocol["primary_comparisons"]
    }
    assert comparisons == {
        ("EVIDENCE_ONLY", "EGAB_PRIOR"),
        ("UNIFORM_PRIOR", "EGAB_PRIOR"),
    }
    assert protocol["primary_comparison"] == protocol["primary_comparisons"][1]
    assert protocol["evidence_snapshot_control"]["required_equal_arms"] == [
        "EVIDENCE_ONLY",
        "UNIFORM_PRIOR",
        "EGAB_PRIOR",
    ]
    assert "normalized_early_best_so_far_auc" in protocol["endpoint_metrics"]
    assert "selected_route_prior_mass" in protocol["mechanism_metrics"]


def test_theory_aligned_protocol_separates_primary_and_diagnostic_arms() -> None:
    args = parse_args(
        [
            *bayesian_protocol_args()[:-1],
            "theory-aligned-prior",
        ]
    )

    protocol = build_protocol(args)

    assert protocol["primary_arms"] == [
        "NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"
    ]
    assert protocol["diagnostic_arms"] == ["PERMUTED_PRIOR"]
    assert protocol["diagnostic_comparisons"] == [
        {"control_arm": "PERMUTED_PRIOR", "treatment_arm": "EGAB_PRIOR"}
    ]


def test_validator_accepts_generated_bayesian_protocol(tmp_path: Path) -> None:
    path = tmp_path / "protocol.json"
    path.write_text(json.dumps(build_protocol(parse_args(bayesian_protocol_args()))))

    version, errors = validate_experiment_protocol(path)

    assert version == "egab.experiment_protocol.v1"
    assert errors == []


def test_soft_prior_run_matrix_uses_new_arm_mount_contracts(tmp_path: Path) -> None:
    args = Namespace(
        benchmark="fixture",
        task="fixture-task",
        seeds=[11],
        budget="20 rounds",
        model_backend="gpt-5.4",
        agent="same downstream agent",
        frameworks=["deepscientist"],
        rounds=1,
        control_model="gpt-5.6",
        evaluator="frozen fixture evaluator",
        allowed_edit_surface="train.py",
        starting_state="pinned fixture commit and dataset",
        diagnostic_arms="",
        prior_mode="soft-prior",
    )

    matrix = build_matrix(args, tmp_path)

    assert matrix["arms"] == ["NO_PRIOR", "EVIDENCE_ONLY", "SOFT_PRIOR"]
    evidence = next(row for row in matrix["runs"] if row["arm"] == "EVIDENCE_ONLY")
    assert evidence["must_mount"] == ["evidence.json", "sources"]
    assert evidence["must_not_mount"] == ["prior.md", "prior.json"]
    assert matrix["matched_run_fields"] == [
        "seed",
        "framework",
        "execution_model",
        "budget",
        "evaluator",
        "allowed_edit_surface",
        "starting_state",
        "evidence_snapshot_sha256",
    ]
    assert evidence["evaluator"] == "frozen fixture evaluator"
    assert evidence["allowed_edit_surface"] == "train.py"
    assert evidence["starting_state"] == "pinned fixture commit and dataset"
    assert evidence["evidence_snapshot_sha256"] == ""
    assert "evidence snapshot" in " ".join(matrix["validity_controls"]).lower()


def test_bayesian_run_matrix_uses_four_arm_mount_contracts(tmp_path: Path) -> None:
    args = Namespace(
        benchmark="fixture",
        task="fixture-task",
        seeds=[11],
        budget="10 rounds",
        model_backend="gpt-5.4",
        agent="same downstream agent",
        frameworks=["deepscientist"],
        rounds=10,
        control_model="gpt-5.6",
        evaluator="frozen fixture evaluator",
        allowed_edit_surface="method.py",
        starting_state="pinned fixture",
        diagnostic_arms="",
        prior_mode="bayesian-prior",
    )

    matrix = build_matrix(args, tmp_path)

    assert matrix["arms"] == [
        "NO_PRIOR",
        "EVIDENCE_ONLY",
        "UNIFORM_PRIOR",
        "EGAB_PRIOR",
    ]
    by_arm = {row["arm"]: row for row in matrix["runs"] if row["round"] == 1}
    assert by_arm["EVIDENCE_ONLY"]["must_not_mount"] == ["prior.md", "prior.json"]
    assert by_arm["UNIFORM_PRIOR"]["must_mount"] == [
        "evidence.json",
        "sources",
        "prior.md",
        "prior.json",
    ]
    assert by_arm["EGAB_PRIOR"]["must_mount"] == by_arm["UNIFORM_PRIOR"]["must_mount"]


def test_theory_aligned_matrix_adds_diagnostic_arm(tmp_path: Path) -> None:
    args = Namespace(
        benchmark="fixture", task="fixture-task", seeds=[11], budget="2 rounds",
        model_backend="gpt-5.4", agent="same downstream agent",
        frameworks=["deepscientist"], rounds=2, control_model="gpt-5.6",
        evaluator="frozen evaluator", allowed_edit_surface="method.py",
        starting_state="pinned fixture", diagnostic_arms="",
        prior_mode="theory-aligned-prior",
    )

    matrix = build_matrix(args, tmp_path)

    assert matrix["arms"] == [
        "NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR", "PERMUTED_PRIOR"
    ]
    assert matrix["primary_arms"] == [
        "NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"
    ]
    assert matrix["diagnostic_arms"] == ["PERMUTED_PRIOR"]


def test_curation_rejects_prior_leakage_into_evidence_only() -> None:
    errors = artifact_contract_errors(
        {
            "arm": "EVIDENCE_ONLY",
            "mounted_artifacts": "evidence.json;sources;prior.md",
            "expected_artifact_hash": "a" * 64,
            "mounted_artifact_hash": "a" * 64,
        },
        require_contract=True,
    )

    assert errors == ["forbidden mounted artifact: prior.md"]


def valid_row(arm: str, snapshot: str = "") -> dict[str, object]:
    return {
        "run_root": "results/campaign",
        "run_dir": f"results/campaign/{arm.lower()}",
        "task_id": "T1",
        "framework": "deepscientist",
        "arm": arm,
        "seed_base": "11",
        "status": "complete",
        "candidate_runs": "20",
        "max_runs": "20",
        "route_rounds": "20",
        "context_contract_ok": "true",
        "policy_ir_verified": "false",
        "evidence_snapshot_sha256": snapshot,
        "prior_use_trace_status": "missing",
    }


def test_curation_rejects_mismatched_evidence_but_not_missing_usage_trace() -> None:
    rows = [
        valid_row("NO_PRIOR"),
        valid_row("EVIDENCE_ONLY", "a" * 64),
        valid_row("SOFT_PRIOR", "b" * 64),
    ]

    valid, excluded = curate(
        rows,
        table_name="fixture",
        allowed_root="campaign",
        arms=["NO_PRIOR", "EVIDENCE_ONLY", "SOFT_PRIOR"],
        claim_tier="confirmatory",
        policy_required_arms=set(),
        require_arm_artifact_contract=False,
    )

    assert valid == []
    assert {
        (row["arm"], row["exclude_reason"])
        for row in excluded
        if row["arm"] in {"EVIDENCE_ONLY", "SOFT_PRIOR"}
    } == {
        ("EVIDENCE_ONLY", "evidence_snapshot_mismatch"),
        ("SOFT_PRIOR", "evidence_snapshot_mismatch"),
    }

    matched = [
        valid_row("NO_PRIOR"),
        valid_row("EVIDENCE_ONLY", "a" * 64),
        valid_row("SOFT_PRIOR", "a" * 64),
    ]
    valid, excluded = curate(
        matched,
        table_name="fixture",
        allowed_root="campaign",
        arms=["NO_PRIOR", "EVIDENCE_ONLY", "SOFT_PRIOR"],
        claim_tier="confirmatory",
        policy_required_arms=set(),
        require_arm_artifact_contract=False,
    )

    assert len(valid) == 3
    assert excluded == []


def test_bayesian_curation_rejects_any_nonempty_arm_snapshot_mismatch() -> None:
    rows = [
        valid_row("NO_PRIOR"),
        valid_row("EVIDENCE_ONLY", "a" * 64),
        valid_row("UNIFORM_PRIOR", "a" * 64),
        valid_row("EGAB_PRIOR", "b" * 64),
    ]

    valid, excluded = curate(
        rows,
        table_name="fixture",
        allowed_root="campaign",
        arms=["NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"],
        claim_tier="confirmatory",
        policy_required_arms=set(),
        require_arm_artifact_contract=False,
    )

    assert valid == []
    assert {
        row["arm"]
        for row in excluded
        if row["exclude_reason"] == "evidence_snapshot_mismatch"
    } == {"EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"}


def test_bayesian_curation_rejects_rows_missing_block_identity() -> None:
    rows = [
        valid_row("NO_PRIOR"),
        valid_row("EVIDENCE_ONLY", "a" * 64),
        valid_row("UNIFORM_PRIOR", "a" * 64),
        valid_row("EGAB_PRIOR", "a" * 64),
    ]
    del rows[0]["task_id"]
    del rows[1]["framework"]

    valid, excluded = curate(
        rows,
        table_name="fixture",
        allowed_root="campaign",
        arms=["NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"],
        claim_tier="confirmatory",
        policy_required_arms=set(),
        require_arm_artifact_contract=False,
    )

    assert valid == []
    assert {
        row["arm"]
        for row in excluded
        if row["exclude_reason"] == "missing_block_identity"
    } == {"NO_PRIOR", "EVIDENCE_ONLY"}


def test_diagnostic_arm_is_not_required_for_primary_block_completeness() -> None:
    arms = [
        "NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR", "PERMUTED_PRIOR"
    ]
    rows = [
        valid_row("NO_PRIOR"),
        valid_row("EVIDENCE_ONLY", "a" * 64),
        valid_row("UNIFORM_PRIOR", "a" * 64),
        valid_row("EGAB_PRIOR", "a" * 64),
    ]

    valid, excluded = curate(
        rows, table_name="fixture", allowed_root="campaign", arms=arms,
        claim_tier="confirmatory", policy_required_arms=set(),
        require_arm_artifact_contract=False,
    )

    assert {row["arm"] for row in valid} == set(arms[:-1])
    assert excluded == []


def test_soft_prior_curation_rejects_rows_missing_block_identity() -> None:
    rows = [
        valid_row("NO_PRIOR"),
        valid_row("EVIDENCE_ONLY", "a" * 64),
        valid_row("SOFT_PRIOR", "a" * 64),
    ]
    for row in rows:
        del row["task_id"]
        del row["framework"]

    valid, excluded = curate(
        rows,
        table_name="fixture",
        allowed_root="campaign",
        arms=["NO_PRIOR", "EVIDENCE_ONLY", "SOFT_PRIOR"],
        claim_tier="confirmatory",
        policy_required_arms=set(),
        require_arm_artifact_contract=False,
    )

    assert valid == []
    assert {
        row["arm"]
        for row in excluded
        if row["exclude_reason"] == "missing_block_identity"
    } == {"NO_PRIOR", "EVIDENCE_ONLY", "SOFT_PRIOR"}


def test_standard_curation_does_not_require_task_prior_block_identity() -> None:
    arms = ["NO_BRIEF", "FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"]
    rows = [valid_row(arm) for arm in arms]
    for row in rows:
        del row["task_id"]
        del row["framework"]

    valid, excluded = curate(
        rows,
        table_name="fixture",
        allowed_root="campaign",
        arms=arms,
        claim_tier="confirmatory",
        policy_required_arms=set(),
        require_arm_artifact_contract=False,
    )

    assert [row["arm"] for row in valid] == arms
    assert excluded == []


def test_curation_excludes_all_duplicate_arms_before_snapshot_matching() -> None:
    rows = [
        valid_row("NO_PRIOR"),
        valid_row("EVIDENCE_ONLY", "a" * 64),
        valid_row("EVIDENCE_ONLY", "b" * 64),
        valid_row("UNIFORM_PRIOR", "b" * 64),
        valid_row("EGAB_PRIOR", "b" * 64),
    ]

    valid, excluded = curate(
        rows,
        table_name="fixture",
        allowed_root="campaign",
        arms=["NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"],
        claim_tier="confirmatory",
        policy_required_arms=set(),
        require_arm_artifact_contract=False,
    )

    assert valid == []
    duplicate_rows = [
        row
        for row in excluded
        if row["exclude_reason"] == "duplicate_arm_in_block"
    ]
    assert [row["evidence_snapshot_sha256"] for row in duplicate_rows] == [
        "a" * 64,
        "b" * 64,
    ]


def test_curation_does_not_complete_blocks_across_task_or_framework() -> None:
    arms = ["NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"]
    rows = []
    for arm in arms[:-1]:
        rows.append(
            {
                **valid_row(arm, "a" * 64),
                "task_id": "T1",
                "framework": "deepscientist",
            }
        )
    rows.append(
        {
            **valid_row("EGAB_PRIOR", "a" * 64),
            "task_id": "T2",
            "framework": "autoresearch",
        }
    )

    valid, excluded = curate(
        rows,
        table_name="fixture",
        allowed_root="campaign",
        arms=arms,
        claim_tier="confirmatory",
        policy_required_arms=set(),
        require_arm_artifact_contract=False,
    )

    assert valid == []
    assert len(excluded) == 4


def test_curation_outputs_preserve_task_and_framework_block_fields() -> None:
    assert {"task_id", "framework"}.issubset(OUTPUT_FIELDS)
    assert {"task_id", "framework"}.issubset(EXCLUDED_FIELDS)


def test_curation_checks_snapshots_within_task_framework_seed_block() -> None:
    arms = ["NO_PRIOR", "EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"]
    rows = []
    for arm, snapshot in {
        "NO_PRIOR": "",
        "EVIDENCE_ONLY": "a" * 64,
        "UNIFORM_PRIOR": "b" * 64,
        "EGAB_PRIOR": "a" * 64,
    }.items():
        rows.append(
            {
                **valid_row(arm, snapshot),
                "task_id": "T1",
                "framework": "deepscientist",
            }
        )
    for arm in arms:
        rows.append(
            {
                **valid_row(arm, "" if arm == "NO_PRIOR" else "c" * 64),
                "task_id": "T2",
                "framework": "autoresearch",
            }
        )

    valid, excluded = curate(
        rows,
        table_name="fixture",
        allowed_root="campaign",
        arms=arms,
        claim_tier="confirmatory",
        policy_required_arms=set(),
        require_arm_artifact_contract=False,
    )

    assert {(row["task_id"], row["framework"], row["arm"]) for row in valid} == {
        ("T2", "autoresearch", arm) for arm in arms
    }
    assert {
        row["arm"]
        for row in excluded
        if row.get("task_id") == "T1"
        and row["exclude_reason"] == "evidence_snapshot_mismatch"
    } == {"EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR"}
