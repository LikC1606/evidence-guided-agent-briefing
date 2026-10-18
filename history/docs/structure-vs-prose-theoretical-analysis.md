# Structure-vs-Prose Theoretical Viability Analysis

This document records the expected causal mechanism and failure conditions before running the `NO_BRIEF` / `FREE_TEXT_BRIEF` / `VERIFIED_POLICY_BRIEF` experiment. It should be treated as a pre-run analysis, not as evidence that the experiment will succeed.

## Objective

The experiment tests whether EGAB's structured policy layer adds value beyond giving the downstream research agent more evidence text.

The three arms isolate different inputs:

- `NO_BRIEF`: no EGAB artifact is mounted.
- `FREE_TEXT_BRIEF`: a prose evidence summary is mounted, but there is no verified route-policy contract.
- `VERIFIED_POLICY_BRIEF`: `agent_brief.md` is mounted and backed by verified `policy_ir.json`.

The theoretical target is not merely higher endpoint score. The primary target is whether verified policy structure improves downstream search control, auditability, and route discipline under the same task, model, seed set, evaluator, and budget.

## Causal Mechanism Hypothesis

EGAB can help only if the task has meaningful route uncertainty and the retrieved evidence can be converted into actionable search policy. The expected mechanism is:

1. project context defines the metric, constraints, allowed edit surface, and baseline regime;
2. retrieval collects task-relevant scholarly, implementation, documentation, GitHub, and local evidence;
3. review actions promote, demote, forbid, or constrain route families;
4. `policy_ir.json` converts evidence into route clusters, avoid lists, pivot rules, abstention state, and claim boundaries;
5. `agent_brief.md` gives the downstream agent a compact policy it can act on without rereading the full memo;
6. the downstream agent should spend fewer rounds on unsupported, invalid, repeated, or low-priority routes.

Under this mechanism, process metrics should respond before endpoint metrics. Endpoint gains are plausible but not guaranteed because final benchmark score also depends on stochastic optimization, implementation quality, benchmark sensitivity, and whether the best route is actually reachable within the budget.

## Expected Arm Behavior

### `NO_BRIEF`

This arm is expected to be strongest when the downstream agent already has enough domain knowledge, the task is simple, or the search space is dominated by obvious local edits. It may find high scores by unrestricted exploration, but its search process may be less auditable and more variable.

Expected weaknesses:

- more repeated exploration of failed routes;
- weaker evidence traceability;
- slower recognition of task constraints or negative evidence;
- fewer explicit pivot rules.

### `FREE_TEXT_BRIEF`

This arm receives similar evidence content but without machine-checkable policy structure. It should help when the main bottleneck is missing background knowledge. It may fail to isolate EGAB's intended mechanism because the downstream agent must infer priorities, constraints, and pivot conditions from prose.

Expected weaknesses:

- route priorities may be ambiguous;
- evidence may be cited without changing action;
- avoid rules and pivot rules may be ignored;
- post-run audit cannot reliably compute policy adherence.

### `VERIFIED_POLICY_BRIEF`

This arm should help most when a compact, verified search policy can prevent bad early choices and make route exploration more disciplined.

Expected advantages:

- higher verifier pass rate by construction;
- clearer route priorities and evidence IDs;
- lower invalid proposal and repeat failure rates;
- faster pivots after failed route families;
- more interpretable route trajectory;
- earlier time-to-best when the primary route is useful.

Expected limitation:

- it may underperform if the verified policy over-prioritizes a weak route or if the downstream agent follows the brief too rigidly instead of adapting to measured feedback.

## Metrics With Highest Prior Probability of Signal

The strongest expected signal is in process-control metrics, not endpoint metrics:

| Metric | Expected direction for `VERIFIED_POLICY_BRIEF` | Why it should move first |
|---|---:|---|
| `policy_ir_verified` / verifier pass rate | higher | only the verified arm requires a checked policy artifact |
| frontier adoption rate | higher | route clusters and evidence IDs define intended search families |
| invalid proposal rate | lower | constraints and avoid lists should remove infeasible edits |
| repeat failure rate | lower | pivot rules should discourage repeated failed families |
| pivot latency | lower | the brief should say when to switch routes |
| route entropy | task-dependent | structure can either focus search or enforce broader early coverage |
| time-to-best | lower if the primary route is useful | better priors should reduce wasted early rounds |

Endpoint metrics are secondary:

- best score;
- AUC-over-rounds;
- best@10 / best@20 / best@50 / best@100.

Endpoint improvement is theoretically strongest for AUC-over-rounds and early best@k because a good briefing should mainly improve early route selection and reduce wasted search. Final best@100 can tie or lose if unrestricted control eventually finds the same route or if policy priors are wrong.

## Conditions for a Positive Result

A meaningful positive result is most likely when all of the following hold:

