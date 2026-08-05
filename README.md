# Evidence-Guided Agent Briefing

Evidence-Guided Agent Briefing (EGAB) is a research system for isolating and testing **source-grounded Bayesian startup priors** in autonomous scientific search.

For a first-time task, EGAB retrieves literature that defines one scientific property and freezes exact local passages. A separate reviewed cohort records the same property's outcomes on comparable, target-disjoint tasks. The deterministic EGAB-Lite bridge estimates an audited `Beta(1,1)` probability from those task outcomes, never from paper support counts, and abstains when the literature and empirical directions disagree. DeepScientist or AutoResearch receives the literature provenance and admitted startup probability before its first autonomous action; calibration task identities and outcomes remain controller-private. The downstream agent retains an open hypothesis space and owns all later experimentation and adaptation.

EGAB studies one controlled question:

> Does a literature-derived prior improve the early, finite-budget search of an otherwise unchanged research agent?

EGAB is not a full AI scientist, a candidate generator, a route menu, a reranker, or an online Bayesian optimizer.

## Current Research Status

The paper mainline is **EGAB-Lite**, a minimal direct startup-prior experiment:

- retrieve and freeze task-relevant sources;
- compile one binary scientific property from exact passages and a direct
  probability from separate target-disjoint task outcomes;
- expose the brief once before round 1;
- let DeepScientist or AutoResearch generate freely from the open action space;
- never generate, rank, or restrict candidates and never update the prior online.

The main arms are `NATIVE`, `EVIDENCE_ONLY`, and `LITERATURE_PRIOR`. The primary
contrast is Literature minus Evidence-only. `UNIFORM_PRIOR` is an optional
probability ablation, not a required part of the first system result.

The first preregistered EGAB-Lite campaign produced a positive
**startup-efficiency** result on LLM-SRBench population-growth tasks.
Across six tasks and both DeepScientist and AutoResearch, Literature Prior beat
Native in `12/12` task-framework blocks and Evidence Only in all `11/11`
estimable blocks on first-round official ID test NMSE. The mean paired log10 gains
were `0.7691` and `0.7931`; six-task cluster-bootstrap 95% intervals remained
positive. Effects were heterogeneous and median gains were small, and the
Literature arm did not consistently retain an endpoint advantage after round
2. A post-run audit found that the snapshot builder used official `test` while
the frozen protocol labeled the endpoint `ood_test`; therefore this is positive
ID evidence, not a confirmatory OOD result. See
[the confirmatory result package](results/llm-srbench-bpg-confirmatory-v2/README.md),
[the endpoint erratum](results/llm-srbench-bpg-confirmatory-v2/ENDPOINT_ERRATUM.md),
[the locked paper mainline](docs/egab-lite-paper-mainline.md), and
[the current system audit](docs/egab-system-audit-20260804.md).

