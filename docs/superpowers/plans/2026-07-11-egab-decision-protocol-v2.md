# EGAB Decision Protocol v2 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a domain-neutral, evidence-grounded EGAB v2 decision protocol and shared decision trace while preserving every v1 artifact and keeping endpoint scoring independent from compliance auditing.

**Architecture:** Keep `egab.policy_ir.v1` on its current code path and add an explicit v2 compiler path. Put protocol and trace semantics in one small generic module; symbolic code only declares public decision units, asks both arms for the same trace, freezes outputs, and passes trace data to the generic checker. Treat trace validity and policy compliance as mechanism evidence and promotion gates, never as a replacement for endpoint metrics or as a reason to repair or rerun a cell.

**Tech Stack:** Python 3.10+, standard-library JSON/path/hash utilities, JSON Schema draft 2020-12 artifacts, pytest, existing EGAB CLI and packaging checks.

---

## File Map

**New generic contracts and logic**

- `schemas/policy_ir.v2.schema.json`: v2 policy contract; keeps all v1 fields and requires `route_id` plus `decision_protocol`.
- `schemas/decision_trace.schema.json`: shared trace shape for every counted arm.
- `scripts/decision_protocol.py`: domain-neutral policy validation, trace validation, structured violations, and compliance summary.
- `egab.py`: expose the generic checker as `egab decision-audit`.
- `tests/test_decision_protocol.py`: generic policy and compliance semantics, including the opaque-route regression.
- `tests/test_decision_trace.py`: trace schema and action-consistency cases.
- `tests/test_egab_cli.py`: installed CLI routing for the generic checker.

**Existing compiler and artifact pipeline**

- `scripts/compile_reviewed_memo_to_brief.py`: add explicit v2 compilation and concise one-time protocol rendering; preserve default v1 output.
- `scripts/verify_policy_ir_artifacts.py`: dispatch by contract version and verify v2 grounding plus exact brief rendering.
- `scripts/validate_egab_contracts.py`: accept either v1 or v2 without rewriting either.
- `scripts/generate_arm_artifacts.py`: carry v2 artifacts through the existing evidence and token controls.
- `tests/test_project_context_bridge.py`, `tests/test_verify_policy_ir_artifacts.py`, `tests/test_validate_egab_contracts.py`, `tests/test_arm_artifact_generator.py`: compatibility and v2 artifact tests.

**Symbolic adapter and experiment path**

- `scripts/prepare_external_symbolic_task.py`: freeze both schemas and include their hashes in package identity.
- `scripts/run_external_symbolic_matrix.py`: declare decision units, expose the shared schema, allow the shared trace, freeze all agent outputs before hidden scoring, and retain scoring on compliance failure.
- `scripts/run_deepscientist_symbolic_round.py`, `scripts/run_autoresearch_symbolic_round.py`: require the same trace from both frameworks without retries or repair.
- `scripts/audit_external_symbolic_run.py`: audit trace separately from endpoint completion and integrity violations.
- `scripts/analyze_external_symbolic_experiment.py`, `schemas/symbolic_analysis.schema.json`: aggregate mechanism metrics and add zero-compliance-failure promotion gates.
- Relevant symbolic tests: package, matrix, adapters, audit, and analysis suites.

**Versioned assets and release surface**

- `benchmarks/external_symbolic_policy/policy_source_v2/`: new reviewed source copy and generated v2 artifacts; existing `policy_source/` stays byte-identical.
- `examples/minimal/task_v2/`: small complete v2 fixture; existing v1 example stays unchanged.
- `scripts/check_repository_manifest.py`, `scripts/check_wheel_build.py`, `tests/test_repository_manifest.py`, `tests/test_wheel_build.py`, `tests/test_installable_cli.py`: release inclusion checks.
- `README.md`, `docs/evidence-to-policy-compiler.md`, `docs/repository-map.md`, `docs/experiments/external-symbolic-policy-20260711.md`: contract, compatibility, and immutable pilot documentation.

### Task 1: Add Versioned Policy And Trace Schemas

**Files:**
- Create: `schemas/policy_ir.v2.schema.json`
- Create: `schemas/decision_trace.schema.json`
- Modify: `scripts/validate_egab_contracts.py`
- Modify: `tests/test_validate_egab_contracts.py`

- [ ] **Step 1: Write failing compatibility and schema-presence tests**

Add tests that keep `write_valid_bundle()` on v1, add `write_valid_v2_policy()`, and assert both versions validate independently:

```python
def test_contract_schema_files_include_v2_decision_contracts() -> None:
    assert (SCHEMA_DIR / "policy_ir.v2.schema.json").is_file()
    assert (SCHEMA_DIR / "decision_trace.schema.json").is_file()


def test_validate_policy_ir_accepts_v1_without_upgrade(tmp_path: Path) -> None:
    write_valid_bundle(tmp_path)
    version, errors = validate_policy_ir(tmp_path / "policy_ir.json")
    assert version == "egab.policy_ir.v1"
    assert errors == []


def test_validate_policy_ir_accepts_minimal_v2(tmp_path: Path) -> None:
    path = tmp_path / "policy_ir.json"
    write_json(path, minimal_v2_policy())
    version, errors = validate_policy_ir(path)
    assert version == "egab.policy_ir.v2"
    assert errors == []
```

