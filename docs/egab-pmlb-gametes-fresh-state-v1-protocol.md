# PMLB GAMETES Fresh Sampled-State Protocol

## Question

Does a resource-derived Bayesian task-start state improve DeepScientist's first
open classifier on a fresh anonymous discrete task, relative to the same factor
semantics under a uniform state distribution?

This is a prospective public replication of the delivery mechanism proposed
after the V13 PMLB GAMETES failure. It is development evidence, not a hidden
confirmatory result. No V13 agent output is reused.

## Frozen Design

- Target: one anonymous 1,600-row, 20-feature PMLB task. Its source identity is
  controller-only and excluded from the reference cases.
- Prior: nine independent downloaded PMLB reference cases, labeled by a fixed
  five-fold additive-versus-joint diagnostic at a `0.02` ROC-AUC threshold.
- Reference result: 7 true, 2 false, Beta posterior mean `8/11 = 0.7273`.
- Arms: `UNIFORM_PRIOR` (`q=0.5`) and `LITERATURE_PRIOR` (`q=8/11`).
- Delivery: one common-random-number state draw before open hypothesis
  generation. Probabilities remain controller-private.
- Proposal space: unrestricted `method.py`; no candidate set, route menu,
  controller reranking, or online prior update.
- Framework/model: local DeepScientist calling local Codex with
  `gpt-5.6-terra`, medium reasoning.
- Evaluation: local owner-only public controller; hidden metrics are forbidden.

## Cells And Estimator

The experiment contains six paired CRN replicates and 12 one-round cells:

- 3 shared-true pairs
- 2 Literature-only-true pairs
- 1 shared-false pair

The primary endpoint is the natural-stratum weighted paired difference in
selected public ROC-AUC system utility:

`sum_h p(h) mean_pair(Literature - Uniform | h)`.

## Public Gate

All conditions must pass:

1. Weighted Literature-minus-Uniform utility is strictly positive.
2. Discordant-stratum utility is strictly positive.
3. Literature has no more invalid or failed cells than Uniform.
4. Every startup-state, open-proposal, trace, and public-evaluator audit passes.

Pass: freeze an AutoResearch replication and a new hidden case block. Fail:
stop this route and report the negative prospective replication without a
selective rerun.
