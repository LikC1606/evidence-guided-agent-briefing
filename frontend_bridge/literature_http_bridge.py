#!/usr/bin/env python3
"""HTTP bridge for evidence-guided-agent-briefing frontend API commands.

This module intentionally avoids importing FastAPI at module import time so it can
be syntax/import-smoked even when web dependencies are not installed. Running the
server requires `fastapi` and `uvicorn`.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ALLOWED_COMMANDS = {"list", "get", "action", "preview"}
DEFAULT_ALLOWED_ROOTS = [Path.cwd()]
DEFAULT_TIMEOUT_SECONDS = 120


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def script_root() -> Path:
    return Path(__file__).resolve().parents[1] / "scripts"


def api_script() -> Path:
    return script_root() / "literature_frontend_api.py"


def error_response(command: str | None, message: str, quest_root: str | None = None) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "kind": "literature_frontend_api_response",
        "generated_at": now(),
        "command": command or "unknown",
        "status": "error",
        "quest_root": quest_root or "",
        "error": message,
    }


def parse_allowed_roots(value: str | None = None) -> list[Path]:
    raw = value if value is not None else os.environ.get("LITERATURE_BRIDGE_ALLOWED_ROOTS", "")
    if not raw.strip():
        return [path.resolve() for path in DEFAULT_ALLOWED_ROOTS]
    roots: list[Path] = []
    for item in raw.split(os.pathsep):
        item = item.strip()
        if item:
            roots.append(Path(item).expanduser().resolve())
    return roots or [path.resolve() for path in DEFAULT_ALLOWED_ROOTS]


def bridge_timeout() -> int:
    raw = os.environ.get("LITERATURE_BRIDGE_TIMEOUT", str(DEFAULT_TIMEOUT_SECONDS))
    try:
        timeout = int(raw)
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS
    return max(1, min(timeout, 900))


def path_is_inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def validate_request(command: str, args: list[str], allowed_roots: list[Path]) -> Path:
    if command not in ALLOWED_COMMANDS:
        raise ValueError(f"unsupported command: {command}")
    if not args:
        raise ValueError("first arg must be quest_root")
    quest_root = Path(args[0]).expanduser().resolve()
    if not any(path_is_inside(quest_root, root) or quest_root == root for root in allowed_roots):
        roots = ", ".join(str(root) for root in allowed_roots)
        raise ValueError(f"quest_root is outside allowed roots: {quest_root}; allowed roots: {roots}")
    if command == "list" and len(args) > 2:
        raise ValueError("list accepts only quest_root and optional --refresh")
    if command == "preview" and len(args) > 2:
        raise ValueError("preview accepts only quest_root and optional --overwrite")
    if command == "get" and len(args) < 2:
        raise ValueError("get requires task_slug")
    if command == "action" and len(args) < 3:
        raise ValueError("action requires task_slug and action_id")
    return quest_root


class BridgeResult:
    def __init__(self, status_code: int, payload: dict[str, Any]) -> None:
        self.status_code = status_code
        self.payload = payload


def run_bridge_command(command: str, args: list[str], allowed_roots: list[Path] | None = None) -> BridgeResult:
    allowed = allowed_roots or parse_allowed_roots()
    try:
        quest_root = validate_request(command, args, allowed)
    except ValueError as exc:
        return BridgeResult(400, error_response(command, str(exc), args[0] if args else None))

    cmd = [sys.executable, str(api_script()), command, *args]
    try:
        completed = subprocess.run(
            cmd,
            check=False,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=bridge_timeout(),
        )
    except subprocess.TimeoutExpired:
        return BridgeResult(504, error_response(command, "literature frontend API timed out", str(quest_root)))

    stdout = completed.stdout.strip()
    stderr = completed.stderr.strip()
    if stdout:
        try:
            payload = json.loads(stdout)
        except json.JSONDecodeError:
            payload = error_response(command, f"API returned non-JSON stdout: {stdout[:500]}", str(quest_root))
            return BridgeResult(502, payload)
    else:
        payload = error_response(command, stderr or f"API exited with code {completed.returncode}", str(quest_root))

    if completed.returncode != 0 and payload.get("status") != "error":
        payload = error_response(command, stderr or f"API exited with code {completed.returncode}", str(quest_root))
    status_code = 200 if payload.get("status") == "ok" else 400 if completed.returncode != 0 else 200
    return BridgeResult(status_code, payload)


def create_app():
    try:
        from fastapi import Body, FastAPI
    except ImportError as exc:  # pragma: no cover - depends on optional runtime deps.
        raise RuntimeError("literature_http_bridge requires fastapi") from exc

    app = FastAPI(title="Evidence-Guided Agent Briefing Frontend Bridge", version="1.0")

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {
            "status": "ok",
            "service": "evidence-guided-agent-briefing-frontend-bridge",
            "allowed_roots": [str(path) for path in parse_allowed_roots()],
        }

    @app.post("/api/evidence-guided-agent-briefing")
    def evidence_guided_agent_briefing(body: dict[str, Any] = Body(...)):
        command = str(body.get("command", ""))
        raw_args = body.get("args", [])
        if not isinstance(raw_args, list) or not all(isinstance(item, str) for item in raw_args):
            return error_response(command, "args must be a list of strings")
        result = run_bridge_command(command, raw_args)
        return result.payload

    return app


def self_test() -> dict[str, Any]:
    roots = parse_allowed_roots("/tmp" + os.pathsep + "/path/to/quests")
    ok_root = Path("/tmp/example-quest").resolve()
    bad_root = Path("/etc").resolve()
    assert validate_request("list", [str(ok_root), "--refresh"], roots) == ok_root
    try:
        validate_request("list", [str(bad_root)], roots)
    except ValueError:
        blocked = True
    else:
        blocked = False
    assert blocked
    assert api_script().exists(), api_script()
    return {
        "status": "ok",
        "allowed_roots_checked": [str(root) for root in roots],
        "api_script": str(api_script()),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", action="store_true", help="Run validation checks without starting a server.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    if args.self_test:
        print(json.dumps(self_test(), ensure_ascii=False, indent=2, sort_keys=True))
        return 0

    try:
        import uvicorn
    except ImportError as exc:
        raise SystemExit("Starting the bridge requires uvicorn. Install fastapi and uvicorn first.") from exc
    uvicorn.run(create_app(), host=args.host, port=args.port)
    return 0


app = create_app if os.environ.get("LITERATURE_BRIDGE_CREATE_APP_ON_IMPORT") == "1" else None


if __name__ == "__main__":
    raise SystemExit(main())
