from __future__ import annotations

import hashlib
import json
from pathlib import Path
import stat

import pytest

from scripts.history_archive import (
    MANIFEST_PATH, SCHEMA, load_history, main, restore_history, verify_history,
)


def write_manifest(root: Path, entries: list[dict]) -> None:
    path = root / MANIFEST_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema": SCHEMA, "snapshot_commit": "a" * 40,
                                "entries": entries}), encoding="utf-8")


def archive(root: Path, original: str, content: bytes, *, kind: str = "relocated",
            archived: str | None = None, mode: int = 0o644) -> dict:
    archived = archived or "history/" + original
    source = root / original
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_bytes(content)
    source.chmod(mode)
    target = root / archived
    target.parent.mkdir(parents=True, exist_ok=True)
    if kind == "relocated":
        source.rename(target)
    else:
        target.write_bytes(content)
        target.chmod(mode)
    return {"original": original, "archived": archived, "sha256": hashlib.sha256(content).hexdigest(),
            "bytes": len(content), "kind": kind}


def test_actual_moves_and_snapshots_keep_original_link_bases(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    guide = archive(repo, "docs/old.md", b"[result](../plan/result.md)\n")
    result = archive(repo, "plan/result.md", b"frozen result\n")
    snapshot = archive(repo, "README.md", b"[guide](docs/old.md)\n", kind="snapshot",
                       archived="history/root/README.before.md")
    (repo / "README.md").write_text("New current entry\n", encoding="utf-8")
    write_manifest(repo, [guide, result, snapshot])

    history = load_history(repo)
    assert history.relocated_paths == {
        "docs/old.md": "history/docs/old.md", "plan/result.md": "history/plan/result.md"}
    assert history.source_bases["history/root/README.before.md"] == "README.md"
    original_base = Path(history.source_bases[guide["archived"]]).parent
    target = (repo / original_base / "../plan/result.md").resolve().relative_to(repo).as_posix()
    assert history.relocated_paths[target] == result["archived"]
    assert not (repo / "docs/old.md").exists()
    assert verify_history(repo) == []


def test_verify_reports_both_size_and_same_size_tampering(tmp_path: Path) -> None:
    first = archive(tmp_path, "docs/first.md", b"first")
    second = archive(tmp_path, "docs/second.md", b"second")
    write_manifest(tmp_path, [first, second])
    (tmp_path / first["archived"]).write_bytes(b"FIRST")
    (tmp_path / second["archived"]).write_bytes(b"changed length")
    errors = verify_history(tmp_path)
    assert len(errors) == 3
    assert any(first["archived"] in error and "SHA256 mismatch" in error for error in errors)
    assert any(second["archived"] in error and "byte count mismatch" in error for error in errors)


@pytest.mark.parametrize("field,value", [
    ("original", "../escape.md"), ("original", "/absolute.md"),
    ("original", "docs/../escape.md"), ("original", "docs//old.md"),
    ("original", "docs\\old.md"), ("archived", "other/old.md"),
    ("archived", "history/../escape.md"), ("archived", "history"),
    ("bytes", True), ("bytes", -1), ("sha256", "a" * 63), ("kind", "copied"),
])
def test_invalid_entries_are_rejected(tmp_path: Path, field: str, value: object) -> None:
    entry = archive(tmp_path, "docs/old.md", b"old")
    entry[field] = value
    write_manifest(tmp_path, [entry])
    with pytest.raises(ValueError):
        load_history(tmp_path)
    assert verify_history(tmp_path)


@pytest.mark.parametrize("duplicate", ["archived", "relocated", "snapshot"])
def test_ambiguous_duplicates_are_rejected(tmp_path: Path, duplicate: str) -> None:
    first = archive(tmp_path, "README.md", b"old", kind="snapshot" if duplicate == "snapshot"
                    else "relocated")
    second = dict(first)
    if duplicate != "archived":
        second["archived"] = "history/another.md"
    if duplicate == "snapshot":
        second["sha256"] = "b" * 64
    write_manifest(tmp_path, [first, second])
    with pytest.raises(ValueError, match="duplicate|different snapshots"):
        load_history(tmp_path)


@pytest.mark.parametrize("field,value", [
    ("schema", "another.history.v1"), ("snapshot_commit", "not-a-commit"),
    ("snapshot_commit", "g" * 40), ("entries", {}),
])
def test_invalid_manifest_metadata_is_rejected(tmp_path: Path, field: str, value: object) -> None:
    write_manifest(tmp_path, [])
    path = tmp_path / MANIFEST_PATH
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest[field] = value
    path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(ValueError):
        load_history(tmp_path)


def test_snapshot_and_relocated_original_can_coexist(tmp_path: Path) -> None:
    relocated = archive(tmp_path, "README.md", b"same")
    snapshot = archive(tmp_path, "README.md", b"same", kind="snapshot",
                       archived="history/root/README.snapshot.md")
    write_manifest(tmp_path, [relocated, snapshot])
    history = load_history(tmp_path)
    assert history.relocated_paths == {"README.md": relocated["archived"]}
    assert len(history.source_bases) == 2


def test_different_snapshot_and_relocation_cannot_silently_overwrite_each_other(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    relocated = archive(repo, "README.md", b"relocated")
    snapshot = archive(repo, "README.md", b"snapshot", kind="snapshot",
                       archived="history/root/README.snapshot.md")
    write_manifest(repo, [relocated, snapshot])
    assert verify_history(repo) == []
    output = tmp_path / "restored"
    with pytest.raises(ValueError, match="conflicting history entries"):
        restore_history(repo, output)
    assert not output.exists()


def test_restore_preserves_bytes_and_modes_and_accepts_identical_files(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    script = archive(repo, "plan/run.sh", b"#!/bin/sh\nexit 7\n", mode=0o751)
    doc = archive(repo, "docs/old.md", b"frozen\x00bytes\r\n")
    write_manifest(repo, [script, doc])
    output = tmp_path / "restored"
    assert restore_history(repo, output) == 2
    for entry in (script, doc):
        assert (output / entry["original"]).read_bytes() == (repo / entry["archived"]).read_bytes()
    assert stat.S_IMODE((output / "plan/run.sh").stat().st_mode) == 0o751
    (output / "plan/run.sh").chmod(0o600)
    assert restore_history(repo, output) == 2
    assert stat.S_IMODE((output / "plan/run.sh").stat().st_mode) == 0o751


def test_conflict_preflight_writes_nothing_and_does_not_change_modes(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    new = archive(repo, "first/new.md", b"new")
    identical = archive(repo, "same.md", b"same", mode=0o755)
    conflict = archive(repo, "last.md", b"archived")
    write_manifest(repo, [new, identical, conflict])
    output = tmp_path / "restored"
    output.mkdir()
    (output / "same.md").write_bytes(b"same")
    (output / "same.md").chmod(0o600)
    (output / "last.md").write_bytes(b"current")
    with pytest.raises(ValueError, match="conflict"):
        restore_history(repo, output)
    assert not (output / "first").exists()
    assert (output / "last.md").read_bytes() == b"current"
    assert stat.S_IMODE((output / "same.md").stat().st_mode) == 0o600


def test_corrupt_source_prevents_even_output_directory_creation(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    good = archive(repo, "first.md", b"good")
    bad = archive(repo, "second.md", b"bad")
    write_manifest(repo, [good, bad])
    (repo / bad["archived"]).write_bytes(b"BAD")
    output = tmp_path / "restored"
    with pytest.raises(ValueError, match="SHA256 mismatch"):
        restore_history(repo, output)
    assert not output.exists()


@pytest.mark.parametrize("relative", [".", "restore", "history/restored"])
def test_restore_output_inside_source_repo_is_rejected(tmp_path: Path, relative: str) -> None:
    repo = tmp_path / "repo"
    write_manifest(repo, [archive(repo, "docs/old.md", b"old")])
    with pytest.raises(ValueError, match="outside"):
        restore_history(repo, repo / relative)


@pytest.mark.parametrize("location", ["output", "ancestor", "target_parent", "target"])
def test_restore_rejects_symlinks_before_writing(tmp_path: Path, location: str) -> None:
    repo = tmp_path / "repo"
    first = archive(repo, "first/new.md", b"new")
    second = archive(repo, "docs/old.md", b"old")
    write_manifest(repo, [first, second])
    outside = tmp_path / "outside"
    outside.mkdir()
    output = tmp_path / "restored"
    if location == "output":
        output.symlink_to(outside, target_is_directory=True)
    elif location == "ancestor":
        (tmp_path / "link").symlink_to(outside, target_is_directory=True)
        output = tmp_path / "link" / "restored"
    else:
        output.mkdir()
        if location == "target_parent":
            (output / "docs").symlink_to(outside, target_is_directory=True)
        else:
            (output / "docs").mkdir()
            (outside / "old.md").write_bytes(b"old")
            (output / "docs/old.md").symlink_to(outside / "old.md")
    with pytest.raises(ValueError, match="symlink|conflict"):
        restore_history(repo, output)
    assert not (output / "first").exists()
    assert not (outside / "new.md").exists()


def test_archive_symlink_is_rejected_without_reading_its_target(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    entry = archive(repo, "docs/old.md", b"old")
    write_manifest(repo, [entry])
    path = repo / entry["archived"]
    path.unlink()
    path.symlink_to(tmp_path / "missing-private-file")
    errors = verify_history(repo)
    assert len(errors) == 1
    assert "not a regular file" in errors[0]


def test_archive_parent_symlink_is_rejected(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    entry = archive(repo, "docs/old.md", b"old")
    write_manifest(repo, [entry])
    (repo / "history/docs").rename(tmp_path / "external-docs")
    (repo / "history/docs").symlink_to(tmp_path / "external-docs", target_is_directory=True)
    assert any("symlink" in error for error in verify_history(repo))


def test_restore_rejects_colliding_original_paths_before_writing(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    first = archive(repo, "docs", b"file")
    second = {**first, "original": "docs/nested.md", "archived": "history/nested.md"}
    (repo / second["archived"]).write_bytes(b"file")
    write_manifest(repo, [first, second])
    output = tmp_path / "restored"
    with pytest.raises(ValueError, match="parent"):
        restore_history(repo, output)
    assert not output.exists()


def test_cli_verifies_by_default_and_restores_without_executing(tmp_path: Path, capsys) -> None:
    repo = tmp_path / "repo"
    entry = archive(repo, "run.sh", b"#!/bin/sh\nexit 7\n", mode=0o755)
    write_manifest(repo, [entry])
    assert main(["--root", str(repo)]) == 0
    assert "verified (1 files)" in capsys.readouterr().out
    output = tmp_path / "restored"
    assert main(["restore", "--root", str(repo), "--output", str(output)]) == 0
    assert (output / "run.sh").read_bytes() == (repo / entry["archived"]).read_bytes()
    (repo / entry["archived"]).write_bytes(b"tampered")
    assert main(["verify", "--root", str(repo)]) == 1
    assert "History archive failed" in capsys.readouterr().err
