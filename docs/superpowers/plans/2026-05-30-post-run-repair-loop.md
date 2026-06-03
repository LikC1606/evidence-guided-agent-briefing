# Post-Run Repair Loop Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [x]`) syntax for tracking.

**Goal:** Add a leak-safe post-run repair loop that converts EGAB failure diagnoses into concrete next-version repair actions.

**Architecture:** Extend the existing `diagnose_egab_failures.py` script instead of adding a parallel tool. The script already reads `policy_ir.json`, route trajectory summaries, valid-run summaries, and local feedback; it will now emit deterministic `repair_actions` and optional JSON output for downstream automation.

**Tech Stack:** Python stdlib, existing `egab diagnose` command dispatcher, pytest subprocess tests.

---

### Task 1: Add Repair-Action Output to Failure Diagnosis

**Files:**
- Modify: `scripts/diagnose_egab_failures.py`
- Test: `tests/test_diagnose_egab_failures.py`

- [x] **Step 1: Write the failing test**

Add a test that feeds weak route compilation, ignored brief, invalid proposal, and post-hoc contamination signals into the existing diagnosis script and asserts that `repair_actions` is present with deterministic action types.

- [x] **Step 2: Run test to verify it fails**

Run: `pytest -q tests/test_diagnose_egab_failures.py::test_diagnose_emits_repair_actions_for_post_run_failures`

Expected: FAIL because `repair_actions` is not currently emitted.

- [x] **Step 3: Implement minimal repair-action mapping**

Add a small mapping from failure type to repair action:

- `retrieval_mismatch` -> `tighten_retrieval_queries`
- `weak_route_compilation` -> `strengthen_policy_route_clusters`
- `brief_ignored` -> `increase_brief_actionability`
- `invalid_proposal` -> `add_constraint_and_pivot_rules`
- `endpoint_variance` -> `prioritize_process_metrics`
- `post_hoc_contamination` -> `quarantine_leaky_feedback`
- `valid_run_curation_risk` -> `tighten_valid_run_filter`

- [x] **Step 4: Run focused tests**

Run: `pytest -q tests/test_diagnose_egab_failures.py`

Expected: all tests in the file pass.

### Task 2: Add Optional JSON Output for Automation

**Files:**
- Modify: `scripts/diagnose_egab_failures.py`
- Test: `tests/test_diagnose_egab_failures.py`

- [x] **Step 1: Write the failing test**

Add a subprocess test for `--output repair_plan.json` and assert the file exists and contains the same `repair_actions` as stdout.

- [x] **Step 2: Run test to verify it fails**

Run: `pytest -q tests/test_diagnose_egab_failures.py::test_diagnose_writes_output_file_with_repair_actions`

Expected: FAIL because the CLI does not yet accept `--output`.

- [x] **Step 3: Implement `--output`**

Add an optional `--output` argument. Write the JSON payload to the requested path and include `output` in stdout.

- [x] **Step 4: Run focused tests**

Run: `pytest -q tests/test_diagnose_egab_failures.py`

Expected: all tests in the file pass.

### Task 3: Document the New Repair Loop

**Files:**
- Modify: `README.md`
- Modify: `docs/cli-reference.md`

- [x] **Step 1: Add command example**

Document that `egab diagnose ... --output repair_plan.json` now emits a leak-safe `repair_actions` section.

- [x] **Step 2: Run documentation-related focused tests**

Run: `pytest -q tests/test_egab_cli.py tests/test_quickstart_doc.py`

Expected: tests pass.

### Task 4: Final Verification

**Files:**
- No new production files beyond the edited script and docs.

- [x] **Step 1: Run the full relevant test slice**

Run: `pytest -q tests/test_diagnose_egab_failures.py tests/test_egab_cli.py tests/test_post_run_audit.py`

Expected: all selected tests pass.

- [x] **Step 2: Run CLI smoke**

Run: `python egab.py diagnose --help`

Expected: command exits 0 and displays `--output`.
