#!/usr/bin/env bash
# Reflexion (faithful) on the *uncontaminated* LeetCode-Hard selection.
#
# Reflexion's paper does not use LeetCode's whole Hard pool: its LeetcodeHardGym deliberately grades
# problems published after the evaluated model's knowledge cutoff (`paths-in-matrix-whose-sum-is
# -divisible-by-k` marks the first uncontaminated problem, and the benchmark is the 41 oldest
# problems after it). Our replay of the full Hard pool used ids 4-882 - the *oldest* problems, which
# a 2026 model has seen - and saturated at 86% one-shot. This set is the opposite end of the same
# pool: ids 3317-3981, the newest free Hard problems, with the same offline judge construction.
set -u
cd "$(dirname "$0")/../.."
PY=/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/scripts:${PYTHONPATH:-}" EGAB_LLM_SLOTS=4
BASE=plan/egab-reflexion-20261013/leetcode_unc
for arm in direct reflexion reflexion_egab; do
  mkdir -p "$BASE/$arm/logs"
  "$PY" scripts/run_reflexion_multidata.py --dataset leetcode_unc --arm "$arm" --trials 4 \
      --outdir "$BASE/$arm" > "$BASE/$arm/logs/run.log" 2>&1 &
done
wait
echo "LEETCODE-UNC ALL DONE"
