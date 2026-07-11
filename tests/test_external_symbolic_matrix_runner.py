import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

import scripts.run_external_symbolic_matrix as matrix_module
from scripts.run_external_symbolic_matrix import (
    COMPLETE,
    INVALID_STRATEGY_FALLBACK_SCORED,
    MatrixExecutionConfig,
    MISSING_METRICS,
    TIMEOUT_BEFORE_SUBMISSION,
    _initial_state,
    _load_or_initialize_state,
    build_framework_round,
    campaign_identity,
    main as matrix_main,
    execute_counted_job,
    planned_jobs,
    prepare_job_workspace,
    run_sequential,
    should_launch_next,
    write_dry_run,
)
from scripts.run_autoresearch_symbolic_round import AutoResearchRound
from scripts.run_deepscientist_symbolic_round import DeepScientistRound
from scripts.prepare_external_symbolic_task import prepare_task
from scripts.symbolic_action_binding import extract_action_bindings
from scripts.symbolic_strategy_contract import fallback_strategy
from tests.test_external_symbolic_task_package import write_valid_v3_bundle
from tests.test_verify_policy_ir_artifacts import write_valid_v2_bundle


ROOT = Path(__file__).resolve().parents[1]
CATALOG = Path(__file__).parent / "fixtures" / "external_symbolic_source_catalog.json"
POLICY_SOURCE = ROOT / "examples" / "minimal" / "task"


def _prepare_v2_task(tmp_path: Path) -> Path:
    policy_source = write_valid_v2_bundle(tmp_path / "policy_v2")
    (policy_source / "reviewed_memo_v2.md").write_text(
        "# Reviewed Memo v2\n\n- E001: reviewed source.\n", encoding="utf-8"
    )
    package = prepare_task(
        CATALOG,
        tmp_path / "package_v2",
        policy_source=policy_source,
        pilot_count=3,
        paper_count=6,
    )
    return Path(package["task_root"])


def _prepare_v3_task(tmp_path: Path) -> Path:
    policy_source = write_valid_v2_bundle(tmp_path / "policy_v3")
    (policy_source / "reviewed_memo_v2.md").write_text(
        "# Reviewed Memo v2\n\n- E001: reviewed source.\n", encoding="utf-8"
    )
    package = prepare_task(
        CATALOG,
        tmp_path / "package_v3",
        policy_source=policy_source,
        pilot_count=3,
        paper_count=6,
        action_binding=True,
    )
    return Path(package["task_root"])


def _prepare_v4_task(tmp_path: Path) -> Path:
    policy_source = write_valid_v3_bundle(tmp_path / "policy_v4")
    policy_path = policy_source / "policy_ir.json"
    policy = json.loads(policy_path.read_text(encoding="utf-8"))
    policy["route_clusters"][0]["action_constraints"] = {
        "contract_version": "egab.route_action_constraints.v1",
        "adapter_id": "external_symbolic.strategy-tags.v1",
        "require_any": ["family:polynomial", "family:rational"],
        "require_all": ["terms:small"],
        "forbid": [],
        "exception_required_for_any": ["family:rational"],
    }
    policy_path.write_text(json.dumps(policy, indent=2) + "\n", encoding="utf-8")
    package = prepare_task(
        CATALOG,
        tmp_path / "package_v4",
        policy_source=policy_source,
        pilot_count=3,
        paper_count=6,
        route_action_policy=True,
    )
    return Path(package["task_root"])


def _write_v4_framework_outputs(current_job, workspace: Path, *, family: str) -> None:
    manifest = json.loads(
        (workspace / "public" / "manifest.json").read_text(encoding="utf-8")
    )
    formula_ids = [str(row["formula_id"]) for row in manifest["problems"]]
    strategy = fallback_strategy(formula_ids, current_job.round_index)
    for row in strategy["formula_strategies"]:
        row["family"] = family
    bindings = extract_action_bindings(strategy, formula_ids)
    (workspace / "strategy.json").write_text(json.dumps(strategy), encoding="utf-8")
    (workspace / "round_ledger.md").write_text("submitted\n", encoding="utf-8")
    (workspace / "decision_trace.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.decision_trace.v2",
                "arm": current_job.arm,
                "round": current_job.round_index,
                "decisions": [
                    {
                        "unit_id": formula_id,
                        "incumbent_route_id": None,
                        "candidate_route_ids": ["route-a"],
                        "guard_checks": [
                            {
                                "rule_id": "guard-001",
                                "candidate_route_id": "route-a",
                                "outcome": "pass",
                                "observation": "The public prerequisite is present.",
                            }
                        ],
                        "selected_route_id": "route-a",
                        "selected_action_id": bindings[formula_id],
                        "action": "select",
                        "action_observation": "Selected from public evidence.",
                        "evidence_ids": ["E001"],
                        "exception": None,
                    }
                    for formula_id in formula_ids
                ],
            }
        ),
        encoding="utf-8",
    )


