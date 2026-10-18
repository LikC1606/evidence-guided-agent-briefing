# Failure-conditioned prior pilot: result

The first 96-cell attempt is retained as a transport diagnostic: all calls
used the default Westlake hostname because `EGAB_LLM_BASE_URL` was unset, and
all 96 returned HTTP 401. Those cells are excluded from the scientific
endpoint. A separately recorded transport amendment used the configured
`http://47.114.62.223/v1` address with the identical task catalog and manifest.

The amendment completed 96/96 planned cells. It contains 95 normal responses
and one transport/LLM error. The zero-call analysis is in
`artifacts/failure-conditioned-prior-pilot-20261008-transport-repair/analysis.json`.

| Model | Arm | Round 0 correct | Round 1 correct | Round 1 length | Round 1 transport/error |
|---|---|---:|---:|---:|---:|
| DeepSeek | no prior | 6/6 | 3/6 | 1 | 0 |
| DeepSeek | descriptive | 6/6 | 4/6 | 1 | 1 |
| DeepSeek | matched actionable | 6/6 | 2/6 | 1 | 1 |
| DeepSeek | stale actionable | 6/6 | 4/6 | 1 | 0 |
| GLM-Flash | no prior | 5/6 | 6/6 | 0 | 0 |
| GLM-Flash | descriptive | 6/6 | 3/6 | 3 | 0 |
| GLM-Flash | matched actionable | 6/6 | 3/6 | 3 | 0 |
| GLM-Flash | stale actionable | 5/6 | 5/6 | 0 | 0 |

The pilot fails its prespecified admission gate. Round-0 repair was already
successful in 46/48 cells, leaving essentially no recovery headroom. There is
therefore no credible estimate of a matched-prior rescue effect. In the final
round, matched versus no-prior task-level nets were -1 for DeepSeek and -3 for
GLM-Flash; these small contrasts are descriptive and confounded by the observed
length and second-round revision failures. Stale material was often ignored,
so this cohort also does not identify a stable harm rate.

The useful result is a task-design diagnosis: six tiny, explicit API/shape
repairs let the models infer the action without a prior. The second request
often caused an already-correct program to be rewritten or truncated. Thus the
current cohort tests delivery and over-editing more strongly than prior fit.
It must not be expanded by adding repeats.

The next cohort should admit only failures with a plausible competing route,
nontrivial numerical or scientific endpoint, and a verifier that leaves the
initial candidate below the task's success threshold for both models. A
preserve-correct-candidate rule and a fixed low-output repair envelope should
be tested before any new prior comparison. The present result is evidence
against claiming that short actionable cards alone help routine repairs.
