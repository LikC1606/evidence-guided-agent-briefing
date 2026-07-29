# EGAB V14 Robustness Audit

This audit recomputes the four frozen public-only blocks. Metrics are never pooled across domains.
The bootstrap intervals are descriptive, not population-level confidence intervals.

| Domain | Framework | Endpoint | Weighted | Median | W/T/L | Discordant W/T/L | Largest-hit-zeroed | Bootstrap 95% |
|---|---|---|---:|---:|---:|---:|---:|---:|
| Hill-Valley classification | AutoResearch | candidate | +0.130063 | +0.119041 | 6/1/5 | 4/0/0 | +0.066875 | [+0.059290, +0.198657] |
| Hill-Valley classification | AutoResearch | final | +0.055895 | +0.000000 | 5/3/4 | 3/1/0 | +0.032192 | [+0.001764, +0.098327] |
| Hill-Valley classification | DeepScientist | candidate | +0.087293 | +0.005498 | 7/1/4 | 4/0/0 | +0.048255 | [+0.044967, +0.120960] |
| Hill-Valley classification | DeepScientist | final | +0.044223 | +0.000559 | 6/2/4 | 4/0/0 | +0.013077 | [+0.000281, +0.076321] |
| DREAM4 network inference | AutoResearch | candidate | +0.084271 | +0.002576 | 9/2/1 | 4/0/0 | +0.063157 | [+0.083419, +0.085118] |
| DREAM4 network inference | AutoResearch | final | +0.036623 | +0.001352 | 8/3/1 | 4/0/0 | +0.025694 | [+0.035765, +0.037467] |
| DREAM4 network inference | DeepScientist | candidate | +0.068269 | +0.000000 | 5/2/5 | 4/0/0 | +0.045761 | [+0.051568, +0.085086] |
| DREAM4 network inference | DeepScientist | final | +0.029142 | +0.000000 | 4/4/4 | 4/0/0 | +0.018347 | [+0.020033, +0.038337] |

## Interpretation Boundary

- The weighted mean is the preregistered task-by-stratum estimand; the raw median and win count answer different robustness questions.
- Discordant strata contain only four pairs per block. Same-state pairs are implementation/placebo checks, not additional draws of the prior mechanism.
- Task-only estimates expose dependence on either benchmark variant. With only two variants per domain, leave-one-task analysis is sensitivity analysis rather than generalization evidence.
- Singleton task-stratum cells are fixed in the bootstrap, so its interval is optimistic and must remain descriptive.
- Hidden endpoint validation is still required before any endpoint-generalization claim.
