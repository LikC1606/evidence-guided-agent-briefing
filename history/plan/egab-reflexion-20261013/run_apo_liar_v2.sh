#!/usr/bin/env bash
# APO / ProTeGi with the EGAB-v2 channel (method #2, second pass).
#   protegi        : the paper's textual-gradient loop
#   protegi_egab   : v1 channel - the predictor's lexical attribution of its wrong answer
#   protegi_egab_v2: v2 channel - the predictor's own belief + the counterfactual that would have
#                    flipped the answer, followed by an explicit systematic-failure diagnosis
# Budget is identical to plan/egab-reflexion-20261013/run_apo_liar.sh (rounds=3, beam=2,
# minibatch=16, 24-example scoring set); v2 spends 2 extra calls per gradient step.
set -u
cd "$(dirname "$0")/../.."
PY=/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD/scripts:${PYTHONPATH:-}" EGAB_LLM_SLOTS=6
BASE=plan/egab-reflexion-20261013/apo_liar
mkdir -p "$BASE/protegi_egab_v2/logs"
"$PY" -u scripts/run_apo_liar.py --arm protegi_egab_v2 --rounds 3 --beam-size 2 \
    --minibatch-size 16 --test-examples 200 --model glm-flash --outdir "$BASE/protegi_egab_v2" \
    > "$BASE/protegi_egab_v2/logs/run.log" 2>&1
echo "APO LIAR EGAB-V2 DONE"
