# EGAB Decision Protocol v2 Design

## 1. Goal

EGAB v2 turns reviewed evidence into a compact, auditable decision protocol that a downstream research agent can execute. The change addresses the `pilot_c1` failure without making EGAB symbolic-specific, adding another agent, or changing hidden evaluation.

The primary research question remains unchanged: does a verified structured policy improve downstream search relative to an evidence-matched free-text brief? The treatment changes from a descriptive policy artifact to an executable decision contract.

## 2. Evidence And Constraints

The design is grounded in the immutable development result at `D:\My work\egab_runs\external_symbolic_policy_20260711\pilot_c1`:

- all eight jobs completed and all audits passed;
- verified policy produced aggregate AUC2 `27` versus `31` for free text;
- five paired problem units favored free text, two favored verified policy, and 17 tied;
- the largest losses involved route-priority and hidden-domain extrapolation errors;
- verified policy used fewer tokens and slightly less wall time, so prompt cost does not explain the endpoint deficit;
- one repetition does not establish a general negative treatment effect.

Hard constraints:

- keep EGAB general across research domains;
- add no supervisor, critic, or controller agent in v2;
- do not hard-code symbolic route families or formulas;
- preserve the evidence pool and primary causal contrast;
- do not retry, repair, or reuse individual `pilot_c1` cells;
- do not access or tune against the untouched evaluation split;
- keep the implementation small enough to audit end to end.

## 3. Non-Goals

EGAB v2 does not:

- guarantee that a natural-language condition is scientifically correct;
- execute domain-specific predicates in a hard rule engine;
- block hidden scoring when a trace is noncompliant;
- add planning agents or majority voting;
- revise the benchmark, executor, scorer, model contract, or endpoint definitions;
- claim that one revised protocol resolves the negative development result.

## 4. Versioning And Compatibility

The existing `egab.policy_ir.v1` contract remains readable and valid for historical artifacts. V2 introduces:

- `egab.policy_ir.v2`;
- `schemas/policy_ir.v2.schema.json`;
- `egab.decision_trace.v1`;
- `schemas/decision_trace.schema.json`.

V1 artifacts are never silently upgraded in place. A v2 compiler emits new files into a new task package, with new artifact hashes and mount manifests. Existing v1 examples and `pilot_c1` remain unchanged.

## 5. Policy IR v2

V2 retains evidence cards, route clusters, taxonomy, avoid list, claim boundaries, and abstention. It adds one required `decision_protocol` object.

```json
{
  "decision_protocol": {
    "candidate_rule": {
      "rule_id": "candidate-001",
      "instruction": "Compare the incumbent with the smallest evidence-supported alternative set.",
      "evidence_ids": ["E001"]
    },
    "ordered_guards": [
      {
        "rule_id": "guard-001",
        "check": "Reject a route when its prerequisite is absent.",
        "on_fail": "reject_candidate",
        "evidence_ids": ["E001"]
      }
    ],
    "selection_rule": {
      "rule_id": "select-001",
      "instruction": "Select only among candidates that pass every applicable guard.",
      "evidence_ids": ["E001"]
    },
    "incumbent_rule": {
      "rule_id": "retain-001",
      "instruction": "Retain the incumbent when the alternative lacks decisive public evidence.",
      "evidence_ids": ["E001"]
    },
    "pivot_rule": {
      "rule_id": "pivot-001",
      "instruction": "Pivot only after a declared trigger and record the displaced incumbent.",
      "evidence_ids": ["E001"]
    },
    "uncertainty_rule": {
      "rule_id": "uncertain-001",
      "instruction": "On unresolved evidence, retain, abstain, or declare an exception.",
      "evidence_ids": ["E001"]
    }
  }
}
```

Contract rules:

