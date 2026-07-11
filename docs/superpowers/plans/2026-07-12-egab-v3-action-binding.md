# EGAB V3 Action Binding Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an opt-in, task-adapter-based action binding that proves each decision trace refers to the action in the frozen final submission without changing endpoint scoring or legacy packages.

**Architecture:** A domain-neutral `action_binding.py` owns canonical JSON hashes and binding comparison. A symbolic adapter validates and normalizes complete strategy rows, exposes the same public fingerprint helper to the agent, and supplies expected fingerprints from frozen output to the generic decision checker. New packages use decision trace v2 and a frozen binding contract; v1/v2 packages continue through their existing path.

**Tech Stack:** Python 3.10+, standard-library `hashlib`/`json`/`argparse`, JSON Schema 2020-12, pytest.

---

## File Map

- Create `scripts/action_binding.py`: generic canonical JSON fingerprinting and trace-to-output binding audit.
- Create `scripts/symbolic_action_binding.py`: symbolic strategy adapter and public CLI helper.
- Create `schemas/decision_trace.v2.schema.json`: v1 trace fields plus required `selected_action_id`.
- Create `tests/test_action_binding.py` and `tests/test_symbolic_action_binding.py`: focused generic and adapter tests.
- Modify `scripts/decision_protocol.py`: dispatch v1/v2 traces and merge binding findings into the existing report.
- Modify package, matrix, framework adapter, and run-audit modules only at their existing contract boundaries.
- Preserve `schemas/decision_trace.schema.json`, v1/v2 fixtures, and all frozen campaign directories byte-for-byte.

## Task 1: Generic Canonical Action IDs

**Files:**
- Create: `scripts/action_binding.py`
- Create: `tests/test_action_binding.py`

- [ ] **Step 1: Write the failing deterministic-hash tests**

```python
import pytest

from scripts.action_binding import action_id, audit_action_bindings


def test_action_id_is_deterministic_across_object_key_order() -> None:
    first = {"family": "ratio", "params": {"terms": 3, "fit": True}}
    second = {"params": {"fit": True, "terms": 3}, "family": "ratio"}

    assert action_id(first) == action_id(second)
    assert action_id(first).startswith("sha256:")
    assert len(action_id(first)) == 71


def test_action_id_rejects_non_json_numbers() -> None:
    with pytest.raises(ValueError, match="JSON"):
        action_id({"score": float("nan")})


def test_action_binding_reports_bound_and_mismatch() -> None:
    expected = {"unit-001": action_id({"choice": "a"})}
    decisions = [{"unit_id": "unit-001", "selected_action_id": expected["unit-001"]}]
    assert audit_action_bindings(decisions, ["unit-001"], expected, required=True)[
        "action_binding_status"
    ] == "bound"

    decisions[0]["selected_action_id"] = action_id({"choice": "b"})
    report = audit_action_bindings(decisions, ["unit-001"], expected, required=True)
    assert report["action_binding_status"] == "mismatch"
    assert report["action_binding_violation_codes"] == ["submitted_action_mismatch"]


def test_action_binding_legacy_path_is_not_required() -> None:
    report = audit_action_bindings([], [], None, required=False)
    assert report["action_binding_status"] == "not_required"
    assert report["action_binding_rate"] is None
```

- [ ] **Step 2: Run the tests and verify RED**

Run: `python -m pytest tests/test_action_binding.py -q`

Expected: collection fails because `scripts.action_binding` does not exist.

- [ ] **Step 3: Implement the generic module**

