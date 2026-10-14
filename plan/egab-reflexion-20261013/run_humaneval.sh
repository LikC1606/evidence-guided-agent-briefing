#!/usr/bin/env bash
# Reflexion (faithful) on HumanEval - its own paper's code dataset - with an EGAB evidence arm.
#   direct          : one attempt (Reflexion's own baseline)
#   reflexion       : self-generated tests + self-reflection + short memory, 3 trials
#   reflexion_egab  : identical loop + EGAB diagnostic evidence (failing inputs, own outputs only)
set -u
cd "$(dirname "$0")/../.."
PY=/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/scripts:${PYTHONPATH:-}" EGAB_LLM_SLOTS=8
BASE=plan/egab-reflexion-20261013/humaneval
for arm in direct reflexion reflexion_egab; do
  mkdir -p "$BASE/$arm/logs"
  "$PY" scripts/run_reflexion_multidata.py --dataset humaneval --arm "$arm" --trials 3 \
      --outdir "$BASE/$arm" > "$BASE/$arm/logs/run.log" 2>&1 &
done
wait
echo "HUMANEVAL ALL DONE"
