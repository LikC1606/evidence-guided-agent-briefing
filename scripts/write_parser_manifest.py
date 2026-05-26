#!/usr/bin/env python3
"""Write a machine-readable manifest for parsed document outputs."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

TEXT_SUFFIXES = {".md", ".mmd", ".txt"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}


def command_version(command: str) -> str | None:
    executable = shutil.which(command)
    if not executable:
        return None
    try:
        result = subprocess.run(
            [executable, "--version"],
            check=False,
            capture_output=True,
            text=True,
            timeout=15,
        )
    except Exception:
        return None
    output = (result.stdout or result.stderr).strip().splitlines()
    return output[0] if output else None


def first_file(root: Path, suffixes: set[str]) -> str | None:
    files = sorted(
        path for path in root.rglob("*") if path.is_file() and path.suffix.lower() in suffixes
    )
    if not files:
        return None
    return str(files[0].relative_to(root.parent))


def summarize_parser(parsed_doc_dir: Path, parser: str) -> dict:
    parser_dir = parsed_doc_dir / parser
    if not parser_dir.is_dir():
        return {"present": False}

    files = [path for path in parser_dir.rglob("*") if path.is_file()]
    return {
        "present": True,
        "dir": parser,
        "file_count": len(files),
        "markdown_count": sum(path.suffix.lower() in TEXT_SUFFIXES for path in files),
        "json_count": sum(path.suffix.lower() == ".json" for path in files),
        "image_count": sum(path.suffix.lower() in IMAGE_SUFFIXES for path in files),
        "pdf_count": sum(path.suffix.lower() == ".pdf" for path in files),
        "primary_text": first_file(parser_dir, TEXT_SUFFIXES),
    }


def main() -> int:
    if len(sys.argv) != 5:
        print(
            "Usage: write_parser_manifest.py <parsed_doc_dir> <input_path> <requested_parser> <compare_mode>",
            file=sys.stderr,
        )
        return 2

    parsed_doc_dir = Path(sys.argv[1]).resolve()
    input_path = Path(sys.argv[2]).resolve()
    requested_parser = sys.argv[3]
    compare_mode = sys.argv[4]

    if not parsed_doc_dir.is_dir():
        print(f"Error: parsed_doc_dir does not exist: {parsed_doc_dir}", file=sys.stderr)
        return 1

    parsers = {
        "mineru": summarize_parser(parsed_doc_dir, "mineru"),
        "docling": summarize_parser(parsed_doc_dir, "docling"),
    }

    comparison_path = parsed_doc_dir / "parser_comparison.md"
    manifest = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "input_path": str(input_path),
        "parsed_doc_dir": str(parsed_doc_dir),
        "requested_parser": requested_parser,
        "compare_mode": compare_mode,
        "comparison": str(comparison_path) if comparison_path.is_file() else None,
        "parsers": parsers,
        "versions": {
            "mineru": command_version("mineru"),
            "docling": command_version("docling"),
        },
    }

    output_path = parsed_doc_dir / "parser_manifest.json"
    output_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    print(f"Wrote parser manifest: {output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
