# EGAB V4 Executable Route Menu Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an opt-in, evidence-provenanced executable route menu that changes verified-policy agent behavior through public route-to-action checks while preserving v1/v2/v3 packages, endpoint scoring, and the no-retry experiment contract.

**Architecture:** A domain-neutral set-constraint module audits opaque action tags. The symbolic adapter owns tag vocabulary, action description, and route compilation. Policy IR v3 separates control statements from selectable routes by requiring `action_constraints` only on executable routes; decision trace v2 and action binding v1 remain unchanged. Both framework adapters expose one public preflight helper, while the runner and independent auditor recompute compatibility from frozen output.

**Tech Stack:** Python 3.10+, standard-library `json`/`argparse`/`hashlib`, JSON Schema 2020-12, pytest, existing DeepScientist and AutoResearch adapters, Windows PowerShell for production preflight.

---

## Non-Negotiable Invariants

- Use RED/GREEN TDD for every production behavior.
- Do not change any evaluator, benchmark split, private data, endpoint metric, or symbolic executor.
- Do not mutate `pilot_c1`, `pilot_v2_c1`, or task packages v1-v4.
- Do not add a critic, supervisor, model call, retry, prompt repair, or selective rerun.
- Do not place symbolic vocabulary in `scripts/route_action_constraints.py`.
- Keep endpoint scoring independent from trace, action-binding, and route-action compliance.
- Do not create a counted campaign root or use `--execute` for the development matrix.

## File Map

- Create `scripts/route_action_constraints.py`: generic four-operation set evaluator and aggregate report.
- Create `scripts/symbolic_route_action.py`: symbolic action tags, evidence-route compiler, and public helper CLI.
- Create `schemas/policy_ir.v3.schema.json`: v2 policy plus optional route action constraints.
- Create `tests/test_route_action_constraints.py`: generic RED/GREEN contract tests and vocabulary isolation.
- Create `tests/test_symbolic_route_action.py`: symbolic tags, route compilation, and helper tests.
- Modify `scripts/compile_reviewed_memo_to_brief.py`: emit Policy IR v3 through a selected adapter.
- Modify `scripts/decision_protocol.py`: validate Policy IR v3 and merge route-action findings into decision audits.
- Modify `scripts/validate_egab_contracts.py`: accept and verify Policy IR v3.
- Modify `scripts/prepare_external_symbolic_task.py`: opt-in source-manifest v4 and frozen helper files.
- Modify `scripts/run_external_symbolic_matrix.py`: v4 identity, workspace contract, and frozen compatibility audit.
- Modify `scripts/run_deepscientist_symbolic_round.py`: shared v4 instruction and local preflight.
- Modify `scripts/run_autoresearch_symbolic_round.py`: shared v4 instruction and local preflight.
- Modify `scripts/audit_external_symbolic_run.py`: independent route-action recomputation and identity checks.
- Modify focused tests beside each existing module; preserve all legacy assertions.
- Modify repository/wheel checks and four documentation surfaces only after behavior is green.

## Task 1: Generic Route-Action Set Contract

**Files:**
- Create: `scripts/route_action_constraints.py`
- Create: `tests/test_route_action_constraints.py`

- [ ] **Step 1: Write failing generic contract tests**

Create `tests/test_route_action_constraints.py` with these cases:

```python
from pathlib import Path

from scripts.route_action_constraints import audit_route_actions


def policy() -> dict:
    return {
        "contract_version": "egab.policy_ir.v3",
        "route_clusters": [
            {"route_id": "control-001", "supporting_evidence_ids": ["E1"]},
            {
                "route_id": "route-001",
                "supporting_evidence_ids": ["E1"],
                "action_constraints": {
                    "contract_version": "egab.route_action_constraints.v1",
                    "adapter_id": "example.tags.v1",
                    "require_any": ["kind:a", "kind:b"],
                    "require_all": ["budget:small"],
                    "forbid": ["risk:unsafe"],
                    "exception_required_for_any": ["kind:b"],
                },
            },
        ],
    }


def decision(route_id: str, exception: object = None) -> dict:
    return {
        "unit_id": "u1",
        "selected_route_id": route_id,
        "action": "select",
        "exception": exception,
    }


def test_compatible_action_passes() -> None:
    report = audit_route_actions(
        [decision("route-001")],
        ["u1"],
        policy(),
        {"u1": {"kind:a", "budget:small"}},
        required=True,
    )
    assert report["route_action_status"] == "compatible"
    assert report["route_action_compatibility_rate"] == 1.0


def test_control_route_and_forbidden_tag_fail() -> None:
    control = audit_route_actions(
        [decision("control-001")],
        ["u1"],
        policy(),
        {"u1": {"kind:a", "budget:small"}},
        required=True,
    )
    forbidden = audit_route_actions(
        [decision("route-001")],
        ["u1"],
        policy(),
        {"u1": {"kind:a", "budget:small", "risk:unsafe"}},
        required=True,
    )
    assert "unselectable_route" in control["route_action_violation_codes"]
    assert "forbidden_action_tag" in forbidden["route_action_violation_codes"]


def test_deferred_tag_requires_grounded_exception() -> None:
    missing = audit_route_actions(
        [decision("route-001")],
        ["u1"],
        policy(),
        {"u1": {"kind:b", "budget:small"}},
        required=True,
    )
    grounded = audit_route_actions(
        [
            decision(
                "route-001",
                {"rule_ids": ["r1"], "rationale": "public trigger", "evidence_ids": ["E1"]},
            )
        ],
        ["u1"],
        policy(),
        {"u1": {"kind:b", "budget:small"}},
        required=True,
    )
    assert missing["route_action_status"] == "exception_required"
    assert grounded["route_action_status"] == "compatible"
    assert grounded["route_action_exception_count"] == 1


def test_nonrequired_path_and_generic_source_vocabulary() -> None:
    report = audit_route_actions([], [], None, None, required=False)
    assert report["route_action_status"] == "not_required"
    source = (Path(__file__).parents[1] / "scripts" / "route_action_constraints.py").read_text()
    for forbidden in ["formula", "family", "strategy", "symbolic", "max_terms"]:
        assert forbidden not in source.lower()
```

