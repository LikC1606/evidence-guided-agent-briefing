#!/usr/bin/env bash
# S30: does letting the model think crack the 15 never-passed sub-steps?
set -u
cd "$(dirname "$0")/../../.."
PY=/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python
export PYTHONDONTWRITEBYTECODE=1 HDF5_USE_FILE_LOCKING=FALSE
export PYTHONPATH="$PWD/scripts:${PYTHONPATH:-}"
export HF_ENDPOINT=https://hf-mirror.com HF_HOME=/run/determined/workdir/.cache/huggingface
BASE=plan/egab-crossmodel-20261007/s30
IDS=11,58,57,63,60,64,65,66,68,71,69,73

run() {  # name model think
  local name=$1 model=$2 think=$3
  EGAB_THINK=$think EGAB_LLM_SLOTS=8 "$PY" scripts/run_scicode_egab.py \
      --arm egab_v3 --split test --ids $IDS --rounds 3 --model "$model" --jobs 2 \
      --outdir "$BASE/$name" > "$BASE/$name/logs/run.log" 2>&1
  echo "[done] $name rc=$?"
}

run think_glm      glm-flash 1 &
run think_deepseek deepseek  1 &
run think_qwen     Qwen      1 &
run ctrl           glm-flash 0 &
wait
echo "S30 ALL DONE"
