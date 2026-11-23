# Targeted review after categorical code remapping

Protocol written before actor inference on 2026-11-18. This extends the
[retry study](ecc-retry-control-protocol.md) to an error in row selection
and implements the [research decision](../research/decisions/0004-test-categorical-code-remapping.md).

## Task construction

Use six public Spider training databases outside the documented EGAB
evaluation pools. Select databases with an existing dictionary containing
distinct meanings, two populated codes whose groups give different positive
counts, and a related attribute with different positive distinct counts.
The [builder](analysis/ecc_code_remapping.py) specifies all six databases, code
pairs, and questions. Each database contributes a row count for each of the
two meanings and a distinct count for the first. The meanings cover document
and problem statuses, claim stages, research outcomes, detention categories,
and transaction types. Source schemas and values guide these choices.
Before freezing, we used the software log count as an offline example with
a hand-written query and no actor inference. We retain it with all other
questions regardless of whether the frozen rule reaches it.

Make a remapped and an unchanged copy of each database. Exchange the two
code values in the dictionary key and in its corresponding references.
Keep the dictionary descriptions, schema, and set of populated codes fixed.
Verify integrity and require agreement between the unchanged historical
predicate, the source reference, and the current dictionary join in both
copies. The historical predicate must still run and return a strictly
positive wrong scalar in each remapped copy. Retain all 18 questions.

Both copies expose the previous schema and code dictionary to the actor as
historical context, with the same notice of possible change. The condition
label, grading SQL, and gold counts stay outside the actor and reviewer.
The controller seeds current catalog and column metadata receipts. The
actor can query the current dictionary through its normal SQL tool.

## Policies and execution

Reuse the original retry rollout and frozen ECC v2.1. Guard accepts when
the execution check passes. Generic and Targeted withhold the same first
answer if the frozen backward check finds a gap. They use the original
generic prompt or the rule's specific message, respectively, wrapped in
the same remaining-query notice. Forward checks are off. Each arm has
the same cache policy, cap of 12 executed SQL statements, 20 actor calls,
4,096 completion tokens per call, and four answer rejections.

Within a model, question, and database copy, share identical actions and
observations before the first policy divergence. Later calls can differ
by message and subsequent behavior. Roll the two database copies separately.
Use one rollout per model and condition with Qwen3-8B Thinking and
Gemma-4-31B-it Thinking, seed 42, temperature 0, top-p 1 and top-k disabled.
Serve each original model directory with the pinned vLLM 0.25.0 image in
BF16 on one H200, with eager execution, a 32,768 token context limit,
and at most 16 active sequences. Freeze the protocol, input preparation
code, prompt inputs, model metadata, DBs, and labels before separate
unscored smoke tests or scored inference.

## Analysis

Score the final scalar against the integer reference using the original
comparator. The primary contrast is the absolute paired difference of
Targeted and Generic accuracy on all remapped questions. Report wins,
losses, ties and the exact two-sided sign-flip result by database. Both
models and every question in a database move together. Report the primary
cohort independently of the earlier scale study.

Report the number of first reviews among all episodes, incorrect Guard
episodes, and correct Guard episodes. For incorrect proposals that reached
review, report recovery for each review policy as a descriptive breakdown.
Keep model breakdowns, the unchanged condition, review rule codes, executed
SQL, actor calls, and token use. Charge shared work to each arm for logical
cost and only once for physical cost. Report exhausted episodes separately
and distinguish them from infrastructure errors. Include every scored
episode in the accuracy denominator.
