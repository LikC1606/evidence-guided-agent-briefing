#!/usr/bin/env python3

from __future__ import annotations

import json
import subprocess
import sys
import venv
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_editable_install_exposes_egab_command(tmp_path: Path) -> None:
    env_dir = tmp_path / "venv"
    venv.EnvBuilder(with_pip=True).create(env_dir)
    python = env_dir / "bin" / "python"
    egab = env_dir / "bin" / "egab"

    install = subprocess.run(
        [str(python), "-m", "pip", "install", "-e", str(ROOT)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert install.returncode == 0, install.stderr

    version = subprocess.run(
        [str(egab), "--version"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert version.returncode == 0, version.stderr
    assert "egab 0.1.0" in version.stdout

    doctor = subprocess.run(
        [str(egab), "doctor"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert doctor.returncode == 0, doctor.stderr
    payload = json.loads(doctor.stdout)
    assert payload["status"] == "ok"

    self_test = subprocess.run(
        [str(egab), "self-test"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert self_test.returncode == 0, self_test.stderr
    payload = json.loads(self_test.stdout)
    assert payload["status"] == "ok"
