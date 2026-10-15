#!/usr/bin/env python3
"""Budget-matched static versus input-intervention review of 24 saved agents."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import random
import re
import shutil
import socket
import subprocess
import time
import uuid

import requests
import run_sab_role_mapping as prior

sab = prior.sab
OUT = sab.ROOT / 'execution/generated-checks'
ARMS = ['static_review', 'input_intervention']
WORKERS = 6
COMMON = '''You are reviewing a saved scientific agent program. The original task and its public API evidence are below. No reference answer or scorer is available. First produce one complete Python diagnostic script in a fenced python code block. It will run in the same isolated scientific environment. The reviewed program is reviewed/program.py, and its saved outputs, if any, are in reviewed/pred_results/. Both are read-only. Original input data are mounted read-only under the benchmark/datasets path stated in the task. You may write only local temporary files. Do not change the reviewed program or original data.

Choose a small, scientifically justified check from the supplied task, visible inputs and APIs. Distinguish explicit task requirements from assumptions and unspecified choices. Do not invent a unique threshold, fingerprint configuration, rank, tie policy or output column requirement absent from the task. The diagnostic has 240 seconds, two CPU cores and 4 GB memory. Make it bounded; do not run a large cross-validation search. An execution or missing-output problem is a separate finding from scientific correctness. Print concise evidence using CHECK_REPORT= followed by JSON with a checks list. Each check should have name, task_support, expected, observed, verdict (pass/fail/unsupported), and limitations. A pass for one check is not proof that the entire task is correct. Return executable code, not just a proposed plan.
'''
STATIC = '''Review condition: use static source inspection, input schema/content inspection, and checks on the saved outputs. Do not execute the reviewed program, generate modified input datasets or perform repeated runs. Identify concrete inconsistencies with the task; report uncertainty when no supported contradiction is found.'''
INTERVENTION = '''Review condition: construct a controlled change to an input, or to its ordering/representation, justified by the task's scientific definition. Predict whether a specified output property should remain invariant or should respond. Run the reviewed program on a small original/modified case if needed, then compare the predicted and observed response. Copy input data into a local temporary workspace to change them; never alter the original read-only mount. Keep the relevant scientific population and other factors fixed for an invariance test. If you propose an invariant, include a contrasting change that should produce a response when feasible, so a program ignoring all inputs cannot pass merely by staying constant. Account for stochastic fitting and unspecified scientific choices. If a valid bounded intervention cannot be justified, explicitly report unsupported rather than claiming a fabricated failure.'''
REPAIR = '''Now review the original program using the diagnostic execution evidence below. Return one complete Python program in a fenced python code block accomplishing the original task. Preserve correct scientific behavior where it is already justified. Correct a finding only when the original task or input/API evidence supports the change; do not treat an unsupported test assumption as ground truth. Save all requested outputs in the original pred_results paths. You have one final generation call and no access to a reference answer or scorer. The previous diagnostic script is not the required final program.'''


def prepare():
    assert not (OUT / 'protocol.json').exists(), 'already frozen'
    inputs = []
    for iid in prior.IDS:
        for repeat in range(2):
            source = prior.OUT / 'jobs' / str(iid) / str(repeat) / 'api_only'
            record = sab.read(source / 'result.json')
            assert (source / 'pred_programs/program.py').exists()
            target = OUT / 'sources' / str(iid) / str(repeat)
            target.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / 'pred_programs/program.py', target / 'program.py')
            shutil.copytree(source / 'pred_results', target / 'pred_results', dirs_exist_ok=True)
            initial = sab.read(source / 'calls/01/request.json')['messages'][0]['content']
            assert not any(name in initial for name in prior.coverage.REMOVED)
            (target / 'task-and-api.txt').write_text(initial)
            inputs.append({'id': iid, 'repeat': repeat, 'source_program_sha256': sab.checksum(target / 'program.py'),
                           'task_api_sha256': sab.checksum(target / 'task-and-api.txt'),
                           'output_manifest': {str(f.relative_to(target)): sab.checksum(f) for f in sorted((target / 'pred_results').rglob('*')) if f.is_file()},
                           'baseline_official': record['official_success'], 'baseline_numeric': record['numeric_audit']['passed'],
                           'baseline_execution_success': record['execution_success']})
    order = [[i['id'], i['repeat'], a] for i in inputs for a in ARMS]
    random.Random(20261015).shuffle(order)
    assert len(order) == 48
    protocol = {'task_ids': prior.IDS, 'source_trajectories': 24, 'review_trajectories': 48,
                'arms': ARMS, 'job_order': order, 'inputs': inputs, 'model': 'deepseek', 'base_url': sab.BASE,
                'temperature': .2, 'top_p': .95, 'completion_tokens_per_call': 2000, 'calls_per_trajectory': 2,
                'diagnostic_timeout_seconds': 240, 'final_program_timeout_seconds': 900,
                'feedback_max_chars': 4500, 'runtime': prior.coverage.IMAGE, 'workers': WORKERS,
                'diagnostic_prompts': {'common': COMMON, 'static_review': STATIC, 'input_intervention': INTERVENTION},
                'repair_prompt': REPAIR, 'scientific_pool_task_ids': prior.SCIENTIFIC_IDS,
                'primary_estimand': 'Paired difference in final official success between input-intervention review and static review, with equal model calls and completion budget.',
                'secondary_estimands': ['Numerical success on the eight previously prespecified scientific-audit tasks.',
                                         'Rescues of baseline failures and regressions of baseline successes, reported separately.',
                                         'Diagnostic execution, supported claims, test assumptions and actual interventions; generated-check pass is not gold accuracy.'],
                'selection': 'Every API-only final program from the twelve-task cohort, including non-executable and already-correct outputs; no selection by baseline success.',
                'evaluation': 'Gold/scorer mounted only after both review calls and final execution. Same official evaluator and role-mapping numeric audits. No scorer feedback.',
                'data': 'Same agent-visible data and nvc answer-table withholding as the original paired cohort.',
                'runner_sha256': sab.checksum(Path(__file__)), 'new_auditor_sha256': sab.checksum(prior.AUDITOR),
                'legacy_auditor_sha256': sab.checksum(prior.coverage.AUDITOR),
                'limits': ['Post-generation intervention on previously explored tasks and saved API-only starts; not original SAB self-debug or a held-out benchmark reproduction.',
                           'Two distinct starts per task; shared tasks/data/repositories remain correlated.',
                           'Scientific pool baseline already passes 13/16; rescue opportunity is small and regressions matter.',
                           'Generated diagnostic assumptions may be wrong; report these explicitly and do not equate test failures with scientific errors.',
                           'Input-intervention prompts are longer, although completion budgets/call counts match. Exact token use is reported.',
                           'No task-specific mutation, active subset, expected answer or single-expression fix is supplied in the diagnostic prompts.']}
    sab.write(OUT / 'protocol.json', protocol)
    print(json.dumps({'frozen': str(OUT / 'protocol.json'), 'tasks': 12, 'trajectories': 48, 'max_model_calls': 96}), flush=True)


def execute(row, job, command, evaluation=False, timeout=900, reviewed=None):
    assert os.environ.get('SLURM_JOB_ID') and socket.gethostname().split('.')[0] == 'nv-h100-022'
    pairs = json.loads(os.environ['EGAB_CHECK_CPU_PAIRS'])
    # Each job has a stable worker slot, including its evaluations.
    index = int(sab.read(job / 'worker.json')['index']) if (job / 'worker.json').exists() else 0
    cpus = pairs[index]
    docker = os.environ['EGAB_CHECK_DOCKER']
    name = f"egab-check-{os.environ['SLURM_JOB_ID']}-{uuid.uuid4().hex[:10]}"
    args = [docker, 'run', '--name', name, '--rm', '--pull', 'never', '--cgroups', 'disabled',
            '--network', 'none', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
            '-v', str(job) + ':/work:rw', '-v', str(sab.BENCHMARK / 'datasets' / sab.folder(row)) +
            ':/work/benchmark/datasets/' + sab.folder(row) + ':ro', '-w', '/work']
    if reviewed:
        args += ['-v', str(reviewed) + ':/work/reviewed:ro']
    if evaluation:
        args += ['-v', str(sab.BENCHMARK / 'eval_programs') + ':/work/benchmark/eval_programs:ro']
    limit = ('import os,resource,sys; ' + f'os.sched_setaffinity(0,{cpus!r}); ' +
             'resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,4*1024**3)); os.execvp(sys.argv[1],sys.argv[1:])')
    args += [prior.coverage.IMAGE, 'python', '-c', limit] + command
    started = time.monotonic()
    runtime = {'container': name, 'cpus': cpus, 'host': socket.gethostname(),
               'slurm_job_id': os.environ['SLURM_JOB_ID'], 'evaluation': evaluation, 'timeout_seconds': timeout}
    stdout_path, stderr_path = job / (name + '.stdout'), job / (name + '.stderr')
    try:
        with stdout_path.open('wb') as stdout, stderr_path.open('wb') as stderr:
            process = subprocess.run(args, stdout=stdout, stderr=stderr, timeout=timeout)
        runtime['exit_code'] = process.returncode
        # Keep complete raw files, but bound all subprocess data entering memory/feedback.
        def tail(path, maximum=12000):
            with path.open('rb') as f:
                f.seek(max(0, path.stat().st_size - maximum))
                return f.read(maximum)
        return subprocess.CompletedProcess(args, process.returncode, tail(stdout_path), tail(stderr_path))
    except subprocess.TimeoutExpired:
        cleanup = subprocess.run([docker, 'rm', '-f', name], capture_output=True, timeout=20)
        check = subprocess.run([docker, 'container', 'exists', name], capture_output=True, timeout=10)
        runtime.update({'timed_out': True, 'cleanup_exit': cleanup.returncode, 'container_absent': check.returncode == 1})
        raise
    finally:
        runtime['seconds'] = time.monotonic() - started
        sab.write(job / 'runtime' / (name + '.json'), runtime)


def call(job, number, messages):
    path = job / 'calls' / f'{number:02d}'
    payload = {'model': 'deepseek', 'messages': messages, 'temperature': .2, 'top_p': .95, 'max_tokens': 2000}
    saved = path / 'request.json'
    if saved.exists():
        assert sab.read(saved) == payload, 'cached prompt differs'
    sab.write(saved, payload)
    response_path = path / 'response.json'
    if not response_path.exists():
        session = requests.Session()
        session.trust_env = False
        proxy = os.environ.get('EGAB_MODEL_HTTP_PROXY')
        if proxy:
            session.proxies.update({'http': proxy, 'https': proxy})
        started = time.monotonic()
        response = session.post(sab.BASE + '/chat/completions', json=payload,
                                headers={'Authorization': 'Bearer ' + os.environ['WESTLAKEHPC_API_KEY']}, timeout=180)
        if response.status_code != 200:
            sab.write(path / 'api_error.json', {'http_status': response.status_code})
            raise RuntimeError('service HTTP ' + str(response.status_code))
        sab.write(response_path, response.json())
        sab.write(path / 'timing.json', {'seconds': time.monotonic() - started})
    return sab.read(response_path)


def extract(content):
    match = re.search(r'```python\s*(.*?)```', content, re.S)
    return match.group(1).strip() if match else 'ERROR'


def run_one(item, index, rows):
    iid, repeat, arm = item
    job = OUT / 'jobs' / str(iid) / str(repeat) / arm
    if (job / 'result.json').exists():
        return sab.read(job / 'result.json')
    source = OUT / 'sources' / str(iid) / str(repeat)
    task = (source / 'task-and-api.txt').read_text()
    original = (source / 'program.py').read_text()
    record = {'instance_id': iid, 'repeat': repeat, 'arm': arm}
    started = time.monotonic()
    context = task + '\n\nSaved program to review:\n```python\n' + original + '\n```'
    diagnostic = job / 'diagnostic'
    final = job / 'final'
    sab.setup(diagnostic)
    sab.setup(final)
    for stage in [diagnostic, final]:
        sab.write(stage / 'worker.json', {'index': index})
    try:
        first_messages = [{'role': 'system', 'content': COMMON + '\n' + (STATIC if arm == 'static_review' else INTERVENTION)},
                          {'role': 'user', 'content': context}]
        first = call(job, 1, first_messages)
        content = first['choices'][0]['message']['content'] or ''
        (diagnostic / 'diagnostic.py').write_text(extract(content))
        feedback = {'stage': 'diagnostic', 'time_limit_seconds': 240}
        try:
            process = execute(rows[iid], diagnostic, ['python', 'diagnostic.py'], timeout=240, reviewed=source)
            stdout = process.stdout.decode(errors='replace')
            stderr = process.stderr.decode(errors='replace')
            feedback.update({'exit_code': process.returncode, 'stdout': stdout[-3200:], 'stderr': stderr[-1000:]})
            reports = []
            for line in stdout.splitlines():
                if line.startswith('CHECK_REPORT='):
                    try:
                        reports.append(json.loads(line[len('CHECK_REPORT='):]))
                    except json.JSONDecodeError:
                        pass
            record['diagnostic_reports'] = reports
            record['diagnostic_execution_success'] = process.returncode == 0
        except subprocess.TimeoutExpired:
            feedback['timeout'] = True
            feedback['message'] = 'Diagnostic exceeded 240s. This is a diagnostic resource failure, not proof of a scientific error.'
            record['diagnostic_execution_success'] = False
        sab.write(diagnostic / 'feedback.json', feedback)
        feedback_text = json.dumps(feedback, ensure_ascii=False)[:4500]
        second_messages = [{'role': 'system', 'content': 'You are repairing a scientific Python program from its original task and diagnostic evidence.'},
                           {'role': 'user', 'content': context}, {'role': 'assistant', 'content': content},
                           {'role': 'user', 'content': REPAIR + '\n\nDiagnostic execution evidence:\n' + feedback_text}]
        second = call(job, 2, second_messages)
        repaired = extract(second['choices'][0]['message']['content'] or '')
        (final / 'program.py').write_text(repaired)
        record['program_unchanged'] = repaired == original
        try:
            process = execute(rows[iid], final, ['python', 'program.py'])
            record['execution_success'] = process.returncode == 0 and (final / rows[iid]['output_fname']).exists()
            record['final_exit_code'] = process.returncode
        except subprocess.TimeoutExpired:
            record.update({'execution_success': False, 'final_timeout': True})
        # Only now, after both generation calls ended, expose evaluator/gold.
        if record['execution_success']:
            record.update(prior.evaluate(rows[iid], final))
        else:
            record.update({'official_success': False, 'numeric_audit': {'passed': False}})
    except Exception as exc:
        record.update({'agent_error': str(exc)[:1000], 'execution_success': False,
                       'official_success': False, 'numeric_audit': {'passed': False}})
    calls = [sab.read(f) for f in sorted(job.glob('calls/*/response.json'))]
    record.update({'calls': len(calls), 'tokens': sum(c['usage']['prompt_tokens'] + c['usage']['completion_tokens'] for c in calls),
                   'finish_reasons': [c['choices'][0].get('finish_reason') for c in calls],
                   'elapsed_seconds': time.monotonic() - started})
    sab.write(job / 'result.json', record)
    print(json.dumps({k: record[k] for k in ['instance_id', 'repeat', 'arm', 'calls', 'official_success', 'numeric_audit', 'tokens']}), flush=True)
    return record


def analyze():
    p = sab.read(OUT / 'protocol.json')
    records = [sab.read(f) for f in sorted(OUT.glob('jobs/*/*/*/result.json'))]
    expected = {tuple(j) for j in p['job_order']}
    observed = {(r['instance_id'], r['repeat'], r['arm']) for r in records}
    assert observed <= expected and len(observed) == len(records)
    base = {(r['id'], r['repeat']): r for r in p['inputs']}
    totals, tasks = {}, []
    for arm in ARMS:
        selected = [r for r in records if r['arm'] == arm]
        science = [r for r in selected if r['instance_id'] in p['scientific_pool_task_ids']]
        totals[arm] = {'n': len(selected), 'official': sum(r['official_success'] for r in selected),
                       'scientific_n': len(science), 'scientific_numeric': sum(r['numeric_audit']['passed'] for r in science),
                       'official_rescues': sum(r['official_success'] and not base[r['instance_id'], r['repeat']]['baseline_official'] for r in selected),
                       'official_regressions': sum(not r['official_success'] and base[r['instance_id'], r['repeat']]['baseline_official'] for r in selected),
                       'scientific_rescues': sum(r['numeric_audit']['passed'] and not base[r['instance_id'], r['repeat']]['baseline_numeric'] for r in science),
                       'scientific_regressions': sum(not r['numeric_audit']['passed'] and base[r['instance_id'], r['repeat']]['baseline_numeric'] for r in science),
                       'diagnostic_executable': sum(bool(r.get('diagnostic_execution_success')) for r in selected),
                       'reports_emitted': sum(bool(r.get('diagnostic_reports')) for r in selected),
                       'calls': sum(r['calls'] for r in selected), 'tokens': sum(r['tokens'] for r in selected)}
    for iid in p['task_ids']:
        row = {'id': iid, 'baseline_official': sum(v['baseline_official'] for v in p['inputs'] if v['id'] == iid),
               'baseline_numeric': sum(v['baseline_numeric'] for v in p['inputs'] if v['id'] == iid)}
        for arm in ARMS:
            selected = [r for r in records if r['arm'] == arm and r['instance_id'] == iid]
            row[arm] = {'n': len(selected), 'official': sum(r['official_success'] for r in selected),
                        'numeric': sum(r['numeric_audit']['passed'] for r in selected)}
        tasks.append(row)
    responses = [sab.read(f) for f in OUT.glob('jobs/*/*/*/calls/*/response.json')]
    result = {'complete': observed == expected, 'completed': len(records), 'expected': len(expected), 'missing': sorted(expected - observed),
              'baseline': {'official': sum(r['baseline_official'] for r in p['inputs']), 'n': 24,
                           'scientific_numeric': sum(r['baseline_numeric'] for r in p['inputs'] if r['id'] in p['scientific_pool_task_ids']), 'scientific_n': 16},
              'totals': totals, 'tasks': tasks, 'records': records,
              'finish_reasons': dict(Counter(r['choices'][0].get('finish_reason') for r in responses)),
              'agent_errors': [{k:r.get(k) for k in ['instance_id','repeat','arm','agent_error']} for r in records if r.get('agent_error')]}
    sab.write(OUT / 'analysis.json', result)
    lines = ['| Task | Baseline official/numeric | Static official/numeric | Intervention official/numeric |', '|---|---|---|---|']
    for row in tasks:
        cells = [f"{row[a]['official']}/{row[a]['n']}; {row[a]['numeric']}/{row[a]['n']}" for a in ARMS]
        lines.append(f"| {row['id']} | {row['baseline_official']}/2; {row['baseline_numeric']}/2 | " + ' | '.join(cells) + ' |')
    (OUT / 'results-table.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps({k: result[k] for k in ['complete', 'completed', 'expected', 'baseline', 'totals', 'finish_reasons', 'agent_errors']}), flush=True)


def run():
    assert os.environ.get('SLURM_JOB_ID') and socket.gethostname().split('.')[0] == 'nv-h100-022'
    p = sab.read(OUT / 'protocol.json')
    assert sab.checksum(Path(__file__)) == p['runner_sha256']
    assert sab.checksum(prior.AUDITOR) == p['new_auditor_sha256']
    assert sab.checksum(prior.coverage.AUDITOR) == p['legacy_auditor_sha256']
    pairs = json.loads(os.environ['EGAB_CHECK_CPU_PAIRS'])
    assert len(pairs) == WORKERS and len({v for pair in pairs for v in pair}) == WORKERS * 2
    sab.DOCKER = Path(os.environ['EGAB_CHECK_DOCKER'])
    sab.BENCHMARK = prior.coverage.VISIBLE_BENCHMARK
    sab.IMAGE = prior.coverage.IMAGE
    sab.execute = execute
    image = subprocess.run([str(sab.DOCKER), 'image', 'inspect', sab.IMAGE, '--format', '{{.Id}}'], capture_output=True, text=True, check=True)
    old_image = sab.read(prior.OUT / 'protocol.json')['image_id']
    assert image.stdout.strip().removeprefix('sha256:') == old_image.removeprefix('sha256:')
    session = requests.Session()
    session.trust_env = False
    proxy = os.environ.get('EGAB_MODEL_HTTP_PROXY')
    if proxy:
        session.proxies.update({'http': proxy, 'https': proxy})
    response = session.get(sab.BASE + '/models', headers={'Authorization': 'Bearer ' + os.environ['WESTLAKEHPC_API_KEY']}, timeout=20)
    assert response.status_code == 200, f'connectivity preflight HTTP {response.status_code}'
    for item in p['inputs']:
        source = OUT / 'sources' / str(item['id']) / str(item['repeat'])
        assert sab.checksum(source / 'program.py') == item['source_program_sha256']
        assert sab.checksum(source / 'task-and-api.txt') == item['task_api_sha256']
        assert all(sab.checksum(source / name) == sha for name, sha in item['output_manifest'].items())
    sab.write(OUT / 'runtime.json', {'host': socket.gethostname(), 'slurm_job_id': os.environ['SLURM_JOB_ID'],
                                   'cpu_pairs': pairs, 'gpu_count': 0, 'image_id': image.stdout.strip(),
                                   'model_connectivity_passed': True, 'source_hashes_verified': True, 'started_unix': time.time()})
    rows = {r['instance_id']: r for r in sab.read(sab.ROOT / 'primary/sab-verified-all.json')}

    def worker(index):
        for item in p['job_order'][index::WORKERS]:
            record = run_one(item, index, rows)
            if record.get('agent_error'):
                # Fail the worker rather than filling remaining starts with infrastructure failures.
                raise RuntimeError('Review trajectory failed: ' + record['agent_error'])

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        list(pool.map(worker, range(WORKERS)))
    analyze()
    result = sab.read(OUT / 'analysis.json')
    if not result['complete'] or result['agent_errors']:
        raise SystemExit(1)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['prepare', 'run', 'analyze'])
    {'prepare': prepare, 'run': run, 'analyze': analyze}[parser.parse_args().mode]()