- [ ] **Step 2: Run the tests and verify RED**

Run:

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests\test_route_action_constraints.py -q
```

Expected: collection fails because `scripts.route_action_constraints` does not exist.

- [ ] **Step 3: Implement the minimal generic module**

Create `scripts/route_action_constraints.py` with these public constants and function:

```python
ROUTE_ACTION_CONTRACT = "egab.route_action_constraints.v1"
CONSTRAINT_FIELDS = (
    "require_any",
    "require_all",
    "forbid",
    "exception_required_for_any",
)


def audit_route_actions(
    decisions: object,
    required_units: list[str],
    policy_ir: dict[str, object] | None,
    action_tags: dict[str, set[str]] | None,
    *,
    required: bool,
) -> dict[str, object]:
```

Implement the following exact behavior:

- `required=False` returns `not_required`, zero counts, `None` rate, and no violations.
- A non-list decision payload, absent policy, or absent action tag map returns `invalid` with `invalid_route_action_input`.
- A selectable route is a `route_clusters` row with a valid `action_constraints` object.
- An abstaining decision with `selected_route_id == None` is recorded but not checked; when every required unit abstains validly, overall status is `compatible` and the compatibility rate is `None`.
- Validate the contract version, non-empty adapter ID, list-of-unique-string fields, and reject overlap between `forbid` and either required field.
- Reject a policy whose selectable routes declare more than one adapter ID.
- `require_any` passes when empty or when at least one tag is present.
- `require_all` passes when every tag is present.
- `forbid` passes when no tag is present.
- `exception_required_for_any` passes when no deferred tag is present or when the decision contains an object-valued exception with non-empty `rule_ids`, `rationale`, and `evidence_ids`.
- Use only these violation codes: `missing_decision_unit`, `missing_action_tags`, `missing_selected_route`, `unselectable_route`, `invalid_action_constraints`, `missing_required_action_tag`, `missing_required_action_tags`, `forbidden_action_tag`, and `route_action_exception_required`.
- Overall status precedence is `invalid`, `missing`, `incompatible`, `exception_required`, then `compatible`.
- Return `route_action_checked_count`, `route_action_compatible_count`, `route_action_exception_count`, `route_action_compatibility_rate`, `route_action_violation_codes`, `route_action_violations`, and one record per checked unit.

- [ ] **Step 4: Run RED/GREEN verification**

Fix only the implementation until the first correct failure is replaced by a clean pass:

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests\test_route_action_constraints.py -q
```

Expected: `4 passed`.

- [ ] **Step 5: Commit the generic layer**

```powershell
git add scripts/route_action_constraints.py tests/test_route_action_constraints.py
git commit -m "feat: add generic route action constraints"
```

## Task 2: Symbolic Tag Adapter and Public Helper

**Files:**
- Create: `scripts/symbolic_route_action.py`
- Create: `tests/test_symbolic_route_action.py`
- Modify: `scripts/symbolic_action_binding.py`
- Modify: `tests/test_symbolic_action_binding.py`

- [ ] **Step 1: Write failing symbolic adapter tests**

Create `tests/test_symbolic_route_action.py` with tests for these exact APIs:

