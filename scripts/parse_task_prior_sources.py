#!/usr/bin/env python3
"""Parse acquired task-prior source snapshots without executing their content."""

from __future__ import annotations

import hashlib
from html.parser import HTMLParser
from pathlib import Path

from scripts.task_prior_contracts import atomic_write_json


_LIGATURE_TRANSLATION = str.maketrans(
    {
        "\ufb00": "ff",
        "\ufb01": "fi",
        "\ufb02": "fl",
        "\ufb03": "ffi",
        "\ufb04": "ffl",
        "\ufb05": "st",
        "\ufb06": "st",
    }
)


def _normalize_extracted_text(text: str) -> str:
    return text.translate(_LIGATURE_TRANSLATION)


class _MarkdownHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._tag = ""
        self._parts: list[str] = []
        self.lines: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"h1", "h2", "h3", "h4", "h5", "h6", "p", "li", "pre"}:
            self._tag = tag
            self._parts = []

    def handle_data(self, data: str) -> None:
        if self._tag:
            self._parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag != self._tag:
            return
        text = " ".join(" ".join(self._parts).split())
        if text:
            if tag.startswith("h"):
                self.lines.append(f"{'#' * int(tag[1])} {text}")
            elif tag == "li":
                self.lines.append(f"- {text}")
            else:
                self.lines.append(text)
        self._tag = ""
        self._parts = []


def _parse_html(path: Path) -> str:
    parser = _MarkdownHTMLParser()
    parser.feed(path.read_text(encoding="utf-8", errors="replace"))
    return "\n\n".join(parser.lines).rstrip() + "\n"


def _parse_pdf(path: Path) -> str:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    sections: list[str] = []
    for index, page in enumerate(reader.pages, start=1):
        text = _normalize_extracted_text(page.extract_text() or "").strip()
        sections.append(f"<!-- page: {index} -->\n{text}")
    return "\n\n".join(sections).rstrip() + "\n"


def _repository_inventory(repo_root: Path) -> dict[str, object]:
    files: list[dict[str, object]] = []
    for path in sorted(
        (item for item in repo_root.rglob("*") if item.is_file() and ".git" not in item.parts),
        key=lambda item: item.relative_to(repo_root).as_posix(),
    ):
        content = path.read_bytes()
        files.append(
            {
                "path": path.relative_to(repo_root).as_posix(),
                "bytes": len(content),
                "sha256": hashlib.sha256(content).hexdigest(),
            }
        )
    return {"contract_version": "egab.task_prior_repo_inventory.v1", "files": files}


def parse_sources(
    task_prior_root: Path,
    source_records: list[dict[str, object]],
) -> list[dict[str, object]]:
    parsed_records: list[dict[str, object]] = []
    for original in source_records:
        record = dict(original)
        source_root = task_prior_root / "sources" / str(record["source_id"])
        if record.get("status") != "retained":
            parsed_records.append(record)
            continue
        try:
            kind = record.get("acquisition_kind")
            if kind == "page":
                (source_root / "parsed.md").write_text(
                    _parse_html(source_root / "page.html"), encoding="utf-8"
                )
                record["parsed_artifact"] = "parsed.md"
            elif kind == "paper":
                (source_root / "parsed.md").write_text(
                    _parse_pdf(source_root / "paper.pdf"), encoding="utf-8"
                )
                record["parsed_artifact"] = "parsed.md"
            elif kind == "repository":
                atomic_write_json(
                    source_root / "repo_inventory.json",
                    _repository_inventory(source_root / "repo"),
                )
                record["parsed_artifact"] = "repo_inventory.json"
            elif kind == "metadata_only" and record.get("artifact") == "metadata.md":
                record["parsed_artifact"] = "metadata.md"
            else:
                raise ValueError(f"unsupported retained source kind: {kind}")
        except Exception as exc:
            record.update(
                {
                    "status": "parse_failed",
                    "parse_error_class": type(exc).__name__,
                    "parse_error": str(exc),
                }
            )
        atomic_write_json(source_root / "source.json", record)
        parsed_records.append(record)
    return parsed_records
