# DeepScientist AISB Run Matrix

This matrix turns the redesigned experiment protocol into executable DeepScientist AISB runs. It covers all three pilot benchmarks: B8 LifeSci Drug Discovery, B6 Research Process, and B4 LM Reasoning.

## 1. Scope

| Benchmark | Evidence role | Metric | Repeats | Arms | Primary use |
|---|---|---|---:|---|---|
| B8 LifeSci Drug Discovery | External endpoint validation | public-dev mean normalized endpoint score ↑ | 5 | `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF` | Strongest DeepScientist transfer test. |
| B6 Research Process | Workflow/process validation | public-dev task success / evaluator pass ↑ | 5 | `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF` | Tests research-process and artifact-completion behavior. |
| B4 LM Reasoning | Boundary / negative-control validation | public-dev exact-match accuracy ↑ | 5 | `NO_BRIEF`, `FREE_TEXT_BRIEF`, `VERIFIED_POLICY_BRIEF` | Tests whether EGAB helps closed-book QA-like tasks. |

Primary matrix size: 45 runs. If time is tight, execute repeats 1--3 for B4/B6 first, but keep B8 at 5 repeats.

## 2. Fixed Paths

| Field | Value |
|---|---|
| DeepScientist repo | `<local-workspace>/DeepScientist-latest` |
| EGAB repo | `<local-workspace>/egab-github` |
| Run root | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601` |
| Benchmark package root | `<installed BenchStore AISB package root>` |
| Per-run workspace | `{run_root}/{benchmark}/{arm}/r{repeat}` |
| EGAB artifacts | `{workspace}/egab_artifacts/` |
| Public-dev output | `{workspace}/public_dev_eval/` |
| Trace audit | `{workspace}/trace_audit.json` |
| Run manifest | `{workspace}/run_manifest.json` |

The benchmark package root must contain `scripts/agent_tools.py`. Do not execute from a live quest that already contains previous arm artifacts.

Preflight status is recorded in `docs/deepscientist-aisb-preflight.md`. As of 2026-06-01, the downloaded public main-branch package supports only `T1`, `T2`, and `T3` in `scripts/agent_tools.py`; direct `B4`, `B6`, and `B8` commands require the catalog BenchStore assets or an equivalent installed package.

## 3. Arm Contracts

| Arm | Mounted artifact | Allowed information | Forbidden exposure |
|---|---|---|---|
| `NO_BRIEF` | none | Benchmark public-dev files and default DeepScientist task instructions only. | No EGAB memo, evidence summary, source list, policy, or prior generated for another arm. |
| `FREE_TEXT_BRIEF` | `free_text_brief.md` | Reviewed/proxy-reviewed natural-language insight brief. | No structured policy fields, route checklist, avoid-list schema, or policy IR. |
| `VERIFIED_POLICY_BRIEF` | `agent_brief.md`, optional `policy_ir.json`, evidence manifest | Final EGAB agent brief with provenance, route priorities, constraints, and avoid-list. | Hidden references, private labels, official hidden evaluator details. |

All arms must use the same downstream model/backend, benchmark package, evaluator, public-dev split, and round budget within each benchmark/repeat block.

## 4. Public-Dev Command Template

Run these commands inside each isolated benchmark package/workspace context after the arm-specific DeepScientist run has produced a submission directory.

```bash
python scripts/agent_tools.py workspace init {TRACK} --dest {workspace}/bench
python scripts/agent_tools.py evaluate {TRACK} --bench-dir {workspace}/bench --submission {workspace}/bench/submission
python scripts/agent_tools.py submission validate {workspace}/bench/submission
python scripts/agent_tools.py submission package {workspace}/bench/submission --output {workspace}/bench/submission.zip
python scripts/agent_tools.py submission replay {workspace}/bench/submission --track {TRACK}
```

Track mapping:

| Benchmark | Track |
|---|---|
| B8 LifeSci Drug Discovery | `B8` when the BenchStore asset is installed; otherwise public main-branch proxy `T3` only. |
| B6 Research Process | `B6` only when the BenchStore asset or private ScienceAgentBench root is available; otherwise process/workflow evidence only. |
| B4 LM Reasoning | `B4` when the BenchStore asset is installed; otherwise public main-branch proxy `T1` only. |

Do not silently rename proxy results as B4/B8/B6 results. If a proxy track is used, the result table must label it as a public main-branch proxy and keep official hidden-replay score fields blank.

## 5. Primary Run Matrix

| Run ID | Benchmark | Track | Repeat | Arm | Workspace |
|---|---|---|---:|---|---|
| `b8_r01_no_brief` | B8 LifeSci Drug Discovery | `B8` | 1 | `NO_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b8/no_brief/r01` |
| `b8_r01_free_text` | B8 LifeSci Drug Discovery | `B8` | 1 | `FREE_TEXT_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b8/free_text_brief/r01` |
| `b8_r01_verified_policy` | B8 LifeSci Drug Discovery | `B8` | 1 | `VERIFIED_POLICY_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b8/verified_policy_brief/r01` |
| `b8_r02_no_brief` | B8 LifeSci Drug Discovery | `B8` | 2 | `NO_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b8/no_brief/r02` |
| `b8_r02_free_text` | B8 LifeSci Drug Discovery | `B8` | 2 | `FREE_TEXT_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b8/free_text_brief/r02` |
| `b8_r02_verified_policy` | B8 LifeSci Drug Discovery | `B8` | 2 | `VERIFIED_POLICY_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b8/verified_policy_brief/r02` |
| `b8_r03_no_brief` | B8 LifeSci Drug Discovery | `B8` | 3 | `NO_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b8/no_brief/r03` |
| `b8_r03_free_text` | B8 LifeSci Drug Discovery | `B8` | 3 | `FREE_TEXT_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b8/free_text_brief/r03` |
| `b8_r03_verified_policy` | B8 LifeSci Drug Discovery | `B8` | 3 | `VERIFIED_POLICY_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b8/verified_policy_brief/r03` |
| `b8_r04_no_brief` | B8 LifeSci Drug Discovery | `B8` | 4 | `NO_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b8/no_brief/r04` |
| `b8_r04_free_text` | B8 LifeSci Drug Discovery | `B8` | 4 | `FREE_TEXT_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b8/free_text_brief/r04` |
| `b8_r04_verified_policy` | B8 LifeSci Drug Discovery | `B8` | 4 | `VERIFIED_POLICY_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b8/verified_policy_brief/r04` |
| `b8_r05_no_brief` | B8 LifeSci Drug Discovery | `B8` | 5 | `NO_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b8/no_brief/r05` |
| `b8_r05_free_text` | B8 LifeSci Drug Discovery | `B8` | 5 | `FREE_TEXT_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b8/free_text_brief/r05` |
| `b8_r05_verified_policy` | B8 LifeSci Drug Discovery | `B8` | 5 | `VERIFIED_POLICY_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b8/verified_policy_brief/r05` |
| `b6_r01_no_brief` | B6 Research Process | `B6` | 1 | `NO_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b6/no_brief/r01` |
| `b6_r01_free_text` | B6 Research Process | `B6` | 1 | `FREE_TEXT_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b6/free_text_brief/r01` |
| `b6_r01_verified_policy` | B6 Research Process | `B6` | 1 | `VERIFIED_POLICY_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b6/verified_policy_brief/r01` |
| `b6_r02_no_brief` | B6 Research Process | `B6` | 2 | `NO_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b6/no_brief/r02` |
| `b6_r02_free_text` | B6 Research Process | `B6` | 2 | `FREE_TEXT_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b6/free_text_brief/r02` |
| `b6_r02_verified_policy` | B6 Research Process | `B6` | 2 | `VERIFIED_POLICY_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b6/verified_policy_brief/r02` |
| `b6_r03_no_brief` | B6 Research Process | `B6` | 3 | `NO_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b6/no_brief/r03` |
| `b6_r03_free_text` | B6 Research Process | `B6` | 3 | `FREE_TEXT_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b6/free_text_brief/r03` |
| `b6_r03_verified_policy` | B6 Research Process | `B6` | 3 | `VERIFIED_POLICY_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b6/verified_policy_brief/r03` |
| `b6_r04_no_brief` | B6 Research Process | `B6` | 4 | `NO_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b6/no_brief/r04` |
| `b6_r04_free_text` | B6 Research Process | `B6` | 4 | `FREE_TEXT_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b6/free_text_brief/r04` |
| `b6_r04_verified_policy` | B6 Research Process | `B6` | 4 | `VERIFIED_POLICY_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b6/verified_policy_brief/r04` |
| `b6_r05_no_brief` | B6 Research Process | `B6` | 5 | `NO_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b6/no_brief/r05` |
| `b6_r05_free_text` | B6 Research Process | `B6` | 5 | `FREE_TEXT_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b6/free_text_brief/r05` |
| `b6_r05_verified_policy` | B6 Research Process | `B6` | 5 | `VERIFIED_POLICY_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b6/verified_policy_brief/r05` |
| `b4_r01_no_brief` | B4 LM Reasoning | `B4` | 1 | `NO_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b4/no_brief/r01` |
| `b4_r01_free_text` | B4 LM Reasoning | `B4` | 1 | `FREE_TEXT_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b4/free_text_brief/r01` |
| `b4_r01_verified_policy` | B4 LM Reasoning | `B4` | 1 | `VERIFIED_POLICY_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b4/verified_policy_brief/r01` |
| `b4_r02_no_brief` | B4 LM Reasoning | `B4` | 2 | `NO_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b4/no_brief/r02` |
| `b4_r02_free_text` | B4 LM Reasoning | `B4` | 2 | `FREE_TEXT_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b4/free_text_brief/r02` |
| `b4_r02_verified_policy` | B4 LM Reasoning | `B4` | 2 | `VERIFIED_POLICY_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b4/verified_policy_brief/r02` |
| `b4_r03_no_brief` | B4 LM Reasoning | `B4` | 3 | `NO_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b4/no_brief/r03` |
| `b4_r03_free_text` | B4 LM Reasoning | `B4` | 3 | `FREE_TEXT_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b4/free_text_brief/r03` |
| `b4_r03_verified_policy` | B4 LM Reasoning | `B4` | 3 | `VERIFIED_POLICY_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b4/verified_policy_brief/r03` |
| `b4_r04_no_brief` | B4 LM Reasoning | `B4` | 4 | `NO_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b4/no_brief/r04` |
| `b4_r04_free_text` | B4 LM Reasoning | `B4` | 4 | `FREE_TEXT_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b4/free_text_brief/r04` |
| `b4_r04_verified_policy` | B4 LM Reasoning | `B4` | 4 | `VERIFIED_POLICY_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b4/verified_policy_brief/r04` |
| `b4_r05_no_brief` | B4 LM Reasoning | `B4` | 5 | `NO_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b4/no_brief/r05` |
| `b4_r05_free_text` | B4 LM Reasoning | `B4` | 5 | `FREE_TEXT_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b4/free_text_brief/r05` |
| `b4_r05_verified_policy` | B4 LM Reasoning | `B4` | 5 | `VERIFIED_POLICY_BRIEF` | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/b4/verified_policy_brief/r05` |

