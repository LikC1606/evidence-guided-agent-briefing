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


def venv_executable(env_dir: Path, name: str) -> Path:
    if os.name == "nt":
        return env_dir / "Scripts" / f"{name}.exe"
    return env_dir / "bin" / name

TASK_PRIOR_COMMANDS = [
    "task-prior",
    "task-prior-v9",
    "task-prior-v12",
    "prior-admission-v12",
    "prior-finalize-v12",
    "predictive-prior-v13",
    "multiv1-generate",
    "multiv1-compile",
    "task-prior-freeze",
    "task-prior-arms",
    "task-prior-mount-deepscientist",
    "task-prior-mount-autoresearch",
]


def assert_task_prior_cli_help(egab: Path) -> None:
    for command in TASK_PRIOR_COMMANDS:
        completed = subprocess.run(
            [str(egab), command, "--help"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert completed.returncode == 0, completed.stderr + completed.stdout
        assert "usage:" in completed.stdout.lower(), command


def test_source_cli_exposes_task_prior_help() -> None:
    for command in TASK_PRIOR_COMMANDS:
        completed = subprocess.run(
            [sys.executable, str(ROOT / "egab.py"), command, "--help"],
            cwd=ROOT,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        assert completed.returncode == 0, completed.stderr + completed.stdout
        assert "usage:" in completed.stdout.lower(), command


def test_editable_install_exposes_egab_command(tmp_path: Path) -> None:
    env_dir = tmp_path / "venv"
    venv.EnvBuilder(with_pip=True, system_site_packages=True).create(env_dir)
    python = venv_executable(env_dir, "python")
    egab = venv_executable(env_dir, "egab")

    install = subprocess.run(
        [str(python), "-m", "pip", "install", "--no-build-isolation", "-e", str(ROOT)],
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
    assert_task_prior_cli_help(egab)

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


def test_wheel_install_exposes_basic_egab_command(tmp_path: Path) -> None:
    env_dir = tmp_path / "venv"
    dist_dir = tmp_path / "dist"
    venv.EnvBuilder(with_pip=True).create(env_dir)
    python = venv_executable(env_dir, "python")
    egab = venv_executable(env_dir, "egab")

    env = dict(os.environ)
    env["PYTHONPATH"] = ""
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
        "schemas/policy_ir.v2.schema.json",
        "schemas/policy_ir.v3.schema.json",
        "schemas/decision_trace.schema.json",
        "schemas/decision_trace.v2.schema.json",
        "scripts/action_binding.py",
        "scripts/symbolic_action_binding.py",
        "scripts/route_action_constraints.py",
        "scripts/symbolic_route_action.py",
        "benchmarks/external_symbolic_policy/policy_source_v2/policy_ir.json",
        "examples/minimal/task_v2/policy_ir.json",
        "configs/task_prior_defaults.json",
        "schemas/prior_use_trace.schema.json",
        "schemas/soft_prior.schema.json",
        "schemas/task_prior_evidence.schema.json",
        "schemas/task_prior_manifest.schema.json",
        "schemas/task_prior_queries.schema.json",
        "schemas/task_prior_task_contract.schema.json",
    ]
    for required_file in required_data_files:
        assert any(name.endswith(required_file) for name in names)

    install = subprocess.run(
        [str(python), "-m", "pip", "install", "--no-deps", str(wheels[0])],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert install.returncode == 0, install.stderr

    module_import = subprocess.run(
        [
            str(python),
            "-c",
            "import scripts.route_action_constraints, scripts.symbolic_route_action",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        env={**env, "PYTHONPATH": ""},
    )
    assert module_import.returncode == 0, module_import.stderr

    version = subprocess.run(
        [str(egab), "--version"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert version.returncode == 0, version.stderr
    assert "egab 0.1.0" in version.stdout
    assert_task_prior_cli_help(egab)

    doctor = subprocess.run(
        [str(egab), "doctor"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    assert doctor.returncode == 0, doctor.stderr + doctor.stdout
    payload = json.loads(doctor.stdout)
    assert payload["status"] == "ok"

    self_test = subprocess.run(
        [str(egab), "self-test"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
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
    normalized_console = console_path.replace("\\", "/")
    expected_suffix = "/venv/Scripts/egab.exe" if os.name == "nt" else "/venv/bin/egab"
    assert normalized_console.lower().endswith(expected_suffix.lower())
    assert "autoresearch/.venv/bin/egab" not in console_path
