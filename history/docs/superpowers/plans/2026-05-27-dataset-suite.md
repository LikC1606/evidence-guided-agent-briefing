# Dataset Suite Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a project-level dataset suite planner that turns public and internal datasets into concrete EGAB improvement/evaluation tracks.

**Architecture:** Keep the feature offline and deterministic. Add one small script that writes `dataset_suite.json` and `dataset_suite.md`, then expose it through `egab datasets` without coupling it to the full briefing pipeline.

**Tech Stack:** Python standard library, existing `egab.py` dispatcher, pytest.

---

### Task 1: CLI Contract

**Files:**
- Modify: `tests/test_egab_cli.py`
- Create: `scripts/plan_dataset_suite.py`
- Modify: `egab.py`

- [ ] **Step 1: Write failing CLI test**

Add a test that runs `python3 egab.py datasets --output-dir <tmp>/suite` and asserts that both `dataset_suite.json` and `dataset_suite.md` exist, JSON status is `ok`, and the suite contains `internal_traces`, `qasper`, `scitldr`, `litqa2`, `autoresearchbench`, `autosdt5k`, and `autosota_transfer`.

- [ ] **Step 2: Run test and verify failure**

Run: `python -m pytest tests/test_egab_cli.py::test_cli_datasets_writes_dataset_suite -q`
Expected: FAIL because `datasets` is not a known command.

- [ ] **Step 3: Implement script and dispatcher**

Create `scripts/plan_dataset_suite.py` with deterministic suite metadata and add `"datasets": "scripts/plan_dataset_suite.py"` to `COMMANDS` in `egab.py`.

- [ ] **Step 4: Run focused test**

Run: `python -m pytest tests/test_egab_cli.py::test_cli_datasets_writes_dataset_suite -q`
Expected: PASS.

### Task 2: Dataset Semantics

**Files:**
- Modify: `scripts/plan_dataset_suite.py`
- Modify: `tests/test_egab_cli.py`

- [ ] **Step 1: Add assertions for dataset roles**

Assert that `internal_traces` has role `project_native_trace`, `qasper` has role `evidence_grounded_qa`, `scitldr` has role `scientific_compression`, and `autosota_transfer` has role `downstream_transfer`.

- [ ] **Step 2: Run test and verify failure if role fields are missing**

Run: `python -m pytest tests/test_egab_cli.py::test_cli_datasets_writes_dataset_suite -q`
Expected: FAIL if role fields are absent.

- [ ] **Step 3: Add role fields and outputs**

Populate each dataset card with `dataset_id`, `role`, `improves`, `signal`, `integration_action`, `risk`, and `priority`.

- [ ] **Step 4: Run focused test**

Run: `python -m pytest tests/test_egab_cli.py::test_cli_datasets_writes_dataset_suite -q`
Expected: PASS.

### Task 3: Documentation

**Files:**
- Modify: `README.md`
- Modify: `docs/quickstart.md`
- Test: `tests/test_doc_links.py`

- [ ] **Step 1: Add README usage snippet**

Document `python egab.py datasets --output-dir artifacts/dataset-suite` and state that this is for project improvement/evaluation data planning, not manuscript writing.

- [ ] **Step 2: Add quickstart note**

Add a short section describing when to run the dataset suite planner before experiments.

- [ ] **Step 3: Run doc tests**

Run: `python -m pytest tests/test_doc_links.py tests/test_quickstart_doc.py -q`
Expected: PASS.

### Task 4: Final Verification

**Files:**
- No new files beyond prior tasks.

- [ ] **Step 1: Run CLI tests**

Run: `python -m pytest tests/test_egab_cli.py -q`
Expected: PASS.

- [ ] **Step 2: Run full test suite**

Run: `python -m pytest -q`
Expected: PASS.
