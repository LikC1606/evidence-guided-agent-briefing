# AppWorld real-time pagination receipts

With pagination receipts, Qwen3.5-27B completed **128/168** official
Test Normal tasks and **226/417** Test Challenge tasks. The same
pagination instruction alone completed **115/168** and **204/417**.
Both policies hold the same first proposal and see the same
task, code, request counts, and advice about when to continue reading.
The receipt adds each affected query scope, the latest observed pages
and item counts, and the unchecked successor indices.

| Official split | Guided ReAct | Explicit pagination instruction | Instruction with a receipt | Paired task difference, pp [95% scenario interval] |
| --- | ---: | ---: | ---: | ---: |
| Dev | 32/57 | 35/57 | **44/57** | +15.79 [3.51, 31.58] |
| Test Normal | 117/168 | 115/168 | **128/168** | +7.74 [1.79, 14.88] |
| Test Challenge | 203/417 | 204/417 | **226/417** | +5.28 [1.92, 9.11] |

On Normal, the receipt wins 16 tasks and loses three. Scenario
completion rises from 30/56 to 34/56. Among tasks that require multiple
apps, completion rises from 53/90 to 59/90. Both variants first hold a
write in 97 tasks and a submission in 18. The remaining 53 tasks
reproduce Guided ReAct to termination. The receipt uses 2,461 model
calls, 22.10M input tokens, 282,218 generated tokens, and 5,057 API
attempts. The control uses 2,400 calls, 21.17M input tokens, 260,265
generated tokens, and 4,366 API attempts.

On Challenge, the receipt wins 30 tasks and loses eight. Scenario
completion rises from 52/139 to 59/139. For tasks that require multiple
apps, completion rises from 124/261 to 138/261. Both variants first hold
a write in 301 tasks and a submission in 20. The other 96 tasks match
Guided ReAct. The receipt uses 8,070 model calls, 85.51M input tokens,
835,907 generated tokens, and 14,830 API attempts. The control uses
7,918 calls, 81.95M input tokens, 799,346 generated tokens, and 12,943
API attempts. An independent audit checked all 1,251 native grades
and the shared review checkpoint.

The same instruction control on Gemma 4 31B IT completed 99/168 Normal
and 187/417 Challenge tasks. With the receipt these rose to **107/168**
and **196/417**. The paired gains were **+4.76 points [1.19, 9.52]** and
**+2.16 points [0.00, 4.56]**. Gemma made 7.1% more API attempts on
Normal and 21.2% more on Challenge. [Full Gemma results and audits](../../research/appworld-cross-model.md#replication-against-the-explicit-pagination-instruction)

## Effect of the successor index

The scope-history control shows the same query scopes, page sizes, and
observed item counts as the full receipt. It omits the unchecked
successor indices. On the complete Normal split, the instruction,
scope history, and full receipt complete **115, 120, and 128** of 168
tasks. The full receipt wins 13 tasks and loses five against scope
history, for **+4.76 points** with a 95% scenario interval of
**[−0.60, 11.31]**. Scenario completion rises from 30/56 to 34/56.
Cross-app completion rises from 56/90 to 59/90. Model calls are
2,426 with scope history and 2,461 with the full receipt. API attempts
are 4,679 and 5,057. All 672 grades and the shared first checkpoints
passed audit. Normal aggregate (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/pagination-prompt/heldout-history.lNHDjjrO/test_normal-audit.json`)

On the complete Challenge split, the instruction, scope history, and
full receipt complete **204, 213, and 226** of 417 tasks. Adding scope
history to the instruction gains **+2.16 points** with a 95% scenario
interval of **[0.24, 4.32]**. Adding successor indices to scope history
wins 21 tasks and loses eight, for **+3.12 points [0.48, 6.24]**.
Scenario completion rises from 54/139 to 59/139 and cross-app
completion rises from 126/261 to 138/261. The history and receipt arms
use 8,003 and 8,070 model calls and 12,838 and 14,830 API attempts.
All 1,668 grades and shared first checkpoints passed audit.
Challenge aggregate (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/pagination-prompt/heldout-history.lNHDjjrO/test_challenge-audit.json`)

On Dev the full receipt completes **44/57** against **37/57** with
scope history. This is seven wins and zero losses, or **+12.28 points**
[3.51, 24.56]. The scope history arm was collected with six concurrent
workers. The full receipt and instruction arms used 24. All three
selective arms on Normal use 24.

In 25 Dev tasks with a shared checkpoint, the treatment would list 68
unchecked successor pages. Before their next write attempt or submission,
the instruction, scope history, and full receipt actors read at least
one exact successor in **1/25, 5/25, and 11/25** tasks. The match
requires the same endpoint, path, request scope, page index, and
effective page size. Allowing a different page size that covers the
same positions under stable ordering gives **5/25, 12/25, and 17/25**.
Across the seven tasks won by the full receipt over scope history, four
gain positional coverage, two have it in both variants, and one has it
in neither.

In the separate Gemma 4 31B IT Dev comparison, Guided ReAct, selective
counts and receipts complete **45/57, 45/57 and 44/57**. The review
triggers on 16 of 57 tasks. The counts and receipt actors read a listed
successor before action in one and three of those 16 tasks, respectively.
This comparison uses the counts review from the earlier study.

The independent Qwen verifier with the same pagination instruction
completes **29/57** Dev tasks with counts and **34/57** with receipts.
The paired change is +8.77 points [0.00, 19.30] with six wins and one
loss. Scenario completion decreases from seven to six of 19. Combined
model calls increase from 863 to 1,000 and API attempts from 3,012 to
3,230. [Independent review protocol and audit](../../research/appworld-independent-review.md)

[Protocol](../../research/appworld-pagination-prompt.md) ·
[Audit implementation](../analysis/appworld_cross_model_results.py) ·
[Reproduction guide](../acl-appworld/REPRODUCE.md) ·
[Earlier counts control on both test splits](appworld-agent-selective-test-20261119.md)
