from __future__ import annotations

import json
from pathlib import Path

import pytest

import scripts.run_priorbench_v1_campaign as runner
from scripts.run_fixed_prior_campaign import (
    FixedPriorCampaignResources,
    FixedPriorCell,
    FixedPriorEvaluationPlan,
    fixed_startup_seed,
)


def _write(path: Path, payload: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload) + "\n", encoding="utf-8")


def test_cli_safe_report_redacts_hidden_cell_metrics() -> None:
    report = {
        "contract_version": "egab.fixed_prior_campaign.v1",
        "status": "complete",
        "cell_id": "cell-a",
        "priorbench_execution_order": 1,
        "completed_rounds": [1],
        "automatic_retry": False,
        "baseline_metric": 0.55,
        "last_metric": 0.81,
        "priorbench_validation": {
            "status": "ok",
            "errors": [],
            "primary_endpoint": "hidden_roc_auc",
        },
    }

    safe = runner._cli_safe_report("run", report)

    encoded = json.dumps(safe, sort_keys=True)
    assert "last_metric" not in encoded
    assert "baseline_metric" not in encoded
    assert "primary_endpoint" not in encoded
    assert safe["status"] == "complete"
    assert safe["priorbench_validation"] == {"status": "ok", "errors": []}


def test_partial_infrastructure_restart_requires_path_length_failures(
    tmp_path: Path,
) -> None:
    campaign_root = tmp_path / "counted_campaign"
    _write(
        tmp_path / runner.EXECUTION_CONTRACT_NAME,
        {
            "contract_version": runner.EXECUTION_CONTRACT,
            "campaign_root": str(campaign_root),
            "campaign_manifest_sha256": "a" * 64,
            "baseline_manifest_sha256": "b" * 64,
        },
    )
    _write(
        campaign_root / "cell-failed" / "cell_status.json",
        {
            "status": "failed",
            "failure_stage": "agent",
            "completed_rounds": [],
            "cell_id": "cell-failed",
            "error": (
                "failed to initialize DeepScientist quest: FileNotFoundError "
                "missing .tmp-123"
            ),
        },
    )
    _write(
        campaign_root / "cell-complete" / "cell_status.json",
        {"status": "complete", "cell_id": "cell-complete"},
    )
    _write(
        campaign_root / "cell-running" / "cell_status.json",
        {"status": "running", "cell_id": "cell-running"},
    )

    recovery = runner._validate_aborted_infrastructure_campaign(tmp_path)

    assert recovery["failure_class"] == "deterministic_deepscientist_windows_path_length"
    assert recovery["cell_state_counts"] == {
        "complete": 1,
        "failed": 1,
        "running": 1,
    }
    assert recovery["completed_cell_count"] == 1
    assert recovery["aggregate_analysis_artifact_seen"] is False


def test_pre_output_recovery_preserves_prior_partial_campaign_chain(
    tmp_path: Path,
) -> None:
    campaign_root = tmp_path / "counted_campaign"
    prior_recovery = {"failure_class": "prior_partial_infrastructure_failure"}
    _write(
        tmp_path / runner.EXECUTION_CONTRACT_NAME,
        {
            "contract_version": runner.EXECUTION_CONTRACT,
            "campaign_root": str(campaign_root),
            "supersedes_aborted_infrastructure_campaign": prior_recovery,
        },
    )
    _write(
        campaign_root / "cell-failed" / "cell_status.json",
        {
            "status": "failed",
            "failure_stage": "agent",
            "completed_rounds": [],
            "cell_id": "cell-failed",
            "error": (
                "failed to initialize DeepScientist quest: FileNotFoundError "
                "missing .tmp-123"
            ),
        },
    )

    recovery = runner._validate_pre_output_execution_failure(tmp_path)

    assert recovery["superseded_prior_recovery"] == prior_recovery


