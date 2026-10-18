# Task-Level DS-1000 Decomposition

This analysis reads the frozen per-problem JSONL files after the same four
symmetric exclusions used by the aggregate report. It separates first-shot
success from later recovery within the fixed three-round budget.

## Aggregate process decomposition

| arm | pass@1 | pass@budget | retry recoveries | mean rounds |
|---|---:|---:|---:|---:|
| base | 58/68 | 60/68 | 2 | 1.26 |
| free_text | 58/68 | 64/68 | 6 | 1.21 |
| free_text_feedback | 60/68 | 66/68 | 6 | 1.15 |
| prior | 59/68 | 65/68 | 6 | 1.22 |
| feedback | 57/68 | 65/68 | 8 | 1.21 |
| egab | 61/68 | 66/68 | 5 | 1.13 |
| egab_v2 | 61/68 | 67/68 | 6 | 1.15 |
| free_text_v2 | 58/68 | 68/68 | 10 | 1.18 |

The base arm gains 2 tasks through later independent samples. The feedback-only arm has a lower first-shot count than base but more later successes. Base and feedback receive identical first-round inputs, so that first-shot difference reflects stochastic generation. Later successes in feedback arms can involve correction; later successes in no-feedback arms are resampling. Similar endpoints cannot identify rendering or route-selection mechanisms by themselves.

## Library stratification

| library | n | base | free_text_feedback | feedback | egab | egab_v2 | free_text_v2 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Matplotlib | 11 | 11/11 | 11/11 | 11/11 | 11/11 | 11/11 | 11/11 |
| Numpy | 12 | 9/12 | 12/12 | 12/12 | 12/12 | 11/12 | 12/12 |
| Pandas | 11 | 11/11 | 11/11 | 11/11 | 11/11 | 11/11 | 11/11 |
| Pytorch | 12 | 8/12 | 10/12 | 10/12 | 10/12 | 12/12 | 12/12 |
| Scipy | 11 | 10/11 | 11/11 | 10/11 | 11/11 | 11/11 | 11/11 |
| Sklearn | 11 | 11/11 | 11/11 | 11/11 | 11/11 | 11/11 | 11/11 |

Base failures at budget are concentrated in Numpy 3, Pytorch 4, Scipy 1; seven of the eight failures are in Numpy or Pytorch. The pooled treatment movement is therefore a headroom-weighted result rather than a uniform library effect.

## Base-failure repairs

The base arm fails on 8 retained tasks: 328 (Numpy), 404 (Numpy), 421 (Numpy), 772 (Scipy), 944 (Pytorch), 950 (Pytorch), 977 (Pytorch), 993 (Pytorch).

| arm | repaired base failures | regressions among base successes |
|---|---:|---:|
| free_text | 4 | 0 |
| free_text_feedback | 6 | 0 |
| prior | 5 | 0 |
| feedback | 6 | 1 |
| egab | 6 | 0 |
| egab_v2 | 7 | 0 |
| free_text_v2 | 8 | 0 |

These counts identify where the aggregate headroom is located; they do not establish that a particular library caused the treatment difference. The library cells contain only 11 or 12 tasks each.

## Factorial contrasts

The following paired contrasts isolate content and feedback while holding the other channel fixed. Values are wins/losses/ties for arm A against arm B, followed by the aggregate success-count delta.

| contrast | pass@1 W/L/T | pass@budget W/L/T | budget delta |
|---|---:|---:|---:|
| prose_content_vs_base | 3/3/62 | 4/0/64 | +4 |
| structured_content_vs_base | 5/4/59 | 5/0/63 | +5 |
| prose_content_vs_feedback | 6/3/59 | 1/0/67 | +1 |
| structured_content_vs_feedback | 5/1/62 | 1/0/67 | +1 |
| feedback_no_content | 3/4/61 | 6/1/61 | +5 |
| feedback_with_prose | 5/3/60 | 2/0/66 | +2 |
| feedback_with_structure | 5/3/60 | 2/1/65 | +1 |

At budget, adding content without feedback gives +4 (prose) or +5 (structured) successes over base, while adding the same content on top of feedback gives only +1. This is compatible with feedback substituting for part of the observed content contrast. The no-feedback first-shot deltas are 0 and +1, respectively, so their larger budget movements include independent resampling. First-shot correctness and later success are distinct endpoints; neither directly measures route selection.
