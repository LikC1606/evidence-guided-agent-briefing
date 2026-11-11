#!/usr/bin/env python3

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.check_release_safety import check_repository
from scripts.history_archive import MANIFEST_PATH, SCHEMA


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_release_safety.py"


def write_history_record(root: Path, original: str, content: str) -> Path:
    archived = "history/" + original
    path = root / archived
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = content.encode("utf-8")
    path.write_bytes(encoded)
    manifest = root / MANIFEST_PATH
    manifest.write_text(json.dumps({
        "schema": SCHEMA, "snapshot_commit": "a" * 40,
        "entries": [{"original": original, "archived": archived, "bytes": len(encoded),
                     "sha256": hashlib.sha256(encoded).hexdigest(), "kind": "relocated"}],
    }), encoding="utf-8")
    return path


def test_release_safety_accepts_current_repo() -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT)],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Release safety check passed" in result.stdout


def test_release_safety_allows_credential_lookups_and_filename_documentation(tmp_path: Path) -> None:
    (tmp_path / "client.py").write_text(
        'key = os.environ.get("OPENAI_API_KEY")\n'
        'auth = directory / "auth.json"\n',
        encoding="utf-8",
    )
    assert check_repository(tmp_path) == ([], [])


@pytest.mark.parametrize("filename", ["auth.json", ".env", "service.env", "private.key", "private.pem"])
def test_release_safety_rejects_credential_files(tmp_path: Path, filename: str) -> None:
    (tmp_path / filename).write_text("{}\n", encoding="utf-8")
    errors, _ = check_repository(tmp_path)
    assert errors == [f"{filename}: credential file must not be published"]


@pytest.mark.parametrize("filename", ["client.py", "tests/example.py", "plan/run.jsonl", "artifacts/response.json"])
def test_release_safety_rejects_credentials_even_in_historical_records(tmp_path: Path, filename: str) -> None:
    path = tmp_path / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    token = "sk-" + "a" * 32
    path.write_text(f'key = "{token}"\n', encoding="utf-8")
    errors, _ = check_repository(tmp_path)
    assert len(errors) == 1
    assert "embedded credential" in errors[0]
    assert token not in errors[0]


@pytest.mark.parametrize("assignment", ['OPENAI_API_KEY = "{}"', "export OPENAI_API_KEY={}"])
def test_release_safety_rejects_literal_key_but_allows_environment_name(tmp_path: Path, assignment: str) -> None:
    (tmp_path / "client.py").write_text(assignment.format("x" * 32) + "\n", encoding="utf-8")
    errors, _ = check_repository(tmp_path)
    assert len(errors) == 1
    assert "embedded credential" in errors[0]


def test_release_safety_separates_frozen_paths_from_executable_defaults(tmp_path: Path) -> None:
    machine_path = "/" + "home/researcher/data/input.json"
    for filename in [
        "plan/run.jsonl",
        "artifacts/response.json",
        "plan/RESULTS.md",
        "artifacts/novelty-ten-r2-20261111/b02-asynchronous/probe.py",
        "artifacts/unlisted-campaign/lane/probe.py",
        "plan/run.sh",
        "client.py",
    ]:
        path = tmp_path / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(machine_path + "\n", encoding="utf-8")
    errors, historical_paths = check_repository(tmp_path)
    assert {error.split(":", 1)[0] for error in errors} == {
        "artifacts/unlisted-campaign/lane/probe.py",
        "plan/run.sh",
        "client.py",
    }
    assert {item.split(":", 1)[0] for item in historical_paths} == {
        "plan/run.jsonl",
        "artifacts/response.json",
        "plan/RESULTS.md",
        "artifacts/novelty-ten-r2-20261111/b02-asynchronous/probe.py",
    }


@pytest.mark.parametrize("filename", ["run.jsonl", "RESULTS.md", "run.json"])
def test_exact_verified_moved_plan_records_retain_historical_path_classification(
    tmp_path: Path, filename: str,
) -> None:
    machine_path = "/" + "home/researcher/data/input.json"
    path = write_history_record(tmp_path, "plan/old/" + filename, machine_path + "\n")
    errors, historical_paths = check_repository(tmp_path)
    assert errors == []
    assert historical_paths == [f"{path.relative_to(tmp_path).as_posix()}:1: machine-specific filesystem path"]


@pytest.mark.parametrize("original", ["plan/run.sh", "plan/run.py", "docs/old.md", "paper/old.json"])
def test_history_does_not_broadly_exempt_code_or_other_moved_documents(
    tmp_path: Path, original: str,
) -> None:
    path = write_history_record(tmp_path, original, "/" + "home/researcher/data/input.json\n")
    errors, historical_paths = check_repository(tmp_path)
    assert historical_paths == []
    assert errors == [f"{path.relative_to(tmp_path).as_posix()}:1: machine-specific filesystem path"]


def test_unlisted_or_tampered_history_is_not_treated_as_frozen(tmp_path: Path) -> None:
    machine_path = "/" + "home/researcher/data/input.json\n"
    listed = write_history_record(tmp_path, "plan/listed.json", "original\n")
    listed.write_text(machine_path, encoding="utf-8")
    unlisted = tmp_path / "history/plan/unlisted.md"
    unlisted.write_text(machine_path, encoding="utf-8")
    errors, historical_paths = check_repository(tmp_path)
    assert historical_paths == []
    assert {error.split(":", 1)[0] for error in errors} == {
        "history/plan/listed.json", "history/plan/unlisted.md"}


@pytest.mark.parametrize("filename", ["run.jsonl", "auth.json"])
def test_verified_history_still_rejects_secrets_and_sensitive_filenames(tmp_path: Path, filename: str) -> None:
    token = "sk-" + "a" * 32
    write_history_record(tmp_path, "plan/" + filename, f'key = "{token}"\n')
    errors, _ = check_repository(tmp_path)
    assert any("embedded credential" in error for error in errors)
    assert all(token not in error for error in errors)
    if filename == "auth.json":
        assert any("credential file must not be published" in error for error in errors)


def test_invalid_history_manifest_fails_safety_check(tmp_path: Path) -> None:
    path = write_history_record(tmp_path, "plan/run.json", "{}\n")
    (tmp_path / MANIFEST_PATH).write_text("{}", encoding="utf-8")
    errors, historical_paths = check_repository(tmp_path)
    assert errors == [f"{MANIFEST_PATH}: invalid history manifest"]
    assert historical_paths == []
    assert path.exists()


def test_release_safety_does_not_treat_web_url_as_machine_path(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("https://example.org/" + "home/researcher/profile\n", encoding="utf-8")
    assert check_repository(tmp_path) == ([], [])


def test_release_safety_ignores_python_build_artifacts() -> None:
    text = (ROOT / "scripts" / "check_release_safety.py").read_text(encoding="utf-8")

    assert '"build"' in text
    assert '"dist"' in text
    assert "egg-info" in text
