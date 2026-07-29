import json
import subprocess
import sys
from pathlib import Path

import pytest

import egab
from scripts.freeze_task_prior import freeze_task_prior
from scripts.run_latent_task_prior_pipeline import main as run_v9_task_prior
from scripts.run_task_prior_pipeline import (
    PIPELINE_STAGES,
    _merge_claim_assessments,
    _merge_property_assessments,
    _pipeline_output_lock,
    build_pipeline_handlers,
    parse_args,
    run_staged_pipeline,
)
from test_task_prior_freeze import make_task_prior


ROOT = Path(__file__).resolve().parents[1]


def test_pipeline_stops_at_first_failed_stage_and_persists_state(tmp_path: Path) -> None:
    calls: list[str] = []

    def succeed(stage: str) -> dict[str, object]:
        calls.append(stage)
        return {"status": "ok", "stage": stage}

    def fail(stage: str) -> dict[str, object]:
        calls.append(stage)
        raise ValueError("fixture acquisition failure")

    handlers = {stage: (lambda stage=stage: succeed(stage)) for stage in PIPELINE_STAGES}
    handlers["sources_acquired"] = lambda: fail("sources_acquired")
    state_path = tmp_path / "pipeline_state.json"

    state = run_staged_pipeline(state_path, handlers)

    assert calls == list(PIPELINE_STAGES[:5])
    assert state["status"] == "failed"
    assert state["failed_stage"] == "sources_acquired"
    assert state["automatic_retries"] == 0
    assert state["completed_stages"] == list(PIPELINE_STAGES[:4])
    assert state_path.is_file()


def test_pipeline_requires_one_handler_per_declared_stage(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="missing pipeline handlers"):
        run_staged_pipeline(tmp_path / "state.json", {})


def test_pipeline_output_lock_rejects_a_concurrent_writer(tmp_path: Path) -> None:
    output = tmp_path / "prior_package"

    with _pipeline_output_lock(output) as lock_path:
        assert lock_path.is_file()
        with pytest.raises(RuntimeError, match="already locked"):
            with _pipeline_output_lock(output):
                pass


def test_claim_assessment_merge_uses_only_explicit_claim_evidence() -> None:
    claims = [
        {
            "claim_id": "C1",
            "statement": "fixture",
            "evidence_ids": ["E1"],
        }
    ]
    assessments = [
        {
            "claim_id": "C1",
            "evidence_id": "E1",
            "relevance": 0.9,
            "scope_match": 0.8,
            "directional_support": 0.7,
        },
        {
            "claim_id": "C1",
            "evidence_id": "E2",
            "relevance": 0.1,
            "scope_match": 0.2,
            "directional_support": 0.3,
        },
    ]

    merged = _merge_claim_assessments(claims, assessments)

    assert merged[0]["evidence_assessments"] == [
        {
            "evidence_id": "E1",
            "relevance": 0.9,
            "scope_match": 0.8,
            "directional_support": 0.7,
        }
    ]
    assert "evidence_ids" not in merged[0]


def test_claim_assessment_merge_rejects_missing_declared_evidence() -> None:
    with pytest.raises(ValueError, match="assessment evidence IDs mismatch"):
        _merge_claim_assessments(
            [{"claim_id": "C1", "evidence_ids": ["E1"]}],
            [{"claim_id": "C1", "evidence_id": "E2"}],
        )


def test_property_assessment_merge_has_no_route_or_intervention_fields() -> None:
    properties = [
        {
            "property_id": "Z1",
            "property_type": "mechanism",
            "proposition": "A latent mechanism is active.",
            "scope_conditions": ["fixture"],
            "observable_implications": ["A measurable pattern is present."],
            "evidence_ids": ["E1"],
        }
    ]
    assessments = [
        {
            "property_id": "Z1",
            "evidence_id": "E1",
            "relevance": 0.9,
            "scope_match": 0.8,
            "directional_support": 0.7,
        }
    ]

    merged = _merge_property_assessments(properties, assessments)

    assert merged[0]["evidence_assessments"] == [
        {
            "evidence_id": "E1",
            "relevance": 0.9,
            "scope_match": 0.8,
            "directional_support": 0.7,
        }
    ]
    assert "evidence_ids" not in merged[0]
    assert "route_id" not in repr(merged)


