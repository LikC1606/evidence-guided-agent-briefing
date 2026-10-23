"""Small, model-independent tools for the standalone EGAB agent.

File tools resolve paths inside the selected workspace. The optional command
tool runs an argv with a restricted environment; it is not an OS sandbox.
"""

from __future__ import annotations

import codecs
from copy import deepcopy
from dataclasses import dataclass
import json
import math
import os
from pathlib import Path
import selectors
import shutil
import signal
import subprocess
import time
from typing import Any, Callable


_JSON_TYPES = {
    "object": lambda value: isinstance(value, dict),
    "array": lambda value: isinstance(value, list),
    "string": lambda value: isinstance(value, str),
    "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "number": lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
    "boolean": lambda value: isinstance(value, bool),
    "null": lambda value: value is None,
}


def _validate(value: Any, schema: dict, location: str) -> None:
    """Validate the basic JSON Schema types used by tool arguments."""
    kind = schema.get("type")
    kinds = kind if isinstance(kind, list) else [kind] if kind else []
    if any(item not in _JSON_TYPES for item in kinds):
        raise ValueError(f"{location}: unsupported schema type {kind!r}")
    if kinds and not any(_JSON_TYPES[item](value) for item in kinds):
        raise ValueError(f"{location}: expected {kind}")
    if "enum" in schema and value not in schema["enum"]:
        raise ValueError(f"{location}: value must be one of {schema['enum']!r}")
    if "const" in schema and value != schema["const"]:
        raise ValueError(f"{location}: expected {schema['const']!r}")
    if isinstance(value, dict):
        properties = schema.get("properties", {})
        missing = set(schema.get("required", [])) - value.keys()
        if missing:
            raise ValueError(f"{location}: missing required arguments {sorted(missing)}")
        additional = schema.get("additionalProperties", False)
        for key, item in value.items():
            if not isinstance(key, str):
                raise ValueError(f"{location}: object keys must be strings")
            if key in properties:
                _validate(item, properties[key], f"{location}.{key}")
            elif isinstance(additional, dict):
                _validate(item, additional, f"{location}.{key}")
            elif not additional:
                raise ValueError(f"{location}: unknown argument {key!r}")
    elif isinstance(value, list):
        if len(value) < schema.get("minItems", 0):
            raise ValueError(f"{location}: too few items")
        if "maxItems" in schema and len(value) > schema["maxItems"]:
            raise ValueError(f"{location}: too many items")
        for index, item in enumerate(value):
            _validate(item, schema.get("items", {}), f"{location}[{index}]")
    elif isinstance(value, str):
        if len(value) < schema.get("minLength", 0):
            raise ValueError(f"{location}: string is too short")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            raise ValueError(f"{location}: string is too long")
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        if isinstance(value, float) and not math.isfinite(value):
            raise ValueError(f"{location}: number must be finite")
        if "minimum" in schema and value < schema["minimum"]:
            raise ValueError(f"{location}: number is below minimum")
        if "maximum" in schema and value > schema["maximum"]:
            raise ValueError(f"{location}: number is above maximum")
        if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
            raise ValueError(f"{location}: number must exceed minimum")
        if "exclusiveMaximum" in schema and value >= schema["exclusiveMaximum"]:
            raise ValueError(f"{location}: number must be below maximum")


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict
    handler: Callable[[dict], Any]

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name:
            raise ValueError("tool name must be a nonempty string")
        if not isinstance(self.description, str) or not callable(self.handler):
            raise ValueError("tool requires a description and callable handler")
        if not isinstance(self.parameters, dict) or self.parameters.get("type") != "object":
            raise ValueError("tool parameters must have type 'object'")
        try:
            json.dumps(self.parameters, allow_nan=False)
        except (TypeError, ValueError) as error:
            raise ValueError("tool parameters must be JSON serializable") from error

    def spec(self) -> dict:
        return {"name": self.name, "description": self.description, "parameters": deepcopy(self.parameters)}

    def execute(self, arguments: dict) -> Any:
        _validate(arguments, self.parameters, "arguments")
        try:
            json.dumps(arguments, allow_nan=False)
        except (TypeError, ValueError) as error:
            raise ValueError("tool arguments must be JSON serializable") from error
        result = self.handler(arguments)
        try:
            json.dumps(result, allow_nan=False)
        except (TypeError, ValueError) as error:
            raise ValueError(f"tool {self.name!r} result must be JSON serializable") from error
        return result