```python
import json

from scripts.symbolic_route_action import (
    SYMBOLIC_TAG_ADAPTER_ID,
    action_vocabulary,
    compile_route_constraints,
    describe_actions,
    main,
)
from scripts.symbolic_strategy_contract import fallback_strategy


def test_symbolic_action_tags_are_deterministic() -> None:
    strategy = fallback_strategy(["p000"], 1)
    row = strategy["formula_strategies"][0]
    row.update(family="ratio", structure="separable_ratio", max_terms=3)
    first = describe_actions(strategy, ["p000"])
    second = describe_actions(json.loads(json.dumps(strategy)), ["p000"])
    assert first == second
    assert first["p000"] >= {"family:ratio", "structure:separable_ratio", "terms:small"}
    assert first["p000"] <= action_vocabulary()


def test_symbolic_route_compiler_emits_bounded_constraints() -> None:
    route = {
        "route_id": "route-003",
        "route": "E_AIF_2019: Compare product and ratio before broader rational search.",
        "supporting_evidence_ids": ["E_AIF_2019"],
    }
    constraints = compile_route_constraints(route)
    assert constraints == {
        "contract_version": "egab.route_action_constraints.v1",
        "adapter_id": SYMBOLIC_TAG_ADAPTER_ID,
        "require_any": ["family:product", "family:ratio", "family:rational"],
        "require_all": [],
        "forbid": [],
        "exception_required_for_any": ["family:rational"],
    }


def test_symbolic_route_compiler_abstains_without_action_terms() -> None:
    route = {
        "route_id": "control-001",
        "route": "Retain an improving incumbent after public feedback.",
        "supporting_evidence_ids": ["E1"],
    }
    assert compile_route_constraints(route) is None


def test_public_helper_reports_action_and_route_compatibility(tmp_path, capsys) -> None:
    strategy = fallback_strategy(["p000"], 1)
    strategy["formula_strategies"][0].update(family="ratio", structure="separable_ratio")
    policy = {
        "contract_version": "egab.policy_ir.v3",
        "route_clusters": [
            {
                "route_id": "route-003",
                "supporting_evidence_ids": ["E1"],
                "action_constraints": compile_route_constraints(
                    {
                        "route_id": "route-003",
                        "route": "Compare product and ratio before broader rational search.",
                        "supporting_evidence_ids": ["E1"],
                    }
                ),
            }
        ],
    }
    trace = {
        "decisions": [
            {"unit_id": "p000", "selected_route_id": "route-003", "action": "select", "exception": None}
        ]
    }
    files = {
        "strategy": strategy,
        "manifest": {"problems": [{"formula_id": "p000"}]},
        "policy": policy,
        "trace": trace,
    }
    paths = {}
    for name, payload in files.items():
        paths[name] = tmp_path / f"{name}.json"
        paths[name].write_text(json.dumps(payload), encoding="utf-8")
    assert main(
        [
            "--strategy", str(paths["strategy"]),
            "--public-manifest", str(paths["manifest"]),
            "--policy-ir", str(paths["policy"]),
            "--decision-trace", str(paths["trace"]),
        ]
    ) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["route_action_report"]["route_action_status"] == "compatible"
    assert set(payload["action_ids"]) == {"p000"}
    assert payload["action_tags"]["p000"] == sorted(payload["action_tags"]["p000"])
```

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests\test_symbolic_route_action.py -q
```

Expected: collection fails because `scripts.symbolic_route_action` does not exist.

- [ ] **Step 3: Implement the symbolic adapter**

Create `scripts/symbolic_route_action.py` with:

```python
SYMBOLIC_TAG_ADAPTER_ID = "external_symbolic.strategy-tags.v1"
FAMILIES = (
    "linear", "polynomial", "product", "ratio", "rational", "exp_log",
    "trigonometric", "separable", "ode_polynomial",
)
STRUCTURES = (
    "additive", "multiplicative", "separable_product", "separable_ratio",
    "composed_unary", "low_order_dynamics",
)
TRANSFORMS = ("identity", "sqrt", "log", "exp", "sin", "cos", "abs")
```

Implement these behaviors:

- `action_vocabulary()` returns family, structure, transform, `terms:small`, `terms:large`, `interactions:none`, `interactions:present`, and fit-constant tags.
- `describe_actions()` calls the existing strategy validator, emits one set per formula ID, and classifies `max_terms <= 4` as `terms:small`.
- `compile_route_constraints()` uses whole-token matching for family names. It returns `None` when no family appears.
- The phrase `small term budget` adds `terms:small` to `require_all`.
- Regex `r"\buse\s+([a-z_]+)\s+only\s+when\b"` and family names after the word `before` add those family tags to `exception_required_for_any`.
- Every emitted tag must belong to `action_vocabulary()`; otherwise raise `ValueError("unknown symbolic action tag")`.
- The public helper rejects any selectable policy route whose adapter ID differs from `SYMBOLIC_TAG_ADAPTER_ID`.
- `main(argv)` loads strategy, public manifest, policy, and a draft trace; prints sorted action IDs, sorted action tags, and the result of `audit_route_actions(decisions, formula_ids, policy, action_tags, required=True)`.
- Reuse `extract_action_bindings()` from `scripts.symbolic_action_binding`; do not change its existing CLI output.

- [ ] **Step 4: Run adapter and legacy binding tests**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests\test_symbolic_route_action.py tests\test_symbolic_action_binding.py -q
```

Expected: all tests pass and the legacy binding helper still prints only the unit-to-action-ID map.

- [ ] **Step 5: Commit the adapter**

```powershell
git add scripts/symbolic_route_action.py scripts/symbolic_action_binding.py tests/test_symbolic_route_action.py tests/test_symbolic_action_binding.py
git commit -m "feat: describe symbolic route actions"
```

## Task 3: Policy IR V3 Compilation and Validation

**Files:**
- Create: `schemas/policy_ir.v3.schema.json`
- Modify: `scripts/compile_reviewed_memo_to_brief.py`
- Modify: `scripts/validate_egab_contracts.py`
- Modify: `tests/test_project_context_bridge.py`
- Modify: `tests/test_validate_egab_contracts.py`

- [ ] **Step 1: Add failing Policy IR v3 tests**

Add a production-shaped compiler fixture with five routes matching the frozen symbolic memo. Invoke the compiler from the test with:

