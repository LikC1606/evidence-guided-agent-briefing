#!/usr/bin/env python3
"""Build the EGAB wheel, install it into a clean venv, and run CLI smoke checks."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import venv
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def venv_executable(env_dir: Path, name: str) -> Path:
    if os.name == "nt":
        return env_dir / "Scripts" / f"{name}.exe"
    return env_dir / "bin" / name


def venv_bin_dir(env_dir: Path) -> Path:
    return env_dir / ("Scripts" if os.name == "nt" else "bin")


def run_command(command: list[str], cwd: Path | None = None, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        cwd=cwd,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )


def build_wheel(dist_dir: Path) -> subprocess.CompletedProcess[str]:
    return run_command(
        [sys.executable, "-m", "pip", "wheel", "--no-build-isolation", "--no-deps", "-w", str(dist_dir), str(ROOT)],
        cwd=ROOT,
    )


def run_cli_check(name: str, command: list[str], env: dict[str, str] | None = None) -> dict[str, object]:
    result = run_command(command, env=env)
    payload: dict[str, object] = {
        "name": name,
        "command": command,
        "returncode": result.returncode,
        "status": "ok" if result.returncode == 0 else "failed",
    }
    if result.stdout.strip():
        stdout = result.stdout.strip()
        try:
            json.loads(stdout)
        except json.JSONDecodeError:
            payload["stdout"] = stdout[-4000:]
        else:
            # Doctor and self-test emit one JSON object. Truncating its prefix
            # makes a successful installed CLI impossible to audit.
            payload["stdout"] = stdout
    if result.stderr.strip():
        payload["stderr"] = result.stderr.strip()[-4000:]
    return payload


def check_wheel_install() -> dict[str, object]:
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        dist_dir = tmp_path / "dist"
        env_dir = tmp_path / "venv"
        dist_dir.mkdir(parents=True, exist_ok=True)
        build = build_wheel(dist_dir)
        wheels = sorted(dist_dir.glob("*.whl"))
        payload: dict[str, object] = {
            "build_returncode": build.returncode,
            "wheel_count": len(wheels),
            "checks": [],
        }
        if build.returncode != 0 or len(wheels) != 1:
            payload.update(
                {
                    "status": "failed",
                    "stdout": build.stdout[-4000:],
                    "stderr": build.stderr[-4000:],
                }
            )
            return payload

        venv.EnvBuilder(with_pip=True).create(env_dir)
        python = venv_executable(env_dir, "python")
        egab = venv_executable(env_dir, "egab")
        isolated_env = dict(os.environ)
        isolated_env["PATH"] = f"{venv_bin_dir(env_dir)}{os.pathsep}{isolated_env.get('PATH', '')}"
        isolated_env.pop("PYTHONPATH", None)
        install = run_cli_check("pip_install_wheel", [str(python), "-m", "pip", "install", "--no-deps", str(wheels[0])], env=isolated_env)
        checks = [
            install,
            run_cli_check("egab_version", [str(egab), "--version"], env=isolated_env),
            run_cli_check("egab_doctor", [str(egab), "doctor"], env=isolated_env),
            run_cli_check("egab_self_test", [str(egab), "self-test"], env=isolated_env),
        ]
        payload["wheel"] = str(wheels[0])
        payload["checks"] = checks
        payload["status"] = "ok" if all(check["status"] == "ok" for check in checks) else "failed"
        return payload


def main() -> int:
    payload = check_wheel_install()
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
