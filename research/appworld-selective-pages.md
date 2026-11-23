# Selective page coverage with observed-page reuse

The AppWorld runner provides `--mode selective-pages`. It uses Guided
ReAct, checks for uncovered successor pages before writes and final
submission, and recognizes coverage from a wider read within the same
query and state epoch. It serves a repeated read from the existing
response when the endpoint, path, filters, authentication and page
position match. A request that can change the state clears that cache.
A hit spends the same episode and per-cell budget as a native request.

If an actor reply has no complete Python cell, the runtime keeps the
last valid interaction and asks the actor for a short executable cell.
Use `--no-repair-empty-action` to run the policy from the dispatch study
below. [Action recovery study](appworld-empty-actions.md)

Add `--login-recovery` to surface the public username specification
after a rejected application login. For example, the Phone app defines
`username` as the account phone number, while other apps can require an
email address. The actor can use that information in its next cell.
[Dev comparison](appworld-login-recovery.md)

Add `--identity-check instruction` to tell the actor when it should
verify identity after a search. This triggers once per endpoint when an
email query returned candidates without an exact email match in the
observed pages. The `receipts` variant also shows the query positions and
counts. Both variants recovered the same task in Dev. The instruction
variant used fewer API attempts. [Dev comparison](appworld-identity-check.md)

Add `--reuse-rejected-writes` to avoid dispatching known duplicate
rejections on three pinned AppWorld write endpoints. Repeated attempts
keep the original rejection response and count against both API limits.
[Runtime and full-split replay](appworld-batch-write-feedback.md#runtime-reuse-of-proven-duplicate-rejections)

Run the policy with the official data and prompt under `EGAB_APPWORLD_RUN`:

```sh
"$EGAB_APPWORLD_RUN/.venv/bin/python" scripts/benchmark_appworld_agent.py \
  --root "$EGAB_APPWORLD_RUN" --prompt "$EGAB_APPWORLD_RUN/react-prompt.txt" \
  --mode selective-pages --split test_normal --out "$EGAB_APPWORLD_OUT/live-test-normal"
```

For the dispatch study, take the previously evaluated merged-pagination
policy as the control. Add response reuse without changing the policy's
review rule, official tasks, initial state, request budgets or model
inputs. Start with all 57 Dev tasks, then run all 168 Test Normal and 417
Test Challenge tasks. Use the archived Qwen3.5-27B replies while their
inputs match and abort if the actor would need a new reply. Reexecute
every cell and rerun the native evaluator. Require identical actor
observations, review decisions, request receipts, native logical request
logs, and task grades. Reconcile the counted native dispatches and cache
hits against the attempts that survive the per-cell limit.

```sh
"$EGAB_APPWORLD_RUN/.venv/bin/python" paper/analysis/appworld_agent_replay.py \
  --driver scripts/benchmark_appworld_agent.py \
  --observed-pages "$EGAB_APPWORLD_RUN/page-coverage-test-v1/test_normal/merged-pagination" \
  --out "$EGAB_APPWORLD_OUT/replay-test-normal"
```

The comparison measures dispatches saved on fixed actor trajectories.
Report test results in aggregate and keep the earlier live completion
comparison against matched controls separate.

### Reusing detail responses

`selective-pages` also reuses successful responses from eight read-only
detail endpoints in AppWorld 0.1.3.post1. The endpoints cover Gmail
messages and threads, Simple Note notes, Spotify tracks, albums and
playlists, Amazon products, and files. A hit requires the same endpoint,
resource path, arguments, and credentials in the same episode. Writes,
downloads, and other requests that can change state clear the cache.
Hits still count toward both API limits and appear in the native
request log.

To reproduce the cost comparison, pass a complete run with page reuse
and detail reuse disabled to `appworld_agent_replay.py --observed-details`.
The audit starts every task from its original state. It reuses model
replies only for identical inputs and compares actor observations,
decisions, native request logs, and native grades. Use
`--no-reuse-observed-details` to collect the control with the current
runner.

| Official split | Tasks passed in both arms | Episodes with detail reuse | Native dispatches, page only → page and detail |
| --- | ---: | ---: | ---: |
| Dev | 42/57 | 5 | 2,968 → 2,854 |
| Test Normal | 130/168 | 14 | 4,861 → 4,595 |
| Test Challenge | 228/417 | 34 | 15,499 → 14,412 |

The two test splits save 1,353 dispatches (6.65%). The audit found
identical observations, review decisions, logical tool logs and native
grades for all 642 tasks. The comparison uses recorded Qwen3.5-27B
replies and measures execution cost with the actor trajectory held fixed.
A separate native file check verified fresh reads after a write, native
authorization for a different token, and enforcement of the cell limit
on cached reads.
Aggregate audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/detail-reuse.CNAFjgNu/aggregate.json`) ·
[Reproduction guide](../paper/acl-appworld/REPRODUCE.md)

### Reusing reads with the explicit pagination receipt policy

Enable page and detail response reuse with `--mode commit-page-check-receipt`
and `--review-on-page-gap --reuse-observed-pages --reuse-observed-details`.
This mode uses the same review gate and prompt as the main paper policy.
The cache uses the endpoint, path, query and credential within the
episode. A request that can change app state clears cached reads.
Cache hits still use the original logical request budget.

Start with both complete Dev runs and keep actor replies fixed at
identical inputs. Require the same API receipts, original native
request logs, observations, terminal database bytes and task grades.
After the Dev check, use the same configuration for both models on each
complete official test split and report aggregate native dispatches.
This protocol measures dispatch counts with a fixed policy.

Run the agent with cached reads:

```sh
"$AW_PY" scripts/benchmark_appworld_agent.py --root "$AW_ROOT" --prompt "$AW_PROMPT" \
  --image "$AW_IMAGE" --split dev --guided --mode commit-page-check-receipt \
  --review-on-page-gap --reuse-observed-pages --reuse-observed-details --out "$AW_LIVE"
```

With an archived receipt arm on a complete official split, reproduce
the fixed actor replay:

```sh
"$AW_PY" paper/analysis/appworld_agent_replay.py --driver scripts/benchmark_appworld_agent.py \
  --cached-receipts "$AW_RECEIPT_CONTROL" --out "$AW_REPLAY"
```

| Model | Official split | Tasks passed in both runs | Native dispatches, before → after |
| --- | --- | ---: | ---: |
| Qwen3.5-27B | Dev | 44/57 | 3,289 → 3,113 |
| Qwen3.5-27B | Test Normal | 128/168 | 5,057 → 4,587 |
| Qwen3.5-27B | Test Challenge | 226/417 | 14,707 → 13,767 |
| Gemma 4 31B IT | Dev | 45/57 | 4,027 → 3,396 |
| Gemma 4 31B IT | Test Normal | 107/168 | 5,574 → 5,257 |
| Gemma 4 31B IT | Test Challenge | 196/417 | 18,208 → 16,502 |

The two test splits save 3,433 of 43,546 native dispatches (7.88%).
The replay matches actor observations, native request logs, model
usage, final database bytes and task success on all 1,284 episodes.
One historical Challenge assertion subtotal differs. Paired native
grading of the two saved states in the same environment agrees.
A live Gemma Dev run uses one cached detail response and passes all
seven native assertions.

The frozen replay (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/cached-receipts.P18z9uP1/run-split.sh`)
names the run directories by model and split. With its archive and
the AppWorld scoring environment, aggregate the six runs and reconcile
historical assertion counts:

