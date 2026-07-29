# Evidence-Guided Agent Briefing

Evidence-Guided Agent Briefing (EGAB) is a research system for isolating and testing **source-grounded Bayesian startup priors** in autonomous scientific search.

For a first-time task, EGAB retrieves task-relevant papers, repositories, and documentation; freezes a local evidence snapshot; compiles a compact probability distribution over uncertain task properties; and exposes that prior to DeepScientist or AutoResearch before the first autonomous action. The downstream agent retains an open hypothesis space and owns all later experimentation and adaptation.

EGAB studies one controlled question:

> Does a literature-derived prior improve the early, finite-budget search of an otherwise unchanged research agent?

EGAB is not a full AI scientist, a candidate generator, a route menu, a reranker, or an online Bayesian optimizer.

## Current Research Status

The current paper mainline is the V13 full-distribution predictive prior with the later startup-context correction:

- the prior is built once from pre-run sources and frozen before execution;
- evidence and prior artifacts are available only in round 1;
- rounds 2 and later receive only the incumbent and public experiment history;
- the agent may use, modify, or reject the prior while proposing from an unrestricted hypothesis space;
- current-run outcomes never update the EGAB prior;
- no hidden endpoint, sibling trajectory, or post-run result may enter treatment construction.

This repository establishes the system and controlled evaluation surface. It does **not** yet establish universal efficacy. V14 produced positive internal mechanism results on selected development blocks, while V15 and the Matbench Phonons development screen were negative. The fresh GeneNetWeaver V1 DeepScientist gate also failed. A separate public development V2 then tested controller-private prior-predictive state sampling without restricting the hypothesis space: its natural-stratum weighted Literature-minus-Uniform utility difference was `+0.016667` AUPRC. An independently frozen AutoResearch public replication reproduced the result at `+0.016967`, with `+0.040061` in the causal discordant stratum, `+0.000036` in shared-true controls, and `0` in the shared-false control. Hidden V1 stopped before method evaluation when one generated network violated its frozen structural condition. A fully re-frozen V2 evaluated all 24 public-selected methods on three new structurally valid hidden networks with zero model calls: DeepScientist retained `+0.015810` and AutoResearch retained `+0.015816` AUPRC. All 72 method-case evaluations were valid, both descriptive hierarchical bootstrap intervals were positive, and the gain remained concentrated in the Literature-only-true causal stratum. A deterministic sensitivity audit retained positive effects after every estimable leave-one-case and leave-one-pair deletion, but also confirmed that GNW alone is insufficient for a general cross-task claim.

- [All experiments summary](docs/EGAB_ALL_EXPERIMENTS_SUMMARY_20260724.md)
- [V15 final negative result](docs/egab-v15-final-negative-result-20260727.md)
- [Matbench Phonons development result and runner correction](docs/egab-matbench-phonons-development-result-20260729.md)
- [Fresh GeneNetWeaver protocol](docs/egab-gnw-fresh-v1-protocol.md)
- [Fresh GeneNetWeaver DeepScientist result](docs/egab-gnw-fresh-v1-deepscientist-result-20260729.md)
- [Fresh GeneNetWeaver sampled-state V2 protocol](docs/egab-gnw-fresh-state-prior-v2-protocol.md)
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

## System Design

```text
task contract
    -> task-specific source search and download
    -> provenance, hash, scope, and leakage audit
    -> independent reference-class cases
    -> source-grounded factor probabilities and robustness checks
    -> frozen, arm-isolated startup context
    -> round-1 open-space hypothesis generation
    -> native multi-round research-agent search
    -> endpoint and prior-use analysis
```

### 1. Local evidence store

EGAB downloads retained source material instead of relying only on generated summaries. Every admitted claim is bound to an exact source, locator, and content hash. Missing mentions are treated as unknown, not false.

### 2. Atomic predictive prior

The V13 compiler represents each uncertain task property as an atomic factor with:

- explicit true and false states;
- scope conditions;
- falsifiable observations for both states;
- independent source-grounded reference cases;
- a posterior probability and leave-one-source-out robustness audit.

For binary reference cases, EGAB uses a `Beta(1,1)` base prior. With `s` explicit positive cases and `f` explicit negative cases, the posterior mean is:

```text
p(z = true | D) = (1 + s) / (2 + s + f)
```

The agent receives the uncertain property and its probability, not an algorithm recommendation. A controller-side decision bridge tests whether the factor could change expected action utility; it is an admission and analysis instrument, not a candidate selector.

### 3. Startup-only intervention

