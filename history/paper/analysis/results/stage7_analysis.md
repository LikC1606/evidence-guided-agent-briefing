# Stage-7 feedback-compatible framing diagnostic

Execution records: 64/64; observed cells: 64; transport unknown: 0; 8 reused tasks. Four framing arms, two models, at most three generations and two feedback-exposed retries, fixed 4096-token ceiling. This is an endpoint and recovery diagnostic, not a direct test of route choice or anchoring.

Within each matched/mismatched pair, only the normative status paragraph changes. After failure, the same feedback generator supplies candidate-dependent failure details and a traceback alongside the previous candidate. This does not hold feedback text or candidate context identical across arms. Repetition and error persistence are response-pattern proxies; they do not identify a prior-backed route or a causal pivot.

| Model | Arm | Tasks | Observed | Unknown | Success r1/r2/r3 | Normalized r1/r2/r3 | Rounds | Length / empty | Nonempty exact / AST repetitions | Empty repeats | Adjacent / initial error persistence | Known prompt / completion tokens |
|---|---|---:|---:|---:|---|---|---:|---:|---:|---:|---:|---:|
| deepseek | matched_defeasible | 8 | 8 | 0 | 4/5/5 | 4/5/5 | 15 | 0 / 0 | 2 / 2 | 0 | 3 / 3 | 12424/1157 |
| deepseek | matched_authoritative | 8 | 8 | 0 | 5/7/7 | 6/7/7 | 12 | 0 / 0 | 0 / 0 | 0 | 2 / 2 | 8958/898 |
| deepseek | mismatched_defeasible | 8 | 8 | 0 | 4/5/6 | 4/5/6 | 15 | 0 / 0 | 2 / 2 | 0 | 4 / 4 | 11842/1211 |
| deepseek | mismatched_authoritative | 8 | 8 | 0 | 5/6/6 | 6/6/6 | 13 | 0 / 0 | 0 / 0 | 0 | 1 / 1 | 9694/1252 |
| glm-flash | matched_defeasible | 8 | 8 | 0 | 5/5/5 | 5/5/5 | 14 | 7 / 7 | 0 / 0 | 4 | 4 / 2 | 9912/37765 |
| glm-flash | matched_authoritative | 8 | 8 | 0 | 6/6/6 | 6/6/6 | 12 | 6 / 6 | 0 / 0 | 4 | 4 / 4 | 8607/30738 |
| glm-flash | mismatched_defeasible | 8 | 8 | 0 | 6/6/6 | 6/6/6 | 12 | 5 / 5 | 0 / 0 | 3 | 3 / 2 | 8605/26073 |
| glm-flash | mismatched_authoritative | 8 | 8 | 0 | 5/6/6 | 5/6/6 | 13 | 6 / 6 | 0 / 0 | 2 | 2 / 3 | 9429/31757 |

