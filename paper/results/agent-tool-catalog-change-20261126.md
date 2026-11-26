# Tool catalog changes as evidence for a pending request

BFCL Multi-Turn can add previously unavailable tools between user
turns. The same user message asks the actor to try the preceding
request again. EGAB compares the previous and current public tool
lists, names the additions, and invites the actor to check whether
any part of the request still needs attention. The actor can choose
any declared tool or finish. The advisory changes one existing
message and uses zero additional model or tool calls to generate.

We searched both complete 800-task BFCL archives for the native
tool-list update. A checkpoint required the update to be followed by
another decision. We replayed the preceding messages and execution
results, then continued with the advisory and the original tool
list, sampling settings, budgets and scorer. New inference used
Qwen2.5-7B-Instruct on physical GPU 0. The accepted-use metric
counts an execution of a newly exposed tool without a native error
before the next user turn.

| BFCL archive | Matched episodes | Accepted use in the same turn | Native passes across 800 tasks | Wins / losses |
| --- | ---: | ---: | ---: | ---: |
| Earlier configuration | 199 | 114 → 161 | 163 → 165 | 10 / 8 |
| Later configuration | 198 | 111 → 155 | 177 → 185 | 16 / 8 |

The native task scores combine regraded continuations with archived grades for
episodes without a tool catalog update. The two archives contain the same
benchmark tasks. They provide replication across actor configurations.

## Prior receipts and the original request

The catalog note sometimes prompted a repeat of the same tool and arguments
even though the preceding user turn already contained a result. We scanned both
800-task archives and found 25 earlier and 21 later episodes where a newly
listed tool had returned a nonempty structured result in that turn. The
adviser cites the latest such receipt and asks the actor to use it if it still
applies. The actor retains the original tool list and chooses when to retry.

| Archived catalog checkpoint | Matched episodes | Repeated the cited call in the same turn | Tool calls in matched episodes | Native passes in matched episodes |
| --- | ---: | ---: | ---: | ---: |
| Earlier configuration | 25 | 7 → 3 | 312 → 290 | 1 → 1 |
| Later configuration | 21 | 6 → 2 | 222 → 203 | 1 → 2 |

Accepted use of newly listed tools on those episodes went from 13 to 7 and
from 7 to 5. Some accepted calls duplicate results from the preceding turn.
The actor's final outcome and repeat rate therefore provide separate checks
on what the tool-use count means. Substituting the matched prior-receipt
continuations into the catalog results gives 165/800 and 186/800. Each task
had at most one catalog checkpoint.

The BFCL runner exposes the catalog note with `--cite-tool-catalog-change`
and the prior-result citation with `--cite-catalog-prior-results`. Both are
opt-in. The normal runner reproduced the archived advisory at all 397 catalog
checkpoints and all 46 prior-result checkpoints after normalizing earlier
differences in identical-read annotations.

Quoting the entire preceding user request after the catalog note gave 174/800
on the earlier configuration and 182/800 on the later one. The corresponding
catalog-only results were 165/800 and 185/800. We tested related prompt changes
on two other complete benchmarks.

- ToolHop had 28 matching runtime schema changes across 995 tasks. A note
  naming the changed contract and quoting the question held the official
  score at 306/995. Strict final-answer accuracy moved from 279 to 280 of 995.
- AppWorld had 14 matching public API documentation reads across all 57 Dev
  tasks. A note tying the official documentation to the quoted request moved
  task completion from 5/57 to 4/57. API attempts went from 2,700 to 2,580
  with 665 model turns in each configuration.

The quotation variants are archived experiments. The tested transfer results
give no consistent improvement in complete task success.

## User threshold after a tool read

A separate candidate compared values in a successful receipt with
the threshold in the user's current request. A BFCL tire-pressure
receipt could report its default health flag as true while one or
more readings were below the user's threshold for a follow-up
lookup. The advisory cited the number of readings that met the
condition. Of 800 tasks, 23 qualified in the later archive. An
accepted lookup in the same turn increased from 7/23 to 10/23.
The full archive score stayed at 177/800, and tool calls across the
23 tasks went from 253 to 256.

The AppWorld adapter tested a related source suggestion where a
user requested songs above a specific play count. It cited the
native search receipt and the public tool that documents the play
count filter and returned field. Three of 57 original Dev tasks
qualified, all from one scenario. The other 54 reproduced their
complete trajectories and grades. The original task score stayed
at 5/57. Across Dev, API attempts went from 2,700 to 2,401 and model
calls went from 665 to 669. One triggered task improved on native
checks and another lost checks. These threshold variants remain
in the experiment archive.

The two catalog runs and threshold tests are in the local archive
`/data/lzh/workspace/outputs/research/egab-user-conditions-20261126.HsMpOzDN`.
The prior receipt and request quotation runs, replay evaluator and runtime
parity audit are in
`/data/lzh/workspace/outputs/research/egab-pending-request-20261126.9MXsOjJv`.