```python
#!/usr/bin/env python3
"""Domain-neutral canonical action identities and binding audit."""

from __future__ import annotations

import hashlib
import json
import re
from typing import Any


ACTION_ID_PATTERN = re.compile(r"sha256:[0-9a-f]{64}")


def canonical_json_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def action_id(value: object) -> str:
    return f"sha256:{hashlib.sha256(canonical_json_bytes(value)).hexdigest()}"


def _binding_report(status: str, checked: int, matched: int, violations: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "action_binding_status": status,
        "action_binding_checked_count": checked,
        "action_binding_match_count": matched,
        "action_binding_rate": matched / checked if checked else None,
        "action_binding_violation_codes": list(dict.fromkeys(str(row["code"]) for row in violations)),
        "action_binding_violations": violations,
    }


def audit_action_bindings(
    decisions: object,
    required_units: list[str],
    expected_bindings: dict[str, str] | None,
    *,
    required: bool,
) -> dict[str, Any]:
    if not required:
        return _binding_report("not_required", 0, 0, [])
    if expected_bindings is None or not isinstance(decisions, list):
        return _binding_report("invalid", 0, 0, [{"code": "invalid_action_binding_input", "unit_id": None}])

    violations: list[dict[str, Any]] = []
    if set(expected_bindings) != set(required_units):
        for unit_id in sorted(set(expected_bindings) - set(required_units)):
            violations.append({"code": "unexpected_action_unit", "unit_id": unit_id})
        for unit_id in sorted(set(required_units) - set(expected_bindings)):
            violations.append({"code": "missing_expected_action", "unit_id": unit_id})

    rows = {
        row.get("unit_id"): row
        for row in decisions
        if isinstance(row, dict) and isinstance(row.get("unit_id"), str)
    }
    checked = 0
    matched = 0
    for unit_id in required_units:
        row = rows.get(unit_id)
        submitted = row.get("selected_action_id") if isinstance(row, dict) else None
        if not isinstance(submitted, str) or not ACTION_ID_PATTERN.fullmatch(submitted):
            violations.append({"code": "missing_selected_action_id", "unit_id": unit_id})
            continue
        expected = expected_bindings.get(unit_id)
        checked += 1
        if submitted == expected:
            matched += 1
        else:
            violations.append({"code": "submitted_action_mismatch", "unit_id": unit_id})

    if not violations:
        status = "bound"
    elif any(row["code"] == "submitted_action_mismatch" for row in violations):
        status = "mismatch"
    elif any(row["code"] == "missing_selected_action_id" for row in violations):
        status = "missing"
    else:
        status = "invalid"
    return _binding_report(status, checked, matched, violations)
```

- [ ] **Step 4: Run the focused tests and verify GREEN**

Run: `python -m pytest tests/test_action_binding.py -q`

Expected: `4 passed`.

- [ ] **Step 5: Commit the generic layer**

```bash
git add scripts/action_binding.py tests/test_action_binding.py
git commit -m "feat: add canonical action binding audit"
```

## Task 2: Symbolic Strategy Adapter and Public Helper

**Files:**
- Create: `scripts/symbolic_action_binding.py`
- Create: `tests/test_symbolic_action_binding.py`
- Modify: `tests/test_external_symbolic_strategy_contract.py`

- [ ] **Step 1: Write failing adapter tests**

```python
import json

import pytest

from scripts.symbolic_action_binding import extract_action_bindings, main
from scripts.symbolic_strategy_contract import fallback_strategy


def test_symbolic_binding_normalizes_unordered_strategy_fields() -> None:
    first = fallback_strategy(["p000"], 1)
    first["formula_strategies"][0].update(
        unary_transforms=["sqrt", "identity"],
        interactions=[["x1", "x0"], ["x2", "x0"]],
    )
    second = json.loads(json.dumps(first))
    second["formula_strategies"][0].update(
        unary_transforms=["identity", "sqrt"],
        interactions=[["x0", "x2"], ["x0", "x1"]],
    )

    assert extract_action_bindings(first, ["p000"]) == extract_action_bindings(second, ["p000"])


def test_symbolic_binding_rejects_incomplete_strategy() -> None:
    with pytest.raises(ValueError, match="missing formula strategy"):
        extract_action_bindings(fallback_strategy(["p000"], 1), ["p000", "p001"])


def test_public_helper_prints_only_binding_map(tmp_path, capsys) -> None:
    strategy = tmp_path / "strategy.json"
    manifest = tmp_path / "manifest.json"
    strategy.write_text(json.dumps(fallback_strategy(["p000"], 1)), encoding="utf-8")
    manifest.write_text(json.dumps({"problems": [{"formula_id": "p000"}]}), encoding="utf-8")

    assert main(["--strategy", str(strategy), "--public-manifest", str(manifest)]) == 0
    assert set(json.loads(capsys.readouterr().out)) == {"p000"}
```

- [ ] **Step 2: Run the tests and verify RED**

