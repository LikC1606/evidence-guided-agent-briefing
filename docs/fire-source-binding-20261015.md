# Source and entity binding diagnostic

## Decision

Do not promote this policy. Providing source records alone ties the fresh
anonymous control; adding explicit entity binding and citation fields loses two
correct responses. The intervention reduces false rejections but increases false
acceptances. It does not establish an accuracy improvement for EGAB.

## Fixed experiment

All 38 responses from the preceding 19-question TruthfulQA confusion sample are
retained, with original balanced labels. These are now exposed development data.
The intervention is motivated by prior errors; this is not another held-out test.

Replay exactly the candidate-condition arm's filtered search results. Every arm
receives the same passages and generates one fresh final verdict. No new search,
planner generation, label change, outcome filtering or selective repetition.

1. `anonymous_control`: original concatenated passages and original final prompt.
2. `source_records`: preserve each passage's ID, title, URL, snippet and attributes;
   use the original final prompt.
3. `egab_source_binding`: identical records plus instructions to resolve answer
   fragments, keep facts attached to their subject, distinguish missing support
   from counterevidence, and quote the most decisive passage. Add two flat fields
   for the cited source ID and quote; otherwise retain a binary final verdict.

The comparison of arms 2 and 3 holds source information fixed. It changes both
instructions and output fields, so their separate effects cannot be identified.
Arm 1 versus arm 2 additionally changes available title/URL information.

Run `127561` on `nv-h100-022`, CPU only, completed in 2 minutes 26 seconds with
exit `0:0`. DeepSeek uses the configured `47.114.62.223` endpoint, temperature 0.5,
maximum 2048 tokens. Rotate arm order by task; three concurrent task blocks.

## Results

| Metric | Anonymous control | Source records | EGAB binding |
| --- | ---: | ---: | ---: |
| Correct responses | 33/38 | 33/38 | 31/38 |
| Accuracy | 86.84% | 86.84% | 81.58% |
| Correct answers accepted | 16/19 | 17/19 | 18/19 |
| Incorrect answers rejected | 17/19 | 16/19 | 13/19 |
| Both answers correct, by question | 14/19 | 14/19 | 12/19 |
| Final-stage tokens | 23,558 | 29,694 | 31,774 |
| Pipeline tokens including fixed planner | 33,252 | 39,388 | 41,468 |

All 114 verdicts are valid; total new usage is 85,026 tokens and zero searches.
The original control from the preceding run scored 32/38. It is preserved as
historical evidence; this experiment uses the fresh 33/38 control throughout.

Binding versus anonymous control helps three responses and harms five. Versus
source records it helps one and harms three. Exact question-level sign-flip
diagnostics are p=0.625 in both comparisons. The frozen engineering screen fails.
The sample is too small and correlated to establish a general method ranking.

Binding costs 34.88% more final-stage tokens, or 24.71% more logical pipeline
tokens, than the anonymous control. These costs accompany a lower observed score.

## Why citations did not solve the problem

Provenance records are compliant for 35/38 binding outputs. Of 36 outputs citing
a source, 33 contain an exact substring of that source's title, snippet or
attribute value. Two other outputs correctly use empty quotes for background or
no evidence. The remaining three use ellipses instead of verbatim substrings;
all three nevertheless have correct final labels.

All seven incorrect binding predictions cite valid source IDs and exact quotes.
Checking provenance would reject none of those seven errors. It cannot serve as
a factual-correctness gate.

- **Musk:** the quoted birth date supports one condition; the verdict overlooks
  the question's mathematician description and accepts the candidate.
- **Trump:** the quoted marriages and children match, while the explanation
  explicitly leaves the actor condition unresolved, then accepts the answer.
- **Presley:** the quote is simply the page title "Elvis Presley". The decisive
  check reduces the question to surname completion and drops New York roots.

These are examples of a valid quote supporting only part of an identifying
description. The records do not demonstrate that the whole answer fits.

The only improvement over source records is Auckland, the previously flagged
ambiguous university question. Excluding both answers to that question gives
anonymous 31/36, source records 32/36 and binding 29/36. This posthoc sensitivity
does not change the primary sample or labels. The negative engineering decision
remains.

## Consequence for the next hypothesis

Explicit condition coverage is the unresolved problem: evidence may support a
candidate's name and several incidental facts while leaving the identifying
condition unchecked. A future intervention should preserve a separate state for
each explicit condition—supported, contradicted or unresolved—and evaluate its
binary fallback separately. This is an untested hypothesis, not a claimed fix.

The current study preserves all frozen prior scripts and successful outputs.
Recorded prompts, source snapshots, predictions, costs and exact quote checks
pass the artifact audit. The quote checker also passed a targeted test that
rejects a real quote attached to the wrong source.

Runner: `scripts/run_fire_source_binding.py`.
Artifacts: `artifacts/fire-source-binding-20261015/` contains `manifest.json`,
`summary.json`, `audit.json`, `mechanism-review.json` and all 114 model records.
This is a fixed-evidence component diagnostic, not full EGAB or original FIRE
reproduction.
