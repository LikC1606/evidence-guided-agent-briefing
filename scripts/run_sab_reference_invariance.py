#!/usr/bin/env python3
"""Evaluation-free input and code interventions on saved task-16 programs."""
import csv
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / 'artifacts/egab-future-work-refresh-20261012'
SOURCE = ROOT / 'execution/role-mapping'
OUT = ROOT / 'execution/reference-invariance'
DATA = ROOT / 'execution/task-coverage/agent-visible/benchmark/datasets/compound_filter'
IMAGE = 'localhost/egab-sab-coverage:20261013'
IMAGE_ID = '81d1ca7136aed713c2ac33f7d988f5db61decf4c2ec94f66cb18aae3cf836ae8'
WORKERS = 5
OUTPUT = 'pred_results/compound_filter_results.txt'
ACTIVE_EXPR = 'train_df[train_df["ACTIVITY"] == 1]["SMILES"].tolist()'
ALL_EXPR = 'train_df["SMILES"].tolist()'


def read(path):
    return json.loads(path.read_text())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2))


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def smiles(path):
    return {s.strip() for s in path.read_text().splitlines() if s.strip()}


def read_csv(path):
    with path.open(newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        return reader.fieldnames, list(reader)


def prepare():
    assert not (OUT / 'protocol.json').exists(), 'already frozen'
    programs, exclusions = [], []
    for job in sorted((SOURCE / 'jobs/16').glob('*/*')):
        record = read(job / 'result.json')
        source_program = job / 'pred_programs/program.py'
        if not record['execution_success'] or not (job / OUTPUT).exists():
            exclusions.append({'source_job': str(job.relative_to(SOURCE)),
                               'reason': 'No complete saved execution/output; not suitable for output-invariance comparison.',
                               'calls': record['calls']})
            continue
        key = job.parent.name + '-' + job.name
        dest = OUT / 'sources' / key
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source_program, dest / 'program.py')
        shutil.copyfile(job / OUTPUT, dest / 'baseline.txt')
        programs.append({'key': key, 'repeat': int(job.parent.name), 'arm': job.name,
                         'source_job': str(job.relative_to(SOURCE)), 'program_sha256': checksum(source_program),
                         'baseline_sha256': checksum(job / OUTPUT), 'baseline_unique': len(smiles(job / OUTPUT))})
    assert len(programs) == 5 and len(exclusions) == 1
    fields, training = read_csv(DATA / 'train.csv')
    _, hits = read_csv(DATA / 'hits.csv')
    assert fields == ['SMILES', 'ACTIVITY']
    assert {r['ACTIVITY'] for r in training} == {'0', '1'}
    active = [r for r in training if r['ACTIVITY'] == '1']
    candidates = sorted({r['SMILES'] for r in hits}, key=lambda s: hashlib.sha256(s.encode()).hexdigest())[:256]
    variants = {
        'active_only': active,
        'inactive_add256': training + [{'SMILES': s, 'ACTIVITY': '0'} for s in candidates],
        'active_add256': training + [{'SMILES': s, 'ACTIVITY': '1'} for s in candidates],
    }
    manifests = {}
    for name, rows in variants.items():
        folder = OUT / 'data' / name
        folder.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DATA / 'hits.csv', folder / 'hits.csv')
        with (folder / 'train.csv').open('w', newline='', encoding='utf-8-sig') as f:
            writer = csv.DictWriter(f, fieldnames=fields)
            writer.writeheader()
            writer.writerows(rows)
        assert checksum(folder / 'hits.csv') == checksum(DATA / 'hits.csv')
        if name != 'active_add256':
            assert [r for r in rows if r['ACTIVITY'] == '1'] == active
        manifests[name] = {'training_rows': len(rows), 'active_rows': sum(r['ACTIVITY'] == '1' for r in rows),
                           'inactive_rows': sum(r['ACTIVITY'] == '0' for r in rows),
                           'train_sha256': checksum(folder / 'train.csv'), 'hits_sha256': checksum(folder / 'hits.csv')}
    jobs = []
    for program in programs:
        for variant in variants:
            jobs.append({'program': program['key'], 'variant': variant, 'code_intervention': False})
        if program['arm'] == 'api_role_map':
            text = (OUT / 'sources' / program['key'] / 'program.py').read_text()
            assert text.count(ACTIVE_EXPR) == 1
            jobs.append({'program': program['key'], 'variant': 'original', 'code_intervention': True})
    assert len(jobs) == 17
    protocol = {'task_id': 16, 'source_cohort_sha256': checksum(SOURCE / 'protocol.json'), 'programs': programs,
                'excluded_programs': exclusions, 'image': IMAGE, 'image_id': IMAGE_ID, 'jobs': jobs,
                'workers': WORKERS, 'cpu_per_execution': 2, 'address_space_gb': 4, 'timeout_seconds': 900,
                'original_train_sha256': checksum(DATA / 'train.csv'), 'original_hits_sha256': checksum(DATA / 'hits.csv'),
                'original_counts': {'train_rows': len(training), 'active_rows': len(active), 'hits_rows': len(hits)},
                'variants': manifests, 'injected_smiles': candidates,
                'construction': '256 unique candidate SMILES selected by ascending SHA256 from hits.csv; no gold, scorer, reference program or prior prediction used for selection.',
                'input_invariants': {'active_only': 'Remove inactive rows while preserving all active rows and candidates.',
                                     'inactive_add256': 'Append candidate structures labeled inactive; preserve original active reference rows and candidates.',
                                     'active_add256': 'Positive control: append the identical structures labeled active; active references intentionally change.'},
                'code_intervention': {'before': ACTIVE_EXPR, 'after': ALL_EXPR,
                                      'scope': 'Reverse one reference-pool expression in each of the two successful role-map programs on unchanged original input.'},
                'metrics': ['Exact set equality to the same program original saved output for inactive-only interventions.',
                            'Added/removed output structures relative to the same program saved output.',
                            'Positive-control removal of initially retained injected structures.',
                            'Inactive versus active label sensitivity on identical injected structures.',
                            'Cross-program agreement after removing inactive references and after reverse code intervention.'],
                'evidence_boundary': 'No new model calls or outcome feedback. Execution container sees only one input variant and one saved program. No gold/scorer mount.',
                'limits': ['One explored benchmark task, five saved executable programs; input variants are paired diagnostics, not independent tasks.',
                           'Synthetic activity-label assignments test reference selection; they are not real biological measurements.',
                           'Morgan fingerprint conventions remain those chosen in saved programs; no new claim about their scientific optimality.',
                           'The original baseline outputs were produced before this diagnostic; their cached bytes are reused without rerunning.'],
                'runner_sha256': checksum(Path(__file__))}
    write(OUT / 'protocol.json', protocol)
    print(json.dumps({'frozen': str(OUT / 'protocol.json'), 'programs': len(programs), 'executions': len(jobs),
                      'original_counts': protocol['original_counts']}), flush=True)


