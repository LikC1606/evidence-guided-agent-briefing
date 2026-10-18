# T3 Public-Main Proxy Pilot Status

This records the first executable AISB T3 public-main proxy setup for EGAB/RCTS. It is a smoke/preflight result, not an endpoint-effect experiment.

## 1. Scope

| Field | Value |
|---|---|
| Date | 2026-06-01 |
| Benchmark package | `<local-workspace>/egab-external-benchmarks/NLPCC-2026-Task9-AISB-main` |
| Proxy task | `T3 Scientific Discovery` as AISB/NLPCC public-main scientific-discovery proxy |
| EGAB task root | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/t3-proxy-egab-task` |
| Pilot run root | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/t3_proxy_pilot_seed1` |
| Arms | `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF` |

## 2. Skill fixes found during setup

Two EGAB compiler issues were found before running the pilot:

1. `compile_storm_to_search_plan.py` injected nanoGPT/LM fallback terms into non-LM tasks when source seeds were weak.
2. `compile_reviewed_memo_to_brief.py` treated the memo phrase `GPT-proxy reviewed` as an LM-domain signal, incorrectly setting `route_taxonomy.mode = lm_static_pack`.

Both are fixed and covered by regression tests:

```bash
pytest -q tests/test_project_context_bridge.py tests/test_verify_policy_ir_artifacts.py
```

Result:

```text
71 passed in 3.12s
```

## 3. Verified EGAB artifact state

The T3 proxy brief was rebuilt from retained benchmark/package evidence and passed verifier checks.

| Artifact | Path |
|---|---|
| Evidence registry | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/t3-proxy-egab-task/evidence_registry.json` |
| Reviewed memo | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/t3-proxy-egab-task/reviewed_memo_v2.md` |
| Agent brief | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/t3-proxy-egab-task/agent_brief.md` |
| Policy IR | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/t3-proxy-egab-task/policy_ir.json` |
| Arm artifacts | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/t3-proxy-egab-task/arm_artifacts` |

Verifier status:

| Check | Status |
|---|---|
| Policy/registry consistency | passed |
| Non-LM route taxonomy | passed |
| Evidence fingerprint parity between free-text and verified-policy arms | passed |
| `NO_BRIEF` isolation | passed |

## 4. Smoke result

Each arm was initialized with the public T3 workspace, evaluated with the starter submission, and validated.

| Arm | Status | Starter public-dev score | Interpretation |
|---|---|---:|---|
| `NO_BRIEF` | passed | `0.6385` | Evaluator and starter baseline path works. |
| `FREE_TEXT_BRIEF` | passed | `0.6385` | Mount path works; no endpoint-effect test yet. |
| `VERIFIED_POLICY_BRIEF` | passed | `0.6385` | Agent-brief + policy mount works; no endpoint-effect test yet. |

Smoke summary:

```text
<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/t3_proxy_pilot_seed1/t3_proxy_smoke_summary.md
```

## 5. Next valid experiment step

The next run should use a downstream autonomous agent, not the starter submission. Required controls:

- Use the same T3 public-main package and evaluator for all arms.
- Keep `NO_BRIEF` free of all EGAB artifacts.
- Mount `free_text_brief.md` only for `FREE_TEXT_BRIEF`.
- Mount `agent_brief.md` and `policy_ir.json` only for `VERIFIED_POLICY_BRIEF`.
- Record whether the agent reads the mounted artifact before proposing changes.
- Report public-dev score and valid-submission rate separately from process metrics.

This will become an effect experiment only after the downstream agent is actually run under the three arm conditions.