```python
completed = subprocess.run(
    [
        sys.executable,
        str(COMPILE_MEMO_SCRIPT),
        str(tmp_path),
        "--policy-version",
        "v3",
        "--route-action-adapter",
        "external_symbolic.strategy-tags.v1",
        "--overwrite",
    ],
    stdout=subprocess.PIPE,
    stderr=subprocess.PIPE,
    text=True,
)
assert completed.returncode == 0, completed.stderr
```

Assert:

```python
assert policy["contract_version"] == "egab.policy_ir.v3"
selectable = [row["route_id"] for row in policy["route_clusters"] if "action_constraints" in row]
assert selectable == ["route-002", "route-003", "route-004"]
assert "action_constraints" not in policy["route_clusters"][0]
assert "action_constraints" not in policy["route_clusters"][4]
assert policy["route_clusters"][2]["action_constraints"]["exception_required_for_any"] == [
    "family:rational"
]
```

Add a CLI failure test asserting `--policy-version v3` without `--route-action-adapter` exits nonzero with `v3 requires --route-action-adapter`.

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests\test_project_context_bridge.py tests\test_validate_egab_contracts.py -q
```

Expected: the compiler rejects policy version `v3`.

- [ ] **Step 3: Add the schema and compiler dispatch**

Create `schemas/policy_ir.v3.schema.json` by preserving all v2 fields and applying these exact semantic changes:

```json
{
  "$id": "egab.policy_ir.schema.v3",
  "properties": {
    "contract_version": {"const": "egab.policy_ir.v3"}
  },
  "$defs": {
    "actionConstraints": {
      "type": "object",
      "required": [
        "contract_version", "adapter_id", "require_any", "require_all",
        "forbid", "exception_required_for_any"
      ],
      "properties": {
        "contract_version": {"const": "egab.route_action_constraints.v1"},
        "adapter_id": {"type": "string", "minLength": 1},
        "require_any": {"type": "array", "uniqueItems": true, "items": {"type": "string", "minLength": 1}},
        "require_all": {"type": "array", "uniqueItems": true, "items": {"type": "string", "minLength": 1}},
        "forbid": {"type": "array", "uniqueItems": true, "items": {"type": "string", "minLength": 1}},
        "exception_required_for_any": {"type": "array", "uniqueItems": true, "items": {"type": "string", "minLength": 1}}
      },
      "additionalProperties": false
    }
  }
}
```

Merge `action_constraints: {"$ref": "#/$defs/actionConstraints"}` into each route-cluster item. Do not require it for control statements.

In `compile_reviewed_memo_to_brief.py`:

- add `POLICY_IR_V3_CONTRACT_VERSION = "egab.policy_ir.v3"`;
- add `v3` to `--policy-version` choices;
- add `--route-action-adapter` with the single supported value `external_symbolic.strategy-tags.v1`;
- build v2 first, then call `build_policy_ir_v3(policy, compile_route_constraints)`;
- treat a route as a control statement when its complete route text occurs inside a decision-protocol instruction or guard check;
- call the adapter only for non-control routes;
- require at least one selectable route;
- render only selectable routes under `Preferred route` and `Allowed alternatives`; control statements remain only in `Decision Protocol`.

In `validate_egab_contracts.py`, accept v3, validate the new schema, and require at least one constrained route.

- [ ] **Step 4: Run compiler, schema, and legacy tests**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests\test_project_context_bridge.py tests\test_validate_egab_contracts.py tests\test_decision_protocol.py -q
```

Expected: all tests pass for v1, v2, and v3.

- [ ] **Step 5: Commit Policy IR v3**

```powershell
git add schemas/policy_ir.v3.schema.json scripts/compile_reviewed_memo_to_brief.py scripts/validate_egab_contracts.py tests/test_project_context_bridge.py tests/test_validate_egab_contracts.py
git commit -m "feat: compile executable route policies"
```

## Task 4: Decision Audit Integration

**Files:**
- Modify: `scripts/decision_protocol.py`
- Modify: `tests/test_decision_protocol.py`
- Modify: `tests/test_decision_trace.py`

- [ ] **Step 1: Add failing integrated audit tests**

Add a `minimal_policy_v3()` fixture with one control route and one constrained route. Add tests that pass `expected_action_tags={"unit-001": {"kind:a", "budget:small"}}` into `audit_decision_trace()` and assert:

```python
assert report["decision_trace_status"] == "compliant"
assert report["route_action_status"] == "compatible"
assert report["route_action_compatibility_rate"] == 1.0
```

Add separate tests asserting:

- selecting the control route yields `unselectable_route` and `noncompliant`;
- a deferred tag without exception yields `route_action_exception_required`;
- the same deferred tag with a valid policy rule/evidence exception is compliant;
- `FREE_TEXT_BRIEF` reports `route_action_status == "not_required"`;
- a v2 verified policy remains on the legacy `not_required` path.

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests\test_decision_protocol.py tests\test_decision_trace.py -q
```

Expected: `audit_decision_trace()` rejects `expected_action_tags`.

- [ ] **Step 3: Integrate without changing trace schema**

In `scripts/decision_protocol.py`:

```python
POLICY_IR_V3 = "egab.policy_ir.v3"
```

Add `validate_policy_ir_v3()` that reuses v2 rule/evidence validation, accepts v3 version, validates every action-constraint object, and requires at least one selectable route.

Extend the audit signature:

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
    expected_action_tags: dict[str, set[str]] | None = None,
) -> dict[str, object]:
```

