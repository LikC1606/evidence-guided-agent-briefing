# EGAB V12 SATLIB AutoResearch Mechanism Pilot

## Question

Does the frozen source-grounded task-start probability prior improve three-round
AutoResearch search over Native, evidence-only, uniform-probability, and
permuted-probability controls on the admitted SATLIB branching task?

## Clean protocol

- Task: `mlgym-satlib-random3sat-v12-v0`
- Framework: AutoResearch through local Codex
- Model: `gpt-5.6-terra`, medium reasoning
- Arms: Native, Evidence-only, Uniform-prior, Literature-prior, Permuted-prior
- Replicates: matched seeds 2, 3, and 4
- Rounds: two public development rounds and one hidden confirmatory round
- Evaluator: frozen hash `9eeb4a045a883e53f0525da54085b35906655c24e6c9c3c2ca99cc2c64de07a3`
- Scheduling: model calls may overlap, but every remote timing evaluation is serialized
- Correctness: all 45 round evaluations had correctness rate 1.0

The earlier `autoresearch_v1b_campaigns` run is diagnostic only. Its first
non-Native evaluations overlapped on the same remote CPU, and a mutable Codex
project-trust table changed the raw environment hash before round 2. Those rows
are not included below. The environment contract now ignores only the
runtime-managed `projects` table while continuing to lock all stable Codex
settings.

## Hidden result

| Arm | Seed 2 | Seed 3 | Seed 4 | Mean | Median |
|---|---:|---:|---:|---:|---:|
| Native | 1.2554 | 1.0038 | 1.1966 | 1.1519 | 1.1966 |
| Evidence-only | 0.9924 | 1.2401 | 1.1872 | 1.1399 | 1.1872 |
| Uniform-prior | 0.9976 | 1.0238 | 1.1832 | 1.0682 | 1.0238 |
| Literature-prior | 1.0115 | 0.9997 | 1.0194 | 1.0102 | 1.0115 |
| Permuted-prior | 1.1894 | 1.1883 | 1.2076 | 1.1951 | 1.1894 |

Higher is better. With only three replicates, these are mechanism-pilot effect
estimates rather than significance claims.

## Paired contrasts

| Contrast | Hidden mean difference | Literature wins | Best-so-far AUC mean difference |
|---|---:|---:|---:|
| Literature - Native | -0.1417 | 0/3 | -0.1458 |
| Literature - Uniform | -0.0579 | 1/3 | -0.0890 |
| Literature - Permuted | -0.1849 | 0/3 | -0.0926 |
| Evidence-only - Native | -0.0120 | 1/3 | -0.0455 |

## Mechanism finding

The literature prior was used correctly in all first rounds, but it repeatedly
favored low-risk mechanisms:

- seed 2: polarity-balanced Jeroslow-Wang product;
- seed 3: polarity-balance bonus, rejected by the public gate;
- seed 4: allocation reduction preserving the incumbent branch decision.

These routes were safe and low variance, but they missed the higher-upside
shortest-active-clause mechanism found by Native in seed 2 and Uniform-prior in
seed 4. Evidence-only also found a strong route later in seed 3. The current
literature prior therefore narrowed search rather than improving it.

The implementation-level cause is that factor probabilities describe task-state
plausibility, but the prompt let the agent treat higher probability as higher
mechanism value. In this task, the relatively likely SAT/UNSAT asymmetry factor
encouraged conservative bidirectional or polarity-balanced rules, while the
lower-probability propagation factor had much larger practical upside.

## Claim update

This pilot does not support a positive EGAB claim on SATLIB. It supports a
failure-boundary claim: a source-grounded but weakly action-separating prior can
reduce route variance while suppressing high-upside open-space exploration.

## Next route

1. Keep factor probabilities as Bayesian state beliefs, but explicitly separate
   them from action value in the downstream decision instruction.
2. Use a factor only when its true/false states change the expected-utility
   ordering of legal mechanisms; otherwise allow an explicit abstention.
3. Preserve support for the strongest task-native open-space mechanism without
   exposing or reranking a controller-generated candidate set.
4. Treat any SATLIB rerun after this diagnosis as development evidence only.
   Confirmatory evidence must come from a fresh task or a prospectively frozen
   benchmark block.

## Prompt-fix development slice

A non-counted seed-5 development slice tested the revised utility and abstention
instruction on Native, Uniform-prior, and Literature-prior for one round. The
metrics were 1.0058, 0.9993, and 1.0199 respectively. Literature-prior remained
on the same two-sided polarity-balanced Jeroslow-Wang family seen before the
fix. The prompt change prevented no protocol failure and produced a small gain,
but it did not broaden the mechanism route.

The next route is therefore not more SATLIB prompt tuning. The compiler and
admission layer must test whether a factor changes the ordering of concrete
legal mechanism families under the declared edit surface. SATLIB remains a
negative boundary task; a positive confirmatory claim requires a fresh task
with stronger action-separating prior information.

The admission auditor now applies that stricter definition prospectively:
`separating` requires at least two materially different legal mechanism
families and an explained true/false expected-utility ordering change. Generic
robustness, completion-mode asymmetry, or an unobservable task label no longer
counts as action separation by itself.

A treatment-blind development re-audit using `gpt-5.6-sol`, xhigh reasoning,
and only the original frozen inputs rejected SATLIB with
`eligible_factor_ids=[]`. P002 changed from `separating` to `same_action`
because the agent cannot observe SAT versus UNSAT class and both states still
favor a broadly effective correctness-preserving branching rule. This audit is
stored under `admission_action_separation_dev_v3` and matches the empirical
failure boundary without reading treatment outcomes.
