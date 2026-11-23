# Read recovery and worked examples on AppWorld Dev

Both comparisons use all 57 original Dev tasks in 19 scenarios, with data
version 0.1.0 and the native 0.1.3.post1 scorer. The actor runs Guided ReAct
with error feedback, repeated-failure compaction and session code. Qwen3.5-2B
also uses native binding for a missing session variable. Each episode has
30 model turns, 1,536 output tokens per turn, 800 API attempts and up to 200
API calls per cell. The runs use seed 42 with thinking disabled.
[Session controls](appworld-error-recovery.md#session-recovery) ·
[Native binding](appworld-error-shape.md#binding-the-missing-session-variable)

## Repeated reads

`--recover-repeated-reads` adds feedback the first time consecutive cells
repeat the same code, one successful read-only GET and identical output.
On a full page the feedback names the next page index. The optional
`--check-repeated-read-successor` reads at most one such page per episode
with the same filters, ordering and page size. The extra attempt uses the
episode budget. A successful read gives the actor the list in
`egab_next_page` and an excerpt of its contents.

Each comparison replays the original model replies through the first
eligible read. Subsequent turns generate live replies when the input
changes. The audit checks that the paired trajectories match through
the trigger and that every instrumented request matches the native log.

| Model and intervention | Tasks triggered | Tasks passed | Identical repeated reads | Input tokens | API attempts |
| --- | ---: | ---: | ---: | ---: | ---: |
| Qwen3.5-2B, add feedback | 9 | 0 → 0 | 227 → 226 | 12,416,781 → 12,433,610 | 1,515 → 1,515 |
| Qwen3.5-2B, add automatic read to feedback | 5 | 0 → 0 | 226 → 226 | 12,433,610 → 12,484,494 | 1,515 → 1,520 |
| Qwen2.5-7B-Instruct, add feedback | 0 | 5 → 5 | 0 → 0 | 5,541,673 → 5,541,673 | 2,700 → 2,700 |

The first reminder changed the next action in one of nine 2B tasks. In
the automatic-read comparison, five calls returned 24 items. The next
cell repeated the original code on all five tasks. Zero tasks used
`egab_next_page`. The 7B check strictly replayed the archived control in
all 57 tasks with zero new model calls. All arms passed zero scenarios.
2B feedback audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-repeated-reads-20261121.sPpU51ET/qwen3.5-2b/dev/audit.json`) ·
2B automatic-read audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-read-successor-20261121.kvEy7L7k/qwen3.5-2b/dev/audit.json`) ·
7B feedback audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-repeated-reads-20261121.sPpU51ET/qwen2.5-7b-instruct/dev/audit.json`)

## Worked examples

All six arms generated every model reply live. The original AppWorld
example uses ten assistant turns. `--compact-react-example` uses five
turns for the same Spotify task and corrects password selection and
token binding in the demonstration. `--omit-react-example` removes the
demonstration and replaces its stale-variable warning with a note that the
live Python session starts empty. All arms use the same real task and
Guided ReAct API index.

| Model | Example | Tasks passed | Tasks submitted | Input tokens | Output tokens | Turns without code | API attempts |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen3.5-2B | Original | 0/57 | 16 | 12,127,504 | 205,724 | 30 | 1,472 |
| Qwen3.5-2B | Compact | 0/57 | 12 | 11,123,171 | 326,181 | 120 | 1,369 |
| Qwen3.5-2B | Omitted | 0/57 | 3 | 13,951,225 | 1,520,266 | 870 | 370 |
| Qwen2.5-7B-Instruct | Original | 2/57 | 43 | 6,051,906 | 236,930 | 1 | 4,287 |
| Qwen2.5-7B-Instruct | Compact | 2/57 | 41 | 7,117,983 | 339,668 | 6 | 3,959 |
| Qwen2.5-7B-Instruct | Omitted | 1/57 | 41 | 7,160,541 | 254,751 | 2 | 2,611 |

Each row covers 57 tasks. A submission means the actor marked the task
complete. The native grader independently checks whether it succeeded.
All six runs completed zero of 19 scenarios. The audit reconciled 342
native grades with the rendered prompts, execution traces and request logs.

On 2B the compact example reduced total input by 8.3%, increased output
by 58.6% and produced 91 more model turns. Removing the example increased
truncated generations from 30 to 844. On 7B the compact example produced
two paired wins and two losses, with 17.6% more total input. Removing the
example produced one paired win and two losses. The 7B original-example
baseline for these comparisons is 2/57. The earlier read-recovery control
passed 5/57 and reused 284 archived replies.
2B compact audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-compact-example-20261121.y7QnFR2j/qwen3.5-2b/compact-audit.json`) ·
2B omission audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-fresh-example-20261121.kJfFpc72/qwen3.5-2b/fresh-omit-audit.json`) ·
7B compact audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-compact-example-20261121.y7QnFR2j/qwen2.5-7b-instruct/compact-audit.json`) ·
7B omission audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-fresh-example-20261121.kJfFpc72/qwen2.5-7b-instruct/fresh-omit-audit.json`)

The compact example changes both length and login code. The 2B compact
and original runs overlapped on the same inference endpoint. These are
single-seed Dev results. The runner exposes these policies as experiment
flags.

## Reproduction

The archived launchers specify the complete split, runner, setting
combinations and checkpoints. Each archive also contains
`frozen.sha256` for the runner, its chat client and the launcher. The
main reproduction guide covers setup for new rollouts.
[AppWorld data, engine and model setup](../paper/acl-appworld/REPRODUCE.md)

| Run | Frozen launcher |
| --- | --- |
| Read feedback | run.sh (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-repeated-reads-20261121.sPpU51ET/run.sh`) |
| Automatic successor read | run.sh (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-read-successor-20261121.kvEy7L7k/run.sh`) |
| Fresh full example | run.sh (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-fresh-example-20261121.kJfFpc72/run.sh`) |
| Compact example | run.sh (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-compact-example-20261121.y7QnFR2j/run.sh`) |
| Omitted example | run.sh (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-omit-example-20261121.Sg4zvlOM/run.sh`) |

