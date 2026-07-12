from __future__ import annotations

import copy
import subprocess
from pathlib import Path

import pytest

from scripts.task_prior_experiment import (
    build_run_matrix,
    materialize_snapshot,
    verify_agent_snapshot,
    validate_snapshot_manifest,
)


HEX = "a" * 64


def experiment_contract() -> dict[str, object]:
    return {
        "contract_version": "egab.soft_prior_paper_experiment.v1",
        "experiment_name": "task-local-soft-prior-mainline-20260712",
        "arms": ["NO_PRIOR", "EVIDENCE_ONLY", "SOFT_PRIOR"],
        "frameworks": ["deepscientist", "autoresearch"],
        "models": {
            "downstream_execution": {"model": "gpt-5.4", "reasoning": "medium"},
            "fallback_allowed": False,
        },
        "tasks": [
            {
                "task_id": "opt-for-pinns-optimizer-selection",
                "allowed_edit_surface": ["method.py"],
                "rounds": 12,
                "seeds": [11, 23, 37, 53, 71],
            },
            {
                "task_id": "miro-multishape-clustering",
                "allowed_edit_surface": ["repo/egab_miro_method.py"],
                "rounds": 8,
                "seeds": [11, 23, 37, 53, 71],
            },
            {
                "task_id": "walt-tool-routing",
                "allowed_edit_surface": ["repo/egab_walt_method.py"],
                "rounds": 8,
                "seeds": [11, 23, 37, 53, 71],
            },
        ],
        "smoke": {"seed": 101, "rounds": 2, "cell_count": 18},
        "confirmatory": {"cell_count": 90},
        "integrity": {"automatic_retry": False},
    }


def snapshot(task_id: str) -> dict[str, object]:
    return {
        "contract_version": "egab.task_snapshot_manifest.v1",
        "task_id": task_id,
        "repo_commit": "b" * 40,
        "agent_workspace_root": f"/runs/snapshots/{task_id}/agent_seed",
        "owner_evaluator_root": f"/runs/snapshots/{task_id}/owner_eval",
        "starting_code_sha256": HEX,
        "starting_data_sha256": "b" * 64,
        "evaluator_sha256": "c" * 64,
        "hidden_data_sha256": "1" * 64,
        "launcher_sha256": "d" * 64,
        "agent_visible_files": ["program.md", "repo/README.md"],
        "owner_only_files": ["scorer.py", "private/hidden_cases.json"],
    }


def packages(contract: dict[str, object]) -> dict[str, dict[str, object]]:
    result = {}
    for index, task in enumerate(contract["tasks"]):
        task_id = task["task_id"]
        evidence_hash = f"{index + 1:x}" * 64
        result[task_id] = {
            "NO_PRIOR": {
                "artifact_bundle_sha256": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
                "evidence_snapshot_sha256": None,
            },
            "EVIDENCE_ONLY": {
                "artifact_bundle_sha256": "e" * 64,
                "evidence_snapshot_sha256": evidence_hash,
            },
            "SOFT_PRIOR": {
                "artifact_bundle_sha256": "f" * 64,
                "evidence_snapshot_sha256": evidence_hash,
            },
        }
    return result


def snapshots(contract: dict[str, object]) -> dict[str, dict[str, object]]:
    return {task["task_id"]: snapshot(task["task_id"]) for task in contract["tasks"]}


def bayesian_contract() -> dict[str, object]:
    contract = copy.deepcopy(experiment_contract())
    contract["experiment_name"] = "frozen-bayesian-prior-pilot"
    contract["arms"] = [
        "NO_PRIOR",
        "EVIDENCE_ONLY",
        "UNIFORM_PRIOR",
        "EGAB_PRIOR",
    ]
    contract["smoke"] = {"seed": 101, "rounds": 2, "cell_count": 24}
    contract["confirmatory"] = {"cell_count": 120}
    return contract


