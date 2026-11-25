# Receipt feedback from the same executed state

AutomationBench was the weakest complete evaluation for the 7B actor,
with 0 of 600 tasks completed and 1.4011% mean native partial credit.
We screened all 600 original archived trajectories for three evidence
patterns. We reran the selected tasks from their native initial states
until the first qualifying tool response or normal termination. At a
live trigger, both continuations started after the same executed tool
batch, with separately copied simulator state. One continuation saw a
short note appended to the original receipt. They used the official API,
rubric and original turn limit. All inference used Qwen2.5-7B-Instruct
on physical GPU 0.

| Note | Eligible in archive | Live pairs | Strict passes, control → EGAB | Mean native partial credit |
| --- | ---: | ---: | ---: | ---: |
| Write receipt explicitly returns an empty requested field | 11/600 | 4 | 0 → 0 | 0% → 0% |
| A required field appears elsewhere in the rejected request | 9/600 | 6 | 0 → 0 | 0% → 0% |
| Three different queries return the same candidate set | 20/600 | 8 | 0 → 0 | 2.5% → 0% |

The paired rows use only live triggers. The other selected reexecutions
terminated without a trigger. A separate audit checked the prompt at
each split, regraded 58 distinct saved terminal records under the
native rubric, and verified zero adviser initiated searches or reads.
The control is the original actor at the live checkpoint. The complete
archived baseline supplies the denominator for coverage.

The placement note names the missing field and the one other location
where the request already supplied it. Here the API reported a missing
query parameter even though it was present in the URL. The public
tool interface declares a separate JSON argument for query parameters.
On the next turn the original actor used that argument in 3 of 6 pairs,
preserved the same value in 2, and obtained an accepted result in 2.
With feedback the corresponding counts were 6, 6 and 4. Nonempty
record results went from 2 to 3. Workflows still failed after the
recovered call. In one pair, the query returned records and the actor
finished without performing the requested scoring and routing.
[Shared placement logic](../../scripts/argument_placement_feedback.py)

In the independent ToolHop archive, screening all 995 trajectories
found one case meeting the transfer criteria. The rejected argument and
the required replacement described the same role in the public schemas.
The value had appeared in an earlier receipt. The note caused the
actor to retain the observed value under the documented key on its next
attempt at that tool. Another unsupported argument still caused that
attempt to fail. Both continuations eventually called the tool and
received an unresolved time zone. The native and final answer scores
were zero for both.

The write comparison only considers fields explicitly present and
empty in an accepted response. Omitted fields and nonempty transformed
values are outside its trigger. A previous whole suite regrade used
11 fresh adviser episodes selected from the archive, of which 5
received the note, and 589 unchanged archived episodes. The strict
score stayed at 0/600 and mean native partial credit stayed at 1.4011%.
The live checkpoint comparison above gives the separate matched result.
[Shared write receipt logic](../../scripts/effect_feedback.py)

Retrieval feedback shortened the mean continuation trajectory from
24.0 to 16.6 total model turns across its 8 matched episodes. One
control earned a partial score and the advised continuation earned
zero. The note remains an experiment option.
[Shared retrieval logic](../../scripts/retrieval_feedback.py)

The local archives under `/data/lzh/workspace/outputs/research/` contain
the source manifests, trajectories and results. The same-state driver
is [benchmark_automationbench_fork.py](../../scripts/benchmark_automationbench_fork.py).

| Archive | Evidence |
| --- | --- |
| `egab-effect-feedback-20261125.XhnzPtFB` | `complete-suite-results.json` |
| `egab-effect-fork-20261125.BJ37gS` | `results.json`, paired trajectories |
| `egab-argument-placement-fork-20261125.3JIqKE` | `results.json`, paired trajectories |
| `egab-retrieval-fork-20261125.z4dPAS` | `results.json`, paired trajectories |
| `egab-placement-transfer-20261125.CfswMI` | `results.json`, `pairs.json`, `evaluate.py` |
| `egab-receipt-fork-audit-20261125.kdw4VH` | `audit.json`, `audit.py` |