`minimal_v2_policy()` must use opaque routes `route-001` and `route-002`, six distinct rule IDs, and evidence ID `E001`. Do not use symbolic family names in this fixture.

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m pytest tests/test_validate_egab_contracts.py -q`

Expected: FAIL because both schema files are absent and `validate_policy_ir()` only accepts `egab.policy_ir.v1`.

- [ ] **Step 3: Add exact v2 schema contracts**

Create `policy_ir.v2.schema.json` by retaining every required v1 field and adding:

```json
{
  "$schema": "https://json-schema.org/draft/2020-12/schema",
  "$id": "egab.policy_ir.schema.v2",
  "title": "EGAB Policy IR v2",
  "type": "object",
  "required": [
    "contract_version", "task", "evidence_cards", "route_clusters",
    "review_actions", "route_taxonomy", "pivot_rules", "avoid_list",
    "claim_boundaries", "abstention", "decision_protocol"
  ],
  "properties": {
    "contract_version": {"const": "egab.policy_ir.v2"},
    "route_clusters": {
      "type": "array",
      "items": {
        "type": "object",
        "required": ["route_id", "supporting_evidence_ids"],
        "properties": {
          "route_id": {"type": "string", "minLength": 1},
          "supporting_evidence_ids": {"type": "array", "minItems": 1, "items": {"type": "string", "minLength": 1}}
        },
        "additionalProperties": true
      }
    },
    "decision_protocol": {
      "type": "object",
      "required": ["candidate_rule", "ordered_guards", "selection_rule", "incumbent_rule", "pivot_rule", "uncertainty_rule"],
      "properties": {
        "candidate_rule": {"$ref": "#/$defs/instructionRule"},
        "ordered_guards": {"type": "array", "minItems": 1, "items": {"$ref": "#/$defs/guardRule"}},
        "selection_rule": {"$ref": "#/$defs/instructionRule"},
        "incumbent_rule": {"$ref": "#/$defs/instructionRule"},
        "pivot_rule": {"$ref": "#/$defs/instructionRule"},
        "uncertainty_rule": {"$ref": "#/$defs/instructionRule"}
      },
      "additionalProperties": false
    }
  },
  "$defs": {
    "instructionRule": {
      "type": "object",
      "required": ["rule_id", "instruction", "evidence_ids"],
      "properties": {
        "rule_id": {"type": "string", "minLength": 1},
        "instruction": {"type": "string", "minLength": 1},
        "evidence_ids": {"type": "array", "minItems": 1, "items": {"type": "string", "minLength": 1}}
      },
      "additionalProperties": false
    },
    "guardRule": {
      "type": "object",
      "required": ["rule_id", "check", "on_fail", "evidence_ids"],
      "properties": {
        "rule_id": {"type": "string", "minLength": 1},
        "check": {"type": "string", "minLength": 1},
        "on_fail": {"enum": ["reject_candidate", "retain_incumbent", "require_exception", "abstain"]},
        "evidence_ids": {"type": "array", "minItems": 1, "items": {"type": "string", "minLength": 1}}
      },
      "additionalProperties": false
    }
  },
  "additionalProperties": true
}
```

Include the full v1 definitions for `task`, evidence cards, taxonomy, abstention, and other retained fields rather than relying on an external `$ref` to the v1 file.

Create `decision_trace.schema.json` with required root fields `contract_version`, `arm`, `round`, and `decisions`. Each decision requires `unit_id`, nullable `incumbent_route_id`, `candidate_route_ids`, `guard_checks`, nullable `selected_route_id`, `action`, `action_observation`, `evidence_ids`, and nullable `exception`. Use action enum `select|retain|pivot|abstain`, outcome enum `pass|fail|unknown|not_applicable`, and exception fields `rule_ids`, `rationale`, and `evidence_ids`.

- [ ] **Step 4: Dispatch contract validation without migrating v1**

Replace the single version check with explicit dispatch:

```python
POLICY_IR_VERSIONS = {"egab.policy_ir.v1", "egab.policy_ir.v2"}


def validate_policy_ir(path: Path) -> tuple[str | None, list[str]]:
    errors: list[str] = []
    payload = read_json(path, errors)
    if not isinstance(payload, dict):
        return None, [*errors, "policy_ir root must be object"]
    version = payload.get("contract_version")
    if version not in POLICY_IR_VERSIONS:
        errors.append("policy_ir contract_version must be egab.policy_ir.v1 or egab.policy_ir.v2")
        return str(version or ""), errors
    errors.extend(validate_policy_ir_v1_payload(payload))
    if version == "egab.policy_ir.v2":
        errors.extend(validate_policy_ir_v2_payload(payload))
    return str(version), errors
```

Keep the current checks in `validate_policy_ir_v1_payload()`. In `validate_policy_ir_v2_payload()`, require `decision_protocol`, route IDs, non-empty guards, and the six rule groups; uniqueness and evidence resolution will be owned by `scripts/decision_protocol.py` in Task 2.

- [ ] **Step 5: Run GREEN and commit**

Run: `python -m pytest tests/test_validate_egab_contracts.py -q`

Expected: PASS, including the unchanged v1 fixture.

```bash
git add schemas/policy_ir.v2.schema.json schemas/decision_trace.schema.json scripts/validate_egab_contracts.py tests/test_validate_egab_contracts.py
git commit -m "feat: add egab v2 decision contracts"
```

### Task 2: Implement The Generic Decision Protocol Checker

**Files:**
- Create: `scripts/decision_protocol.py`
- Create: `tests/test_decision_protocol.py`
- Create: `tests/test_decision_trace.py`
- Modify: `egab.py`
- Modify: `tests/test_egab_cli.py`

- [ ] **Step 1: Write failing policy semantic tests**

Cover one valid v2 policy and these exact failures: duplicate rule IDs, duplicate route IDs, unknown evidence IDs, empty evidence lists, and task-specific behavior accidentally required by the checker. The valid fixture must use only `route-a`, `route-b`, `unit-001`, and `E001`.

```python
def test_validate_policy_ir_v2_rejects_duplicate_and_unresolved_ids() -> None:
    policy = minimal_policy()
    policy["decision_protocol"]["pivot_rule"]["rule_id"] = "select-001"
    policy["decision_protocol"]["uncertainty_rule"]["evidence_ids"] = ["E404"]
    codes = {row["code"] for row in validate_policy_ir_v2(policy)}
    assert codes == {"duplicate_rule_id", "unresolved_policy_evidence_id"}