For verified Policy IR v3, resolve `policy_routes` only from constrained routes and call `audit_route_actions(decisions, required_units, policy_ir, expected_action_tags, required=True)`. For all other arms and policy versions, call the same function with `required=False`. Merge route-action violations after trace and action-binding violations. A route-action violation makes `decision_trace_status` noncompliant but never changes `trace_valid` when JSON shape is valid.

Extend `_empty_report()` and every early-return branch with the complete not-required or failed route-action report so callers always receive stable route-action keys.

Add CLI option `--expected-action-tags`; load a JSON object of unit IDs to string arrays and convert arrays to sets before auditing.

- [ ] **Step 4: Run focused decision suites**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests\test_route_action_constraints.py tests\test_decision_protocol.py tests\test_decision_trace.py tests\test_validate_egab_contracts.py -q
```

Expected: all tests pass with unchanged v1/v2 action-binding assertions.

- [ ] **Step 5: Commit decision integration**

```powershell
git add scripts/decision_protocol.py tests/test_decision_protocol.py tests/test_decision_trace.py
git commit -m "feat: audit route action compatibility"
```

## Task 5: Opt-In V4 Package and Identity

**Files:**
- Modify: `scripts/prepare_external_symbolic_task.py`
- Modify: `scripts/run_external_symbolic_matrix.py`
- Modify: `scripts/audit_external_symbolic_run.py`
- Modify: `tests/test_external_symbolic_task_package.py`
- Modify: `tests/test_external_symbolic_matrix_runner.py`
- Modify: `tests/test_external_symbolic_audit.py`

- [ ] **Step 1: Add failing v4 package and identity tests**

Add `_prepare_v4_task()` using `route_action_policy=True`. Assert the package manifest contains:

```python
assert manifest["contract_version"] == "egab.symbolic_policy_source_manifest.v4"
assert manifest["policy_contract_version"] == "egab.policy_ir.v3"
assert manifest["decision_trace_contract_version"] == "egab.decision_trace.v2"
assert manifest["action_binding_contract_version"] == "egab.action_binding.v1"
assert manifest["route_action_contract_version"] == "egab.route_action_constraints.v1"
assert manifest["route_action_adapter_id"] == "external_symbolic.strategy-tags.v1"
assert manifest["route_action_source_artifact"] == "strategy.json"
```

Assert the frozen hash manifest contains:

```text
frozen/scripts/action_binding.py
frozen/scripts/route_action_constraints.py
frozen/scripts/symbolic_action_binding.py
frozen/scripts/symbolic_route_action.py
frozen/schemas/decision_trace.v2.schema.json
frozen/schemas/policy_ir.v3.schema.json
```

Add campaign-state and run-audit tests that alter each route-action identity field and expect rejection.

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests\test_external_symbolic_task_package.py tests\test_external_symbolic_matrix_runner.py tests\test_external_symbolic_audit.py -q
```

Expected: `prepare_task()` rejects `route_action_policy`.

- [ ] **Step 3: Implement explicit package v4 opt-in**

Add `route_action_policy: bool = False` and `--route-action-policy`. When enabled:

- require source `policy_ir.json` version `egab.policy_ir.v3`;
- imply action binding without altering the existing explicit v3 path;
- freeze the four scripts and two versioned schemas listed above;
- write source manifest v4 with all tested identities;
- reject any policy route whose action-constraint adapter differs from the manifest route-action adapter;
- include route-action fields in dry run, campaign state, job identity, run contract, and run audit;
- copy `symbolic_route_action.py` and `route_action_constraints.py` into each workspace;
- add this run-contract object only when `job.arm == "VERIFIED_POLICY_BRIEF"`:

```python
"route_action_contract": {
    "contract_version": "egab.route_action_constraints.v1",
    "adapter_id": "external_symbolic.strategy-tags.v1",
    "source_artifact": "strategy.json",
    "policy_artifact": "egab_mount/policy_ir.json",
    "helper": [
        "python", "symbolic_route_action.py",
        "--strategy", "strategy.json",
        "--public-manifest", "public/manifest.json",
        "--policy-ir", "egab_mount/policy_ir.json",
        "--decision-trace", "decision_trace.json"
    ],
}
```

Do not change v1-v3 manifest branching or copied files.

- [ ] **Step 4: Run package and identity suites**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests\test_external_symbolic_task_package.py tests\test_external_symbolic_matrix_runner.py tests\test_external_symbolic_audit.py -q
```

Expected: all package versions pass and altered v4 identities fail closed.

- [ ] **Step 5: Commit package v4**

```powershell
git add scripts/prepare_external_symbolic_task.py scripts/run_external_symbolic_matrix.py scripts/audit_external_symbolic_run.py tests/test_external_symbolic_task_package.py tests/test_external_symbolic_matrix_runner.py tests/test_external_symbolic_audit.py
git commit -m "feat: freeze executable route packages"
```

## Task 6: DeepScientist and AutoResearch Instructions

**Files:**
- Modify: `scripts/run_deepscientist_symbolic_round.py`
- Modify: `scripts/run_autoresearch_symbolic_round.py`
- Modify: `templates/deepscientist_skills/egab-symbolic-experiment/SKILL.md`
- Modify: `tests/test_deepscientist_symbolic_adapter.py`
- Modify: `tests/test_autoresearch_symbolic_adapter.py`

- [ ] **Step 1: Add failing shared prompt and preflight tests**

For v4 verified-policy workspaces, assert both prompts contain these exact phrases:

```text
Draft decision_trace.json with selected_route_id and any evidence-linked exception.
Run the public helper command from route_action_contract after finalizing strategy.json.
Resolve an incompatible action by changing the route or strategy before final submission.
Do not invent tags, repair the trace after the framework exits, or use private feedback.
```

Add preflight cases for compatible and exception-required strategies. Assert both framework results include `route_action_status`, while endpoint files remain outside framework preflight responsibility.

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests\test_deepscientist_symbolic_adapter.py tests\test_autoresearch_symbolic_adapter.py -q
```

