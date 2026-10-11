#!/usr/bin/env bash
# Copy the pending (uncommitted) EGAB artifacts to the NFS canonical clone, verifying every file
# byte-for-byte after the copy. Safe to re-run; skips files that are already identical.
# Usage: bash scripts/sync_to_nfs.sh [/path/to/canonical]
set -u
W=$(cd "$(dirname "$0")/.." && pwd)
N=${1:-/run/determined/workdir/data/egabnn/evidence-guided-agent-briefing-latest}
FILES=(
  plan/egab-stronger-20261006/SURVEY.md
  scripts/run_scicode_egab.py scripts/scicode_eval.py
  scripts/analyze_scicode_s27.py scripts/analyze_scicode_s28.py scripts/analyze_scicode_s29.py
  scripts/analyze_scicode_pool.py scripts/audit_never_passed.py scripts/audit_hard_steps.py
  scripts/audit_hard_conventions.py
  plan/egab-crossmodel-20261007/s27/logs/rep.log
  plan/egab-crossmodel-20261007/s27/rep/runs_egab_ptsel.jsonl
  plan/egab-crossmodel-20261007/s28/RESULTS.md
  plan/egab-crossmodel-20261007/s28/pool9/runs_egab_ptsel2.jsonl
  plan/egab-crossmodel-20261007/s28/same4/runs_egab_ptsel_same.jsonl
  plan/egab-crossmodel-20261007/s28/pool9/logs/run.log
  plan/egab-crossmodel-20261007/s28/same4/logs/run.log
  plan/egab-crossmodel-20261007/s29/RESULTS.md
  plan/egab-crossmodel-20261007/s29/v3/runs_egab_v3.jsonl
  plan/egab-crossmodel-20261007/s29/v5/runs_egab_v5.jsonl
  plan/egab-crossmodel-20261007/s29/struct/runs_feedback_struct.jsonl
  plan/egab-crossmodel-20261007/s29/v3/logs/run.log
  plan/egab-crossmodel-20261007/s29/v5/logs/run.log
  plan/egab-crossmodel-20261007/s29/struct/logs/run.log
)
fail=0
for f in "${FILES[@]}"; do
  [ -f "$W/$f" ] || { echo "MISSING-SRC  $f"; fail=1; continue; }
  mkdir -p "$(dirname "$N/$f")" || { echo "NO-SPACE/MKDIR $f"; fail=1; continue; }
  if [ -f "$N/$f" ] && [ "$(stat -c%s "$W/$f")" = "$(stat -c%s "$N/$f")" ] && \
     cmp -s "$W/$f" "$N/$f"; then
    echo "SAME        $f"; continue
  fi
  cp "$W/$f" "$N/$f" || { echo "COPY-FAILED $f"; fail=1; continue; }
  a=$(stat -c%s "$W/$f"); b=$(stat -c%s "$N/$f")
  if [ "$a" = "$b" ] && cmp -s "$W/$f" "$N/$f"; then echo "OK  ($a)   $f"; else echo "MISMATCH    $f"; fail=1; fi
done
[ "$fail" = 0 ] && echo "ALL SYNCED" || echo "INCOMPLETE (see above)"
exit $fail
