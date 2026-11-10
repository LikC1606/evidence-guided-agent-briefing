"""Record the current fixed-image, single-device runtime before inference."""

from datetime import datetime, timezone
import json
from pathlib import Path
import subprocess

import prepare_replication as config

probe = '''
import json, os, shutil, subprocess, sys
import torch, transformers, alfworld, textworld
expected = "GPU-33381ed8-c897-351a-705f-998bd78f3cab"
assert os.environ["CUDA_VISIBLE_DEVICES"] == expected
assert torch.cuda.is_available() and torch.cuda.device_count() == 1
uuids = subprocess.check_output(["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True).splitlines()
assert uuids == [expected], uuids
value = (torch.arange(16, device="cuda:0", dtype=torch.float32) ** 2).sum().item()
assert value == 1240
free, total = torch.cuda.mem_get_info(0)
print(json.dumps({"status": "ok", "python": sys.version, "torch": torch.__version__,
    "transformers": transformers.__version__, "cuda": torch.version.cuda,
    "device_count": torch.cuda.device_count(), "device": torch.cuda.get_device_name(0),
    "visible_gpu_uuids": uuids,
    "visibility_environment": {k: os.environ.get(k) for k in ("CUDA_VISIBLE_DEVICES", "NVIDIA_VISIBLE_DEVICES")},
    "free_bytes": free, "total_bytes": total,
    "tmp_free_bytes": shutil.disk_usage("/tmp").free, "cuda_tensor_probe": value,
    "model_calls": 0}))
'''

started = datetime.now(timezone.utc).isoformat()
command = config.docker_command(config.CAMPAIGN, 120)
command[command.index('--name') + 1] += '-runtime-probe'
command[-2:] = ['-c', probe]
result = subprocess.run(command, capture_output=True, text=True)
record = {'started_at_utc': started, 'completed_at_utc': datetime.now(timezone.utc).isoformat(),
          'command': command, 'returncode': result.returncode,
          'stdout': result.stdout, 'stderr': result.stderr}
if result.returncode == 0:
    record['result'] = json.loads(result.stdout.strip().splitlines()[-1])
record['prior_probe_note'] = (
    'The runtime changes NVIDIA_VISIBLE_DEVICES to void after device injection. '
    'The requested flags remain pinned; validate actual CUDA count, visible GPU UUID and a CUDA operation.')
config.write_new(config.PREP / 'runtime-probe-validated.json', record)
print(json.dumps({k: v for k, v in record.items() if k in ('returncode', 'result', 'stderr')}))
raise SystemExit(result.returncode)
