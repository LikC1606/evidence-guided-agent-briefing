# Evidence use near the decision limit

At the first completed tool batch with no more than one third of the
decision budget left, EGAB reports the remaining decisions and suggests
using the observations to choose the most consequential outstanding
check. The same note also lets the actor finish if the observations
already support the outcome. The adviser spends no extra model turn or
tool call. The actor chooses its own action.

We scanned every task in the original AppWorld Dev, BFCL Multi-Turn,
ToolHop and SciBench quantitative evaluations. We reused the existing
EGAB controls and regenerated only the eligible continuations. Replay
verified each prefix and preserved each host's tools, budgets and scorer.
New inference used Qwen2.5-7B-Instruct on physical GPU 0.

| Original suite and metric | Continuations / suite | Matched control → feedback | Full suite reconstructed | Paired wins and losses |
| --- | ---: | ---: | ---: | ---: |
| AppWorld Dev task completion | 9/57 | 0 → 0 | 5 → 5 | 0 wins, 0 losses |
| BFCL Multi-Turn task completion | 27/800 | 0 → 0 | 177 → 177 | 0 wins, 0 losses |
| ToolHop native score | 744/995 | 196 → 202 | 312 → 318 | 26 wins, 20 losses |
| ToolHop strict final answer | 744/995 | 184 → 191 | 286 → 293 | 26 wins, 19 losses |
| SciBench native score | 70/578 | 18 → 18 | 178 → 178 | 1 win, 1 loss |
| SciBench explicit correct answer | 70/578 | 17 → 18 | 176 → 177 | 2 wins, 1 loss |

The reconstructed counts retain the untouched trajectories. AppWorld
also reran native grading after replay for all 57 tasks and verified
the results of all 48 untriggered episodes. The ToolHop difference in
strict answers is 0.70 percentage points over the original 995 questions
(two-sided exact paired test, p = 0.371). The matched ToolHop episodes
used 5,807 tool calls after adding the note, down from 5,916 including
the unchanged prefixes. The two hardest suites in this comparison show
the limit of intervening late. All 9 triggered AppWorld and 27 triggered
BFCL continuations still failed. Twenty of those BFCL controls hit the
decision limit.

The standalone Agent exposes the reminder as `--budget-feedback` or
`AgentConfig(budget_feedback=True)`. In addition to the decision
budget used in the benchmark adapters, the standalone runtime can
report its tighter model-call budget. Behavioral tests cover that
integration. The benchmark results describe the decision-budget rule.
The option defaults to off while the completion benefit remains small
and uneven across environments.

Full run archive (local archive: `/data/lzh/workspace/outputs/research/egab-budget-feedback-20261125.ZR3ymK8x`)
· AppWorld audit (local archive: `/data/lzh/workspace/outputs/research/egab-budget-feedback-20261125.ZR3ymK8x/appworld-audit.json`)
· BFCL matched summary (local archive: `/data/lzh/workspace/outputs/research/egab-budget-feedback-20261125.ZR3ymK8x/bfcl-existing/summary.json`)
· ToolHop matched summary (local archive: `/data/lzh/workspace/outputs/research/egab-budget-feedback-20261125.ZR3ymK8x/toolhop-existing/summary.json`)
· SciBench matched summary (local archive: `/data/lzh/workspace/outputs/research/egab-budget-feedback-20261125.ZR3ymK8x/scibench/round5/summary.json`)