def bayesian_packages(contract: dict[str, object]) -> dict[str, dict[str, object]]:
    result = packages(contract)
    for task_packages in result.values():
        soft = task_packages.pop("SOFT_PRIOR")
        task_packages["UNIFORM_PRIOR"] = {
            "artifact_bundle_sha256": "9" * 64,
            "evidence_snapshot_sha256": soft["evidence_snapshot_sha256"],
        }
        task_packages["EGAB_PRIOR"] = soft
    return result


def test_bayesian_matrix_uses_four_matched_arms() -> None:
    contract = bayesian_contract()

    matrix = build_run_matrix(
        contract, snapshots(contract), bayesian_packages(contract), phase="smoke"
    )

    assert matrix["cell_count"] == 24
    assert matrix["agent_round_count"] == 48
    blocks: dict[tuple[str, str, int], list[dict[str, object]]] = {}
    for job in matrix["jobs"]:
        key = (job["task_id"], job["framework"], job["seed"])
        blocks.setdefault(key, []).append(job)
    assert len(blocks) == 6
    for jobs in blocks.values():
        assert [job["order_index"] for job in jobs] == [0, 1, 2, 3]
        assert {job["arm"] for job in jobs} == set(contract["arms"])


def test_smoke_matrix_is_preregistered_as_18_two_round_cells() -> None:
    contract = experiment_contract()
    first = build_run_matrix(contract, snapshots(contract), packages(contract), phase="smoke")
    second = build_run_matrix(contract, snapshots(contract), packages(contract), phase="smoke")

    assert first == second
    assert first["contract_version"] == "egab.task_prior_run_matrix.v1"
    assert first["cell_count"] == 18
    assert first["agent_round_count"] == 36
    assert len({job["job_id"] for job in first["jobs"]}) == 18
    assert {job["seed"] for job in first["jobs"]} == {101}
    assert {job["rounds"] for job in first["jobs"]} == {2}
    assert {job["model"] for job in first["jobs"]} == {"gpt-5.4"}
    assert {job["reasoning_effort"] for job in first["jobs"]} == {"medium"}
    assert {job["automatic_retry"] for job in first["jobs"]} == {False}
    assert {job["hidden_data_sha256"] for job in first["jobs"]} == {"1" * 64}
    assert all(job["allowed_edit_surface"] for job in first["jobs"])

    blocks: dict[tuple[str, str, int], list[dict[str, object]]] = {}
    for job in first["jobs"]:
        key = (job["task_id"], job["framework"], job["seed"])
        blocks.setdefault(key, []).append(job)
    assert len(blocks) == 6
    for jobs in blocks.values():
        assert [job["order_index"] for job in jobs] == [0, 1, 2]
        assert {job["arm"] for job in jobs} == {"NO_PRIOR", "EVIDENCE_ONLY", "SOFT_PRIOR"}


def test_confirmatory_matrix_has_90_cells_and_task_specific_rounds() -> None:
    contract = experiment_contract()
    matrix = build_run_matrix(
        contract, snapshots(contract), packages(contract), phase="confirmatory"
    )

    assert matrix["cell_count"] == 90
    assert matrix["agent_round_count"] == 840
    rounds = {job["task_id"]: job["rounds"] for job in matrix["jobs"]}
    assert rounds == {
        "opt-for-pinns-optimizer-selection": 12,
        "miro-multishape-clustering": 8,
        "walt-tool-routing": 8,
    }


def test_snapshot_rejects_owner_evaluator_inside_agent_workspace() -> None:
    manifest = snapshot("miro-multishape-clustering")
    manifest["owner_evaluator_root"] = manifest["agent_workspace_root"] + "/private"

    with pytest.raises(ValueError, match="owner evaluator root must be outside"):
        validate_snapshot_manifest(manifest)


def test_matrix_rejects_mismatched_evidence_hashes() -> None:
    contract = experiment_contract()
    package_manifests = packages(contract)
    package_manifests = copy.deepcopy(package_manifests)
    package_manifests["walt-tool-routing"]["SOFT_PRIOR"][
        "evidence_snapshot_sha256"
    ] = "9" * 64

    with pytest.raises(ValueError, match="evidence snapshot mismatch"):
        build_run_matrix(contract, snapshots(contract), package_manifests, phase="smoke")


