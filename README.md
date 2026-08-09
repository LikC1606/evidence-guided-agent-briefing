# Evidence-Guided Experiment Planning

Evidence-Guided Experiment Planning is a document-only skill for autonomous
scientific agents that choose measurements under a finite budget. It turns
frozen source passages into a small set of falsifiable prior cards, renders a
concise `AGENTS.md`, and records how feedback changes the agent's beliefs.

The primary intervention is a **soft prior**. It may change attention and
experiment order, but it never filters legal actions, fixes an equation,
reveals a candidate set, or exposes a hidden answer. The package, CLI, and
legacy integrations retain `EGAB` for compatibility.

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
```

For the full operational path, see [docs/quickstart.md](docs/quickstart.md) and
[docs/collaborator-handoff.md](docs/collaborator-handoff.md).

## Core Workflow

```text
task contract + frozen source snapshots
        -> falsifiable prior cards
        -> concise AGENTS.md soft prior
        -> pre-execution agent-visible workspace audit
        -> free-route agent + native feedback
        -> verifier-side replay ledger
        -> DRIY/process metrics + task-native endpoint
```

Required artifacts are `task_context.json`, `prior_cards.json`,
`prior_manifest.json`, `native_manifest.json`, rendered `AGENTS.md`, matched
`free_text_prior.md` and `free_text_manifest.json`, `belief_ledger.json`, and explicit
workspace-audit, endpoint/process, and exclusion summaries. Use
`egab prior-workspace-audit` before execution and `egab prior-ledger` to replay state
transitions and `egab prior-metrics` to aggregate first-half DRIY.

Run `egab prior-pilot` before external experiments. Use `egab prior-power` to
freeze sample size and practical/harm thresholds, then `egab prior-gate` for
pilot, confirmatory, and replication decisions. These gates can change launch
scope or claim strength; they must not select tasks from pilot outcomes or
rewrite cards from the current ablation.
Use `egab prior-task-vectorization` to materialize the bundled
MLAgentBench-derived systems candidate when expanding an outcome-blind catalog.
The command separates the agent workspace from a hash-bound verifier bundle,
rejects self-reported timing, and freezes Python/NumPy and single-thread timing
settings. Its `ready` status is mechanical only; it does not replace a frozen
cohort screen or authorize a run.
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

## Confirmatory Arms

| Arm | Agent-visible addition | Role |
|---|---|---|
| `NATIVE` | none | secondary cold-start baseline |
| `FREE_TEXT` | evidence-equivalent prose | controls for source content and extra text |
| `STRUCTURED_PRIOR` | evidence-equivalent falsifiable cards | primary structure comparison |

Pair by task and seed with the same model, tools, evaluator, launcher, legal
edits, and equal budget. The primary comparison is `STRUCTURED_PRIOR` versus
`FREE_TEXT`; compare both with `NATIVE` as a secondary total-effect analysis.
The protocol and power/go-no-go rules are in
[docs/confirmatory-protocol-v1.md](docs/confirmatory-protocol-v1.md).

## Evidence Boundary

Supported as artifact/protocol properties:

- cards link claims to rivals, tests, exact source spans, and transfer limits;
- runtime observations override static prior text;
- the legal hypothesis and action spaces remain open;
- hashes, review status, ledger replay, exclusions, and process/endpoint
  separation are auditable.

Current ActiveSciBench-Chem v8c-v10 records and the hardened Yelp pilots are
development evidence only. Yelp v2 produced a mean `STRUCTURED_PRIOR -
FREE_TEXT` accuracy delta of `-0.000533` over three blocks (`1/0/2`), while the
pre-registered disjoint v3 partition produced `+0.006633` over six chronological
blocks (`5/1/0`). V3 structured still trailed native search by `-0.005033`, and
its process metrics did not establish DRIY mediation. These single-task results
do not support universal superiority or causal generalization. Proxy review and
automated screening are not independent human validation.

## Documentation

- Method and claim boundaries: [docs/paper-draft.md](docs/paper-draft.md),
  [docs/paper-story-lock.md](docs/paper-story-lock.md),
  [docs/paper-claim-ledger.md](docs/paper-claim-ledger.md)
- Confirmatory protocol: [docs/confirmatory-protocol-v1.md](docs/confirmatory-protocol-v1.md)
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