- every rule has a stable unique `rule_id`;
- every rule has at least one accepted evidence ID;
- guards are ordered and use only `reject_candidate`, `retain_incumbent`, `require_exception`, or `abstain` as failure actions;
- instructions may describe domain conditions, but the schema and verifier remain domain-neutral;
- route clusters may use opaque task-derived route IDs and labels;
- no selected benchmark identity, hidden label, private metric, or calibration outcome may enter the protocol.

## 6. Compiler Behavior

The compiler derives the protocol from already reviewed material:

1. route clusters define the bounded candidate set;
2. accepted avoid-list and risk-control statements become ordered guards;
3. the reviewed metric/success guard becomes the selection rule;
4. reviewed retain language becomes the incumbent rule;
5. reviewed pivot language becomes the pivot rule;
6. abstention and claim boundaries become the uncertainty rule.

The compiler must not invent an evidence-free guard. If a required rule cannot be grounded, compilation fails with a named missing field. It does not fill the gap with generic advice.

The v2 brief begins with a single `Decision Protocol` section containing the exact rule IDs and instructions. Repeated copies of the same metric, pivot, and risk text are removed from route sections. The complete machine policy remains mounted as `policy_ir.json`.

## 7. Decision Trace

All counted arms produce the same additional output, `decision_trace.json`, so the verified arm does not receive a unique reporting burden.

```json
{
  "contract_version": "egab.decision_trace.v1",
  "arm": "VERIFIED_POLICY_BRIEF",
  "round": 1,
  "decisions": [
    {
      "unit_id": "unit-001",
      "incumbent_route_id": null,
      "candidate_route_ids": ["route-a", "route-b"],
      "guard_checks": [
        {
          "rule_id": "guard-001",
          "candidate_route_id": "route-b",
          "outcome": "fail",
          "observation": "The declared prerequisite was absent."
        }
      ],
      "selected_route_id": "route-a",
      "action": "select",
      "action_observation": "route-a is the highest-ranked candidate that passed every guard.",
      "evidence_ids": ["E001"],
      "exception": null
    }
  ]
}
```

The shared trace schema requires:

- one decision per task-defined decision unit;
- a non-empty candidate set unless action is `abstain`;
- guard outcomes from `pass`, `fail`, `unknown`, or `not_applicable`;
- an action from `select`, `retain`, `pivot`, or `abstain`;
- a non-empty `action_observation` that records the selection, retention, pivot trigger, or abstention basis;
- selected and incumbent routes to be declared consistently;
- an explicit exception when a selected route has a failed or unknown guard. An exception contains affected rule IDs, a rationale, and evidence IDs.

The task adapter declares `decision_unit_ids` in the run contract. A task with one global decision uses the single ID `task`; a task with repeated independent decisions may expose formula, component, dataset, or experiment IDs without revealing private labels. The core checker compares the trace against this manifest and remains agnostic to what a unit means.

For `VERIFIED_POLICY_BRIEF`, rule and evidence IDs must resolve against policy IR. For `FREE_TEXT_BRIEF`, the trace uses prose-derived local rule IDs and the same structural fields. `NO_BRIEF` may use local observations without evidence IDs. The trace records reasoning structure, not private evaluator information.

## 8. Compliance Audit

Compliance is deterministic and audit-only in v2. It does not rewrite a strategy or suppress hidden scoring.

The checker reports violations when:

- a selected route is absent from the candidate set;
- a selected route has a failed guard and no exception;
- an unknown guard leads to a pivot without an exception;
- a pivot omits the incumbent or a non-empty pivot trigger in `action_observation`;
- a retain action changes the route;
- an abstain action selects a route;
- a verified rule or evidence ID is unresolved;
- a required decision unit is missing or duplicated.

Each job retains its endpoint metrics and endpoint status even when compliance fails. The audit records a counted compliance failure separately through `decision_trace_status`, violation codes, checked decision count, rule-adoption count, and policy-adoption rate. For the verified arm, policy-adoption rate is the fraction of declared decision units whose selected action is consistent with every applicable policy guard. There are no automatic retries or prompt repairs.

