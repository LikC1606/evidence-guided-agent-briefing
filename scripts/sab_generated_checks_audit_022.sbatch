#!/usr/bin/env bash
#SBATCH --job-name=egab-check-oracles
#SBATCH --account=zhangyue
#SBATCH --partition=zhangyuelab
#SBATCH --nodelist=nv-h100-022
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --hint=nomultithread
#SBATCH --mem=4G
#SBATCH --time=00:05:00
#SBATCH --output=/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing/artifacts/egab-future-work-refresh-20261012/execution/generated-checks/oracle-audit/slurm-%j.log

set -euo pipefail
umask 077
EGAB_PROJECT=/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/evidence-guided-agent-briefing
EGAB_AUDIT_STORE="/tmp/egab-check-oracles-${SLURM_JOB_ID}"
export XDG_RUNTIME_DIR="$EGAB_AUDIT_STORE/xdg"
mkdir -p "$XDG_RUNTIME_DIR"
chmod 700 "$XDG_RUNTIME_DIR"
cd "$EGAB_PROJECT"
/usr/bin/podman --root "$EGAB_AUDIT_STORE/storage" --runroot "$EGAB_AUDIT_STORE/run" \
    --storage-opt overlay.ignore_chown_errors=true load \
    -i artifacts/egab-future-work-refresh-20261012/execution/role-mapping/h100-coverage-image.tar >/dev/null
srun --ntasks=1 --cpus-per-task=1 --cpu-bind=cores \
    /usr/bin/podman --root "$EGAB_AUDIT_STORE/storage" --runroot "$EGAB_AUDIT_STORE/run" \
    --storage-opt overlay.ignore_chown_errors=true run --rm --pull never --cgroups disabled \
    --network none --cap-drop ALL --security-opt no-new-privileges --uts host \
    -e SLURM_JOB_ID \
    -v "$EGAB_PROJECT/scripts/audit_sab_generated_checks.py:/audit_script.py:ro" \
    -v "$EGAB_PROJECT/artifacts/egab-future-work-refresh-20261012/execution/generated-checks/sources:/audit/sources:ro" \
    -v "$EGAB_PROJECT/artifacts/egab-future-work-refresh-20261012/execution/generated-checks/jobs:/audit/jobs:ro" \
    -v "$EGAB_PROJECT/artifacts/egab-future-work-refresh-20261012/execution/generated-checks/oracle-audit:/audit/oracle-audit:rw" \
    localhost/egab-sab-coverage:20261013 python /audit_script.py oracles
