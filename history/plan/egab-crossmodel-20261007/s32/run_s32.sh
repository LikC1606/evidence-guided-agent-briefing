#!/usr/bin/env bash
# S32: does the thinking solver want a longer repair budget (R=5) or a coherent suffix restart?
set -u
cd "$(dirname "$0")/../../.."
PY=/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python
export PYTHONDONTWRITEBYTECODE=1 HDF5_USE_FILE_LOCKING=FALSE
export PYTHONPATH="$PWD/scripts:${PYTHONPATH:-}"
export HF_ENDPOINT=https://hf-mirror.com HF_HOME=/run/determined/workdir/.cache/huggingface
BASE=plan/egab-crossmodel-20261007/s32
IDS=11,58,57,63,60,64,65,66,68,71,69,73

run() { local name=$1 arm=$2 rounds=$3
  EGAB_THINK=1 EGAB_LLM_SLOTS=8 "$PY" scripts/run_scicode_egab.py \
      --arm "$arm" --split test --ids $IDS --rounds "$rounds" --model deepseek --jobs 4 \
      --outdir "$BASE/$name" > "$BASE/$name/logs/run.log" 2>&1
  echo "[done] $name rc=$?"
}

run v3r5    egab_v3       5 &
run restart egab_restart  3 &
wait
echo "S32 ALL DONE"
