# AppWorld replication across model families

Protocol fixed on 2026-11-20 before the Gemma rollouts. Does providing
the location of an unchecked page at a fixed review trigger improve
native goal completion with a second model family?

Repeat the comparison in the [frozen selective review protocol](appworld-selective-eval.md).
Use the unchanged AppWorld 0.1.0 data and 0.1.3.post1 evaluator. Run the
three arms on the 57 official Dev tasks to verify the serving and
evaluation setup. Evaluate the held-out splits using all 168 Test Normal
and 417 Test Challenge tasks even if the estimated differences on Dev
are small or negative. Use Dev failures to diagnose infrastructure.

The new backbone is Gemma 4 31B IT in BF16. Use vLLM 0.25.0 with the
same 32,768-token context and prefix caching as in the Qwen experiment.
Use the original guided prompt and actor budgets from the selective test
comparison, with thinking disabled and temperature zero. Use the same
seed 42 and freeze the prompt, driver, engine image, split and model files.
ReAct generates all its actions with Gemma. The other two arms replay
only its verified common prefix on each task, with its costs included.

| Run directory | Policy |
| --- | --- |
| `guided` | Guided ReAct with the public API index and completion guidance |
| `selective-status` | Same selective trigger as below with counts and status |
| `selective-pagination` | Counts and status with concrete page-gap receipts |

The primary comparison is selective pagination versus selective counts
in each complete test split. Compare with Guided ReAct for total policy
effect. Report native task and scenario goal completion, cross-app task
goal completion using native labels, paired scenario bootstrap intervals,
and model and API cost. Keep every task in the denominator and audit all
grades and matched prefixes. Use the archived BF16 Qwen3.5-27B run for
the comparison across model families. Analyze the two backbones separately
and report differences in sign and magnitude. The scenario intervals
describe variation across tasks under a fixed model and seed.

## Test Normal result

Gemma 4 31B IT completed **102/168** tasks with Guided ReAct,
**100/168** with selective counts, and **105/168** with selective
pagination receipts. Against counts, adding receipts yielded six wins
and one loss, or **+2.98 points** with a 95% scenario interval of
**[0.00, 5.95]**. Scenario completion was 25/56 with counts and
27/56 with receipts. On the 90 cross-app tasks, the counts and receipt
arms completed 40 and 44 tasks, respectively.

The audit verified all 504 native grades and the 96 matched first
checkpoints. Model calls were 1,803 with counts and 1,805 with receipts.
API attempts were 5,216 and 5,318.
Normal audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/gemma/heldout-continuation.Cq7dfk/test_normal-audit.json`) ·
Frozen campaign (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/gemma/heldout-continuation.Cq7dfk/run.sh`)

## Test Challenge result

Guided ReAct completed **184/417** tasks, selective counts **191/417**,
and selective receipts **193/417**. Adding receipts to counts yielded
11 wins and nine losses, or **+0.48 percentage points** (95% scenario
interval **[−1.92, 2.88]**). Scenario completion moved from 44 to 45
of 139. Both selective policies completed 117 of the 261 cross-app tasks.
The receipt arm used 98 more model calls (5,643 to 5,741) and 2,512
more API attempts (14,770 to 17,282). The audit checked all 1,251 native
grades and 312 matched first checkpoints.

