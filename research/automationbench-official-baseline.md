# AutomationBench official agent with EGAB

Protocol and implementation frozen on 2026-11-23 for all 600 public
v1.0.6 tasks. [Research decision](decisions/0013-add-egab-to-an-existing-baseline.md)

The baseline is Zapier's published API agent, instantiated as
`AutomationBenchEnv(toolset="api", max_turns=50)` and called through the
Verifiers 0.2.1 rollout using Zapier's Chat Completions client. Both runs
use the official task cases, native API functions, stopping conditions
and final state assertions. Tasks are keyed by domain and ID because a
numeric ID can occur in more than one domain. The upstream commit is
`4a8e1061254004d9dac807054eed33fad7d1ff14`.
[Official API runner](https://github.com/zapier/AutomationBench/blob/main/automationbench/scripts/eval.py)

The second run attaches EGAB to the official tool interface. The tool
adapter gives `api_fetch` responses evidence IDs, stores the full results,
and adds `evidence_read` to retrieve details. On eligible rejections
it finds candidate routes in the public API catalog. For eligible writes
it can read the exact target before the actor decides whether to issue the
write again. A short system instruction explains those tool results. The
actor still uses the official `api_search` and simulator dispatch. The
controller receives the proposed tool call, the public API catalog and
the episode's actual responses. Native assertions are evaluated by the
benchmark after the rollout.
Frozen 4B tool adapter and runner (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-official-baseline-20261123/frozen/scripts/benchmark_automationbench_baseline.py`)

Both runs use Qwen3.5-4B BF16 at revision
`851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` on physical GPU 0. Sampling
uses temperature zero, seed 42, disabled thinking, 768 generated tokens
per turn and a 65,536-token service context. The common cap is 50 model
turns. The official Agent has no separate cap on tool calls. The EGAB
controller stops initiating extra checks after its internal limit of 100
recorded tool events, subject to its other trigger conditions. The
reported tool cost counts processed actor calls plus automatic searches
and target reads. Verifiers token totals include the final model turn.
The primary outcome is strict native task completion. Report the paired
difference over tasks, mean partial credit, and model and tool cost.

## Integration check

The official baseline passed 3/7 and the official baseline with EGAB
passed 6/7 on seven tasks from the unscored Simple practice set. Native
rescoring reproduced all 14 terminal grades. EGAB rescued three tasks
and both runs agreed on the other four.
Integration check (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-official-baseline-20261123/smoke-v2/results.json`)

In `simple-3112`, the baseline received 29 repeated 404 responses when
creating the Jira issue. EGAB used the error to resurface the relevant
public endpoint at E12. The Agent used that route at E13 and the final
state passed. In `simple-3012`, both completed the task and EGAB used
three more tool events to hold the write, read the target, and confirm the
update. The comparison measures the combined effect of the adapter,
including its instructions, evidence retrieval and tool feedback.
Jira trajectory (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-official-baseline-20261123/smoke-v2/baseline-egab/simple-3112.json.gz`)
· Target check trajectory (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-official-baseline-20261123/smoke-v2/baseline-egab/simple-3012.json.gz`)

The public suite was available for development of the earlier controller.
This comparison measures the integrated EGAB system on the official
Agent in one environment. The earlier 7/600 and 8/600 scores used a local
rollout loop and are historical results.
[Development results](automationbench-evidence-agent.md)

## Current run and reproduction

The public run started at 11:55 China time on 2026-11-23. The 12:07 CPU
audit verified the manifest contains exactly the 100 original tasks from
each of the six official domains. It independently regraded all 18
trajectories saved at the snapshot, eight baseline and ten baseline with
EGAB, including five complete pairs. The audit reproduced the task
fingerprints, expected prompts and native assertion outcomes with zero
recorded episode errors at that point. All four controller unit tests
passed and the frozen source hashes matched the manifest. The earlier
`smoke/` attempt failed to serialize Verifiers messages. `smoke-v2/` is
the completed run using the same source as the public run.
Public run manifest (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-official-baseline-20261123/public/manifest.json`)
· Progress log (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-official-baseline-20261123/public.log`)

The pair runner writes one compressed trajectory per episode and produces
`public/results.json` after saving and regrading all 1,200 trajectories.
That result gives paired completion rates, partial credit, cost, and the
tasks gained or lost. Resume with the same command and output directory
after the active process exits. It reuses complete artifacts and retries
missing ones. Any failed episode leaves an `.error.txt` next to its output
and must be resolved before reporting full coverage.

Use the pinned AutomationBench checkout and Verifiers 0.2.1. The local
model service uses the Qwen3.5 tool parser `qwen3_coder` with automatic
tool choice on physical GPU 0. Both modes use the same endpoint.
[Model serving configuration](https://huggingface.co/Qwen/Qwen3.5-4B#deploy-with-vllm)

```bash
egab_output=/data/lzh/workspace/outputs/research
egab_run="$egab_output/egab-automationbench-official-baseline-20261123"
egab_upstream="$egab_output/egab-automationbench-preflight-20261122.eW4WMYDi/upstream"
cd "$egab_run/frozen"
sha256sum -c sources.sha256
AUTOMATIONBENCH_STRICT_ASSERTIONS=1 "$egab_upstream/.venv/bin/python" -B \
  -m scripts.benchmark_automationbench_baseline --upstream "$egab_upstream" \
  --out "$egab_run/public" --jobs 36
```

Add `--summarize` after both modes are complete to regrade the saved
terminal states on CPU. The audit
checks the official task fingerprint and prompt for both policies and
recalculates each native assertion from the corresponding terminal state.
Source snapshot (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-official-baseline-20261123/frozen/sources.sha256`)
· Run manifest (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-official-baseline-20261123/public/manifest.json`)
· Run log (local archive: `/data/lzh/workspace/outputs/research/egab-automationbench-official-baseline-20261123/public.log`)
