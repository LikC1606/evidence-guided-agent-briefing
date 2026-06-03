# DeepScientist AISB Preflight

This note records the runnable benchmark state for the EGAB/RCTS DeepScientist AISB validation plan.

## 1. Local package inspected

| Field | Value |
|---|---|
| Date | 2026-06-01 |
| Downloaded package | `<local-workspace>/egab-external-benchmarks/NLPCC-2026-Task9-AISB-main` |
| Download archive | `<local-workspace>/egab-external-benchmarks/aisb-main.zip` |
| DeepScientist catalog source | `<local-workspace>/DeepScientist-latest/AISB/catalog` |
| Run root | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601` |

The downloaded public repository contains `scripts/agent_tools.py`, but this script currently accepts only `T1`, `T2`, and `T3` tracks. Direct `B4`, `B6`, and `B8` commands from the DeepScientist catalog are not runnable from this main-branch package.

## 2. Direct B4/B6/B8 check

Command pattern tested:

```bash
python scripts/agent_tools.py workspace init B4 --dest <run_root>/preflight/B4
python scripts/agent_tools.py workspace init B6 --dest <run_root>/preflight/B6
python scripts/agent_tools.py workspace init B8 --dest <run_root>/preflight/B8
```

Observed result:

| Track | Status | Reason |
|---|---|---|
| `B4` | failed before init | `agent_tools.py` valid choices are `{T1,T2,T3}`. |
| `B6` | failed before init | `agent_tools.py` valid choices are `{T1,T2,T3}`. |
| `B8` | failed before init | `agent_tools.py` valid choices are `{T1,T2,T3}`. |

Release-asset probing for the catalog zip files was attempted against:

```text
https://github.com/ResearAI/NLPCC-2026-Task9-AISB/releases/download/benchstore-assets-2026-04-30-pilot/
```

The GitHub release API returned `release_count = 0` for `ResearAI/NLPCC-2026-Task9-AISB` on 2026-06-01, matching the DeepScientist catalog note that these assets are `built_local_not_published`. TLS probing of direct release URLs was also unstable in this environment. No BenchStore release asset was installed.

## 3. Public main-branch proxy checks

The public repository still provides runnable local checks for the NLPCC tracks that overlap the target AISB pilots.

| EGAB target | Runnable public package | Preflight status | Public-dev starter score | Interpretation |
|---|---|---:|---:|---|
| B8 LifeSci Drug Discovery | `T3 Scientific Discovery` | init/evaluate/validate passed | `0.6385` | Best current executable proxy for B8 because it uses the same five ADMET public-dev endpoints. |
| B4 LM Reasoning | `T1 AI/CS Reasoning & Engineering` | init/evaluate/validate passed | `0.0000` | Partial proxy only; T1 includes HLE/FeatureBench-style reasoning/engineering rather than the catalog B4 package. |
| B6 Research Process | none in main branch | not runnable as endpoint | not available | Use only as process/workflow validation unless the B6 BenchStore package or private ScienceAgentBench root is available. |

T3 endpoint details from the starter submission:

| Endpoint | Metric | Score | Normalized | n |
|---|---|---:|---:|---:|
| `caco2_wang` | MAE ↓ | `0.6402` | `0.6097` | 91 |
| `herg` | accuracy ↑ | `1.0000` | `1.0000` | 65 |
| `ames` | accuracy ↑ | `0.5227` | `0.5227` | 727 |
| `cyp3a4_veith` | accuracy ↑ | `0.5528` | `0.5528` | 1232 |
| `lipophilicity_az` | MAE ↓ | `0.9717` | `0.5072` | 420 |

## 4. Commands that passed

```bash
cd <local-workspace>/egab-external-benchmarks/NLPCC-2026-Task9-AISB-main

python scripts/agent_tools.py workspace init T1 \
  --dest <local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/preflight/T1
python scripts/agent_tools.py evaluate T1 \
  --bench-dir <local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/preflight/T1 \
  --submission <local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/preflight/T1/submission
python scripts/agent_tools.py submission validate \
  <local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/preflight/T1/submission

python scripts/agent_tools.py workspace init T3 \
  --dest <local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/preflight/T3
python scripts/agent_tools.py evaluate T3 \
  --bench-dir <local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/preflight/T3 \
  --submission <local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/preflight/T3/submission
python scripts/agent_tools.py submission validate \
  <local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/preflight/T3/submission
```

The logs are stored under:

```text
<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601/preflight/
```

## 5. Decision for the next experiment

Use this decision rule before starting large runs:

1. If the real BenchStore assets can be installed, run the exact B4/B6/B8 matrix from `deepscientist-aisb-run-matrix.md`.
2. If only the current main-branch public package is available, run `T3` as the B8 executable endpoint validation and `T1` as a B4-adjacent boundary check, but label them as public main-branch proxies rather than direct B4/B8 results.
3. Do not report B6 endpoint scores from the current package. B6 can only support workflow/process claims unless the B6 package or private ScienceAgentBench root is obtained.

This preserves the paper-facing claim boundary: AISB public-dev and proxy scores can support transfer and workflow evidence, but they are not official hidden-replay leaderboard scores.

The first T3 public-main proxy smoke run is recorded in `docs/t3-proxy-pilot-status.md`.
