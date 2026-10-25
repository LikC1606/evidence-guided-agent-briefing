#!/usr/bin/env bash
# S33: the matched no-EGAB control. Same ensemble machinery, same thinking flag, same
# K=4, same two models as S31's 66/85 - only the evidence layer is switched off.
set -u
cd "$(dirname "$0")/../../.."
PY=/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python
export PYTHONDONTWRITEBYTECODE=1 HDF5_USE_FILE_LOCKING=FALSE
export PYTHONPATH="$PWD/scripts:${PYTHONPATH:-}"
export HF_ENDPOINT=https://hf-mirror.com HF_HOME=/run/determined/workdir/.cache/huggingface
BASE=plan/egab-crossmodel-20261007/s33
IDS=11,58,57,63,60,64,65,66,68,71,69,73
EGAB_THINK=1 EGAB_LLM_SLOTS=8 "$PY" scripts/run_scicode_egab.py \
    --arm egab_ptsel_base --split test --ids $IDS --rounds 3 --model deepseek --jobs 4 \
    --outdir "$BASE/ptsel_base" > "$BASE/ptsel_base/logs/run.log" 2>&1
echo "[done] s33 rc=$?"
