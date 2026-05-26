# Docling Integration

Use this reference when `evidence-guided-agent-briefing` has local full-text documents that are better handled by a broad-format parser or when MinerU needs a fallback / cross-check parser.

## Purpose

Docling is the broad-format document parsing backend in this skill.

Use it for:

- `HTML`, `Markdown`, `AsciiDoc`, `LaTeX`
- `CSV`, `XML`, `JATS`, `XBRL`
- ordinary `DOCX`, `PPTX`, `XLSX`
- audio / video / WebVTT transcription workflows
- fallback parsing when MinerU fails
- cross-checking important retained papers with a second parser

Do not use Docling as a substitute for literature search, triage, or evidence verification.

## Recommended routing

- Scientific PDF with formulas, dense tables, multi-column layout, or scanned pages: prefer `mineru`.
- Broad-format documents and structured sources: prefer `docling`.
- Important retained paper where parsing quality matters: use `both`.
- Unknown input: use `auto` and inspect the selected parser.

## CLI wrapper

This repository includes:

- `scripts/run_docling_parse.sh`
- `scripts/parse_retained_doc.sh`

Minimal usage:

```bash
scripts/run_docling_parse.sh <input_path> <output_dir>
```

Unified parser usage:

```bash
scripts/parse_retained_doc.sh <input_path> <output_dir> auto
scripts/parse_retained_doc.sh <input_path> <output_dir> docling
scripts/parse_retained_doc.sh <input_path> <output_dir> both
```

Docling defaults:

- formats: `md,json`
- pipeline: `standard`
- table mode: `accurate`
- OCR: `auto`
- HF endpoint: `https://hf-mirror.com` unless `HF_ENDPOINT` is already set

Environment overrides:

```bash
DOCLING_FORMATS=md,json,html DOCLING_PIPELINE=standard DOCLING_TABLE_MODE=accurate HF_ENDPOINT=https://hf-mirror.com scripts/run_docling_parse.sh <input_path> <output_dir>
```

## Artifact layout

For paper id `<paper_id>`:

```text
parsed_docs/<paper_id>/docling/
  <doc>.md
  <doc>.json
```

When using the unified parser, Docling outputs live beside MinerU outputs:

```text
parsed_docs/<paper_id>/
  mineru/
  docling/
```

## Reading discipline

Treat Docling output as a navigation and extraction aid.
Verify critical claims against the source document, especially for:

- dense tables
- formulas
- multi-column reading order
- scanned pages
- parser disagreements between MinerU and Docling

## OpenCV note

On this workspace, Docling initially installed GUI-linked `opencv-python`, which failed with `libGL.so.1` missing. Use `opencv-python-headless` in `.venv-docling`:

```bash
uv pip uninstall opencv-python || true
uv pip install opencv-python-headless
```

## Comparison helper

When both parsers are run through `scripts/parse_retained_doc.sh`, `parser_comparison.md` is generated automatically. To refresh or inspect an existing parsed directory, run:

```bash
scripts/compare_parser_outputs.sh <parsed_doc_dir>
```

Use the comparison to decide whether MinerU or Docling should be the primary parsed text for `paper_notes/`.

## Parser manifest

Every unified parse run writes:

```text
parsed_docs/<paper_id>/parser_manifest.json
```

The manifest records requested parser, comparison mode, detected parser outputs, primary parsed text candidates, and parser CLI versions. Downstream UI and agents should prefer this manifest over re-scanning directories.
