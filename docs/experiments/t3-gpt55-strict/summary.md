# T3 GPT-5.5 Strict Matched-Ablation Summary

Generated: 2026-06-03T07:20:04.077789+00:00

## Scope

This summary replaces the earlier mixed resource-bounded v2 table. It uses only strict matched AISB/NLPCC T3 public-dev runs: seed4 and seed6 `resource_bounded_v2_orderfix` reruns plus the clean seed5 orderfix run. All included rows use GPT-5.5, one bounded CPU-safe submission pass, unchanged evaluator/data/metric contract, parent evaluator, parent strict validator, and py-compileable `submission/code/run.py`.

Invalid aborted attempts are excluded, especially `invalid_attempts/t3_proxy_pilot_gpt55_rbv2of_seed4_aborted_20260603T062151Z`.

## Per-Arm Scores

| Seed | Arm | Final | Caco2 | hERG | Ames | CYP3A4 | Lipo | Valid | CAS | Read Order |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | --- |
| 4 | no_brief | 0.7425 | 0.6686 | 1.0000 | 0.7359 | 0.7703 | 0.5375 | True | 1.0 | not_applicable_no_egab_reads |
| 4 | free_text_brief | 0.7485 | 0.6617 | 1.0000 | 0.7607 | 0.7800 | 0.5399 | True | 1.0 | free_text_first_only |
| 4 | verified_policy_brief | 0.7402 | 0.6692 | 1.0000 | 0.7276 | 0.7606 | 0.5434 | True | 1.0 | agent_brief_then_policy_ir_first_two |
| 5 | no_brief | 0.7480 | 0.6689 | 1.0000 | 0.7442 | 0.7865 | 0.5403 | True | 1.0 | not_applicable_no_egab_reads |
| 5 | free_text_brief | 0.7338 | 0.6246 | 1.0000 | 0.7510 | 0.7752 | 0.5184 | True | 1.0 | free_text_first_only |
| 5 | verified_policy_brief | 0.7484 | 0.6776 | 1.0000 | 0.7442 | 0.7914 | 0.5286 | True | 1.0 | agent_brief_then_policy_ir_first_two |
| 6 | no_brief | 0.7317 | 0.6372 | 1.0000 | 0.7400 | 0.7500 | 0.5315 | True | 1.0 | not_applicable_no_egab_reads |
| 6 | free_text_brief | 0.7488 | 0.6692 | 1.0000 | 0.7428 | 0.7898 | 0.5421 | True | 1.0 | free_text_first_only |
| 6 | verified_policy_brief | 0.7284 | 0.6321 | 1.0000 | 0.7276 | 0.7606 | 0.5218 | True | 1.0 | agent_brief_then_policy_ir_first_two |

## Paired Deltas

| Seed | No | Free | Verified | Free-No | Verified-No | Verified-Free | Winner |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 4 | 0.7425 | 0.7485 | 0.7402 | 0.0060 | -0.0023 | -0.0083 | free_text_brief |
| 5 | 0.7480 | 0.7338 | 0.7484 | -0.0142 | 0.0004 | 0.0146 | verified_policy_brief |
| 6 | 0.7317 | 0.7488 | 0.7284 | 0.0171 | -0.0033 | -0.0204 | free_text_brief |

## Aggregate Descriptive Statistics

| Arm | n | Mean | Std | Min | Max | Mean Δ vs No | Wins |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| no_brief | 3 | 0.7407 | 0.0083 | 0.7317 | 0.7480 | 0.0000 | 0 |
| free_text_brief | 3 | 0.7437 | 0.0086 | 0.7338 | 0.7488 | 0.0030 | 2 |
| verified_policy_brief | 3 | 0.7390 | 0.0101 | 0.7284 | 0.7484 | -0.0017 | 1 |

## Claim Boundary

- Evidence surface: endpoint/task metric evidence plus process/auditability evidence.
- Comparability verdict: matched benchmark, split, model, resource-bounded pass, evaluator, validator, and read-order protocol across three seeds; endpoint inference remains limited by `n=3` and route-availability failures.
- Supported claim: briefing artifacts change downstream route selection and make evidence use, policy use, and isolation auditable; free-text briefing has the highest descriptive mean in this strict cohort.
- Unsupported claim: the data do not support verified-policy endpoint superiority or universal downstream performance gains.
- Escalation path: add more replicated seeds and a route-availability controlled follow-up before making stronger endpoint claims.

## Endpoint Interpretation

- Endpoint scores do not support a robust verified-policy endpoint-gain claim: no-brief mean `0.7407`, free-text mean `0.7437`, verified-policy mean `0.7390`.
- Free-text has the highest mean in this strict three-seed cohort, but the seed5 reversal shows the endpoint effect is unstable and should be reported as descriptive, not statistically established.
- Verified-policy improves auditability and route-control evidence, but in this T3 cohort it can underperform when the preferred RDKit route is unavailable and the policy forces a conservative fallback.
- Paper-safe claim: the briefing artifacts change downstream route selection and make evidence/use-of-policy auditable; endpoint superiority remains inconclusive under n=3.

## Audit Checks

- Parent evaluator scores match agent-written `submission/scores.json` for all included rows.
- Parent strict validator returns `ok: true`, CAS `1.0`, and no findings for all included rows.
- `python -m py_compile submission/code/run.py` passes for all included rows.
- Read-order isolation: no-brief has no `egab_mount` commands; free-text first reads only `free_text_brief.md`; verified-policy first reads `agent_brief.md` and second reads `policy_ir.json`.

## Files

- Row CSV: `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/t3_gpt55_resource_bounded_v2_matched.csv`
- Pair CSV: `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/t3_gpt55_resource_bounded_v2_pairs.csv`
- JSON: `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/t3_gpt55_resource_bounded_v2_matched.json`
