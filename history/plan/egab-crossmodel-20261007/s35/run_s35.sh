#!/usr/bin/env bash
# S35: EGAB applied on top of a second weak method - APO (textual-gradient prompt optimisation).
#   apo       : rewrite the step's instructions from the model's own reading of the task, then
#               implement from the rewritten prompt. No verifier, no brief, no ground truth.
#   apo_egab  : same scaffold + EGAB routed brief + diagnostic verifier evidence.
# Same protocol as S34: R=3, held-out 12, no tools, identical call budget, incumbent retention.
set -u
cd "$(dirname "$0")/../../.."
PY=/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python
export PYTHONDONTWRITEBYTECODE=1 HDF5_USE_FILE_LOCKING=FALSE
export PYTHONPATH="$PWD/scripts:${PYTHONPATH:-}"
export HF_ENDPOINT=https://hf-mirror.com HF_HOME=/run/determined/workdir/.cache/huggingface
BASE=plan/egab-crossmodel-20261007/s35
IDS=11,58,57,63,60,64,65,66,68,71,69,73

run() { local name=$1 arm=$2 model=$3
  EGAB_LLM_SLOTS=8 "$PY" scripts/run_scicode_egab.py \
      --arm "$arm" --split test --ids $IDS --rounds 3 --model "$model" --jobs 2 \
      --outdir "$BASE/$name" > "$BASE/$name/logs/run.log" 2>&1
  echo "[done] $name rc=$?"
}

run apo_glm       apo      glm-flash &
run apo_ds        apo      deepseek  &
run apo_egab_glm  apo_egab glm-flash &
run apo_egab_ds   apo_egab deepseek  &
wait
echo "S35 ALL DONE"
