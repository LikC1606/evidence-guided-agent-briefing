set -u
cd /run/determined/workdir/data/egabnn/evidence-guided-agent-briefing-latest
export HF_ENDPOINT=https://hf-mirror.com HF_HOME=/run/determined/workdir/.cache/huggingface EGAB_LLM_SLOTS=6
PY=/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python
IDS=11,58,57,63,60,64,65,66,68,71,69,73
OUT=plan/egab-crossmodel-20261007/s20rep
mkdir -p $OUT $OUT/logs
for M in Qwen glm-flash deepseek; do
  for A in egab_v3 egab_v3n; do
    ( $PY scripts/run_scicode_egab.py --arm $A --split test --ids $IDS --rounds 3 --seed 777 \
        --model $M --jobs 2 --outdir $OUT/$M > $OUT/logs/${M}_${A}.log 2>&1 ) &
  done
done
wait
echo "ALL DONE"
