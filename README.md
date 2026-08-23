# EGAB: Evidence-Guided Optimization for Autonomous Agents

EGAB is an outer optimization layer for autonomous scientific agents. It helps
an agent spend a finite experiment, compute, or fitting budget on useful search:
choose informative experiments, avoid repeated or low-value routes, retain
promising candidates, and pivot when public feedback contradicts a prior.

The downstream agent remains responsible for proposing hypotheses, choosing
legal actions, executing experiments, and submitting the result. EGAB changes
the information and routing state around that loop; it does not replace the
agent, close the hypothesis space, reveal hidden answers, or claim a universal
endpoint improvement.

The package, CLI, and legacy integrations retain `EGAB` for compatibility. The
paper-facing method is Evidence-Guided Experiment Planning.

## Paper positioning

The central question is workflow efficiency under a fixed budget:

> With the same agent, task, public feedback, evaluator, seed, and budget, can
> EGAB produce more useful decisions with less wasted search?

Evidence cards, public-feedback adaptation, decay, backoff, and candidate
portfolios are implementation mechanisms for this claim. The primary evidence
is cost-to-success, fixed-budget utility, search waste, and decision reliability;
final endpoint scores are reported separately and only under matched runs.

The CLI implements the frozen `STATIC_CARDS` compiler, matched prose/native
controls, the `ADAPTIVE_PRIOR` runtime, a frozen-producer public-feedback
adapter, an arm-invariant history/incumbent scaffold, and verifier-side replay.
Current static experiments must not be described as efficacy evidence for the
adaptive component.

## Quick Start

```bash
python -m pip install -e .
egab doctor
egab self-test

egab prior-render examples/activescibench-chem/prior_cards.json \
  --task-contract examples/activescibench-chem/task_context.json --overwrite
egab prior-free-text examples/activescibench-chem/prior_cards.json \
  --task-contract examples/activescibench-chem/task_context.json \
  --match-agents examples/activescibench-chem/AGENTS.md \
  --output-dir examples/activescibench-chem --overwrite
egab prior-validate examples/activescibench-chem/prior_cards.json \
  --task-contract examples/activescibench-chem/task_context.json \
  --agents examples/activescibench-chem/AGENTS.md \
  --manifest examples/activescibench-chem/prior_manifest.json \
  --free-text-prior examples/activescibench-chem/free_text_prior.md \
  --free-text-manifest examples/activescibench-chem/free_text_manifest.json \
  --native-manifest examples/activescibench-chem/native_manifest.json \
  --require-reviewed

egab prior-runtime init \
  --bundle examples/activescibench-chem/prior_cards.json \
  --manifest examples/activescibench-chem/prior_manifest.json \
  --task-contract examples/activescibench-chem/task_context.json \
  --agents examples/activescibench-chem/AGENTS.md \
  --direction higher --output-dir artifacts/adaptive-run
```

For the full operational path, see [docs/quickstart.md](docs/quickstart.md) and
[docs/collaborator-handoff.md](docs/collaborator-handoff.md).

## Core Workflow

```text
task contract + frozen source snapshots
        -> falsifiable prior cards
        -> evidence-equivalent prose + static-card controls
        -> frozen public checker + public-feedback envelope
        -> arm-invariant public history/incumbent state
        -> decaying prior + candidate portfolio
        -> pre-execution agent-visible workspace audit
        -> free-route agent + native feedback
        -> verifier-side replay ledger
        -> process metrics + task-native endpoint
```

Required artifacts are `task_context.json`, `prior_cards.json`,
`prior_manifest.json`, `native_manifest.json`, rendered `AGENTS.md`, matched
`free_text_prior.md` and `free_text_manifest.json`, and explicit workspace-audit,
endpoint/process, and exclusion summaries. Adaptive runs additionally maintain
`prior_runtime_state.json`, `candidate_portfolio.json`, public runtime events,
and `prior_planning_view.md`. Every arm maintains the same agent-visible
`public_run_state.json` / `.md`; keep feedback envelopes,
`public_feedback_binding.json`, and `belief_ledger.json` verifier-only. Use
`egab prior-feedback` to normalize frozen-checker output, `egab prior-study` to
update the shared scaffold, `egab prior-workspace-audit` before execution,
`egab prior-ledger` for replay, and `egab prior-metrics` for first-half DRIY.

