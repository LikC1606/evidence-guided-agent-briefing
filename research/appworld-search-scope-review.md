# Review the scope of a search before following a page gap

A full page indicates that the same query may return more records. A
text search may also return candidates outside the set the user asked
for. In AppWorld Dev, one Gemma continuation scanned 65 additional
pages and wrote six additional records after applying only the numeric
part of the requested filter. Other Dev tasks required long scans to
complete the requested set.

At the same write or submission checkpoint, the runner binds the
displayed page gaps to successful earlier requests by endpoint, path
and full scope digest. If any of those requests used a nonempty
documented text query, it asks the actor to check that the query and
selection criteria match the requested set. The actor can apply a
documented structured filter or validate exact fields before paging.
The actor can still exhaust a relevant collection when the task
requires it. The binding does not issue any API calls.

## Development comparison

Compare the existing pagination receipt policy against two variants.
`--search-scope-review instruction` adds the scope check. The
`receipts` variant also shows the text query linked to the page gap.
Both use the same trigger. The runtime exposes only the text query
argument from the bound request.

Run both variants on all 57 original AppWorld Dev tasks for each of
Qwen3.5-27B and Gemma 4 31B IT. Use each model's archived pagination
receipt policy as the control. Keep the actor, task state, reference,
review gate, budget and native evaluator matched. Use archived replies
as long as model inputs match and issue new requests after the scope
check changes the input. Verify that every task shares the original
execution up to the intervention.

Report full Dev task and scenario completion, paired changes, API
and model cost and the number of triggered tasks. Treat the observed
broad search as a mechanism diagnostic. Keep the variants optional
unless the full development comparison supports a default.

## Results

| Model | Feedback | Tasks passed | Scenarios passed | Model calls | API attempts |
| --- | --- | ---: | ---: | ---: | ---: |
| Qwen3.5-27B | Pagination receipts | 44/57 | 12/19 | 782 | 3,289 |
| Qwen3.5-27B | Add scope instruction | 43/57 | 11/19 | 787 | 3,407 |
| Qwen3.5-27B | Add scope instruction and text query | 44/57 | 12/19 | 789 | 3,445 |
| Gemma 4 31B IT | Pagination receipts | 45/57 | 11/19 | 542 | 4,029 |
| Gemma 4 31B IT | Add scope instruction | 44/57 | 11/19 | 547 | 4,184 |
| Gemma 4 31B IT | Add scope instruction and text query | 43/57 | 11/19 | 547 | 4,177 |

The native logs verify the bound queries in all 342 episodes. The first
eligible review matches across arms for 12 Qwen and 13 Gemma tasks.
The broad Gemma search still reads 65 pages and adds seven items to
the queue in both scope variants. The optional switches are available
for reproducing this comparison. The regular policy uses pagination
receipts without the extra scope prompt.

[Full Dev audit](../paper/results/appworld-search-scope-review-dev-20261120.json) ·
Frozen run and launch script (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/search-scope-dev.tineTb21/run.sh`)

Audit a model's complete archived comparison:

```sh
"$AW_PY" paper/analysis/appworld_search_scope_results.py --data "$AW_ROOT/data" \
  --control "$AW_RECEIPT_CONTROL" --instruction "$AW_SCOPE_INSTRUCTION" \
  --receipts "$AW_SCOPE_RECEIPTS" --driver "$AW_SCOPE_DRIVER" --out "$AW_SCOPE_AUDIT"
```