## 6. Required Run Manifest Fields

Each run must save `run_manifest.json` with at least:

```json
{
  "run_id": "",
  "benchmark": "",
  "track": "",
  "repeat": 1,
  "arm": "",
  "workspace": "",
  "deepscientist_repo": "<local-workspace>/DeepScientist-latest",
  "egab_repo": "<local-workspace>/egab-github",
  "benchmark_package_root": "",
  "downstream_model": "",
  "backend_base_url_hash": "",
  "budget_rounds": 0,
  "artifact_hashes": {},
  "public_dev_only": true,
  "hidden_reference_accessed": false,
  "started_at": "",
  "completed_at": "",
  "status": ""
}
```

Do not store API keys, tokens, auth files, or raw base URLs in manifests.

## 7. Result Extraction Table

After each run, collect:

| Field | Meaning |
|---|---|
| `run_id` | Matrix run id. |
| `benchmark` | B8, B6, or B4. |
| `arm` | One of the three primary arms. |
| `repeat` | Matched repeat index. |
| `public_dev_score` | Benchmark-native public-dev score. |
| `score_direction` | `higher_is_better` for B4/B6/B8. |
| `workspace_init_success` | Whether setup initialized cleanly. |
| `evaluator_pass` | Whether public-dev evaluator accepted the submission. |
| `submission_valid` | Whether validation/package/replay completed. |
| `brief_read` | Whether the agent read the mounted brief before substantive actions. |
| `evidence_used` | Whether proposal/action operationalized EGAB evidence. |
| `strategy_adopted` | Whether the proposal followed the suggested route/strategy. |
| `hidden_reference_accessed` | Must be false. |
| `crash` | Whether run crashed before a valid result. |
| `notes` | Short failure or caveat note. |

## 8. Interpretation Rules

- B8 improvement supports endpoint transfer to a real public-dev scientific benchmark.
- B6 improvement supports workflow/process transfer, not official hidden-score superiority.
- B4 null or weak result is acceptable and should be interpreted as a boundary case.
- A public-dev score is not an official leaderboard score.
- If process metrics do not show brief/evidence use, endpoint changes are weak evidence for EGAB.
- If `IRRELEVANT_BRIEF` is added later and improves similarly, the design is confounded by generic context.