The following commands regenerate all seven pairwise audits offline from
the archive. Run them from the repository root with `AW_AUDITS` set
to a fresh output directory. The input paths follow the archived launchers.

```bash
AW_ARCHIVE=/data/lzh/workspace/outputs/research
AW_ROOT="$AW_ARCHIVE/egab-appworld-agent-20261119"
AW_PY="$AW_ROOT/.venv/bin/python"
AW_FEEDBACK="$AW_ARCHIVE/egab-appworld-repeated-reads-20261121.sPpU51ET"
AW_SUCCESSOR="$AW_ARCHIVE/egab-appworld-read-successor-20261121.kvEy7L7k"
AW_FULL="$AW_ARCHIVE/egab-appworld-fresh-example-20261121.kJfFpc72"
AW_COMPACT="$AW_ARCHIVE/egab-appworld-compact-example-20261121.y7QnFR2j"
AW_OMIT="$AW_ARCHIVE/egab-appworld-omit-example-20261121.Sg4zvlOM"
mkdir -p "${AW_AUDITS:?Set AW_AUDITS to an output directory}"

audit_read() {
  "$AW_PY" paper/analysis/appworld_error_recovery_results.py \
    --data "$AW_ROOT/data" --control "$1" --treatment "$2" \
    --driver "$3/frozen/benchmark_appworld_agent.py" --out "$AW_AUDITS/$4.json"
}

audit_read \
  "$AW_ARCHIVE/egab-appworld-native-binding-20261121.Vz3HBpiF/qwen3.5-2b/dev/native" \
  "$AW_FEEDBACK/qwen3.5-2b/dev/read-feedback" "$AW_FEEDBACK" 2b-feedback
audit_read \
  "$AW_ARCHIVE/egab-appworld-session-recovery-20261121.0EWM3rm7/qwen2.5-7b-instruct/dev/code" \
  "$AW_FEEDBACK/qwen2.5-7b-instruct/dev/read-feedback" "$AW_FEEDBACK" 7b-feedback
audit_read "$AW_FEEDBACK/qwen3.5-2b/dev/read-feedback" \
  "$AW_SUCCESSOR/qwen3.5-2b/dev/successor" "$AW_SUCCESSOR" 2b-successor

for model in qwen3.5-2b qwen2.5-7b-instruct; do
  "$AW_PY" paper/analysis/appworld_prompt_ablation_results.py \
    --data "$AW_ROOT/data" --control "$AW_FULL/$model/dev/full" \
    --variant compact --treatment "$AW_COMPACT/$model/dev/compact" \
    --out "$AW_AUDITS/$model-compact.json"
  "$AW_PY" paper/analysis/appworld_prompt_ablation_results.py \
    --data "$AW_ROOT/data" --control "$AW_FULL/$model/dev/full" \
    --variant omit --treatment "$AW_OMIT/$model/dev/short" \
    --out "$AW_AUDITS/$model-omit.json"
done
```

When resuming a run after an inference timeout, supply its frozen driver.
The recovery script reconstructs the selected example, verifies its
effective prompt hash and checks the archived trajectory prefix before
making a new inference request.
[Recovery script](../scripts/resume_appworld_run.py) ·
[Recovery tests](../tests/test_appworld_timeout_recovery.py)
