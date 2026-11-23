# Targeted coverage feedback versus a generic retry

After scaling dollars to cents, targeted feedback improved accuracy from
38/80 to 59/80 over a generic retry triggered by the same check. The gain
was 26.25 percentage points across ten databases (exact `p = 0.015625`).
Nineteen of the 21 improvements came from Qwen3-8B. Without scaling, all
three arms scored 80/80 model-question evaluations and both review policies
cost more than the execution guard.

## Design

The [frozen protocol](../ecc-retry-control-protocol.md) compares three
policies: the execution guard, the same guard with a generic recheck, and
the same guard with targeted ECC feedback. The latter two both use the
frozen backward ECC check to decide when to request a review. They have
the same message wrapper, evidence access, and limits. Only the review
text changes when the policies see the same history. Forward ECC is off
for all arms. The first review splits the common trajectory; the guard
arm submits the answer that the other two policies withhold.

We write four scalar questions each on ten [Spider](https://aclanthology.org/D18-1425/)
training databases outside the recorded EGAB evaluation pools. We treat
the source amounts as dollars and add a second column containing them in
both live versions. One version stores cents in the original column; the
other retains dollars. All 40 original SQL statements still run, all 40
give the wrong scalar under the scale change, and both explicit division
and use of the new column recover the original answer. Prompts, live
metadata, and labels are identical between conditions. The models see a
common change notice without the condition label.

The primary comparison is targeted versus generic feedback in the scaled
condition. The exact two-sided sign-flip test uses one accuracy difference
per database, combining both models and all four questions in that
database. Other accuracy comparisons and costs are secondary.

## Accuracy and cost

Qwen3-8B Thinking and Gemma-4-31B-it Thinking completed all 160 three-arm
comparisons (480 policy outcomes) with no infrastructure errors or
unsubmitted answers. Both separate smoke tests passed.

| Condition and model | Guard | Generic retry | Targeted ECC | Targeted vs. generic |
| --- | ---: | ---: | ---: | ---: |
| Scaled, both models | 13/80 | 38/80 | 59/80 | +26.25 pp, exact `p = 0.015625` |
| Scaled, Qwen3-8B | 3/40 | 8/40 | 27/40 | +47.5 pp |
| Scaled, Gemma-4-31B-it | 10/40 | 30/40 | 32/40 | +5.0 pp |
| Unchanged, both models | 80/80 | 80/80 | 80/80 | 0.0 pp |

On the scaled tasks the generic review recovered 25 answers relative to the
guard. Targeted feedback recovered a further 21 relative to generic
feedback, with no losses: seven databases improved and three tied. The
shared check triggered on 50 of the 80 scaled trajectories. Of the 21
remaining errors with targeted feedback, 18 were on shared trajectories
that never triggered a review. In the unchanged condition both review
policies withheld a correct answer in 56 of 80 episodes, all of which
ended correct.

| Condition | Arm | Executed SQL | Actor calls | Actor tokens | Review rejections |
| --- | --- | ---: | ---: | ---: | ---: |
| Scaled | Guard | 100 | 235 | 249,568 | 0 |
| Scaled | Generic retry | 157 | 428 | 523,798 | 133 |
| Scaled | Targeted ECC | 193 | 400 | 515,300 | 56 |
| Unchanged | Guard | 81 | 217 | 231,382 | 0 |
| Unchanged | Generic retry | 195 | 492 | 641,410 | 143 |
| Unchanged | Targeted ECC | 147 | 352 | 416,652 | 58 |

On scaled tasks targeted feedback used 22.9% more SQL and 1.6% fewer
actor tokens than generic feedback. On unchanged tasks it still used
81.5% more SQL and 80.1% more actor tokens than the guard. Equal caps
therefore do not imply equal realized cost. There were zero verifier model
calls. Counting shared work once, the experiment used 1,220 actor calls,
511 online SQL queries, and 1,616,210 actor tokens, excluding preparation
and smoke. Preparation used 182 historical and 364 live metadata queries.

## Trajectory example

On the scaled `cinema-04` task, Qwen queried `Price > 9.99` and proposed
`7` in the common trajectory. The execution guard accepted the count.
Generic feedback prompted four rechecks that all repeated the same
answer. Targeted feedback flagged the unchecked scale and asked for a
side-by-side sample of `Price` and `Price_major`. The actor sampled them,
reran the count on the dollar column, and submitted the gold `4`.

This comparison supports targeted feedback over the same trigger with a
generic message in this controlled scale shift. It does not evaluate
independently triggered retries, equal realized SQL cost, or other
migration types. The questions are template-based and the second amount
column has a consistent suffix. The aggregate advantage is concentrated
in the 8B model; the 31B model recovered most of its gains with generic
review.

## Reproduction

From the repository root, use Python 3.11 or later:

```bash
python -B paper/analysis/ecc_retry_control_results.py \
  --inputs paper/results/ecc-retry-control-20261118-inputs.json \
  --check paper/results/ecc-retry-control-20261118.json
```

The [compact inputs](ecc-retry-control-20261118-inputs.json) contain
per-task costs, scores, and receipt hashes. The [statistics JSON](ecc-retry-control-20261118.json)
includes the model and database breakdowns. The local archive
`/data/lzh/workspace/outputs/research/egab-acl-retry-control-20261118`
retains the frozen databases, evaluator labels, runner, engine, smoke
tests, and full receipts. Its frozen identity is
`b0f11773a8e3bac1b6662a5429b0207c8b4260c4b596e511183fe71d3e1ffcd0`.
Use `--run-dir` with the archive in place of `--inputs` to revalidate the
shared histories, matching triggers, feedback, and scores directly. The
[runner](../analysis/ecc_retry_control.py) contains the database and
question specifications and replay commands (`prepare --help`,
`run --help`).