- [All experiments summary](docs/EGAB_ALL_EXPERIMENTS_SUMMARY_20260724.md)
- [V15 final negative result](docs/egab-v15-final-negative-result-20260727.md)
- [Matbench Phonons development result and runner correction](docs/egab-matbench-phonons-development-result-20260729.md)
- [Fresh GeneNetWeaver protocol](docs/egab-gnw-fresh-v1-protocol.md)
- [Fresh GeneNetWeaver DeepScientist result](docs/egab-gnw-fresh-v1-deepscientist-result-20260729.md)
- [Fresh GeneNetWeaver sampled-state V2 protocol](docs/egab-gnw-fresh-state-prior-v2-protocol.md)
- [Operational-prior repair and next causal experiment](docs/egab-operational-prior-repair-20260731.md)
- [Fresh GeneNetWeaver sampled-state V2 result](docs/egab-gnw-fresh-state-v2-result-20260729.md)
- [Fresh GeneNetWeaver AutoResearch replication protocol](docs/egab-gnw-fresh-state-autoresearch-replication-v1-protocol.md)
- [Fresh GeneNetWeaver AutoResearch replication result](docs/egab-gnw-fresh-state-autoresearch-replication-v1-result-20260730.md)
- [Fresh GeneNetWeaver hidden confirmatory protocol](docs/egab-gnw-fresh-state-hidden-confirmatory-v1-protocol.md)
- [Fresh GeneNetWeaver hidden V1 generation failure](docs/egab-gnw-fresh-state-hidden-v1-generation-failure-20260730.md)
- [Fresh GeneNetWeaver hidden confirmatory V2 protocol](docs/egab-gnw-fresh-state-hidden-confirmatory-v2-protocol.md)
- [Fresh GeneNetWeaver hidden confirmatory V2 result](docs/egab-gnw-fresh-state-hidden-confirmatory-v2-result-20260730.md)
- [Fresh PMLB GAMETES sampled-state protocol](docs/egab-pmlb-gametes-fresh-state-v1-protocol.md)
- [Fresh PMLB GAMETES sampled-state result](docs/egab-pmlb-gametes-fresh-state-v1-result-20260730.md)
- [Fresh GeneNetWeaver paper-readiness and dependence audit](docs/egab-gnw-paper-readiness-analysis-20260730.md)
- [LLM-SRBench BPG confirmatory result](results/llm-srbench-bpg-confirmatory-v2/CAMPAIGN_RESULT.md)

## System Design

```text
task contract
    -> literature search and exact-passage snapshot
    -> review one binary property and literature direction
    -> separate frozen target-disjoint task-outcome cohort
    -> provenance, scope, leakage, and direction-agreement audit
    -> source-family-clustered empirical reference cases
    -> property probability and leave-one-family-out robustness checks
    -> complete literature store with empirical case identities controller-private
    -> frozen, arm-isolated startup context
    -> round-1 open-space hypothesis generation
    -> native multi-round research-agent search
    -> endpoint and prior-use analysis
```

### 1. Local evidence store

EGAB downloads retained source material instead of relying only on generated summaries. Every admitted literature claim must match an exact character span in a local source snapshot. All non-Native evidence arms can search the same literature. Empirical calibration case identities, matches, and outcomes are never exposed. Missing task outcomes are treated as unknown, not false.

### 2. Atomic predictive prior

The EGAB-Lite compiler represents each uncertain task property as an atomic card with:

- explicit true and false states;
- scope conditions;
- falsifiable observations for both states;
- literature source identifiers and exact passage locators;
- a posterior probability from target-disjoint task outcomes and a
  leave-one-task-family-out robustness audit.

For binary reference cases, EGAB uses a `Beta(1,1)` base prior. With `s` explicit positive cases and `f` explicit negative cases, the posterior mean is:

```text
p(z = true | D) = (1 + s) / (2 + s + f)
```

The agent receives the uncertain property and its probability, not an algorithm recommendation, route boundary, candidate set, or controller utility bridge. The generated `scientific_hypothesis.json` owns all implementation choices.

### 3. Startup-only intervention

The frozen context is mounted for the first proposal only. Later rounds continue from the incumbent and public history without remounting the evidence package or probability card. This preserves the intended intervention: a Bayesian starting condition rather than repeated guidance.

### 4. Open research-agent execution

DeepScientist and AutoResearch remain the executors. EGAB does not restrict their
candidate set, supply or rank native proposals, force prior use, or update the
prior after observing scores. The agent generates one hypothesis directly from
the open action space. Confirmatory cells use the same fixed model-call budget
and allow no conditional repair.

## Core Artifacts