Run `egab prior-pilot` before external experiments. Use `egab prior-power` to
freeze sample size and practical/harm thresholds, then `egab prior-gate` for
pilot, confirmatory, and replication decisions. These gates can change launch
scope or claim strength; they must not select tasks from pilot outcomes or
rewrite cards from the current ablation.
Use `egab prior-task-vectorization` to materialize the bundled
MLAgentBench-derived systems candidate when expanding an outcome-blind catalog.
The command separates the agent workspace from a hash-bound verifier bundle,
rejects self-reported timing, and freezes Python/NumPy and single-thread timing
settings. It also emits a `study_bundle` containing matched structured, prose,
native, and adaptive-feedback resources. Run `egab prior-study-vectorization-smoke
--output-root <fresh_dir>` to verify the
four-arm feedback mechanics without a model or endpoint. Its `ready` and smoke
statuses are mechanical only; neither replaces a frozen cohort screen or
authorizes a run.
Read `docs/vectorization-autoresearch-preregistration.md`, then use
`egab prior-vectorization-autoresearch --freeze-only` and `--resume` for the
model-driven four-arm search. The runner freezes all 24 order permutations for
confirmation, records invalid attempts, updates cards only in `ADAPTIVE_PRIOR`,
and cannot open the endpoint. An incomplete order block is infrastructure-only.
After a complete search, run `egab prior-vectorization-autoresearch-score
--audit-only`; open the sealed endpoint only in a fresh output root with
`--analysis-contract configs/vectorization_endpoint_analysis_contract.json
--open`. The scorer verifies every search and verifier hash, retains invalid
endpoint observations, and analyzes all four arms without modifying the search.
See [docs/vectorization-endpoint-scoring.md](docs/vectorization-endpoint-scoring.md).
Use `egab prior-task-whoandwhen` with a local A2P checkout to materialize the
Algorithm-Generated Who&When attribution candidate. It creates a fixed,
path-seeded public-calibration/final-evaluation/reserve split, removes source
identifiers and attribution labels from case inputs, and scores strict joint
agent-and-step accuracy with missing or invalid rows retained in the
denominator. Final labels remain verifier-only. This derived endpoint is not an
official A2P result, and materializer readiness carries no efficacy claim.
Use `egab prior-task-cifar10` only when both the audited MLAgentBench source and
a local standard `cifar-10-batches-py` dataset are already present. The command
never downloads data: it verifies official batch MD5 values, creates labeled
train/calibration data plus unlabeled evaluation images, and keeps final labels,
source indices, and a replication reserve verifier-only. Its strict NPZ parser
counts missing, duplicate, and invalid rows as wrong. Static asset readiness
without materialized data is not an executable sixth task.
Use `egab prior-task-yelp` only with the pinned, already-present Hugging Face
Yelp Review Full snapshot. The command verifies source hashes, performs a
label/text-independent deterministic subset selection, leaves calibration
texts unlabeled in the agent workspace, and separates calibration labels,
final labels, source indices, scorers, and a replication reserve into
harness/verifier bundles. The resulting CPU-sized task is a hardened
derivative, not an official Yelp leaderboard endpoint; `--check-only` alone is
not executable.
Run `egab prior-yelp-autoresearch` for the frozen three-arm search and
`egab prior-yelp-autoresearch-score` only after every arm completes. The scorer's
`--verify-existing` mode recomputes report, aggregation, completion-marker, and
exclusion-audit integrity without reopening the endpoint.
Before screening confirmatory tasks, run `egab prior-cohort init` on a complete
catalog that contains task mechanics but no outcome fields. Complete every
eligible row with a frozen human or `automated_preflight` rubric, then evaluate
it with `egab prior-cohort evaluate`. Automated screening is not independent
human validation. The deterministic report deduplicates copied task roots and enforces
task-family, execution-mode, and domain-pack coverage. A blocked cohort is not
a confirmatory sample.
After a pilot `GO`, run `egab prior-freeze` on the tracked confirmatory study
specification. It binds every task workspace tree and three-arm artifact, execution setting,
endpoint implementation, task catalog, cohort review, analysis rule, and
deterministic arm schedule to one clean Git commit. A `BLOCKED` freeze report
does not authorize launch.
Use `egab prior-confirmatory` for the frozen equal-task, task-cluster
randomization and bootstrap analysis before evaluating the confirmatory gate.
Use `egab prior-endpoints` to bind raw benchmark outputs to the same run index
and decide whether the final claim scope remains `process_only` or can become
`process_and_endpoint`.

## Adaptive Study Arms

| Arm | Agent-visible addition | Role |
|---|---|---|
| `NATIVE` | none | native reference |
| `EVIDENCE_PROSE` | evidence-equivalent prose | evidence-content effect |
| `STATIC_CARDS` | evidence-equivalent falsifiable cards | representation-structure effect |
| `ADAPTIVE_PRIOR` | the same cards plus public-feedback state, decay, backoff, and portfolio | runtime-adaptation effect |