def test_partial_infrastructure_restart_accepts_deepscientist_skill_alias_bug(
    tmp_path: Path,
) -> None:
    campaign_root = tmp_path / "counted_campaign"
    _write(
        tmp_path / runner.EXECUTION_CONTRACT_NAME,
        {
            "contract_version": runner.EXECUTION_CONTRACT,
            "campaign_root": str(campaign_root),
            "campaign_manifest_sha256": "a" * 64,
            "baseline_manifest_sha256": "b" * 64,
        },
    )
    _write(
        campaign_root / "cell-failed" / "cell_status.json",
        {
            "status": "failed",
            "framework": "deepscientist",
            "failure_stage": "agent",
            "completed_rounds": [],
            "cell_id": "cell-failed",
            "stage_report": {
                "errors": ["undeclared_shell_command"],
                "stages": [
                    {
                        "stdout": (
                            r"Get-Content D:\workspace\.ds\codex-home\skills"
                            r"\egab-open-proposal\SKILL.md"
                        )
                    }
                ],
            },
        },
    )
    _write(
        campaign_root / "cell-complete" / "cell_status.json",
        {"status": "complete", "cell_id": "cell-complete"},
    )
    skill = (
        campaign_root
        / "cell-failed"
        / "workspace"
        / ".ds"
        / "codex-home"
        / "skills"
        / "egab-open-proposal"
        / "SKILL.md"
    )
    skill.parent.mkdir(parents=True)
    skill.write_text("# smoke\n", encoding="utf-8")

    recovery = runner._validate_aborted_infrastructure_campaign(tmp_path)

    assert recovery["failure_class"] == (
        "deepscientist_workspace_skill_alias_audit_mismatch"
    )
    assert recovery["skill_alias_failure_count"] == 1
    assert recovery["path_length_failure_count"] == 0


def test_partial_infrastructure_restart_accepts_autoresearch_windows_sandbox_bug(
    tmp_path: Path,
) -> None:
    campaign_root = tmp_path / "counted_campaign"
    _write(
        tmp_path / runner.EXECUTION_CONTRACT_NAME,
        {
            "contract_version": runner.EXECUTION_CONTRACT,
            "campaign_root": str(campaign_root),
            "campaign_manifest_sha256": "a" * 64,
            "baseline_manifest_sha256": "b" * 64,
        },
    )
    _write(
        campaign_root / "cell-failed" / "cell_status.json",
        {
            "status": "failed",
            "framework": "autoresearch",
            "failure_stage": "agent",
            "completed_rounds": [],
            "cell_id": "cell-failed",
            "stage_report": {
                "errors": ["invalid_blinded_trace: proposal JSON is empty"],
                "model_invocations": 1,
                "stages": [
                    {
                        "stage": "open-proposal",
                        "return_code": 0,
                        "stderr": (
                            "apply_patch failed: split writable root sets; "
                            "refusing to run unsandboxed"
                        ),
                    }
                ],
            },
        },
    )
    _write(
        campaign_root / "cell-complete" / "cell_status.json",
        {"status": "complete", "cell_id": "cell-complete"},
    )
    workspace = campaign_root / "cell-failed" / "workspace"
    workspace.mkdir(parents=True)
    (workspace / "scientific_hypothesis.json").write_text("", encoding="utf-8")
    (workspace / "evidence_use_trace.json").write_text("", encoding="utf-8")

    recovery = runner._validate_aborted_infrastructure_campaign(tmp_path)

    assert recovery["failure_class"] == (
        "autoresearch_windows_split_writable_sandbox"
    )
    assert recovery["completed_cell_count"] == 1
    assert recovery["split_writable_sandbox_failure_count"] == 1
    assert recovery["failed_stage"] == "open-proposal"