| Artifact | Role |
|---|---|
| `evidence.json` and `sources/` | Frozen task-local source snapshot with provenance and hashes |
| `literature_grounding.json` | Agent-visible property semantics bound to exact literature passages |
| `reference_class_cases.frozen.json` | Controller-private positive and negative target-disjoint task outcomes |
| `empirical_calibration_scope.json` | Prospectivity, target-disjointness, and calibration bindings |
| `prior_admission.json` | Literature/empirical direction gate and abstention decision |
| `task_conditioning_audit.frozen.json` | Public-C0 context matches, abstention reasons, and treatment-blind hashes |
| `predictive_prior.conditioned.json` | Task-conditioned posterior probabilities, uncertainty, and robustness results |
| `prior_calibration_report.json` | Leave-one-source-cluster-out robustness metrics and state-coverage audit |
| `arms/<ARM>/evidence_store.json` | Complete Agent-visible raw source index, identical across all non-Native arms |
| `arms/<ARM>/task_start_prior.json` | Arm-specific agent-facing startup prior |
| `arms/<ARM>/arm_manifest.json` | Artifact identity, isolation, and experiment contract |
| `scientific_hypothesis.json` | Open-space hypothesis; V2 additionally freezes the executable operator and invariants |
| `evidence_use_trace.json` | Post-run record of prior use, modification, rejection, and evidence access |

## Controlled Experiment

The main experiment uses three randomized arms:

| Arm | Input | Identifies |
|---|---|---|
| `NATIVE` | No EGAB evidence or prior | Native cold-start behavior |
| `EVIDENCE_ONLY` | Identical downloaded sources, no probability card | Retrieval and extra-information effect |
| `LITERATURE_PRIOR` | Identical sources plus one direct source-grounded prior brief | Compiled startup-prior effect |

`UNIFORM_PRIOR` may be added as a fourth arm when a numeric-probability ablation
is needed. All counted comparisons hold fixed the task, starting workspace,
framework, model/backend, budget, evaluator, editable surface, and complete
evidence-store hash. Arm order is randomized within replicate blocks, but model
calls are independent: the design does not claim paired model seeds or common
random numbers.

Primary outcomes are benchmark-native round-1 quality and best-so-far area over a fixed multi-round budget. Final endpoint, rounds/time/tokens to target, invalid-run rate, and measured context cost are reported alongside them. Prior-read, prior-use, factor-coverage, and evidence-access traces are mechanism measurements, not substitutes for endpoint improvement.

## Installation

EGAB requires Python 3.10 or newer.

```bash
git clone https://github.com/LikC1606/evidence-guided-agent-briefing.git
cd evidence-guided-agent-briefing
python -m pip install -e .
egab doctor
egab self-test
```

## Mainline Workflow

Build a frozen task-local evidence package:

```bash
egab task-prior \
  --task-contract path/to/task_contract.json \
  --output path/to/evidence_package \
  --provider full \
  --require-complete-retrieval \
  --prior-mode latent-scientific-prior
```

The strict retrieval flag requires every provider/query attempt to complete,
at least one screened candidate per query, and an explicit task-specific
retain/reject reason for every screened candidate. Next review one exhaustive
curation file and compile it into source-clustered cases, exact public-context
matching, a source-family audit, and the Beta prior:

```bash
egab egab-lite-cohort \
  --package path/to/evidence_package \
  --curation path/to/reference_curation.json \
  --output path/to/reference_cohort
```

`unknown` cases are retained for audit but never counted as negative evidence.
The curation step defines no algorithm or candidate action. Finalize EGAB-Lite
from the retrieved package and hash-bound cohort:

```bash
egab predictive-prior-lite \
  --package path/to/evidence_package \
  --cohort path/to/reference_cohort \
  --output path/to/finalized_task
```

Then admit the task prospectively using only treatment-blind information: the
frozen prior, source-independence audit, and Native-headroom screen:

```bash
egab egab-lite-admit \
  --finalization path/to/finalized_task/FINALIZATION_DECISION.json \
  --source-audit path/to/reference_cohort/source_independence_audit.json \
  --native-screen path/to/native_screen.json \
  --output path/to/TASK_ADMISSION.json
```

This gate defines no candidates and rejects early Native saturation, target
leakage, or non-external evidence. It also rejects a source audit whose
reference-case hash differs from the finalized prior. An optional
`--open-action-audit` may be attached later as a mechanism diagnostic, but its
action shift is never used to select tasks or permit the efficacy campaign.

