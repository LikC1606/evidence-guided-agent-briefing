# Checking identity across application searches

In the full AppWorld Dev login recovery comparison, one Gemma episode
successfully signed in, searched for nine Phone contacts in Venmo, and
treated every returned candidate as proof of a matching account. It
submitted without making the requested updates. The passing control
checked names against the returned records before deciding who needed a
message. Another regression used an unrelated message to infer a payment
amount. The comparison here addresses the first failure mode.

For six public search APIs in five AppWorld apps, the runtime compares an
email search string with the email fields in the actual returned rows.
After the first cell per endpoint with nonempty candidates and no exact
email in the observed pages for at least one query, it asks the actor to
verify the candidate records. Equality uses case folding. The receipt
gives counts and query positions within the cell. The mismatch leaves
identity unresolved because the same person might use another address.
The actor can check later pages and other identifiers with its existing
tools. Feedback arrives after the cell, so it can inform subsequent
actions and submissions.

## Development comparison

Compare the completed Gemma login recovery agent with two continuations
on all 57 official AppWorld Dev tasks. Both continuations get the same
identity check instruction at the same first trigger. The receipts arm
additionally sees the check results integrated into the same tool
observation. Use the same actor prompt, official state and evaluator,
same seed and sampling, and unchanged episode budgets. Replay completed
actor turns while inputs match. Generate new responses once the feedback
changes a prompt. Compare native task and scenario completion, paired
differences by scenario, trigger coverage, and model turns and API
attempts. The earlier test split results measure the pagination policy.

## Dev results

The audit verified 171 native grades. Both feedback variants triggered
on the same two tasks, from a single scenario, after Venmo user search.
Both recovered the task that had previously ended without the requested
messages. Its native score rose from 2/5 to 5/5 assertions. The other
56 tasks kept their pass flags under both variants.

| Gemma 4 31B IT | Tasks passed | Scenarios complete | Model calls | API attempts |
| --- | ---: | ---: | ---: | ---: |
| Login recovery alone | 46/57 | 12/19 | 511 | 4,299 |
| Identity check instruction | 47/57 | 13/19 | 515 | 4,318 |
| Same instruction with receipts | 47/57 | 13/19 | 514 | 4,383 |

The task completion gain over login recovery alone was 1.75 points
(95% scenario interval [0.00, 5.26]). The two identity variants had
the same task pass flags. The instruction used 65 fewer API attempts
than receipts. Both remain opt-in. These results cover the official
development split, with the same checkpoint on a second local replica
used for new generations in both identity arms.
Paired audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/identity-check-dev.HtaCKyOz/dev-audit.json`)

## Reproduction

Use the completed Gemma result from [login recovery](appworld-login-recovery.md)
as `AW_ID_CONTROL`, with the same data, engine, and Guided ReAct reference.
Set `AW_GEMMA_API` to the same Gemma serving replica for both continuations.

```sh
for identity_mode in instruction receipts; do
  "$AW_PY" scripts/benchmark_appworld_agent.py \
    --root "$AW_ROOT" --prompt "$AW_PROMPT" --image "$AW_IMAGE" \
    --api-base "$AW_GEMMA_API" --model gemma-4-31b-it --jobs 4 \
    --split dev --mode commit-page-check-receipt --guided --review-on-page-gap \
    --reference "$AW_RUNS/gemma-instruction/dev/guided" --model-replay "$AW_ID_CONTROL" \
    --login-recovery --identity-check "$identity_mode" --out "$AW_RUNS/identity-$identity_mode"
done
"$AW_PY" paper/analysis/appworld_identity_check_results.py \
  --data "$AW_ROOT/data" --driver scripts/benchmark_appworld_agent.py \
  --control "$AW_ID_CONTROL" --instruction "$AW_RUNS/identity-instruction" \
  --receipts "$AW_RUNS/identity-receipts" --out "$AW_RUNS/identity-dev-audit.json"
```
