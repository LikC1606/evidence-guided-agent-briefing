# AppWorld login recovery

In archived runs with pagination receipts on all 57 official Dev tasks,
Gemma 4 31B IT had 22 rejected Phone logins across 16 tasks.
Qwen3.5-27B had 18 across 15 tasks. In every rejected login the
actor supplied the profile email. The public Phone API specifies
the profile phone number for the same `username` parameter.

The opt-in `--login-recovery` policy preserves the original tool
output and adds the documented username description after the first
native login 401 that interrupts a cell in each app. It reads neither
credentials nor hidden task state. The actor can decide whether to retry
with its existing access to AppWorld's public tools. Feedback needs
no additional model or API call.

## Development comparison

Use all 57 official Dev tasks and the archived Gemma
`commit-page-check-receipt` run as the control. Keep the native
data and scorer, prompt, model, sampling, and episode budgets.
Replay matching actor replies through the first recovery event.
Start new inference when the added observation changes the model
input. Compare native task and scenario completion, attempts and
turns, and the rejected logins and subsequent successful logins
observed from the shared prefix. The baseline already gives the
actor the normal native error. This compares the whole recovery
policy against the current agent.

## Dev results

The audit checked 114 native grades and all 16 matched first Phone
rejections. Recovery raised next-turn login success from 1/16 to 15/16
and eventual successful login from 15/16 to 16/16. Repeated rejections
fell from six to zero.

| Gemma 4 31B IT | Tasks passed | Scenarios complete | Model calls | API attempts |
| --- | ---: | ---: | ---: | ---: |
| Pagination agent | 45/57 | 11/19 | 542 | 4,029 |
| With login recovery | 46/57 | 12/19 | 511 | 4,299 |

Three tasks passed only with recovery and two passed only in the
control. The paired difference in task completion was 1.75 percentage
points (95% scenario interval [0.00, 5.26]). The two task regressions
followed successful login. One used an amount from an unrelated message,
and one treated every fuzzy search result as identity confirmation.
The option is available for cases where faster login recovery matters.
Paired audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-paper-20261120/login-recovery-dev.BeqIz6sZ/dev-audit.json`) ·
[Identity check experiment](appworld-identity-check.md)

Prepare the engine and the Gemma instruction control on Dev with the
[reproduction guide](../paper/acl-appworld/REPRODUCE.md#reproduce-the-other-comparisons).
From the project root, use the same prompt, engine, and Gemma service.

```bash
aw_dev="$AW_RUNS/gemma-instruction/dev"
aw_control="$aw_dev/commit-page-check-receipt"
aw_recovery="$AW_RUNS/gemma-login-recovery"
"$AW_PY" scripts/benchmark_appworld_agent.py \
  --root "$AW_ROOT" --prompt "$AW_PROMPT" --image "$AW_IMAGE" \
  --api-base http://127.0.0.1:18794/v1 --model gemma-4-31b-it --jobs 3 \
  --split dev --mode commit-page-check-receipt --guided --review-on-page-gap \
  --reference "$aw_dev/guided" --model-replay "$aw_control" --login-recovery \
  --out "$aw_recovery"
"$AW_PY" paper/analysis/appworld_login_recovery_results.py \
  --data "$AW_ROOT/data" --driver scripts/benchmark_appworld_agent.py \
  --control "$aw_control" --treatment "$aw_recovery" --out "$aw_recovery/audit.json"
```
