# Venue-Readiness Roadmap

## Core Positioning

EGAB is a pre-execution Bayesian task-state prior for autonomous research agents. It fixes the downstream agent and studies whether conditionally novel, decision-separating source knowledge improves finite-budget search after processing cost. It is not a retrieval benchmark, prompt optimizer, route menu, online Bayesian optimizer, or replacement AI scientist.

The paper mainline is:

```text
source reliability -> latent task-state probabilities -> frozen state-utility bridge
-> open-space hypothesis generation -> finite-budget early-search effect minus context cost
```

## Contributions

1. A controlled first-task prior interface that separates pre-run knowledge from online agent adaptation.
2. Reliability-weighted factor probabilities plus algorithm-agnostic true/false utility consequences.
3. A treatment-blind conditional-novelty and decision-separation admission audit.
4. Artifact-isolated controls and a theory-to-system test of conditional Bayes value net of context cost.

The `lambda=1`, `T=1`, `n0=2`, and `alpha_max=0.8` defaults are frozen engineering choices. They require ablation and must not be presented as universally optimal constants.

## Main Experiment

| Arm | Role |
|---|---|
| `NATIVE` | cold-start reference |
| `EVIDENCE_ONLY` | controls for downloaded information |
| `UNIFORM_PRIOR` | controls for the same factor semantics with neutral probabilities |
| `LITERATURE_PRIOR` | tests task-matched source-grounded factor probabilities |
| `PERMUTED_PRIOR` | diagnostic control that breaks factor-probability matching |

The primary contrasts are `LITERATURE_PRIOR - NATIVE` and `LITERATURE_PRIOR - UNIFORM_PRIOR`. Evidence, factorization, and assignment contrasts remain required mechanism estimates.

All comparisons match task, framework, model/backend, seed, budget, evaluator, editable surface, starting state, and frozen evidence hash. Automatic retries, online EGAB updates, hidden repair, and treatment-driven task selection are forbidden.

## Theory Measurements

Report factor belief shift, whether the evidence changes the best generated mechanism, gross conditional Bayes action value, startup bytes, input tokens, wall time, and observed net early-AUC lift. A nonzero belief shift with an unchanged action is a predicted zero-value case, not support for the prior.

## Evidence Threshold

Before a venue-facing claim, require:

- three preregistered admitted tasks and both DeepScientist and AutoResearch;
- at least six seeds per task-framework and complete three-round five-arm blocks;
- matched budgets and hashes with no post-hoc recompilation;
- benchmark-native endpoints plus normalized early best-so-far AUC;
- treatment-read traces reported as mechanism limitations, never endpoint exclusion criteria;
- sensitivity analysis for shrinkage strength and admission-threshold assumptions.

## Reviewer Risks

| Concern | Required response |
|---|---|
| More information explains the gain | `EVIDENCE_ONLY` uses the identical evidence snapshot |
| Factor descriptions explain the gain | `UNIFORM_PRIOR` uses identical factor semantics |
| Any probability vector helps | `PERMUTED_PRIOR` preserves the probability multiset |
| The Bayesian story is metaphorical | connect belief shift, action change, conditional Bayes value, context cost, and observed lift |
| EGAB secretly controls search | show advisory prompts, zero retries, no online update, and allowed deviation |
| Results are cherry-picked | preregister tasks, hashes, seeds, budgets, exclusions, and analysis before launch |

## Go / No-Go

Proceed to full paper drafting when all complete blocks support Literature over Native and Uniform on aggregate early AUC, conditional-novelty strata explain heterogeneity, and net gains remain after measured context cost.

Downgrade or stop the main claim when Literature underperforms Uniform across admitted tasks, generated mechanisms do not differ from Native, conditional Bayes diagnostics do not track lift, or integrity controls fail. Historical V10/V11, `SOFT_PRIOR`, and verified-policy results remain compatibility or negative evidence only.
