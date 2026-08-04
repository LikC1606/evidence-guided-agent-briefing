# Why MULTIV1 Underperformed the Uniform Control

This is a post-run diagnosis of the exploratory Matbench Phonons ablation. It
does not modify the frozen results or authorize a confirmatory claim.

## Quantitative pattern

The best MULTIV1 result occurred in round 2 for every seed:

| Seed | Best MULTIV1 route | Best MAE | Round-3 balanced MAE | Degradation |
| ---: | --- | ---: | ---: | ---: |
| 101 | `multiv1_geometry` | 43.3867 | 51.5413 | +8.1545 |
| 202 | `multiv1_geometry` | 43.6786 | 51.9671 | +8.2885 |
| 303 | `multiv1_geometry` | 43.8075 | 49.9308 | +6.1233 |

The uniform control obtained its best result in round 1 for every seed. Its
mean final best-so-far MAE was 41.4581, versus 43.6243 for MULTIV1.

## Primary causes

1. **Belief probabilities were operationalized as model weights.** MULTIV1
   candidates describe latent scientific states, but the executor mapped them
   to mass, geometry, and coupling feature models and averaged predictions.
   This is not the intended EGAB semantics.
2. **The strong geometry candidate was diluted.** Geometry alone was the best
   MULTIV1 route in every seed. The round-3 balanced ensemble mixed it with
   weaker mass and coupling predictions and consistently degraded MAE.
3. **No incumbent protection was applied to the method.** Analysis retained
   best-so-far scores, but the executable method advanced to a worse final
   route. A failed refinement should have remained negative evidence while the
   round-2 method stayed active.
4. **Candidates were scientifically distinct but weakly decision-separating.**
   Effective mass, force constants, and geometry-composition coupling are
   nested explanations in this task. The frozen startup card did not state a
   unique diagnostic or rejection condition for each candidate.
5. **Route order favored the uniform control.** Uniform received a strong
   geometry route in round 1, while MULTIV1 first received an equal ensemble.
   The arm therefore changed both the prior and the controller schedule.
6. **The executor was not a matched native agent controller.** Routes were
   hard-coded by arm after the DeepScientist MCP runner failed. The result
   measures those fixed controller policies together with startup context and
   cannot isolate the causal value of the multi-prior skill.

The identical round-3 `NO_PRIOR` and `EVIDENCE_ONLY` scores provide an
additional warning: both arms converged to the same hard-coded coupling method,
so the executor could erase rather than measure context effects.

## Conclusion

The current result does not show that calibrated multiple priors are inherently
worse than a uniform prior. It shows that probability-weighted implementation
ensembling, weak candidate separation, arm-specific route schedules, and lack
of incumbent protection can make MULTIV1 worse. The next experiment must use
the matched controller and candidate-use protocol in `PROTOCOL_V2.md`.
