import json
import stat
from pathlib import Path

from scripts.freeze_task_prior import freeze_task_prior
from scripts.generate_prior_arm_artifacts import (
    artifact_bundle_sha256,
    generate_bayesian_prior_arms,
    generate_prior_arms,
    generate_theory_aligned_prior_arms,
)
from test_task_prior_freeze import make_bayesian_task_prior, make_task_prior


def test_evidence_and_soft_prior_arms_share_evidence_snapshot_not_bundle_hash(
    tmp_path: Path,
) -> None:
    task_prior = make_task_prior(tmp_path / "task_prior")
    freeze_task_prior(task_prior)

    arms = generate_prior_arms(task_prior, tmp_path / "arms")

    evidence = arms["EVIDENCE_ONLY"]
    soft = arms["SOFT_PRIOR"]
    assert evidence["evidence_snapshot_sha256"] == soft["evidence_snapshot_sha256"]
    assert evidence["artifact_bundle_sha256"] != soft["artifact_bundle_sha256"]
    assert not (tmp_path / "arms" / "EVIDENCE_ONLY" / "prior.md").exists()
    assert (tmp_path / "arms" / "SOFT_PRIOR" / "prior.md").is_file()
    assert not (tmp_path / "arms" / "EVIDENCE_ONLY" / "task_contract.json").exists()
    assert not (tmp_path / "arms" / "SOFT_PRIOR" / "task_contract.json").exists()
    assert evidence["mount_files"] == sorted(evidence["mount_files"])
    assert all(not path.startswith("search/") for path in evidence["mount_files"])


def test_arm_bundle_helper_detects_content_and_path_changes(tmp_path: Path) -> None:
    root = tmp_path / "arm"
    root.mkdir()
    (root / "one.txt").write_text("same", encoding="utf-8")
    (root / "two.txt").write_text("same", encoding="utf-8")
    first = artifact_bundle_sha256(root, ["one.txt"])
    second = artifact_bundle_sha256(root, ["two.txt"])
    assert first != second
    (root / "one.txt").write_text("changed", encoding="utf-8")
    assert artifact_bundle_sha256(root, ["one.txt"]) != first


def test_no_prior_declares_no_mounted_files(tmp_path: Path) -> None:
    task_prior = make_task_prior(tmp_path / "task_prior")
    freeze_task_prior(task_prior)
    arms = generate_prior_arms(task_prior, tmp_path / "arms")
    assert arms["NO_PRIOR"]["mount_files"] == []
    assert (tmp_path / "arms" / "NO_PRIOR" / "empty_artifact_declaration.json").is_file()


def test_evidence_arms_exclude_mutable_git_metadata(tmp_path: Path) -> None:
    task_prior = make_task_prior(tmp_path / "task_prior")
    git_config = task_prior / "sources" / "S001" / "repo" / ".git" / "config"
    git_config.parent.mkdir(parents=True)
    git_config.write_text("[branch \"main\"]\n\tvscode-merge-base = origin/main\n", encoding="utf-8")
    (git_config.parent.parent / "README.md").write_text("stable source\n", encoding="utf-8")
    freeze_task_prior(task_prior)

    arms = generate_prior_arms(task_prior, tmp_path / "arms")

    for arm in ("EVIDENCE_ONLY", "SOFT_PRIOR"):
        assert all("/.git/" not in f"/{path}" for path in arms[arm]["mount_files"])
        assert not (tmp_path / "arms" / arm / "sources" / "S001" / "repo" / ".git").exists()
        assert (tmp_path / "arms" / arm / "sources" / "S001" / "repo" / "README.md").is_file()


def test_overwrite_removes_read_only_previous_arm_files(tmp_path: Path) -> None:
    task_prior = make_task_prior(tmp_path / "task_prior")
    freeze_task_prior(task_prior)
    output = tmp_path / "arms"
    generate_prior_arms(task_prior, output)
    stale = output / "EVIDENCE_ONLY" / "stale.idx"
    stale.write_text("stale\n", encoding="utf-8")
    stale.chmod(stat.S_IREAD)

    arms = generate_prior_arms(task_prior, output, overwrite=True)

    assert not stale.exists()
    assert set(arms) == {"NO_PRIOR", "EVIDENCE_ONLY", "SOFT_PRIOR"}


