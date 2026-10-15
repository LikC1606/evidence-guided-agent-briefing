#!/usr/bin/env bash
#SBATCH --job-name=sab-paper-scoring
#SBATCH --account=zhangyue
#SBATCH --partition=zhangyuelab
#SBATCH --nodelist=nv-h100-022
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=12
#SBATCH --hint=nomultithread
#SBATCH --mem=64G
#SBATCH --time=24:00:00
#SBATCH --output=/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/artifacts/sab-paper-reproduction-20261013/scoring-slurm-%j.log

set -euo pipefail
umask 077
EGAB_PROJECT=/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing
EGAB_PY=/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/.conda/envs/air-p100/bin/python
EGAB_PAPER_ROOT="$EGAB_PROJECT/artifacts/sab-paper-reproduction-20261013"
export EGAB_PAPER_PROXY=http://127.0.0.1:18487
export EGAB_PAPER_CONTAINER_ROOT="/tmp/sab-paper-${SLURM_JOB_ID}"
export EGAB_PAPER_DOCKER="$EGAB_PAPER_CONTAINER_ROOT/docker"
export XDG_RUNTIME_DIR="$EGAB_PAPER_CONTAINER_ROOT/xdg"
unset HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy
mkdir -p "$XDG_RUNTIME_DIR"
chmod 700 "$XDG_RUNTIME_DIR"
cat > "$EGAB_PAPER_DOCKER" <<'WRAPPER'
#!/usr/bin/env bash
exec /storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/.conda/envs/air-p100/bin/python /storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/scripts/sab_paper_cached_podman.py "$@"
WRAPPER
chmod 700 "$EGAB_PAPER_DOCKER"
cleanup() {
    local egab_paper_ids
    egab_paper_ids=$("$EGAB_PAPER_DOCKER" ps -q 2>/dev/null) || egab_paper_ids=''
    if [[ -n "$egab_paper_ids" ]]; then
        "$EGAB_PAPER_DOCKER" rm -f $egab_paper_ids >/dev/null 2>&1 || true
    fi
    if [[ -n "${EGAB_PAPER_RELAY_PID:-}" ]]; then
        kill "$EGAB_PAPER_RELAY_PID" 2>/dev/null || true
    fi
}
trap cleanup EXIT
ssh -i /storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/.ssh/id_ed25519_shared_egress_login01_24889 \
    -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=accept-new -o ExitOnForwardFailure=yes \
    -o ServerAliveInterval=30 -N -L 127.0.0.1:18487:127.0.0.1:24889 login01 \
    >"$EGAB_PAPER_ROOT/scoring-relay-${SLURM_JOB_ID}.log" 2>&1 &
EGAB_PAPER_RELAY_PID=$!
cd "$EGAB_PROJECT"
export HTTP_PROXY="$EGAB_PAPER_PROXY"
export HTTPS_PROXY="$EGAB_PAPER_PROXY"
export http_proxy="$EGAB_PAPER_PROXY"
export https_proxy="$EGAB_PAPER_PROXY"
export HF_HOME="$EGAB_PAPER_ROOT/scoring/hf-cache"
export HF_HUB_DISABLE_XET=1
export CUDA_VISIBLE_DEVICES=''
"$EGAB_PY" - <<'PY'
import socket,time
deadline=time.monotonic()+15
while True:
    try:
        with socket.create_connection(('127.0.0.1',18487),timeout=1):break
    except OSError:
        if time.monotonic()>deadline:raise RuntimeError('proxy forwarding failed')
        time.sleep(.25)
PY
"$EGAB_PAPER_DOCKER" load -i artifacts/egab-future-work-refresh-20261012/execution/role-mapping/h100-coverage-image.tar
srun --ntasks=1 --cpus-per-task=12 --cpu-bind=cores \
    "$EGAB_PAPER_ROOT/runtime/miniconda/envs/sci-agent/bin/python" \
    scripts/run_sab_paper_scoring.py "${EGAB_SCORING_MODE:-supervise}"
