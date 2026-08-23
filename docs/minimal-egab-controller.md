# Minimal EGAB Runtime

EGAB's current runtime is a small outer controller for an existing autonomous
agent. Its purpose is agent-optimization efficiency under a fixed task budget,
not a new equation-discovery model or a second planning system.

The loop is:

```text
observe public feedback -> reflect and propose -> choose an affordable action
-> execute -> accept improvement or restore incumbent
-> stop on quality, budget, or patience
```

The controller only exposes a compact state summary: the task id, remaining
budget, best public candidate and score, the last three public trial records,
and the number of rounds without improvement. It rejects unknown,
unaffordable, and immediate exact-repeat actions, and advertises the current
affordable non-repeat actions to the proposer. The first valid proposal is
used; if the proposal is invalid, EGAB takes the first affordable non-repeat
action. If no such action fits, the loop stops instead of silently repeating
an action. The summary still lists all evaluated actions, but does not ban an
older field edit that may form a new candidate after other fields change.

When an adapter implements the optional `restore_incumbent(candidate)` hook,
EGAB withdraws an edit that does not improve the public score and restores the
best known candidate before the next proposal. The failed action, its proposal
reason, score, and rollback marker remain in the three-event feedback window so
the proposer can diagnose the mismatch and change direction. Restoration does
not consume evaluation budget and must only be exposed by adapters where
reverting local agent state is itself free. An adapter without this hook retains
the best result for final selection but does not mutate its execution state.

Patience is a bounded exploration rule rather than an immediate stop: the
default controller completes three rounds before a no-improvement stop can
fire. This prevents a bad first intervention followed by one ambiguous trial
from ending the search before a delayed recovery route is attempted.

The implementation is intentionally small:

- `scripts/minimal_controller.py` contains the state machine.
- `scripts/run_minimal_controller.py` replays an immutable JSON step manifest.
- `scripts/run_egab_experiment.py` runs matched `Base`, `EGAB`, and
  `No-reflection` arms through a small task adapter.
- `egab.py minimal-loop <input.json> --output <result.json>` runs the replay.

To connect a real Agent, implement `create_adapter(task_id, seed, arm,
output_dir, run_spec)` with `valid_actions`, `propose`, and `execute` methods.
Reversible adapters may additionally implement `restore_incumbent`. Then run:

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
study with the same task, model, retry policy, and budget in all three arms.
For the bundled adapter, both `Base` and `EGAB` use the same Codex proposer;
`Base` receives the benchmark's raw public history and runs the full budget,
while `EGAB` receives the current and best configurations, the compact
controller state, and only the last three public trials. It may stop early.
The adapter removes edits that already match the restored current configuration
before proposing, so rollback cannot turn an older action into a paid no-op.
`No-reflection` uses the same state-changing filter and fixed action order.

The first matched study should use three arms: `Base`, `EGAB`, and a
`No-reflection` ablation. Keep task instances, model, seeds, public feedback,
retry policy, and budget identical. Report fixed-budget quality,
cost-to-success, wasted actions, and rollbacks. The replay result exposes
`cost_to_success`, `wasted_actions`, and `rollback_count` directly so the
analysis does not need a second controller. An action is counted as wasted when
it reports a failure or does not improve the public best score. Do not add
candidate graphs, posterior models, MCTS, Pareto archives, or multi-agent
supervision to this first study.

The three-seed TabMini development block is recorded in
`docs/agenthpobench-egab-development-v1.md`. It shows the intended action
savings but also a delayed-gain failure under `patience=2`; use it to select a
stopping-policy frontier before making an endpoint claim.

The repository's selective scientific prior advisor remains available for
legacy studies and compatibility. It is not required by the minimal EGAB
runtime and should not be used to enlarge the main claim.

## Experiment Design

The next experiment should evaluate the controller as a fixed-budget optimizer,
not only compare one final score. Reflexion motivates converting scalar or
free-form feedback into a short episodic memory; OPRO motivates exposing an
optimization trajectory of past solutions and scores; GEPA motivates extracting
natural-language lessons from rollouts while retaining exploration instead of
following one greedy incumbent. These ideas support the current three-round
warm-up and three-event public trajectory, but do not require importing their
larger search algorithms.

The additional related-work pass narrows the transferable design further:

| Work | Mechanism used in the paper | EGAB decision |
| --- | --- | --- |
| ProTeGi | Turns minibatch errors into textual criticism and directed prompt edits, then uses beam and bandit selection. | Keep short failure feedback for the next edit; do not import beam or bandit search. |
| MIPRO | Grounds proposals in the task, program, data, metric, and demonstrations, then searches combinations with minibatch evaluation and a surrogate. | Expose task, incumbent, current state, score, and legal actions; do not add a surrogate. |
| AgentOptimizer | Withdraws a function update when training performance drops, records the failed update and score for the next proposal, and stops after consecutive failures. | Add incumbent rollback, retained failure feedback, and patience. This is the closest implementation precedent. |
| Agent Workflow Memory | Induces reusable workflows only from trajectories accepted by an evaluator. | Treat the incumbent as trusted state; do not build a workflow library yet. |
| Agent-Pro, Agent Symbolic Learning, and ADAS | Optimize policies, symbolic computation graphs, or complete agent code with DFS, language backpropagation, or an archive. | Keep them as scope boundaries; these search structures are unnecessary for the current claim. |

Use a development-only patience sweep with all other fields frozen:
`min_rounds_before_patience` in `{2, 3, 4}` and patience in `{1, 2}`. Select the
rule on development seeds using the paired frontier of best score versus
actions consumed. Freeze that rule before holdout evaluation. Report
`best@budget`, incumbent AUC over actions, actions-to-threshold,
cost-to-success, wasted actions, and delayed-recovery rate. Include Base,
EGAB, and No-reflection under identical task, model, seed, evaluator, retry,
and budget settings. Keep the final endpoint and the efficiency frontier as
separate tables.

References: Reflexion (<https://arxiv.org/abs/2303.11366v4>), OPRO
(<https://arxiv.org/abs/2309.03409>), GEPA
(<https://arxiv.org/abs/2507.19457>), AFlow
(<https://proceedings.iclr.cc/paper_files/paper/2025/file/5492ecbce4439401798dcd2c90be94cd-Paper-Conference.pdf>),
ProTeGi (<https://ar5iv.labs.arxiv.org/html/2305.03495>), MIPRO
(<https://arxiv.org/html/2406.11695v1>), AgentOptimizer
(<https://arxiv.org/pdf/2402.11359>), Agent-Pro
(<https://arxiv.org/abs/2402.17574>), Agent Symbolic Learning
(<https://arxiv.org/abs/2406.18532>), Agent Workflow Memory
(<https://arxiv.org/abs/2409.07429v1>), and ADAS
(<https://arxiv.org/abs/2408.08435>).