## 9. Data Flow

1. Reviewed evidence enters the existing compiler.
2. The compiler emits policy IR v2 and a concise agent brief from the same accepted evidence.
3. Arm generation creates evidence-matched free text and verified-policy mounts.
4. The task adapter writes public `decision_unit_ids` into the run contract.
5. The downstream agent reads its arm artifact and public task inputs.
6. The agent writes the normal task output, round ledger, and shared decision trace.
7. The outer runner freezes all submitted files before hidden scoring.
8. The compliance checker audits the trace independently of endpoint scoring.
9. Campaign analysis reports endpoint, compliance, runtime, and cost separately.

## 10. Error Handling

- Missing v2 evidence grounding: compiler failure; no package produced.
- Duplicate rule ID: compiler or schema failure.
- Invalid trace JSON: counted compliance failure; endpoint is still scored when the normal task output is valid.
- Missing trace: counted compliance failure; no synthetic trace is generated.
- Unknown guard: retain, abstain, or explicit exception; silent pivot is a violation.
- Rule exception: permitted only when the agent records the conflicting observation and affected rule ID.
- Checker failure: campaign audit failure; analysis is blocked until the checker itself is repaired, without rerunning cells.

## 11. Metrics

Endpoint metrics remain unchanged. V2 adds mechanism metrics:

- valid decision-trace rate;
- policy-rule adoption rate;
- guard violation count;
- unsupported pivot count;
- incumbent-retention rate under uncertainty;
- exception rate;
- route decision changes by round;
- endpoint delta stratified by compliant versus noncompliant decisions.

Mechanism metrics cannot replace endpoint success. A treatment with higher compliance but worse endpoint performance does not pass promotion.

## 12. Testing

Focused tests must cover:

- policy IR v1 remains valid and unchanged;
- v2 schema accepts a minimal complete protocol;
- compiler rejects evidence-free or duplicate rules;
- agent brief renders every rule exactly once and places the protocol first;
- free-text and verified arms retain equal evidence fingerprints and stay within the existing human-readable token tolerance;
- both arms receive the same decision-trace output contract;
- trace checker accepts select, retain, pivot, abstain, and explicit exception paths;
- trace checker rejects failed-guard selection, unknown-guard pivot, missing incumbent, unresolved rule IDs, and duplicate units;
- a synthetic regression reproduces the `pilot_c1` failure shape using opaque route IDs: a broader route cannot be selected after a failed prerequisite guard without an exception;
- endpoint scoring remains unchanged when compliance fails;
- package hashes and public/private isolation remain complete.

Repository, wheel, and documentation checks must include both new schemas and checker entrypoints.

## 13. Experiment Contract

Implementation and artifact verification occur before any new counted run. The next development campaign must:

- use a new policy version, task package, run root, and campaign identity;
- rerun the complete predeclared matrix rather than selected failed cells;
- keep the same source catalog, development split, scorer, endpoint metrics, model, reasoning effort, and no-retry rule unless a separate protocol revision is approved before launch;
- require zero trace-contract and compliance violations as an additional gate;
- report compliance as a mechanism metric, not evidence of endpoint improvement;
- leave the evaluation split untouched until every endpoint, integrity, compliance, and runtime gate passes.

`pilot_c1` remains immutable negative development evidence. It is never relabeled as a baseline run for v2 and no job artifact is copied into the new campaign.

## 14. Acceptance Criteria

The v2 implementation is ready for a new development decision only when:

- both schemas validate their fixtures;
- compiler, renderer, arm generator, trace checker, runner, auditor, package, and wheel tests pass;
- all rules are evidence-linked and appear exactly once in the verified brief;
- both primary arms have the same trace contract and evidence fingerprint;
- package and campaign identities include the v2 policy and trace schema hashes;
- a no-launch dry run passes with no public leakage;
- no existing v1 artifact or `pilot_c1` file changes.