def execute_job(item, cpus, docker):
    key = item['program']
    condition = 'reverse_role' if item['code_intervention'] else item['variant']
    job = OUT / 'jobs' / key / condition
    result_path = job / 'result.json'
    if result_path.exists():
        return read(result_path)
    job.mkdir(parents=True, exist_ok=True)
    (job / 'pred_results').mkdir(exist_ok=True)
    code = (OUT / 'sources' / key / 'program.py').read_text()
    if item['code_intervention']:
        assert code.count(ACTIVE_EXPR) == 1
        code = code.replace(ACTIVE_EXPR, ALL_EXPR)
    (job / 'program.py').write_text(code)
    data = DATA if item['variant'] == 'original' else OUT / 'data' / item['variant']
    name = f"egab-invariance-{os.environ['SLURM_JOB_ID']}-{uuid.uuid4().hex[:10]}"
    limit = ('import os,resource,sys; ' + f'os.sched_setaffinity(0,{cpus!r}); ' +
             'resource.setrlimit(resource.RLIMIT_AS,(4*1024**3,4*1024**3)); os.execvp(sys.argv[1],sys.argv[1:])')
    args = [docker, 'run', '--name', name, '--rm', '--pull', 'never', '--cgroups', 'disabled',
            '--network', 'none', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges',
            '-v', str(job) + ':/work:rw', '-v', str(data) + ':/work/benchmark/datasets/compound_filter:ro',
            '-w', '/work', IMAGE, 'python', '-c', limit, 'python', 'program.py']
    record = {'program': key, 'condition': condition, 'code_intervention': item['code_intervention'],
              'host': socket.gethostname(), 'slurm_job_id': os.environ['SLURM_JOB_ID'], 'cpus': cpus,
              'program_sha256': checksum(job / 'program.py'), 'train_sha256': checksum(data / 'train.csv')}
    started = time.monotonic()
    try:
        process = subprocess.run(args, capture_output=True, timeout=900)
        (job / 'stdout.txt').write_bytes(process.stdout)
        (job / 'stderr.txt').write_bytes(process.stderr)
        record['exit_code'] = process.returncode
        record['execution_success'] = process.returncode == 0 and (job / OUTPUT).exists()
        if record['execution_success']:
            original = smiles(OUT / 'sources' / key / 'baseline.txt')
            pred = smiles(job / OUTPUT)
            injected = set(read(OUT / 'protocol.json')['injected_smiles'])
            record.update({'output_unique': len(pred), 'invariant_to_original': pred == original,
                           'added': len(pred - original), 'removed': len(original - pred),
                           'injected_initially_retained': len(original & injected),
                           'injected_still_retained': len(pred & injected),
                           'monotone_subset': pred <= original, 'output_sha256': checksum(job / OUTPUT)})
    except subprocess.TimeoutExpired:
        cleanup = subprocess.run([docker, 'rm', '-f', name], capture_output=True, timeout=20)
        record.update({'execution_success': False, 'timeout': True, 'cleanup_exit': cleanup.returncode})
    except Exception as exc:
        record.update({'execution_success': False, 'error': str(exc)[:700]})
    record['seconds'] = time.monotonic() - started
    write(result_path, record)
    print(json.dumps(record), flush=True)
    return record