```

- [ ] **Step 2: Write failing trace action and regression tests**

Tests must accept valid select, retain, pivot, abstain, and explicit-exception decisions. Reject:

- selected route outside candidates;
- failed guard selection without exception;
- unknown guard pivot without exception;
- pivot without incumbent or trigger observation;
- retain that changes route;
- abstain that selects a route;
- unresolved verified rule/evidence IDs;
- an exception with unresolved affected rule IDs, empty rationale, or unresolved evidence IDs;
- missing or duplicate decision units.

Add the synthetic `pilot_c1`-shape regression with opaque route IDs:

```python
def test_broader_route_cannot_survive_failed_prerequisite_without_exception() -> None:
    trace = minimal_trace(action="select", selected="route-b")
    trace["decisions"][0]["guard_checks"] = [{
        "rule_id": "guard-001",
        "candidate_route_id": "route-b",
        "outcome": "fail",
        "observation": "The declared prerequisite is absent."
    }]
    report = audit_decision_trace(
        trace,
        decision_unit_ids=["unit-001"],
        expected_arm="VERIFIED_POLICY_BRIEF",
        expected_round=1,
        policy_ir=minimal_policy(),
    )
    assert report["decision_trace_status"] == "noncompliant"
    assert report["violation_codes"] == ["selected_failed_guard_without_exception"]
```

- [ ] **Step 3: Run tests and verify RED**

Run: `python -m pytest tests/test_decision_protocol.py tests/test_decision_trace.py tests/test_egab_cli.py -q`

Expected: collection ERROR because `scripts.decision_protocol` does not exist.

- [ ] **Step 4: Implement stable generic interfaces**

Expose constants `POLICY_IR_V2 = "egab.policy_ir.v2"` and `DECISION_TRACE_V1 = "egab.decision_trace.v1"`. Expose public function `validate_policy_ir_v2(policy_ir: object) -> list[dict[str, object]]` and public function `audit_decision_trace(trace: object, *, decision_unit_ids: list[str], expected_arm: str, expected_round: int, policy_ir: dict[str, object] | None = None) -> dict[str, object]`.

Use one helper to create deterministic violations:

```python
def violation(code: str, message: str, *, unit_id: str | None = None, rule_id: str | None = None) -> dict[str, object]:
    return {"code": code, "message": message, "unit_id": unit_id, "rule_id": rule_id}
```

`audit_decision_trace()` must return:

```python
{
    "decision_trace_status": "compliant",
    "trace_valid": True,
    "checked_decision_count": 1,
    "required_decision_count": 1,
    "violation_codes": [],
    "violations": [],
    "rule_adoption_count": 1,
    "policy_adoption_rate": 1.0,
    "guard_violation_count": 0,
    "unsupported_pivot_count": 0,
    "uncertainty_decision_count": 0,
    "incumbent_retention_under_uncertainty_count": 0,
    "incumbent_retention_rate_under_uncertainty": None,
    "exception_count": 0,
    "exception_rate": 0.0,
    "decision_records": [{"unit_id": "unit-001", "selected_route_id": "route-a", "action": "select", "compliant": True, "uncertain": False}]
}
```

Use statuses `missing`, `invalid`, `noncompliant`, and `compliant`. A missing/invalid root has `trace_valid=False`; semantic violations have `trace_valid=True` and `noncompliant`. Resolve policy rule, evidence, and route IDs only when `expected_arm == "VERIFIED_POLICY_BRIEF"`; free-text local IDs and no-brief empty evidence remain valid. Set `policy_adoption_rate` to `None` and `rule_adoption_count` to `0` for non-verified arms because local prose rules are not verified policy adoption.

Add `main(argv: list[str] | None = None) -> int` with required `--trace` and `--run-contract` paths plus optional `--policy-ir`. It reads `arm`, `round`, and `decision_unit_ids` from the run contract, prints the report as JSON, and returns `0` only for `compliant`. Route `egab decision-audit` to this script and add it to the CLI dispatch test.

- [ ] **Step 5: Run GREEN and commit**

Run: `python -m pytest tests/test_decision_protocol.py tests/test_decision_trace.py tests/test_egab_cli.py -q`

Expected: PASS with no symbolic terms in `scripts/decision_protocol.py`.

```bash
git add scripts/decision_protocol.py egab.py tests/test_decision_protocol.py tests/test_decision_trace.py tests/test_egab_cli.py
git commit -m "feat: audit generic egab decision traces"
```

### Task 3: Add Explicit V2 Compilation And Concise Brief Rendering

**Files:**
- Modify: `scripts/compile_reviewed_memo_to_brief.py`
- Modify: `tests/test_project_context_bridge.py`

- [ ] **Step 1: Write failing v1 compatibility and v2 compiler tests**

Keep the existing default invocation assertion at `egab.policy_ir.v1`. Add `--policy-version v2` tests that assert:

- stable `route-001`, `route-002` IDs;
- all six protocol rule groups exist;
- every rule evidence ID resolves;
- v2 `avoid_list` and ordered guards contain only grounded reviewed statements;
- duplicate rule IDs cannot be emitted;
- missing grounded incumbent language fails with `missing grounded incumbent_rule`;
- `## Decision Protocol` occurs before `## Task objective`;
- every rule ID and instruction occurs exactly once;
- metric, pivot, and risk text is absent from individual route subsections.

The v2 memo fixture must include evidence-linked route, metric, failure, retain/pivot, and claim-boundary statements, all using `E001`.

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m pytest tests/test_project_context_bridge.py -q`

Expected: FAIL because `--policy-version` is unknown and no decision protocol is emitted.

- [ ] **Step 3: Add grounded protocol construction**

Add parser choice with v1 default:

```python
parser.add_argument("--policy-version", choices=["v1", "v2"], default="v1")
```

Add deterministic helpers:

```python
from collections.abc import Sequence


def grounded_items(items: list[str], accepted_ids: set[str]) -> list[tuple[str, list[str]]]:
    return [(item, ids) for item in items if (ids := [value for value in evidence_ids(item) if value in accepted_ids])]


def require_grounded_rule(field: str, items: list[str], accepted_ids: set[str], keywords: Sequence[str] = ()) -> tuple[str, list[str]]:
    candidates = grounded_items(items, accepted_ids)
    if keywords:
        candidates = [row for row in candidates if any(word in row[0].lower() for word in keywords)]
    if not candidates:
        raise ValueError(f"missing grounded {field}")
    return candidates[0]
