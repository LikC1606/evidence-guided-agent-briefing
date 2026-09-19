#!/usr/bin/env bash
# Run stepwise diagnostics for datasets in safe 4-at-a-time waves (4 arms x 2 reps),
# skipping runs that already have an outcome.json and using a fresh workspace for
# reruns (fresh workspace is required because stale evaluation_history breaks the
# baseline count). GAW suffix is global once; completed runs keep their final dirs.
set -u
PY=artifacts/pmlbmini-venv/bin/python
BLOCKS=artifacts/egab-memory-v1/runs/tech-check/blocks
DATASETS=("$@")
GAW="w3"
for ds in "${DATASETS[@]}"; do
  B=$BLOCKS/$ds/fold0/seed230824
  echo "[$(date +%H:%M:%S)] === $ds : start dataset ==="
  for rep in 1 2; do
    echo "[$(date +%H:%M:%S)] === $ds rep$rep : check 4 arms ==="
    # collect arms still needing a run
    PENDING=()
    for arm in NATIVE STATIC GENERIC_MEMORY EGAB_MEMORY; do
      # pick an existing completed workspace if any
      found=""
      for cand in $B/runs/stepwise_diag_${arm}_rep${rep}_live $B/runs/stepwise_diag_${arm}_rep${rep}_${GAW}_live; do
        [ -f "$cand/outcome.json" ] && found="$cand"
      done
      if [ -n "$found" ]; then
        echo "[$(date +%H:%M:%S)]   $arm rep$rep: already DONE (skip)"
        continue
      fi
      # fresh workspace for rerun
      WS=$B/runs/stepwise_diag_${arm}_rep${rep}_${GAW}_live
      if [ "$arm" = "NATIVE" ]; then
        setsid nohup $PY -u scripts/run_stepwise_memory.py --task-root $B/search_task --workspace $WS --arm NATIVE --seed 230824 --run-id stepwise-diag-${ds}-${arm}-rep${rep}-${GAW} --max-candidates 6 --model glm-flash --memory-updater-model glm-flash > /tmp/batch_${ds}_${arm}_r${rep}.log 2>&1 &
      else
        setsid nohup $PY -u scripts/run_stepwise_memory.py --task-root $B/search_task --brief $B/runs/STATIC/egab_brief.md --workspace $WS --arm $arm --seed 230824 --run-id stepwise-diag-${ds}-${arm}-rep${rep}-${GAW} --max-candidates 6 --model glm-flash --memory-updater-model glm-flash > /tmp/batch_${ds}_${arm}_r${rep}.log 2>&1 &
      fi
      PENDING+=("$arm")
      echo "[$(date +%H:%M:%S)]   launch $arm rep$rep -> $WS (pid $!)"
    done
    if [ ${#PENDING[@]} -eq 0 ]; then
      echo "[$(date +%H:%M:%S)] === $ds rep$rep : all complete (none pending) ==="
      continue
    fi
    # wait for pending arms (expect outcome in the w3 workspace)
    while :; do
      done_count=0
      for arm in "${PENDING[@]}"; do
        test -f "$B/runs/stepwise_diag_${arm}_rep${rep}_${GAW}_live/outcome.json" && done_count=$((done_count+1))
      done
      if [ "$done_count" -ge "${#PENDING[@]}" ]; then
        echo "[$(date +%H:%M:%S)] === $ds rep$rep : pending all DONE ($done_count/${#PENDING[@]}) ==="
        break
      fi
      running=$(ps aux | grep run_stepwise_memory | grep -v grep | grep -c "$ds" || true)
      if [ "$running" -eq 0 ]; then
        echo "[$(date +%H:%M:%S)]   WARN no active proc, done=$done_count/${#PENDING[@]}; sleeping 60s (429-backoff may still run)"
      fi
      sleep 60
    done
  done
  echo "[$(date +%H:%M:%S)] === $ds : dataset complete ==="
done
echo "[$(date +%H:%M:%S)] BATCH COMPLETE"
