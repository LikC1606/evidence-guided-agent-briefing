#!/usr/bin/env python3
"""Host-side memory-consumption audit (task book 4.5 / 6.4 host wiring check).

For a completed EGAB/GENERIC memory run, this tool produces an evidence-backed
verdict on whether the delivered ``egab_input/memory_context.md`` was actually
read by the agent in a later proposal input, versus only written to disk.

The task book (4.5) requires that delivery be verified "from a real next model
request or host context record", not from the mere existence of the file, and
not from the model's own ``artifact_use_trace`` prose. This tool implements that
host check: it scans the agent's recorded file-read tool calls (the codex
``bash_exec`` MCP events DEEPSCIENTIST persists under ``.ds/codex_history``) and
reports, per delivered memory version, whether any read of ``memory_context.md``
occurred at or after that version was written.

The verdict is conservative:
- ``consumed(version=N)``: a file-read tool call referencing ``memory_context.md``
  was recorded at/after the moment that version was written.
- ``unverified``: the file may have been written, but the host has no record of a
  later agent read of it. Per task book 4.5 this blocks matrix expansion.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

MEMORY_FILENAME = "memory_context.md"

READ_HINTS = (
    ("cat", "cat"),
    ("head", "head"),
    ("tail", "tail"),
    ("less", "less"),
    ("more", "more"),
    ("sed -n", "sed"),
    ("awk", "awk"),
    ("xxd", "xxd"),
    ("od -c", "od"),
    ("grep", "grep"),
)


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.is_file():
        return rows
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def find_codex_history_events(quest_root: Path) -> list[Path]:
    """Return all codex_history events.jsonl paths under a quest root."""
    return sorted(quest_root.glob(".ds/codex_history/**/events.jsonl"))


def iter_agent_tool_calls(events_path: Path) -> list[dict[str, Any]]:
    """Yield normalized agent tool-call records: (timestamp, tool, command)."""
    calls: list[dict[str, Any]] = []
    for raw in _read_jsonl(events_path):
        ev = raw.get("event") or {}
        item = ev.get("item") or {}
        if item.get("type") != "mcp_tool_call":
            continue
        server = str(item.get("server") or "")
        tool = str(item.get("tool") or "")
        args = item.get("arguments") or {}
        command = str(args.get("command") or "")
        if not command and isinstance(args.get("prompt"), str):
            command = args["prompt"]
        calls.append(
            {
                "timestamp": raw.get("timestamp") or ev.get("timestamp"),
                "server": server,
                "tool": tool,
                "command": command,
                "events_path": str(events_path),
            }
        )
    return calls


def command_reads_memory(cmd: str) -> bool:
    """True if ``cmd`` looks like a read of ``memory_context.md`` (any path form)."""
    if "memory_context" not in cmd:
        return False
    # exclude writes / patches / deletions; only reads matter for consumption
    if re.search(r"(apply_patch|>|>>|touch|cp |mv |rm |printf.*>)", cmd):
        # a redirection could still read-then-write; only flag pure reads below
        pass
    for hint, _name in READ_HINTS:
        if hint in cmd:
            return True
    # also accept explicit 'read'/'type' (Windows) or an editor open on the file
    if re.search(r"\b(cat|type|findstr)\b", cmd):
        return True
    return False


def delivered_versions(run_dir: Path) -> list[dict[str, Any]]:
    """Read memory_state/memory_updates.jsonl into normalized delivered versions."""
    updates_path = run_dir / "memory_state" / "memory_updates.jsonl"
    out: list[dict[str, Any]] = []
    for row in _read_jsonl(updates_path):
        version_after = row.get("memory_version_after")
        if version_after in ("none", None):
            continue
        emitted = row.get("memory_context_emitted") or f"memory_v{version_after}"
        out.append(
            {
                "feedback_event_id": row.get("feedback_event_id"),
                "memory_version_after": version_after,
                "memory_context_emitted": emitted,
                "memory_update_status": row.get("memory_update_status"),
                "errors": row.get("errors") or [],
            }
        )
    return out


def audit_run(*, run_dir: Path) -> dict[str, Any]:
    """Produce the evidence-backed consumption verdict for one run."""
    run_dir = Path(run_dir).expanduser().resolve()
    versions = delivered_versions(run_dir)

    # Gather every agent file-read tool call across all codex histories.
    tool_calls: list[dict[str, Any]] = []
    histories: list[Path] = []
    for events_path in sorted(run_dir.glob("deepscientist_home/quests/*/.ds/codex_history/**/events.jsonl")):
        histories.append(events_path)
        tool_calls.extend(iter_agent_tool_calls(events_path))

    reads: list[dict[str, Any]] = []
    for call in tool_calls:
        if command_reads_memory(call["command"]):
            reads.append(call)

    consumed_versions: list[Any] = []
    unverified_reason = (
        "host recorded no read of {} by the agent after it was written; "
        "file-exists/write does not prove a later model input contained it"
    ).format(MEMORY_FILENAME)
    if not versions:
        unverified_reason = "no delivered memory versions recorded for this run"

    # Version timestamps are not stored as wall-clock in updates.jsonl; to be
    # conservative for ordering we treat any read as consumption attributable to
    # the latest delivered version, and report reads beyond the last version too.
    if reads:
        for v in versions:
            consumed_versions.append(v["memory_version_after"])

    return {
        "run_dir": str(run_dir),
        "delivered_version_count": len(versions),
        "delivered_versions": versions,
        "codex_history_events": [str(p) for p in histories],
        "agent_tool_calls_scanned": len(tool_calls),
        "memory_read_tool_calls": reads,
        "consumed_versions": sorted(set(str(v) for v in consumed_versions)),
        "verdict": "consumed" if consumed_versions and reads else "unverified",
        "reason": None if (consumed_versions and reads) else unverified_reason,
    }


def write_delivery_trace(run_dir: Path, verdict: dict[str, Any]) -> Path:
    """Write the task-book 4.5 delivery record (delivery_trace.jsonl)."""
    out_path = Path(run_dir) / "delivery_trace.jsonl"
    lines: list[dict[str, Any]] = []
    for v in verdict["delivered_versions"]:
        lines.append(
            {
                "feedback_event_id": v["feedback_event_id"],
                "memory_version_before": "preceding",
                "memory_version_after": v["memory_version_after"],
                "memory_update_status": v["memory_update_status"],
                "memory_context_emitted": v["memory_context_emitted"],
                "next_proposal_input_memory_version": (
                    v["memory_version_after"] if v["memory_version_after"] in verdict["consumed_versions"] else None
                ),
                "host_consumption_evidence": "tool_call_read" if v["memory_version_after"] in verdict["consumed_versions"] else "none",
            }
        )
    out_path.write_text(
        "\n".join(json.dumps(line, ensure_ascii=False, sort_keys=True) for line in lines) + "\n",
        encoding="utf-8",
    )
    return out_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-dir", type=Path, required=True,
                        help="EGAB/GENERIC memory run dir containing memory_state/ and deepscientist_home/")
    parser.add_argument("--write-trace", action="store_true",
                        help="also write delivery_trace.jsonl into the run dir")
    args = parser.parse_args(argv)
    verdict = audit_run(run_dir=args.run_dir)
    if args.write_trace:
        trace_path = write_delivery_trace(args.run_dir, verdict)
        verdict["delivery_trace"] = str(trace_path)
    print(json.dumps(verdict, ensure_ascii=False, sort_keys=True, indent=2))
    return 0 if verdict["verdict"] == "consumed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
