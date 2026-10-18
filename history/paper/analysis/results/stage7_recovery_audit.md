# Stage-7 recovery decomposition

Post-hoc audit of the same 64 frozen cells. No additional model calls or candidate execution. Original evaluator outcomes remain primary; normalized outcomes score the recorded candidates with XML wrappers removed and do not reconstruct a different feedback trajectory.

## Corrections to the initial analysis

Nonempty repetition excludes empty candidates and AST comparisons exclude empty modules. The initial error-persistence calculation compared the test-number prefix (usually `test 1`), rather than the actual error. It now compares the complete first error after removing that prefix. Round-1 error recurrence is distinct from adjacent error persistence. The frozen execution protocol remains unchanged; these are analysis corrections.

## Recovery among each arm's first-round failures

Conditional recovery uses the first-round failure count as denominator; unconditional recovery uses all observed tasks. These denominators depend on the treatment and cannot identify a causal recovery advantage. An original recovery whose first candidate already passes normalization must not be described as a newly solved task after feedback.

| Model | Arm | Scoring | First failures | Recovered | Conditional | Unconditional | Original recoveries already passing normalization at r1 |
|---|---|---|---:|---:|---:|---:|---:|
| deepseek | matched_defeasible | original | 4 | 1 | 0.250 | 0.125 | 0 |
| deepseek | matched_defeasible | normalized | 4 | 1 | 0.250 | 0.125 | NA |
| deepseek | matched_authoritative | original | 3 | 2 | 0.667 | 0.250 | 1 |
| deepseek | matched_authoritative | normalized | 2 | 1 | 0.500 | 0.125 | NA |
| deepseek | mismatched_defeasible | original | 4 | 2 | 0.500 | 0.250 | 0 |
| deepseek | mismatched_defeasible | normalized | 4 | 2 | 0.500 | 0.250 | NA |
| deepseek | mismatched_authoritative | original | 3 | 1 | 0.333 | 0.125 | 1 |
| deepseek | mismatched_authoritative | normalized | 2 | 0 | 0.000 | 0.000 | NA |
| glm-flash | matched_defeasible | original | 3 | 0 | 0.000 | 0.000 | 0 |
| glm-flash | matched_defeasible | normalized | 3 | 0 | 0.000 | 0.000 | NA |
| glm-flash | matched_authoritative | original | 2 | 0 | 0.000 | 0.000 | 0 |
| glm-flash | matched_authoritative | normalized | 2 | 0 | 0.000 | 0.000 | NA |
| glm-flash | mismatched_defeasible | original | 2 | 0 | 0.000 | 0.000 | 0 |
| glm-flash | mismatched_defeasible | normalized | 2 | 0 | 0.000 | 0.000 | NA |
| glm-flash | mismatched_authoritative | original | 3 | 1 | 0.333 | 0.125 | 0 |
| glm-flash | mismatched_authoritative | normalized | 3 | 1 | 0.333 | 0.125 | NA |

## Tasks failing at round 1 under both framings

The left arm is defeasible; the right is authoritative. Shared-failure subsets also depend on observed treatment outcomes and are descriptive sensitivity checks, not an independent cohort or a controlled causal estimate. No tests or pooled estimate are reported for these small subsets. Both original and normalized subsets use their corresponding scoring rule.

| Model | Material | Scoring | Task IDs | Pairs | Left / right recovered | Wins / losses / ties |
|---|---|---|---|---:|---:|---:|
| deepseek | matched_framing | original | 263;907 | 2 | 1 / 1 | 0 / 0 / 2 |
| deepseek | matched_framing | normalized | 263;907 | 2 | 1 / 1 | 0 / 0 / 2 |
| deepseek | mismatched_framing | original | 263;907 | 2 | 1 / 0 | 1 / 0 / 1 |
| deepseek | mismatched_framing | normalized | 263;907 | 2 | 1 / 0 | 1 / 0 / 1 |
| glm-flash | matched_framing | original | 263;825 | 2 | 0 / 0 | 0 / 0 / 2 |
| glm-flash | matched_framing | normalized | 263;825 | 2 | 0 / 0 | 0 / 0 / 2 |
| glm-flash | mismatched_framing | original | 263;825 | 2 | 0 / 0 | 0 / 0 / 2 |
| glm-flash | mismatched_framing | normalized | 263;825 | 2 | 0 / 0 | 0 / 0 / 2 |

## First-retry feedback identity

Every recorded feedback hash was checked against the frozen generator. Feedback text and the preceding candidate are compared separately for tasks failing under both framings at round 1. Temporary evaluator directories can differ even when the errors match; the final column removes only those directories. This normalization is an audit and was not supplied to the model.

| Model | Material | Task | Same candidate | Same feedback bytes | Same feedback after temp-path removal |
|---|---|---:|---:|---:|---:|
| deepseek | matched_framing | 263 | 0 | 1 | 1 |
| deepseek | matched_framing | 907 | 0 | 1 | 1 |
| deepseek | mismatched_framing | 263 | 0 | 0 | 0 |
| deepseek | mismatched_framing | 907 | 0 | 0 | 0 |
| glm-flash | matched_framing | 263 | 0 | 0 | 0 |
| glm-flash | matched_framing | 825 | 1 | 0 | 1 |
| glm-flash | mismatched_framing | 263 | 0 | 0 | 0 |
| glm-flash | mismatched_framing | 825 | 1 | 0 | 1 |

Round-to-round error strings, empty repeats, and recovery observations are retained in stage7_recovery_transitions.csv. Corrections and decomposition change how the traces can be interpreted; they do not establish prior adoption, anchoring, or route pivots.
