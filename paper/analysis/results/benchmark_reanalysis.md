# Existing-Result Reanalysis

This analysis reads the frozen aggregate `analysis.json`; it does not rerun
the Agent or alter any endpoint.

| contrast | pass@budget delta |
|---|---:|
| v1 content-bearing prose control vs base | +6 |
| v2 content-bearing prose control vs base | +8 |
| v1 structured EGAB vs matched prose | +0 |
| v2 structured EGAB-2 vs matched prose | -1 |

## Boundary observations

- DS-1000 base solves 60/68 problems at budget; the remaining headroom is 8 problems.
- BixBench native, prose, and EGAB each solve 1/8 questions at the incumbent endpoint.
- SciBench is screened separately in the repository and is not included in the aggregate endpoint table because its full run was not executed.

## Interpretation

The reanalysis supports a content-versus-structure reading of the local
results: evidence-bearing prose improves over base in DS-1000, while the
matched structured controls do not show an additional budget advantage.
The BixBench result is consistent with a capability-floor boundary. These
are development observations, not pooled causal estimates across tasks.

Wilson intervals and paired exact sign-test values are provided in
`benchmark_statistics.csv`; the intervals are descriptive and the paired
tests inherit the small task counts and frozen exclusions of the source.
