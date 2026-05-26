# MinerU Demo

This file shows the minimal path from a retained paper PDF to `paper_notes/`.

## 1. Prepare task directories

Example task slug:

```text
demo-task
```

Initialize the task layout from the repository root:

```bash
scripts/init_task_bootstrap.sh demo-task
```

## 2. Add a retained paper file

Put a local full-text file under:

```text
literature/task-bootstrap/demo-task/source_docs/example-paper.pdf
```

## 3. Parse it with MinerU

Make sure MinerU is installed in Python 3.10-3.13 and `mineru --help` works before this step. If the executable is not on `PATH`, prefix the wrapper call with `MINERU_BIN=/path/to/mineru`. The wrapper defaults to `MINERU_MODEL_SOURCE=modelscope`, `pipeline`, and `auto`.

From the repository root:

```bash
scripts/run_mineru_parse.sh \
  literature/task-bootstrap/demo-task/source_docs/example-paper.pdf \
  literature/task-bootstrap/demo-task/parsed_docs/example-paper/mineru
```

Or use the one-shot helper:

```bash
scripts/bootstrap_retained_paper.sh \
  demo-task \
  example-paper \
  literature/task-bootstrap/demo-task/source_docs/example-paper.pdf \
  "https://example.com/example-paper"
```

If you want to force another backend:

```bash
scripts/run_mineru_parse.sh \
  literature/task-bootstrap/demo-task/source_docs/example-paper.pdf \
  literature/task-bootstrap/demo-task/parsed_docs/example-paper/mineru \
  pipeline
```

## 4. Inspect the parsed result

Use the parsed output to inspect:

- title and section structure
- method details
- experiment setup
- tables and ablations
- appendix evidence

Still open the original paper if:

- a result table looks suspicious
- formula structure matters
- reading order appears broken
- a claim will directly affect baseline choice

## 5. Write the note

You can generate a first draft skeleton:

```bash
scripts/generate_paper_note_draft.sh \
  example-paper \
  literature/task-bootstrap/demo-task/parsed_docs/example-paper/mineru \
  literature/task-bootstrap/demo-task/paper_notes \
  "https://example.com/example-paper"
```

Then revise the generated note after verification.

If you used `bootstrap_retained_paper.sh`, this draft is already created for you.

The generated draft now also tries to include conservative candidate excerpts for sections like:

- abstract
- method
- experiments
- limitations

Treat those excerpts as navigation aids only, not verified evidence.

The resulting file will be:

```text
literature/task-bootstrap/demo-task/paper_notes/example-paper.md
```

## 6. What this demo is for

This demo is not a benchmark.
It is only a smoke-test path to confirm:

- MinerU is installed
- the wrapper script works
- parsed outputs land in the expected task layout
- `paper_notes/` drafts can now be generated from structured evidence

## 7. Troubleshooting from a real smoke test

In a real run on `attention.pdf`, MinerU started correctly but the `pipeline` backend needed extra runtime dependencies beyond `pip install mineru`.

Observed fixes in sequence:

```bash
pip install --index-url https://download.pytorch.org/whl/cpu torch torchvision
pip install transformers shapely
pip uninstall -y opencv-python
pip install opencv-python-headless
```

This resolved several concrete failures:

- missing `torch`
- missing `torchvision`
- missing `transformers`
- `libGL.so.1` failure caused by GUI-linked OpenCV

If your run still fails, inspect the exact import error and treat it as a runtime closure issue, not as a failure of the repository scripts themselves.