def _object(properties: dict, required: tuple[str, ...] = ()) -> dict:
    return {"type": "object", "properties": properties, "required": list(required), "additionalProperties": False}


def _command_environment() -> dict[str, str]:
    names = {"PATH", "LANG", "LC_ALL", "LC_CTYPE", "LC_COLLATE", "LC_MESSAGES", "LC_MONETARY", "LC_NUMERIC", "LC_TIME", "TZ"}
    environment = {name: os.environ[name] for name in names if name in os.environ}
    environment.setdefault("PATH", os.defpath)
    return environment


def _run_command(command: list[str], workspace: Path, timeout: float, limit: int) -> dict:
    if os.name != "posix":
        raise OSError("run_command requires POSIX process groups")
    environment = _command_environment()
    search_path = os.pathsep.join(str(workspace / part) for part in environment["PATH"].split(os.pathsep))
    requested = str(workspace / command[0]) if os.path.dirname(command[0]) else command[0]
    executable = shutil.which(requested, path=search_path)
    if executable is None:
        raise FileNotFoundError(f"command not found: {command[0]}")
    shells = {"sh", "bash", "dash", "zsh", "ksh", "fish", "csh", "tcsh", "pwsh", "powershell", "cmd", "cmd.exe"}
    if Path(executable).resolve().name in shells or Path(command[0]).name in shells:
        raise ValueError("run_command accepts executable argv, not shell interpreters")
    process = subprocess.Popen(
        [executable, *command[1:]], cwd=workspace, env=environment, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, shell=False,
        start_new_session=True,
    )
    output: dict[str, list[str]] = {"stdout": [], "stderr": []}
    truncated = {"stdout": False, "stderr": False}
    decoders = {name: codecs.getincrementaldecoder("utf-8")("replace") for name in output}
    captured = 0
    timed_out = False
    deadline = time.monotonic() + timeout

    def capture(name: str, data: bytes, *, final: bool = False) -> None:
        nonlocal captured
        text = decoders[name].decode(data, final=final)
        remaining = limit - captured
        if text and remaining:
            output[name].append(text[:remaining])
        captured += min(len(text), remaining)
        truncated[name] |= len(text) > remaining

    def stop_group() -> None:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    try:
        with selectors.DefaultSelector() as selector:
            for name, pipe in (("stdout", process.stdout), ("stderr", process.stderr)):
                os.set_blocking(pipe.fileno(), False)
                selector.register(pipe, selectors.EVENT_READ, name)
            drain_deadline = None
            while selector.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0 and not timed_out:
                    timed_out = True
                    stop_group()
                    drain_deadline = time.monotonic() + 0.5
                if timed_out and time.monotonic() >= drain_deadline:
                    break
                for key, _ in selector.select(timeout=min(0.05, max(0.0, remaining)) if not timed_out else 0.05):
                    try:
                        data = os.read(key.fileobj.fileno(), 65536)
                    except BlockingIOError:
                        continue
                    if data:
                        capture(key.data, data)
                    else:
                        selector.unregister(key.fileobj)
            if not timed_out:
                try:
                    process.wait(timeout=max(0.0, deadline - time.monotonic()))
                except subprocess.TimeoutExpired:
                    timed_out = True
                    stop_group()
            process.wait(timeout=5)
    finally:
        # Reap the direct child and stop ordinary descendants even if they closed
        # their output pipes before the parent exited.
        stop_group()
        process.wait(timeout=5)
        process.stdout.close()
        process.stderr.close()
    for name in output:
        capture(name, b"", final=True)
    return {
        "returncode": process.returncode,
        "stdout": "".join(output["stdout"]), "stderr": "".join(output["stderr"]),
        "timed_out": timed_out, "truncated": any(truncated.values()),
        "stdout_truncated": truncated["stdout"], "stderr_truncated": truncated["stderr"],
    }