```

Build protocol inputs from reviewed sections only:

- candidate: `Recommended route candidates`;
- guards: unique grounded `Failure-mode evidence` plus grounded `do not`/`avoid` statements from recommended routes and claim boundaries, preserving source order;
- selection: `Metric evidence`;
- incumbent: grounded recommended-route item containing `retain` or `keep`;
- pivot: grounded recommended-route or failure item containing `pivot` or `switch`;
- uncertainty: grounded `Open risks and uncertainties` first, then `Claim-boundary evidence`;
- evidence universe: IDs from `evidence_registry.json`; if the registry is empty, compilation fails with `missing accepted evidence registry` rather than trusting a newly typed memo ID.

Emit IDs `candidate-001`, `guard-001..N`, `select-001`, `retain-001`, `pivot-001`, and `uncertain-001`. Never synthesize a generic rule when a source is absent.

For v2 only, replace the current hard-coded `avoid_list` with the grounded reviewed `do not`/`avoid` statements, and keep grounded failure statements in `known_failure_modes`. Assign `on_fail` deterministically: `abstain` text maps to `abstain`, `retain`/`preserve` maps to `retain_incumbent`, explicit `do not`/`invalid`/missing-prerequisite text maps to `reject_candidate`, and other grounded uncertainty maps to `require_exception`. Structural wording such as “retain, abstain, or declare an exception” may wrap a quoted reviewed uncertainty statement, but it must add no domain predicate or scientific claim.

- [ ] **Step 4: Render the protocol once and preserve v1 byte behavior**

Add:

```python
def render_decision_protocol(protocol: dict[str, object]) -> list[str]:
    rows = ["## Decision Protocol", ""]
    ordered = [
        ("Candidate", protocol["candidate_rule"]),
        *[("Guard", guard) for guard in protocol["ordered_guards"]],
        ("Selection", protocol["selection_rule"]),
        ("Incumbent", protocol["incumbent_rule"]),
        ("Pivot", protocol["pivot_rule"]),
        ("Uncertainty", protocol["uncertainty_rule"]),
    ]
    for label, rule in ordered:
        text_key = "check" if label == "Guard" else "instruction"
        rows.append(f"- **{label} `{rule['rule_id']}`:** {rule[text_key]}")
        rows.append(f"  - Evidence IDs: {', '.join(rule['evidence_ids'])}")
    return [*rows, ""]
```

For v2 route sections render only route ID, route instruction, supporting evidence IDs, and edit boundaries. Do not call the existing repeated `render_route_items()` path for v2. Leave the complete v1 branch and default output unchanged.

- [ ] **Step 5: Run GREEN and commit**

Run: `python -m pytest tests/test_project_context_bridge.py -q`

Expected: PASS for both default v1 and explicit v2.

```bash
git add scripts/compile_reviewed_memo_to_brief.py tests/test_project_context_bridge.py
git commit -m "feat: compile evidence-grounded policy ir v2"
```

### Task 4: Verify V2 Grounding And Exact Brief Rendering

**Files:**
- Modify: `scripts/verify_policy_ir_artifacts.py`
- Modify: `tests/test_verify_policy_ir_artifacts.py`

- [ ] **Step 1: Write failing verifier tests**

Create a helper that copies a valid v2 fixture, then mutate it to test:

- duplicate route/rule IDs;
- protocol evidence absent from evidence cards/registry;
- a rule omitted from the brief;
- a rule duplicated in the brief;
- altered instruction text;
- hidden labels, private metrics, selected benchmark identities, or calibration outcomes inserted into any protocol rule;
- v1 valid bundle still accepted.

```python
def test_v2_verifier_requires_each_protocol_rule_exactly_once(tmp_path: Path) -> None:
    root = write_valid_v2_bundle(tmp_path)
    brief_path = root / "agent_brief.md"
    brief_path.write_text(brief_path.read_text(encoding="utf-8") + "\n- Pivot `pivot-001`: pivot instruction\n", encoding="utf-8")
    report = verify_task_root(root)
    assert report["status"] == "failed"
    assert "protocol rule pivot-001 must appear exactly once in agent_brief.md" in report["errors"]
```

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m pytest tests/test_verify_policy_ir_artifacts.py -q`

Expected: FAIL because the verifier hard-codes v1 and does not inspect `decision_protocol`.

- [ ] **Step 3: Add version dispatch and semantic verification**

Import `validate_policy_ir_v2`. Accept both contract versions and keep every existing v1 audit. For v2:

```python
semantic_violations = validate_policy_ir_v2(policy_ir)
errors.extend(str(row["message"]) for row in semantic_violations)
for rule in flattened_protocol_rules(policy_ir["decision_protocol"]):
    rule_id = str(rule["rule_id"])
    instruction = str(rule.get("instruction") or rule.get("check"))
    if brief.count(f"`{rule_id}`") != 1:
        errors.append(f"protocol rule {rule_id} must appear exactly once in agent_brief.md")
    if brief.count(instruction) != 1:
        errors.append(f"protocol instruction {rule_id} must appear exactly once in agent_brief.md")
```

Require `## Decision Protocol` to precede `## Task objective`. Continue all evidence fingerprint, token tolerance, arm isolation, route taxonomy, generated path, and leakage audits for both versions.

- [ ] **Step 4: Run GREEN and commit**

Run: `python -m pytest tests/test_verify_policy_ir_artifacts.py -q`

Expected: PASS.

```bash
git add scripts/verify_policy_ir_artifacts.py tests/test_verify_policy_ir_artifacts.py
git commit -m "feat: verify policy ir v2 grounding"
```

### Task 5: Preserve The Primary Arm Contrast For V2

**Files:**
- Modify: `scripts/generate_arm_artifacts.py`
- Modify: `tests/test_arm_artifact_generator.py`

- [ ] **Step 1: Write failing v2 arm tests**