Run: `python -m pytest tests/test_symbolic_action_binding.py -q`

Expected: collection fails because `scripts.symbolic_action_binding` does not exist.

- [ ] **Step 3: Implement the adapter and CLI**

Implement these exact public functions in `scripts/symbolic_action_binding.py`:

```python
ACTION_FIELDS = (
    "family",
    "structure",
    "unary_transforms",
    "interactions",
    "max_terms",
    "fit_constants",
)
ADAPTER_ID = "external_symbolic.strategy-row.v1"


def normalize_symbolic_action(row: dict[str, Any]) -> dict[str, Any]:
    action = {name: row[name] for name in ACTION_FIELDS}
    action["unary_transforms"] = sorted(action["unary_transforms"])
    action["interactions"] = sorted([sorted(pair) for pair in action["interactions"]])
    return action


def extract_action_bindings(strategy: object, formula_ids: list[str]) -> dict[str, str]:
    if not isinstance(strategy, dict):
        raise ValueError("strategy must be an object")
    errors = validate_strategy(strategy, formula_ids)
    if errors:
        raise ValueError("; ".join(errors))
    rows = {row["formula_id"]: row for row in strategy["formula_strategies"]}
    return {formula_id: action_id(normalize_symbolic_action(rows[formula_id])) for formula_id in formula_ids}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strategy", type=Path, required=True)
    parser.add_argument("--public-manifest", type=Path, required=True)
    args = parser.parse_args(argv)
    strategy = json.loads(args.strategy.read_text(encoding="utf-8"))
    manifest = json.loads(args.public_manifest.read_text(encoding="utf-8"))
    formula_ids = [str(row["formula_id"]) for row in manifest["problems"]]
    print(json.dumps(extract_action_bindings(strategy, formula_ids), sort_keys=True))
    return 0
```

Use an import fallback so the copied task-root helper can import `action_binding.py` and `symbolic_strategy_contract.py` without the `scripts` package prefix. Add the standard `if __name__ == "__main__"` exit block.

- [ ] **Step 4: Run adapter and strategy tests**

Run: `python -m pytest tests/test_symbolic_action_binding.py tests/test_external_symbolic_strategy_contract.py -q`

Expected: all tests pass.

- [ ] **Step 5: Commit the adapter**

```bash
git add scripts/symbolic_action_binding.py tests/test_symbolic_action_binding.py tests/test_external_symbolic_strategy_contract.py
git commit -m "feat: bind symbolic strategy actions"
```

## Task 3: Decision Trace V2 and Generic Checker Integration

**Files:**
- Create: `schemas/decision_trace.v2.schema.json`
- Modify: `scripts/decision_protocol.py`
- Modify: `tests/test_decision_trace.py`
- Modify: `tests/test_decision_protocol.py`
- Modify: `tests/test_validate_egab_contracts.py`

- [ ] **Step 1: Add failing v2 trace tests**

Import `json` and import `main` beside `audit_decision_trace`. Add `selected_action_id` to a copied minimal trace, set its version to `egab.decision_trace.v2`, and test:

