#!/usr/bin/env python3

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from scripts.check_release_safety import check_repository


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_release_safety.py"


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
    for filename in ["plan/run.jsonl", "artifacts/response.json", "plan/RESULTS.md", "plan/run.sh", "client.py"]:
        path = tmp_path / filename
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(machine_path + "\n", encoding="utf-8")
    errors, historical_paths = check_repository(tmp_path)
    assert {error.split(":", 1)[0] for error in errors} == {"plan/run.sh", "client.py"}
    assert {item.split(":", 1)[0] for item in historical_paths} == {
        "plan/run.jsonl", "artifacts/response.json", "plan/RESULTS.md",
    }


def test_release_safety_does_not_treat_web_url_as_machine_path(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text("https://example.org/" + "home/researcher/profile\n", encoding="utf-8")
    assert check_repository(tmp_path) == ([], [])


def test_release_safety_ignores_python_build_artifacts() -> None:
    text = (ROOT / "scripts" / "check_release_safety.py").read_text(encoding="utf-8")

    assert '"build"' in text
    assert '"dist"' in text
    assert "egg-info" in text