Generate arms from a v2 fixture and assert:

```python
assert free_manifest["evidence_fingerprint"] == verified_manifest["evidence_fingerprint"]
assert abs(free_manifest["token_count"] - verified_manifest["token_count"]) / verified_manifest["token_count"] <= 0.05
assert verified_manifest["policy_contract_version"] == "egab.policy_ir.v2"
assert free_manifest["decision_trace_required"] is True
assert verified_manifest["decision_trace_required"] is True
assert "policy_ir.json" not in free_manifest["mount_files"]
assert verified_manifest["mount_files"] == ["agent_brief.md", "policy_ir.json"]
```

Also rerun the existing v1 arm test unchanged.

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m pytest tests/test_arm_artifact_generator.py -q`

Expected: FAIL because manifests do not record policy version or shared trace burden.

- [ ] **Step 3: Add version metadata without changing matching logic**

Load `policy_ir.json` once, require version v1 or v2, and add these manifest fields:

```python
"policy_contract_version": policy_ir["contract_version"],
"decision_trace_required": policy_ir["contract_version"] == "egab.policy_ir.v2",
"decision_trace_contract_version": "egab.decision_trace.v1" if policy_ir["contract_version"] == "egab.policy_ir.v2" else None,
```

Set the same `decision_trace_required` and contract version on `NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF`; for `NO_BRIEF`, put the fields in `empty_artifact_declaration.json`. Do not include policy text in free text and do not change `evidence_fingerprint()` or `assert_matched_arm_tokens()`.

- [ ] **Step 4: Run GREEN and commit**

Run: `python -m pytest tests/test_arm_artifact_generator.py tests/test_verify_policy_ir_artifacts.py -q`

Expected: PASS.

```bash
git add scripts/generate_arm_artifacts.py tests/test_arm_artifact_generator.py
git commit -m "feat: preserve matched v2 arm artifacts"
```

### Task 6: Freeze V2 Contracts Into New Task Package Identity

**Files:**
- Modify: `scripts/prepare_external_symbolic_task.py`
- Modify: `scripts/run_external_symbolic_matrix.py`
- Modify: `scripts/audit_external_symbolic_run.py`
- Modify: `tests/test_external_symbolic_task_package.py`
- Modify: `tests/test_external_symbolic_matrix_runner.py`
- Modify: `tests/test_external_symbolic_audit.py`

- [ ] **Step 1: Write failing package identity tests**

Use a v2 source fixture and assert:

- `frozen/schemas/policy_ir.v2.schema.json` and `frozen/schemas/decision_trace.schema.json` exist;
- `policy_source_manifest.json` records `policy_contract_version` and both schema SHA-256 values;
- `campaign_identity()` returns the same schema hashes;
- the run auditor accepts and compares the v2 manifest identity fields;
- changing either frozen schema causes existing campaign-state identity rejection;
- all v1 package tests continue to pass.

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m pytest tests/test_external_symbolic_task_package.py tests/test_external_symbolic_matrix_runner.py tests/test_external_symbolic_audit.py -q`

Expected: FAIL because schema hashes are not part of the package or campaign identity.

- [ ] **Step 3: Freeze contracts and record hashes**

Keep `FROZEN_SCHEMAS` unchanged for v1. Add `V2_FROZEN_SCHEMAS = ["policy_ir.v2.schema.json", "decision_trace.schema.json"]`, read the source policy version before copying schemas, and copy that second list only for v2. Change `_copy_policy_source()` to read `policy_ir.json` and write:

```python
{
    "contract_version": "egab.symbolic_policy_source_manifest.v2",
    "policy_contract_version": policy_ir["contract_version"],
    "policy_ir_schema_sha256": _sha256_file(task_root / "frozen" / "schemas" / "policy_ir.v2.schema.json"),
    "decision_trace_schema_sha256": _sha256_file(task_root / "frozen" / "schemas" / "decision_trace.schema.json"),
    "artifacts": copied,
}
```

Only use manifest v2 for policy IR v2; keep the current manifest v1 shape for v1 sources.

Extend `campaign_identity()` and `_identity_fields()` with:

```python
"policy_contract_version",
"policy_ir_schema_sha256",
"decision_trace_schema_sha256",
```

Require all three for v2 and omit them for v1. This prevents silent identity drift while preserving old package readability.

Extend `_task_package_identity()` and `_compare_campaign_identity()` in the run auditor with the same optional-v1/required-v2 fields. A schema hash mismatch remains a top-level integrity violation, distinct from decision compliance.

- [ ] **Step 4: Run GREEN and commit**

Run: `python -m pytest tests/test_external_symbolic_task_package.py tests/test_external_symbolic_matrix_runner.py tests/test_external_symbolic_audit.py -q`

Expected: PASS.

```bash
git add scripts/prepare_external_symbolic_task.py scripts/run_external_symbolic_matrix.py scripts/audit_external_symbolic_run.py tests/test_external_symbolic_task_package.py tests/test_external_symbolic_matrix_runner.py tests/test_external_symbolic_audit.py
git commit -m "feat: freeze v2 package identities"
```

### Task 7: Add Shared Run Contract And Freeze Agent Outputs Before Scoring

**Files:**
- Modify: `scripts/run_external_symbolic_matrix.py`
- Modify: `tests/test_external_symbolic_matrix_runner.py`

- [ ] **Step 1: Write failing run-contract and scoring-independence tests**

Assert for every counted arm, including `NO_BRIEF`:

```python
assert contract["decision_unit_ids"] == ["p000", "p001"]
assert contract["decision_trace_contract"] == {
    "contract_version": "egab.decision_trace.v1",
    "schema": "decision_trace.schema.json",
    "output": "decision_trace.json",
}
assert contract["allowed_outputs"] == ["strategy.json", "round_ledger.md", "decision_trace.json"]
```

