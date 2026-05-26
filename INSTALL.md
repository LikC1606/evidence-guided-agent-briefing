# Install Guide

This repository does not vendor MinerU itself.
Install MinerU and/or Docling first if you want to use the full-text parsing layer. MinerU remains the default scientific-PDF parser; Docling is the broad-format and fallback parser.

## 1. Prerequisites

- Python 3.10-3.13 environment available. MinerU does not support the Python 3.8 default environment in this workspace.
- `pip` or `uv` available
- enough disk space for first-run model downloads

## 2. Install MinerU

The current recommended installation path from the official MinerU repository is:

```bash
uv venv --python 3.11 .venv-mineru
source .venv-mineru/bin/activate
uv pip install -U "mineru[all]"
```

If you prefer installing from source:

```bash
git clone https://github.com/opendatalab/MinerU.git
cd MinerU
uv venv --python 3.11 .venv-mineru
source .venv-mineru/bin/activate
uv pip install -e ".[all]"
```


## 2.1 Install Docling

Install Docling in a separate environment so its Torch / OCR dependencies do not conflict with MinerU:

```bash
uv venv --python 3.11 .venv-docling
source .venv-docling/bin/activate
uv pip install -U docling
uv pip uninstall opencv-python || true
uv pip install opencv-python-headless
docling --version
```

The repository wrapper also detects `.venv-docling/bin/docling` automatically. The wrapper defaults `HF_ENDPOINT` to `https://hf-mirror.com` in this workspace because direct Hugging Face access hit SSL failures.

## 3. CPU-only fallback

If your environment does not meet GPU acceleration requirements, this repository's wrapper uses the `pipeline` backend by default.

You can also call MinerU directly:

```bash
mineru -p <input_path> -o <output_path> -b pipeline
```

## 4. Model source note

According to the current Chinese README, MinerU downloads required models on first use and can switch to a domestic mirror by setting:

```bash
export MINERU_MODEL_SOURCE=modelscope
```

Use this only when the default model source is inaccessible in your environment.

## 5. Verify installation

Check that the CLI is available:

```bash
mineru --help
```

If the command is installed at a non-standard path, pass it to the wrapper with `MINERU_BIN=/path/to/mineru` or `DOCLING_BIN=/path/to/docling`. The wrapper also falls back to the legacy `magic-pdf` command when present. By default the wrapper uses `MINERU_MODEL_SOURCE=modelscope`, because this workspace hit SSL failures against Hugging Face during smoke testing.

Then run a smoke test:

```bash
cd /path/to/evidence-guided-agent-briefing-repo
scripts/run_mineru_parse.sh ./sample.pdf ./tmp/mineru-output
```

Or run the repository's end-to-end paper bootstrap helper:

```bash
cd /path/to/evidence-guided-agent-briefing-repo
scripts/bootstrap_retained_paper.sh demo-task sample-paper ./sample.pdf "https://example.com/sample-paper"
```

## 5.1 Real-world pipeline note

A real smoke test in this workspace showed that `pip install mineru` alone was not enough to run the `pipeline` backend end to end.

The parsing stack progressed only after adding extra runtime packages such as:

```bash
pip install --index-url https://download.pytorch.org/whl/cpu torch torchvision
pip install transformers shapely
pip uninstall -y opencv-python
pip install opencv-python-headless
```

This was enough to move past several import-time failures, including:

- `No module named 'torch'`
- `No module named 'torchvision'`
- `No module named 'transformers'`
- `libGL.so.1` missing from `opencv-python`

At the time of testing, the next missing runtime dependency surfaced as:

- `No module named 'shapely'`

Treat the MinerU runtime as an iterative dependency closure rather than assuming the base package is fully self-contained for `pipeline`.

## 6. Repository integration point

Within this repository, the recommended sequence is:

1. build a shortlist first
2. initialize a task directory with `scripts/init_task_bootstrap.sh`
3. place retained paper files under `source_docs/`
4. parse them with `scripts/run_mineru_parse.sh`
5. inspect parsed output under `parsed_docs/`
6. write verified `paper_notes/`

See also:

- `references/mineru-integration.md`
- `docs/mineru-demo.md`
