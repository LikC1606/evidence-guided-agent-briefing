# AppWorld selective pages: merged coverage and page reuse

The `selective-pages` policy runs Guided ReAct with selective pagination
review, merged page sizes, and exact reuse of previously read pages. It
recognizes when a wider read already covered a suspected gap. Repeated
page requests can use the earlier response within the same state epoch.
A cache hit counts against both the episode and per-cell request limits.

| Official split | Tasks completed | Logical API attempts | Native dispatches before reuse | Native dispatches with reuse | Saved |
| --- | ---: | ---: | ---: | ---: | ---: |
| Dev | 42/57 | 3,015 | 3,015 | 2,960 | 55 (1.82%) |
| Test Normal | 130/168 | 4,983 | 4,982 | 4,867 | 115 (2.31%) |
| Test Challenge | 228/417 | 15,947 | 15,824 | 15,499 | 325 (2.05%) |
| Both test splits | 358/585 | 20,930 | 20,806 | 20,366 | 440 (2.11%) |

All 642 tasks were executed from the official initial state and graded
by the native evaluator. The fixed replay starts from the archived
merged-pagination run without reuse. It checks each reconstructed model
input before reusing the matching Qwen3.5-27B output. Actor observations,
review decisions, API receipts, logical native request logs, and per-task
grade counts matched in every episode. The savings measure runtime
dispatches on those trajectories. A separate live CLI smoke run on the
first official Dev task passed the native evaluator.

Across both test splits, the combined policy uses 13 fewer model turns
and 439 fewer native dispatches than the original selective policy with
unmerged page sizes and no cache. Compared with that policy using only
the cache, the combined policy uses 13 fewer model turns and 10 more
dispatches. These comparisons use the same per-task success flags. The
[earlier held-out study](appworld-agent-selective-test-20261119.md)
reports the effect of selective pagination review on task completion.
Write recovery advice and receipts were tested separately on Dev, where
neither recovered a task that failed under merged pagination.

[Run and replay commands](../../research/appworld-selective-pages.md) |
[Selective pages runner](../../scripts/benchmark_appworld_agent.py) |
[Write recovery audit](../../research/appworld-write-recovery.md) |
Run archive (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-agent-20261119/selective-pages-composed-v1`)
