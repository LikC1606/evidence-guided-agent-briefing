#!/usr/bin/env bash
# Reflexion (faithful) on ALFWorld - Reflexion's headline interactive dataset.
#   react           : one ReAct episode (Reflexion's own baseline)
#   reflexion       : up to 3 episodes per game, self-reflection in a short memory between them
#   reflexion_egab  : identical loop + EGAB trace-derived briefing at the reflection step
set -u
cd "$(dirname "$0")/../.."
PY=${ALFWORLD_PYTHON:-python3}
: "${ALFWORLD_DATA:?Set ALFWORLD_DATA to the extracted ALFWorld dataset}"
export ALFWORLD_DATA
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/scripts:${PYTHONPATH:-}" EGAB_LLM_SLOTS=8
BASE=plan/egab-reflexion-20261013/alfworld/runs
for arm in react reflexion reflexion_egab; do
  mkdir -p "$BASE/$arm/logs"
  "$PY" scripts/run_reflexion_alfworld.py --arm "$arm" --trials 3 --limit 40 \
      --outdir "$BASE/$arm" > "$BASE/$arm/logs/run.log" 2>&1 &
done
wait
echo "ALFWORLD ALL DONE"
