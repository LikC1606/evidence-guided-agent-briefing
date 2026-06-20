#!/usr/bin/env python3
"""Stage a leakage-clean copy of a benchmark task root."""

from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path
from typing import Any

try:
    from scripts.audit_task_root_hygiene import (
        AGENT_INSTRUCTION_FILES,
        PRIOR_ARTIFACT_FILENAMES,
        SKIP_DIRS,
        audit_task_root,
        write_json,
    )
except ModuleNotFoundError:
    from audit_task_root_hygiene import (
        AGENT_INSTRUCTION_FILES,
        PRIOR_ARTIFACT_FILENAMES,
        SKIP_DIRS,
        audit_task_root,
        write_json,
    )


CONTRACT_VERSION = "egab.clean_task_root_staging.v1"
DEFAULT_EXCLUDED_FILENAMES = {
    *PRIOR_ARTIFACT_FILENAMES,
    "agent_brief.md",
    "balanced_agent_brief.md",
    "evidence_registry.json",
    "memo_for_review.md",
    "policy_ir.json",
    "reviewed_memo_v2.md",
    "task_context_repair.json",
    "task_context_used.json",
}


def ignored_names(directory: str, names: list[str]) -> set[str]:
    ignored: set[str] = set()
    for name in names:
        lower = name.lower()
        if lower in DEFAULT_EXCLUDED_FILENAMES or lower in SKIP_DIRS:
            ignored.add(name)
    return ignored


def sanitize_agent_instruction(path: Path, removed_names: set[str]) -> dict[str, Any] | None:
    try:
        original = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    lines = original.splitlines()
    kept = renumber_ordered_lists([line for line in lines if not any(name in line.lower() for name in removed_names)])
    if kept == lines:
        return None
    note = [
        "## Clean Staging Note",
        "",
        "- Prior optimization artifacts were removed from this staged task root.",
        "- Use README, metric contract, catalog metadata, and executable code anchors as the task source.",
        "",
    ]
    if kept and kept[0].strip().lower() == "# agents":
        sanitized_lines = [kept[0], "", *note, *kept[1:]]
    else:
        sanitized_lines = [*note, *kept]
    path.write_text("\n".join(sanitized_lines).rstrip() + "\n", encoding="utf-8")
    return {
        "path": str(path),
        "removed_line_count": len(lines) - len(kept),
    }


def renumber_ordered_lists(lines: list[str]) -> list[str]:
    output: list[str] = []
    next_number = 1
    for line in lines:
        match = re.match(r"^(\s*)\d+(\.\s+.*)$", line)
        if not match:
            output.append(line)
            if line.strip():
                next_number = 1
            continue
        output.append(f"{match.group(1)}{next_number}{match.group(2)}")
        next_number += 1
    return output


def sanitize_agent_instructions(output_root: Path, removed_names: set[str]) -> list[dict[str, Any]]:
    sanitized: list[dict[str, Any]] = []
    for path in sorted(output_root.rglob("*")):
        if not path.is_file() or path.name.lower() not in AGENT_INSTRUCTION_FILES:
            continue
        result = sanitize_agent_instruction(path, removed_names)
        if result:
            sanitized.append(result)
    return sanitized


def stage_clean_task_root(source_root: Path, output_root: Path, overwrite: bool) -> dict[str, Any]:
    source = source_root.expanduser().resolve()
    output = output_root.expanduser().resolve()
    if not source.is_dir():
        raise ValueError(f"source root is not a directory: {source}")
    if output.exists():
        if not overwrite:
            raise FileExistsError(f"output root already exists: {output}")
        shutil.rmtree(output)
    removed_names = {name.lower() for name in DEFAULT_EXCLUDED_FILENAMES}
    shutil.copytree(source, output, ignore=ignored_names)
    sanitized_agent_files = sanitize_agent_instructions(output, removed_names)
    audit = audit_task_root(output)
    manifest = {
        "contract_version": CONTRACT_VERSION,
        "status": "ok" if audit["status"] == "ok" else "blocked",
        "source_root": str(source),
        "output_root": str(output),
        "removed_filename_rules": sorted(removed_names),
        "sanitized_agent_files": sanitized_agent_files,
        "hygiene_audit": audit,
        "claim_boundary": (
            "A staged clean task root only removes known prior-optimization and EGAB-generated artifacts. "
            "It does not prove that the benchmark is executable or that future outcomes are positive."
        ),
    }
    manifest_path = output.parent / f"{output.name}.staging_manifest.json"
    write_json(manifest_path, manifest)
    manifest["staging_manifest_json"] = str(manifest_path)
    return manifest


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, required=True)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--fail-on-blocked", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    payload = stage_clean_task_root(args.source_root, args.output_root, overwrite=args.overwrite)
    print(json.dumps(payload, ensure_ascii=False, sort_keys=True))
    if args.fail_on_blocked and payload["status"] != "ok":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
