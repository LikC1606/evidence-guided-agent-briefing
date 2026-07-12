import stat
from pathlib import Path

from scripts.freeze_task_prior import freeze_task_prior
from scripts.generate_prior_arm_artifacts import artifact_bundle_sha256, generate_prior_arms
from test_task_prior_freeze import make_task_prior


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
