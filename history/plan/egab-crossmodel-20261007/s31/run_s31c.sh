#!/usr/bin/env bash
# S31c: same thinking ensemble, deepseek-only pool, so all 12 problems complete.
set -u
cd "$(dirname "$0")/../../.."
PY=/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python
export PYTHONDONTWRITEBYTECODE=1 HDF5_USE_FILE_LOCKING=FALSE
export PYTHONPATH="$PWD/scripts:${PYTHONPATH:-}"
export HF_ENDPOINT=https://hf-mirror.com HF_HOME=/run/determined/workdir/.cache/huggingface
BASE=plan/egab-crossmodel-20261007/s31
IDS=11,58,57,63,60,64,65,66,68,71,69,73
EGAB_THINK=1 EGAB_LLM_SLOTS=8 "$PY" scripts/run_scicode_egab.py \
    --arm egab_ptsel_t3 --split test --ids $IDS --rounds 3 --model deepseek --jobs 8 \
    --outdir "$BASE/ptsel_t3" > "$BASE/ptsel_t3/logs/run.log" 2>&1
echo "[done] s31b rc=$?"
