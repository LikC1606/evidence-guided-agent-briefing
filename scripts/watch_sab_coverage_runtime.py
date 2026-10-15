#!/usr/bin/env python3
"""Reap this cohort's containers after the frozen 900s client timeout."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import time

import run_sab_task_coverage as experiment

OUT, DOCKER = experiment.OUT, str(experiment.sab.DOCKER)
CORES = sorted(os.sched_getaffinity(0))[-6:]


def worker_alive(pid):
    path = Path('/proc') / str(pid) / 'stat'
    return path.exists() and path.read_text().split()[2] != 'Z'


def spread_cores(row, source):
    relative = Path(source).relative_to(OUT / 'jobs')
    iid, repeat, arm = relative.parts[:3]
    shard = ((int(iid) * experiment.REPEATS + int(repeat)) * 2 +
             ['original', 'public_api'].index(arm)) % 3
    cpus = set(CORES[shard * 2:shard * 2 + 2])
    assert len(cpus) == 2
    pid = row['State']['Pid']
    if not pid:
        return
    # Apply the same pair to extant threads and joblib descendants. Future
    # children inherit the allocation. Only descendants of this cohort's
    # inspected container PID are affected.
    edges = {}
    for status in Path('/proc').glob('[0-9]*/stat'):
        try:
            fields = status.read_text().rsplit(')', 1)[1].split()
            edges.setdefault(int(fields[1]), []).append(int(status.parent.name))
        except (OSError, ValueError, IndexError):
            continue
    descendants, queue = [], [pid]
    while queue:
        parent = queue.pop()
        descendants.append(parent)
        queue.extend(edges.get(parent, []))
    changed = 0
    for child in descendants:
        for thread in (Path('/proc') / str(child) / 'task').glob('[0-9]*'):
            try:
                tid = int(thread.name)
                if os.sched_getaffinity(tid) != cpus:
                    os.sched_setaffinity(tid, cpus)
                    changed += 1
            except (OSError, ValueError):
                continue
    if changed:
        with (OUT / 'cpu-allocation-repair.jsonl').open('a') as handle:
            handle.write(json.dumps({'job': str(relative), 'container': row['Id'], 'cores': sorted(cpus),
                                     'threads_changed': changed,
                                     'time': datetime.now(timezone.utc).isoformat()}) + '\n')


def sweep():
    process = subprocess.run([DOCKER, 'ps', '-q'], capture_output=True, text=True, check=True)
    for cid in process.stdout.split():
        inspected = subprocess.run([DOCKER, 'inspect', cid], capture_output=True, text=True)
        if inspected.returncode:
            continue
        row = json.loads(inspected.stdout)[0]
        sources = [m['Source'] for m in row['Mounts'] if m.get('Destination') == '/work' and
                   str(OUT / 'jobs') + '/' in m.get('Source', '')]
        if not sources:
            continue
        spread_cores(row, sources[0])
        started = datetime.fromisoformat(row['State']['StartedAt'].replace('Z', '+00:00'))
        age = (datetime.now(timezone.utc) - started).total_seconds()
        # Client already sends native timeout feedback at 900s. A small grace
        # period avoids changing the live client's return path near its limit.
        if age < 920:
            continue
        stopped = subprocess.run([DOCKER, 'rm', '-f', cid], capture_output=True, text=True)
        record = {'container': cid, 'job': str(Path(sources[0]).relative_to(OUT)),
                  'age_seconds': round(age), 'removed': stopped.returncode == 0,
                  'time': datetime.now(timezone.utc).isoformat()}
        with (OUT / 'timeout-cleanup.jsonl').open('a') as handle:
            handle.write(json.dumps(record) + '\n')
        print(json.dumps(record), flush=True)


if __name__ == '__main__':
    workers = experiment.sab.read(OUT / 'workers.json')
    while any(worker_alive(w['pid']) for w in workers):
        sweep()
        time.sleep(30)
    sweep()
    subprocess.run(['/storage/zhangyueLab/wengyixuan/ssh_gpu/workspaces/lzh/.conda/envs/air-p100/bin/python',
                    str(Path(__file__).with_name('analyze_sab_task_coverage.py'))], check=True)
