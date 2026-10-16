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


def isolated_python_env() -> dict[str, str]:
    env = dict(os.environ)
    for key in ("PIP_USER", "PYTHONPATH", "PYTHONUSERBASE"):
        env.pop(key, None)
    return env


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
        env=isolated_python_env(),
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
        payload["stdout"] = result.stdout.strip()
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

        # Match the POSIX venv CLI default, including relocatable Python runtimes.
        venv.EnvBuilder(with_pip=True, symlinks=os.name != "nt").create(env_dir)
        python = env_dir / "bin" / "python"
        egab = env_dir / "bin" / "egab"
        isolated_env = isolated_python_env()
        isolated_env["PATH"] = f"{env_dir / 'bin'}{os.pathsep}{isolated_env.get('PATH', '')}"
        install = run_cli_check("pip_install_wheel", [str(python), "-m", "pip", "install", "--no-deps", str(wheels[0])], env=isolated_env)
        checks = [
            install,
            run_cli_check("egab_version", [str(egab), "--version"], env=isolated_env),
            run_cli_check("egab_doctor", [str(egab), "doctor"], env=isolated_env),
            run_cli_check(
                "operation_memory_help",
                [str(egab), "operation-memory", "--help"],
                env=isolated_env,
            ),
            run_cli_check(
                "operation_memory_demo",
                [str(egab), "operation-memory", "demo", "--out", str(tmp_path / "operation-memory-demo")],
                env=isolated_env,
            ),
            run_cli_check(
                "operation_study_help",
                [str(egab), "operation-study", "--help"],
                env=isolated_env,
            ),
            run_cli_check(
                "operation_study_demo",
                [str(egab), "operation-study", "demo", "--out", str(tmp_path / "operation-study-demo")],
                env=isolated_env,
            ),
            run_cli_check(
                "appworld_episode_help",
                [str(egab), "appworld-episode", "--help"],
                env=isolated_env,
            ),
            run_cli_check(
                "appworld_study_help",
                [str(egab), "appworld-study", "--help"],
                env=isolated_env,
            ),
            run_cli_check(
                "vectorization_assets",
                [str(egab), "prior-task-vectorization", "--check-only"],
                env=isolated_env,
            ),
            run_cli_check(
                "vectorization_study_smoke_help",
                [str(egab), "prior-study-vectorization-smoke", "--help"],
                env=isolated_env,
            ),
            run_cli_check(
                "vectorization_autoresearch_help",
                [str(egab), "prior-vectorization-autoresearch", "--help"],
                env=isolated_env,
            ),
            run_cli_check(
                "vectorization_endpoint_scoring_help",
                [str(egab), "prior-vectorization-autoresearch-score", "--help"],
                env=isolated_env,
            ),
            run_cli_check(
                "cifar10_assets",
                [str(egab), "prior-task-cifar10", "--check-only"],
                env=isolated_env,
            ),
            run_cli_check(
                "whoandwhen_assets",
                [str(egab), "prior-task-whoandwhen", "--check-only"],
                env=isolated_env,
            ),
            run_cli_check(
                "yelp_assets",
                [str(egab), "prior-task-yelp", "--check-only"],
                env=isolated_env,
            ),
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
