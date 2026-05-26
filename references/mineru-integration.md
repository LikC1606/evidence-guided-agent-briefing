# MinerU Integration

Use this reference when `evidence-guided-agent-briefing` has access to local full-text documents and needs a better parsing layer before deep reading.

## Purpose

MinerU fits this skill as a document parsing layer, not as a literature discovery engine.

Use it to convert local source documents such as:

- `PDF`
- `DOCX`
- `PPTX`
- `XLSX`
- images of scanned pages

into machine-readable outputs that are easier to inspect, quote, and turn into `paper_notes/`.

## Where it fits in the workflow

Recommended order:

1. retrieve and shortlist papers first
2. obtain local full-text files for retained papers when possible
3. parse those files with MinerU
4. read the parsed output alongside the source document
5. write verified `paper_notes/<paper_id>.md`

Do not use MinerU as a substitute for search, triage, or evidence verification.

## Recommended artifact layout

For task slug `<task_slug>`:

- `literature/task-bootstrap/<task_slug>/source_docs/`
- `literature/task-bootstrap/<task_slug>/parsed_docs/<doc_id>/`

Suggested convention:

- put original files under `source_docs/`
- keep one subdirectory per parsed document under `parsed_docs/`
- keep `paper_notes/` as the human-authored distilled layer

Example:

```text
literature/task-bootstrap/<task_slug>/
  source_docs/
    conva-2025.pdf
    appendix-conva-2025.pdf
  parsed_docs/
    conva-2025/
      mineru/
        ...
    appendix-conva-2025/
      mineru/
        ...
  paper_notes/
    conva-2025.md
```

## Minimal CLI usage

Install MinerU in Python 3.10-3.13 first; the Python 3.8 default environment in this workspace is too old for current MinerU releases.

If MinerU is installed locally, the simplest path is:

```text
mineru -p <input_path> -o <output_path>
```

For CPU-first environments:

```text
mineru -p <input_path> -o <output_path> -b pipeline
```

If the CLI is not on `PATH`, set `MINERU_BIN=/path/to/mineru` before calling the wrapper. The wrapper also accepts the legacy `magic-pdf` command when available. The wrapper defaults to `MINERU_MODEL_SOURCE=modelscope`; override it if you prefer Hugging Face.

Optional controls:

```bash
MINERU_BACKEND=pipeline MINERU_METHOD=auto scripts/run_mineru_parse.sh <input_path> <output_path>
```

Equivalent positional form:

```bash
scripts/run_mineru_parse.sh <input_path> <output_path> pipeline auto
```

## Wrapper script

This repository includes a small helper:

- `scripts/run_mineru_parse.sh`
- `scripts/generate_paper_note_draft.sh`

Use it to standardize parsing into the expected task artifact layout.

Example:

```text
scripts/run_mineru_parse.sh \
  literature/task-bootstrap/<task_slug>/source_docs/conva-2025.pdf \
  literature/task-bootstrap/<task_slug>/parsed_docs/conva-2025/mineru
```

Then generate a draft note:

```text
scripts/generate_paper_note_draft.sh \
  conva-2025 \
  literature/task-bootstrap/<task_slug>/parsed_docs/conva-2025/mineru \
  literature/task-bootstrap/<task_slug>/paper_notes \
  "<citation or URL>"
```

## Reading discipline

Parsed output is an acceleration layer.

Treat it as useful for:

- locating sections quickly
- recovering tables and formulas
- extracting benchmark setup details
- scanning appendices and ablations

Still verify critical claims against the original document, especially when:

- layout is complex
- tables are dense
- formulas are central to the claim
- reading order might affect interpretation

## Recommended note-taking pattern

For each retained paper:

1. read title and abstract first
2. inspect parsed sections for method, experiments, and limitations
3. open the original document when evidence is ambiguous
4. write `paper_notes/<paper_id>.md` from verified evidence

Do not copy long parsed passages into notes.
Summarize and verify instead.
