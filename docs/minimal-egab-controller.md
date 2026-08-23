# Minimal EGAB Runtime

EGAB's current runtime is a small outer controller for an existing autonomous
agent. Its purpose is agent-optimization efficiency under a fixed task budget,
not a new equation-discovery model or a second planning system.

The loop is:

```text
observe public feedback -> reflect and propose -> choose an affordable action
-> execute -> keep the best result -> stop on quality, budget, or patience
```

The controller only exposes a compact state summary: the task id, remaining
budget, best public candidate and score, last feedback, recent failures, and
the number of rounds without improvement. It rejects unknown, unaffordable,
and exact-repeat actions. The first valid proposal is used; if the proposal is
invalid, EGAB takes the first affordable non-repeat action. If no such action
fits, the loop stops instead of silently repeating an action.

The implementation is intentionally small:

- `scripts/minimal_controller.py` contains the state machine.
- `scripts/run_minimal_controller.py` replays an immutable JSON step manifest.
- `scripts/run_egab_experiment.py` runs matched `Base`, `EGAB`, and
  `No-reflection` arms through a small task adapter.
- `egab.py minimal-loop <input.json> --output <result.json>` runs the replay.

To connect a real Agent, implement `create_adapter(task_id, seed, arm,
output_dir, run_spec)` with `valid_actions`, `propose`, and `execute` methods,
then run:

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
while `EGAB` additionally receives the compact controller state and may stop
early. `No-reflection` uses the fixed legal-action order.

The first matched study should use three arms: `Base`, `EGAB`, and a
`No-reflection` ablation. Keep task instances, model, seeds, public feedback,
retry policy, and budget identical. Report fixed-budget quality,
cost-to-success, and wasted actions. The replay result exposes
`cost_to_success` and `wasted_actions` directly so the analysis does not need a
second controller. An action is counted as wasted when it reports a failure or
does not improve the public best score. Do not add candidate graphs, posterior
models, MCTS, Pareto archives, or multi-agent supervision to this first study.

The three-seed TabMini development block is recorded in
`docs/agenthpobench-egab-development-v1.md`. It shows the intended action
savings but also a delayed-gain failure under `patience=2`; use it to select a
stopping-policy frontier before making an endpoint claim.

The repository's selective scientific prior advisor remains available for
legacy studies and compatibility. It is not required by the minimal EGAB
runtime and should not be used to enlarge the main claim.

## Design Precedents

The minimal choices follow existing agent-optimization work: Reflexion motivates
short feedback memory, GEPA motivates feedback-guided updates and best-candidate
retention, and AFlow motivates budget curves and early stopping. EGAB borrows
these simple mechanisms without importing genetic search, MCTS, or a Bayesian
model.

- Reflexion: <https://arxiv.org/abs/2303.11366>
- GEPA: <https://arxiv.org/abs/2507.19457>
- AFlow: <https://proceedings.iclr.cc/paper_files/paper/2025/file/5492ecbce4439401798dcd2c90be94cd-Paper-Conference.pdf>
- Cost-aware Bayesian optimization: <https://arxiv.org/abs/2011.11456v2>