Add an execution test where `strategy.json` is valid and `decision_trace.json` is missing. Assert hidden metrics are still written, job endpoint status remains `complete`, and no synthetic trace appears. Add a mutation test proving scoring reads the frozen strategy after the framework returns. For smoke only, assert preparation writes `starter_decision_trace.json`; this fixture is copied by the agent and is never treated as scientific evidence.

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m pytest tests/test_external_symbolic_matrix_runner.py -q`

Expected: FAIL because the contract has two outputs and only the derived submission is frozen.

- [ ] **Step 3: Declare shared decision units and schema**

After copying the public manifest, derive its public formula IDs and copy the frozen decision trace schema into the workspace root. Add the contract fields shown in Step 1 for v2 only. V1 packages retain their old contract. In smoke mode only, write `starter_decision_trace.json` with one abstain decision per public ID, empty candidates, null incumbent/selection/exception, no guards/evidence, and action observation `infrastructure smoke fixture`; do not create this file for pilot or paper mode.

- [ ] **Step 4: Freeze all submitted files before endpoint execution**

Add:

```python
def _freeze_agent_outputs(workspace: Path, frozen_root: Path) -> dict[str, Path]:
    frozen_root.mkdir(parents=True, exist_ok=True)
    copied: dict[str, Path] = {}
    for name in ["strategy.json", "round_ledger.md", "decision_trace.json"]:
        source = workspace / name
        if source.is_file():
            target = frozen_root / name
            shutil.copy2(source, target)
            copied[name] = target
    return copied
```

Call it immediately after framework model/access checks and before `execute_strategy()`. Parse and execute `frozen_outputs["strategy.json"]`; continue to freeze `submission.json` before hidden scoring. Missing/invalid trace must not change strategy fallback or endpoint status.

- [ ] **Step 5: Run GREEN and commit**

Run: `python -m pytest tests/test_external_symbolic_matrix_runner.py -q`

Expected: PASS.

```bash
git add scripts/run_external_symbolic_matrix.py tests/test_external_symbolic_matrix_runner.py
git commit -m "feat: require and freeze shared decision traces"
```

### Task 8: Require The Same Trace From DeepScientist And AutoResearch

**Files:**
- Modify: `scripts/run_deepscientist_symbolic_round.py`
- Modify: `scripts/run_autoresearch_symbolic_round.py`
- Modify: `templates/deepscientist_skills/egab-symbolic-experiment/SKILL.md`
- Modify: `tests/test_deepscientist_symbolic_adapter.py`
- Modify: `tests/test_autoresearch_symbolic_adapter.py`

- [ ] **Step 1: Write failing prompt and adapter tests**

For normal v2 rounds, both prompts must name `decision_trace.json`, read `decision_unit_ids`, use local rule IDs for free text, resolve policy IDs for verified policy, and forbid private evaluator information. For smoke, assert the one allowed shell call writes all three outputs. For adapter validation, assert a missing trace appears in `trace_errors` but does not become a model or strategy error.

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m pytest tests/test_deepscientist_symbolic_adapter.py tests/test_autoresearch_symbolic_adapter.py -q`

Expected: FAIL because prompts and reports only cover strategy and ledger.

- [ ] **Step 3: Update shared execution instructions**

Use the same instruction block in both adapters:

```text
Write decision_trace.json using decision_trace.schema.json and every public decision_unit_id from run_contract.json. Record candidates, guard outcomes, selected route, select/retain/pivot/abstain action, action observation, evidence IDs, and any explicit exception. VERIFIED_POLICY_BRIEF must use policy_ir.json route/rule/evidence IDs. FREE_TEXT_BRIEF uses local rule IDs derived from its prose. Do not include hidden labels, private metrics, or evaluator information.
```

Change “two allowed outputs” to “three allowed outputs.” In the smoke command, copy `starter_strategy.json` and `starter_decision_trace.json` to their output names and write the ledger in the same one tool call. Keep the existing prohibition on inspecting or parsing the smoke contract and JSON fixtures.

- [ ] **Step 4: Report trace errors without blocking endpoint submission**

In both `validate_round_outputs()` functions, call the generic checker only when the contract declares decision trace v1. Return:

```python
"trace_errors": trace_report["violations"],
"decision_trace_status": trace_report["decision_trace_status"],
"decision_trace_path": str(workspace / "decision_trace.json"),
```

Do not include `trace_errors` in the adapter `status` expression. Strategy, model, command, and hidden-access behavior stays unchanged. Update the DeepScientist versioned skill wording to require the third output but not to add a new agent or retry path.

- [ ] **Step 5: Run GREEN and commit**

Run: `python -m pytest tests/test_deepscientist_symbolic_adapter.py tests/test_autoresearch_symbolic_adapter.py -q`

Expected: PASS.

```bash
git add scripts/run_deepscientist_symbolic_round.py scripts/run_autoresearch_symbolic_round.py templates/deepscientist_skills/egab-symbolic-experiment/SKILL.md tests/test_deepscientist_symbolic_adapter.py tests/test_autoresearch_symbolic_adapter.py
git commit -m "feat: collect shared framework decision traces"
```

### Task 9: Audit Compliance Separately From Endpoint Completion

**Files:**
- Modify: `scripts/audit_external_symbolic_run.py`
- Modify: `tests/test_external_symbolic_audit.py`

- [ ] **Step 1: Write failing audit separation tests**

Cover compliant, missing, invalid, and noncompliant traces. The central test must create valid scored metrics plus a selected failed guard and assert:

```python
assert report["status"] == "ok"
assert report["completion_status"] == "complete"
assert report["decision_trace"]["decision_trace_status"] == "noncompliant"
assert report["decision_trace"]["violation_codes"] == ["selected_failed_guard_without_exception"]
assert report["metrics_summary"]["solved_count"] == 1
assert "selected_failed_guard_without_exception" not in report["violations"]
```