def test_bayesian_arms_isolate_uniform_and_evidence_conditioned_priors(
    tmp_path: Path,
) -> None:
    task_prior = make_bayesian_task_prior(tmp_path / "task_prior")
    package = freeze_task_prior(task_prior)
    output = tmp_path / "arms"

    arms = generate_bayesian_prior_arms(task_prior, output)

    assert set(arms) == {
        "NO_PRIOR",
        "EVIDENCE_ONLY",
        "UNIFORM_PRIOR",
        "EGAB_PRIOR",
    }
    assert not (output / "EVIDENCE_ONLY" / "prior.json").exists()
    uniform = json.loads((output / "UNIFORM_PRIOR" / "prior.json").read_text())
    egab = json.loads((output / "EGAB_PRIOR" / "prior.json").read_text())
    assert uniform["prior_kind"] == "uniform"
    assert egab["prior_kind"] == "evidence_conditioned"
    assert uniform["prior_strength"] == 0.0
    assert [row["prior_probability"] for row in uniform["routes"]] == [0.5, 0.5]
    assert [row["prior_probability"] for row in uniform["routes"]] != [
        row["prior_probability"] for row in egab["routes"]
    ]
    for uniform_route, egab_route in zip(uniform["routes"], egab["routes"], strict=True):
        ignored = {"prior_probability", "prior_log_score"}
        assert {key: value for key, value in uniform_route.items() if key not in ignored} == {
            key: value for key, value in egab_route.items() if key not in ignored
        }
    nonempty_hashes = {
        arms[arm]["evidence_snapshot_sha256"]
        for arm in ("EVIDENCE_ONLY", "UNIFORM_PRIOR", "EGAB_PRIOR")
    }
    assert nonempty_hashes == {package["evidence_snapshot_sha256"]}
    assert arms["UNIFORM_PRIOR"]["prior_kind"] == "uniform"
    assert arms["EGAB_PRIOR"]["prior_kind"] == "evidence_conditioned"


def test_bayesian_arm_overwrite_removes_stale_files(tmp_path: Path) -> None:
    task_prior = make_bayesian_task_prior(tmp_path / "task_prior")
    freeze_task_prior(task_prior)
    output = tmp_path / "arms"
    generate_bayesian_prior_arms(task_prior, output)
    stale = output / "UNIFORM_PRIOR" / "stale.txt"
    stale.write_text("stale", encoding="utf-8")

    generate_bayesian_prior_arms(task_prior, output, overwrite=True)

    assert not stale.exists()


def test_theory_aligned_arms_add_isolated_permutation_diagnostic(tmp_path: Path) -> None:
    task_prior = make_bayesian_task_prior(
        tmp_path / "task_prior", theory_aligned=True
    )
    package = freeze_task_prior(task_prior)
    output = tmp_path / "arms"

    arms = generate_theory_aligned_prior_arms(
        task_prior, output, permutation_seed=29
    )

    assert set(arms) == {
        "NO_PRIOR",
        "EVIDENCE_ONLY",
        "UNIFORM_PRIOR",
        "EGAB_PRIOR",
        "PERMUTED_PRIOR",
    }
    assert not (output / "EVIDENCE_ONLY" / "prior.json").exists()
    uniform = json.loads((output / "UNIFORM_PRIOR" / "prior.json").read_text())
    egab = json.loads((output / "EGAB_PRIOR" / "prior.json").read_text())
    permuted = json.loads((output / "PERMUTED_PRIOR" / "prior.json").read_text())
    assert [row["prior_probability"] for row in uniform["routes"]] == [0.5, 0.5]
    assert uniform["prior_strength"] == 0.0
    assert [row["route_log_evidence"] for row in uniform["routes"]] == [0.0, 0.0]
    assert sorted(row["prior_probability"] for row in permuted["routes"]) == sorted(
        row["prior_probability"] for row in egab["routes"]
    )
    assert permuted["prior_entropy"] == egab["prior_entropy"]
    assert permuted["prior_strength"] == egab["prior_strength"]
    assert [row["title"] for row in permuted["routes"]] == [
        row["title"] for row in egab["routes"]
    ]
    egab_top = max(egab["routes"], key=lambda row: row["prior_probability"])["route_id"]
    permuted_top = max(permuted["routes"], key=lambda row: row["prior_probability"])[
        "route_id"
    ]
    assert permuted_top != egab_top
    assert arms["PERMUTED_PRIOR"]["diagnostic_only"] is True
    assert arms["PERMUTED_PRIOR"]["permutation_seed"] == 29
    assert arms["PERMUTED_PRIOR"]["permutation_mapping"]
    assert {
        arms[arm]["evidence_snapshot_sha256"]
        for arm in (
            "EVIDENCE_ONLY",
            "UNIFORM_PRIOR",
            "EGAB_PRIOR",
            "PERMUTED_PRIOR",
        )
    } == {package["evidence_snapshot_sha256"]}
