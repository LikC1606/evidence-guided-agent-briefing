# Minimal EGAB Runtime

EGAB is a matched, public-feedback controller for an existing autonomous
agent. It does not add a hidden evaluator, a new scientific model, or an
unbounded action space. The runtime uses a bounded belief ledger and accepts
legacy single proposals as well as ranked proposal lists.

## Decision loop

```text
public feedback
 -> settle belief update
 -> compact public/native summary
 -> proposer returns one or more legal proposals
 -> controller validates and ranks proposals
 -> execute exactly one action
 -> retain incumbent and record trace
```

Preferred proposal shape:

```json
{
  "proposals": [
    {
      "next_action": "probe-ci-high-ca",
      "reason": "separate two unresolved mechanisms",
      "target_hypotheses": ["conditional-ci-effect"],
      "predicted_separation": 0.82,
      "expected_improvement": 0.02,
      "belief_update": {
        "supported": [],
        "weakened": [],
        "unresolved": []
      }
    }
  ]
}
```

Legacy shape remains supported:

```json
{"next_action": "route-a", "reason": "..."}
```

The controller filters malformed, illegal, repeated, and unaffordable entries
individually. A bad candidate does not discard a valid sibling proposal. The
selected proposal is ranked by unresolved-hypothesis coverage, predicted
separation per cost, expected improvement per cost, and original order.
`predicted_separation` is an agent-side estimate unless the task adapter
provides a separately verified value; it is not ground truth.

## Belief state

The public state includes a bounded belief ledger. A hypothesis can be
`unresolved`, `supported`, or `weakened`; duplicate membership in multiple
buckets in one update is rejected. Belief updates are agent proposals, not
facts. The controller applies an evidence gate:

- the gate uses the latest outcome the proposer had observed when it wrote
  the update (`belief_basis_round` / `belief_basis_status`), not the result
  of the action it is proposing; at cold start only `unresolved` entries are
  accepted;
- failed, neutral, or regressed outcomes cannot support a hypothesis;
- failed or neutral outcomes cannot weaken a hypothesis;
- when the ledger exceeds its bound, the most recently updated entries are
  kept, so a weakened hypothesis is not dropped ahead of older ones;
- every trace records proposed and accepted updates plus before/after hashes;
- weak marginal evidence should remain unresolved when a conditional
  interaction has not been probed.

A string target field alone does not prove that an action tests a hypothesis.
Future task contracts should provide action coverage metadata and immutable
probe definitions.

## Matched arms

The input's `arms` field selects arms: a list of names, or a preset.
`default` is the three arms below. `factorial` adds a 2x2 prior-by-feedback
design that uses the same EGAB proposer in every cell:

| Arm | Prior | Feedback |
|---|---|---|
| `EGAB` | real | true |
| `EGAB-NoPrior` | none | true |
| `EGAB-MaskedFeedback` | real | masked |
| `EGAB-NoPrior-MaskedFeedback` | none | masked |

`EGAB-IrrelevantPrior` is an optional attention control; it needs
`irrelevant_prior` in the run spec, validated with the same prior contract.
When all four cells run for a task and seed, `experiment.json` reports per
block and on average the prior effect, feedback effect, and interaction for
`gain_over_baseline` and `incumbent_auc` (mean best-so-far gain over the full
budget). A block is skipped if the `EGAB` cell ran with a feedback diagnostic.

The `diagnostic` preset runs `EGAB`, `EGAB-NeutralOrder`, and
`No-reflection`. `EGAB-NeutralOrder` is EGAB with `route_order: neutral`: the
adapter presents legal actions in native order instead of the controller's
route ranking. Adapters report the chosen action's `presented_rank` and
whether it matched the fixed-order control; `process_metrics` reports
`first_choice_rate` and `fixed_order_agreement_rate` (fallback events
excluded). A proposer that almost always picks the first entry, or matches
`No-reflection`, adds little beyond the ordering.

The default preset exposes three arms:

- `Base`: independent adapter-provided `propose_base()` and a native-only
  summary;
- `EGAB`: external prior, belief ledger, public feedback, and proposal ranking;
- `No-reflection`: fixed legal-action order with the same budget and acceptance
  margin.

Base adapters must implement an independent `propose_base()`; the runner does
not silently reuse the EGAB proposer. Controls do not receive `external_prior`
or EGAB-only belief fields. All arms use the same acceptance margin unless a
run explicitly declares a threshold ablation.

The runner writes `experiment.json`, `run.json`, `summary.csv`, and, after
full-budget completion, an adapter-provided `search_complete.json`. Process
metrics include belief changes, unresolved-targeted actions, proposal
rejections, predicted separation, and evaluator cache hits.

## Proposer view

`compact_summary` is the full internal state. `proposer_view` projects it
onto what the proposer sees, after any feedback diagnostic is applied.

- `compact` (default) keeps `COMPACT_SUMMARY_FIELDS`: the incumbent/current
  contrast and delta, the three-event window (`COMPACT_HISTORY_FIELDS` per
  event), the cold-start prior and `prior_status`, the belief ledger, legal
  action costs, and budget. It drops `best_action`/`best_route` (they repeat
  `incumbent_anchor`) and audit fields such as hashes and the diagnostic mode
  and seed.
- `summary_cues` adds optional groups one at a time for ablation:
  `route_memory` (outcome memory past the three-event window),
  `decision_focus` (hand-written policy cues, with `feedback_signal`), and
  `search_metrics` (aggregate audit counts).
- `legacy` returns the full v13 summary unchanged, for replaying earlier runs.

