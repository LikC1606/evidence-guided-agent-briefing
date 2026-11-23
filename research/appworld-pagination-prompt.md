# Pagination instructions and observed page gaps in AppWorld

Protocol fixed on 2026-11-20. AppWorld's ReAct demonstration already
illustrates iterating a paginated list. ACCORD asks a separate grounding
agent to investigate incomplete pagination. We test whether identifying
an unchecked page helps an actor that already has an explicit instruction
to check pagination. [AppWorld](https://aclanthology.org/2024.acl-long.850/)
· [ACCORD, Appendix A.5](https://arxiv.org/pdf/2606.16432v1#page=17)

Run the two variants on Dev and then on both complete official test splits
with the [selective-evaluation configuration](appworld-selective-eval.md).
Use the same archived Guided ReAct trajectories through the first proposal,
original native tests, data, Qwen3.5-27B BF16, and budgets in that comparison.
Both variants pause at an identical qualifying proposal and give the actor
the same request counts, task, pending code, and review instructions. The
shared pagination instruction says when to continue a relevant query and
when the request already has enough evidence. In `commit-page-check`, the
actor has to locate the relevant query and its current pages from its own
history. In `commit-page-check-receipt`, the actor also sees the structured
list of query scopes with observed full pages and unchecked successors.

The primary comparison is the paired effect of adding receipts to that
instruction on task goal completion for each complete test split. Retain
all original tasks. Report paired scenario resampling intervals and the
full native and model cost ledgers. The contrast includes the tokens used
to convey the receipts. Both feedback forms instruct the same actor and
use its own decisions for further calls.

## Development follow-up

With the full official Dev split, run `commit-page-check-history` with
the same Guided ReAct prefixes, trigger, instruction, and review budget.
It receives the same scopes, recent page indices, and item counts as
`commit-page-check-receipt`, including which scopes have unchecked
successors. Omit only the explicit successor indices. Compare native
completion and cost with both archived Dev arms. This ablation estimates
the effect of providing the concrete indices on top of the scope history.

For each shared first checkpoint, reconstruct the set of successor pages
that the receipt arm would list, using full request scope digests. Count
the tasks where the actor successfully reads any of those exact pages
before its next application write attempt or submission. Exclude login
and logout from the action boundary. Count each listed successor once,
include empty successful responses, and track nonempty responses and
tasks without a subsequent action separately. Use Dev only. This
describes the actor's follow-up behavior after the intervention.

An exploratory cost analysis counts the rank of the first matched read
among logged GET attempts after the first review and before the next
attempted application write, submission, or episode end. All GETs count,
including failures and requests to other endpoints. Count every episode
with that shared checkpoint, including ones with no matching GET. Report
exact page matches and same-scope positional coverage separately. The
latter allows a different page size under stable ordering. Use the
27B comparison above and the 4B and 9B comparisons that enabled action
recovery in both arms.
[Anonymous rank counts](../paper/results/appworld-dev-first-read-20261121.json)

## Held-out scope history follow-up

Freeze on 2026-11-20 after completing the first test comparison in
aggregate. Extend the same Dev scope history control to all 168 Test
Normal and 417 Test Challenge tasks. The original instruction and
full receipt arms and their Guided ReAct prefixes remain the references.
Use Qwen3.5-27B BF16, the original data and scorer, seed 42, and the
same 24 concurrent workers and episode budgets as the two existing
test arms. The frozen scope history runner removes only the successor
indices from feedback.

Report each split's task and scenario completion, paired scenario
intervals, cross-app completion, model and API costs, and the number
of matched first checkpoints. Report scope history against the
instruction alone and the full receipt against scope history whatever
the direction of the result. Keep follow-up read analysis on Dev.