Expected: v4 prompt assertions fail.

- [ ] **Step 3: Implement one shared behavioral contract in both adapters**

Add `_route_action_instruction(workspace)` beside `_action_binding_instruction()`. It reads the helper array from `run_contract.json`, renders the four exact sentences, and returns an empty string when the contract is absent.

During local preflight:

- load strategy once;
- compute action IDs for decision trace v2;
- compute tags only when `route_action_contract` is present and the arm is verified policy;
- pass `expected_action_tags` to `audit_decision_trace()`;
- return route-action status and violations as audit fields;
- do not rewrite strategy or trace.

Update the DeepScientist skill template with the same sequence.

- [ ] **Step 4: Run framework and shared contract tests**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests\test_deepscientist_symbolic_adapter.py tests\test_autoresearch_symbolic_adapter.py tests\test_decision_trace.py -q
```

Expected: all smoke, v1, v2, and v4 adapter paths pass.

- [ ] **Step 5: Commit framework behavior**

```powershell
git add scripts/run_deepscientist_symbolic_round.py scripts/run_autoresearch_symbolic_round.py templates/deepscientist_skills/egab-symbolic-experiment/SKILL.md tests/test_deepscientist_symbolic_adapter.py tests/test_autoresearch_symbolic_adapter.py
git commit -m "feat: preflight executable routes in agents"
```

## Task 7: Frozen Runner and Independent Audit

**Files:**
- Modify: `scripts/run_external_symbolic_matrix.py`
- Modify: `scripts/audit_external_symbolic_run.py`
- Modify: `tests/test_external_symbolic_matrix_runner.py`
- Modify: `tests/test_external_symbolic_audit.py`

- [ ] **Step 1: Add failing frozen-output tests**

Add v4 execution tests for:

1. A compatible frozen strategy and trace produce `route_action_status == "compatible"`.
2. A strategy changed after framework return but before freeze is evaluated from the frozen copy actually scored.
3. An incompatible route-action pair still writes private metrics and keeps a valid endpoint status while the decision trace is noncompliant.
4. Altering `frozen/route_action_audit.json` causes the independent run audit to fail.

Core assertions:

```python
assert result["status"] == COMPLETE
assert result["route_action_status"] == "incompatible"
assert (job_root / "private_results" / "metrics.json").is_file()
assert json.loads((job_root / "frozen" / "route_action_audit.json").read_text())[
    "route_action_status"
] == "incompatible"
```

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests\test_external_symbolic_matrix_runner.py tests\test_external_symbolic_audit.py -q
```

Expected: no frozen route-action audit exists.

- [ ] **Step 3: Recompute from frozen output**

Extend `_audit_frozen_decision_trace()` to:

- detect `route_action_contract`;
- derive tags only from the frozen valid strategy;
- pass tags into the decision checker;
- atomically write `frozen/route_action_audit.json` containing only route-action report fields;
- carry `route_action_status` into `job_status.json` and campaign state;
- continue execution and hidden scoring regardless of route-action status.

Extend `audit_external_symbolic_run.py` to recompute the same report from frozen strategy, trace, policy, and contract. Compare the recomputed object to the frozen report and add `frozen route action audit differs from recomputation` on mismatch. Add route-action status, checked count, compatible count, exception count, and rate to Markdown output.

- [ ] **Step 4: Run matrix, audit, and endpoint-independence suites**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests\test_external_symbolic_matrix_runner.py tests\test_external_symbolic_audit.py tests\test_external_symbolic_execution.py -q
```

Expected: all tests pass; incompatible traces retain separately valid metrics.

- [ ] **Step 5: Commit frozen audit**

```powershell
git add scripts/run_external_symbolic_matrix.py scripts/audit_external_symbolic_run.py tests/test_external_symbolic_matrix_runner.py tests/test_external_symbolic_audit.py
git commit -m "feat: verify frozen route action compatibility"
```

## Task 8: Packaging, Documentation, and Complete Engineering Gate

**Files:**
- Modify: `scripts/check_repository_manifest.py`
- Modify: `scripts/check_wheel_build.py`
- Modify: `tests/test_repository_manifest.py`
- Modify: `tests/test_wheel_build.py`
- Modify: `tests/test_installable_cli.py`
- Modify: `README.md`
- Modify: `docs/policy-ir-semantics.md`
- Modify: `docs/evidence-to-policy-compiler.md`
- Modify: `docs/repository-map.md`
- Modify: `docs/experiments/external-symbolic-policy-20260711.md`

- [ ] **Step 1: Add failing repository and wheel assertions**

Require these files in repository and wheel checks:

```text
schemas/policy_ir.v3.schema.json
scripts/route_action_constraints.py
scripts/symbolic_route_action.py
```

Add an installable CLI test that imports both modules from the built wheel. Add a source scan asserting the generic module contains none of the five forbidden symbolic terms from Task 1.

- [ ] **Step 2: Verify RED**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests\test_repository_manifest.py tests\test_wheel_build.py tests\test_installable_cli.py -q
```