The compact view also strips repeated text: events omit empty defaults
(masked outcomes stay explicit nulls), reasons are clipped to 240 characters,
`incumbent_anchor` omits its reason when the incumbent event is in the window,
contradicted and withdrawn `prior_status` items omit their guidance text, and
uniform `action_costs` are omitted.

The three-event window is a current-vs-incumbent contrast. Under true
feedback it always contains the event that produced the current incumbent
(`incumbent_event: true`) plus the two latest events; when that event is
already among the latest three, or nothing has improved yet, it is the plain
latest three. `masked` and `randomized` diagnostics always use the plain
latest three, because which older event was retained would reveal an outcome.

Run specs set `summary_view` and `summary_cues`; the runner applies them to
every arm and records them in `run.json`.

## Proposal failures

A failed proposal (exception, malformed or inadmissible output, or a `_stop`
reason in `PROPOSAL_FAILURE_REASONS`) is retried up to
`max_proposal_attempts` times. If every attempt fails, the matched runner
uses the fixed legal-action order as a fallback and marks the event
`fallback_used`. Retry and fallback apply to every arm, so a proposer that
fails more often cannot silently spend less of the matched budget. Other
`_stop` reasons, such as `no_state_changing_action`, end the run.

Run specs control this with `max_proposal_attempts` (default `3`) and
`proposal_fallback` (`fixed_order` or `none`). Set `1` and `none` to
reproduce the earlier stop-on-first-failure behavior. Each run reports
`budget_spent`, `proposal_failures`, and `fallback_count`.

## Cost and evaluation contract

An executor that evaluates a candidate but keeps editing from a different
configuration (for example, reverting to the incumbent after a regression)
returns `active_candidate` and `active_score`. The controller shows that
configuration as the current state, and history still records the
evaluated `candidate`.

Adapters read the acceptance margin from `acceptance_margin` or
`minimum_public_gain`, the same keys as the runner, and apply it to every
arm.

The action allow-list is authoritative. The executor must return the same cost
as the action contract; mismatched costs are rejected to prevent budget and
efficiency distortion. Public evaluation caches must bind task, seed, public
split, evaluator version, and candidate configuration. Public optimization is
not hidden performance: report public/hidden gaps and open delayed endpoints
only after matched search completion and audit.

## Prior contract

The frozen prior remains source-linked and hash-validated. The full prior is
exposed at cold start only. Every round (EGAB arm only) also carries
`prior_status`: one record per guidance item with `untested`, `supported`,
`inconclusive`, or `contradicted`, the last three tested actions, and the last
delta. The controller derives the status from public outcomes of the actions
bound to that item; the proposer cannot assert it:

- an action is bound to an item by a matching `route_hints` entry, or by the
  proposer's `guidance_refs` (out-of-range refs are dropped);
- `supported` needs an improvement; `contradicted` needs a regression or
  failure with no improvement; any other tested outcome is `inconclusive`;
- `masked` and `randomized` diagnostics hide or permute the status of tested
  items, the same way they treat route memory;
- public feedback overrides the prior: with
  `ControllerConfig.max_unsupported_prior_actions = N`, once N prior-bound
  actions have run and no item is `supported`, every item becomes
  `withdrawn` and the proposer is told to ignore it. The matched runner uses
  `N = 2` unless the run spec sets `max_unsupported_prior_actions` (`null`
  never withdraws).

`prior_metrics` reports bound actions, tested/supported/contradicted/withdrawn
items, and `contradicted_guidance_repeats` (actions bound to an item that was
already contradicted or withdrawn). The AgentHPOBench adapter uses `prior_status` after cold start
to keep promoting hints for untested or supported items only.

The unresolved-hypothesis coverage bonus in proposal ranking is paid once per
hypothesis: a hypothesis already targeted by an executed action no longer
earns it.

Structured prior hypothesis cards are recommended:

```json
{
  "hypothesis_id": "conditional-ci-effect",
  "claim": "...",
  "rival": "...",
  "falsifier": "...",
  "discriminating_actions": ["probe-ci-high-ca"]
}
```

Until cards and action coverage are supplied by the task contract, prior text
is a reversible hint, not a verified mechanism label.

## Diagnostics and limitations

`feedback_observation_mode` supports `true`, `randomized`, and `masked` views
for auditing whether a proposer uses public feedback. These modes transform
only the proposer-visible summary; executor state and budget remain real.

The runtime does not claim that belief updates, predicted separation, or public
gains imply hidden generalization. Confirmatory experiments must compare matched
seeds and budgets and report process metrics plus delayed endpoint metrics.

## Integration

Implement an adapter with:

```text
initial_result()
valid_actions()
propose(summary, actions)
propose_base(summary, actions)   # required for Base
execute(action, cost)
```

The adapter owns the public evaluator; the runner owns treatment isolation,
budgets, and audit artifacts.

```bash
egab experiment examples/minimal/egab_demo_input.json \
  --output artifacts/egab-demo
```

Scripted-provider runs validate wiring only. They are not effectiveness
results. A model-backed, multi-seed, endpoint-sealed matched block is required
before making a performance claim.

## Non-goals

The minimal runtime does not introduce MCTS, a posterior model, a second
reflection agent, an unbounded candidate graph, hidden labels, or endpoint
feedback during search.

## Success criterion

A prototype is ready for a causal experiment when every step records:

```text
selected action
rejected proposals
selection priority
public result and actual cost
belief proposed/accepted
belief before/after hash
unresolved target coverage
incumbent and best-so-far
stop reason
public/endpoint isolation metadata
```

Only then can a matched study distinguish reflection, prior, acceptance margin,
and ordinary native search effects.
