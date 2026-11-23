# Choosing the next read by its effect on the task

The actor can read a relevant record without learning which object to
change, which parameter to use, or what answer to submit. This study
compares policies that select one read in the same state. The core test is
whether ranking reads by predicted differences in the action improves
native completion over direct model choice and ranking by the amount of
information alone.

At the first proposed application write or explicit answer after a
successful application read, the model describes up to five plausible
hypotheses and predicts the observation category under each candidate
GET. The runtime offers at most two successors to previously observed
queries. The model can add up to two documented reads. The frozen test
method compares hypotheses using the intended operation, target set,
arguments and answer. A pair has different effects when it has a shared
known field with different values. The effect score counts only these
pairs among those for which the query predicts different observations.
The information control counts all pairs with different predictions.
Both rankings use the model's direct preference to break ties.

The runtime dispatches only the selected GET and puts its actual answer in
the actor's Python namespace. The actor continues using the real response.
The scorer then evaluates the native world. The hypotheses propose
distinctions and can include errors. Measure actual successful reads and
subsequent action changes separately from the ranking scores.

BlackSwan tests proposed writes through read-only probes on AppWorld.
SURE-Act trains a controller from counterfactual rollouts of available
actions on ToolSandbox. The comparison here fixes the decision to spend
one read and holds the available queries constant while varying the
ranking objective. [BlackSwan, §3.3](https://arxiv.org/html/2611.02950v1#S3.SS3)
· [SURE-Act, §1](https://arxiv.org/html/2610.24194v1#S1)

Bayesian active learning already formalizes test selection that aims to
identify a decision region. Equivalence Class Edge Cutting weighs
cross-class pairs and averages over test outcomes. The score here counts
separated pairs of model-proposed hypotheses with different effects.
The experiment studies whether the model can supply useful candidates
and effect predictions in a native API episode.
[Golovin et al., §3](https://proceedings.neurips.cc/paper_files/paper/2010/file/1e6e0a04d20f50967c64dac2d639a577-Paper.pdf)
· [Javdani et al., §2](https://proceedings.mlr.press/v33/javdani14.pdf)

## Development evidence

The source audit includes both Qwen3.5 checkpoints on all 57 official
Dev tasks from 19 scenarios. It matches the public instruction to
plausible endpoints and counts a source only on a logged 2xx GET.
The endpoint groups are an exploratory coding of the public task and API
documentation. A call can use the wrong scope or miss pages even when the
endpoint is appropriate. A different tool can occasionally supply the
same fact.

| Model | Task passes | Failed episodes with all listed source types read by the end | Failed episodes with those sources read before the first attempted action |
| --- | ---: | ---: | ---: |
| Qwen3.5-4B | 21/57 | 16/36 | 15/36 |
| Qwen3.5-9B | 29/57 | 15/28 | 15/28 |

Of the 19 scenario families, nine apply an action to every qualifying
record, six need an aggregate or ranking, and four need an individual
lookup or sequential interaction. Eight families expose a documented
filter that can narrow at least one relevant read. The user's personal
Spotify library endpoints cannot sort by play count, so a catalog query
with sorting cannot establish a ranking within those libraries by itself.
The two trajectories have 72 and 81 GET attempts without a recorded
status. Those attempts receive an unknown status in the audit.
Source coding, script and per-episode output (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-target-selection-20261122.gv8k3PNU/dev.json`)
· Execution progress audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-dev-progress-20261122.brhjx7ig/result.zh.md`)

## Complete Dev comparisons

The three arms use Qwen3.5-4B and all 57 original tasks. Each arm budgets
the shared slate generation as one model call.

| Variant | Direct choice | General information | Effect ranking | Cases with two or more valid candidates | Different effect-ranked read vs direct |
| --- | ---: | ---: | ---: | ---: | ---: |
| Initial slate | 20/57 | 20/57 | 20/57 | 9 | 0 |
| Keyed predictions and bound login | 20/57 | 20/57 | 20/57 | 7 | 0 |
| Add continuations of observed queries | 22/57 | 22/57 | 22/57 | 7 | 1 |
| Compare concrete effects | 22/57 | 22/57 | 21/57 | 7 | 2 |

The first parser rejected proposals that gave a different number of
predictions and hypotheses. Some accepted reads guessed a session
variable that did not exist. Keying predictions by hypothesis ID and
binding the episode's own login increased the number of episodes with a
successful extra read from 8 to 38. Those two iterations regenerated the
slates and continuations on Dev.
Initial audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-target-selection-20261122.gv8k3PNU/dev-audit.json`) · Keyed-prediction audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-next-read-20261122.cGZ9N1Ke/dev-audit.json`)
· Continued-query audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-next-bound-20261122.epdO0tDD/dev-audit.json`)

The keyed-prediction run tested every valid read from each generated
slate. Fourteen distinct alternative reads were tried in addition to the
direct choices. The best observed continuation for each task would
pass 21/57 tasks, compared with 20/57 for the model's direct choices.
The only recovered task asked for a count across song and album
libraries. The direct policy read one song. Reading an album from the
same checkpoint led to a passing continuation. An empty continuation
page of the album library also led to a pass. The four original
hypotheses predicted different counting results and all carried the
same effect label. This motivated comparing concrete target sets,
arguments and answers in the final implementation.
Exhaustive candidate continuations (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-next-read-20261122.cGZ9N1Ke/dev-exhaustive-audit.json`)

The final version reached a choice point in 50 Dev tasks. It accepted a
read in 40 and two reads in seven. The runtime offered continuation
queries in 35 tasks. The dedicated prediction field was empty in all 35.
The model did propose an exact continuation query as an ordinary
candidate in seven of those tasks. On five of the seven tasks with
multiple valid reads, the best effect score was tied.

Effect ranking changed two reads relative to direct choice, and changed
the first attempted write or submission in one of the two. In that task,
the model preferred checking whether a parent folder existed. Both
rankings instead read a folder that the pending action was about to
create. The API rejected the read with status 422. Both ranking arms saw
the same response and generated separate continuations. The effect arm
failed and the information arm passed. Reusing the effect continuation
for both policies on identical choices brings their Dev completion
difference to zero. The information and effect policies chose different
reads on one task, which both failed.
Final Dev audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-next-effect-20261122.yNZyLHzS/dev-audit.json`)

The final implementation and the full-test comparisons use the
frozen driver and launcher (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-next-effect-20261122.yNZyLHzS/run.sh`).
The held-out protocol (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-next-effect-20261122.yNZyLHzS/held-out.md`) specifies the two original
test splits, matched conditions and scoring.

## Complete held-out comparison

All three policies use Qwen3.5-4B and share the proposed write or
submission, API state, model's candidate slate and per-episode budget.
The experiment replays the archived receipt actor up to the checkpoint.
After selecting a read it continues with the actual response. It reuses
model replies for matching inputs and charges their full budget cost.

| Original split | Direct choice | Information ranking | Effect ranking | Full scenarios passed, each arm | Effect changes vs direct |
| --- | ---: | ---: | ---: | ---: | ---: |
| Test Normal | 57/168 | 57/168 | 57/168 | 12/56 | 1 |
| Test Challenge | 75/417 | 75/417 | 75/417 | 7/139 | 0 |

The audit matched 1,926 saved native grades across all three splits. All
585 test task outcomes match across the three policies, so each paired
test contrast is 0.00 percentage points with a 95% scenario bootstrap
interval of [0.00, 0.00]. The two ranking policies chose the same read
on every test task. The one changed read in Normal did not change the
first subsequent action or outcome. The archive with pagination receipts
passed 56/168 and 79/417 under a different intervention budget.

Only 35 of the 585 test tasks have at least two valid reads, including
24 of the 453 failures under direct choice. The best effect score was
tied on 32 of those 35 tasks. The runtime offered a bound continuation
in 301 test tasks. The model re-proposed one as an ordinary candidate in
39 tasks. None entered through the designated prediction field.

Each arm used 3,195 model calls, 5,403 native API dispatches and 106
probe attempts on Normal. On Challenge each used 9,489 model calls,
12,788 native API dispatches and 264 probe attempts. The Challenge
rollouts reused all direct replies after matching the input, with their
cost counted in every arm. The Normal token totals differ slightly after
the changed read.
Normal audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-next-effect-20261122.yNZyLHzS/test_normal-audit.json`)
· Challenge audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-next-effect-20261122.yNZyLHzS/test_challenge-audit.json`)

## Candidate coverage diagnostics on complete Dev

One additional arm ran all seven nonpreferred reads from the final
slates. It changed four first subsequent actions and passed 21/57.
None of the five failures with an alternative recovered. The best
observed score across direct and alternative continuations stays at
22/57. This result is conditional on the candidate lists and the
sampled actor continuations.
Candidate exhaustion protocol (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-next-effect-20261122.yNZyLHzS/dev-exhaustive.md`)
· Candidate exhaustion audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-next-effect-20261122.yNZyLHzS/dev-final-exhaustive-audit.json`)

A separate arm tries the first runtime-bound successor missing from the
valid model slate. It otherwise uses the model's direct choice. The
actor gets the same feedback and keeps the same budget, including the
cost of producing the original slate. It successfully dispatched all
30 replacement or additional reads and changed the first subsequent
action in nine tasks. Whole-task completion increased from 22/57 to
23/57 (three wins, two losses, +1.75 percentage points, 95% scenario
interval [−5.26, 8.77]). Scenario completion was 3/19 versus 4/19.
Total model calls increased from 985 to 1,041, and native API
dispatches fell from 2,500 to 2,483. The two supplementary arms
added 114 grades to the 1,926 from the three main arms.
Omitted query protocol (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-next-effect-20261122.yNZyLHzS/dev-bound.md`)
· Supplementary audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-next-effect-20261122.yNZyLHzS/dev-supplement-audit.json`)

The first omitted query matches an endpoint in the existing source
coding for 24 of the 30 tasks. The coding comes from public task
instructions and API documentation. It identifies plausible sources at
the endpoint level. The selected page can still use the wrong scope or
omit the needed records.
Endpoint overlap (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-next-effect-20261122.yNZyLHzS/dev-bound-source-overlap.json`)