def _write_v3_framework_outputs(current_job, workspace: Path, *, mismatch: bool) -> None:
    manifest = json.loads(
        (workspace / "public" / "manifest.json").read_text(encoding="utf-8")
    )
    formula_ids = [str(row["formula_id"]) for row in manifest["problems"]]
    strategy = fallback_strategy(formula_ids, current_job.round_index)
    bindings = extract_action_bindings(strategy, formula_ids)
    (workspace / "strategy.json").write_text(json.dumps(strategy), encoding="utf-8")
    (workspace / "round_ledger.md").write_text("submitted\n", encoding="utf-8")
    (workspace / "decision_trace.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.decision_trace.v2",
                "arm": current_job.arm,
                "round": current_job.round_index,
                "decisions": [
                    {
                        "unit_id": formula_id,
                        "incumbent_route_id": None,
                        "candidate_route_ids": ["local-route"],
                        "guard_checks": [],
                        "selected_route_id": "local-route",
                        "selected_action_id": (
                            "sha256:" + "0" * 64
                            if mismatch and index == 0
                            else bindings[formula_id]
                        ),
                        "action": "select",
                        "action_observation": "Selected from public data.",
                        "evidence_ids": [],
                        "exception": None,
                    }
                    for index, formula_id in enumerate(formula_ids)
                ],
            }
        ),
        encoding="utf-8",
    )