Before model calls, freeze and audit the small plumbing canary:

```bash
egab egab-lite-canary \
  --arms path/to/finalized_task/arms \
  --task-admission path/to/TASK_ADMISSION.json \
  --framework deepscientist \
  --output path/to/CANARY_PROTOCOL.json
```

The canary checks arm isolation, verifies that the arms match an admitted
treatment-blind task decision, and randomizes `3 arms x 3 replicates x 1 round`.
Each development cell has exactly two scheduled model calls and no conditional
repair call. An invalid public candidate restores the frozen incumbent and
records zero public utility; an Agent or evaluator failure aborts the complete
block instead of being selectively omitted. The canary still needs task-specific
workspace, metric, evaluator, and runtime bindings before execution. It validates
plumbing only; it is not an efficacy result.

The finalizer either records an explicit rejection or creates isolated experiment arms. Inspect the framework adapters and campaign runner with:
The executable campaign implementation is `scripts/run_fixed_prior_campaign.py`.

```bash
egab task-prior-mount-deepscientist --help
egab task-prior-mount-autoresearch --help
python -c "from scripts.run_fixed_prior_campaign import run_fixed_cell; help(run_fixed_cell)"
```

After task-specific launchers finish the frozen cells, collect their per-round
records and analyze the preregistered trajectory outcomes without hand-built
spreadsheets:

```bash
egab egab-lite-collect \
  --campaign-root path/to/campaign \
  --metric-key score \
  --output path/to/results.json

egab egab-lite-analyze \
  --input path/to/results.json \
  --metric-field score \
  --metric-direction increase \
  --round-field round \
  --output path/to/analysis.json
```

See the [quickstart](docs/quickstart.md) and [CLI reference](docs/cli-reference.md) for complete inputs and compatibility commands.

## Admission Boundary

EGAB abstains rather than manufacturing a prior when the source package cannot support one. A paper-facing treatment requires:

- at least one unresolved, decision-relevant task factor;
- explicit cases bound to retained evidence and grouped by independent `source_cluster_id`;
- a non-neutral posterior with source-level direction stability;
- distinguishable observations under both factor states;
- a clean leakage and artifact-isolation audit.

These gates test whether the prior could have conditional Bayes value. They do not guarantee an endpoint gain.

## Repository Guide

- [Collaborator handoff](docs/collaborator-handoff.md): operational setup, artifact flow, and claim boundaries.
- [Paper story lock](docs/paper-story-lock.md): research question, claims, and causal framing.
- [Prior curation design](docs/superpowers/specs/2026-07-27-egab-prior-curation.md): current agent-facing prior contract.
- [Living Prior V2](docs/egab-living-prior-v1.md): dynamic literature and task-result updates over open research generation.
- [Venue-readiness roadmap](docs/venue-readiness-roadmap.md): required paper-level experiment matrix.
- [Repository map](docs/repository-map.md): implementation and artifact ownership.
- [Research-agent benchmark plan](docs/research-agent-benchmark-plan.md): benchmark selection and evaluation criteria.
- [`schemas/`](schemas): machine-checkable artifact contracts.
- [`scripts/`](scripts): acquisition, compilation, arm generation, execution, and analysis.
- [`tests/`](tests): offline regression and release-safety coverage.

Historical soft-prior, dynamic-belief, verified-policy, V9, V12, V13 (`predictive-prior-v13`), V14, V15, and `PERMUTED_PRIOR` commands remain available for exact reproduction and ablation. They are not interchangeable with the EGAB-Lite paper profile.

## Development Checks

```bash
python -m pytest -q tests
python scripts/check_doc_links.py
python scripts/check_repository_manifest.py
python scripts/check_release_safety.py
```

The release check rejects obvious credentials, private workstation paths, malformed repository manifests, and broken documentation links.

## License and Citation

EGAB is released under the Apache-2.0 license. See [LICENSE](LICENSE).

If you use EGAB in research, cite the repository metadata in [CITATION.cff](CITATION.cff).
