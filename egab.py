#!/usr/bin/env python3
"""Small command dispatcher for Evidence-Guided Agent Briefing."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path


VERSION = "0.1.0"
ROOT = Path(__file__).resolve().parent
PYTHON = sys.executable

COMMANDS = {
    "brief": "scripts/run_default_briefing_pipeline.py",
    "validate": "scripts/validate_egab_contracts.py",
    "safety": "scripts/check_release_safety.py",
    "routes": "scripts/analyze_route_trajectory.py",
    "curate": "scripts/curate_valid_runs.py",
    "diagnose": "scripts/diagnose_egab_failures.py",
}


def command_path(name: str) -> Path:
    return ROOT / COMMANDS[name]


def run_script(name: str, args: list[str]) -> int:
    script = command_path(name)
    command = [PYTHON, str(script), *args]
    return subprocess.run(command, cwd=ROOT).returncode


def doctor() -> int:
    payload = {
        "status": "ok",
        "version": VERSION,
        "root": str(ROOT),
        "commands": COMMANDS,
        "missing_scripts": [
            script for script in COMMANDS.values() if not (ROOT / script).is_file()
        ],
    }
    if payload["missing_scripts"]:
        payload["status"] = "failed"
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0 if payload["status"] == "ok" else 1


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--version", action="store_true", help="Print EGAB CLI version.")
    parser.add_argument("command", nargs="?", choices=["doctor", *COMMANDS])
    parser.add_argument("args", nargs=argparse.REMAINDER)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.version:
        print(f"egab {VERSION}")
        return 0
    if args.command == "doctor":
        return doctor()
    if args.command in COMMANDS:
        return run_script(args.command, args.args)
    print("No command supplied. Run `egab.py --help`.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
