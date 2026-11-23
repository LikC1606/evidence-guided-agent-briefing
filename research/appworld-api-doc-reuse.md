# Reusing AppWorld API documentation within an episode

Small actors can look up the same API signature many times in a single
episode. `--reuse-api-docs` saves the first HTTP 200 response from a
documented `api_docs` GET and serves that response to later identical
requests in the same AppWorld episode. The cache key includes the route,
scalar arguments and response schema setting. A hit takes the same
place in the agent's observation, native request log and API budget as a
fresh lookup. It avoids one native HTTP dispatch.

The comparison uses the pinned Qwen3.5-2B and Qwen3.5-4B Guided ReAct
runs, including the official ReAct example and the full Dev, Test Normal
and Test Challenge splits. The runner reexecutes the archived model turns
in fresh AppWorld states and stops if the tool observations cause the
actor input to diverge. The audit checks the original task set, native
scores, actor trajectories, request logs and final database bytes. It
recomputes eligible cache hits from the native request logs. Both arms
use AppWorld data 0.1.0, native engine 0.1.3.post1 and the original
episode budgets. [Checkpoint and budget settings](appworld-small-qwen.md)

## Results

Every task has the same model and tool trajectory, native request log,
final database bytes and native score in the two arms. Across the six
model and split pairs this covers 1,284 matched tasks and 2,568 native
grades. The replay reused every archived model turn.

| Checkpoint | Official split | Tasks passed in each arm | Documentation requests | Affected tasks | Native dispatches, control → cache | Reduction |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Qwen3.5-2B | Dev | 0/57 | 281 | 9 | 951 → 722 | 24.08% |
| Qwen3.5-2B | Test Normal | 0/168 | 820 | 30 | 2,586 → 1,877 | 27.42% |
| Qwen3.5-2B | Test Challenge | 0/417 | 2,200 | 75 | 9,621 → 7,765 | 19.29% |
| Qwen3.5-4B | Dev | 11/57 | 135 | 2 | 1,527 → 1,491 | 2.36% |
| Qwen3.5-4B | Test Normal | 46/168 | 364 | 4 | 4,096 → 4,051 | 1.10% |
| Qwen3.5-4B | Test Challenge | 64/417 | 1,111 | 14 | 10,296 → 10,225 | 0.69% |

The 4B Dev run charged 1,528 logical API attempts. One was rejected at
the per-cell limit before dispatch. The reduction uses dispatched
requests as its denominator in each row. Across both test splits, 2B
avoids 2,565 of 12,207 dispatches (21.01%) and 4B avoids 116 of 14,392
dispatches (0.81%). Latency and performance with fresh model generation
require a live comparison.

## Reproduction

The archive preserves the replay launcher, frozen runner and six
audits alongside the per-task traces. Recompute each audit offline
from the repository root with the archived control and replay.
Launcher (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-api-doc-reuse-20261121.gCDskRho/run.sh`) ·
Runner checksums (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-api-doc-reuse-20261121.gCDskRho/frozen.sha256`) ·
[Audit code](../paper/analysis/appworld_api_doc_reuse_results.py)

```bash
AW_ARCHIVE=/data/lzh/workspace/outputs/research
AW_ROOT="$AW_ARCHIVE/egab-appworld-agent-20261119"
AW_GUIDED="$AW_ARCHIVE/egab-appworld-qwen-small-20261120.jug4xb6G"
AW_RUN="$AW_ARCHIVE/egab-appworld-api-doc-reuse-20261121.gCDskRho"
AW_OUT=$(mktemp -d "${TMPDIR:-/data/lzh/default-storage/tmp}/egab-doc-reuse.XXXXXXXX")
(cd "$AW_RUN" && sha256sum -c frozen.sha256)
for AW_MODEL in qwen3.5-2b qwen3.5-4b; do
  for AW_SPLIT in dev test_normal test_challenge; do
    AW_REPORT="$AW_OUT/$AW_MODEL-$AW_SPLIT.json"
    "$AW_ROOT/.venv/bin/python" -B paper/analysis/appworld_api_doc_reuse_results.py \
      --data "$AW_ROOT/data" --control "$AW_GUIDED/$AW_MODEL/$AW_SPLIT/guided" \
      --treatment "$AW_RUN/$AW_MODEL/$AW_SPLIT/reuse" \
      --driver "$AW_RUN/frozen/benchmark_appworld_agent.py" --out "$AW_REPORT"
    cmp "$AW_REPORT" "$AW_RUN/$AW_MODEL/$AW_SPLIT/audit.json" || exit 1
  done
done
```