```sh
"$AW_PY" paper/analysis/appworld_write_reuse_results.py --read-cache \
  --run "$AW_REUSE_ARCHIVE" --data "$AW_ROOT/data" --out "$AW_REUSE_AUDIT"
```

[Aggregate evidence](../paper/results/appworld-receipt-read-reuse-20261120.json) ·
Live Gemma result (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/cached-receipts-live.m8WXdNbM/live/6171bbc_2/summary.json`)

### Combining app response and API documentation reuse

Add `--reuse-api-docs` to the explicit pagination receipt policy to reuse
successful public API documentation responses alongside application pages
and details. Documentation lookups match the route, scalar arguments and
response schema setting. The documentation cache lasts for the episode.
Calls that may change app state invalidate the application response cache.
The runner records each requested call and charges both native cell and
episode limits on cache hits. It reports actual dispatches and cache hits
by response type. [Documentation cache](appworld-api-doc-reuse.md)

```sh
"$AW_PY" scripts/benchmark_appworld_agent.py --root "$AW_ROOT" --prompt "$AW_PROMPT" \
  --image "$AW_IMAGE" --api-base "$AW_API" --model "$AW_MODEL" --split "$AW_SPLIT" \
  --guided --mode commit-page-check-receipt --review-on-page-gap \
  --reuse-observed-pages --reuse-observed-details --reuse-api-docs --out "$AW_LIVE"
```

The comparison uses the recorded pagination receipt arms of Qwen3.5-4B
and Qwen3.5-9B as controls. It starts fresh native worlds for every task
in Dev, Test Normal and Test Challenge and replays the same model replies
at matched inputs. The controls and treatment share the original prompts,
checkpoints and budgets. The audit compares the entire actor trajectory,
logical request log, final database bytes and native score, and reconciles
physical dispatches with the three cache counters. The savings measure
API dispatches under fixed actor trajectories.
[Checkpoint and budget settings](appworld-small-qwen.md) ·
Replay launcher (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-receipt-doc-cache-20261121.R2B2SSG5/run.sh`) ·
Audit launcher (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-receipt-doc-cache-20261121.R2B2SSG5/audit.sh`)

| Model | Official split | Tasks passed in each arm | Native dispatches, control → all three caches | Reduction |
| --- | --- | ---: | ---: | ---: |
| Qwen3.5-4B | Dev | 22/57 | 2,488 → 2,113 | 15.07% |
| Qwen3.5-4B | Test Normal | 60/168 | 5,993 → 5,463 | 8.84% |
| Qwen3.5-4B | Test Challenge | 80/417 | 13,172 → 12,653 | 3.94% |
| Qwen3.5-9B | Dev | 26/57 | 3,123 → 2,971 | 4.87% |
| Qwen3.5-9B | Test Normal | 82/168 | 5,305 → 5,163 | 2.68% |
| Qwen3.5-9B | Test Challenge | 130/417 | 14,246 → 13,434 | 5.70% |

All 1,284 paired episodes matched on the actor trajectory, native
request log, terminal database bytes and native grade. Across the two
test splits, the caches saved 2,003 of 38,716 actual dispatches (5.17%).
Documentation, pages and details accounted for 127, 773 and 1,103 of
those hits. Each arm made 38,988 logical attempts across the test
splits, including 272 rejected by the per-cell limit.

A native check of repeated documentation search verified distinct keys
for different pages and enforcement of the cell limit on hits. Two
live Qwen3.5-4B Dev smoke episodes exercised the regular runner and
produced page and detail hits.
Aggregate audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-receipt-doc-cache-20261121.R2B2SSG5/aggregate.json`) ·
Native cache check (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-receipt-doc-cache-20261121.R2B2SSG5/native-doc-cache-smoke.json`) ·
Live smoke results (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-receipt-doc-cache-20261121.R2B2SSG5/native-live/results.json`)

