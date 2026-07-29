# EGAB Matbench Phonons Development Result

## Conclusion

The frozen anonymous Matbench Phonons experiment is a development negative. It
does not support advancing this task to DeepScientist or confirmatory use.

| Seed | Uniform final MAE | Literature final MAE | Winner |
|---:|---:|---:|---|
| 101 | 33.8085 | 33.2605 | Literature |
| 202 | 34.4038 | 35.6759 | Uniform |
| 303 | 33.0917 | 34.2359 | Uniform |

- Uniform mean MAE: `33.7680`.
- Literature mean MAE: `34.3908`.
- Literature minus Uniform: `+0.6227` MAE, so Literature was worse.
- Literature wins: `1/3`; the frozen gate required at least `2/3`.
- Initial valid candidates: `13/18`; final valid submissions: `18/18`.
- Metric-blind repairs: `5`; unresolved repairs: `2`.
- Model calls: `41`, versus the normal budget of `36`.

The complete machine-readable audit is in
`D:/My work/egab_runs/matbench_phonons_anonymous_prior_dev_20260729/DEVELOPMENT_ANALYSIS.json`.

## What Failed

The treatment changed agent behavior but did not improve performance.
Literature used the prior in `7/9` rounds and generated seven mass-sensitive
hypotheses; Uniform rejected the prior in `8/9` rounds and generated three.
Despite this separation, Literature promoted only three candidates, versus five
for Uniform. The prior repeatedly anchored Literature to mass-conditioned local
representations that were expensive or inaccurate.

Uniform still discovered and accepted mass features in all three first rounds.
Both arms saw identical factor wording and evidence excerpts, so the numeric
probability added little information after the correct scientific property had
already been made salient.

This benchmark also proved too slow for rapid multi-round iteration. Five
initial candidates timed out, mainly after agents proposed periodic local
environment features with expensive ensembles.

## System Mismatch Found

The paper design requires evidence and prior exposure only at task start. The
frozen runner instead re-presented the full prior and evidence in every
stateless round. That behavior was explicitly locked by a test and encouraged
repeated prior use after failed experiments.

The post-experiment runner now:

1. exposes EGAB evidence and probabilities only in round 1;
2. gives later rounds only the incumbent and `public_history`;
3. records later-round prior and retrieval availability as false while retaining
   source hashes for treatment lineage;
4. states the exact candidate evaluation timeout in the proposal prompt; and
5. keeps the hypothesis space open, with no candidate list, reranking, or
   online prior update.

The relevant regression suite passes: `118 passed`. The corrected runner is a
new system version and was not used to obtain the negative result above.

## Next Experiment

Do not rerun this owner-screened task as counted evidence. First run an
uncounted wiring smoke on a different, cheap task and verify that context is
present in round 1 and absent in rounds 2-3. Then freeze an untouched benchmark
with short CPU evaluations and compare Literature against Evidence Only and
Uniform. The primary claim should be startup efficiency, measured by endpoint
quality and best-so-far area over a three-round budget, not repeated prior
compliance.
