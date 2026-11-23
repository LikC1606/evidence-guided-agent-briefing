# Recovery after an interrupted AppWorld write

On the complete Dev run with merged page sizes, 17 of 57 episodes stopped
a Python cell at a failed application write before the episode ended.
Seven of the 17 failed their terminal tests. A failed cell can contain
successful writes or repeat a write from an earlier cell. Its traceback
alone does not show which requests returned successfully.

Use the existing merged pagination policy. When a nonterminal cell stops
at a failed documented application write, give feedback in the ordinary
next observation, once per endpoint per episode. Account-management login
and logout, supervisor, and internal endpoints do not trigger it. The
runtime does not retry writes. The actor decides whether to check state,
fix the failure, or continue with other targets within the existing budgets.

Compare three arms on all 57 official Dev tasks: merged pagination alone,
the same policy with general write recovery advice, and the same advice
with structured native receipts. The receipt identifies the interrupted
endpoint and request path and shows which writes in the cell returned
success, with bounded examples of their request paths. A successful
request is not an independent read-back of the intended state. Match the
original AppWorld data, engine, task state, scorer, model, and budgets.
Reexecute cells in native AppWorld, reusing an archived model response
only while the actor input matches its original model input. At a
different continuation, generate live responses. Charge all model turns,
including replayed turns.

Compare task and scenario completion, cross-app completion, recovery
events, model calls, and API attempts. Check that both treatment arms
share the first recovery prefix. An improvement in the advice arm alone
does not establish any additional effect from write receipts. Use the
complete Dev outcome to decide which policy, if any, warrants the larger
test comparison.

## Dev outcome

Both feedback variants reached their first interruption on the same 17
tasks. Against merged pagination, advice rescued zero tasks and lost one;
structured receipts rescued zero and lost two. There were no unscored
episodes. The scenario bootstrap interval for each task completion
difference includes zero.

| Policy | Tasks completed | Scenarios completed | Model calls | API attempts |
| --- | ---: | ---: | ---: | ---: |
| Merged pagination | 42/57 | 12/19 | 773 | 3,015 |
| General recovery advice | 41/57 | 11/19 | 767 | 3,055 |
| Advice with write receipts | 40/57 | 10/19 | 769 | 3,038 |

Keep both variants available for reproducing the Dev comparison. The
`selective-pages` policy uses merged pagination and observed-page reuse.
Native grade and matched-prefix audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-agent-20261119/write-recovery-dev-v1/audit.json`)

## Continuing a batch after a rejected write

The Dev traces contain loops that stop when AppWorld reports an already
downloaded or liked item. The agent needs to keep track of that item's
result and still reach later targets.

The `--write-recovery batch` policy gives the actor a tool when AppWorld
rejects a repeated operation in the same cell or reports that the target
is already in a particular state. The tool executes one documented
application write and returns the native HTTP status and response body.
The actor can store the result for each target and decide whether to
continue. Each write spends the ordinary API budget. The runtime keeps
budget errors visible and applies no automatic retries.

Compare this policy with the original merged pagination run and the two
earlier recovery arms across all 57 official Dev tasks. Use the same
initial states, native evaluator, checkpoint, model and budgets, and
reuse archived model turns only when the prompt matches. Recompute the
first interruption match and report task and scenario success, the
number of affected episodes and the API and model costs.

The complete Dev run passes **42/57** tasks, with the same success flag
as merged pagination on every task. Batch recovery uses **760** model
calls and **2,971** API attempts, compared with **773** and **3,015**
for merged pagination. It remains available through
`--write-recovery batch`. Audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/batch-recovery-v2.ezb0TZeR/audit.json`)
