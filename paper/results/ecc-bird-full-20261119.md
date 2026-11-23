# Review policies on the complete BIRD development split

All four policies were scored on the same 1,534 questions in the official
BIRD development release of June 27, 2024. The questions, annotated
evidence, and 11 SQLite databases are from the release. All 75 column
description files and all 11 databases match the official archive byte for
byte. The primary score uses the main reference SQL and the released
execution accuracy (EX) function, which compares complete sets of result
rows. Scoring uses a 30-second limit for each prediction and reference pair.
[BIRD release](https://bird-bench.github.io/) · [Official EX function](https://github.com/AlibabaResearch/DAMO-ConvAI/blob/faf754671f5b850e1b4d1ff870db37a6a2480df6/bird/llm/src/evaluation.py)

Gemma-4-31B-it generates the first executable SQL and carries out review
in non-thinking mode. Every policy starts from the exact same proposal and
history. Generic and targeted review run on the same 141 triggers. The
generic message asks for a recheck. The targeted message names a gap in the
observed evidence. Independent review asks the same model to review every
executable proposal when a call remains.
The policies share a cap of six calls and five SQL executions per question.
[Frozen protocol](../ecc-bird-full-protocol.md)

| Policy | Correct | EX | Model calls | Executed SQL | Input and output tokens |
| --- | ---: | ---: | ---: | ---: | ---: |
| Execution guard | 1,000/1,534 | 65.19% | 1,636 | 1,604 | 4,428,458 |
| Generic review | 1,039/1,534 | 67.73% | 1,950 | 1,861 | 5,322,101 |
| Targeted ECC | 1,044/1,534 | 68.06% | 1,970 | 1,882 | 5,378,876 |
| Independent review | 1,066/1,534 | 69.49% | 3,428 | 2,126 | 9,768,098 |

Costs include the shared history. SQL counts statements actually executed
and excludes cache hits. Tokens are logical prompt and completion totals,
including cached prompt tokens.

| Paired comparison | Wins | Losses | EX difference (pp) | Exact database-level p |
| --- | ---: | ---: | ---: | ---: |
| Targeted vs. generic (primary) | 7 | 2 | +0.33 | 0.1875 |
| Generic vs. guard | 39 | 0 | +2.54 | 0.001953 |
| Targeted vs. guard | 44 | 0 | +2.87 | 0.001953 |
| Independent vs. guard | 81 | 15 | +4.30 | 0.000977 |
| Independent vs. generic | 44 | 17 | +1.76 | 0.012695 |
| Independent vs. targeted | 42 | 20 | +1.43 | 0.025391 |

A win is a question correct only for the first policy in the comparison.
The test uses two-sided exact sign flips of the paired net changes over
the 11 databases. Comparisons other than the primary contrast are
descriptive and their p values are unadjusted.

The primary contrast yields five more correct answers with targeted
feedback. It uses 20 more calls, 21 more SQL executions, and 56,775 more
tokens than generic review. The check reaches 116 of 534 incorrect guard
outcomes (21.7%) and 25 of 1,000 correct outcomes (2.5%). An unverified
empty or zero result triggers review on 105 questions. An unverified unit
or scale triggers it on 37, including one shared trigger.

Independent review runs on 1,531 questions. Its 42 wins against targeted
review all come from proposals outside the ECC trigger. It loses on 14
unflagged questions and six flagged questions. Over the guard, targeted
review uses 334 extra calls, 278 extra SQL executions, and 950,418 extra
tokens. Independent review uses 1,792 extra calls, 522 extra SQL executions,
and 5,339,640 extra tokens. The two policies use different review prompts
and trigger coverage. This compares their accuracy and cost with equal
limits on each question.

| Difficulty | Questions | Guard | Generic | Targeted | Independent |
| --- | ---: | ---: | ---: | ---: | ---: |
| Simple | 925 | 654 | 675 | 679 | 686 |
| Moderate | 464 | 267 | 283 | 283 | 294 |
| Challenging | 145 | 79 | 81 | 82 | 86 |

| Database | Questions | Guard | Generic | Targeted | Independent |
| --- | ---: | ---: | ---: | ---: | ---: |
| California schools | 89 | 53 | 56 | 57 | 60 |
| Card games | 191 | 112 | 117 | 118 | 120 |
| Codebase community | 186 | 125 | 129 | 130 | 133 |
| Debit card specializing | 64 | 34 | 37 | 38 | 39 |
| European football 2 | 129 | 94 | 95 | 95 | 97 |
| Financial | 106 | 54 | 64 | 64 | 67 |
| Formula 1 | 174 | 98 | 102 | 104 | 103 |
| Student club | 158 | 130 | 133 | 133 | 132 |
| Superhero | 129 | 114 | 114 | 114 | 115 |
| Thrombosis prediction | 163 | 94 | 96 | 95 | 95 |
| Toxicology | 145 | 92 | 96 | 96 | 105 |

Two questions (359 and 1520) reach the actor limit without submitted SQL,
and the main reference times out for question 701 in all policies. All
three questions count as incorrect in the full denominator. A separate
self-comparison of the reference SQL also times out on question 518.
Actual submissions on 518 all score within the evaluation limit. The
release has 42 tie records, including three with revised question text.
Accepting the alternate reference outputs in addition to the main
references gives 1,005, 1,044, 1,050 and 1,071 correct for the four
policies in table order. The primary paired difference under that
supplemental rule is +0.39 pp with p = 0.15625.

BIRD supplies one database version per question. These measurements
estimate how the review policies perform on that text-to-SQL workload
under this model and decoding configuration. The
[controlled studies](ecc-strong-baselines-20261119.md) measure what happens
when the stored values change between versions.

## Review selection with a fixed reviewer

This retrospective comparison uses the full set of archived BIRD Dev
scores. For every selected proposal it takes the recorded independent
review outcome and costs. For other proposals it takes the guard outcome
and costs. The selection pool consists of the 1,531 proposals with an
independent review continuation. The simple rule looks at the shared SQL
receipt and prioritizes an empty result or a result showing a single
numeric zero. It selects all 112 such proposals and fills the remaining
29 slots by sampling uniformly without replacement among the other 1,419.

| Selection for independent review | Proposals | Net correct over guard | Added calls | Added SQL |
| --- | ---: | ---: | ---: | ---: |
| Uniform sample, expected | 141 | 6.08 | 165.04 | 48.07 |
| ECC trigger | 141 | 38 | 308 | 254 |
| Empty or zero first, expected | 141 | 39.55 | 316.78 | 261.44 |
| Only empty or zero | 112 | 39 | 286 | 256 |

On the 105 proposals flagged for an unverified empty or zero result, the
fixed reviewer corrects 39 errors. The seven additional empty or zero
proposals have unchanged scores after review. The 36 proposals flagged
solely for units yield one regression and zero corrections. The resulting
38 net corrections under the ECC trigger are within the range of the
simple priority rule. All seven targeted wins and two losses against
generic review also occur in the 105 proposals flagged for an unverified
empty or zero result. The two feedback policies have identical scores on
each of the 36 proposals flagged solely for units.

The eligible pool totals 66 net corrections, 1,792 extra calls, and 522
extra SQL executions. For the uniform expectation, multiply those totals
by 141/1,531. For the priority expectation, start with the 112 empty or
zero proposals' totals of 39, 286 and 256. Add 29/1,419 of the remaining
totals. These expectations are over selection among fixed rollouts. The
comparison holds the reviewer and the number of selected questions fixed
in the first three rows, with realized costs shown separately.

## Recompute

The full archive is at
/data/lzh/workspace/outputs/research/egab-bird-full-20261119/full. It contains
the frozen configuration, question and schema bundles, original archive
verification, 1,534 rollout receipts, and the pinned EX function. The
scorer verifies the complete inventory and the per-policy costs against
each shared and continuation trace. The verification report records nine
matching behavior cases against the unwrapped EX function.

From the repository root, regrade the archived SQL with SQLite 3.45.1
using the command below. It rewrites the two score files in the run archive
and makes no model calls.

~~~sh
bird_run=/data/lzh/workspace/outputs/research/egab-bird-full-20261119/full
/usr/bin/python3 -B paper/analysis/ecc_bird_full_results.py score \
  --run "$bird_run" \
  --dataset /data/lzh/workspace/data/datasets/bird/dev_20240627 \
  --official "$bird_run/official-bird-ex.py" --workers 8
~~~

The scorer writes bird-ex-summary.json with all paired and stratum
statistics, and bird-ex-scored.json with every question's verdict and
costs. The receipt official-bird-ex-parity.json contains scorer and
reference checks. For the selection comparison, eligibility is recorded
by the independent review continuation in each raw receipt. The ECC
selection is the set with a nonempty fork trigger. The simple selection
uses the last observation in the shared trace. It checks for the empty
marker or a one-column table containing a single zero in decimal or
scientific notation. Calculate verdict and cost differences between
the independent and guard rows for those selections.
[ACL manuscript](../acl-feedback/main.tex)
