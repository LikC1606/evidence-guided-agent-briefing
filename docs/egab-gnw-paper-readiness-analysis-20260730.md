# Fresh GNW Paper-Readiness Analysis

Decision: **the bounded GNW mechanism claim is ready; the general EGAB claim is not yet ready**.

## Public-To-Hidden Retention

| Framework | Public effect | Hidden effect | Retention | Hidden discordant effect |
|---|---:|---:|---:|---:|
| DeepScientist | `+0.016667` | `+0.015810` | `94.9%` | `+0.036237` |
| AutoResearch | `+0.016967` | `+0.015816` | `93.2%` | `+0.037194` |

## Robustness And Mechanism

| Framework | Leave-one-case range | Leave-one-pair range | Discordant contribution |
|---|---:|---:|---:|
| DeepScientist | `[+0.011162, +0.022174]` | `[+0.015181, +0.016439]` | `97.0%` |
| AutoResearch | `[+0.011447, +0.021491]` | `[+0.015634, +0.016083]` | `99.5%` |

Every leave-one-hidden-case effect and every estimable leave-one-public-pair
effect remains positive. The shared-false stratum has one pair per framework,
so omitting that pair would make the frozen estimator undefined rather than
produce a valid sensitivity estimate.

The effect is overwhelmingly carried by the pre-registered stratum where the
Literature and Uniform priors sample different startup states. All `6/6`
discordant method-case contrasts are positive in each framework; shared-state
effects remain near zero.

## Dependence Audit

- The `24` planned method rows contain `17` exact method hashes.
- The `72` method-case records therefore contain at most `51` exact
  method-case combinations.
- One correlation baseline is reused by eight rows across frameworks, arms,
  and pairs.
- Both frameworks use the same three hidden cases.

The method-case and pooled sign tests must remain supplementary and
descriptive. Exact code reuse, shared comparators, and shared hidden cases do
not permit interpreting all method-case rows or both frameworks as independent
population replicates. The cleanest independent observable is the three-case
pattern: all three hidden network effects are positive in both frameworks, but
`n=3` is too small for a broad population claim.

## Paper Route

GNW is now suitable as the mechanism experiment. It supports the bounded claim
that a literature-derived Bayesian startup state can change the method produced
by an open scientific agent and improve held-out AUPRC when that startup state
captures the relevant latent mechanism.

It does not establish general EGAB effectiveness. All confirmatory cases belong
to the GNW network-generation family, and hidden evaluation tests the held-out
generalization of public-selected methods. One second benchmark family is
therefore essential before making a cross-task system claim. That experiment
should retain the current sampled-state interface and open proposal space, but
use a different evidence-to-latent-mechanism mapping and a fully frozen hidden
block. A broad benchmark sweep is not needed yet.

## Reproducibility

- Analysis class: deterministic offline analysis, zero model calls and zero
  new benchmark runs.
- Canonical analysis root:
  `D:/My work/egab_runs/gnw_fresh_state_paper_readiness_analysis_20260730`.
- Machine-readable result: `PAPER_READINESS_ANALYSIS.json`.
- Parent hidden result:
  `D:/My work/egab_runs/gnw_fresh_state_hidden_confirmatory_v2_20260730/execution/HIDDEN_ANALYSIS.json`.