def test_cell_from_row_uses_replicate_and_hidden_baseline(tmp_path: Path) -> None:
    package = tmp_path / "packages"
    seed = package / "task-a" / "agent_seed"
    _write(
        seed / "task_contract.json",
        {
            "allowed_edit_surface": ["method.py"],
            "metric_key": "roc_auc",
        },
    )
    row = {
        "cell_id": "cell-a",
        "task_id": "task-a",
        "framework": "deepscientist",
        "arm": "LITERATURE_PRIOR",
        "replicate_id": 7,
        "rounds": 1,
        "agent_seed_path": "task-a/agent_seed",
        "model": "gpt-5.6-terra",
        "reasoning_effort": "medium",
    }
    baseline = {
        "evaluator_sha256": "a" * 64,
        "public": {"roc_auc": 0.91},
        "hidden": {"roc_auc": 0.61},
    }

    cell = runner._cell_from_row(row, baseline, package)

    assert cell.seed == 7
    assert cell.baseline_metric == 0.61
    assert cell.allowed_edit_surface == ("method.py",)
    assert cell.phase == "confirmatory"


def test_hidden_evaluator_uses_raw_candidate_and_itt_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    package = tmp_path / "packages"
    workspace = tmp_path / "workspace"
    (workspace / "public").mkdir(parents=True)
    (workspace / "public" / "train.csv").write_text("x,target\n0,0\n", encoding="utf-8")
    (workspace / "method.py").write_text("# final\n", encoding="utf-8")
    candidate = workspace / "candidate_edit_surface"
    candidate.mkdir()
    (candidate / "method.py").write_text("# raw\n", encoding="utf-8")
    calls: list[tuple[str, Path]] = []

    def fake_owner(**kwargs):
        output = Path(kwargs["output"])
        calls.append((str(kwargs["phase"]), output))
        if output.name == "raw_candidate":
            metrics = {
                "status": "invalid_submission",
                "submission_valid": False,
                "task_id": "task-a",
                "split": "hidden",
                "evaluator_sha256": "b" * 64,
                "roc_auc": 0.0,
            }
        else:
            metrics = {
                "status": "ok",
                "submission_valid": True,
                "task_id": "task-a",
                "split": "hidden",
                "evaluator_sha256": "b" * 64,
                "roc_auc": 0.77,
            }
        return {
            "status": "ok",
            "return_code": 0,
            "timed_out": False,
            "metrics": metrics,
        }

    monkeypatch.setattr(runner, "_run_owner_launcher", fake_owner)
    evaluate = runner._hidden_evaluator(
        contract={"owner_python": str(tmp_path / "python.exe")},
        package_root=package,
        baseline_metric=0.55,
    )
    plan = FixedPriorEvaluationPlan(
        task_id="task-a",
        cell_id="cell-a",
        phase="confirmatory",
        round_index=1,
        workspace=workspace,
        output_directory=tmp_path / "evaluation",
        allowed_edit_surface=("method.py",),
        metric_key="roc_auc",
        evaluator_sha256="b" * 64,
        remote_experiment_root="local",
        timeout_seconds=120,
    )

    report = evaluate(plan)

    assert report["status"] == "ok"
    assert report["metric_value"] == 0.55
    assert report["metrics"]["raw_candidate_hidden_roc_auc"] is None
    assert report["metrics"]["raw_candidate_itt_fallback"] is True
    assert report["metrics"][runner.SECONDARY_FINAL_ENDPOINT] == 0.77
    assert calls == [
        ("confirmatory", tmp_path / "evaluation" / "raw_candidate"),
        ("confirmatory", tmp_path / "evaluation" / "public_selected_final"),
    ]
    assert (
        tmp_path / "evaluation" / "raw_candidate_workspace" / "method.py"
    ).read_text(encoding="utf-8") == "# raw\n"