```python
def test_v2_trace_is_bound_to_expected_action() -> None:
    trace = minimal_trace()
    trace["contract_version"] = "egab.decision_trace.v2"
    trace["decisions"][0]["selected_action_id"] = "sha256:" + "a" * 64
    report = audit_decision_trace(
        trace,
        decision_unit_ids=["unit-001"],
        expected_arm="VERIFIED_POLICY_BRIEF",
        expected_round=1,
        policy_ir=minimal_policy(),
        expected_trace_version="egab.decision_trace.v2",
        expected_action_bindings={"unit-001": "sha256:" + "a" * 64},
    )
    assert report["decision_trace_status"] == "compliant"
    assert report["action_binding_status"] == "bound"


def test_v2_action_mismatch_does_not_invalidate_trace_shape() -> None:
    trace = minimal_trace()
    trace["contract_version"] = "egab.decision_trace.v2"
    trace["decisions"][0]["selected_action_id"] = "sha256:" + "b" * 64
    report = audit_decision_trace(
        trace,
        decision_unit_ids=["unit-001"],
        expected_arm="VERIFIED_POLICY_BRIEF",
        expected_round=1,
        policy_ir=minimal_policy(),
        expected_trace_version="egab.decision_trace.v2",
        expected_action_bindings={"unit-001": "sha256:" + "a" * 64},
    )
    assert report["trace_valid"] is True
    assert report["decision_trace_status"] == "noncompliant"
    assert report["action_binding_status"] == "mismatch"


def test_cli_accepts_adapter_computed_action_map(tmp_path, capsys) -> None:
    trace = minimal_trace()
    trace["contract_version"] = "egab.decision_trace.v2"
    trace["decisions"][0]["selected_action_id"] = "sha256:" + "a" * 64
    contract = {
        "arm": "VERIFIED_POLICY_BRIEF",
        "round": 1,
        "decision_unit_ids": ["unit-001"],
        "decision_trace_contract": {"contract_version": "egab.decision_trace.v2"},
    }
    paths = {}
    for name, payload in {
        "trace": trace,
        "contract": contract,
        "policy": minimal_policy(),
        "bindings": {"unit-001": "sha256:" + "a" * 64},
    }.items():
        paths[name] = tmp_path / f"{name}.json"
        paths[name].write_text(json.dumps(payload), encoding="utf-8")
    assert main([
        "--trace", str(paths["trace"]),
        "--run-contract", str(paths["contract"]),
        "--policy-ir", str(paths["policy"]),
        "--expected-action-bindings", str(paths["bindings"]),
    ]) == 0
    assert json.loads(capsys.readouterr().out)["action_binding_status"] == "bound"
```

- [ ] **Step 2: Run the v2 tests and verify RED**

Run: `python -m pytest tests/test_decision_trace.py -q`

Expected: `audit_decision_trace()` rejects the new keyword arguments.

- [ ] **Step 3: Add schema and checker dispatch**

Copy the v1 schema to `decision_trace.v2.schema.json`, then make only these semantic changes:

```json
{
  "$id": "egab.decision_trace.schema.v2",
  "title": "EGAB Decision Trace v2",
  "properties": {
    "contract_version": {"const": "egab.decision_trace.v2"}
  }
}
```

In every decision object's `required` array add `selected_action_id`; add this property:

```json
"selected_action_id": {
  "type": "string",
  "pattern": "^sha256:[0-9a-f]{64}$"
}
```

Extend the checker signature:

```python
def audit_decision_trace(
    trace: object,
    *,
    decision_unit_ids: list[str],
    expected_arm: str,
    expected_round: int,
    policy_ir: dict[str, object] | None = None,
    expected_trace_version: str = DECISION_TRACE_V1,
    expected_action_bindings: dict[str, str] | None = None,
) -> dict[str, object]:
```

Require `expected_trace_version` to be v1 or v2. Call `audit_action_bindings()` for both empty and populated reports. V1 calls use `required=False`; v2 calls use `required=True`. Copy its `action_binding_*` fields into the decision report, append `action_binding_violations` to the existing decision findings, and recompute the overall `violation_codes` without overwriting route or guard findings. Binding violations make `decision_trace_status` noncompliant but do not set `trace_valid=False` when the trace shape is otherwise valid. Add `selected_action_id` to each `decision_records` row.

Extend the CLI with optional `--expected-action-bindings`. Read `expected_trace_version` from `run_contract["decision_trace_contract"]["contract_version"]`, defaulting to v1 only when the object is absent. Load the bindings file as a string-to-string JSON object and pass it into `audit_decision_trace()`. The generic CLI must not import a task adapter.

- [ ] **Step 4: Run generic contract tests**

Run: `python -m pytest tests/test_action_binding.py tests/test_decision_protocol.py tests/test_decision_trace.py tests/test_validate_egab_contracts.py -q`

Expected: all tests pass, including unchanged v1 tests.

- [ ] **Step 5: Commit trace v2**

```bash
git add schemas/decision_trace.v2.schema.json scripts/decision_protocol.py tests/test_decision_trace.py tests/test_decision_protocol.py tests/test_validate_egab_contracts.py
git commit -m "feat: audit action-bound decision traces"
```

## Task 4: Opt-In V3 Task Package and Frozen Identity

