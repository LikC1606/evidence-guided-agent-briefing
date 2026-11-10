"""Exercise 108 native resets in one isolated process without model calls."""
import hashlib
import json
import os
from pathlib import Path
import random
import sys
import time

root = Path(__file__).resolve().parent
sys.path.insert(0, str(root / "source"))
from scripts import benchmark_alfworld as benchmark

plan = json.loads((root / "plan.json").read_text())
expected = {r["task"]: r["initial_observation_sha256"] for r in
            json.loads((root / "capacity-expected-observations.json").read_text())["records"]}
host = benchmark.verify_inputs(plan)
builder, _ = host.environment_builder(plan)
tasks = {task["id"]: task for task in plan["tasks"]}
records = []
started = time.monotonic()
initial = os.statvfs("/tmp")
for index, scheduled in enumerate(plan["schedule"], 1):
    task = tasks[scheduled["task"]]
    random.seed(int(hashlib.sha256(task["id"].encode()).hexdigest()[:8], 16))
    path = Path(plan["pilot_root"]) / "data" / task["gamefile"]
    builder.game_files = [str(path)]
    env = builder.init_env(batch_size=1)
    try:
        observations, info = env.reset()
        assert Path(info["extra.gamefile"][0]).resolve() == path.resolve()
        observed = hashlib.sha256(observations[0].encode()).hexdigest()
        assert observed == expected[task["id"]]
    finally:
        env.close()
    space = os.statvfs("/tmp")
    records.append({"schedule_index": index, "task": task["id"], "arm": scheduled["arm"],
                    "initial_observation_sha256": observed,
                    "tmp_free_bytes": space.f_bavail * space.f_frsize})
    if index % 12 == 0:
        print(json.dumps({"resets": index, "tmp_free_bytes": records[-1]["tmp_free_bytes"]}), flush=True)
result = {"status": "ok", "episodes_reset": len(records), "model_calls": 0,
          "scope": "One process, full frozen 108-episode schedule, reset and close only.",
          "tmp_total_bytes": initial.f_blocks * initial.f_frsize,
          "tmp_initial_free_bytes": initial.f_bavail * initial.f_frsize,
          "tmp_minimum_free_bytes": min(r["tmp_free_bytes"] for r in records),
          "seconds": time.monotonic() - started, "records": records}
benchmark.write_new(root / "capacity-probe.json", result)
print(json.dumps({k: v for k, v in result.items() if k != "records"}), flush=True)
