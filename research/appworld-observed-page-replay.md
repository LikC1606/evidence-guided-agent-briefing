# Reusing observed pages in selective AppWorld review

Frozen before examining the test trajectories for this study, 2026-11-19.
The original policy and its live results are in the [selective-review
protocol](appworld-selective-eval.md). This replay measures how many native
dispatches that policy can save by reusing pages it has already read.

The complete official Dev trace has 59 matching repeat reads across 15
of 57 tasks. Of these, 36 occur after a held proposal and before the next
application write, if any. The implementation passes the Dev equivalence
check and skips all 59 dispatches.

Within an episode, reuse a successful list response from a documented
paginated GET with matching app, endpoint, path, arguments including
authentication, and effective page index and size. Explicit integer
pagination arguments can match their documented defaults. Scope arguments
must be scalar and the request must use the local native client. Clear
cached pages when a non-GET request, an opaque GET, a documented download,
or a Spotify GET that may initialize player state is attempted. Both
episode attempts and AppWorld's cell tracker count cache hits. The
worker counts actual dispatches at the native HTTP client.

Replay every trajectory of the archived selective-pagination policy on
the official Dev, Test Normal, and Test Challenge splits. Start from the
original initial state and feed the recorded Qwen3.5-27B responses at
the same turns. Use the same review gate, prompt, turn and API budgets,
and native evaluator. Check all actor observations, receipts, and
grades, including the native request log. Reconcile the native dispatch
count against the logical attempt count after removing cache hits and
requests rejected by the per-cell limit. Report all 57, 168, and 417
episodes by split, including those without reviews or cache hits. Use
aggregate test results. The outcome is the number of dispatches saved
when executing the recorded actor trajectories.