def test_public_validator_returns_owner_metrics(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    observed: dict[str, object] = {}

    def fake_owner(**kwargs):
        observed.update(kwargs)
        return {
            "status": "ok",
            "return_code": 0,
            "timed_out": False,
            "stderr": "",
            "metrics": {
                "status": "ok",
                "submission_valid": True,
                "task_id": "task-a",
                "split": "public",
                "evaluator_sha256": "c" * 64,
                "roc_auc": 0.7,
            },
        }

    monkeypatch.setattr(runner, "_run_owner_launcher", fake_owner)
    cell = FixedPriorCell(
        cell_id="cell-a",
        task_id="task-a",
        framework="autoresearch",
        arm="NATIVE",
        seed=1,
        rounds=1,
        phase="confirmatory",
        allowed_edit_surface=("method.py",),
        metric_key="roc_auc",
        baseline_metric=0.5,
        evaluator_sha256="c" * 64,
    )
    validate = runner._public_validator(
        contract={
            "owner_python": str(tmp_path / "python.exe"),
            "owner_timeout_seconds": 180,
        },
        package_root=tmp_path / "packages",
        cell=cell,
        cell_root=tmp_path / "cell",
        round_index=1,
    )

    result = validate(
        ["ignored"],
        cwd=tmp_path / "workspace",
        env={"SECRET": "not-forwarded"},
        timeout=120,
        stage="public-validation",
    )

    assert result.return_code == 0
    assert json.loads(result.stdout)["roc_auc"] == 0.7
    assert observed["phase"] == "smoke"
    assert observed["workspace"] == tmp_path / "workspace"
    assert observed["timeout_seconds"] == 120


def test_completed_cell_validation_checks_frozen_crn_state(tmp_path: Path) -> None:
    cell = FixedPriorCell(
        cell_id="cell-a",
        task_id="task-a",
        framework="deepscientist",
        arm="LITERATURE_PRIOR",
        seed=4,
        rounds=1,
        phase="confirmatory",
        allowed_edit_surface=("method.py",),
        metric_key="roc_auc",
        baseline_metric=0.5,
        evaluator_sha256="d" * 64,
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
    root = runner._cell_root(cell, resources.campaign_root)
    expected_seed = fixed_startup_seed(cell.task_id, cell.framework, cell.seed)
    _write(
        root / "rounds" / "round_001" / "round_manifest.json",
        {
            "startup_seed": expected_seed,
            "startup_sampled_true_ids": ["P001"],
            "startup_sampled_false_ids": [],
        },
    )
    _write(
        root / "rounds" / "round_001" / "evaluation.json",
        {
            "contract_version": runner.EVALUATION_CONTRACT,
            "primary_endpoint": runner.PRIMARY_ENDPOINT,
            "evaluator_sha256": "d" * 64,
            "metric_value": 0.8,
        },
    )
    row = {
        "execution_order": 1,
        "startup_seed": expected_seed,
        "expected_sampled_state": "true",
        "factor_id": "P001",
    }

    report = runner._validate_completed_cell(
        row=row, cell=cell, resources=resources
    )

    assert report["status"] == "ok"
    assert report["errors"] == []
    assert (root / "priorbench_cell_validation.json").is_file()


def test_completed_control_cell_requires_null_startup_seed(tmp_path: Path) -> None:
    cell = FixedPriorCell(
        cell_id="cell-control",
        task_id="task-a",
        framework="deepscientist",
        arm="EVIDENCE_ONLY",
        seed=2,
        rounds=1,
        phase="confirmatory",
        allowed_edit_surface=("method.py",),
        metric_key="roc_auc",
        baseline_metric=0.5,
        evaluator_sha256="e" * 64,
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
    root = runner._cell_root(cell, resources.campaign_root)
    _write(
        root / "rounds" / "round_001" / "round_manifest.json",
        {
            "startup_seed": None,
            "startup_sampled_true_ids": [],
            "startup_sampled_false_ids": [],
        },
    )
    _write(
        root / "rounds" / "round_001" / "evaluation.json",
        {
            "contract_version": runner.EVALUATION_CONTRACT,
            "primary_endpoint": runner.PRIMARY_ENDPOINT,
            "evaluator_sha256": "e" * 64,
            "metric_value": 0.7,
        },
    )

    report = runner._validate_completed_cell(
        row={
            "execution_order": 2,
            "startup_seed": None,
            "expected_sampled_state": None,
            "factor_id": None,
        },
        cell=cell,
        resources=resources,
    )

    assert report["status"] == "ok"
    assert report["expected_startup_seed"] is None
