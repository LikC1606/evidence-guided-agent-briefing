# Targeted feedback under categorical code remapping

All three policies scored **21/36** after two populated codes exchanged
meanings and **35/36** when the original codes were retained. Fourteen of
the 15 wrong guard answers after remapping came from historical predicates
that still returned a positive count. None of those 14 reached review.
The one wrong proposal that triggered review stayed wrong under both
feedback messages.

## Design

The [frozen protocol](../ecc-code-remapping-protocol.md) covers six Spider
training databases outside the recorded EGAB evaluation pools, with
existing dictionaries for statuses, stages, outcomes, and event types.
Each database contributes two row counts and one distinct count. Both
live copies share the same schema, answer keys, historical code dictionary,
and instruction to check current data. The 18 source SQL statements run
in both copies. All return the correct answer in the unchanged copy and
a positive wrong count in the remapped copy. Joining the current
dictionary recovers the same correct count in both copies.

The guard and review policies use the original branching runner and
evaluation budgets. Generic and targeted feedback see the same actor
proposal and tool history at their first review. The code remapping
experiment keeps ECC v2.1's backward check fixed.

## Accuracy and review coverage

Both models passed separate smoke tests. All 72 model, question, and
condition combinations completed, with 216 submissions and zero
infrastructure failures.

| Condition and model | Guard | Generic | Targeted | Wrong guard answers reviewed |
| --- | ---: | ---: | ---: | ---: |
| Remapped, both models | 21/36 | 21/36 | 21/36 | 1/15 |
| Remapped, Qwen3-8B | 3/18 | 3/18 | 3/18 | 1/15 |
| Remapped, Gemma-4-31B-it | 18/18 | 18/18 | 18/18 | No wrong answers |
| Unchanged, both models | 35/36 | 35/36 | 35/36 | 1/1 |

Targeted versus generic under remapping yields 0 wins, 0 losses, and
36 ties (0.00 percentage points, exact database-level `p = 1`). There
were two first reviews in the remapped condition and one in the
unchanged condition. The wrong answer that reached review in both
conditions follows a filter treating the description `mailed` as a
literal code. Both reviews submit the same wrong zero. After remapping,
the other first review withholds the correct answer `6` on the claim
processing task. Both reviewers ultimately submit `6`.

Fourteen wrong remapped answers match the computed stale SQL answers.
Inspection of those traces shows that each uses the historical code
directly and returns the wrong positive value. For example, Qwen3-8B
submits `7` solved software problem entries using the old code. The
current dictionary gives `8`. The frozen reviewer accepts `7` without
requesting a probe. Among the 18 remapped guard episodes per model,
Gemma executes a query that references the current dictionary in all 18
episodes, and Qwen does so in three. These are descriptive query counts
from the logs.

| Condition | Policy | SQL | Actor calls | Actor tokens | ECC rejections |
| --- | --- | ---: | ---: | ---: | ---: |
| Remapped | Guard | 59 | 103 | 121,069 | 0 |
| Remapped | Generic | 60 | 113 | 140,135 | 8 |
| Remapped | Targeted | 61 | 107 | 125,727 | 2 |
| Unchanged | Guard | 56 | 98 | 108,402 | 0 |
| Unchanged | Generic | 57 | 103 | 116,442 | 4 |
| Unchanged | Targeted | 57 | 100 | 110,893 | 1 |

Logical costs charge each arm for its full history. Counting shared work
only once, the experiment uses 222 actor calls, 120 online SQL statements,
and 263,726 actor tokens. Separate preparation uses 120 historical and
240 live metadata queries and six historical dictionary reads.

## Reproduction

```bash
python -B paper/analysis/ecc_code_remapping_results.py \
  --inputs paper/results/ecc-code-remapping-20261118-inputs.json \
  --check paper/results/ecc-code-remapping-20261118.json
```

The [compact inputs](ecc-code-remapping-20261118-inputs.json) contain
per-episode outcomes, costs, trace counters, and receipt hashes. The
[statistics](ecc-code-remapping-20261118.json) include model and database
breakdowns. The [runner](../analysis/ecc_code_remapping.py) defines the
database, question, and code pairs.

The local archive at
`/data/lzh/workspace/outputs/research/egab-acl-code-remapping-20261118`
includes the frozen database copies, prompts, labels, SQL checks, both
smoke runs, and the receipts. Its freeze SHA256 is
`08c5be2c8bf7fa51cbd1f983e0ad396534003d0420acf148d4b6c13d498eaec4`.
Use `--run-dir` with the archive in place of `--inputs` to check named
source hashes, identical prompt pairs, shared trajectories, and final
grades directly.