Also assert a checker exception appends `decision trace checker failure` to top-level integrity violations without modifying cell files.

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m pytest tests/test_external_symbolic_audit.py -q`

Expected: FAIL because the auditor has no decision trace section.

- [ ] **Step 3: Add independent trace audit**

Implement:

```python
def _audit_decision_trace(run_root: Path, workspace: Path, contract: dict[str, Any]) -> dict[str, Any]:
    trace_path = run_root / "frozen" / "decision_trace.json"
    trace: object | None = None
    if trace_path.is_file():
        try:
            trace = _load_json(trace_path)
        except json.JSONDecodeError:
            trace = "__invalid_json__"
    policy_ir = None
    if contract.get("arm") == "VERIFIED_POLICY_BRIEF":
        policy_ir = _load_json(workspace / "egab_mount" / "policy_ir.json")
    return audit_decision_trace(
        trace,
        decision_unit_ids=list(contract.get("decision_unit_ids", [])),
        expected_arm=str(contract.get("arm", "")),
        expected_round=int(contract.get("round", 0)),
        policy_ir=policy_ir,
    )
```

The non-object sentinel produces deterministic `invalid_trace_root` status, while a genuinely absent file passes `None` and produces `missing`. Audit only the frozen submitted trace, never the mutable workspace copy. Put the result under `report["decision_trace"]`. Add a “Decision Trace” section to markdown. Compliance violations stay outside top-level `violations` and `status`; only checker/runtime failures affect audit integrity.

- [ ] **Step 4: Run GREEN and commit**

Run: `python -m pytest tests/test_external_symbolic_audit.py -q`

Expected: PASS.

```bash
git add scripts/audit_external_symbolic_run.py tests/test_external_symbolic_audit.py
git commit -m "feat: audit decision compliance independently"
```

### Task 10: Add Mechanism Metrics And Promotion Gates

**Files:**
- Modify: `scripts/analyze_external_symbolic_experiment.py`
- Modify: `schemas/symbolic_analysis.schema.json`
- Modify: `tests/test_external_symbolic_analysis.py`

- [ ] **Step 1: Write failing mechanism-analysis tests**

Extend `_known_effect_rows()` with one `decision_trace` audit per unique cell. Test exact outputs:

- valid decision-trace rate;
- policy adoption rate by arm;
- guard violation and unsupported pivot totals;
- retention rate under uncertainty;
- exception rate;
- route decision changes by round;
- verified-minus-free-text endpoint delta split by compliant/noncompliant verified decisions;
- promotion fails on any trace contract or compliance violation even when endpoint delta is positive.

```python
assert report["mechanism_metrics"]["valid_decision_trace_rate"] == 1.0
assert report["promotion_gate"]["criteria"]["zero_decision_trace_contract_failures"] is True
assert report["promotion_gate"]["criteria"]["zero_decision_compliance_violations"] is False
assert report["promotion_gate"]["passed"] is False
```

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m pytest tests/test_external_symbolic_analysis.py -q`

Expected: FAIL because the report has no `mechanism_metrics`.

- [ ] **Step 3: Aggregate one trace audit per cell**

Add `_decision_trace_audits(cells)` that takes the first non-null `decision_trace` object from each cell and verifies repeated copies are equal. Add `_mechanism_metrics(cells, units)` returning:

```python
{
    "audited_cell_count": int,
    "valid_decision_trace_rate": float,
    "policy_adoption_rate_by_arm": dict[str, float | None],
    "guard_violation_count": int,
    "unsupported_pivot_count": int,
    "incumbent_retention_rate_under_uncertainty": float | None,
    "exception_rate": float | None,
    "route_decision_changes_by_round": dict[str, int],
    "endpoint_delta_by_verified_compliance": {
        "compliant": {"paired_units": int, "mean_auc4_delta": float | None},
        "noncompliant": {"paired_units": int, "mean_auc4_delta": float | None}
    },
    "trace_contract_failure_count": int,
    "compliance_violation_count": int
}
```

Count route changes only between consecutive rounds for the same framework, repetition, arm, and public unit. Join `decision_records.unit_id` to symbolic `problem` only in this task-specific analyzer; do not add symbolic meaning to the generic checker.

- [ ] **Step 4: Extend schema, report, markdown, and gates**

Require `mechanism_metrics` in `symbolic_analysis.schema.json`. Add:

```python
criteria["zero_decision_trace_contract_failures"] = mechanism["trace_contract_failure_count"] == 0
criteria["zero_decision_compliance_violations"] = mechanism["compliance_violation_count"] == 0
```

Render mechanism metrics separately from endpoint findings and retain the claim boundary that compliance cannot rescue a worse endpoint result.

- [ ] **Step 5: Run GREEN and commit**

Run: `python -m pytest tests/test_external_symbolic_analysis.py -q`

Expected: PASS.

```bash
git add scripts/analyze_external_symbolic_experiment.py schemas/symbolic_analysis.schema.json tests/test_external_symbolic_analysis.py
git commit -m "feat: report egab decision mechanisms"
```

### Task 11: Add New V2 Assets, Documentation, And Release Checks

**Files:**
- Create: `benchmarks/external_symbolic_policy/policy_source_v2/evidence_registry.json`
- Create: `benchmarks/external_symbolic_policy/policy_source_v2/reviewed_memo_v2.md`
- Create: `benchmarks/external_symbolic_policy/policy_source_v2/task_context.json`
- Create: generated files under `benchmarks/external_symbolic_policy/policy_source_v2/`
- Create: `examples/minimal/task_v2/` fixture files
- Modify: `pyproject.toml`
- Modify: `scripts/check_repository_manifest.py`
- Modify: `scripts/check_wheel_build.py`
- Modify: `tests/test_repository_manifest.py`
- Modify: `tests/test_wheel_build.py`
- Modify: `tests/test_installable_cli.py`
- Modify: `tests/test_external_symbolic_policy_source.py`
- Modify: `README.md`
- Modify: `docs/evidence-to-policy-compiler.md`
- Modify: `docs/repository-map.md`
- Modify: `docs/experiments/external-symbolic-policy-20260711.md`

- [ ] **Step 1: Write failing repository and wheel assertions**

Require both schemas, `scripts/decision_protocol.py`, the v2 policy source, and the minimal v2 fixture in manifest and wheel suffix lists. Assert the old `benchmarks/external_symbolic_policy/policy_source/policy_ir.json` SHA-256 remains the frozen v1 hash recorded before edits. Add v2 source tests that resolve every rule/evidence ID and scan all protocol text for selected formulas, private labels, private metrics, and calibration outcomes.

