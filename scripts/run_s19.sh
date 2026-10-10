set -u
cd /run/determined/workdir/data/egabnn/evidence-guided-agent-briefing-latest
export HF_ENDPOINT=https://hf-mirror.com HF_HOME=/run/determined/workdir/.cache/huggingface EGAB_LLM_SLOTS=6
PY=/run/determined/workdir/data/EGABnew/artifacts/pmlbmini-venv/bin/python
IDS=11,58,57,63,60,64,65,66,68,71,69,73
OUT=plan/egab-crossmodel-20261007/s19
mkdir -p $OUT $OUT/logs
for M in Qwen glm-flash deepseek; do
  ( $PY scripts/run_scicode_egab.py --arm feedback_posfmt --split test --ids $IDS --rounds 3 \
      --model $M --jobs 3 --outdir $OUT/$M > $OUT/logs/${M}.log 2>&1 ) &
done
wait
echo "ALL DONE"
