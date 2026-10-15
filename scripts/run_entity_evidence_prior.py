#!/usr/bin/env python3
"""Two tasks, three frozen priors, two repeats; runtime-only repair."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import json
import math
import os
from pathlib import Path
import random
import re
import subprocess
import time

import run_specification_skill_tictoc as previous

shared, provider = previous.shared, previous.provider
ROOT = shared.ROOT
OUT = ROOT / 'artifacts/entity-evidence-prior-20261009'
OLD = previous.OUT
REFLOW = OUT / 'source/manufacturing-equipment-maintenance'
PROTOCOL = ROOT / 'docs/entity-evidence-prior-protocol-20261009.md'
TASKS = ('tictoc', 'reflow-peak')
SYSTEMS = {
    'tictoc': previous.SYSTEM,
    'reflow-peak': ('Return one complete Python program, optionally inside one python code fence. '
                    'Your program executes in /app in a fresh network-disabled container with Python 3.10 '
                    'and the standard library, 1 GiB memory, and a 90 second execution limit. '
                    'Read the inputs in /app/data, including the handbook text at /app/data/handbook.txt, '
                    'and write /app/output/q03.json. You cannot access tests, reference outputs or evaluators. '
                    'Only runtime errors or an unreadable output can trigger a revised complete program; '
                    'no correctness feedback is available. Any included prior material is reproduced inline.'),
}


def sandbox(task, work, code, image):
    work.mkdir(parents=True, exist_ok=True)
    output = work / ('unnecessary_aborts.json' if task == 'tictoc' else 'output/q03.json')
    if output.exists():
        output.unlink()
    (work / 'program.py').write_text(code)
    cwd = '/root' if task == 'tictoc' else '/app'
    inputs = OLD / 'inputs' if task == 'tictoc' else REFLOW / 'environment/data'
    target = '/root/traces' if task == 'tictoc' else '/app/data'
    name = 'egab-entity-' + shared.digest(work / 'program.py')[:10] + '-' + str(os.getpid())
    command = ['docker', 'run', '--rm', '--name', name, '--read-only', '--network=none',
               '--memory=1g', '--pids-limit=64', '--cap-drop=ALL', '--security-opt=no-new-privileges',
               '--tmpfs', '/tmp:rw,size=64m', '-v', f'{work}:{cwd}:rw',
               '-v', f'{inputs}:{target}:ro', '-w', cwd, image, 'python', cwd + '/program.py']
    started = time.monotonic()
    with (work / 'stdout.txt').open('w') as stdout, (work / 'stderr.txt').open('w') as stderr:
        process = subprocess.Popen(command, stdout=stdout, stderr=stderr)
        try:
            returncode = process.wait(timeout=90)
        except subprocess.TimeoutExpired:
            subprocess.run(['docker', 'rm', '-f', name], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=10)
            process.kill()
            process.wait()
            returncode = 124
    result = {'returncode': returncode, 'elapsed_s': round(time.monotonic() - started, 3)}
    for kind in ('stdout', 'stderr'):
        with (work / f'{kind}.txt').open('rb') as f:
            result[kind] = f.read(3000).decode(errors='replace')
    result['output_loadable'] = False
    if output.exists() and output.stat().st_size < 4_000_000:
        try:
            json.loads(output.read_text())
            result['output_loadable'] = True
        except (ValueError, UnicodeError):
            pass
    shared.save(work / 'execution.json', result)
    return result


def prepare():
    path = OUT / 'manifest.json'
    if path.exists():
        return json.loads(path.read_text())
    old = json.loads((OLD / 'manifest.json').read_text())
    previous.validate(old)
    materials = {c: (OUT / 'materials' / f'{c}.txt').read_text() for c in 'GP'}
    assert len(materials['G'].split()) == len(materials['P'].split()) == 99
    tasks = {'tictoc': (OLD / 'prompts/A.txt').read_text(),
             'reflow-peak': (OUT / 'reflow-peak-task.txt').read_text()}
    preview = '\nShared input preview (complete files are on disk):\n'
    for name in ('mes_log.csv', 'thermocouples.csv'):
        with (REFLOW / 'environment/data' / name).open() as f:
            preview += name + ':\n' + ''.join(next(f) for _ in range(3))
    tasks['reflow-peak'] += preview
    for task in TASKS:
        for c in 'AGP':
            prompt = tasks[task]
            if c != 'A':
                prompt += '\n\nAvailable prior material:\n' + materials[c]
            target = OUT / 'prompts' / task / f'{c}.txt'
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(prompt)
    base, model, _ = provider.configured_provider()
    assert base == old['base_url'] and model == old['model']
    order, generator = [], random.Random(20261012)
    for task in TASKS:
        for repeat in (1, 2):
            conditions = list('AGP')
            generator.shuffle(conditions)
            order.extend({'task': task, 'repeat': repeat, 'condition': c,
                          'cell': f'{task}/r{repeat}-{c}'} for c in conditions)
    files = [Path(__file__), Path(previous.__file__), Path(shared.__file__), Path(provider.__file__),
             PROTOCOL, OUT / 'reflow-peak-task.txt', OUT / 'source/discovery.json',
             OUT / 'references/reflow_peak.py', OLD / 'manifest.json', OLD / 'preflight.json',
             *REFLOW.rglob('*'), *(OUT / 'materials').glob('*'), *(OUT / 'prompts').rglob('*.txt')]
    hashes = dict(old['files_sha256'])
    hashes.update({str(p.relative_to(ROOT)): shared.digest(p) for p in files if p.is_file()})
    manifest = {'base_url': base, 'model': model, 'wire_api': 'responses', 'stream': True,
                'reasoning_effort': 'low', 'max_output_tokens': 6144, 'max_rounds': 3,
                'image_id': old['image_id'], 'systems': SYSTEMS, 'order': order,
                'new_independent_task_cases': 1, 'total_task_cases': 2, 'repeats': 2,
                'tictoc_reuses_same_trace': True, 'transport_retry': old['transport_retry'],
                'execution_timeout_s': 90, 'memory_limit': '1g', 'cpu_quota': None,
                'material_word_counts': {c: len(s.split()) for c, s in materials.items()},
                'files_sha256': hashes}
    shared.save(path, manifest)
    return manifest


def reflow_reference():
    native = shared.module(REFLOW / 'verifier/test_outputs.py', 'trusted_reflow_native')
    data = REFLOW / 'environment/data'
    native.RUNS_CSV = str(data / 'mes_log.csv')
    native.TC_CSV = str(data / 'thermocouples.csv')
    native.DEF_CSV = str(data / 'test_defects.csv')
    runs, tc = native.load_runs(), native.load_tc()
    expected = {'failing_runs': [], 'min_peak_by_run': {}}
    alternatives = {}
    counts = Counter()
    mixed = []
    for _, row in runs.sort_values('run_id').iterrows():
        run_id = str(row['run_id'])
        required = native.round2(float(row['solder_liquidus_c']) + native.PEAK_MARGIN_C)
        sensor, peak = native.min_peak_for_run(tc, run_id)
        fail = sensor == '' or math.isnan(peak) or peak < required
        if fail:
            expected['failing_runs'].append(run_id)
        expected['min_peak_by_run'][run_id] = {
            'tc_id': sensor or None, 'peak_temp_c': peak if sensor else None,
            'required_min_peak_c': required,
        }
        sensor_peaks = {s: native.peak_temp(tc, run_id, s) for s in native.tc_ids_for_run(tc, run_id)}
        alternatives[run_id] = sorted(s for s, p in sensor_peaks.items()
                                      if peak is not None and native.round2(p) == peak)
        if not sensor_peaks:
            label = 'missing'
        elif min(sensor_peaks.values()) >= required:
            label = 'all_pass'
        elif max(sensor_peaks.values()) < required:
            label = 'all_fail'
        else:
            label = 'mixed'
            mixed.append(run_id)
        counts[label] += 1
    return native, expected, alternatives, {'class_counts': dict(counts), 'mixed_runs': mixed}


def grade_reflow(work, native, expected, alternatives):
    output = work / 'output/q03.json'
    actual = json.loads(output.read_text())
    native.Q03 = str(output)
    try:
        native.test_Q03_peak_loose()
        native_pass, error = True, None
    except Exception as exc:
        native_pass, error = False, str(exc)[:1000]
    if not isinstance(actual, dict):
        return {'exact': False, 'native_pass': native_pass, 'schema_valid': False, 'native_error': error}
    failed = actual.get('failing_runs')
    records = actual.get('min_peak_by_run')
    valid = (isinstance(failed, list) and all(type(x) is str for x in failed)
             and failed == sorted(set(failed)) and isinstance(records, dict))
    differences = []
    records = records if isinstance(records, dict) else {}
    for run_id, reference in expected['min_peak_by_run'].items():
        row = records.get(run_id)
        if not isinstance(row, dict):
            differences.append({'run_id': run_id, 'field': 'record', 'actual': row})
            continue
        for field in ('peak_temp_c', 'required_min_peak_c'):
            value = row.get(field)
            wanted = reference[field]
            correct = value is None if wanted is None else (
                type(value) in (float, int) and math.isfinite(value) and round(value, 2) == wanted)
            if not correct:
                differences.append({'run_id': run_id, 'field': field, 'expected': wanted, 'actual': value})
        allowed = alternatives[run_id] or [None]
        if row.get('tc_id') not in allowed:
            differences.append({'run_id': run_id, 'field': 'tc_id', 'allowed': allowed, 'actual': row.get('tc_id')})
    for run_id in set(records) - set(expected['min_peak_by_run']):
        differences.append({'run_id': run_id, 'field': 'extra_record'})
    predicted = set(failed) if valid else set()
    required = set(expected['failing_runs'])
    return {'exact': valid and predicted == required and not differences,
            'native_pass': native_pass, 'native_error': error, 'schema_valid': valid,
            'failure_set_exact': valid and predicted == required,
            'tp': len(predicted & required), 'fp': len(predicted - required), 'fn': len(required - predicted),
            'content_mismatch_count': len(differences), 'content_mismatches': differences,
            'fp_run_ids': sorted(predicted - required), 'fn_run_ids': sorted(required - predicted),
            'output_sha256': shared.digest(output)}


def preflight(manifest, reflow):
    path = OUT / 'preflight.json'
    if path.exists():
        result = json.loads(path.read_text())
        assert result['status'] == 'pass'
        return result
    native, expected, alternatives, audit = reflow
    work = OUT / 'preflight/reflow/work'
    execution = sandbox('reflow-peak', work, (OUT / 'references/reflow_peak.py').read_text(), manifest['image_id'])
    assert execution['returncode'] == 0 and execution['output_loadable'], execution
    actual = json.loads((work / 'output/q03.json').read_text())
    assert actual == expected
    grade = grade_reflow(work, native, expected, alternatives)
    assert grade['exact'] and grade['native_pass'], grade
    assert audit['class_counts'].get('mixed') == 5
    assert (OUT / 'prompts/tictoc/A.txt').read_bytes() == (OLD / 'prompts/A.txt').read_bytes()
    result = {'status': 'pass', 'tictoc_original_preflight_reused': True,
              'tictoc_A_prompt_identical': True, 'reflow_independent_reference_equals_native': True,
              'reflow_reference_execution': execution, 'reflow_reference_grade': grade,
              'reflow_audit': audit, 'reflow_expected': expected, 'allowed_sensor_ids': alternatives}
    shared.save(path, result)
    return result


def run_cell(item, manifest, scorer, classes, reflow):
    path = OUT / 'runs' / item['cell'] / 'result.json'
    if path.exists():
        return json.loads(path.read_text())
    task = item['task']
    messages = [{'role': 'system', 'content': manifest['systems'][task]},
                {'role': 'user', 'content': (OUT / 'prompts' / task / f'{item["condition"]}.txt').read_text()}]
    rounds, result, status = [], {'exact': False}, 'program_failure'
    for number in range(1, manifest['max_rounds'] + 1):
        folder = path.parent / f'round-{number}'
        # Shared transport preserves empty gateway failures without changing payloads.
        previous.OUT = OUT
        response = previous.request(folder / 'response.json', messages, manifest)
        text = response['text']
        fenced = re.fullmatch(r'\s*```(?:python|py)?\s*\n(.*?)\n```\s*', text, re.DOTALL)
        execution = sandbox(task, folder / 'work', fenced.group(1) if fenced else text.strip(), manifest['image_id'])
        rounds.append({'round': number, 'usage': response['usage'], 'response_model': response.get('response_model'),
                       'request_elapsed_s': response['elapsed_s'], 'execution': execution})
        if execution['returncode'] == 0 and execution['output_loadable']:
            result = (previous.grade(folder / 'work', scorer, classes) if task == 'tictoc'
                      else grade_reflow(folder / 'work', *reflow[:3]))
            shared.save(folder / 'grade.json', result)
            status = 'program_completed'
            break
        messages.extend([{'role': 'assistant', 'content': text},
                         {'role': 'user', 'content': 'Execution tool result:\n' + json.dumps(execution) +
                          '\nReturn a revised complete Python program. No correctness feedback is available.'}])
    record = {**item, 'status': status, 'rounds': rounds, **result}
    shared.save(path, record)
    return record


def summarize(manifest):
    cells = []
    for item in manifest['order']:
        path = OUT / 'runs' / item['cell'] / 'result.json'
        if path.exists():
            cells.append(json.loads(path.read_text()))
    groups = {}
    for task in TASKS:
        groups[task] = {}
        for c in 'AGP':
            selected = [r for r in cells if r['task'] == task and r['condition'] == c]
            rounds = [r for x in selected for r in x['rounds']]
            groups[task][c] = {'completed': len(selected), 'exact': sum(r['exact'] for r in selected),
                               'native_pass': sum(r.get('native_pass', r['exact']) for r in selected),
                               'fp': [r.get('fp') for r in selected], 'fn': [r.get('fn') for r in selected],
                               'input_tokens': sum(r['usage'].get('input_tokens', 0) for r in rounds),
                               'output_tokens': sum(r['usage'].get('output_tokens', 0) for r in rounds),
                               'successful_requests': len(rounds)}
    transport = []
    for p in sorted((OUT / 'runs').glob('*/*/round-*/response*.json')):
        r = json.loads(p.read_text())
        if 'status' in r:
            transport.append({'path': str(p.relative_to(OUT)), 'status': r['status'], 'usage': r.get('usage', {})})
    result = {'status': 'completed' if len(cells) == 12 else 'incomplete', 'groups': groups,
              'model': manifest['model'], 'new_independent_task_cases': 1,
              'total_task_cases': 2, 'transport_attempts': transport,
              'service_failures_are_not_task_failures': True}
    shared.save(OUT / 'batch-status.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    manifest = prepare()
    previous.validate(manifest)
    scorer, classes = previous.native_classes()
    reflow = reflow_reference()
    audit = preflight(manifest, reflow)
    print(json.dumps({'prepared': True, 'preflight': audit['status'], 'order': manifest['order'],
                      'reflow_class_counts': audit['reflow_audit']['class_counts']}), flush=True)
    if args.run:
        try:
            for item in manifest['order']:
                result = run_cell(item, manifest, scorer, classes, reflow)
                summarize(manifest)
                print(json.dumps({k: result.get(k) for k in ('cell', 'status', 'exact', 'native_pass', 'fp', 'fn', 'content_mismatch_count')}), flush=True)
        except RuntimeError as exc:
            summary = summarize(manifest)
            summary.update(status='stopped', reason=str(exc))
            shared.save(OUT / 'batch-status.json', summary)
            print(json.dumps({'status': 'stopped', 'reason': str(exc)}), flush=True)
            return 2
        summary = summarize(manifest)
        print(json.dumps({'status': summary['status'], 'groups': summary['groups']}), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
