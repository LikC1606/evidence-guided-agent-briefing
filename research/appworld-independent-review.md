# Active verification with and without page locators

Dev protocol dated 2026-11-20. Compare two independent reviewers under a
common actor and budget. The reviewer has the original task, public API
names, recent actor code and outputs, the pending proposal, request counts,
and a specific instruction to check relevant pagination. It can issue
read-only Python queries against the native world and consult actor
variables. `verify-pages` also sees the observed page-gap receipts.

This is a controlled adaptation of ACCORD's action verification.
Both policies check every direct, documented application write other
than authentication and every native completion proposal, with time for
one more actor turn. Each verification starts a fresh reviewer dialogue
and has up to five reviewer model calls. The reviewer can approve or
reject. A rejection returns the observed reason to the actor for
revision, and at most three rejections can be enforced per task.
An unresolved verification defaults to approval. The actor always
makes the final executable proposal. The common ReAct prompt,
context limit, and total model budget follow the earlier controlled
study. The published ACCORD and BlackSwan system results use different
prompts, checkpoints and reviewer budgets.

Use the complete official Dev split with Qwen3.5-27B BF16, thinking
disabled, temperature zero and seed 42. The episode uses at most 30
model calls in total, counting actor and reviewer together. Both roles
may generate up to 1,536 tokens per call. Every dispatched reviewer read
uses the same episode and per-cell API limits as actor actions. Each arm
replays the matched Guided ReAct prefix up to its first verification and
charges that prefix at its original cost. Grade every rollout with the
unmodified AppWorld evaluator.

Report task and scenario goal completion, paired changes by scenario,
first-proposal matches, reviewer observations, decisions and fallbacks,
and actor and reviewer cost separately. Use Dev to diagnose any
deficiencies in the verifier and its budget before fixing a test
protocol. [Original selective study](appworld-selective-eval.md) ·
[ACCORD](https://arxiv.org/pdf/2606.16432v1#page=17) ·
[Published ACCORD reimplementation](https://arxiv.org/html/2611.02950v1#A3)

## Development results

All 57 original Dev tasks have a native grade in both arms. Scenario-level
resampling gives a task completion difference of **+8.77 percentage
points** with an interval of **[0.00, 19.30]**. The 56 reviewed tasks
share their first pending proposal.

| Policy | Tasks | Scenarios | Model calls | Reviewer calls | API attempts |
| --- | ---: | ---: | ---: | ---: | ---: |
| Guided ReAct | 32/57 | 8/19 | 689 | 0 | 2,722 |
| Independent review with counts | 29/57 | 7/19 | 863 | 174 | 3,012 |
| Independent review with receipts | 34/57 | 6/19 | 1,000 | 249 | 3,230 |

The receipt arm wins six tasks and loses one. Enforced rejections
rise from 14 to 28. Default approvals rise from nine to 19.
We recovered six inference timeouts in the receipt arm using the
frozen runner. Recovery preserves existing grades and checks each
replayed step before continuing.
Audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/independent-verifier/dev-audit.json`)