### Pagination receipts with action recovery and read reuse

Use `--mode selective-page-receipts` to run Guided ReAct with pagination
receipts and recovery from replies without a complete Python cell. The
preset reuses previously observed pages, item details, API documentation,
fixed supervisor responses, and confirmed duplicate write rejections.
Every model turn and logical API attempt still counts against the episode
budget. The runner records native API dispatches and cache hits per
response type.

Use `--no-reuse-supervisor-reads --no-reuse-rejected-writes` to recover the
earlier preset defaults. The runner also keeps duplicate rejection reuse
off by default when an experimental write or search scope option is active.
The preset supports offline replay of runs that regenerated at the first
pagination review.
[Matched replay and dispatch counts](appworld-matched-page-review.md#replaying-the-live-runs-with-response-reuse)

Add `--source-review receipts` to also check whether the agent has read
the collections named in the request. The runtime can point to matching
public read endpoints after a competing collection read or before a
commit. [Source review experiments](appworld-source-review.md)

```sh
"$AW_PY" scripts/benchmark_appworld_agent.py --root "$AW_ROOT" --prompt "$AW_PROMPT" \
  --image "$AW_IMAGE" --api-base "$AW_API" --model "$AW_MODEL" --split dev \
  --mode selective-page-receipts --out "$AW_LIVE"
```

The comparison replays the uncached action-recovery trajectories for
Qwen3.5-4B and 9B on the complete official Dev, Test Normal and Test
Challenge splits. Each replay starts from the original state, checks the
model input before reusing a reply, and reruns the native grader. The
audit compares tool outputs, logical requests, final databases and
grades, and reconciles cache hits against dispatches.

| Model | Official split | Tasks passed in each arm | Uncached dispatches | Earlier preset | Current preset |
| --- | --- | ---: | ---: | ---: | ---: |
| Qwen3.5-4B | Dev | 23/57 | 2,533 | 2,141 | 2,006 |
| Qwen3.5-4B | Test Normal | 61/168 | 6,011 | 5,455 | 5,305 |
| Qwen3.5-4B | Test Challenge | 84/417 | 13,294 | 12,784 | 12,112 |
| Qwen3.5-9B | Dev | 28/57 | 3,170 | 3,029 | 2,587 |
| Qwen3.5-9B | Test Normal | 90/168 | 5,409 | 5,197 | 5,116 |
| Qwen3.5-9B | Test Challenge | 138/417 | 14,299 | 13,455 | 13,053 |

The two preset audits use the same archived action-recovery runs. They
each verify 1,284 episode pairs with identical actor trajectories,
logical request logs, final database bytes, and native grades. Across
the complete test splits, the current preset cuts native dispatches
from 39,013 to 35,586 (8.78%) and records 39,285 logical attempts. The
earlier preset used 36,891 dispatches. Fixed supervisor responses and
confirmed duplicate rejections account for the additional 1,305 saved
dispatches.
Current audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-selective-default-20261121.UPhUNsPl/aggregate.json`) ·
Earlier audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-selective-page-receipts-20261121.4NMyMw3D/aggregate.json`) ·
[Action recovery](appworld-empty-actions.md) ·
Frozen replay launcher (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-selective-default-20261121.UPhUNsPl/run.sh`)

A fresh Qwen3.5-4B run with the earlier preset scored all 57 official
Dev tasks, passed 21, and used 132 cached responses. An earlier fresh run
with the same model and budgets and with the caches disabled passed 24.
For each of the 55 episodes with a different trajectory, the first
difference was a different model reply to the same input. This included
all nine episodes with a different grade. The paired task difference
was −5.26 percentage points, with a 95% scenario interval of
[−15.79, 5.26].
Fresh Dev audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-selective-page-receipts-20261121.4NMyMw3D/qwen3.5-4b/dev/live-audit.json`)

