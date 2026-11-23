# Frozen AppWorld evaluation of selective page review

Frozen on 2026-11-19. The policy and prompted receipt fields come from
the [complete official Dev comparison](../paper/results/appworld-agent-selective-dev-20261119.md).
The [first AppWorld protocol](PROTOCOL.md) covers the earlier evaluation
of automatic reads and response reuse. That evaluation included limited
inspection of test traces after its policies were frozen. This round uses
the official test splits for aggregate evaluation of the Dev policy.

Evaluate all 168 Test Normal tasks and 417 Test Challenge tasks in the
AppWorld 0.1.0 data release. Each arm starts from the official state and
uses AppWorld 0.1.3.post1 and its native terminal evaluator. The actor
sees the public instruction, API documentation, and observations from
its episode. The scorer runs separately. Report aggregate results by
split and use the official required-app labels for the cross-app subset.

Use the shared guided ReAct prompt, Qwen3.5-27B BF16 with thinking
disabled, temperature zero, seed 42, 30 model turns, 1,536 generated
tokens per turn, and 800 API attempts per episode with a 200-call limit
per cell. Retain the runner's 42,000-character recent-history limit.
Archive the driver, prompt, split hashes, and engine and service settings
before issuing the first test call.

The runner records successful paginated reads by endpoint, path, scope
and page size. A full page with an unobserved successor marks a gap.
The review arms can hold a direct documented app write or a proposed
completion once per stage, with at least two model turns left after the
proposal. The same actor chooses its next cell. Review prefixes are
replayed from guided ReAct and charged at their original cost.

| Directory | Policy |
| --- | --- |
| `guided` | Guided ReAct executes the proposed cell. |
| `selective-status` | Hold a cell if there is a gap across the observed app reads. Show request counts by endpoint and status. |
| `selective-pagination` | Apply the same gate and review wording. Add the exact page-gap receipts to the counts. |
| `pagination` | Show counts and page-gap receipts at the first eligible proposal per stage irrespective of whether a gap exists. |

The primary comparison is selective pagination versus selective counts
on task goal completion for each complete split. Compare with guided
ReAct for end-to-end effect and with the always-review pagination policy
for review allocation. Report task and scenario success, paired changes
and 95% intervals from 10,000 paired scenario resamples, cross-app
scores, review counts, model calls, prompt and generated tokens, native
API calls, and budget exhaustion. Native failures stay in the denominator.
Record infrastructure failures and recover them at the same policy and
prefix before reporting a complete split.
