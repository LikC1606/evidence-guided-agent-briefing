import json
import subprocess
import sys
from pathlib import Path

from scripts.run_external_symbolic_matrix import (
    COMPLETE,
    INVALID_STRATEGY_FALLBACK_SCORED,
    MISSING_METRICS,
    TIMEOUT_BEFORE_SUBMISSION,
    execute_counted_job,
    planned_jobs,
    prepare_job_workspace,
    run_sequential,
    should_launch_next,
    write_dry_run,
)
from scripts.prepare_external_symbolic_task import prepare_task


ROOT = Path(__file__).resolve().parents[1]
CATALOG = Path(__file__).parent / "fixtures" / "external_symbolic_source_catalog.json"
POLICY_SOURCE = ROOT / "examples" / "minimal" / "task"


def test_pilot_has_exactly_eight_jobs() -> None:
    jobs = planned_jobs(mode="pilot")
    assert len(jobs) == 8
    assert {job.framework for job in jobs} == {"deepscientist", "autoresearch"}
    assert {job.arm for job in jobs} == {"NO_BRIEF", "VERIFIED_POLICY_BRIEF"}
    assert {job.round_index for job in jobs} == {1, 2}
    assert len({job.job_id for job in jobs}) == 8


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
        if job.framework == "autoresearch" and job.arm == "NO_BRIEF" and job.round_index == 1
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
