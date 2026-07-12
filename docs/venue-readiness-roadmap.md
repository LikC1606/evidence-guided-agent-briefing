# Venue-Readiness Roadmap

## Core Positioning

EGAB is a pre-execution Bayesian-prior layer for autonomous research agents. It fixes the downstream agent and studies whether source-grounded prior mass improves finite-budget search. It is not a retrieval benchmark, prompt optimizer, online Bayesian optimizer, or replacement AI scientist.

The paper mainline is:

```text
source reliability -> evidence-weighted route scores -> frozen generalized Bayesian prior
-> downstream route adoption -> finite-budget early-search effect
```

## Contributions

1. A controlled first-task prior interface that separates pre-run knowledge from online agent adaptation.
2. A reliability-weighted Gibbs prior with explicit shrinkage under sparse, uncertain, or conflicting evidence.
3. Artifact-isolated evidence-only, uniform-prior, informative-prior, and permuted-prior controls.
4. A theory-to-system test linking frozen prior alignment to predicted and observed early-search lift.

The `lambda=1`, `T=1`, `n0=2`, and `alpha_max=0.8` defaults are frozen engineering choices. They require ablation and must not be presented as universally optimal constants.

## Main Experiment

| Arm | Role |
|---|---|
| `NO_PRIOR` | cold-start reference |
| `EVIDENCE_ONLY` | controls for downloaded information |
| `UNIFORM_PRIOR` | controls for the same route menu and artifact format |
| `EGAB_PRIOR` | tests task-matched reliability-weighted prior mass |
| `PERMUTED_PRIOR` | diagnostic-only control that breaks route matching |

The confirmatory contrasts are `EGAB_PRIOR - EVIDENCE_ONLY` and `EGAB_PRIOR - UNIFORM_PRIOR`. `EGAB_PRIOR - PERMUTED_PRIOR` is diagnostic and does not enter primary block completeness or primary multiple-testing correction.

All comparisons match task, framework, model/backend, seed, budget, evaluator, editable surface, starting state, and frozen evidence hash. Automatic retries, online EGAB updates, hidden repair, and treatment-driven task selection are forbidden.

## Theory Measurements

After prior and bundle hashes are frozen, isolated route probes run every route with equal positive budgets and preregistered seeds. Probe failures receive zero clipped normalized utility and are not retried. Probe outputs cannot enter prior construction or downstream context.

For prior `q`, uniform distribution `u`, and route outcome vector `r`, report:

```text
alignment = sum_z (q_z - u_z) * r_z
```

Report alignment, predicted early-AUC lift, observed paired `EGAB_PRIOR - UNIFORM_PRIOR` lift, sign concordance, and exploratory cross-task rank correlation. Missing probes make this mechanism diagnostic unavailable but do not invalidate endpoint ITT.

## Evidence Threshold

Before a venue-facing claim, require:

- three preregistered tasks and both DeepScientist and AutoResearch;
- at least 34 complete confirmatory task-framework-seed blocks, preferably 36;
- matched budgets and hashes with no post-hoc recompilation;
- benchmark-native endpoints plus normalized early best-so-far AUC;
- treatment-read traces reported as mechanism limitations, never endpoint exclusion criteria;
- sensitivity analysis for shrinkage strength and route-probe assumptions.

## Reviewer Risks

| Concern | Required response |
|---|---|
| More information explains the gain | `EVIDENCE_ONLY` uses the identical evidence snapshot |
| Route descriptions explain the gain | `UNIFORM_PRIOR` uses the identical route menu |
| Any probability vector helps | `PERMUTED_PRIOR` preserves the probability multiset |
| The Bayesian story is metaphorical | connect `q`, route-probe `r`, alignment, predicted lift, and observed lift |
| EGAB secretly controls search | show advisory prompts, zero retries, no online update, and allowed deviation |
| Results are cherry-picked | preregister tasks, hashes, seeds, budgets, exclusions, and analysis before launch |

## Go / No-Go

Proceed to full paper drafting when both primary contrasts are estimable on the target block count, the informative prior is non-negative on aggregate early AUC, and theory diagnostics show interpretable alignment-effect correspondence. Mixed task effects are acceptable when preregistered heterogeneity explains them.

Downgrade or stop the main claim when the informative prior underperforms uniform across tasks, route adoption is absent, probe alignment is systematically unrelated to observed lift, or integrity controls fail. Historical `SOFT_PRIOR` and verified-policy results remain labeled compatibility evidence only.
