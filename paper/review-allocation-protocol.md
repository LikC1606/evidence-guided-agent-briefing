# Allocating a fixed SQL review budget

The first executable SQL and its observations are fixed. A policy chooses
whether to keep it or run the recorded independent reviewer on the same
prefix. All benchmark questions stay in the accuracy denominator. A question
can enter the review queue if it has an executable proposal and at least one
model call remains. This condition is determined from the draft trace.

For item \(i\), the review benefit is \(Y_i^{review}-Y_i^{draft}\), with
correctness defined by each benchmark's execution comparator. The three values
distinguish repairs, unchanged correctness and regressions. Grouping by the
database prevents the held-out model from training on the same schema. We fit
on BIRD Dev plain prompts and predict on each held-out database, for both plain
and lookup prompts. We then fit on all BIRD plain prompts and apply the same
features and settings to Spider Test plain and lookup prompts. These are
retrospective replays of complete public splits already used in development.

The primary cap is one extra model call per four eligible questions, rounded
down across the whole split. We also replay the same rankings with a quota
of 25% of eligible review starts, rounded down across the whole split.
Both budgets are distributed in proportion to eligible counts per database
using the largest-remainder method. Each continuation spends its recorded calls
until it finishes or the cap is exhausted. A continuation cut off by the cap
keeps the draft and consumes the executed portion of its archived trace.
Accuracy and cost curves vary the call quota from zero to two per eligible
proposal. We report actual SQL executions and input plus output model tokens
in addition to the matched budgets. The additional gate has no model calls
or database queries. Single-item online use would require a threshold or a
scheduler. This evaluation ranks a known batch of proposals within each database.

The unsigned learner estimates draft error. The signed learner estimates the
probability of repair minus the probability of regression using a multinomial
logistic model. Both use standardized, fixed question, draft, and preview
features, L2 regularization with `C=1`, and no database identities. The input
is the published question, the draft SQL, and its pre-review receipts. Neither
model receives benchmark difficulty, reference SQL, a correctness label at
prediction time, or any continuation feature. An ablation removes preview
features but retains SQL and the earlier generation trace. Question text is
represented by surface indicators, without dataset-specific names or phrases.

Controls include uniform ordering, SQL length, empty or singleton zero
results, the same rule with singleton `NULL`, and the archived ECC trigger
where it ran. Binary gates prioritize flagged requests and fill remaining
slots uniformly. We average 512 seeded tie orderings for non-unique scores.
We also report no review, review all, and a reference-based ceiling that
selects recorded fixes. An oracle that knows only whether the draft is wrong
orders all wrong drafts uniformly before correct drafts. Both oracles are
diagnostics, and the fix oracle ranks cheap fixes first for the call budget.

The receipt rules describe the text shown to the model. They distinguish a
single numeric-looking zero or `NULL` in the preview without claiming that
the program is semantically incorrect. The NULL variant was identified during
exploration of existing archives. The reference-based evaluator is separate
from the policy. Exact paired sign flips over databases and paired database
bootstrap intervals summarize the exploratory comparisons.

The Qwen3.5-27B Spider Dev transfer sets the receipt rule, review prompt and
budgets before scoring. It uses all 1,034 official questions on their 20
original databases. After the transfer result, two further runs distinguish
the role of the reviewer from the role of the generator. The first uses
Gemma-4-31B-it to review the exact Qwen prefixes, retaining the recorded
generation cost and reconstructing the query cache. The second uses Gemma
for generation as well as review on the same original split. These follow
the same gate and evaluation settings and are labeled as follow-up. Spider
Dev and Test use original-snapshot execution accuracy.

The BASS control applies the five semantic rubric dimensions to each eligible
plain BIRD draft, once per draft, with the original Gemma model. It sees the
question, supplied evidence, schema, descriptions and submitted SQL. Lower
scores receive higher priority for the same independent reviewer. Its global
ranking pays for the entire rubric pass and has an additional allowance of
382 review calls. A budgeted adaptation spends up to one quarter of each
database's call quota scoring a uniform sample of the flagged receipts.
It ranks scored flags by low score, then unscored flags, then the remaining
drafts. It charges those scoring calls against the same 382-call budget.
This uses the BASS rubric as a ranking control for this experiment.
