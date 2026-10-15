#!/usr/bin/env bash
#SBATCH --job-name=egab-generated-checks
#SBATCH --account=zhangyue
#SBATCH --partition=zhangyuelab
#SBATCH --nodelist=nv-h100-022
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=12
#SBATCH --hint=nomultithread
#SBATCH --mem=32G
#SBATCH --time=08:00:00
#SBATCH --output=/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/artifacts/egab-future-work-refresh-20261012/execution/generated-checks/slurm-%j.log

set -euo pipefail
umask 077
EGAB_PROJECT=/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing
EGAB_PY=/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/.conda/envs/air-p100/bin/python
EGAB_OUT="$EGAB_PROJECT/artifacts/egab-future-work-refresh-20261012/execution/generated-checks"
export EGAB_CHECK_CONTAINER_ROOT="/tmp/egab-generated-checks-${SLURM_JOB_ID}"
export EGAB_CHECK_DOCKER="$EGAB_CHECK_CONTAINER_ROOT/docker"
export XDG_RUNTIME_DIR="$EGAB_CHECK_CONTAINER_ROOT/xdg"
export TIKTOKEN_CACHE_DIR="$EGAB_PROJECT/artifacts/egab-future-work-refresh-20261012/execution/role-mapping/tiktoken-cache"
unset HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy
mkdir -p "$EGAB_CHECK_CONTAINER_ROOT" "$XDG_RUNTIME_DIR"
chmod 700 "$EGAB_CHECK_CONTAINER_ROOT" "$XDG_RUNTIME_DIR"
cd "$EGAB_PROJECT"
cat > "$EGAB_CHECK_DOCKER" <<'WRAPPER'
#!/usr/bin/env bash
exec /usr/bin/podman --root "$EGAB_CHECK_CONTAINER_ROOT/storage" --runroot "$EGAB_CHECK_CONTAINER_ROOT/run" --storage-opt overlay.ignore_chown_errors=true "$@"
WRAPPER
chmod 700 "$EGAB_CHECK_DOCKER"
cleanup() {
    local egab_ids
    egab_ids=$("$EGAB_CHECK_DOCKER" ps -q 2>/dev/null) || egab_ids=''
    if [[ -n "$egab_ids" ]]; then
        "$EGAB_CHECK_DOCKER" rm -f $egab_ids >/dev/null 2>&1 || true
    fi
    if [[ -n "${EGAB_RELAY_PID:-}" ]]; then
        kill "$EGAB_RELAY_PID" 2>/dev/null || true
    fi
}
trap cleanup EXIT
export EGAB_MODEL_HTTP_PROXY=http://127.0.0.1:18473
ssh -i /storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/.ssh/id_ed25519_shared_egress_login01_24889 \
    -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o ExitOnForwardFailure=yes \
    -o ServerAliveInterval=30 -N -L 127.0.0.1:18473:127.0.0.1:24889 login01 \
    >"$EGAB_OUT/relay-${SLURM_JOB_ID}.log" 2>&1 &
EGAB_RELAY_PID=$!
"$EGAB_PY" - <<'PY'
import socket, time
deadline = time.monotonic() + 15
while True:
    try:
        with socket.create_connection(('127.0.0.1', 18473), timeout=1):
            break
    except OSError:
        if time.monotonic() >= deadline:
            raise RuntimeError('model relay did not start')
        time.sleep(.25)
PY
"$EGAB_CHECK_DOCKER" load -i artifacts/egab-future-work-refresh-20261012/execution/role-mapping/h100-coverage-image.tar
srun --ntasks=1 --cpus-per-task=12 --cpu-bind=cores bash -c '
    set -euo pipefail
    export EGAB_CHECK_CPU_PAIRS
    EGAB_CHECK_CPU_PAIRS=$("$1" -c "import os,json; c=sorted(os.sched_getaffinity(0)); assert len(c)>=12,c; print(json.dumps([c[i:i+2] for i in range(0,12,2)]))")
    exec "$1" scripts/run_sab_generated_checks.py run
' _ "$EGAB_PY"
