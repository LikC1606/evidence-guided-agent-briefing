#!/usr/bin/env python3
"""Resume the frozen cohort on node 022 using CPU resources only."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import uuid

import requests
import run_sab_role_mapping as experiment


def require_allocation():
    assert os.environ.get('SLURM_JOB_ID'), 'Slurm allocation required'
    assert socket.gethostname().split('.')[0] == 'nv-h100-022', 'experiments must run on node 022'
    pairs = json.loads(os.environ['EGAB_H100_CPU_PAIRS'])
    assert len(pairs) == experiment.WORKERS and len({c for pair in pairs for c in pair}) == 12
    return pairs


def execute(row, job, command, evaluation=False, *, timeout=900):
    pairs = require_allocation()
    sab = experiment.sab
    cpus = pairs[int(os.environ.get('EGAB_ROLE_SHARD', '0'))]
    name = f"egab-role-{os.environ['SLURM_JOB_ID']}-{os.getpid()}-{uuid.uuid4().hex[:8]}"
    args = [str(sab.DOCKER), 'run', '--name', name, '--rm', '--pull', 'never', '--cgroups', 'disabled',
            '--network', 'none', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
            '-v', str(job) + ':/work:rw', '-v', str(sab.BENCHMARK / 'datasets' / sab.folder(row)) +
            ':/work/benchmark/datasets/' + sab.folder(row) + ':ro', '-w', '/work']
    if evaluation:
        args += ['-v', str(sab.BENCHMARK / 'eval_programs') + ':/work/benchmark/eval_programs:ro']
    limit = ('import os,resource,sys; '
             f'os.sched_setaffinity(0,{cpus!r}); '
             'resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,4*1024**3)); '
             'os.execvp(sys.argv[1],sys.argv[1:])')
    args += [experiment.coverage.IMAGE, 'python', '-c', limit] + command
    started = time.monotonic()
    record = {'container': name, 'cpus': cpus, 'host': socket.gethostname(),
              'slurm_job_id': os.environ['SLURM_JOB_ID'], 'evaluation': evaluation,
              'timeout_seconds': timeout}
    try:
        process = subprocess.run(args, capture_output=True, timeout=timeout)
        record['exit_code'] = process.returncode
        return process
    except subprocess.TimeoutExpired:
        record['timed_out'] = True
        cleanup = subprocess.run([str(sab.DOCKER), 'rm', '-f', name], capture_output=True, timeout=20)
        record['cleanup_exit'] = cleanup.returncode
        check = subprocess.run([str(sab.DOCKER), 'container', 'exists', name], capture_output=True, timeout=10)
        record['container_absent'] = check.returncode == 1
        raise
    finally:
        record['seconds'] = time.monotonic() - started
        sab.write(job / 'runtime' / (name + '.json'), record)


def run():
    pairs = require_allocation()
    sab, out = experiment.sab, experiment.OUT
    sab.DOCKER = Path(os.environ['EGAB_H100_DOCKER'])
    sab.BENCHMARK = experiment.coverage.VISIBLE_BENCHMARK
    experiment.execute = execute
    relay = os.environ.get('EGAB_MODEL_RELAY_BASE', experiment.sab.BASE)
    proxy = os.environ.get('EGAB_MODEL_HTTP_PROXY')
    recorded_engine = experiment.native.RecordedEngine

    class RoutedEngine(recorded_engine):
        def __init__(self, job):
            super().__init__(job)
            if proxy:
                self.session.proxies.update({'http': proxy, 'https': proxy})
            original_post = self.session.post

            def post(url, **kwargs):
                assert url.startswith(experiment.sab.BASE + '/')
                return original_post(relay + url[len(experiment.sab.BASE):], **kwargs)

            self.session.post = post

    experiment.native.RecordedEngine = RoutedEngine
    mode = sys.argv[1]
    if mode == 'infer':
        experiment.infer(int(sys.argv[2]))
        return
    assert mode == 'supervise'
    assert os.environ.get('WESTLAKEHPC_API_KEY'), 'model credential not inherited'
    # Fail before creating scientific outcomes if node egress/relay is broken.
    session = requests.Session()
    session.trust_env = False
    if proxy:
        session.proxies.update({'http': proxy, 'https': proxy})
    response = session.get(relay + '/models', headers={
        'Authorization': 'Bearer ' + os.environ['WESTLAKEHPC_API_KEY']}, timeout=20)
    assert response.status_code == 200, f'model connectivity preflight HTTP {response.status_code}'
    row = next(r for r in sab.read(sab.ROOT / 'primary/sab-verified-all.json') if r['instance_id'] == 22)
    smoke = out / 'h100-runtime-check' / os.environ['SLURM_JOB_ID']
    sab.setup(smoke)
    process = execute(row, smoke, ['python', '-c', 'import os,json; print(json.dumps(sorted(os.sched_getaffinity(0))))'])
    assert process.returncode == 0, process.stderr.decode(errors='replace')[-1000:]
    assert json.loads(process.stdout) == pairs[0]
    try:
        execute(row, smoke, ['python', '-c', 'import time; time.sleep(30)'], timeout=2)
    except subprocess.TimeoutExpired:
        pass
    else:
        raise AssertionError('timeout verification did not time out')
    checks = [sab.read(p) for p in smoke.glob('runtime/*.json')]
    assert any(c.get('timed_out') and c.get('container_absent') for c in checks)
    state = {'host': socket.gethostname(), 'slurm_job_id': os.environ['SLURM_JOB_ID'], 'pid': os.getpid(),
             'cpu_pairs': pairs, 'gpus_requested': 0, 'model_connectivity_passed': True, 'preflight_passed': True,
             'timeout_cleanup_verified': True, 'started_unix': time.time(),
             'frozen_protocol_sha256': sab.checksum(out / 'protocol.json'),
             'adapter_sha256': sab.checksum(Path(__file__)),
             'completed_before_resume': len(list(out.glob('jobs/*/*/*/result.json'))),
             'runtime_change': 'User-selected node 022, CPU-only allocation, node-local container store and Slurm CPU affinity. Model traffic goes through an SSH transport relay to the same configured service; evidence, model, budget and scoring unchanged.'}
    sab.write(out / 'h100-supervisor.json', state)
    print(json.dumps(state), flush=True)
    children, logs = [], []
    for shard in range(experiment.WORKERS):
        log = (out / f'h100-shard-{shard}.log').open('ab')
        logs.append(log)
        children.append(subprocess.Popen([sys.executable, str(Path(__file__).resolve()), 'infer', str(shard)],
                                         stdout=log, stderr=subprocess.STDOUT))
    codes = [child.wait() for child in children]
    for log in logs:
        log.close()
    sab.write(out / 'h100-workers-complete.json', {'exit_codes': codes, 'completed_unix': time.time(),
                                                 'slurm_job_id': os.environ['SLURM_JOB_ID']})
    experiment.analyze()
    if any(codes):
        raise SystemExit(1)


if __name__ == '__main__':
    run()
