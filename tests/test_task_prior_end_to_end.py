import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from scripts.freeze_task_prior import verify_task_prior
from scripts.task_prior_adapters import mount_prior_arm


ROOT = Path(__file__).resolve().parents[1]
FIXTURE_ROOT = ROOT / "tests" / "fixtures" / "task_prior"


def prepare_fixture_inputs(run_root: Path) -> tuple[Path, Path]:
    inputs = run_root / "inputs"
    repo = inputs / "upstream_repo"
    repo.mkdir(parents=True)
    shutil.copy2(FIXTURE_ROOT / "upstream_repo" / "README.md", repo / "README.md")
    env = {
        **os.environ,
        "GIT_AUTHOR_DATE": "2024-01-01T00:00:00Z",
        "GIT_COMMITTER_DATE": "2024-01-01T00:00:00Z",
    }
    subprocess.run(["git", "init"], cwd=repo, env=env, check=True, stdout=subprocess.PIPE)
    subprocess.run(["git", "config", "user.email", "fixture@example.com"], cwd=repo, check=True)
    subprocess.run(["git", "config", "user.name", "Fixture"], cwd=repo, check=True)
    subprocess.run(["git", "add", "README.md"], cwd=repo, check=True)
    subprocess.run(
        ["git", "commit", "-m", "fixture"],
        cwd=repo,
        env=env,
        check=True,
        stdout=subprocess.PIPE,
    )

    page = inputs / "paper.html"
    shutil.copy2(FIXTURE_ROOT / "sources" / "paper.html", page)
    task_contract = inputs / "task_contract.json"
    shutil.copy2(FIXTURE_ROOT / "task_contract.json", task_contract)
    candidates = json.loads((FIXTURE_ROOT / "candidates.json").read_text(encoding="utf-8"))
    for row in candidates:
        if row["candidate_id"] == "C1":
            row["url"] = page.resolve().as_uri()
        elif row["candidate_id"] == "C2":
            row["url"] = repo.resolve().as_uri()
    candidates_path = inputs / "candidates.json"
    candidates_path.write_text(json.dumps(candidates, indent=2) + "\n", encoding="utf-8")
    return task_contract, candidates_path


def run_fixture_pipeline(run_root: Path) -> dict[str, object]:
    task_contract, candidates = prepare_fixture_inputs(run_root)
    output = run_root / "task_prior"
    completed = subprocess.run(
        [
            sys.executable,
            "scripts/run_task_prior_pipeline.py",
            "--task-contract",
            str(task_contract),
            "--candidates",
            str(candidates),
            "--compiler-replay-dir",
            str(FIXTURE_ROOT / "compiler_outputs"),
            "--output",
            str(output),
            "--overwrite",
        ],
        cwd=ROOT,
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    status = json.loads(completed.stdout)
    assert status["status"] == "ok"
    assert status["automatic_retries"] == 0
    assert status["model_invocations"] == 0
    assert status["completed_stages"][-1] == "arms_generated"
    assert verify_task_prior(output)["status"] == "ok"
    return {**status, "output_root": str(output)}


def mount_fixture_arm(
    run: dict[str, object], workspace: Path, framework: str
) -> dict[str, object]:
    arm = Path(str(run["output_root"])) / "arm_artifacts" / "SOFT_PRIOR"
    return mount_prior_arm(arm, workspace, framework=framework)


def test_new_task_to_two_framework_mounts_is_reproducible(tmp_path: Path) -> None:
    first = run_fixture_pipeline(tmp_path / "run1")
    second = run_fixture_pipeline(tmp_path / "run2")
    assert first["evidence_snapshot_sha256"] == second["evidence_snapshot_sha256"]
    assert first["prior_sha256"] == second["prior_sha256"]
    ds = mount_fixture_arm(first, tmp_path / "ds", "deepscientist")
    ar = mount_fixture_arm(first, tmp_path / "ar", "autoresearch")
    assert ds["artifact_bundle_sha256"] == ar["artifact_bundle_sha256"]
    assert "This prior is advisory" in (Path(ds["mount_root"]) / "prior.md").read_text(
        encoding="utf-8"
    )
    assert not (Path(ds["mount_root"]) / "search").exists()
