# Minimal EGAB Runtime

EGAB's current runtime is a small outer controller for an existing autonomous
agent. Its purpose is agent-optimization efficiency under a fixed task budget,
not a new equation-discovery model or a second planning system.

The loop is:

```text
observe public feedback -> propose one action -> validate -> execute
-> update the incumbent if improved
-> repeat until the shared budget is exhausted
```

The controller only exposes a compact state summary: the task id, remaining
budget, current candidate and score, best public candidate and score, their
direction-normalized score difference, and the last three public trial records.
Each trial includes its signed gain over the incumbent at that time. It
advertises the current affordable non-repeat actions to the proposer and accepts
exactly one proposal.
An unknown, unaffordable, repeated, malformed, or failed proposal stops the loop;
EGAB never substitutes an arbitrary fallback action. Older edits are not
globally banned because they can produce a new candidate after another field
changes.

The initial agent output is the incumbent. EGAB only replaces it after a strict
public-score improvement, so the returned candidate cannot be worse than that
starting baseline. A worse intermediate edit remains in the active execution
state and in the three-event feedback window. This preserves delayed and
compositional improvements that require more than one edit; only the final
selection is greedy.

For structured candidates, the adapter may render the fields that differ
between the current and best candidates. The bundled AgentHPOBench adapter uses
this contrast directly: after a non-improvement, the proposer must change
direction or justify the current configuration as a useful intermediate state;
after an improvement, it preserves the gain and tests one complementary factor.
This is still one proposal call, not a second reflection component.

There is no patience rule, rollback hook, warm-up schedule, or search-policy
sweep. The quality threshold records the first-success cost but does not stop
the run. Every matched arm receives the same full evaluation budget.

The implementation is intentionally small:

- `scripts/minimal_controller.py` contains the state machine.
- `scripts/run_minimal_controller.py` replays an immutable JSON step manifest.
- `scripts/run_egab_experiment.py` runs matched `Base`, `EGAB`, and
  `No-reflection` arms through a small task adapter.
- `egab.py minimal-loop <input.json> --output <result.json>` runs the replay.

To connect a real Agent, implement `create_adapter(task_id, seed, arm,
output_dir, run_spec)` with `initial_result`, `valid_actions`, `propose`, and
`execute` methods. `initial_result` and every execution result must contain a
score and a non-null candidate. Then run:

```bash
egab experiment examples/minimal/egab_demo_input.json \
  --output artifacts/egab-demo
```

`propose` is the only model-specific integration point. The adapter owns the
benchmark evaluator; the runner owns matched arms, seeds, budgets, and output
metrics. It writes full states to `experiment.json` and the paper-facing fields
to `summary.csv`.

The bundled AgentHPOBench adapter can run a fast CPU smoke with:

```bash
egab experiment examples/minimal/agenthpobench_tabmini_input.json \
  --output artifacts/egab-agenthpobench-tabmini-smoke
```

Set `provider` to `codex` in the input to use the real proposal Agent. The
default `scripted` provider validates benchmark execution only and must not be
reported as an EGAB effectiveness result.

For a real proposer wiring smoke, use the checked-in input:

```bash
egab experiment examples/minimal/agenthpobench_tabmini_codex_input.json \
  --output artifacts/egab-agenthpobench-tabmini-codex-smoke
```

The Codex smoke checks the proposal schema, legal action validation, and public
feedback handoff. In particular, inspect each `agent_steps/step-*/
agent_visible_request.json` to verify that later proposals receive the prior
history, incumbent score, and remaining budget. Its scores are infrastructure
evidence only; the paper result requires a pre-registered matched multi-seed
study with the same task, model, execution settings, and budget in all three
arms.
For the bundled adapter, both `Base` and `EGAB` use the same Codex proposer;
`Base` receives the benchmark's raw public history and runs the full budget,
while `EGAB` receives the current and best configurations, the compact
controller state, and only the last three public trials. Both use the full
budget. The adapter removes edits that already match the current configuration
before proposing, so an intervention cannot become a paid no-op.
`No-reflection` uses the same state-changing filter and a fixed action order.

The first matched study should use three arms: `Base`, `EGAB`, and a
`No-reflection` ablation. Keep task instances, model, seeds, public feedback,
execution settings, and budget identical. Report fixed-budget quality,
cost-to-success, incumbent AUC, and `gain_over_baseline`. Incumbent retention
makes `gain_over_baseline >= 0` a runtime invariant. Do not label every temporary
score decrease as wasted: it may be part of a later compositional gain. Do not
add candidate graphs, posterior models, MCTS, Pareto archives, or multi-agent
supervision to this first study.

The three-seed TabMini development block is recorded in
`docs/agenthpobench-egab-development-v1.md`. It shows the intended action
savings but also a delayed-gain failure under `patience=2`; use it to select a
full-budget policy before making an endpoint claim.

The repository's selective scientific prior advisor remains available for
legacy studies and compatibility. It is not required by the minimal EGAB
runtime and should not be used to enlarge the main claim.

## Experiment Design

The related work supports two mechanisms only. Reflexion and ProTeGi motivate a
short textual record connecting the previous proposal to its observed result.
AgentOptimizer motivates retaining a degraded update in feedback and protecting
the best known result. Its rollback and consecutive-failure stop are omitted
because they can block delayed gains. MIPRO reinforces grounding the proposal
in the task, metric, incumbent, and legal action set. EGAB implements these
ideas with one proposal and one incumbent; it does not import beam search,
surrogate models, DFS, archives, or language backpropagation.

Later evaluation should report `best@budget`, incumbent AUC over actions,
actions-to-threshold, cost-to-success, and gain over the starting baseline under
matched Base, EGAB, and No-reflection runs. The strict claim `EGAB > Base`
remains an empirical hypothesis, not a controller invariant.

References: Reflexion (<https://arxiv.org/abs/2303.11366v4>), ProTeGi
(<https://ar5iv.labs.arxiv.org/html/2305.03495>), AgentOptimizer
(<https://arxiv.org/pdf/2402.11359>), and MIPRO
(<https://arxiv.org/html/2406.11695v1>).