**Files:**
- Modify: `scripts/prepare_external_symbolic_task.py`
- Modify: `scripts/run_external_symbolic_matrix.py`
- Modify: `scripts/audit_external_symbolic_run.py`
- Modify: `tests/test_external_symbolic_task_package.py`
- Modify: `tests/test_external_symbolic_matrix_runner.py`
- Modify: `tests/test_external_symbolic_audit.py`

- [ ] **Step 1: Add failing package and identity tests**

Create `_prepare_v3_task()` by calling `prepare_task(..., action_binding=True)`. Assert its policy manifest contains exactly these new identity fields:

```python
assert manifest["contract_version"] == "egab.symbolic_policy_source_manifest.v3"
assert manifest["decision_trace_contract_version"] == "egab.decision_trace.v2"
assert manifest["action_binding_contract_version"] == "egab.action_binding.v1"
assert manifest["action_binding_adapter_id"] == "external_symbolic.strategy-row.v1"
assert manifest["action_binding_source_artifact"] == "strategy.json"
assert manifest["decision_trace_schema_sha256"] == sha256(
    task_root / "frozen" / "schemas" / "decision_trace.v2.schema.json"
)
```

Assert both binding scripts are frozen and listed in `frozen_artifact_hashes.csv`. Assert a changed adapter ID or trace schema hash is rejected by campaign-state and run audits. Keep every existing v2 assertion unchanged.

- [ ] **Step 2: Run package/identity tests and verify RED**

Run: `python -m pytest tests/test_external_symbolic_task_package.py tests/test_external_symbolic_matrix_runner.py tests/test_external_symbolic_audit.py -q`

Expected: `prepare_task()` does not accept `action_binding`.

- [ ] **Step 3: Implement explicit package opt-in**

Add `action_binding: bool = False` to `prepare_task()` and `--action-binding` to its CLI. When false, preserve current output exactly. When true:

- freeze `action_binding.py` and `symbolic_action_binding.py`;
- freeze `decision_trace.v2.schema.json` instead of changing the v1 schema;
- write source manifest v3 with the five tested binding identity fields;
- include all five fields in matrix campaign identity, job identity, dry run, campaign state, and audit comparison;
- make `_uses_decision_trace()` accept v2 and v3 manifests;
- replace it with a helper returning the selected trace version and optional binding contract so workspace preparation does not infer v3 from filenames.

The v3 run contract must contain:

```python
"decision_trace_contract": {
    "contract_version": "egab.decision_trace.v2",
    "schema": "decision_trace.schema.json",
    "output": "decision_trace.json",
},
"action_binding_contract": {
    "contract_version": "egab.action_binding.v1",
    "adapter_id": "external_symbolic.strategy-row.v1",
    "source_artifact": "strategy.json",
    "fingerprint_algorithm": "sha256",
    "unit_id_field": "formula_id",
    "helper": [
        "python",
        "symbolic_action_binding.py",
        "--strategy",
        "strategy.json",
        "--public-manifest",
        "public/manifest.json",
    ],
},
```

For smoke only, compute `selected_action_id` from the fallback strategy and write it into each starter v2 decision. Do not create a starter trace for counted modes.

- [ ] **Step 4: Run package/identity tests**

Run: `python -m pytest tests/test_external_symbolic_task_package.py tests/test_external_symbolic_matrix_runner.py tests/test_external_symbolic_audit.py -q`

Expected: all tests pass for both legacy v2 and opt-in v3 packages.

- [ ] **Step 5: Commit package identity**

```bash
git add scripts/prepare_external_symbolic_task.py scripts/run_external_symbolic_matrix.py scripts/audit_external_symbolic_run.py tests/test_external_symbolic_task_package.py tests/test_external_symbolic_matrix_runner.py tests/test_external_symbolic_audit.py
git commit -m "feat: freeze v3 action binding contracts"
```

## Task 5: DeepScientist and AutoResearch Output Instructions

**Files:**
- Modify: `scripts/run_deepscientist_symbolic_round.py`
- Modify: `scripts/run_autoresearch_symbolic_round.py`
- Modify: `templates/deepscientist_skills/egab-symbolic-experiment/SKILL.md`
- Modify: `tests/test_deepscientist_symbolic_adapter.py`
- Modify: `tests/test_autoresearch_symbolic_adapter.py`

