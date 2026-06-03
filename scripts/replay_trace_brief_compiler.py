#!/usr/bin/env python3
"""Replay the current memo-to-brief compiler on internal trace JSONL records."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import evaluate_internal_trace_quality as trace_quality


REPLAY_VERSION = "egab.compiler_replay.v1"
ROOT = Path(__file__).resolve().parents[1]
COMPILER = ROOT / "scripts" / "compile_reviewed_memo_to_brief.py"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--traces-jsonl", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--pass-threshold", type=float, default=1.0)
    return parser.parse_args()


def safe_trace_id(trace_id: object) -> str:
    value = str(trace_id or "trace").strip().replace("/", "__")
    return "".join(char if char.isalnum() or char in {"-", "_", "."} else "_" for char in value) or "trace"


def read_traces(path: Path) -> list[dict[str, Any]]:
    return trace_quality.read_traces(path)


def write_json(path: Path, payload: Any) -> None:
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def prepare_task_dir(row: dict[str, Any], task_dir: Path) -> None:
    texts = row.get("texts") if isinstance(row.get("texts"), dict) else {}
    task_dir.mkdir(parents=True, exist_ok=True)
    (task_dir / "memo_for_review.md").write_text(str(texts.get("memo_for_review", "")), encoding="utf-8")
    (task_dir / "reviewed_memo_v2.md").write_text(str(texts.get("reviewed_memo", "")), encoding="utf-8")
    trace_dir = Path(str(row.get("trace_dir", "")))
    task_context = trace_dir / "task_context.json"
    if task_context.is_file():
        shutil.copy2(task_context, task_dir / "task_context.json")
    else:
        write_json(task_dir / "task_context.json", {"task_objective": "Replay internal trace with current compiler."})
    registry = trace_dir / "evidence_registry.json"
    if registry.is_file():
        shutil.copy2(registry, task_dir / "evidence_registry.json")
    else:
        write_json(task_dir / "evidence_registry.json", [])


def compile_task(task_dir: Path) -> None:
    result = subprocess.run(
        [sys.executable, str(COMPILER), str(task_dir), "--overwrite"],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr or result.stdout or f"compiler failed for {task_dir}")


def replay_record(row: dict[str, Any], output_dir: Path, pass_threshold: float) -> tuple[dict[str, Any], dict[str, Any]]:
    trace_id = safe_trace_id(row.get("trace_id"))
    task_dir = output_dir / "compiled" / trace_id
    prepare_task_dir(row, task_dir)
    before = trace_quality.score_trace(row, pass_threshold)
    compile_task(task_dir)
    after_row = {
        **row,
        "trace_id": trace_id,
        "trace_dir": str(task_dir.resolve()),
        "texts": {
            **(row.get("texts") if isinstance(row.get("texts"), dict) else {}),
            "agent_brief": (task_dir / "agent_brief.md").read_text(encoding="utf-8"),
            "reviewed_memo": (task_dir / "reviewed_memo_v2.md").read_text(encoding="utf-8"),
        },
    }
    after = trace_quality.score_trace(after_row, pass_threshold)
    return (
        after_row,
        {
            "trace_id": trace_id,
            "before_score": before["score"],
            "after_score": after["score"],
            "before_passed": before["passed"],
            "after_passed": after["passed"],
            "before_missing_checks": before["missing_checks"],
            "after_missing_checks": after["missing_checks"],
            "compiled_task_dir": str(task_dir.resolve()),
        },
    )


def write_outputs(traces_jsonl: Path, output_dir: Path, pass_threshold: float) -> dict[str, Any]:
    rows = read_traces(traces_jsonl)
    output_dir.mkdir(parents=True, exist_ok=True)
    replayed_rows: list[dict[str, Any]] = []
    replay_rows: list[dict[str, Any]] = []
    for row in rows:
        replayed, replay = replay_record(row, output_dir, pass_threshold)
        replayed_rows.append(replayed)
        replay_rows.append(replay)
    replayed_jsonl = output_dir / "replayed_internal_traces.jsonl"
    with replayed_jsonl.open("w", encoding="utf-8") as handle:
        for row in replayed_rows:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    before_scored = [trace_quality.score_trace(row, pass_threshold) for row in rows]
    after_scored = [trace_quality.score_trace(row, pass_threshold) for row in replayed_rows]
    before_pass_count = sum(1 for row in before_scored if row["passed"])
    after_pass_count = sum(1 for row in after_scored if row["passed"])
    report = {
        "contract_version": REPLAY_VERSION,
        "status": "ok",
        "traces_jsonl": str(traces_jsonl.resolve()),
        "replayed_traces_jsonl": str(replayed_jsonl.resolve()),
        "trace_count": len(rows),
        "before_pass_count": before_pass_count,
        "after_pass_count": after_pass_count,
        "pass_delta": after_pass_count - before_pass_count,
        "traces": replay_rows,
    }
    report_json = output_dir / "compiler_replay_report.json"
    report_md = output_dir / "compiler_replay_report.md"
    report_json.write_text(json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    write_markdown(report_md, report)
    return {
        "status": "ok",
        "trace_count": len(rows),
        "before_pass_count": before_pass_count,
        "after_pass_count": after_pass_count,
        "pass_delta": after_pass_count - before_pass_count,
        "compiler_replay_report": str(report_json.resolve()),
        "replayed_traces_jsonl": str(replayed_jsonl.resolve()),
    }


def write_markdown(path: Path, report: dict[str, Any]) -> None:
    lines = [
        "# Compiler Replay Report",
        "",
        f"- Trace count: {report['trace_count']}",
        f"- Before pass count: {report['before_pass_count']}",
        f"- After pass count: {report['after_pass_count']}",
        f"- Pass delta: {report['pass_delta']}",
        "",
        "| trace | before | after | before missing | after missing |",
        "|---|---:|---:|---|---|",
    ]
    for row in report["traces"]:
        lines.append(
            "| {trace_id} | {before:.4f} | {after:.4f} | {before_missing} | {after_missing} |".format(
                trace_id=row["trace_id"],
                before=float(row["before_score"]),
                after=float(row["after_score"]),
                before_missing=", ".join(row["before_missing_checks"]),
                after_missing=", ".join(row["after_missing_checks"]),
            )
        )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    args = parse_args()
    payload = write_outputs(args.traces_jsonl.expanduser(), args.output_dir.expanduser(), args.pass_threshold)
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