One recovered task counts unique songs across songs, albums and
playlists. Both arms read the second playlist page. Direct changed
the page size to 20, while the bound query used the original size of
five. The actors later submitted 64 and 81 respectively. The native
evaluator passed only the latter. In a losing task about queueing songs
with high play counts, the bound arm replaced a song search with an
artist search. Both reads succeeded and only the direct arm passed.
These observations describe full continuations from a shared checkpoint.

The full test comparison measures the limited effect of reranking these
model-generated lists. The Dev comparison shows that executing omitted
queries can change outcomes in both directions. A claim that a selector
reliably improves task completion needs a method for identifying which
missing information a query can supply and evidence of a positive net
effect on the full tests.

## Reproduce the audits

The audit reads the saved native grades and requests on CPU. It checks
the original split IDs, shared prefix and candidate slate, native
request logs, and per-task model and API budgets. Results with a shared
query use the same observed continuation in the additional comparison.

```bash
set -euo pipefail
AW_ARCHIVE=/data/lzh/workspace/outputs/research
AW_RUN="$AW_ARCHIVE/egab-appworld-next-effect-20261122.yNZyLHzS"
AW_ROOT="$AW_ARCHIVE/egab-appworld-agent-20261119"
AW_REPORT=$(mktemp -d "$AW_ARCHIVE/egab-appworld-next-read-recompute.XXXXXXXX")
(cd "$AW_RUN" && sha256sum -c frozen.sha256 && sha256sum -c held-out.sha256 \
  && sha256sum -c analysis.sha256 && sha256sum -c dev-exhaustive.sha256 \
  && sha256sum -c dev-bound.sha256)
for AW_SPLIT in dev test_normal test_challenge; do
  "$AW_ROOT/.venv/bin/python" -B "$AW_RUN/analysis/appworld_next_read_results.py" \
    --data "$AW_ROOT/data" --run "$AW_RUN" --split "$AW_SPLIT" \
    --out "$AW_REPORT/$AW_SPLIT-audit.json"
  cmp "$AW_REPORT/$AW_SPLIT-audit.json" "$AW_RUN/$AW_SPLIT-audit.json"
done
"$AW_ROOT/.venv/bin/python" -B "$AW_RUN/analysis/appworld_next_read_results.py" \
  --data "$AW_ROOT/data" --run "$AW_RUN" --split dev --alternatives 1 --bound \
  --out "$AW_REPORT/dev-supplement-audit.json"
cmp "$AW_REPORT/dev-supplement-audit.json" "$AW_RUN/dev-supplement-audit.json"
```