- [ ] **Step 1: Add failing shared-instruction tests**

For a v3 workspace, assert both rendered prompts contain all of:

```python
assert "action_binding_contract" in prompt
assert "symbolic_action_binding.py" in prompt
assert "selected_action_id" in prompt
assert "Do not invent or manually edit action fingerprints" in prompt
```

Add a preflight test with valid strategy and a mismatched trace action ID. Assert endpoint files remain present while the returned trace report contains `submitted_action_mismatch`.

- [ ] **Step 2: Run adapter tests and verify RED**

Run: `python -m pytest tests/test_deepscientist_symbolic_adapter.py tests/test_autoresearch_symbolic_adapter.py -q`

Expected: v3 instruction assertions fail.

- [ ] **Step 3: Implement contract-driven instructions and preflight**

Both adapters must read the version from `decision_trace_contract`; do not hardcode v2 for legacy jobs. For an action-bound contract, append this exact behavioral instruction:

```text
After finalizing strategy.json, run the public helper command from action_binding_contract. Copy each returned action ID into selected_action_id for the matching decision unit. Do not invent or manually edit action fingerprints. The helper uses only strategy.json and the public manifest. Write decision_trace.json yourself; the runner will not repair it.
```

During preflight, load strategy once, call `extract_action_bindings()` only when the binding contract is present, and pass the map plus the expected trace version to `audit_decision_trace()`. Return `action_binding_status` and binding violations as audit-only fields. Do not add retry, repair, or output mutation.

- [ ] **Step 4: Run both adapter suites**

Run: `python -m pytest tests/test_deepscientist_symbolic_adapter.py tests/test_autoresearch_symbolic_adapter.py -q`

Expected: all tests pass for smoke, v1 trace, and v2 action-bound trace paths.

- [ ] **Step 5: Commit framework integration**

```bash
git add scripts/run_deepscientist_symbolic_round.py scripts/run_autoresearch_symbolic_round.py templates/deepscientist_skills/egab-symbolic-experiment/SKILL.md tests/test_deepscientist_symbolic_adapter.py tests/test_autoresearch_symbolic_adapter.py
git commit -m "feat: require action IDs from research agents"
```

## Task 6: Recompute Binding From Frozen Output

**Files:**
- Modify: `scripts/run_external_symbolic_matrix.py`
- Modify: `scripts/audit_external_symbolic_run.py`
- Modify: `tests/test_external_symbolic_matrix_runner.py`
- Modify: `tests/test_external_symbolic_audit.py`

- [ ] **Step 1: Add failing frozen-output tests**

Add two execution tests using an opt-in v3 package:

1. The framework writes a matching trace, then mutates workspace `strategy.json` after `_freeze_agent_outputs`; monkeypatch the executor boundary so the audit proves it used `frozen/strategy.json`.
2. The framework writes a mismatched action ID; assert metrics are still written and job status is `complete`, while `frozen/decision_trace_audit.json` reports `mismatch`.

Core assertions:

```python
assert result["status"] == COMPLETE
assert result["action_binding_status"] == "mismatch"
assert (job_root / "private_results" / "metrics.json").is_file()
audit = json.loads((job_root / "frozen" / "decision_trace_audit.json").read_text())
assert audit["action_binding_status"] == "mismatch"
```

- [ ] **Step 2: Run execution and audit tests and verify RED**

Run: `python -m pytest tests/test_external_symbolic_matrix_runner.py tests/test_external_symbolic_audit.py -q`

Expected: no frozen decision-trace audit is written.

- [ ] **Step 3: Add independent frozen audit**

Immediately after `_freeze_agent_outputs()` and strategy validation:

- load the frozen trace without repairing it;
- derive expected action IDs only from frozen valid `strategy.json`;
- call `audit_decision_trace()` with the run-contract trace version and binding map;
- atomically write `frozen/decision_trace_audit.json`;
- carry `decision_trace_status` and `action_binding_status` into `job_status.json`;
- continue public execution and hidden scoring regardless of trace/binding status.

Update `_audit_decision_trace()` in the run auditor to recompute the same report from frozen strategy and frozen trace. Compare the recomputed report with `frozen/decision_trace_audit.json`; report disagreement as an integrity violation. Extend markdown rendering with action-binding status and counts.

