#!/usr/bin/env bash
# Reflexion (faithful) on LeetCode-Hard - the hardest code dataset in Reflexion's own paper.
#   direct          : one attempt (Reflexion's own baseline)
#   reflexion       : self-generated tests + self-reflection + short memory, 4 trials
#   reflexion_egab  : identical loop + EGAB diagnostic evidence (failing inputs, own outputs only)
#
# LeetcodeHardGym grades by submitting to LeetCode's judge, which needs a signed-in session. We
# reuse the protocol (same 180 Hard problems, same pass@1 metric) with a local offline judge: the
# reference solution is written by an LLM and must pass its own generated checks before the
# problem is kept (see scripts/build_leetcode_tests.py). All three arms see identical checks, so
# arm contrasts are unaffected; absolute pass@1 is not directly comparable to the paper.
set -u
cd "$(dirname "$0")/../.."
PY=/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/scripts:${PYTHONPATH:-}" EGAB_LLM_SLOTS=8
BASE=plan/egab-reflexion-20261013/leetcode
for arm in direct reflexion reflexion_egab; do
  mkdir -p "$BASE/$arm/logs"
  "$PY" scripts/run_reflexion_multidata.py --dataset leetcode --arm "$arm" --trials 4 \
      --outdir "$BASE/$arm" > "$BASE/$arm/logs/run.log" 2>&1 &
done
wait
echo "LEETCODE ALL DONE"