def workspace_tools(
    workspace: Path | str, *, allow_shell: bool = False,
    command_timeout: float = 30.0, max_output_chars: int = 12000,
) -> list[Tool]:
    """Create local tools; ``allow_shell`` opts into argv commands, not a shell.

    Output text is capped at ``max_output_chars``; command stdout and stderr
    share that cap. Commands have host permissions and are not confined by the
    file tools' path checks.
    """
    root = Path(workspace).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise NotADirectoryError(root)
    if isinstance(max_output_chars, bool) or not isinstance(max_output_chars, int) or max_output_chars <= 0:
        raise ValueError("max_output_chars must be a positive integer")
    if isinstance(command_timeout, bool) or not isinstance(command_timeout, (int, float)) or not math.isfinite(command_timeout) or command_timeout <= 0:
        raise ValueError("command_timeout must be finite and positive")
    if not isinstance(allow_shell, bool):
        raise ValueError("allow_shell must be a boolean")

    def resolve(value: str) -> Path:
        path = (root / value).resolve()
        if not path.is_relative_to(root):
            raise ValueError("path must stay inside the workspace")
        return path

    def relative(path: Path) -> str:
        return path.relative_to(root).as_posix()

    def check_regular_file(path: Path) -> None:
        if path.is_dir():
            raise IsADirectoryError(path)
        if path.exists() and not path.is_file():
            raise ValueError("file tools accept regular files only")

    def list_files(arguments: dict) -> dict:
        path = resolve(arguments.get("path", "."))
        entries = []
        used = 0
        truncated = False
        with os.scandir(path) as listing:
            for entry in listing:
                kind = "symlink" if entry.is_symlink() else "directory" if entry.is_dir(follow_symlinks=False) else "file"
                item = {"path": relative(path / entry.name), "type": kind}
                size = len(json.dumps(item, ensure_ascii=False))
                if used + size > max_output_chars:
                    truncated = True
                    break
                entries.append(item)
                used += size
        return {"path": relative(path), "entries": sorted(entries, key=lambda item: item["path"]), "truncated": truncated}

    def read_file(arguments: dict) -> dict:
        path = resolve(arguments["path"])
        check_regular_file(path)
        with path.open("r", encoding="utf-8", errors="replace") as stream:
            content = stream.read(max_output_chars + 1)
        return {"path": relative(path), "content": content[:max_output_chars], "truncated": len(content) > max_output_chars}

    def write_file(arguments: dict) -> dict:
        path = resolve(arguments["path"])
        check_regular_file(path)
        content = arguments["content"].encode("utf-8")
        if path.exists() and not arguments.get("overwrite", False):
            same = path.stat().st_size == len(content)
            if same:
                with path.open("rb") as existing:
                    for offset in range(0, len(content), 65536):
                        if existing.read(65536) != content[offset:offset + 65536]:
                            same = False
                            break
            if not same:
                raise FileExistsError("file already has different content; set overwrite=true to replace it")
            return {"path": relative(path), "written": False, "size_bytes": len(content)}
        path.parent.mkdir(parents=True, exist_ok=True)
        path = resolve(arguments["path"])
        check_regular_file(path)
        mode = "wb" if arguments.get("overwrite", False) else "xb"
        with path.open(mode) as stream:
            stream.write(content)
        return {"path": relative(path), "written": True, "size_bytes": len(content)}

    path_parameter = {"type": "string", "minLength": 1}
    tools = [
        Tool("list_files", "List entries in a workspace directory.", _object({"path": path_parameter}), list_files),
        Tool("read_file", "Read a workspace text file; long content is truncated.", _object({"path": path_parameter}, ("path",)), read_file),
        Tool("write_file", "Write a workspace UTF-8 file. Replacing different content requires overwrite=true.", _object({"path": path_parameter, "content": {"type": "string"}, "overwrite": {"type": "boolean"}}, ("path", "content")), write_file),
    ]
    if allow_shell:
        tools.append(Tool(
            "run_command", "Run an executable argv in the workspace with a timeout and bounded output; host permissions apply.",
            _object({
                "command": {"type": "array", "items": {"type": "string", "minLength": 1}, "minItems": 1},
                "timeout": {"type": "number", "exclusiveMinimum": 0, "maximum": float(command_timeout)},
            }, ("command",)),
            lambda arguments: _run_command(arguments["command"], root, float(arguments.get("timeout", command_timeout)), max_output_chars),
        ))
    return tools