def _write_identity_package(task_root: Path) -> dict[str, object]:
    benchmark_identity = {
        "catalog_sha256": "a" * 64,
        "selection_audit_sha256": "b" * 64,
        "source_commit": "c" * 40,
    }
    task_root.mkdir(parents=True)
    (task_root / "benchmark_provenance.json").write_text(
        json.dumps(
            {
                "contract_version": "egab.symbolic_benchmark_provenance.v1",
                **benchmark_identity,
            },
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    policy_manifest = task_root / "policy_source_manifest.json"
    policy_manifest.write_text(
        json.dumps(
            {
                "contract_version": "egab.symbolic_policy_source_manifest.v1",
                "artifacts": [{"path": "policy_ir.json", "sha256": "d" * 64}],
            },
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return {
        "benchmark_identity": benchmark_identity,
        "policy_source_sha256": hashlib.sha256(policy_manifest.read_bytes()).hexdigest(),
    }


def _write_v2_identity_package(task_root: Path) -> dict[str, object]:
    expected = _write_identity_package(task_root)
    policy_manifest = task_root / "policy_source_manifest.json"
    manifest = json.loads(policy_manifest.read_text(encoding="utf-8"))
    manifest.update(
        {
            "contract_version": "egab.symbolic_policy_source_manifest.v2",
            "policy_contract_version": "egab.policy_ir.v2",
            "policy_ir_schema_sha256": "e" * 64,
            "decision_trace_schema_sha256": "f" * 64,
        }
    )
    policy_manifest.write_text(json.dumps(manifest, sort_keys=True) + "\n", encoding="utf-8")
    return {
        **expected,
        "policy_source_sha256": hashlib.sha256(policy_manifest.read_bytes()).hexdigest(),
        "policy_contract_version": "egab.policy_ir.v2",
        "policy_ir_schema_sha256": "e" * 64,
        "decision_trace_schema_sha256": "f" * 64,
    }


def _write_v3_identity_package(task_root: Path) -> dict[str, object]:
    expected = _write_v2_identity_package(task_root)
    policy_manifest = task_root / "policy_source_manifest.json"
    manifest = json.loads(policy_manifest.read_text(encoding="utf-8"))
    binding_fields = {
        "decision_trace_contract_version": "egab.decision_trace.v2",
        "action_binding_contract_version": "egab.action_binding.v1",
        "action_binding_adapter_id": "external_symbolic.strategy-row.v1",
        "action_binding_source_artifact": "strategy.json",
    }
    manifest.update(
        contract_version="egab.symbolic_policy_source_manifest.v3",
        **binding_fields,
    )
    policy_manifest.write_text(json.dumps(manifest, sort_keys=True) + "\n", encoding="utf-8")
    return {
        **expected,
        "policy_source_sha256": hashlib.sha256(policy_manifest.read_bytes()).hexdigest(),
        **binding_fields,
    }


def _write_v4_identity_package(task_root: Path) -> dict[str, object]:
    expected = _write_v3_identity_package(task_root)
    policy_manifest = task_root / "policy_source_manifest.json"
    manifest = json.loads(policy_manifest.read_text(encoding="utf-8"))
    route_fields = {
        "route_action_contract_version": "egab.route_action_constraints.v1",
        "route_action_adapter_id": "external_symbolic.strategy-tags.v1",
        "route_action_source_artifact": "strategy.json",
    }
    manifest.update(
        contract_version="egab.symbolic_policy_source_manifest.v4",
        policy_contract_version="egab.policy_ir.v3",
        policy_ir_schema_sha256="1" * 64,
        **route_fields,
    )
    policy_manifest.write_text(json.dumps(manifest, sort_keys=True) + "\n", encoding="utf-8")
    return {
        **expected,
        "policy_source_sha256": hashlib.sha256(policy_manifest.read_bytes()).hexdigest(),
        "policy_contract_version": "egab.policy_ir.v3",
        "policy_ir_schema_sha256": "1" * 64,
        **route_fields,
    }


def test_pilot_has_exactly_eight_jobs() -> None:
    jobs = planned_jobs(mode="pilot")
    assert len(jobs) == 8
    assert {job.framework for job in jobs} == {"deepscientist", "autoresearch"}
    assert {job.arm for job in jobs} == {"FREE_TEXT_BRIEF", "VERIFIED_POLICY_BRIEF"}
    assert {job.round_index for job in jobs} == {1, 2}
    assert len({job.job_id for job in jobs}) == 8


def test_campaign_state_records_benchmark_and_policy_identity(tmp_path: Path) -> None:
    expected = _write_identity_package(tmp_path / "task")

    identity = campaign_identity(tmp_path / "task")
    state = _initial_state(planned_jobs("pilot"), identity)

    assert identity == expected
    assert state["benchmark_identity"] == expected["benchmark_identity"]
    assert state["policy_source_sha256"] == expected["policy_source_sha256"]
    assert all(row["benchmark_identity"] == expected["benchmark_identity"] for row in state["jobs"])
    assert all(row["policy_source_sha256"] == expected["policy_source_sha256"] for row in state["jobs"])


def test_campaign_state_records_and_locks_v2_schema_identity(tmp_path: Path) -> None:
    expected = _write_v2_identity_package(tmp_path / "task")
    jobs = planned_jobs("pilot")

    identity = campaign_identity(tmp_path / "task")
    state = _initial_state(jobs, identity)

    assert identity == expected
    for name in [
        "policy_contract_version",
        "policy_ir_schema_sha256",
        "decision_trace_schema_sha256",
    ]:
        assert state[name] == expected[name]
        assert all(row[name] == expected[name] for row in state["jobs"])
    state_path = tmp_path / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    changed = {**identity, "decision_trace_schema_sha256": "0" * 64}
    with pytest.raises(ValueError, match="campaign identity"):
        _load_or_initialize_state(jobs, state_path, changed)


def test_campaign_state_records_and_locks_v3_binding_identity(tmp_path: Path) -> None:
    expected = _write_v3_identity_package(tmp_path / "task")
    jobs = planned_jobs("pilot")

    identity = campaign_identity(tmp_path / "task")
    state = _initial_state(jobs, identity)

    assert identity == expected
    assert state["action_binding_adapter_id"] == "external_symbolic.strategy-row.v1"
    state_path = tmp_path / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    changed = {**identity, "action_binding_adapter_id": "changed.adapter.v1"}
    with pytest.raises(ValueError, match="campaign identity"):
        _load_or_initialize_state(jobs, state_path, changed)


@pytest.mark.parametrize(
    "field",
    [
        "route_action_contract_version",
        "route_action_adapter_id",
        "route_action_source_artifact",
    ],
)
def test_campaign_state_records_and_locks_v4_route_identity(
    tmp_path: Path, field: str
) -> None:
    expected = _write_v4_identity_package(tmp_path / "task")
    jobs = planned_jobs("pilot")

    identity = campaign_identity(tmp_path / "task")
    state = _initial_state(jobs, identity)

    assert identity == expected
    assert state[field] == expected[field]
    assert all(row[field] == expected[field] for row in state["jobs"])
    state_path = tmp_path / "state.json"
    state_path.write_text(json.dumps(state), encoding="utf-8")
    changed = {**identity, field: "changed.value"}
    with pytest.raises(ValueError, match="campaign identity"):
        _load_or_initialize_state(jobs, state_path, changed)


def test_existing_campaign_state_rejects_changed_identity(tmp_path: Path) -> None:
    jobs = planned_jobs("pilot")
    state_path = tmp_path / "campaign_state.json"
    identity = {
        "benchmark_identity": {
            "catalog_sha256": "a" * 64,
            "selection_audit_sha256": "b" * 64,
            "source_commit": "c" * 40,
        },
        "policy_source_sha256": "d" * 64,
    }
    state_path.write_text(json.dumps(_initial_state(jobs, identity)), encoding="utf-8")
    changed = {**identity, "policy_source_sha256": "e" * 64}

    with pytest.raises(ValueError, match="campaign identity"):
        _load_or_initialize_state(jobs, state_path, changed)


def test_existing_campaign_state_rejects_changed_job_identity(tmp_path: Path) -> None:
    jobs = planned_jobs("pilot")
    state_path = tmp_path / "campaign_state.json"
    identity = {
        "benchmark_identity": {
            "catalog_sha256": "a" * 64,
            "selection_audit_sha256": "b" * 64,
            "source_commit": "c" * 40,
        },
        "policy_source_sha256": "d" * 64,
    }
    state = _initial_state(jobs, identity)
    state["jobs"][0]["benchmark_identity"]["catalog_sha256"] = "0" * 64
    state_path.write_text(json.dumps(state), encoding="utf-8")

    with pytest.raises(ValueError, match="job identity"):
        _load_or_initialize_state(jobs, state_path, identity)


def test_paper_has_exactly_seventy_two_jobs_in_dependency_safe_order() -> None:
    jobs = planned_jobs(mode="paper")
    assert len(jobs) == 72
    positions = {job.job_id: index for index, job in enumerate(jobs)}
    for job in jobs:
        if job.round_index > 1:
            previous = job.with_round(job.round_index - 1)
            assert positions[previous.job_id] < positions[job.job_id]
    first_arm_by_block = {}
    for job in jobs:
        first_arm_by_block.setdefault((job.framework, job.repetition), job.arm)
    assert len(set(first_arm_by_block.values())) > 1


def test_smoke_has_twelve_single_round_cells() -> None:
    jobs = planned_jobs(mode="smoke")
    assert len(jobs) == 12
    assert {job.round_index for job in jobs} == {1}
    assert {job.arm for job in jobs} == {
        "NO_BRIEF",
        "FREE_TEXT_BRIEF",
        "VERIFIED_POLICY_BRIEF",
    }


def test_failed_job_is_recorded_and_not_retried() -> None:
    assert should_launch_next(status="planned", retry_count=0) is True
    assert should_launch_next(status=MISSING_METRICS, retry_count=0) is False
    assert should_launch_next(status=TIMEOUT_BEFORE_SUBMISSION, retry_count=0) is False
    assert should_launch_next(status="planned", retry_count=1) is False


def test_sequential_runner_persists_failure_without_retry(tmp_path: Path) -> None:
    jobs = planned_jobs(mode="pilot")[:3]
    calls = []

    def execute(job):
        calls.append(job.job_id)
        return {"status": MISSING_METRICS if len(calls) == 2 else COMPLETE}

    state_path = tmp_path / "campaign_state.json"
    first = run_sequential(jobs, state_path, execute)
    second = run_sequential(jobs, state_path, execute)

    assert len(calls) == 3
    assert [row["status"] for row in first["jobs"]] == [COMPLETE, MISSING_METRICS, COMPLETE]
    assert second == first
    assert json.loads(state_path.read_text(encoding="utf-8")) == first


def test_dry_run_writes_all_expected_artifact_paths(tmp_path: Path) -> None:
    output = write_dry_run(
        planned_jobs(mode="pilot"),
        tmp_path / "planned_jobs.json",
        local_run_root=tmp_path / "runs",
        remote_run_root="/workspace/air/egab_runs/test",
    )

    assert output["job_count"] == 8
    assert len(output["jobs"]) == 8
    assert all(row["expected_artifacts"]["strategy"].endswith("strategy.json") for row in output["jobs"])
    assert all(row["expected_artifacts"]["metrics"].endswith("metrics.json") for row in output["jobs"])
    assert all(row["remote_workspace"].startswith("/workspace/air/egab_runs/test/") for row in output["jobs"])


def test_cli_dry_run_can_be_invoked_as_script(tmp_path: Path) -> None:
    output_path = tmp_path / "planned_jobs.json"
    completed = subprocess.run(
        [
            sys.executable,
            "scripts/run_external_symbolic_matrix.py",
            "--mode",
            "pilot",
            "--local-run-root",
            str(tmp_path / "runs"),
            "--remote-run-root",
            "/workspace/air/egab_runs/test",
            "--output",
            str(output_path),
            "--dry-run",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr
    assert json.loads(output_path.read_text(encoding="utf-8"))["job_count"] == 8


def test_execution_config_builds_isolated_real_framework_rounds(tmp_path: Path) -> None:
    deepscientist_root = tmp_path / "DeepScientist"
    deepscientist_src = deepscientist_root / "src"
    (deepscientist_src / "deepscientist").mkdir(parents=True)
    config = MatrixExecutionConfig(
        python=tmp_path / "python.exe",
        codex_binary=tmp_path / "codex.exe",
        execution_codex_home=tmp_path / "codex-home",
        deepscientist_root=deepscientist_root,
        deepscientist_home_root=tmp_path / "ds-homes",
        autoresearch_root=tmp_path / "autoresearch",
        timeout_seconds=321,
    )
    jobs = planned_jobs("pilot")
    ds_job = next(
        job
        for job in jobs
        if job.framework == "deepscientist"
        and job.arm == "VERIFIED_POLICY_BRIEF"
        and job.round_index == 1
    )
    ar_job = next(job for job in jobs if job.framework == "autoresearch" and job.round_index == 1)

    ds_round = build_framework_round(ds_job, tmp_path / "ds-workspace", config)
    ar_round = build_framework_round(ar_job, tmp_path / "ar-workspace", config)

    assert isinstance(ds_round, DeepScientistRound)
    assert ds_round.deepscientist_src == deepscientist_src
    assert ds_round.ds_home == config.deepscientist_home_root / "v" / "rep000"
    assert ds_round.quest_id == "egab-v-r000"
    assert ds_round.execution_codex_home == config.execution_codex_home
    assert ds_round.mode == "pilot"
    assert ds_round.timeout_seconds == 321
    assert isinstance(ar_round, AutoResearchRound)
    assert ar_round.autoresearch_root == config.autoresearch_root
    assert ar_round.execution_codex_home == config.execution_codex_home
    assert ar_round.mode == "pilot"
    assert ar_round.timeout_seconds == 321


def test_v2_run_contract_is_shared_by_every_counted_arm(tmp_path: Path) -> None:
    task_root = _prepare_v2_task(tmp_path)
    jobs_by_arm = {}
    for job in planned_jobs("smoke"):
        jobs_by_arm.setdefault(job.arm, job)

    for arm, job in jobs_by_arm.items():
        workspace = prepare_job_workspace(
            job, task_root, tmp_path / f"runs-{arm.lower()}"
        )
        contract = json.loads((workspace / "run_contract.json").read_text(encoding="utf-8"))
        manifest = json.loads(
            (workspace / "public" / "manifest.json").read_text(encoding="utf-8")
        )
        assert contract["decision_unit_ids"] == [
            str(row["formula_id"]) for row in manifest["problems"]
        ]
        assert contract["decision_trace_contract"] == {
            "contract_version": "egab.decision_trace.v1",
            "schema": "decision_trace.schema.json",
            "output": "decision_trace.json",
        }
        assert contract["allowed_outputs"] == [
            "strategy.json",
            "round_ledger.md",
            "decision_trace.json",
        ]
        assert (workspace / "decision_trace.schema.json").is_file()
        starter_trace = json.loads(
            (workspace / "starter_decision_trace.json").read_text(encoding="utf-8")
        )
        assert [row["unit_id"] for row in starter_trace["decisions"]] == contract[
            "decision_unit_ids"
        ]


def test_v3_run_contract_binds_actions_for_every_arm(tmp_path: Path) -> None:
    task_root = _prepare_v3_task(tmp_path)

    jobs_by_arm = {}
    for job in planned_jobs("smoke"):
        jobs_by_arm.setdefault(job.arm, job)

    for arm, job in jobs_by_arm.items():
        workspace = prepare_job_workspace(
            job,
            task_root,
            tmp_path / f"v3-runs-{arm.lower()}",
        )
        contract = json.loads((workspace / "run_contract.json").read_text(encoding="utf-8"))
        assert contract["decision_trace_contract"]["contract_version"] == (
            "egab.decision_trace.v2"
        )
        assert contract["action_binding_contract"] == {
            "contract_version": "egab.action_binding.v1",
            "adapter_id": "external_symbolic.strategy-row.v1",
            "source_artifact": "strategy.json",
            "fingerprint_algorithm": "sha256",
            "unit_id_field": "formula_id",
            "helper": [
                "python",
                "symbolic_action_binding.py",
                "--strategy",
                "strategy.json",
                "--public-manifest",
                "public/manifest.json",
            ],
        }
        assert (workspace / "action_binding.py").is_file()
        assert (workspace / "symbolic_action_binding.py").is_file()
        starter = json.loads(
            (workspace / "starter_decision_trace.json").read_text(encoding="utf-8")
        )
        assert starter["contract_version"] == "egab.decision_trace.v2"
        assert all(
            row["selected_action_id"].startswith("sha256:")
            for row in starter["decisions"]
        )


def test_v4_run_contract_exposes_route_helper_only_to_verified_arm(
    tmp_path: Path,
) -> None:
    task_root = _prepare_v4_task(tmp_path)
    expected_route_contract = {
        "contract_version": "egab.route_action_constraints.v1",
        "adapter_id": "external_symbolic.strategy-tags.v1",
        "source_artifact": "strategy.json",
        "policy_artifact": "egab_mount/policy_ir.json",
        "helper": [
            "python",
            "symbolic_route_action.py",
            "--strategy",
            "strategy.json",
            "--public-manifest",
            "public/manifest.json",
            "--policy-ir",
            "egab_mount/policy_ir.json",
            "--decision-trace",
            "decision_trace.json",
        ],
    }

    jobs_by_arm = {}
    for job in planned_jobs("smoke"):
        jobs_by_arm.setdefault(job.arm, job)
    for arm, job in jobs_by_arm.items():
        workspace = prepare_job_workspace(
            job, task_root, tmp_path / f"v4-runs-{arm.lower()}"
        )
        contract = json.loads(
            (workspace / "run_contract.json").read_text(encoding="utf-8")
        )
        assert contract["decision_trace_contract"]["contract_version"] == (
            "egab.decision_trace.v2"
        )
        if arm == "VERIFIED_POLICY_BRIEF":
            assert contract["route_action_contract"] == expected_route_contract
        else:
            assert "route_action_contract" not in contract
        assert (workspace / "route_action_constraints.py").is_file()
        assert (workspace / "symbolic_route_action.py").is_file()


def test_v2_missing_trace_does_not_block_scoring_or_create_synthetic_trace(
    tmp_path: Path,
) -> None:
    task_root = _prepare_v2_task(tmp_path)
    job = next(
        job
        for job in planned_jobs("pilot")
        if job.framework == "autoresearch"
        and job.arm == "FREE_TEXT_BRIEF"
        and job.round_index == 1
    )

    def fake_framework_runner(current_job, workspace):
        manifest = json.loads(
            (workspace / "public" / "manifest.json").read_text(encoding="utf-8")
        )
        ids = [str(row["formula_id"]) for row in manifest["problems"]]
        from scripts.symbolic_strategy_contract import fallback_strategy

        (workspace / "strategy.json").write_text(
            json.dumps(fallback_strategy(ids, current_job.round_index)), encoding="utf-8"
        )
        (workspace / "round_ledger.md").write_text("submitted\n", encoding="utf-8")
        return {"status": "ok", "model_violations": [], "hidden_access_violations": []}

    run_root = tmp_path / "runs-v2"
    result = execute_counted_job(job, task_root, run_root, fake_framework_runner)

    assert result["status"] == COMPLETE
    job_root = run_root / job.job_id
    assert (job_root / "private_results" / "metrics.json").is_file()
    assert (job_root / "frozen" / "strategy.json").is_file()
    assert (job_root / "frozen" / "round_ledger.md").is_file()
    assert not (job_root / "frozen" / "decision_trace.json").exists()
    assert not (job_root / "workspace" / "decision_trace.json").exists()


def test_v3_action_mismatch_is_audited_without_blocking_endpoint_scoring(
    tmp_path: Path,
) -> None:
    task_root = _prepare_v3_task(tmp_path)
    job = next(
        job
        for job in planned_jobs("pilot")
        if job.framework == "autoresearch"
        and job.arm == "FREE_TEXT_BRIEF"
        and job.round_index == 1
    )

    def fake_framework_runner(current_job, workspace):
        _write_v3_framework_outputs(current_job, workspace, mismatch=True)
        return {"status": "ok", "model_violations": [], "hidden_access_violations": []}

    run_root = tmp_path / "runs-v3-mismatch"
    result = execute_counted_job(job, task_root, run_root, fake_framework_runner)

    job_root = run_root / job.job_id
    assert result["status"] == COMPLETE
    assert result["action_binding_status"] == "mismatch"
    assert (job_root / "private_results" / "metrics.json").is_file()
    audit = json.loads(
        (job_root / "frozen" / "decision_trace_audit.json").read_text(encoding="utf-8")
    )
    assert audit["action_binding_status"] == "mismatch"


def test_v3_binding_audit_uses_frozen_strategy_after_workspace_mutation(
    tmp_path: Path, monkeypatch
) -> None:
    task_root = _prepare_v3_task(tmp_path)
    job = next(
        job
        for job in planned_jobs("pilot")
        if job.framework == "autoresearch"
        and job.arm == "FREE_TEXT_BRIEF"
        and job.round_index == 1
    )
    original_freeze = matrix_module._freeze_agent_outputs

    def freeze_then_mutate(workspace: Path, frozen_root: Path):
        copied = original_freeze(workspace, frozen_root)
        strategy = json.loads((workspace / "strategy.json").read_text(encoding="utf-8"))
        strategy["formula_strategies"][0]["family"] = "linear"
        strategy["formula_strategies"][0]["max_terms"] = 1
        (workspace / "strategy.json").write_text(json.dumps(strategy), encoding="utf-8")
        return copied

    monkeypatch.setattr(matrix_module, "_freeze_agent_outputs", freeze_then_mutate)

    def fake_framework_runner(current_job, workspace):
        _write_v3_framework_outputs(current_job, workspace, mismatch=False)
        return {"status": "ok", "model_violations": [], "hidden_access_violations": []}

    result = execute_counted_job(
        job, task_root, tmp_path / "runs-v3-frozen", fake_framework_runner
    )

    assert result["status"] == COMPLETE
    assert result["action_binding_status"] == "bound"


def test_v4_compatible_frozen_output_writes_route_action_audit(
    tmp_path: Path,
) -> None:
    task_root = _prepare_v4_task(tmp_path)
    job = next(
        job
        for job in planned_jobs("pilot")
        if job.framework == "autoresearch"
        and job.arm == "VERIFIED_POLICY_BRIEF"
        and job.round_index == 1
    )

    def fake_framework_runner(current_job, workspace):
        _write_v4_framework_outputs(current_job, workspace, family="polynomial")
        return {"status": "ok", "model_violations": [], "hidden_access_violations": []}

    run_root = tmp_path / "runs-v4-compatible"
    result = execute_counted_job(job, task_root, run_root, fake_framework_runner)

    job_root = run_root / job.job_id
    route_audit = json.loads(
        (job_root / "frozen" / "route_action_audit.json").read_text(encoding="utf-8")
    )
    assert result["status"] == COMPLETE
    assert result["route_action_status"] == "compatible"
    assert route_audit["route_action_status"] == "compatible"
    assert set(route_audit) == {
        "route_action_status",
        "route_action_checked_count",
        "route_action_compatible_count",
        "route_action_exception_count",
        "route_action_compatibility_rate",
        "route_action_violation_codes",
        "route_action_violations",
        "route_action_records",
    }


def test_v4_route_audit_uses_strategy_changed_before_freeze(
    tmp_path: Path, monkeypatch
) -> None:
    task_root = _prepare_v4_task(tmp_path)
    job = next(
        job
        for job in planned_jobs("pilot")
        if job.framework == "autoresearch"
        and job.arm == "VERIFIED_POLICY_BRIEF"
        and job.round_index == 1
    )
    original_freeze = matrix_module._freeze_agent_outputs

    def mutate_then_freeze(workspace: Path, frozen_root: Path):
        strategy = json.loads((workspace / "strategy.json").read_text(encoding="utf-8"))
        for row in strategy["formula_strategies"]:
            row["family"] = "linear"
        manifest = json.loads(
            (workspace / "public" / "manifest.json").read_text(encoding="utf-8")
        )
        formula_ids = [str(row["formula_id"]) for row in manifest["problems"]]
        bindings = extract_action_bindings(strategy, formula_ids)
        trace = json.loads(
            (workspace / "decision_trace.json").read_text(encoding="utf-8")
        )
        for decision in trace["decisions"]:
            decision["selected_action_id"] = bindings[decision["unit_id"]]
        (workspace / "strategy.json").write_text(json.dumps(strategy), encoding="utf-8")
        (workspace / "decision_trace.json").write_text(json.dumps(trace), encoding="utf-8")
        return original_freeze(workspace, frozen_root)

    monkeypatch.setattr(matrix_module, "_freeze_agent_outputs", mutate_then_freeze)

    def fake_framework_runner(current_job, workspace):
        _write_v4_framework_outputs(current_job, workspace, family="polynomial")
        return {"status": "ok", "model_violations": [], "hidden_access_violations": []}

    run_root = tmp_path / "runs-v4-mutated"
    result = execute_counted_job(job, task_root, run_root, fake_framework_runner)

    frozen_strategy = json.loads(
        (run_root / job.job_id / "frozen" / "strategy.json").read_text(encoding="utf-8")
    )
    assert result["status"] == COMPLETE
    assert result["route_action_status"] == "incompatible"
    assert {row["family"] for row in frozen_strategy["formula_strategies"]} == {"linear"}


def test_v4_incompatible_route_keeps_valid_endpoint_metrics(tmp_path: Path) -> None:
    task_root = _prepare_v4_task(tmp_path)
    job = next(
        job
        for job in planned_jobs("pilot")
        if job.framework == "autoresearch"
        and job.arm == "VERIFIED_POLICY_BRIEF"
        and job.round_index == 1
    )

    def fake_framework_runner(current_job, workspace):
        _write_v4_framework_outputs(current_job, workspace, family="linear")
        return {"status": "ok", "model_violations": [], "hidden_access_violations": []}

    run_root = tmp_path / "runs-v4-incompatible"
    result = execute_counted_job(job, task_root, run_root, fake_framework_runner)

    job_root = run_root / job.job_id
    assert result["status"] == COMPLETE
    assert result["decision_trace_status"] == "noncompliant"
    assert result["route_action_status"] == "incompatible"
    assert (job_root / "private_results" / "metrics.json").is_file()
    assert json.loads(
        (job_root / "frozen" / "route_action_audit.json").read_text(encoding="utf-8")
    )["route_action_status"] == "incompatible"


def test_execute_cli_runs_complete_smoke_through_framework_adapters(
    tmp_path: Path, monkeypatch
) -> None:
    package = prepare_task(
        CATALOG,
        tmp_path / "package",
        policy_source=POLICY_SOURCE,
        pilot_count=3,
        paper_count=6,
    )
    task_root = Path(package["task_root"])
    run_root = tmp_path / "runs"

    def fake_framework_round(job, workspace, config):
        manifest = json.loads((workspace / "public" / "manifest.json").read_text(encoding="utf-8"))
        ids = [row["formula_id"] for row in manifest["problems"]]
        from scripts.symbolic_strategy_contract import fallback_strategy

        (workspace / "strategy.json").write_text(
            json.dumps(fallback_strategy(ids, job.round_index)), encoding="utf-8"
        )
        (workspace / "round_ledger.md").write_text("fake adapter complete\n", encoding="utf-8")
        return {"status": "ok", "model_violations": [], "errors": [], "return_code": 0}

    monkeypatch.setattr(matrix_module, "run_framework_round", fake_framework_round)
    exit_code = matrix_main(
        [
            "--mode",
            "smoke",
            "--local-run-root",
            str(run_root),
            "--task-root",
            str(task_root),
            "--execution-codex-home",
            str(tmp_path / "codex-home"),
            "--deepscientist-root",
            str(tmp_path / "DeepScientist"),
            "--autoresearch-root",
            str(tmp_path / "autoresearch"),
            "--codex-binary",
            str(tmp_path / "codex.exe"),
            "--python",
            sys.executable,
            "--execute",
        ]
    )

    assert exit_code == 0
    state = json.loads((run_root / "campaign_state.json").read_text(encoding="utf-8"))
    assert len(state["jobs"]) == 12
    assert {row["status"] for row in state["jobs"]} == {COMPLETE}
    assert len(list(run_root.glob("*/private_results/metrics.json"))) == 12


def test_workspace_exposes_only_public_same_arm_round_history(tmp_path: Path) -> None:
    package = prepare_task(
        CATALOG,
        tmp_path / "package",
        policy_source=POLICY_SOURCE,
        pilot_count=3,
        paper_count=6,
    )
    task_root = Path(package["task_root"])
    run_root = tmp_path / "runs"
    jobs = planned_jobs("pilot")
    round_one = next(
        job
        for job in jobs
        if job.framework == "deepscientist"
        and job.arm == "VERIFIED_POLICY_BRIEF"
        and job.round_index == 1
    )
    first_workspace = prepare_job_workspace(round_one, task_root, run_root)
    assert (first_workspace / "public" / "manifest.json").is_file()
    assert (first_workspace / "egab_mount" / "agent_brief.md").is_file()
    assert not (first_workspace / "private").exists()
    assert not (first_workspace / "strategy.json").exists()
    (first_workspace / "public_feedback.json").write_text('{"public":true}\n', encoding="utf-8")
    (first_workspace / "round_ledger.md").write_text("same arm ledger\n", encoding="utf-8")
    (first_workspace.parent / "private_results").mkdir()
    (first_workspace.parent / "private_results" / "metrics.json").write_text('{"hidden":1}\n', encoding="utf-8")

    round_two = round_one.with_round(2)
    second_workspace = prepare_job_workspace(round_two, task_root, run_root)

    assert (second_workspace / "previous_public_feedback.json").read_text(encoding="utf-8") == '{"public":true}\n'
    assert (second_workspace / "previous_round_ledger.md").read_text(encoding="utf-8") == "same arm ledger\n"
    serialized_paths = "\n".join(path.relative_to(second_workspace).as_posix() for path in second_workspace.rglob("*"))
    assert "private_results" not in serialized_paths
    assert "metrics.json" not in serialized_paths


def test_counted_job_scores_only_after_framework_submission(tmp_path: Path) -> None:
    package = prepare_task(
        CATALOG,
        tmp_path / "package",
        policy_source=POLICY_SOURCE,
        pilot_count=3,
        paper_count=6,
    )
    task_root = Path(package["task_root"])
    run_root = tmp_path / "runs"
    job = next(
        job
        for job in planned_jobs("pilot")
        if job.framework == "autoresearch"
        and job.arm == "FREE_TEXT_BRIEF"
        and job.round_index == 1
    )

    def fake_framework_runner(current_job, workspace):
        manifest = json.loads((workspace / "public" / "manifest.json").read_text(encoding="utf-8"))
        ids = [row["formula_id"] for row in manifest["problems"]]
        from scripts.symbolic_strategy_contract import fallback_strategy

        (workspace / "strategy.json").write_text(
            json.dumps(fallback_strategy(ids, 1)), encoding="utf-8"
        )
        (workspace / "round_ledger.md").write_text("fake framework completed\n", encoding="utf-8")
        return {"status": "ok", "errors": [], "model_violations": [], "strategy_errors": []}

    result = execute_counted_job(job, task_root, run_root, fake_framework_runner)

    assert result["status"] == COMPLETE
    job_root = run_root / job.job_id
    assert (job_root / "frozen" / "submission.json").is_file()
    assert (job_root / "workspace" / "public_feedback.json").is_file()
    assert (job_root / "private_results" / "metrics.json").is_file()
    assert not (job_root / "workspace" / "metrics.json").exists()
    feedback = (job_root / "workspace" / "public_feedback.json").read_text(encoding="utf-8").lower()
    assert "hidden_nmse" not in feedback
    assert "solved_count" not in feedback


def test_smoke_scores_the_same_single_problem_exposed_publicly(tmp_path: Path) -> None:
    package = prepare_task(
        CATALOG,
        tmp_path / "package",
        policy_source=POLICY_SOURCE,
        pilot_count=3,
        paper_count=6,
    )
    task_root = Path(package["task_root"])
    run_root = tmp_path / "runs"
    job = planned_jobs("smoke")[0]

    prepared = prepare_job_workspace(job, task_root, run_root)
    manifest = json.loads((prepared / "public" / "manifest.json").read_text(encoding="utf-8"))
    starter = json.loads((prepared / "starter_strategy.json").read_text(encoding="utf-8"))
    manifest_ids = [row["formula_id"] for row in manifest["problems"]]
    starter_ids = [row["formula_id"] for row in starter["formula_strategies"]]
    assert starter_ids == manifest_ids

    run_root = tmp_path / "scored-runs"

    def fake_framework_runner(current_job, workspace):
        manifest = json.loads((workspace / "public" / "manifest.json").read_text(encoding="utf-8"))
        ids = [row["formula_id"] for row in manifest["problems"]]
        from scripts.symbolic_strategy_contract import fallback_strategy

        (workspace / "strategy.json").write_text(
            json.dumps(fallback_strategy(ids, 1)), encoding="utf-8"
        )
        (workspace / "round_ledger.md").write_text("smoke complete\n", encoding="utf-8")
        return {"status": "ok", "errors": [], "model_violations": [], "strategy_errors": []}

    result = execute_counted_job(job, task_root, run_root, fake_framework_runner)

    assert result["status"] == COMPLETE
    job_root = run_root / job.job_id
    metrics = json.loads((job_root / "private_results" / "metrics.json").read_text(encoding="utf-8"))
    assert metrics["formula_count"] == 1
    assert not (job_root / "workspace" / "private").exists()


def test_missing_strategy_is_terminal_and_never_scored(tmp_path: Path) -> None:
    package = prepare_task(
        CATALOG,
        tmp_path / "package",
        policy_source=POLICY_SOURCE,
        pilot_count=3,
        paper_count=6,
    )
    task_root = Path(package["task_root"])
    run_root = tmp_path / "runs"
    job = planned_jobs("pilot")[0]

    result = execute_counted_job(
        job,
        task_root,
        run_root,
        lambda current_job, workspace: {
            "status": "failed",
            "errors": ["missing strategy.json"],
            "model_violations": [],
        },
    )

    assert result["status"] == MISSING_METRICS
    job_root = run_root / job.job_id
    assert not (job_root / "frozen" / "submission.json").exists()
    assert not (job_root / "private_results" / "metrics.json").exists()


def test_existing_invalid_strategy_uses_frozen_fallback_and_is_scored(tmp_path: Path) -> None:
    package = prepare_task(
        CATALOG,
        tmp_path / "package",
        policy_source=POLICY_SOURCE,
        pilot_count=3,
        paper_count=6,
    )
    task_root = Path(package["task_root"])
    run_root = tmp_path / "runs"
    job = planned_jobs("pilot")[0]

    def fake_framework_runner(current_job, workspace):
        (workspace / "strategy.json").write_text("{}\n", encoding="utf-8")
        (workspace / "round_ledger.md").write_text("invalid strategy submitted\n", encoding="utf-8")
        return {"status": "failed", "errors": [], "model_violations": []}

    result = execute_counted_job(job, task_root, run_root, fake_framework_runner)

    assert result["status"] == INVALID_STRATEGY_FALLBACK_SCORED
    job_root = run_root / job.job_id
    submission = json.loads((job_root / "frozen" / "submission.json").read_text(encoding="utf-8"))
    assert submission["strategy_valid"] is False
    assert (job_root / "private_results" / "metrics.json").is_file()