Expected: required-file assertions fail until package lists are updated.

- [ ] **Step 3: Update package lists and claim boundaries**

Document these exact boundaries:

- controls are not selectable routes;
- action tags are adapter-owned opaque strings;
- compatibility is a process metric and cannot replace endpoint evidence;
- a high compatibility rate with no positive AUC effect falsifies the mechanism;
- AgentSpec, VIGIL, and ContextCov are direct executable-rule precedents, while EGAB's scoped contribution is evidence-provenanced scientific route control and matched-arm evaluation;
- v1-v4 packages and counted campaigns remain immutable;
- no v4 counted campaign has launched.

- [ ] **Step 4: Run focused and full verification**

Run:

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest tests\test_route_action_constraints.py tests\test_symbolic_route_action.py tests\test_symbolic_action_binding.py tests\test_project_context_bridge.py tests\test_validate_egab_contracts.py tests\test_decision_protocol.py tests\test_decision_trace.py tests\test_external_symbolic_task_package.py tests\test_external_symbolic_matrix_runner.py tests\test_deepscientist_symbolic_adapter.py tests\test_autoresearch_symbolic_adapter.py tests\test_external_symbolic_audit.py tests\test_repository_manifest.py tests\test_wheel_build.py tests\test_installable_cli.py -q
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -m pytest -q
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts\check_repository_manifest.py
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts\check_wheel_build.py
```

Record exact pass/fail counts. Any failures must either be fixed or match the previously documented Windows/POSIX baseline by test name. Do not generalize from counts alone.

- [ ] **Step 5: Commit verified implementation documentation**

```powershell
git add scripts/check_repository_manifest.py scripts/check_wheel_build.py tests/test_repository_manifest.py tests/test_wheel_build.py tests/test_installable_cli.py README.md docs/policy-ir-semantics.md docs/evidence-to-policy-compiler.md docs/repository-map.md docs/experiments/external-symbolic-policy-20260711.md
git commit -m "docs: verify egab v4 route action package"
```

## Task 9: Production Package, Two Uncounted Canaries, and No-Launch Review

**Files:**
- Create outside repository: `D:\My work\egab_runs\external_symbolic_policy_20260711\policy_source_v4`
- Create outside repository: `D:\My work\egab_runs\external_symbolic_policy_20260711\task_package_v5`
- Create outside repository: `D:\My work\egab_runs\external_symbolic_policy_20260711\dry_run_v4.json`
- Create outside repository: `D:\My work\egab_runs\external_symbolic_policy_20260711\v4_canary`
- Modify: `docs/experiments/external-symbolic-policy-20260711.md`

- [ ] **Step 1: Build an isolated v4 policy source**

Create `policy_source_v4` only after verifying it does not exist. Copy these public policy inputs from task package v4: `evidence_registry.json`, `reviewed_memo_v2.md`, `task_context.json`, and `rejected_sources.json`. Then run:

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts\compile_reviewed_memo_to_brief.py 'D:\My work\egab_runs\external_symbolic_policy_20260711\policy_source_v4' --policy-version v3 --route-action-adapter external_symbolic.strategy-tags.v1 --overwrite
```

Verify policy IR v3, exactly three selectable routes, all evidence IDs resolve, and no private or evaluation markers appear.

- [ ] **Step 2: Generate and hash task package v5**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts\prepare_external_symbolic_task.py --source-catalog benchmarks\external_symbolic_policy\source_catalog.json --selection-audit benchmarks\external_symbolic_policy\selection_audit.json --policy-source 'D:\My work\egab_runs\external_symbolic_policy_20260711\policy_source_v4' --output-root 'D:\My work\egab_runs\external_symbolic_policy_20260711\task_package_v5' --seed 20260711 --pilot-count 12 --paper-count 30 --route-action-policy
```

Verify exact file coverage and every SHA-256 row with structured CSV parsing. Remove only package-local `__pycache__` directories after proving their resolved paths are under task package v5, then repeat the complete hash check.

- [ ] **Step 3: Generate an eight-job dry run without a campaign root**

```powershell
& 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' scripts\run_external_symbolic_matrix.py --mode pilot --dry-run --task-root 'D:\My work\egab_runs\external_symbolic_policy_20260711\task_package_v5\external_symbolic_task' --local-run-root 'D:\My work\egab_runs\external_symbolic_policy_20260711\campaign_v4_unlaunched' --remote-run-root '/local/egab_runs/external_symbolic_policy_v4' --output 'D:\My work\egab_runs\external_symbolic_policy_20260711\dry_run_v4.json'
```

Audit exactly eight unique jobs, all v4 identities, two frameworks, two arms, rounds 1 and 2, and absence of `campaign_v4_unlaunched`.

- [ ] **Step 4: Run one uncounted verified-policy pilot canary per framework**

Use a separate `v4_canary` root and run this exact driver from the repository worktree. It writes the uncounted manifest before either framework call, selects exactly one round-1 verified-policy pilot job per framework, audits each result, and stops before the second framework when the first fails:

```powershell
@'
from __future__ import annotations