def test_mutable_pipeline_state_is_not_part_of_frozen_package(tmp_path: Path) -> None:
    task_prior = make_task_prior(tmp_path / "task_prior")
    state = task_prior / ".pipeline" / "pipeline_state.json"
    state.parent.mkdir()
    state.write_text("{}\n", encoding="utf-8")

    manifest = freeze_task_prior(task_prior)

    assert all(not row["path"].startswith(".pipeline/") for row in manifest["files"])


def test_task_prior_commands_are_registered() -> None:
    expected = {
        "task-prior": "scripts/run_task_prior_pipeline.py",
        "task-prior-v9": "scripts/run_latent_task_prior_pipeline.py",
        "task-prior-v12": "scripts/run_decision_task_prior_pipeline.py",
        "prior-admission-v12": "scripts/run_fixed_prior_admission_codex.py",
        "prior-finalize-v12": "scripts/finalize_fixed_prior_v12.py",
        "predictive-prior-v13": "scripts/finalize_predictive_prior_v13.py",
        "task-prior-freeze": "scripts/freeze_task_prior.py",
        "task-prior-arms": "scripts/generate_prior_arm_artifacts.py",
        "task-prior-mount-deepscientist": "scripts/mount_deepscientist_prior.py",
        "task-prior-mount-autoresearch": "scripts/mount_autoresearch_prior.py",
    }
    assert {name: egab.COMMANDS.get(name) for name in expected} == expected
    assert egab.COMMANDS["latent-prior-arms"] == "scripts/generate_latent_prior_arms.py"
    assert egab.COMMANDS["egab-lite-arms"] == "scripts/generate_egab_lite_arms.py"


