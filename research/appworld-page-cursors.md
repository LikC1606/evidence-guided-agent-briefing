# Query cursors for selective AppWorld review

The [selective policy](appworld-selective-eval.md) reports the endpoint,
scope digest, and unchecked page indices. The actor still has to recover
the original query parameters to use that evidence. A cursor binds a
reported scope to a read tool that the actor can call in its Python cell.

The runner offers cursors only for successful documented paginated list
reads with the original endpoint, path, scalar arguments, authentication,
and page size. The actor may leave a cursor unused. Calling
`egab_read_pages(cursor, max_pages=8)` returns the contiguous list from
page zero. It reuses pages already observed since the last invalidation
and requests missing pages through the native API within the usual
episode and cell budgets. A short page confirms exhaustion for that
query. A capped read returns a partial list and next page, and an API
failure remains an error. A subsequent call can resume from observed
pages. Writes and stateful or opaque reads invalidate stored pages.
Only cursors from the latest review are callable.

Compare `--mode commit-pagination --review-on-page-gap` with the same
policy plus `--page-cursors`. Keep transparent response caching
disabled in both policies to isolate the new tool. Match the AppWorld
engine, official task state, guided ReAct prefix, model, prompts up to
the first checkpoint, and turn and API budgets. Replay the shared prefix
and use the model for the continuation. Include every official task in
the split, including those without a checkpoint. Compare task and
scenario goal completion and costs. Report offered cursors, usage,
complete and partial reads, and native API attempts inside the tool.
Use Dev results for mechanism development.

The follow-up comparison enables `--merge-page-sizes` with cursors and
transparent response caching disabled. A wider, explicitly paginated
read can discharge a pending successor if its observed offset range
covers that successor or reaches the end of the collection within it.
The scope and state epoch must match the full page that created the
gap. A write or a read that can change state advances the epoch. The
new gate can reach a different first checkpoint; audit each arm against
the same guided ReAct reference.

The complete Dev run selects the merged policy for evaluation on all 168
Test Normal and 417 Test Challenge tasks. Freeze the policy before this
comparison. Use the archived guided and selective-pagination runs.
`--model-replay` may reuse a selective-pagination output only while the
full model input at each turn matches that trajectory. At the first
input difference, use the live Qwen3.5-27B model for the remaining
continuation after the guided prefix. Reexecute every Python cell in the
official environment and grade every task separately. Count all model
turns, including replayed ones. Separately count calls made to the live
model. Report only aggregate held-out scores and costs.