- [ ] **Step 4: Run matrix and run-audit suites**

Run: `python -m pytest tests/test_external_symbolic_matrix_runner.py tests/test_external_symbolic_audit.py -q`

Expected: all tests pass and endpoint status remains independent of compliance.

- [ ] **Step 5: Commit frozen-output audit**

```bash
git add scripts/run_external_symbolic_matrix.py scripts/audit_external_symbolic_run.py tests/test_external_symbolic_matrix_runner.py tests/test_external_symbolic_audit.py
git commit -m "feat: verify traces against frozen submissions"
```

## Task 7: Packaging, Documentation, and No-Launch Verification

**Files:**
- Modify: `scripts/check_repository_manifest.py`
- Modify: `scripts/check_wheel_build.py`
- Modify: `tests/test_repository_manifest.py`
- Modify: `tests/test_wheel_build.py`
- Modify: `tests/test_installable_cli.py`
- Modify: `README.md`
- Modify: `docs/evidence-to-policy-compiler.md`
- Modify: `docs/repository-map.md`
- Modify: `docs/experiments/external-symbolic-policy-20260711.md`

- [ ] **Step 1: Add failing package-content assertions**

Require these files in repository and wheel checks:

```text
schemas/decision_trace.v2.schema.json
scripts/action_binding.py
scripts/symbolic_action_binding.py
```

Add a source scan asserting `scripts/action_binding.py` contains none of `formula`, `family`, `strategy`, `symbolic`, or `max_terms`.

- [ ] **Step 2: Run package checks and verify RED**

Run: `python -m pytest tests/test_repository_manifest.py tests/test_wheel_build.py tests/test_installable_cli.py -q`

Expected: package-content assertions fail until manifests are updated.

- [ ] **Step 3: Update package lists and claim boundaries**

Document:

- policy route IDs and submitted action IDs are separate;
- binding proves trace-to-output consistency, not scientific route semantics;
- compliance remains audit-only and cannot rescue a worse endpoint;
- v1/v2 packages remain legacy-compatible;
- the v2 counted development result remains immutable negative evidence;
- no v3 campaign has been launched.

Add the three new files to repository and wheel checks. The existing `schemas/*.json` package rule already includes the new schema; do not add a dependency.

- [ ] **Step 4: Run the complete uncounted verification set**

Run:

```bash
python -m pytest tests/test_action_binding.py tests/test_symbolic_action_binding.py tests/test_decision_protocol.py tests/test_decision_trace.py tests/test_validate_egab_contracts.py tests/test_external_symbolic_strategy_contract.py tests/test_external_symbolic_task_package.py tests/test_external_symbolic_matrix_runner.py tests/test_deepscientist_symbolic_adapter.py tests/test_autoresearch_symbolic_adapter.py tests/test_external_symbolic_audit.py tests/test_repository_manifest.py tests/test_wheel_build.py tests/test_installable_cli.py -q
python -m pytest -q
python scripts/check_repository_manifest.py
python scripts/check_wheel_build.py
```

Record exact pass/fail counts and unchanged known Windows/POSIX failures in the experiment document. Do not create a campaign root and do not pass `--execute` to any matrix command.

- [ ] **Step 5: Commit verified documentation**

```bash
git add scripts/check_repository_manifest.py scripts/check_wheel_build.py tests/test_repository_manifest.py tests/test_wheel_build.py tests/test_installable_cli.py README.md docs/evidence-to-policy-compiler.md docs/repository-map.md docs/experiments/external-symbolic-policy-20260711.md
git commit -m "docs: verify egab v3 action binding package"
```

## Completion Gate

Implementation is ready for a separate experiment-free review only when:

- every new test has been observed RED before implementation and GREEN after it;
- the generic checker contains no symbolic vocabulary;
- a mismatch leaves endpoint metrics and status untouched;
- v1/v2 tests and frozen hashes remain unchanged;
- the full suite result is recorded honestly, including known platform failures;
- `git status --short` is clean;
- no new campaign directory, model process, retry, or counted artifact exists.

Passing this gate authorizes code review and an uncounted package dry run only. A counted v3 campaign still requires a new explicit frozen experiment decision.
