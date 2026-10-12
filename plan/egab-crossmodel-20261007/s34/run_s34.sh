#!/usr/bin/env bash
# S34: EGAB applied on top of Reflexion - an existing, deliberately weak agent method.
#   reflexion       : self-critique of the model's own code. No verifier, no evidence, no brief.
#   reflexion_egab  : same scaffold + EGAB routed brief + diagnostic verifier evidence.
# Everything else (R=3, held-out 12, call budget, incumbent retention) is identical.
set -u
cd "$(dirname "$0")/../../.."
PY=/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python
export PYTHONDONTWRITEBYTECODE=1 HDF5_USE_FILE_LOCKING=FALSE
export PYTHONPATH="$PWD/scripts:${PYTHONPATH:-}"
export HF_ENDPOINT=https://hf-mirror.com HF_HOME=/run/determined/workdir/.cache/huggingface
BASE=plan/egab-crossmodel-20261007/s34
IDS=11,58,57,63,60,64,65,66,68,71,69,73

run() { local name=$1 arm=$2 model=$3
  EGAB_LLM_SLOTS=8 "$PY" scripts/run_scicode_egab.py \
      --arm "$arm" --split test --ids $IDS --rounds 3 --model "$model" --jobs 2 \
      --outdir "$BASE/$name" > "$BASE/$name/logs/run.log" 2>&1
  echo "[done] $name rc=$?"
}

run reflexion_glm       reflexion      glm-flash &
run reflexion_ds        reflexion      deepseek  &
run reflexion_egab_glm  reflexion_egab glm-flash &
run reflexion_egab_ds   reflexion_egab deepseek  &
wait
echo "S34 ALL DONE"
