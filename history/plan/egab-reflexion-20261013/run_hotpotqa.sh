#!/usr/bin/env bash
# Reflexion (faithful) on HotPotQA - the multi-hop QA dataset in Reflexion's own paper.
#   react           : one ReAct-style attempt (Reflexion's own baseline)
#   reflexion       : retry after a wrong answer, with a self-reflection in a short memory
#   reflexion_egab  : identical loop + EGAB diagnostic channel (oracle verdict on the agent's own
#                     citations and answer; the gold answer and gold evidence set are withheld)
set -u
cd "$(dirname "$0")/../.."
PY=/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/scripts:${PYTHONPATH:-}" EGAB_LLM_SLOTS=8
BASE=plan/egab-reflexion-20261013/hotpotqa
for arm in react reflexion reflexion_egab; do
  mkdir -p "$BASE/$arm/logs"
  "$PY" scripts/run_reflexion_hotpotqa.py --arm "$arm" --trials 4 --limit 100 \
      --outdir "$BASE/$arm" > "$BASE/$arm/logs/run.log" 2>&1 &
done
wait
echo "HOTPOTQA ALL DONE"
