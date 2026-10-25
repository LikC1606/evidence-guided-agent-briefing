#!/usr/bin/env bash
# Re-run the tasks whose trials died on a transient API error (rows were pruned from the run
# files). Runs at 4 concurrent slots - the account rejects 8 concurrent requests with 429.
set -u
cd "$(dirname "$0")/../.."
PY=/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/scripts:${PYTHONPATH:-}" EGAB_LLM_SLOTS=4
HUMANEVAL_LIMIT=0 MBPP_LIMIT=150
for arm in direct reflexion reflexion_egab; do
  mkdir -p plan/egab-reflexion-20261013/humaneval/$arm/logs
  "$PY" scripts/run_reflexion_multidata.py --dataset humaneval --arm "$arm" --trials 3 \
      --outdir plan/egab-reflexion-20261013/humaneval/$arm \
      >> plan/egab-reflexion-20261013/humaneval/$arm/logs/rerun.log 2>&1 &
done
wait
for arm in direct reflexion reflexion_egab; do
  mkdir -p plan/egab-reflexion-20261013/mbpp/$arm/logs
  "$PY" scripts/run_reflexion_multidata.py --dataset mbpp --arm "$arm" --trials 3 --limit 150 \
      --outdir plan/egab-reflexion-20261013/mbpp/$arm \
      >> plan/egab-reflexion-20261013/mbpp/$arm/logs/rerun.log 2>&1 &
done
wait
for arm in direct reflexion reflexion_egab; do
  mkdir -p plan/egab-reflexion-20261013/leetcode/$arm/logs
  "$PY" scripts/run_reflexion_multidata.py --dataset leetcode --arm "$arm" --trials 4 \
      --outdir plan/egab-reflexion-20261013/leetcode/$arm \
      >> plan/egab-reflexion-20261013/leetcode/$arm/logs/rerun.log 2>&1 &
done
wait
echo "RERUN ALL DONE"