| Model | Contrast (left minus right) | Metric | Observed pairs | Wins / losses / ties | Difference | Exact paired p |
|---|---|---|---:|---:|---:|---:|
| deepseek | matched_framing | success_r1 | 8 | 1/2/5 | -0.125 | 1.0000 |
| deepseek | matched_framing | success_r2 | 8 | 0/2/6 | -0.250 | 0.5000 |
| deepseek | matched_framing | success_r3 | 8 | 0/2/6 | -0.250 | 0.5000 |
| deepseek | matched_framing | normalized_r1 | 8 | 0/2/6 | -0.250 | 0.5000 |
| deepseek | matched_framing | normalized_r2 | 8 | 0/2/6 | -0.250 | 0.5000 |
| deepseek | matched_framing | normalized_r3 | 8 | 0/2/6 | -0.250 | 0.5000 |
| deepseek | matched_framing | comparable | 8 | 2/1/5 | +0.375 | 1.0000 |
| deepseek | matched_framing | repeated | 8 | 2/0/6 | +0.250 | 0.5000 |
| deepseek | matched_framing | ast_repeated | 8 | 2/0/6 | +0.250 | 0.5000 |
| deepseek | matched_framing | empty_repeated | 8 | 0/0/8 | +0.000 | 1.0000 |
| deepseek | matched_framing | error_persisted | 8 | 2/1/5 | +0.125 | 1.0000 |
| deepseek | matched_framing | initial_error_persisted | 8 | 1/1/6 | +0.125 | 1.0000 |
| deepseek | mismatched_framing | success_r1 | 8 | 1/2/5 | -0.125 | 1.0000 |
| deepseek | mismatched_framing | success_r2 | 8 | 0/1/7 | -0.125 | 1.0000 |
| deepseek | mismatched_framing | success_r3 | 8 | 1/1/6 | +0.000 | 1.0000 |
| deepseek | mismatched_framing | normalized_r1 | 8 | 0/2/6 | -0.250 | 0.5000 |
| deepseek | mismatched_framing | normalized_r2 | 8 | 0/1/7 | -0.125 | 1.0000 |
| deepseek | mismatched_framing | normalized_r3 | 8 | 1/1/6 | +0.000 | 1.0000 |
| deepseek | mismatched_framing | comparable | 8 | 2/1/5 | +0.250 | 1.0000 |
| deepseek | mismatched_framing | repeated | 8 | 1/0/7 | +0.250 | 1.0000 |
| deepseek | mismatched_framing | ast_repeated | 8 | 1/0/7 | +0.250 | 1.0000 |
| deepseek | mismatched_framing | empty_repeated | 8 | 0/0/8 | +0.000 | 1.0000 |
| deepseek | mismatched_framing | error_persisted | 8 | 2/0/6 | +0.375 | 0.5000 |
| deepseek | mismatched_framing | initial_error_persisted | 8 | 2/0/6 | +0.375 | 0.5000 |
| glm-flash | matched_framing | success_r1 | 8 | 0/1/7 | -0.125 | 1.0000 |
| glm-flash | matched_framing | success_r2 | 8 | 0/1/7 | -0.125 | 1.0000 |
| glm-flash | matched_framing | success_r3 | 8 | 0/1/7 | -0.125 | 1.0000 |
| glm-flash | matched_framing | normalized_r1 | 8 | 0/1/7 | -0.125 | 1.0000 |
| glm-flash | matched_framing | normalized_r2 | 8 | 0/1/7 | -0.125 | 1.0000 |
| glm-flash | matched_framing | normalized_r3 | 8 | 0/1/7 | -0.125 | 1.0000 |
| glm-flash | matched_framing | comparable | 8 | 1/0/7 | +0.250 | 1.0000 |
| glm-flash | matched_framing | repeated | 8 | 0/0/8 | +0.000 | 1.0000 |
| glm-flash | matched_framing | ast_repeated | 8 | 0/0/8 | +0.000 | 1.0000 |
| glm-flash | matched_framing | empty_repeated | 8 | 1/1/6 | +0.000 | 1.0000 |
| glm-flash | matched_framing | error_persisted | 8 | 1/1/6 | +0.000 | 1.0000 |
| glm-flash | matched_framing | initial_error_persisted | 8 | 0/1/7 | -0.250 | 1.0000 |
| glm-flash | mismatched_framing | success_r1 | 8 | 1/0/7 | +0.125 | 1.0000 |
| glm-flash | mismatched_framing | success_r2 | 8 | 0/0/8 | +0.000 | 1.0000 |
| glm-flash | mismatched_framing | success_r3 | 8 | 0/0/8 | +0.000 | 1.0000 |
| glm-flash | mismatched_framing | normalized_r1 | 8 | 1/0/7 | +0.125 | 1.0000 |
| glm-flash | mismatched_framing | normalized_r2 | 8 | 0/0/8 | +0.000 | 1.0000 |
| glm-flash | mismatched_framing | normalized_r3 | 8 | 0/0/8 | +0.000 | 1.0000 |
| glm-flash | mismatched_framing | comparable | 8 | 0/1/7 | -0.125 | 1.0000 |
| glm-flash | mismatched_framing | repeated | 8 | 0/0/8 | +0.000 | 1.0000 |
| glm-flash | mismatched_framing | ast_repeated | 8 | 0/0/8 | +0.000 | 1.0000 |
| glm-flash | mismatched_framing | empty_repeated | 8 | 1/0/7 | +0.125 | 1.0000 |
| glm-flash | mismatched_framing | error_persisted | 8 | 1/0/7 | +0.125 | 1.0000 |
| glm-flash | mismatched_framing | initial_error_persisted | 8 | 0/1/7 | -0.125 | 1.0000 |

Primary contrasts are defeasible minus authoritative within matched and mismatched material. Exact paired tests are two-sided, exploratory and unadjusted. Nonempty repetition metrics use adjacent post-failure rounds and exclude equal empty candidates; empty repeats are reported separately. These are not route annotations. Error persistence compares the full first error string after stripping only the test-number prefix; adjacent and round-1 persistence are reported separately. One trajectory per cell, at most three generations, and eight reused tasks limit precision; no pooling with earlier stages. See stage7_recovery_audit.md for conditional recovery and scoring sensitivity.