The frozen context is mounted for the first proposal only. Later rounds continue from the incumbent and public history without remounting the evidence package or probability card. This preserves the intended intervention: a Bayesian starting condition rather than repeated guidance.

### 4. Open research-agent execution

DeepScientist and AutoResearch remain the executors. EGAB does not restrict their candidate set, rank native proposals, force prior use, or update the prior after observing scores. A protocol may allow one metric-blind implementation repair, but that repair cannot inspect endpoint feedback or replace the scientific hypothesis.

## Core Artifacts

| Artifact | Role |
|---|---|
| `evidence.json` and `sources/` | Frozen task-local source snapshot with provenance and hashes |
| `reference_class_cases.frozen.json` | Explicit positive and negative cases bound to source evidence |
| `predictive_prior.compiler.json` | Posterior probabilities, uncertainty, and robustness results |
| `prior_curation_audit.json` | Controller-side atomicity, scope, actionability, traceability, and compactness checks |
| `arms/<ARM>/task_start_prior.json` | Arm-specific agent-facing startup prior |
| `arms/<ARM>/arm_manifest.json` | Artifact identity, isolation, and experiment contract |
| `scientific_hypothesis.json` | Open-space hypothesis emitted by the research agent |
| `evidence_use_trace.json` | Post-run record of prior use, modification, rejection, and evidence access |

## Controlled Experiment

The complete experiment uses five matched arms:

| Arm | Input | Identifies |
|---|---|---|
| `NATIVE` | No EGAB evidence or prior | Native cold-start behavior |
| `EVIDENCE_ONLY` | Identical downloaded sources, no probability card | Retrieval and extra-information effect |
| `UNIFORM_PRIOR` | Identical factors with probability `0.5` | Factor wording and representation effect |
| `LITERATURE_PRIOR` | Identical factors with source-grounded probabilities | Informative prior effect |
| `PERMUTED_PRIOR` | Same probability multiset assigned to different factors | Factor-probability matching specificity |

All counted comparisons hold fixed the task, starting workspace, framework, model/backend, seed, budget, evaluator, editable surface, and evidence hash. `PERMUTED_PRIOR` is generated only when at least two factors and sufficient probability spread make the diagnostic identifiable.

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
  --prior-mode latent-scientific-prior
```

After independently freezing the reference cases and treatment-blind headroom audit, finalize the V13 predictive-prior experiment:

```bash
egab predictive-prior-v13 \
  --package path/to/evidence_package \
  --reference-cases path/to/reference_class_cases.json \
  --headroom-audit path/to/predictive_prior_headroom.json \
  --output path/to/finalized_task
```

The finalizer either records an explicit rejection or creates isolated experiment arms. Inspect the framework adapters and campaign runner with:

```bash
egab task-prior-mount-deepscientist --help
egab task-prior-mount-autoresearch --help
python scripts/run_fixed_prior_campaign.py --help
```

See the [quickstart](docs/quickstart.md) and [CLI reference](docs/cli-reference.md) for complete inputs and compatibility commands.

## Admission Boundary

EGAB abstains rather than manufacturing a prior when the source package cannot support one. A paper-facing treatment requires:

- at least one unresolved, decision-relevant task factor;
- independent explicit cases bound to retained evidence;
- a non-neutral posterior with source-level direction stability;
- distinguishable observations under both factor states;
- treatment-blind evidence that the factor can change a useful first decision;
- a clean leakage and artifact-isolation audit.

These gates test whether the prior could have conditional Bayes value. They do not guarantee an endpoint gain.

## Repository Guide

- [Collaborator handoff](docs/collaborator-handoff.md): operational setup, artifact flow, and claim boundaries.
- [Paper story lock](docs/paper-story-lock.md): research question, claims, and causal framing.
- [Prior curation design](docs/superpowers/specs/2026-07-27-egab-prior-curation.md): current agent-facing prior contract.
- [Venue-readiness roadmap](docs/venue-readiness-roadmap.md): required paper-level experiment matrix.
- [Repository map](docs/repository-map.md): implementation and artifact ownership.
- [Research-agent benchmark plan](docs/research-agent-benchmark-plan.md): benchmark selection and evaluation criteria.
- [`schemas/`](schemas): machine-checkable artifact contracts.
- [`scripts/`](scripts): acquisition, compilation, arm generation, execution, and analysis.
- [`tests/`](tests): offline regression and release-safety coverage.

Historical soft-prior, dynamic-belief, verified-policy, V9, V12, V14, and V15 commands remain available for exact reproduction and ablation. They are not interchangeable with current V13 confirmatory evidence.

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
