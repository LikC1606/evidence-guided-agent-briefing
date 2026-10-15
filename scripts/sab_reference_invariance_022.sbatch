#!/usr/bin/env bash
#SBATCH --job-name=egab-reference-invariance
#SBATCH --account=zhangyue
#SBATCH --partition=zhangyuelab
#SBATCH --nodelist=nv-h100-022
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=10
#SBATCH --hint=nomultithread
#SBATCH --mem=24G
#SBATCH --time=01:30:00
#SBATCH --output=/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/artifacts/egab-future-work-refresh-20261012/execution/reference-invariance/slurm-%j.log

set -euo pipefail
umask 077
EGAB_PROJECT=/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing
EGAB_PY=/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/.conda/envs/air-p100/bin/python
export EGAB_INVARIANCE_CONTAINER_ROOT="/tmp/egab-reference-invariance-${SLURM_JOB_ID}"
export EGAB_INVARIANCE_DOCKER="$EGAB_INVARIANCE_CONTAINER_ROOT/docker"
export XDG_RUNTIME_DIR="$EGAB_INVARIANCE_CONTAINER_ROOT/xdg"
mkdir -p "$EGAB_INVARIANCE_CONTAINER_ROOT" "$XDG_RUNTIME_DIR"
chmod 700 "$EGAB_INVARIANCE_CONTAINER_ROOT" "$XDG_RUNTIME_DIR"
cd "$EGAB_PROJECT"
cat > "$EGAB_INVARIANCE_DOCKER" <<'WRAPPER'
#!/usr/bin/env bash
exec /usr/bin/podman --root "$EGAB_INVARIANCE_CONTAINER_ROOT/storage" --runroot "$EGAB_INVARIANCE_CONTAINER_ROOT/run" --storage-opt overlay.ignore_chown_errors=true "$@"
WRAPPER
chmod 700 "$EGAB_INVARIANCE_DOCKER"
cleanup() {
    local egab_ids
    egab_ids=$("$EGAB_INVARIANCE_DOCKER" ps -q 2>/dev/null) || return 0
    if [[ -n "$egab_ids" ]]; then
        "$EGAB_INVARIANCE_DOCKER" rm -f $egab_ids >/dev/null 2>&1 || true
    fi
}
trap cleanup EXIT
"$EGAB_INVARIANCE_DOCKER" load -i artifacts/egab-future-work-refresh-20261012/execution/role-mapping/h100-coverage-image.tar
srun --ntasks=1 --cpus-per-task=10 --cpu-bind=cores bash -c '
    set -euo pipefail
    export EGAB_INVARIANCE_CPU_PAIRS
    EGAB_INVARIANCE_CPU_PAIRS=$("$1" -c "import os,json; c=sorted(os.sched_getaffinity(0)); assert len(c)>=10,c; print(json.dumps([c[i:i+2] for i in range(0,10,2)]))")
    exec "$1" scripts/run_sab_reference_invariance.py run
' _ "$EGAB_PY"