- the task has multiple plausible method routes rather than one obvious edit;
- the benchmark has enough sensitivity for better routes to change measured score;
- retrieved sources are strongly matched to the task objective, metric, and allowed edit surface;
- `policy_ir.json` contains actionable route clusters, not generic method names;
- the brief states what to try first, what to avoid, when to pivot, and when to abstain;
- the downstream agent actually reads and follows the brief;
- seeds, budgets, model/backend, evaluator, launcher, data, and allowed edit surface are matched across arms;
- route trajectory logging can identify whether search behavior changed.

## Conditions for Null or Negative Results

A null or negative result would not automatically falsify EGAB. It may indicate one of these conditions:

- the task is saturated, easy, or dominated by an obvious route the control can find;
- retrieval is noisy, stale, too generic, or mismatched to the benchmark;
- the brief compiles evidence into vague policy rather than executable route guidance;
- `FREE_TEXT_BRIEF` already provides enough context, leaving little additional value for structure;
- the verified policy is too conservative and reduces productive exploration;
- the downstream agent ignores mounted artifacts or does not cite/use route families in proposals;
- endpoint variance is larger than the expected policy effect;
- the run budget is too short for the structured route to pay off or too long for early-search advantages to remain visible;
- current ablation feedback leaks into treatment briefing, contaminating the comparison.

## Threats to Validity

The main validity risks are:

- **post-hoc contamination**: using current control or treatment outcomes to modify the treatment brief;
- **unmatched budgets**: different token, GPU, wall-clock, retry, or round budgets across arms;
- **artifact imbalance**: `FREE_TEXT_BRIEF` and `VERIFIED_POLICY_BRIEF` do not contain comparable evidence content;
- **launcher differences**: treatment changes execution scripts, metric parsing, data access, or seed derivation;
- **brief noncompliance**: the downstream agent receives a brief but does not use it;
- **route taxonomy mismatch**: a domain-specific route pack leaks into an unrelated task;
- **selective curation**: failed, partial, stale, or contaminated runs are excluded asymmetrically;
- **endpoint over-interpretation**: score gains are claimed as proof of the EGAB mechanism without process-metric support.

## Pre-Run Design Recommendations

Before execution, freeze the following:

- an `experiment_protocol.json` with the three arms and matched factors;
- arm-specific mount manifests;
- a comparable evidence-content rule for `FREE_TEXT_BRIEF` and `VERIFIED_POLICY_BRIEF`;
- a verified `policy_ir.json` and `agent_brief.md` for `VERIFIED_POLICY_BRIEF`;
- an explicit empty-artifact declaration for `NO_BRIEF`;
- seed set, budget, evaluator, data split, allowed edit surface, model/backend, and launcher;
- logging for route family, proposal validity, repeated failures, pivots, and time-to-best;
- exclusion rules for API failures, crashes, stale worktrees, contaminated runs, and partial runs.

The `FREE_TEXT_BRIEF` arm should receive the same retained evidence content as the verified arm, but with route-policy structure removed. Otherwise the experiment confounds evidence amount with policy structure.

The `VERIFIED_POLICY_BRIEF` arm should not be allowed to receive extra task-specific hand-written constraints that the other arms do not receive. Extra constraints must appear through the EGAB artifacts and be traceable to task context, evidence, or pre-registered review actions.

## Claim Boundaries Before Seeing Results

If `VERIFIED_POLICY_BRIEF` improves process metrics over `FREE_TEXT_BRIEF`, the defensible claim is:

> verified evidence-to-policy structure improves route discipline, auditability, or search-efficiency signals beyond prose evidence context.

If endpoint metrics also improve under matched seeds and equal budgets, the defensible claim is:

> on this task and budget, structured EGAB briefing improved endpoint search performance.

If endpoint improves but process metrics do not, the result should be reported as task-specific endpoint improvement without mechanism support.

If process metrics improve but endpoint ties, the result still supports a workflow-control contribution but not endpoint superiority.

If both process and endpoint metrics tie, the result suggests that evidence context alone or the base agent's prior knowledge was sufficient for this task.

If `FREE_TEXT_BRIEF` beats `VERIFIED_POLICY_BRIEF`, analyze whether the verified policy over-constrained exploration, compiled the wrong route, or failed to update after measured feedback.

## Go / No-Go Judgment

The experiment is theoretically worth running if it is treated as a mechanism test, not as a guaranteed endpoint-win test.

The highest-confidence expected result is improved auditability and route-control measurement for `VERIFIED_POLICY_BRIEF`. Endpoint superiority is plausible only under matched budgets, useful evidence, actionable policy, and downstream compliance. Therefore, the experiment should be launched only after the protocol, artifacts, and logging can separate these three questions:

1. Did evidence improve task understanding?
2. Did verified policy structure change search behavior beyond prose?
3. Did the changed search behavior improve endpoint score under equal budget?

Only the third question supports endpoint claims. The first two are still valid contributions if reported with the correct boundaries.