### Reusing empty pages after a short page

The runtime can serve an empty page after a successful short page from
the same endpoint, credentials, path, filters and page size. It applies
this rule within a Python cell and clears the short-page record on any
request that can change state. The nine supported AppWorld 0.1.3.post1
endpoints slice a complete collection and serialize every row of the
slice. Reused responses still consume the native cell and episode budgets.
Add `--reuse-empty-page-tails` to the `selective-pages` command to enable
this optimization on the pinned AppWorld engine.

Evaluate this change on the same archived Qwen actor trajectories as the
detail reuse study. Keep page and detail reuse enabled in both arms. Use
`appworld_agent_replay.py --observed-details ... --empty-page-tails` to
reexecute the official tasks from their initial states. Require matching
actor observations, tool receipts, native request logs, model usage,
and native grades. Compare native dispatches against the archived
page-and-detail replay. Use Dev for diagnosis and report Test Normal
and Test Challenge in aggregate.

The observations, request logs and native grades matched on all 642
official tasks. The test splits saved 35 of 19,007 native dispatches
(0.18%) over page and detail reuse, with the same 20,879 logical API
attempts. A separate native Dev check exercised the per-cell limit,
query and credential changes, and invalidation after a write.

| Official split | Tasks passed in both arms | Native dispatches, before → after |
| --- | ---: | ---: |
| Dev | 42/57 | 2,854 → 2,816 |
| Test Normal | 130/168 | 4,595 → 4,564 |
| Test Challenge | 228/417 | 14,412 → 14,408 |

Aggregate audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/empty-page-tails.GxmA4V2l/aggregate.json`) · Native Dev check (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/empty-page-native-smoke.cQQeQw3t/smoke.json`)

### Reusing a pagination review

Add `--reuse-page-review` to the same runner command. The agent can use
the earlier write review when it proposes an argument-free
`complete_task()` and the current page gaps are identical to those shown
before the write. The runtime requires at least one documented application
write after the review, successful results for those writes, and no new
read of the affected query scopes. It records a reused review in the
execution trace. A submission carrying an answer keeps its own review.

The replay uses the archived Qwen3.5-27B `selective-pages` runs with
empty-action recovery as the control. The treatment reuses a model reply
only when the complete prompt matches. Every task starts from the
official initial state and receives a fresh native grade.

| Official split | Tasks passed in both arms | Reviews skipped | Model calls, control → reuse | API attempts, control → reuse |
| --- | ---: | ---: | ---: | ---: |
| Dev | 42/57 | 2 | 771 → 769 | 3,023 → 3,023 |
| Test Normal | 130/168 | 54 | 2,403 → 2,339 | 4,932 → 4,919 |
| Test Challenge | 228/417 | 85 | 8,046 → 7,961 | 15,947 → 15,947 |

All 642 task pass flags match. In 140 of 141 skips, the control repeated
the same terminal cell after review. In one Normal episode, the earlier
submission passed one additional native assertion while the task
remained incomplete. The two test splits use 149 fewer model calls
and 2,069,490 fewer input tokens. The replay requires no fresh model
generations. The totals count all replayed model turns.

Dev audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-review-reuse-20261120.mWaSbW/dev-audit.json`) ·
Test Normal audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-review-reuse-20261120.mWaSbW/test_normal-audit.json`) ·
Test Challenge audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-review-reuse-20261120.mWaSbW/test_challenge-audit.json`)
