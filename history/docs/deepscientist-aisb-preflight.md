# DeepScientist Task-Family Preflight

This note records the runnable benchmark state for the EGAB/RCTS DeepScientist validation plan.

Paper-facing task names are **Agent Failure Attribution**, **LLM Inference Acceleration**, and **AI Text Detection**. Labels such as `B4`, `B6`, `B8`, `T1`, and `T3` are local catalog, BenchStore, or AISB/NLPCC track identifiers; they must not be used as the main DeepScientist paper-task names.

The paper-facing direct/proxy/unavailable mapping is locked in [deepscientist-task-family-mapping.md](deepscientist-task-family-mapping.md).

## 1. Local package inspected

| Field | Value |
|---|---|
| Date | 2026-06-01 |
| Downloaded package | `<local-workspace>/egab-external-benchmarks/NLPCC-2026-Task9-AISB-main` |
| Download archive | `<local-workspace>/egab-external-benchmarks/aisb-main.zip` |
| DeepScientist catalog source | `<local-workspace>/DeepScientist-latest/AISB/catalog` |
| Run root | `<local-workspace>/egab_runs/deepscientist_aisb_egab_20260601` |

The downloaded public repository contains `scripts/agent_tools.py`, but this script currently accepts only `T1`, `T2`, and `T3` tracks. Direct catalog-ID commands such as `B4`, `B6`, and `B8` are not runnable from this main-branch package.

## 2. Direct catalog-ID check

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

| Paper-facing task family or proxy | Runnable public package | Preflight status | Public-dev starter score | Interpretation |
|---|---|---:|---:|---|
| Agent Failure Attribution | `T1 AI/CS Reasoning & Engineering` | init/evaluate/validate passed | `0.0000` | Partial reasoning/engineering proxy only; it is not the original DeepScientist Agent Failure Attribution task. |
| LLM Inference Acceleration | none in main branch | not runnable as endpoint | not available | Requires the corresponding DeepScientist task package or an explicitly labeled proxy. |
| AI Text Detection | none in main branch | not runnable as endpoint | not available | Requires the corresponding DeepScientist task package or an explicitly labeled proxy. |
| AISB/NLPCC scientific-discovery proxy | `T3 Scientific Discovery` | init/evaluate/validate passed | `0.6385` | Runnable public proxy evidence only; useful for artifact isolation and warm-start mechanics, but not a DeepScientist paper-task result. |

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

1. If the real DeepScientist task assets can be installed, run Agent Failure Attribution, LLM Inference Acceleration, and AI Text Detection directly.
2. If only the current main-branch public package is available, run `T1` or `T3` only as explicitly labeled public-main proxies.
3. Do not report any catalog ID or public proxy as a direct DeepScientist paper-task result.

This preserves the paper-facing claim boundary: public-dev and proxy scores can support transfer, workflow, and auditability evidence, but they are not official DeepScientist paper-task or hidden-replay scores.

The first T3 public-main proxy smoke run is recorded in `docs/t3-proxy-pilot-status.md`.
