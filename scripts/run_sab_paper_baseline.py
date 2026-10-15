#!/usr/bin/env python3
"""Call official run_infer.main; adapt only provider, local data and process isolation."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
from types import SimpleNamespace
import uuid

SCRIPT = Path(__file__).resolve()
PROJECT = SCRIPT.parents[1]
ROOT = PROJECT / 'artifacts/sab-paper-reproduction-20261013'
UPSTREAM = ROOT / 'upstream'
BASE = 'http://47.114.62.223/v1'
IMAGE = 'localhost/egab-sab-coverage:20261013'


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + '\n')


def check_host():
    assert os.environ.get('SLURM_JOB_ID') and socket.gethostname().split('.')[0] == 'nv-h100-022'


def worker(arm, repeat, slot, preflight=False):
    check_host()
    from openai import OpenAI
    import httpx
    sys.path.insert(0, str(UPSTREAM))
    import agent
    import run_infer

    rows = json.loads((ROOT / 'annotations.json').read_text())
    assert len(rows) == 102
    run = ROOT / 'preflight' if preflight else ROOT / 'runs' / arm / str(repeat)
    run.mkdir(parents=True, exist_ok=True)
    for name in ['pred_results', 'benchmark']:
        (run / name).mkdir(exist_ok=True)
    dataset = run / 'benchmark/datasets'
    if not dataset.exists():
        dataset.mkdir()
    os.chdir(run)
    # A cancelled worker may already have appended complete trajectories.  The
    # official runner counts those lines and resumes at the next row; mirror
    # that state here so a restart never asks the model twice for a completed
    # task.
    existing_log = run / 'native-inference.jsonl'
    solved = len(existing_log.read_text().splitlines()) if existing_log.exists() else 0
    assert 0 <= solved <= len(rows)
    state = {'row_index': solved, 'call_index': 0, 'process_index': 0}
    cpu_pair = json.loads(os.environ['EGAB_PAPER_CPU_PAIRS'])[slot]

    class Engine:
        def __init__(self, name):
            self.llm_engine_name = name
            self.client = OpenAI(api_key=os.environ['WESTLAKEHPC_API_KEY'], base_url=BASE,
                max_retries=10, timeout=120,
                http_client=httpx.Client(proxy=os.environ['EGAB_PAPER_PROXY'], trust_env=False))

        def respond(self, messages, temperature, top_p):
            if preflight:
                raise RuntimeError('Native installation/execution probe failed; no model call was made')
            state['call_index'] += 1
            row = rows[state['row_index']]
            call = run / 'tasks' / str(row['instance_id']) / 'calls' / f"{state['call_index']:02d}"
            request = {'model': 'deepseek', 'messages': messages, 'temperature': temperature,
                       'top_p': top_p, 'max_tokens': 2000, 'frequency_penalty': 0, 'presence_penalty': 0}
            if (call / 'response.json').exists():
                assert json.loads((call / 'request.json').read_text()) == request, 'Recovery request differs from recorded request'
                response = json.loads((call / 'response.json').read_text())
                usage = response['usage']
                return response['choices'][0]['message']['content'], usage['prompt_tokens'], usage['completion_tokens']
            write(call / 'request.json', request)
            started = time.monotonic()
            response = self.client.chat.completions.create(**request)
            write(call / 'response.json', response.model_dump(mode='json'))
            write(call / 'timing.json', {'seconds': time.monotonic() - started})
            return response.choices[0].message.content, response.usage.prompt_tokens, response.usage.completion_tokens

    # The ScientificAgent source, install(), prompts, loop and early stop stay intact.
    agent.LLMEngine = Engine
    # Dollar pricing for this service is unknown; only actual tokens will be reported.
    agent.model_cost['deepseek/deepseek-chat'] = {'input_cost_per_token': 0, 'output_cost_per_token': 0}
    run_infer.load_dataset = lambda *args, **kwargs: rows

    def routed_process(args, **kwargs):
        assert args[0] == 'pipreqs' or args[:4] == ['conda', 'run', '-n', 'sci-agent-eval'], args
        state['process_index'] += 1
        folder = run / 'tasks' / str(rows[state['row_index']]['instance_id']) / 'processes' / f"{state['process_index']:03d}"
        folder.mkdir(parents=True, exist_ok=True)
        checkpoint = folder / 'runtime.json'
        if checkpoint.exists():
            previous = json.loads(checkpoint.read_text())
            assert previous['args'] == args, 'Recovery command differs from recorded command'
            if previous.get('timeout'):
                raise subprocess.TimeoutExpired(args, kwargs.get('timeout'))
            return subprocess.CompletedProcess(args, previous['exit_code'],
                       (folder / 'stdout.txt').read_bytes(), (folder / 'stderr.txt').read_bytes())
        # Preserve interrupted transport logs instead of overwriting evidence.
        if any(folder.iterdir()):
            interrupted = folder / ('interrupted-' + str(os.environ['SLURM_JOB_ID']))
            interrupted.mkdir(exist_ok=True)
            for name in ['stdout.txt', 'stderr.txt', 'exit.json', 'transport.log']:
                if (folder / name).exists():
                    shutil.move(str(folder / name), str(interrupted / name))
        rel = str(folder.relative_to(run))
        execution = args[:5] == ['conda', 'run', '-n', 'sci-agent-eval', 'python']
        name = 'sab-paper-' + uuid.uuid4().hex[:12]
        prefix = ROOT / 'runtime/miniconda'
        command = [os.environ['EGAB_PAPER_DOCKER'], 'run', '--name', name, '--rm', '--pull', 'never',
                   '--cgroups', 'disabled', '--network', 'host',
                   '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
                   '-v', str(run) + ':/work:rw', '-v', str(run / 'envs') + ':' + str(run / 'envs') + ':rw',
                   '-v', str(prefix) + ':' + str(prefix) + ':ro',
                   '-v', str(ROOT / 'official-release/benchmark/datasets') + ':/work/benchmark/datasets:ro',
                   '-v', str(ROOT / 'pip-cache') + ':/pip-cache:rw', '-w', '/work',
                   '-e', 'PATH=' + str(prefix / 'bin') + ':' + str(prefix / 'envs/sci-agent/bin') + ':/usr/local/bin:/usr/bin:/bin',
                   '-e', 'CONDA_ENVS_PATH=' + str(run / 'envs'), '-e', 'PYTHONPATH=.', '-e', 'PIP_CACHE_DIR=/pip-cache']
        command += ['-e', 'HTTP_PROXY=' + os.environ['EGAB_PAPER_PROXY'],
                    '-e', 'HTTPS_PROXY=' + os.environ['EGAB_PAPER_PROXY']]
        # Capture the inner command separately so Podman warnings never become agent feedback.
        inner = ('import os,sys,subprocess,json; os.sched_setaffinity(0,' + repr(cpu_pair) + '); '
                 'p=' + repr('/work/' + rel) + '; '
                 "out=open(p+'/stdout.txt','wb'); err=open(p+'/stderr.txt','wb'); "
                 "r=subprocess.run(sys.argv[1:],stdout=out,stderr=err); out.close(); err.close(); "
                 "open(p+'/exit.json','w').write(json.dumps({'exit_code':r.returncode})); sys.exit(r.returncode)")
        command += [IMAGE, 'python', '-c', inner] + args
        started = time.monotonic()
        try:
            with (folder / 'transport.log').open('wb') as log:
                result = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=kwargs.get('timeout'))
        except subprocess.TimeoutExpired:
            subprocess.run([os.environ['EGAB_PAPER_DOCKER'], 'rm', '-f', name],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
            write(folder / 'runtime.json', {'args': args, 'timeout': True, 'seconds': time.monotonic() - started})
            raise
        if not (folder / 'exit.json').exists():
            raise RuntimeError('Container transport failed; see ' + str(folder / 'transport.log'))
        code = json.loads((folder / 'exit.json').read_text())['exit_code']
        stdout, stderr = (folder / 'stdout.txt').read_bytes(), (folder / 'stderr.txt').read_bytes()
        write(folder / 'runtime.json', {'args': args, 'exit_code': code, 'seconds': time.monotonic() - started,
                                       'call_index': state['call_index'], 'scientific_execution': execution})
        return subprocess.CompletedProcess(args, code, stdout, stderr)

    agent.subprocess = SimpleNamespace(run=routed_process, TimeoutExpired=subprocess.TimeoutExpired)
    if preflight:
        probe = agent.ScienceAgent('deepseek/deepseek-chat', use_self_debug=True)
        # Read-only provider check, followed by the actual unmodified install/step.
        available = probe.llm_engine.client.models.list()
        write(ROOT / 'provider-preflight.json', {'connectivity_passed': True, 'model_count': len(available.data),
                         'base_url': BASE, 'model_calls': 0})
        (run / 'pred_programs').mkdir(exist_ok=True)
        (run / 'pred_programs/runtime_probe.py').write_text(
            'import json,sys,importlib.util\nfrom pathlib import Path\n'
            'assert sys.version_info[:2] == (3,10)\n'
            'assert importlib.util.find_spec("numpy") is None\n'
            'Path("pred_results/runtime_probe.json").write_text(json.dumps({"python":"3.10","numpy_preinstalled":False}))\n')
        halt, _ = probe.step('pred_programs/runtime_probe.py', 'pred_results/runtime_probe.json')
        assert halt and (run / 'pred_results/runtime_probe.json').exists()
        phases = [json.loads(p.read_text()) for p in (run / 'tasks').glob('*/processes/*/runtime.json')]
        assert any(p['args'][0] == 'pipreqs' for p in phases)
        assert any('pip-compile' in p['args'] for p in phases)
        assert any('pip-sync' in p['args'] for p in phases)
        assert any(p['scientific_execution'] and p['exit_code'] == 0 for p in phases)
        write(ROOT / 'native-runtime-preflight.json', {'passed': True, 'model_calls': 0,
                'native_install_called': True, 'pipreqs_compile_sync_executed': True,
                'python': '3.10', 'numpy_preinstalled': False, 'processes': len(phases)})
        return
    original_solve = agent.ScienceAgent.solve_task

    def audited_solve(self, task, out_fname):
        row = rows[state['row_index']]
        assert task['task_inst'] == row['task_inst']
        state['call_index'] = state['process_index'] = 0
        folder = run / 'tasks' / str(row['instance_id'])
        write(run / 'progress.json', {'completed': state['row_index'], 'current_id': row['instance_id'],
                                     'arm': arm, 'repeat': repeat})
        started = time.monotonic()
        output_preexisted = Path(row['output_fname']).exists()
        trajectory = original_solve(self, task, out_fname)
        write(folder / 'trajectory.json', {k: v for k, v in trajectory.items() if k != 'cost'})
        shutil.copyfile(out_fname, folder / 'program.py')
        saved = Path(row['output_fname'])
        if saved.is_file():
            target = folder / row['output_fname']
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(saved, target)
        write(folder / 'generation.json', {'id': row['instance_id'], 'arm': arm, 'repeat': repeat,
                  'calls': state['call_index'], 'output_exists': saved.exists(),
                  'output_preexisted': output_preexisted, 'elapsed_seconds': time.monotonic() - started,
                  'scope': 'Generation record only; output existence is not scientific accuracy.'})
        state['row_index'] += 1
        return trajectory

    agent.ScienceAgent.solve_task = audited_solve
    args = SimpleNamespace(llm_engine_name='deepseek/deepseek-chat', context_cutoff=28000,
            use_self_debug=True, use_knowledge=arm == 'with_knowledge', datasets_path='benchmark/datasets/',
            out_fpath='pred_programs/', log_fname='native-inference.jsonl')
    existing_log = run / args.log_fname
    if existing_log.exists():
        solved = len(existing_log.read_text().splitlines())
        assert solved == state['row_index']
        for index in range(solved):
            folder = run / 'tasks' / str(rows[index]['instance_id'])
            assert (folder / 'generation.json').exists() and (folder / 'program.py').exists()
    try:
        run_infer.main(args)
    finally:
        # The upstream main clears pred_programs even on resume.  Restore the
        # saved programs for rows it skipped so official scoring sees all rows.
        for row in rows[:solved]:
            shutil.copyfile(run / 'tasks' / str(row['instance_id']) / 'program.py',
                            run / 'pred_programs' / ('pred_' + row['gold_program_name']))
    write(run / 'progress.json', {'completed': 102, 'arm': arm, 'repeat': repeat, 'generation_complete': True})


def supervise():
    check_host()
    assert (ROOT / 'environment-ready.json').exists() and (ROOT / 'benchmark-ready.json').exists()
    protocol = json.loads((ROOT / 'protocol.json').read_text())
    assert hashlib.sha256((UPSTREAM / 'agent.py').read_bytes()).hexdigest() == protocol['agent_sha256']
    (ROOT / 'pip-cache').mkdir(exist_ok=True)
    write(ROOT / 'generation-runtime.json', {'host': socket.gethostname(), 'job_id': os.environ['SLURM_JOB_ID'],
                'cpu_pairs': json.loads(os.environ['EGAB_PAPER_CPU_PAIRS']), 'gpu_count': 0, 'started_unix': time.time()})
    try:
        worker('without_knowledge', 0, 0, preflight=True)
    finally:
        os.chdir(PROJECT)
    processes, logs = [], []
    for slot, (arm, repeat) in enumerate((a, r) for a in protocol['arms'] for r in range(3)):
        log = (ROOT / f'worker-{arm}-{repeat}.log').open('ab')
        logs.append(log)
        processes.append(subprocess.Popen([sys.executable, str(SCRIPT), 'worker',
                         '--arm', arm, '--repeat', str(repeat), '--slot', str(slot)], stdout=log, stderr=subprocess.STDOUT))
    codes = [p.wait() for p in processes]
    for log in logs:
        log.close()
    completed = len(list((ROOT / 'runs').glob('*/*/tasks/*/generation.json')))
    write(ROOT / 'generation-complete.json', {'exit_codes': codes, 'completed': completed, 'expected': 612,
             'complete': completed == 612 and not any(codes), 'scoring_complete': False,
             'scope': 'Native baseline generation; official evaluation is a separate required stage.'})
    if any(codes):
        raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['worker', 'supervise'])
    parser.add_argument('--arm', choices=['with_knowledge', 'without_knowledge'])
    parser.add_argument('--repeat', type=int)
    parser.add_argument('--slot', type=int)
    args = parser.parse_args()
    if args.mode == 'worker':
        worker(args.arm, args.repeat, args.slot)
    else:
        supervise()