def test_default_pipeline_exposes_opt_in_task_prior_mode() -> None:
    completed = subprocess.run(
        [sys.executable, "scripts/run_default_briefing_pipeline.py", "--help"],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    assert completed.returncode == 0
    assert "--task-prior" in completed.stdout
    assert "--task-contract" in completed.stdout


def test_task_prior_pipeline_defaults_to_legacy_soft_prior() -> None:
    args = parse_args(["--task-contract", "task.json", "--output", "out"])

    assert args.prior_mode == "soft-prior"


def test_task_prior_pipeline_accepts_explicit_bayesian_prior_mode() -> None:
    args = parse_args(
        [
            "--task-contract",
            "task.json",
            "--output",
            "out",
            "--prior-mode",
            "bayesian-prior",
        ]
    )

    assert args.prior_mode == "bayesian-prior"


def test_task_prior_pipeline_accepts_explicit_theory_aligned_mode() -> None:
    args = parse_args(
        [
            "--task-contract",
            "task.json",
            "--output",
            "out",
            "--prior-mode",
            "theory-aligned-prior",
        ]
    )

    assert args.prior_mode == "theory-aligned-prior"


def test_task_prior_pipeline_accepts_dynamic_task_belief_mode() -> None:
    args = parse_args(
        [
            "--task-contract",
            "task.json",
            "--output",
            "out",
            "--prior-mode",
            "dynamic-task-belief",
        ]
    )

    assert args.prior_mode == "dynamic-task-belief"


def test_task_prior_pipeline_accepts_latent_scientific_prior_mode() -> None:
    args = parse_args(
        [
            "--task-contract",
            "task.json",
            "--output",
            "out",
            "--prior-mode",
            "latent-scientific-prior",
        ]
    )

    assert args.prior_mode == "latent-scientific-prior"


def test_task_prior_pipeline_accepts_decision_separating_prior_mode() -> None:
    args = parse_args(
        [
            "--task-contract",
            "task.json",
            "--output",
            "out",
            "--prior-mode",
            "decision-separating-prior",
        ]
    )

    assert args.prior_mode == "decision-separating-prior"


def _write_controller_only_contract(path: Path) -> None:
    path.write_text(
        json.dumps(
            {
                "contract_version": "egab.task_prior_task_contract.v1",
                "task_id": "fixture-task",
                "task_objective": "fixture",
                "benchmark": "controller-visible benchmark identity",
                "primary_metrics": ["score"],
                "secondary_metrics": [],
                "allowed_edits": ["method.py"],
                "forbidden_edits": ["evaluator.py"],
                "budget": "one round",
                "known_baseline": "starter",
                "reproduction_target": "match starter",
                "task_visible_local_files": ["method.py"],
                "source_constraints": ["public sources"],
                "forbidden_inputs": ["endpoint outcomes"],
                "prior_context": {
                    "timing": "frozen_before_first_attempt",
                    "visibility": "controller_prior_compilation_only",
                    "descriptors": ["controller-only task structure"],
                    "exchangeability_scope": "Matching public studies.",
                    "excluded_information": ["endpoint outcomes"],
                },
            }
        ),
        encoding="utf-8",
    )


def test_decision_pipeline_accepts_controller_only_prior_context(
    tmp_path: Path,
) -> None:
    contract = tmp_path / "task.json"
    _write_controller_only_contract(contract)
    args = parse_args(
        [
            "--task-contract",
            str(contract),
            "--output",
            str(tmp_path / "output"),
            "--prior-mode",
            "decision-separating-prior",
        ]
    )

    report = build_pipeline_handlers(args)["task_contract_validated"]()

    assert report == {"status": "ok", "artifact": "task_contract.json"}


def test_nondecision_pipeline_rejects_controller_only_prior_context(
    tmp_path: Path,
) -> None:
    contract = tmp_path / "task.json"
    _write_controller_only_contract(contract)
    args = parse_args(
        [
            "--task-contract",
            str(contract),
            "--output",
            str(tmp_path / "output"),
            "--prior-mode",
            "latent-scientific-prior",
        ]
    )

    with pytest.raises(
        ValueError, match="prior_context visibility must be shared_with_all_arms"
    ):
        build_pipeline_handlers(args)["task_contract_validated"]()


def test_v9_task_prior_entrypoint_cannot_be_downgraded_to_a_legacy_mode() -> None:
    assert run_v9_task_prior(["--prior-mode", "soft-prior"]) == 2


def test_v9_task_prior_help_hides_legacy_mode_selection() -> None:
    completed = subprocess.run(
        [sys.executable, "egab.py", "task-prior-v9", "--help"],
        cwd=ROOT,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    assert completed.returncode == 0
    assert "--prior-mode" not in completed.stdout


def test_latent_pipeline_requires_task_id_during_contract_validation(
    tmp_path: Path,
) -> None:
    contract = tmp_path / "task.json"
    contract.write_text(
        json.dumps(
            {
                "contract_version": "egab.task_prior_task_contract.v1",
                "task_objective": "fixture",
                "benchmark": "fixture",
                "primary_metrics": ["score"],
                "secondary_metrics": [],
                "allowed_edits": ["method"],
                "forbidden_edits": ["evaluator"],
                "budget": "one round",
                "known_baseline": "starter",
                "reproduction_target": "match starter",
                "task_visible_local_files": [],
                "source_constraints": [],
                "forbidden_inputs": ["hidden labels"],
            }
        ),
        encoding="utf-8",
    )
    args = parse_args(
        [
            "--task-contract",
            str(contract),
            "--output",
            str(tmp_path / "output"),
            "--prior-mode",
            "latent-scientific-prior",
        ]
    )
    handlers = build_pipeline_handlers(args)

    with pytest.raises(ValueError, match="requires task_id"):
        handlers["task_contract_validated"]()