Pair by task and seed with the same model, tools, public feedback, evaluator,
launcher, legal edits, candidate-retention affordances, and equal budget. The
primary new comparison is `ADAPTIVE_PRIOR` versus `STATIC_CARDS`. The current
CLI and frozen studies use compatibility labels `FREE_TEXT` and
`STRUCTURED_PRIOR` for the two static evidence arms. The runtime, generic
producer, and arm-matched scaffold are implemented. Before an adaptive
confirmatory study, freeze the selected benchmark's public checker, adapter
configuration, mount contract, and matched execution harness.

## Evidence Boundary

Supported as artifact/protocol properties:

- cards link claims to rivals, tests, exact source spans, and transfer limits;
- runtime observations must override static prior text in the adaptive profile;
- the legal hypothesis and action spaces remain open;
- hashes, review status, ledger replay, exclusions, and process/endpoint
  separation are auditable.

Current ActiveSciBench-Chem v8c-v10 records and the hardened Yelp pilots test
static documents only. Yelp v2 produced a mean `STRUCTURED_PRIOR - FREE_TEXT`
accuracy delta of `-0.000533` over three blocks (`1/0/2`), while the
pre-registered disjoint v3 partition produced `+0.006633` over six chronological
blocks (`5/1/0`). V3 structured still trailed native search by `-0.005033`, and
its process metrics did not establish DRIY mediation. These results motivate
runtime adaptation but provide no evidence for it. Proxy review and automated
screening are not independent human validation.
The four-arm vectorization endpoint has now been opened under a separate
hash-bound addendum: all 96 observations were valid, but the primary
`ADAPTIVE_PRIOR - STATIC_CARDS` contrast had mean relative runtime delta
`-0.009361`, median `+0.017829`, 95% bootstrap CI `[-0.086637, +0.064188]`,
and exact sign-test `p=0.541`. It is a descriptive within-task null result,
not evidence of broad efficacy; see
[docs/vectorization-endpoint-results.md](docs/vectorization-endpoint-results.md).

## Documentation

- Complete skill, paper, method, and experiment design:
  [docs/skill-paper-method-and-experiment-design.md](docs/skill-paper-method-and-experiment-design.md)
- Method and claim boundaries: [docs/paper-draft.md](docs/paper-draft.md),
  [docs/PAPER_STORYLINE.md](docs/PAPER_STORYLINE.md),
  [docs/PAPER_GAPS_AND_NEXT_STEPS.md](docs/PAPER_GAPS_AND_NEXT_STEPS.md),
  [docs/paper-story-lock.md](docs/paper-story-lock.md),
  [docs/paper-claim-ledger.md](docs/paper-claim-ledger.md)
- Confirmatory protocol: [docs/confirmatory-protocol-v1.md](docs/confirmatory-protocol-v1.md)
- Vectorization sealed endpoint procedure and results:
  [docs/vectorization-endpoint-scoring.md](docs/vectorization-endpoint-scoring.md),
  [docs/vectorization-endpoint-results.md](docs/vectorization-endpoint-results.md)
- Hardened Yelp pilot: [docs/yelp-autoresearch-pilot-v2.md](docs/yelp-autoresearch-pilot-v2.md)
- Hardened Yelp v3 preregistration: [docs/yelp-autoresearch-v3-preregistration.md](docs/yelp-autoresearch-v3-preregistration.md)
- Hardened Yelp v3 results: [docs/yelp-autoresearch-pilot-v3.md](docs/yelp-autoresearch-pilot-v3.md)
- Method card: [references/egab-method-card.md](references/egab-method-card.md)
- CLI and collaborator guides: [docs/cli-reference.md](docs/cli-reference.md),
  [docs/collaborator-handoff.md](docs/collaborator-handoff.md)
- Historical project context: [docs/project-initiation-report.md](docs/project-initiation-report.md)

## Compatibility Surface

Existing consumers may still use the old evidence-to-policy compiler and its
`policy_ir.json` / `agent_brief.md` artifacts. Historical matched arms include
`NO_BRIEF`, `FREE_TEXT_BRIEF`, and `VERIFIED_POLICY_BRIEF`; they are maintained
as compatibility or separate legacy studies, not silently substituted for the
primary `NATIVE` / `FREE_TEXT` / `STRUCTURED_PRIOR` experiment.

See [docs/evidence-to-policy-compiler.md](docs/evidence-to-policy-compiler.md),
[docs/experiments/t3-gpt55-strict/README.md](docs/experiments/t3-gpt55-strict/README.md),
and [docs/cli-reference.md](docs/cli-reference.md) for those interfaces.

## Development Checks

```bash
make self-test
make check
make release-check
```

The repository is released under Apache-2.0. See `LICENSE` and `CITATION.cff`.