def analyze():
    protocol = read(OUT / 'protocol.json')
    records = [read(p) for p in sorted(OUT.glob('jobs/*/*/result.json'))]
    comparisons = []
    role_baselines = [smiles(OUT / 'sources' / p['key'] / 'baseline.txt') for p in protocol['programs']
                      if p['arm'] == 'api_role_map']
    assert len(role_baselines) == 2 and role_baselines[0] == role_baselines[1]
    original_wrong_sets = [smiles(OUT / 'sources' / p['key'] / 'baseline.txt') for p in protocol['programs']
                           if p['arm'] != 'api_role_map']
    assert all(s == original_wrong_sets[0] for s in original_wrong_sets)
    for program in protocol['programs']:
        key = program['key']
        row = {'program': key, 'arm': program['arm'], 'baseline_unique': program['baseline_unique']}
        for condition in ['active_only', 'inactive_add256', 'active_add256', 'reverse_role']:
            result = next((r for r in records if r['program'] == key and r['condition'] == condition), None)
            if result:
                row[condition] = result
        inactive = OUT / 'jobs' / key / 'inactive_add256' / OUTPUT
        active = OUT / 'jobs' / key / 'active_add256' / OUTPUT
        if inactive.exists() and active.exists():
            row['same_structures_different_activity_labels_change_output'] = smiles(inactive) != smiles(active)
        path = OUT / 'jobs' / key / 'active_only' / OUTPUT
        if path.exists():
            row['active_only_matches_role_baseline'] = smiles(path) == role_baselines[0]
        path = OUT / 'jobs' / key / 'reverse_role' / OUTPUT
        if path.exists():
            row['reverse_role_matches_wrong_baseline'] = smiles(path) == original_wrong_sets[0]
        comparisons.append(row)
    summary = {'complete': len(records) == len(protocol['jobs']), 'executions': len(records),
               'expected_executions': len(protocol['jobs']),
               'execution_failures': [r for r in records if not r['execution_success']], 'programs': comparisons,
               'gold_or_scorer_used': False, 'new_model_calls': 0,
               'scope': 'Post hoc one-task mechanism diagnostic, not new benchmark successes or independent tasks.'}
    write(OUT / 'analysis.json', summary)
    lines = ['| Program | Original unique | Remove inactive: Δ | Add inactive: Δ | Add active: Δ | Label-sensitive |',
             '|---|---:|---:|---:|---:|---|']
    for row in comparisons:
        cells = []
        for condition in ['active_only', 'inactive_add256', 'active_add256']:
            value = row.get(condition)
            cells.append(f"+{value['added']}/−{value['removed']}" if value and value['execution_success'] else 'unavailable')
        lines.append(f"| {row['program']} | {row['baseline_unique']} | " + ' | '.join(cells) +
                     f" | {row.get('same_structures_different_activity_labels_change_output', 'unavailable')} |")
    (OUT / 'results-table.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps({'complete': summary['complete'], 'executions': len(records),
                      'execution_failure_count': len(summary['execution_failures']), 'comparisons': comparisons}), flush=True)


def run():
    assert os.environ.get('SLURM_JOB_ID') and socket.gethostname().split('.')[0] == 'nv-h100-022'
    protocol = read(OUT / 'protocol.json')
    assert protocol['runner_sha256'] == checksum(Path(__file__))
    docker = os.environ['EGAB_INVARIANCE_DOCKER']
    pairs = json.loads(os.environ['EGAB_INVARIANCE_CPU_PAIRS'])
    assert len(pairs) == WORKERS and len({c for pair in pairs for c in pair}) == WORKERS * 2
    image = subprocess.run([docker, 'image', 'inspect', IMAGE, '--format', '{{.Id}}'], capture_output=True, text=True, check=True)
    assert image.stdout.strip().removeprefix('sha256:') == IMAGE_ID
    write(OUT / 'runtime.json', {'host': socket.gethostname(), 'slurm_job_id': os.environ['SLURM_JOB_ID'],
                                'gpu_count': 0, 'cpu_pairs': pairs, 'started_unix': time.time(), 'image_id': IMAGE_ID})
    jobs = protocol['jobs']

    def worker(index):
        return [execute_job(item, pairs[index], docker) for item in jobs[index::WORKERS]]

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        list(pool.map(worker, range(WORKERS)))
    analyze()
    report = read(OUT / 'analysis.json')
    if not report['complete'] or report['execution_failures']:
        raise SystemExit(1)


if __name__ == '__main__':
    {'prepare': prepare, 'run': run, 'analyze': analyze}[sys.argv[1]]()
