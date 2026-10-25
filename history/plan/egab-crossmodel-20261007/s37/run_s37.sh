#!/usr/bin/env bash
# S37: EGAB applied on top of Self-Discover (self-composed reasoning structure).
#   selfdiscover       : SELECT the generic reasoning modules that apply, ADAPT them into
#                        step-specific instructions, IMPLEMENT from that structure.
#                        No verifier, no brief, no ground truth.
#   selfdiscover_egab  : same scaffold + EGAB routed brief + diagnostic verifier evidence.
# Same protocol as S34/S35/S36: R=3, held-out 12, no tools, identical call budget.
set -u
cd "$(dirname "$0")/../../.."
PY=/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python
export PYTHONDONTWRITEBYTECODE=1 HDF5_USE_FILE_LOCKING=FALSE
export PYTHONPATH="$PWD/scripts:${PYTHONPATH:-}"
export HF_ENDPOINT=https://hf-mirror.com HF_HOME=/run/determined/workdir/.cache/huggingface
BASE=plan/egab-crossmodel-20261007/s37
IDS=11,58,57,63,60,64,65,66,68,71,69,73

run() { local name=$1 arm=$2 model=$3
  mkdir -p "$BASE/$name/logs"
  EGAB_LLM_SLOTS=8 "$PY" scripts/run_scicode_egab.py \
      --arm "$arm" --split test --ids $IDS --rounds 3 --model "$model" --jobs 2 \
      --outdir "$BASE/$name" > "$BASE/$name/logs/run.log" 2>&1
  echo "[done] $name rc=$?"
}

run selfdiscover_glm       selfdiscover      glm-flash &
run selfdiscover_ds        selfdiscover      deepseek  &
run selfdiscover_egab_glm  selfdiscover_egab glm-flash &
run selfdiscover_egab_ds   selfdiscover_egab deepseek  &
wait
echo "S37 ALL DONE"