- [ ] **Step 2: Run tests and verify RED**

Run: `python -m pytest tests/test_repository_manifest.py tests/test_wheel_build.py tests/test_installable_cli.py -q`

Expected: FAIL because v2 assets are not listed or packaged.

- [ ] **Step 3: Generate new v2 source assets without editing v1 assets**

Copy reviewed source material into `policy_source_v2`. Mechanically split or reorder existing reviewed statements only where needed for unambiguous incumbent and uncertainty rules; add no new evidence claim, route, metric, or benchmark information. Generate with:

```bash
python scripts/compile_reviewed_memo_to_brief.py benchmarks/external_symbolic_policy/policy_source_v2 --policy-version v2 --overwrite
python scripts/generate_arm_artifacts.py examples/minimal/task_v2 --overwrite
```

Run `verify_task_root()` on both new roots. Record SHA-256 hashes for v1 source files before and after generation and require equality. Do not regenerate `examples/minimal/task/` or the v1 benchmark source.

- [ ] **Step 4: Document exact compatibility and causal boundaries**

Document:

- v1 remains default and readable;
- v2 requires explicit compilation and does not rewrite v1;
- all counted arms write the same trace;
- trace failure is audit-only and endpoint scoring remains unchanged;
- compliance is a mechanism metric, not endpoint evidence;
- `pilot_c1` remains immutable negative development evidence;
- no evaluation split has been launched or inspected for v2.

Add explicit `pyproject.toml` data-file entries for `benchmarks/external_symbolic_policy/policy_source_v2` and `examples/minimal/task_v2`; the existing `schemas/*.json` pattern already carries both schemas. Update package checks for the new schemas, module, CLI entrypoint, and assets; do not add a new runtime dependency.

- [ ] **Step 5: Run GREEN and commit**

Run:

```bash
python -m pytest tests/test_repository_manifest.py tests/test_wheel_build.py tests/test_installable_cli.py -q
python scripts/check_repository_manifest.py
python scripts/check_wheel_build.py
```

Expected: all tests PASS; repository manifest reports passed; wheel reports `missing_required_suffixes: []`.

```bash
git add pyproject.toml schemas scripts tests benchmarks/external_symbolic_policy/policy_source_v2 examples/minimal/task_v2 README.md docs/evidence-to-policy-compiler.md docs/repository-map.md docs/experiments/external-symbolic-policy-20260711.md
git commit -m "docs: publish egab decision protocol v2 assets"
```

### Task 12: Full Verification And No-Launch Dry Run

**Files:**
- Create outside git: `D:\My work\egab_runs\external_symbolic_policy_20260711\task_package_v3\external_symbolic_task`
- Create outside git: `D:\My work\egab_runs\external_symbolic_policy_20260711\dry_run_v2.json`
- Modify only if verification exposes a defect: files owned by Tasks 1-11, with a focused regression test first

- [ ] **Step 1: Run focused v2 suites**

Run:

```bash
python -m pytest tests/test_decision_protocol.py tests/test_decision_trace.py tests/test_project_context_bridge.py tests/test_verify_policy_ir_artifacts.py tests/test_validate_egab_contracts.py tests/test_arm_artifact_generator.py tests/test_external_symbolic_task_package.py tests/test_external_symbolic_matrix_runner.py tests/test_deepscientist_symbolic_adapter.py tests/test_autoresearch_symbolic_adapter.py tests/test_external_symbolic_audit.py tests/test_external_symbolic_analysis.py -q
```

Expected: all selected tests PASS.

- [ ] **Step 2: Run repository verification and classify known Windows failures**

Run:

```bash
python -m pytest tests -q
python scripts/check_doc_links.py
python scripts/check_repository_manifest.py
python scripts/check_wheel_build.py
git diff --check
git status --short
```

Expected: no new failure beyond the previously recorded 13 Windows/POSIX assumptions (`venv/bin/python`, missing `make`/`bash`, and path separator assertions). If the failure set changes, stop before package generation and add a focused regression test for each v2-related failure.

- [ ] **Step 3: Generate a new package with a new identity**

Use the unchanged frozen source catalog and development/evaluation split definitions, but a new output root and v2 policy source:

```bash
python scripts/prepare_external_symbolic_task.py --source-catalog benchmarks/external_symbolic_policy/source_catalog.json --selection-audit benchmarks/external_symbolic_policy/selection_audit.json --policy-source benchmarks/external_symbolic_policy/policy_source_v2 --output-root "D:\My work\egab_runs\external_symbolic_policy_20260711\task_package_v3"
```

Expected: package verification `ok`; v2 policy and trace schema hashes present; every frozen hash valid; no file under `pilot_c1` changed.

- [ ] **Step 4: Write a no-launch dry run only**

Run:

```bash
python scripts/run_external_symbolic_matrix.py --mode pilot --dry-run --task-root "D:\My work\egab_runs\external_symbolic_policy_20260711\task_package_v3\external_symbolic_task" --local-run-root "D:\My work\egab_runs\external_symbolic_policy_20260711\campaign_v2_unlaunched" --remote-run-root /local/egab_runs/external_symbolic_policy_v2 --output "D:\My work\egab_runs\external_symbolic_policy_20260711\dry_run_v2.json"
```

Expected: eight planned jobs, new policy/schema identity fields on every job, and zero job workspaces or model processes created. Do not pass `--execute`.

- [ ] **Step 5: Record the implementation gate and commit**

Append exact test counts, known platform failures, package hashes, dry-run hash, and `campaign_status: not_launched` to `docs/experiments/external-symbolic-policy-20260711.md`.

```bash
git add docs/experiments/external-symbolic-policy-20260711.md
git commit -m "docs: verify egab v2 no-launch package"
```

The implementation ends here. A counted development campaign requires a separate explicit frozen experiment decision; evaluation remains untouched.
