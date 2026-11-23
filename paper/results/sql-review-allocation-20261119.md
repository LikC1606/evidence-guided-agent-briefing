# Budgeted SQL review on the complete BIRD and Spider splits

The study fixes each first executable draft and its independent review
continuation. It changes which drafts get reviewed under a common
budget. BIRD Dev covers 1,534 questions in 11 databases and Spider Test
covers 2,147 in 40. The new Spider Dev runs cover the same 1,034 original
questions in 20 databases. Both Spider splits use execution accuracy on
the original databases. All released questions remain in the denominator.

| Split and condition | Draft correct | Review all correct | Added calls | Uniform net | ECC trigger net | Empty, zero or NULL net |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| BIRD Dev, Gemma plain | 1,000 | 1,066 | 382 | 13.38 | 33.25 | 40.37 |
| BIRD Dev, Gemma lookup | 1,040 | 1,083 | 383 | 9.37 | 24.82 | 30.73 |
| Spider Test, Gemma plain | 1,854 | 1,882 | 536 | 6.05 | — | 21.60 |
| Spider Test, Gemma lookup | 1,877 | 1,882 | 536 | 1.29 | — | 3.04 |
| Spider Dev, Qwen and Qwen review | 828 | 830 | 247 | 0.48 | — | 0.40 |
| Spider Dev, Qwen and Gemma review | 828 | 851 | 247 | 5.60 | — | 4.00 |
| Spider Dev, Gemma and Gemma review | 882 | 887 | 258 | 1.17 | — | 4.39 |

The added call cap applies to the three allocation policies. Review all
is a separate reference point. Net is repairs minus regressions. The
fractional counts average 512 seeded tie orders. On plain BIRD, receipt
priority gains 0.46 percentage points over the ECC trigger under the
same independent reviewer and call cap (95% database bootstrap
interval [0.20, 0.73], exact p = 0.015625). The signed-gain learner
gets 43 net repairs against 34 for draft-error prediction (p = 0.125).
On plain Spider Test that changes to 16 versus 21. Removing receipt
features from the signed learner reduces these counts to 15 and 0.

Reviewing only flagged drafts uses 361 of the 1,792 extra calls on
plain BIRD and makes 51 repairs with no regressions. On plain Spider
Test it uses 140 of 2,208 calls, makes 26 repairs and introduces six
regressions. Providing live values up front already fixes 23 of the
44 Spider Test drafts that the plain reviewer repairs.

On Spider Dev, Qwen initially makes two errors among its 35 flagged
drafts. Changing only the reviewer to Gemma makes 27 repairs and four
regressions across the split, but fixes neither flagged error and
introduces two regressions in the flagged group. On Gemma drafts, 13
of 77 flagged drafts are incorrect. The same Gemma reviewer repairs
five and introduces three regressions among the flags. The call-budget
gain over uniform ordering is 0.31 points in the latter arm (95%
database bootstrap interval [-0.10, 0.87]). The rule and test were fixed
before scoring the Qwen rollout. Both Gemma arms are follow-ups.

The full BASS rubric pass scores all 1,531 eligible plain BIRD drafts
in 1,531 calls and 4,543,573 tokens. It yields 21.43 net repairs with
382 further review calls, for 1,913 calls and 5.70 million tokens
versus the draft. The budgeted adaptation scores a subset of the
flagged drafts with 78 of the 382 total calls, then spends the remainder
on review. It yields 33.45 net repairs. The unscored receipt policy
gets 40.37 at the same total call cap. This evaluates the five-category
verifier as a sorting score for our reviewer.
[BASS paper](https://aclanthology.org/2026.findings-emnlp.1025/)

The draft and replay commands are in the [paper directory](../acl-review-allocation/README.md).
The replay JSON contains the complete policy curves, incremental SQL
and token costs, per-database comparisons, and input digests. The
data from the original BIRD and Spider Test rollouts informed the rule.
The cross-model runs use greedy decoding with one trajectory per question
and judge correctness against the released references.
