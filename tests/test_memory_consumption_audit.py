#!/usr/bin/env python3

"""Tests for the host-side memory-consumption audit (task book 4.5 host check).

The audit must return ``unverified`` when only a file was written (file-exists is
not a later read) and ``consumed`` when the agent's recorded tool calls include a
read of ``memory_context.md`` after a version was delivered. It must not treat
writes/patches of the file as consumption.
"""

from __future__ import annotations

import json
from pathlib import Path

from scripts.memory_consumption_audit import (
    audit_run,
    command_reads_memory,
    delivered_versions,
    write_delivery_trace,
)


def _write_updates(run_dir: Path) -> Path:
    path = run_dir / "memory_state" / "memory_updates.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "\n".join(
            json.dumps(row)
            for row in [
                {
                    "feedback_event_id": 1,
                    "memory_version_before": "none",
                    "memory_version_after": 1,
                    "memory_update_status": "ok",
                    "memory_context_emitted": "memory_v0",
                    "next_proposal_input_memory_version": 1,
                },
                {
                    "feedback_event_id": 2,
                    "memory_version_before": 1,
                    "memory_version_after": 2,
                    "memory_update_status": "ok",
                    "memory_context_emitted": "memory_v1",
                    "next_proposal_input_memory_version": 2,
                },
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    return path


def _write_history(run_dir: Path, *, commands: list[str]) -> Path:
    events_dir = run_dir / "deepscientist_home" / "quests" / "q1" / ".ds" / "codex_history" / "run-1"
    events_dir.mkdir(parents=True, exist_ok=True)
    path = events_dir / "events.jsonl"
    rows = []
    for i, cmd in enumerate(commands):
        rows.append(
            {
                "timestamp": f"2026-09-18T{i:02d}:00:00+00:00",
                "event": {
                    "type": "item.completed",
                    "item": {
                        "type": "mcp_tool_call",
                        "server": "bash_exec",
                        "tool": "bash_exec",
                        "arguments": {"command": cmd},
                    },
                },
            }
        )
    path.write_text(
        "\n".join(json.dumps(r) for r in rows) + "\n",
        encoding="utf-8",
    )
    return path


def test_no_memory_read_is_unverified(tmp_path: Path) -> None:
    """Writing memory but never reading it must stay ``unverified`` (T17)."""
    _write_updates(tmp_path)
    _write_history(
        tmp_path,
        commands=[
            "cat benchmark/egab_input/egab_brief.md",
            "cat benchmark/evaluate.py",
            "for f in benchmark/candidate.json; do cat $f; done",
        ],
    )
    verdict = audit_run(run_dir=tmp_path)
    assert verdict["verdict"] == "unverified"
    assert verdict["consumed_versions"] == []
    assert verdict["delivered_version_count"] == 2


def test_read_of_memory_file_is_consumed(tmp_path: Path) -> None:
    """A later agent read of memory_context.md makes the run consumed."""
    _write_updates(tmp_path)
    _write_history(
        tmp_path,
        commands=[
            "cat benchmark/egab_input/egab_brief.md",
            "cat benchmark/egab_input/memory_context.md",
            "head -40 benchmark/egab_input/memory_context.md",
        ],
    )
    verdict = audit_run(run_dir=tmp_path)
    assert verdict["verdict"] == "consumed"
    assert "1" in verdict["consumed_versions"]
    assert "2" in verdict["consumed_versions"]
    assert len(verdict["memory_read_tool_calls"]) == 2


def test_write_patch_is_not_a_read(tmp_path: Path) -> None:
    """apply_patch / redirection on the memory file is a write, not consumption."""
    _write_updates(tmp_path)
    _write_history(
        tmp_path,
        commands=[
            "apply_patch <<'PATCH' will overwrite egab_input/memory_context.md PATCH",
            "printf 'x' > egab_input/memory_context.md",
            "cp memory_context.md backup.md",
            "rm memory_context.md",
        ],
    )
    verdict = audit_run(run_dir=tmp_path)
    assert verdict["verdict"] == "unverified"


def test_command_reads_memory_detection() -> None:
    assert command_reads_memory("cat egab_input/memory_context.md")
    assert command_reads_memory("head benchmark/egab_input/memory_context.md")
    assert not command_reads_memory("cat egab_input/egab_brief.md")
    assert not command_reads_memory("apply_patch on memory_context.md")
    assert not command_reads_memory("rm memory_context.md")


def test_delivered_versions_skips_rejected(tmp_path: Path) -> None:
    updates = _write_updates(tmp_path)
    updates.write_text(
        updates.read_text(encoding="utf-8")
        + json.dumps(
            {
                "feedback_event_id": 3,
                "memory_version_after": "none",
                "memory_update_status": "rejected",
                "memory_context_emitted": "",
                "errors": ["bad patch"],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    versions = delivered_versions(tmp_path)
    assert all(v["memory_version_after"] != "none" for v in versions)


def test_delivery_trace_written(tmp_path: Path) -> None:
    _write_updates(tmp_path)
    _write_history(tmp_path, commands=["cat benchmark/egab_input/memory_context.md"])
    verdict = audit_run(run_dir=tmp_path)
    trace = write_delivery_trace(tmp_path, verdict)
    assert trace.is_file()
    lines = [json.loads(l) for l in trace.read_text(encoding="utf-8").splitlines() if l.strip()]
    assert lines
    for row in lines:
        assert "host_consumption_evidence" in row
        assert "next_proposal_input_memory_version" in row