def _git(repo: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
        env={
            "PATH": __import__("os").environ["PATH"],
            "GIT_AUTHOR_NAME": "EGAB Test",
            "GIT_AUTHOR_EMAIL": "egab-test@localhost",
            "GIT_COMMITTER_NAME": "EGAB Test",
            "GIT_COMMITTER_EMAIL": "egab-test@localhost",
        },
    )
    return completed.stdout.strip()


def test_materialize_snapshot_uses_pinned_git_tree_and_fixture_allowlist(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "source-repo"
    repo.mkdir()
    _git(repo, "init")
    (repo / "tracked.py").write_text("PINNED = True\n", encoding="utf-8")
    (repo / "data").mkdir()
    (repo / "data" / "validation.csv").write_text("x,y\n1,2\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "fixture")
    commit = _git(repo, "rev-parse", "HEAD")
    (repo / "tracked.py").write_text("PINNED = False\n", encoding="utf-8")

    fixtures = tmp_path / "fixtures"
    fixtures.mkdir()
    starter = fixtures / "method.py"
    starter.write_text("def method(): return 1\n", encoding="utf-8")
    injected = fixtures / "injected.py"
    injected.write_text("INJECTED = True\n", encoding="utf-8")
    program = fixtures / "program.md"
    program.write_text("# Task\n", encoding="utf-8")
    scorer = fixtures / "scorer.py"
    scorer.write_text("print('score')\n", encoding="utf-8")
    hidden = fixtures / "hidden.json"
    hidden.write_text("[]\n", encoding="utf-8")
    launcher = fixtures / "launcher.py"
    launcher.write_text("print('launch')\n", encoding="utf-8")
    (fixtures / "not_allowed.txt").write_text("do not copy\n", encoding="utf-8")

    spec = {
        "contract_version": "egab.task_snapshot_spec.v1",
        "task_id": "fixture-task",
        "repo_source": str(repo),
        "repo_commit": commit,
        "repo_data_paths": ["data/validation.csv"],
        "copy_repo_to_owner": True,
        "agent_files": [
            {"source": str(starter), "destination": "method.py", "group": "code"},
            {"source": str(injected), "destination": "repo/injected.py", "group": "code"},
            {"source": str(program), "destination": "program.md", "group": "instruction"},
        ],
        "owner_files": [
            {"source": str(scorer), "destination": "scorer.py", "group": "evaluator"},
            {
                "source": str(hidden),
                "destination": "private/hidden.json",
                "group": "hidden_data",
            },
            {"source": str(launcher), "destination": "launcher.py", "group": "launcher"},
        ],
    }
    output = tmp_path / "snapshot"
    manifest = materialize_snapshot(spec, output)

    assert (output / "agent_seed" / "repo" / "tracked.py").read_text() == "PINNED = True\n"
    assert not (output / "agent_seed" / "not_allowed.txt").exists()
    assert (output / "owner_eval" / "repo" / "tracked.py").read_text() == "PINNED = True\n"
    assert manifest["repo_commit"] == commit
    assert manifest["agent_visible_files"] == sorted(manifest["agent_visible_files"])
    assert manifest["owner_only_files"] == sorted(manifest["owner_only_files"])
    for key in (
        "starting_code_sha256",
        "starting_data_sha256",
        "evaluator_sha256",
        "hidden_data_sha256",
        "launcher_sha256",
    ):
        assert len(manifest[key]) == 64
    validate_snapshot_manifest(manifest)
    verification = verify_agent_snapshot(spec, output / "agent_seed", manifest)
    assert verification["status"] == "ok"

    (output / "agent_seed" / "repo" / "tracked.py").write_text("tampered\n", encoding="utf-8")
    with pytest.raises(ValueError, match="starting code hash mismatch"):
        verify_agent_snapshot(spec, output / "agent_seed", manifest)
