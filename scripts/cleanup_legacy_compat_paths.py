#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path


LEGACY_MOVES = [
    ("literature_review_brief.md", "memo_for_review.md"),
    ("agent_brief_v2.md", "agent_brief.md"),
]


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.exists() else ""


def should_archive(task_root: Path, legacy_name: str, replacement_name: str) -> bool:
    legacy = task_root / legacy_name
    replacement = task_root / replacement_name
    return legacy.is_file() and replacement.is_file() and replacement.stat().st_size > 0


def archive_path(archive_root: Path, legacy_name: str) -> Path:
    return archive_root / legacy_name


def main() -> int:
    parser = argparse.ArgumentParser(description="Archive obsolete compatibility paths under legacy_compat/ when canonical replacements exist.")
    parser.add_argument("task_root", type=Path)
    parser.add_argument("--archive-dir", default="legacy_compat")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--overwrite", action="store_true")
    args = parser.parse_args()

    task_root = args.task_root.expanduser().resolve()
    archive_root = task_root / args.archive_dir
    moved: list[dict[str, str]] = []

    for legacy_name, replacement_name in LEGACY_MOVES:
        legacy = task_root / legacy_name
        if not should_archive(task_root, legacy_name, replacement_name):
            continue
        destination = archive_path(archive_root, legacy_name)
        if destination.exists() and not args.overwrite:
            raise SystemExit(f"Refusing to overwrite existing archive file: {destination}")
        moved.append({"from": str(legacy), "to": str(destination), "replacement": replacement_name})
        if not args.dry_run:
            archive_root.mkdir(parents=True, exist_ok=True)
            shutil.move(str(legacy), str(destination))

    manifest = {
        "generated_at": now(),
        "task_root": str(task_root),
        "archived": moved,
    }
    manifest_path = archive_root / "cleanup_manifest.json"
    if not args.dry_run:
        archive_root.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({"status": "ok", "archived_count": len(moved), "manifest": str(manifest_path)}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
