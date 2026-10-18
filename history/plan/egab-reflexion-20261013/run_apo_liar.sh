#!/usr/bin/env bash
# APO / ProTeGi (EMNLP 2023) on LIAR - method #2 of the published-baseline sweep.
#   zeroshot      : the paper's initial prompt, no optimisation
#   protegi       : the paper's textual-gradient loop
#   protegi_egab  : the same loop with the EGAB channel (the model's own stated decision evidence)
set -u
cd "$(dirname "$0")/../.."
PY=/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/scripts:${PYTHONPATH:-}" EGAB_LLM_SLOTS=6
BASE=plan/egab-reflexion-20261013/apo_liar
mkdir -p "$BASE/zeroshot/logs" "$BASE/protegi/logs" "$BASE/protegi_egab/logs"
"$PY" scripts/run_apo_liar.py --arm zeroshot --test-examples 200 --model glm-flash \
    --outdir "$BASE/zeroshot" > "$BASE/zeroshot/logs/run.log" 2>&1 &
for arm in protegi protegi_egab; do
  "$PY" scripts/run_apo_liar.py --arm "$arm" --rounds 3 --beam-size 2 --minibatch-size 16 \
      --test-examples 200 --model glm-flash --outdir "$BASE/$arm" \
      > "$BASE/$arm/logs/run.log" 2>&1 &
done
wait
echo "APO LIAR ALL DONE"
