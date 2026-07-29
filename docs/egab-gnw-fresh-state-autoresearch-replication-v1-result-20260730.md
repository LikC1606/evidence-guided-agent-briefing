# Fresh GNW AutoResearch Replication V1 Result

## Decision

The independently frozen public replication gate **passed**. The result is
eligible for a separately frozen hidden-evaluation protocol; hidden evaluation
has not been run.

## Result

| Replicate | Stratum | Uniform utility | Literature utility | L-U |
|---:|---|---:|---:|---:|
| 1 | shared true | 0.164215 | 0.163224 | -0.000991 |
| 2 | shared true | 0.165039 | 0.164215 | -0.000824 |
| 3 | shared true | 0.163224 | 0.165146 | +0.001921 |
| 4 | Literature-only true | 0.122804 | 0.162507 | +0.039703 |
| 6 | Literature-only true | 0.122804 | 0.163224 | +0.040420 |
| 24 | shared false | 0.122804 | 0.122804 | 0.000000 |

- Natural-stratum weighted utility delta: `+0.0169667855` AUPRC.
- Natural-stratum weighted utility: Uniform `0.1434817379`, Literature
  `0.1604485235` (`+11.83%` relative).
- Literature-only-true mean delta: `+0.0400613111`.
- Shared-true mean delta: `+0.0000355386`.
- Shared-false delta: `0`.
- Complete and valid candidates: `12/12`.
- Valid evidence-use traces: `12/12`.
- Invalid or failed cells: Uniform `0`, Literature `0`.

All four frozen gate checks passed: the weighted and discordant effects were
strictly positive, Literature did not increase invalid or failed cells, and all
startup-state, trace, and public-execution audits passed. All six cells in each
arm used the sampled factor.

## Cross-Framework Check

The earlier DeepScientist development block measured `+0.0166670827` weighted
AUPRC and `+0.0373780049` in the discordant stratum. AutoResearch measured
`+0.0169667855` and `+0.0400613111`, respectively. The close magnitudes and the
near-zero shared-state controls support the intended mechanism: utility changes
when the literature probability changes the sampled startup state, not merely
when the arm label or factor text changes.

This is still one task with six pairs and no formal significance claim. It
supports cross-framework reproducibility of the mechanism, not universal EGAB
efficacy.

## Infrastructure Abort

The first execution root was not used as endpoint evidence. It completed nine
cells, then lost network reachability during order 10 evaluation. Orders 11 and
12 could not verify even the starter. The failures were `SSH session not active`
followed by Windows socket error `10051`; the frozen analyzer correctly refused
to compute an endpoint with missing utilities.

No failed cell was selectively retried. After three successful TCP probes, the
entire unchanged 12-cell block was repeated in a fresh root with the same code
hashes, CRNs, arm order, evaluator, endpoint, and gate. The aborted root and all
its logs remain preserved.

## Reproducibility

- Frozen code commit: `b444319b3646ecffa7b76403b2f5b29a841d11ff`.
- Runner SHA-256:
  `2db1245df8ea1561d86bc8285979b600d825691a92bd087b13781fcc1b9a372c`.
- Analyzer SHA-256:
  `8d52c0317fc025c22386d26b025649d302558cc950b9e9d1e0c46f556c2e61ef`.
- Complete root:
  `D:\My work\egab_runs\gnw_fresh_state_autoresearch_replication_v1_repeat1_20260729`.
- Infrastructure-aborted root:
  `D:\My work\egab_runs\gnw_fresh_state_autoresearch_replication_v1_20260729`.
- Frozen analysis artifacts:
  `AUTORESEARCH_STATE_V2_REPLICATION_ANALYSIS.json` and
  `AUTORESEARCH_STATE_V2_REPLICATION_ANALYSIS.md`.
