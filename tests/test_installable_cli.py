#!/usr/bin/env python3

from __future__ import annotations

import json
import os
import subprocess
import sys
import venv
from pathlib import Path
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]


def isolated_python_env() -> dict[str, str]:
    env = dict(os.environ)
    for key in ("PIP_USER", "PYTHONPATH", "PYTHONUSERBASE"):
        env.pop(key, None)
    return env


def test_editable_install_exposes_egab_command(tmp_path: Path) -> None:
    env_dir = tmp_path / "venv"
    venv.EnvBuilder(with_pip=True, symlinks=os.name != "nt").create(env_dir)
    python = env_dir / "bin" / "python"
    egab = env_dir / "bin" / "egab"
    env = isolated_python_env()

    install = subprocess.run(
        [str(python), "-m", "pip", "install", "-e", str(ROOT)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    assert install.returncode == 0, install.stderr

    version = subprocess.run(
        [str(egab), "--version"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    assert version.returncode == 0, version.stderr
    assert "egab 0.1.0" in version.stdout

    doctor = subprocess.run(
        [str(egab), "doctor"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    assert doctor.returncode == 0, doctor.stderr
    payload = json.loads(doctor.stdout)
    assert payload["status"] == "ok"

    self_test = subprocess.run(
        [str(egab), "self-test"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    assert self_test.returncode == 0, self_test.stderr
    payload = json.loads(self_test.stdout)
    assert payload["status"] == "ok"


def test_wheel_install_exposes_basic_egab_command(tmp_path: Path) -> None:
    env_dir = tmp_path / "venv"
    dist_dir = tmp_path / "dist"
    venv.EnvBuilder(with_pip=True, symlinks=os.name != "nt").create(env_dir)
    python = env_dir / "bin" / "python"
    egab = env_dir / "bin" / "egab"

    env = isolated_python_env()
    build = subprocess.run(
        [sys.executable, "-m", "pip", "wheel", "--no-build-isolation", "--no-deps", "-w", str(dist_dir), str(ROOT)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    assert build.returncode == 0, build.stderr
    wheels = sorted(dist_dir.glob("*.whl"))
    assert len(wheels) == 1
    with ZipFile(wheels[0]) as wheel:
        names = set(wheel.namelist())
    required_data_files = [
        "examples/minimal/expected/diagnostic/experiment_protocol.json",
        "examples/minimal/expected/diagnostic/experiment_report.json",
        "examples/minimal/task/arm_artifacts/artifact_hashes.csv",
        "examples/minimal/task/arm_artifacts/IRRELEVANT_BRIEF/irrelevant_brief.md",
        "examples/minimal/task/arm_artifacts/SEARCH_ONLY/search_only_brief.md",
    ]
    for required_file in required_data_files:
        assert any(name.endswith(required_file) for name in names)

    install = subprocess.run(
        [str(python), "-m", "pip", "install", "--no-deps", str(wheels[0])],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    assert install.returncode == 0, install.stderr

    version = subprocess.run(
        [str(egab), "--version"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    assert version.returncode == 0, version.stderr
    assert "egab 0.1.0" in version.stdout

    doctor = subprocess.run(
        [str(egab), "doctor"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    assert doctor.returncode == 0, doctor.stderr + doctor.stdout
    payload = json.loads(doctor.stdout)
    assert payload["status"] == "ok"

    self_test = subprocess.run(
        [str(egab), "self-test"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env=env,
    )
    assert self_test.returncode == 0, self_test.stderr + self_test.stdout
    payload = json.loads(self_test.stdout)
    assert payload["status"] == "ok"


def test_wheel_install_check_uses_isolated_installed_console() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "check_wheel_install.py")],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert result.returncode == 0, result.stderr + result.stdout
    payload = json.loads(result.stdout)
    doctor_check = next(check for check in payload["checks"] if check["name"] == "egab_doctor")
    doctor_payload = json.loads(doctor_check["stdout"])
    console_path = doctor_payload["environment"]["console_path"]
    assert console_path.endswith("/venv/bin/egab")
    assert "autoresearch/.venv/bin/egab" not in console_path