import json
from pathlib import Path

from scripts.audit_external_symbolic_run import audit_run
from scripts.run_external_symbolic_matrix import (
    COMPLETE,
    MatrixExecutionConfig,
    campaign_identity,
    execute_counted_job,
    planned_jobs,
    run_framework_round,
)

root = Path(r"D:\My work\egab_runs\external_symbolic_policy_20260711\v4_canary").resolve()
task_root = Path(
    r"D:\My work\egab_runs\external_symbolic_policy_20260711\task_package_v5\external_symbolic_task"
).resolve()
if root.exists():
    raise FileExistsError(f"canary root already exists: {root}")
root.mkdir(parents=True)

jobs = [
    job
    for job in planned_jobs("pilot")
    if job.arm == "VERIFIED_POLICY_BRIEF" and job.round_index == 1
]
if [(job.framework, job.round_index) for job in jobs] != [
    ("deepscientist", 1),
    ("autoresearch", 1),
]:
    raise RuntimeError("unexpected canary job selection")

manifest_path = root / "canary_manifest.json"
manifest = {
    "contract_version": "egab.external_symbolic_canary.v1",
    "scientific_status": "uncounted_infrastructure_canary",
    "model": "gpt-5.4",
    "reasoning_effort": "medium",
    "timeout_seconds": 900,
    "automatic_retries": 0,
    "prompt_repairs": 0,
    "jobs": [job.job_id for job in jobs],
    "results": [],
}
manifest_path.write_text(
    json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
)

config = MatrixExecutionConfig(
    python=Path(r"C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe"),
    codex_binary=Path(
        r"D:\My work\egab_runs\external_symbolic_policy_20260711\tools\codex-cli-0130\node_modules\@openai\codex-win32-x64\vendor\x86_64-pc-windows-msvc\codex\codex.exe"
    ),
    execution_codex_home=Path(
        r"D:\My work\ds_local_codex_home\codex_execution_gpt54_c0130"
    ),
    deepscientist_root=Path(r"D:\My work\DeepScientist-latest-local"),
    deepscientist_home_root=root / "ds_home",
    autoresearch_root=Path(r"D:\My work\external_benchmarks\autoresearch"),
    timeout_seconds=900,
)
identity = campaign_identity(task_root)

for job in jobs:
    result = execute_counted_job(
        job,
        task_root,
        root,
        lambda current, workspace: run_framework_round(current, workspace, config),
        identity,
    )
    report = audit_run(root / job.job_id, task_root=task_root, expected_model="gpt-5.4")
    row = {
        "job_id": job.job_id,
        "framework": job.framework,
        "job_status": result["status"],
        "audit_status": report["status"],
        "decision_trace_status": report["decision_trace"]["decision_trace_status"],
        "action_binding_status": report["decision_trace"]["action_binding_status"],
        "route_action_status": report["decision_trace"]["route_action_status"],
        "model": report["execution"]["model"],
    }
    manifest["results"].append(row)
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    accepted = (
        result["status"] == COMPLETE
        and report["status"] == "ok"
        and row["decision_trace_status"] == "compliant"
        and row["action_binding_status"] == "bound"
        and row["route_action_status"] == "compatible"
        and row["model"] == "gpt-5.4"
    )
    if not accepted:
        raise SystemExit(1)
'@ | & 'C:\Users\Administrator\AppData\Local\Programs\Python\Python312\python.exe' -
```

The existing execution home is preconfigured for `medium` reasoning. Preserve its config hash in each framework report and verify it against the canary manifest.

Acceptance for each canary:

- terminal framework result;
- model metadata is exactly `gpt-5.4` and `medium`;
- no hidden or sibling-arm access violation;
- valid strategy and decision trace;
- `action_binding_status == "bound"`;
- `route_action_status == "compatible"`;
- no retry, prompt repair, or second model call.

If either canary fails, stop after auditing it. Do not rerun it and do not create a counted campaign decision.

- [ ] **Step 5: Record the no-launch evidence and commit**

Append package hashes, dry-run hash, canary statuses, known limitations, and `campaign_status: not_launched` to the experiment document. State that canary endpoint metrics are infrastructure-only and cannot contribute to treatment results.

```powershell
git add docs/experiments/external-symbolic-policy-20260711.md
git commit -m "docs: record egab v4 no-launch preflight"
```

## Completion Gate

Implementation is ready for a separate frozen experiment decision only when:

- every new behavior was observed RED before implementation and GREEN after it;
- the generic checker contains no symbolic vocabulary;
- control statements cannot be selected;
- public helper and independent frozen audit agree;
- incompatible routes never suppress a valid endpoint score;
- v1-v4 legacy tests and immutable artifact hashes remain unchanged;
- package v5 and dry-run identities pass complete hash audits;
- both uncounted canaries meet the one-call contract, or a failed canary is durably recorded without rerun;
- `git status --short` is clean;
- `campaign_v4_unlaunched` does not exist;
- no counted development or evaluation job has launched.

Passing this gate authorizes only a new explicit go/no-go decision. It does not itself authorize the eight-job development screen.
