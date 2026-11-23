# Recomputing AppWorld action arguments after an additional read

The pagination receipt identifies a bound query with an unchecked successor.
The existing actor has to decide whether that query matters and then revise
the argument or answer. ACCORD already uses a second model and read-only
probes to verify pending actions. BlackSwan formulates specific failure
conditions and tests them against observed state. BlackSwan's reproduction
of ACCORD also includes a worked example that exhausts pages and recounts
the result before submission. The experiment below isolates the value of a
runtime recomputation of a fixed actor expression given identical evidence.
[ACCORD](https://arxiv.org/html/2606.16432v1#S3.SS1) ·
[BlackSwan](https://arxiv.org/html/2611.02950v1#S3.SS2)

## Traces with a visible dependency on an incomplete query

A static diagnostic followed material write arguments and submitted answers
back through the actor's Python cells. A visible dependency requires a
successful native list GET whose endpoint, path, filters and page size match
a reported gap. The stronger criterion also requires a retained list in the
current state and a dependency through that list within the pending cell.
These counts describe recognized code paths. They include branches that may
ignore the new rows. A constant in a cell may have come from a previous
model observation, which the code cannot trace.

| Qwen3.5 | Complete Dev tasks | Held proposals | Visible dependency | Direct path in held cell | Literal arguments |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4B | 57 | 56 | 4 | 2 | 24 |
| 9B | 57 | 40 | 6 | 3 | 14 |
| 27B | 57 | 40 | 7 | 1 | 9 |

The same classifier and categories were applied to both complete official
test splits. This analysis uses saved native trajectories and grades.

| Official test split | Grades across 3 models | Held proposals | Material proposals | Visible dependency | Direct path in held cell |
| --- | ---: | ---: | ---: | ---: | ---: |
| Normal | 504 | 540 | 324 | 28 | 11 |
| Challenge | 1,251 | 1,453 | 869 | 81 | 30 |

Across both splits, only 41 of 1,193 material proposals expose a direct
dependency on a retained list with a reported gap. The 890 proposals with
literal arguments offer no such code path. The diagnostic helps decide how
much of the original agent could benefit from substituting a list and replaying
its pending cell.
[Audit script](../paper/analysis/appworld_action_dependency.py) ·
Dev totals (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-action-dependency-20261122.AFa2tGYb/dependency.json`) ·
Normal totals (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-action-dependency-test-20261122.aufcmQqf/test_normal.json`) ·
Challenge totals (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-action-dependency-test-20261122.aufcmQqf/test_challenge.json`)

## Fixed expression over the same bound query

At a hold with a material write or answer, the planner sees the pending Python
cell, original request, and current query cursors with their filters and sample
records. It can specify a read-only expression on rows or skip the check. The
runtime evaluates the expression on the observed prefix, fetches one successor
using the original query, and evaluates the same expression on the extended
prefix. A projection must evaluate on the old rows before any new read. An
output change describes the proposed expression and the records read. The
actor still chooses its final next cell. Complete task success is determined by
the official AppWorld evaluator.

Both arms use Qwen3.5-4B BF16, seed 42, temperature zero, 30 total model
calls, 1,536 output tokens per call, and the same 800 API attempt budget.
AppWorld uses the original 57 tasks and 19 scenarios from Dev. Both arms
start from the same native state and replay the same initial history.
Both receive the actual successor in the Python session. The effect arm
additionally sees the before and after values only when they differ. It
replays the evidence arm while the model input matches, including the cell
that reads the successor, then generates a fresh continuation after the
first displayed difference. All live requests used physical GPU 0.

Optional preview tools saw zero calls in two Dev runs with different
instructions. Restricting the next cell to a preview or a bare skip caused
37 skips and no calls. A separate short planning request with real query
filters and sample records supplied 33 plan turns and attempted a preview
in each. Across the evidence arm, including actor retries, 13 requests
successfully read a successor. Five of the 13 changed the expression result.
Optional tool (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-action-preview-20261122.axD6RiMF/audit.json`) ·
Tool as first option (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-action-preview-primary-20261122.0eaJmQNd/audit.json`) ·
Constrained next action (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-action-preview-structured-20261122.b4DRzPM1/audit.json`)

| AppWorld Dev policy | Tasks passed | Scenarios passed | Model calls | API attempts |
| --- | ---: | ---: | ---: | ---: |
| Pagination receipts | 21/57 | 3/19 | 891 | 2,533 |
| Same planner and one additional page | 23/57 | 4/19 | 993 | 2,541 |
| Additional page and recomputed difference | 22/57 | 4/19 | 990 | 2,492 |
| Independent reviewer with receipts | 21/57 | 5/19 | 1,007 | 2,640 |

The effect arm shares the first pending proposal, probe cell, API receipts
and returned page digest with the evidence arm. Five episodes regenerated
after seeing an effect. Displaying the difference changed one native pass to
a failure and corrected none. The paired task difference is −1.75 percentage
points with a 95% scenario interval of [−5.26, 0.00]. The losing case asked for
the number of unique songs across three collections. The expression only
listed IDs from the song library. The effect arm executed fewer supplementary
collection reads and submitted an answer that passed one of two assertions.
This motivates binding the computation to the complete action dependency
instead of treating a difference in one collection as a revision to the
submitted answer.

The independent reviewer consumed 93 model calls in the same 30-call episode
budget. It checked the same 37 first proposals and could issue read-only
queries, but issued none. Its 21/57 task count reflects this pagination-aware
4B adaptation. An independent reviewer that receives the same newly read
records would give a stronger comparison of what each policy does with
identical evidence.
Matched audit of 228 grades (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-action-preview-planner-20261122.EYSVmdVR/audit-with-verifier.json`) ·
Frozen projection runner and launcher (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-action-preview-planner-20261122.EYSVmdVR`) ·
Frozen independent reviewer (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-matched-verifier-20261122.77cJA7Qk`)

The new experiment supports the runtime's ability to detect changes to its
input expression on a real query. It yields no completion gain from disclosing
those changes. The two test splits above provide an aggregate estimate of
dependency coverage from earlier runs. The new policy has only been evaluated
on Dev.

One candidate for a new study is to have the actor express the computation
before deciding its write arguments. The plan would take bound read results
from several applications as inputs and return the exact API arguments or
submitted answer. The runtime could preserve that plan through additional
reads and compute the final call arguments itself. In the three collection
song task, the inputs would be all three sets of song IDs and the output would
be the size of their union. That computation produces an answer of the
expected type even while its current value is provisional. The existing
results motivate the design. Testing it would require comparing actual
execution against an actor and independent reviewer with the same new
records, and then measuring native completion on both complete test splits.

## Reproduce the comparison

```bash
AW_ARCHIVE=/data/lzh/workspace/outputs/research
AW_PLAN="$AW_ARCHIVE/egab-appworld-action-preview-planner-20261122.EYSVmdVR"
AW_REVIEW="$AW_ARCHIVE/egab-appworld-matched-verifier-20261122.77cJA7Qk"
AW_PY="$AW_ARCHIVE/egab-appworld-agent-20261119/.venv/bin/python"
AW_REPORT=$(mktemp "${TMPDIR:-/data/lzh/default-storage/tmp}/egab-action-preview.XXXXXXXX")
(cd "$AW_PLAN" && sha256sum -c frozen.sha256)
(cd "$AW_REVIEW" && sha256sum -c frozen.sha256)
(cd "$AW_PLAN" && sha256sum -c audit.sha256)
"$AW_PY" -B "$AW_PLAN/frozen/audit/appworld_page_action_preview.py" \
  --run "$AW_PLAN" --paired --verifier "$AW_REVIEW" --out "$AW_REPORT"
cmp "$AW_REPORT" "$AW_PLAN/audit-with-verifier.json"
```