With Gemma the gain over counts was smaller on both official test
splits than with Qwen3.5-27B, whose matched comparison gained 10.12
points on Normal and 6.24 on Challenge. Gemma Challenge's interval
includes zero.
Challenge audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/gemma/heldout-replicas.XqhhEZ/test_challenge/test_challenge-audit.json`)

## Challenge serving schedule

Challenge started on one H200. We added a second replica using the same
checkpoint, vLLM image, and model settings while the Guided ReAct arm
was in progress. At the switch, 140 Guided ReAct episodes had native
grades and 20 more had recorded trajectories. Already started tasks
stayed on the original replica. Each task's three arms shared its
assigned replica. The continuation runner reuses archived grades and
checks saved world observations and tool receipts before it asks for
new model responses. The official split, policies, and budgets are
the same as in the registered comparison.

On one Challenge episode the server rejected a Guided ReAct request
above the context limit. Recovery verified the 26 completed turns
against the saved trajectory and continued on the assigned replica.
At a rejected request, it dropped the oldest action and observation
pairs until the input fit with the same output allowance. It kept the
initial task and latest observation.

[Continuation runner](../scripts/continue_appworld_replica_run.py)

## Replication against the explicit pagination instruction

Follow-up protocol fixed on 2026-11-20 for the contrast in
[the main pagination experiment](appworld-pagination-prompt.md).
Both Gemma arms pause before a pending write or submission at the same
trigger and receive the same explicit pagination instruction. The
`commit-page-check-receipt` arm also sees the page-gap receipts. Both
arms replay the archived and audited Gemma Guided ReAct run for the
split. The archived count-versus-receipt comparison keeps its own
reported results. Both arms here use the current runner's shared
context-limit handling.

Verify coverage, native scores, matched checkpoints, prompts, and cost
accounting on all 57 official Dev tasks. After these checks, keep the
same configurations for the 168 Test Normal and 417 Test Challenge
tasks. Each pair of continuations shares an inference replica. Use
the same Gemma BF16 checkpoint, engine version, prompt, seed 42, and
episode budgets as above. With two identical replicas, assign pairs
deterministically before any inference and use up to 16 workers per
replica. Retain the assigned replica when resuming a partial rollout.

Report the paired task and scenario completion, scenario-resampled
intervals, cross-app completion and full model and API costs on each
official split. Use Dev for per-trajectory analysis and the test splits
for final aggregate evaluation. The estimate is for supplying the
complete receipt given the explicit instruction. The comparison of
successor indices against scope history remains measured with Qwen.

The full Dev audit verified 171 native grades and 16 shared first
checkpoints. The instruction and receipt arms completed 46 and 45 of
57 tasks, respectively. The difference was −1.75 points (95% scenario
interval [−5.26, 0.00]). Before the next write or submission, one task
in the instruction arm and three in the receipt arm checked a listed
successor. API attempts rose from 3,960 to 4,029.
Dev audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/gemma/page-instruction.CkadDYJo/dev-audit.json`)

On Test Normal, instruction alone completed **99/168** tasks and
the full receipt completed **107/168** (eight paired wins and zero
losses, **+4.76 points**, 95% scenario interval **[1.19, 9.52]**).
Scenario completion rose from 24 to 27 of 56. On the 90 cross-app
tasks, completion rose from 39 to 46. The arms shared 96 first review
checkpoints and used 1,797 and 1,810 model calls and 5,207 and 5,576
API attempts. The audit checked all 504 native grades.
Normal audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/gemma/page-instruction.CkadDYJo/test_normal-audit.json`)

On Test Challenge, Guided ReAct completed **184/417**, instruction alone
completed **187/417**, and the instruction with receipts completed
**196/417**. Relative to instruction alone, the receipt won 14 tasks
and lost five, for **+2.16 points** (95% scenario interval **[0.00, 4.56]**).
Scenario completion rose from 43 to 44 of 139 and cross-app completion
from 114 to 120 of 261. The matched first review occurred before a write
in 203 tasks and before submission in 109. The other 105 tasks shared
their full Guided ReAct trajectories. Model calls rose from 5,683 to
5,743 and API attempts from 15,301 to 18,550 (+21.2%). The audit checked
all 1,251 native grades. The two test splits thus show gains of 4.76 and
2.16 points. The Challenge interval reaches zero.
Challenge audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/gemma/page-instruction.CkadDYJo/test_challenge-audit.json`)

The instruction comparison used an estimated 5.49 H200 hours for its
new continuations across all three splits. The estimate sums the elapsed
time through the last scored continuation on each replica. It includes
world execution and waiting for model replies. The earlier counts
comparison accounts for the original Guided ReAct run.
