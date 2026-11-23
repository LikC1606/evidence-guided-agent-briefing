# Execution error recovery on AppWorld Dev

The Qwen2.5-7B-Instruct session-code arm still repeatedly tried to index lists as dictionaries and read absent keys. Of 27 repeated shape-error hints, 25 pointed to a binding or a literal subscript of one, across eight Dev tasks. The existing hint asks the actor to inspect the value. The new `--observe-error-shape` flag attaches the shape observed in the failed frame to the same traceback. The worker reports a built-in type, container length, and up to twelve identifier keys or the first item's shape. It derives this report from the failed access to a variable or a literal index, using zero extra API calls.

Use all 57 original Dev tasks and 19 scenarios on AppWorld 0.1.0 with native engine 0.1.3.post1. Compare the archived Guided ReAct arm with error hints, compaction and session code against the same settings plus shape feedback. Use Qwen2.5-7B-Instruct and Qwen3.5-2B with BF16, temperature 0, no thinking, seed 42, 30 turns, 1,536 generated tokens per turn and the original API ceilings of 800 per task and 200 per cell. Model replies replay while inputs match. The first report marks the first difference, and the actor generates the next action live. Count every task, verify the shared trajectory and budgets, and report native final grades, scenario outcomes, model and API costs, and response-shape repeat diagnostics. The Dev comparison evaluates this intervention before any held-out test.

The preparation and serving commands in the [main reproduction guide](../paper/acl-appworld/REPRODUCE.md) provide the native scorer and model endpoint. `AW_CONTROL` points to a complete native Dev run of `--recover-repeated-errors --compact-repeated-errors --session-recovery code` for this model. Use a new output directory for `AW_SHAPE`.

```bash
"$AW_PY" scripts/benchmark_appworld_agent.py \
  --root "$AW_ROOT" --prompt "$AW_PROMPT" --image "$AW_IMAGE" \
  --api-base "$AW_API" --model "$AW_MODEL" --jobs 24 --seed 42 \
  --split dev --mode react --guided --steps 30 --apis 800 --step-apis 200 \
  --output-tokens 1536 --recover-repeated-errors --compact-repeated-errors \
  --session-recovery code --observe-error-shape --model-replay "$AW_CONTROL" --out "$AW_SHAPE"
"$AW_PY" paper/analysis/appworld_error_recovery_results.py \
  --data "$AW_ROOT/data" --control "$AW_CONTROL" --treatment "$AW_SHAPE" --out "$AW_SHAPE/audit.json"
```

## Missing API arguments

The same 7B control has 59 repeated HTTP 422 hints. In 56 of them across eight tasks, the native error identifies a missing field that matches a public parameter. The `--observe-required-arguments` flag adds the documented missing names, types and constraints. When the failed endpoint appears once in the cell, it also lists explicit keywords absent from the public signature. The actor supplies the argument values and chooses its next action.

Run this arm on both checkpoints with the same complete Dev split, session-code control and budgets. Use the commands above with `--observe-required-arguments` in place of `--observe-error-shape` and a fresh output directory. Compare native grades, costs, and repeated 422s. Each arm contains one added feedback policy.

## Binding the missing session variable

The 2B session-code control has 526 repeat turns across 21 tasks where the same undefined name is passed directly as `access_token`. The matching 7B control has no such repeats. Test `--retry-session-binding` on 2B with the same session-code control and full Dev split. After a repeated failure with no API calls, the policy checks the failing line for the documented token argument and requires a single matching app. After the initial login offer for that app, the policy shows one Python assignment using the documented login helper and the specific missing variable. Any calls made by the actor count against the existing budget.

Run the same command with `--retry-session-binding` in place of `--observe-error-shape`. Pass `--driver` with the frozen benchmark runner to the audit. Compare native grades, the first fallback opportunity, the subsequent successful app login and protected call, identical failed turns, and costs.

The hint arm prompted 21 tasks and produced one successful next-turn login. Test `--retry-session-binding=native` at the same checkpoint on all 57 tasks. The local AppWorld worker calls the current simulator user's documented profile, account password and app login APIs. After a successful login it sets the missing variable in the actor's existing Python session. The model chooses the next task action. Record the three native requests in the same episode budget and count which tasks subsequently make a protected call to the affected app.

## Dev results

Each row compares with the login code control for that model and includes all 57 tasks with native grades. The input token and API counts include the shared replay prefix.

| Model | Added policy | Tasks triggered | Tasks passed | Input tokens | API attempts |
| --- | --- | ---: | ---: | ---: | ---: |
| Qwen2.5-7B-Instruct | Observed response shape | 33 | 5 → 5 | 5,541,673 → 6,290,062 | 2,700 → 2,971 |
| Qwen2.5-7B-Instruct | Missing required arguments | 11 | 5 → 4 | 5,541,673 → 4,795,055 | 2,700 → 2,534 |
| Qwen3.5-2B | Observed response shape | 5 | 0 → 0 | 11,258,857 → 11,709,937 | 986 → 919 |
| Qwen3.5-2B | Missing required arguments | 0 | 0 → 0 | 11,258,857 → 11,258,857 | 986 → 986 |
| Qwen3.5-2B | Exact binding hint | 21 | 0 → 0 | 11,258,857 → 11,251,936 | 986 → 959 |
| Qwen3.5-2B | Native session binding | 21 | 0 → 0 | 11,258,857 → 12,416,781 | 986 → 1,515 |

The 7B shape arm repeated an identical failed type or field access 89 times, up from 29 in the control. The missing-argument arm cut identical repeated HTTP 422 turns from 62 to 30. It had one paired loss on task completion. On 2B, the exact binding hint led to one next-turn login, and the eventual count of tasks that reached a protected call after the trigger stayed at one.

Native binding established the missing variable in all 21 triggered tasks, using 63 API attempts. The next cell used the same code in all 21 tasks and ran successfully in 17. All 21 eventually made a successful protected call to the app, up from one in both the control and the hint arm. Across Dev, identical repeated failures fell from 943 to 580 and model calls fell from 1,433 to 1,319. Input tokens rose by 10.3%, and API attempts rose by 53.7%. Both models still completed zero scenarios. These comparisons use one decoding seed on the development split.

Shape run and paired audits (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-error-shape-20261121.SEOZEUPi`) · Required argument run and paired audits (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-required-arguments-20261121.RZufFLjw`) · Binding hint run and paired audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-session-binding-20261121.7gE93JT4`) · Native binding run and paired audit (local archive: `/data/lzh/workspace/outputs/research/egab-appworld-native-binding-20261121.Vz3HBpiF`) · [Session login controls](appworld-error-recovery.md#session-recovery)
