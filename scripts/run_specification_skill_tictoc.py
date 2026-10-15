#!/usr/bin/env python3
"""Frozen document ablation on one real TicToc trace; no correctness repair."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import random
import re
import subprocess
import time

import run_specification_skill_prefix_pilot as shared
import run_tau_policy_configured_provider as provider

ROOT = shared.ROOT
OUT = ROOT / 'artifacts/specification-skill-tictoc-20261009'
SOURCE = OUT / 'source'
PROTOCOL = ROOT / 'docs/specification-skill-tictoc-protocol-20261009.md'
IMAGE = 'localhost/egab-specification-pilot:20261009'
SYSTEM = ('Return one complete Python program, optionally inside one python code fence. '
          'Your program executes in /root in a fresh network-disabled container with Python 3.10 '
          'and the standard library, 1 GiB memory, and a 90 second execution limit. '
          'Read /root/traces/writes.tsv and /root/traces/aborts.tsv and write '
          '/root/unnecessary_aborts.json. You cannot access tests, reference outputs or evaluators. '
          'Only runtime errors or an unreadable output can trigger a revised complete program; '
          'no correctness feedback is available. Any included prior documents are reproduced inline; '
          'links identify source documents and cannot be opened unless their text is reproduced.')


def sandbox(code, work, image):
    work.mkdir(parents=True, exist_ok=True)
    (work / 'program.py').write_text(code)
    output = work / 'unnecessary_aborts.json'
    if output.exists():
        output.unlink()
    name = 'egab-tictoc-' + shared.digest(work / 'program.py')[:10] + '-' + str(os.getpid())
    command = ['docker', 'run', '--rm', '--name', name, '--read-only', '--network=none',
               '--memory=1g', '--pids-limit=64', '--cap-drop=ALL', '--security-opt=no-new-privileges',
               '--tmpfs', '/tmp:rw,size=64m', '-v', f'{work}:/root:rw',
               '-v', f'{OUT / "inputs"}:/root/traces:ro', '-w', '/root',
               image, 'python', '/root/program.py']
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
        with (work / f'{kind}.txt').open('rb') as stream:
            result[kind] = stream.read(3000).decode(errors='replace')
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
    skills = SOURCE / 'environment/skills'
    selected_files = {'object-version-history.md', 'timestamp-and-ordering-fields.md',
                      'validation-and-abort-records.md'}
    bundles = {c: [] for c in 'BCD'}
    splits = []
    for file in sorted(skills.rglob('*.md')):
        body = file.read_text()
        label = str(file.relative_to(skills))
        bundles['B'].append(f'Source document: {label}\n\n{body}')
        if file.name == 'representative-protocols.md':
            start, end = body.index('## TicToc\n'), body.index('## Comparison Lens\n')
            selected = body[start:end]
            remainder = body[:start] + body[end:]
            bundles['C'].append(f'Source excerpt: {label}, TicToc section\n\n{selected}')
            bundles['D'].append(f'Source document: {label}, TicToc section omitted\n\n{remainder}')
            splits.append({'path': label, 'start_character': start, 'end_character': end})
        elif file.name in selected_files:
            bundles['C'].append(f'Source document: {label}\n\n{body}')
            splits.append({'path': label, 'entire_document': True})
        else:
            bundles['D'].append(f'Source document: {label}\n\n{body}')
    assert len(list(skills.rglob('*.md'))) == 23 and len(splits) == 4
    task = (SOURCE / 'task.md').read_text().split('\n---\n', 1)[1].strip()
    preview = '\n\nShared file preview (first two records; complete files are on disk):\n'
    for name in ('writes.tsv', 'aborts.tsv'):
        with (OUT / 'inputs' / name).open() as stream:
            preview += name + ':\n' + ''.join(next(stream) for _ in range(2))
    for condition in 'ABCD':
        prompt = task + preview
        if condition != 'A':
            material = '\n\n'.join(bundles[condition])
            target = OUT / 'materials' / f'{condition}.txt'
            target.parent.mkdir(exist_ok=True)
            target.write_text(material + '\n')
            prompt += '\n\nAvailable prior material (inline):\n' + material
        target = OUT / 'prompts' / f'{condition}.txt'
        target.parent.mkdir(exist_ok=True)
        target.write_text(prompt + '\n')
    shared.save(OUT / 'material-split.json', splits)
    base, model, _ = provider.configured_provider()
    image_id = subprocess.check_output(['docker', 'image', 'inspect', '--format', '{{.Id}}', IMAGE], text=True).strip()
    order, generator = [], random.Random(20261011)
    for repeat in (1, 2):
        conditions = list('ABCD')
        generator.shuffle(conditions)
        order.extend({'repeat': repeat, 'condition': c, 'cell': f'r{repeat}-{c}'} for c in conditions)
    files = [Path(__file__), Path(shared.__file__), Path(provider.__file__), PROTOCOL,
             OUT / 'references/access_order_sweep.py', OUT / 'trace-schema-audit.json',
             OUT / 'material-split.json', *SOURCE.rglob('*'),
             *list((OUT / 'inputs').glob('*')), *list((OUT / 'materials').glob('*')),
             *list((OUT / 'prompts').glob('*'))]
    manifest = {'task': 'tictoc-unnecessary-abort-detection',
                'upstream_commit': '9a1f4dd5f7659f75707435da3ce854b6e48321d1',
                'base_url': base, 'model': model, 'wire_api': 'responses', 'stream': True,
                'reasoning_effort': 'low', 'max_output_tokens': 6144, 'max_rounds': 3,
                'execution_timeout_s': 90, 'memory_limit': '1g', 'cpu_quota': None,
                'image_tag': IMAGE, 'image_id': image_id, 'system': SYSTEM,
                'repeats': 2, 'independent_tasks': 1, 'order': order,
                'transport_retry': {'only_code': 'gateway_concurrency_limit', 'empty_output_only': True,
                                    'max_extra_attempts': 2, 'delay_s': 20},
                'prompt_bytes': {c: (OUT / 'prompts' / f'{c}.txt').stat().st_size for c in 'ABCD'},
                'files_sha256': {str(p.relative_to(ROOT)): shared.digest(p) for p in files if p.is_file()}}
    shared.save(path, manifest)
    return manifest


def validate(manifest):
    for path, expected in manifest['files_sha256'].items():
        if shared.digest(ROOT / path) != expected:
            raise RuntimeError('Frozen file changed: ' + path)


def native_classes():
    scorer = shared.module(SOURCE / 'verifier/score_outputs.py', 'trusted_tictoc_scorer')
    classes = scorer.load_abort_classes(scorer.load_writes(OUT / 'inputs/writes.tsv'),
                                       OUT / 'inputs/aborts.tsv')
    return scorer, classes


def preflight(manifest, classes):
    path = OUT / 'preflight.json'
    if path.exists():
        result = json.loads(path.read_text())
        assert result['status'] == 'pass'
        return result
    expected = json.loads((SOURCE / 'verifier/expected_unnecessary_abort_txn_ids.json').read_text())
    oracle_check = json.loads((OUT / 'preflight/oracle-check.json').read_text())
    assert oracle_check['exact'] and oracle_check['image_id'] == manifest['image_id']
    work = OUT / 'preflight/independent'
    execution = sandbox((OUT / 'references/access_order_sweep.py').read_text(), work, manifest['image_id'])
    assert execution['returncode'] == 0 and execution['output_loadable'], execution
    assert json.loads((work / 'unnecessary_aborts.json').read_text()) == expected
    independent = json.loads((work / 'classes.json').read_text())
    for name, values in zip(('all_abort', 'hard_abort', 'necessary_soft'), classes):
        assert set(independent[name]) == values, name
    assert classes[0] - classes[1] - classes[2] == set(expected)
    result = {'status': 'pass', 'oracle': oracle_check, 'independent_execution': execution,
              'independent_equals_expected': True, 'independent_classes_equal_native': True,
              'class_counts': {key: len(value) for key, value in independent.items()}}
    shared.save(path, result)
    return result


def grade(work, scorer, classes):
    output = work / 'unnecessary_aborts.json'
    values = json.loads(output.read_text())
    tests = shared.module(SOURCE / 'verifier/test_outputs.py', 'trusted_tictoc_structure')
    tests.OUTPUT_PATH = str(output)
    instance = tests.TestTicTocUnnecessaryAbortDetection()
    checks = []
    for name in ('test_output_file_exists', 'test_output_is_json_integer_array', 'test_output_is_sorted_and_unique'):
        try:
            getattr(instance, name)()
            checks.append({'name': name, 'pass': True})
        except Exception as error:
            checks.append({'name': name, 'pass': False, 'error': str(error)[:500]})
    schema = (isinstance(values, list) and all(type(v) is int and v >= 0 for v in values)
              and values == sorted(set(values)))
    if not schema:
        return {'schema_valid': False, 'exact': False, 'native_structure_checks': checks,
                'native_reward': 0.0, 'reason': 'invalid output schema'}
    predicted = set(values)
    expected = set(json.loads((SOURCE / 'verifier/expected_unnecessary_abort_txn_ids.json').read_text()))
    reward, reason = scorer.policy_ladder_reward(predicted, expected, *classes)
    tp, fp, fn = len(predicted & expected), len(predicted - expected), len(expected - predicted)
    return {'schema_valid': True, 'exact': predicted == expected, 'predicted_count': len(predicted),
            'expected_count': len(expected), 'tp': tp, 'fp': fp, 'fn': fn,
            'precision': tp / len(predicted) if predicted else None, 'recall': tp / len(expected),
            'fp_hard': len(predicted & classes[1]), 'fp_necessary_soft': len(predicted & classes[2]),
            'fp_non_abort': len(predicted - classes[0]), 'native_reward': reward, 'native_reason': reason,
            'native_structure_checks': checks, 'output_sha256': shared.digest(output)}


def retryable(path):
    if not path.exists():
        return False
    record = json.loads(path.read_text())
    if record.get('status') != 'service_failure' or record.get('text'):
        return False
    events = path.with_suffix('.sse.ndjson')
    if not events.exists():
        return False
    for line in events.read_text().splitlines():
        event = json.loads(line)
        if event.get('type') == 'response.failed':
            response = event.get('response', {})
            return not response.get('output') and response.get('error', {}).get('code') == 'gateway_concurrency_limit'
    return False


def request(path, messages, manifest):
    attempts = [path] + [path.with_name(f'response.transport-retry-{i}.json') for i in (1, 2)]
    for index, attempt in enumerate(attempts):
        if index and not attempt.exists():
            print(json.dumps({'transport_retry': index, 'request': str(path.relative_to(OUT))}), flush=True)
            time.sleep(20)
        try:
            result = provider.request(attempt, messages, manifest, max_tokens=manifest['max_output_tokens'])
            shared.save(path.with_name('transport-routing.json'), {
                'attempts': [str(p.relative_to(OUT)) for p in attempts[:index + 1]],
                'successful_response': str(attempt.relative_to(OUT)),
            })
            return result
        except RuntimeError:
            if not retryable(attempt) or index == 2:
                raise


def run_cell(item, manifest, scorer, classes):
    cell = OUT / 'runs' / item['cell']
    path = cell / 'result.json'
    if path.exists():
        return json.loads(path.read_text())
    messages = [{'role': 'system', 'content': manifest['system']},
                {'role': 'user', 'content': (OUT / 'prompts' / f'{item["condition"]}.txt').read_text()}]
    rounds, status, result = [], 'program_failure', {'exact': False}
    for number in range(1, manifest['max_rounds'] + 1):
        folder = cell / f'round-{number}'
        response = request(folder / 'response.json', messages, manifest)
        text = response['text']
        fenced = re.fullmatch(r'\s*```(?:python|py)?\s*\n(.*?)\n```\s*', text, re.DOTALL)
        code = fenced.group(1) if fenced else text.strip()
        execution = sandbox(code, folder / 'work', manifest['image_id'])
        rounds.append({'round': number, 'usage': response['usage'],
                       'response_model': response.get('response_model'),
                       'request_elapsed_s': response['elapsed_s'], 'execution': execution})
        if execution['returncode'] == 0 and execution['output_loadable']:
            result = grade(folder / 'work', scorer, classes)
            shared.save(folder / 'grade.json', result)
            status = 'program_completed'
            break
        messages += [{'role': 'assistant', 'content': text},
                     {'role': 'user', 'content': 'Execution tool result:\n' + json.dumps(execution) +
                      '\nReturn a revised complete Python program. No correctness feedback is available.'}]
    result = {**item, 'status': status, 'rounds': rounds, **result}
    shared.save(path, result)
    return result


def summarize(manifest):
    records = []
    for item in manifest['order']:
        path = OUT / 'runs' / item['cell'] / 'result.json'
        if path.exists():
            records.append(json.loads(path.read_text()))
    groups = {}
    for c in 'ABCD':
        selected = [r for r in records if r['condition'] == c]
        rounds = [r for cell in selected for r in cell['rounds']]
        groups[c] = {'completed_cells': len(selected), 'exact': sum(r['exact'] for r in selected),
                     'precision': [r.get('precision') for r in selected],
                     'recall': [r.get('recall') for r in selected],
                     'fp': [r.get('fp') for r in selected], 'fn': [r.get('fn') for r in selected],
                     'native_reward': [r.get('native_reward') for r in selected],
                     'successful_requests': len(rounds),
                     'input_tokens': sum(r['usage'].get('input_tokens', 0) for r in rounds),
                     'output_tokens': sum(r['usage'].get('output_tokens', 0) for r in rounds)}
    attempts = []
    for p in sorted((OUT / 'runs').glob('*/round-*/response*.json')):
        record = json.loads(p.read_text())
        if 'status' in record:
            attempts.append({'path': str(p.relative_to(OUT)), 'status': record['status'],
                             'usage': record.get('usage', {})})
    summary = {'status': 'completed' if len(records) == 8 else 'incomplete',
               'model': manifest['model'], 'independent_tasks': 1, 'groups': groups,
               'transport_attempts': attempts, 'service_failures_are_not_task_failures': True}
    shared.save(OUT / 'batch-status.json', summary)
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    manifest = prepare()
    validate(manifest)
    scorer, classes = native_classes()
    audit = preflight(manifest, classes)
    print(json.dumps({'prepared': True, 'preflight': audit['status'],
                      'class_counts': audit['class_counts'], 'prompt_bytes': manifest['prompt_bytes'],
                      'order': manifest['order']}), flush=True)
    if args.run:
        try:
            for item in manifest['order']:
                result = run_cell(item, manifest, scorer, classes)
                summarize(manifest)
                print(json.dumps({k: result.get(k) for k in ('cell', 'status', 'exact', 'tp', 'fp', 'fn', 'native_reward')}), flush=True)
        except RuntimeError as error:
            summary = summarize(manifest)
            summary.update(status='stopped', reason=str(error))
            shared.save(OUT / 'batch-status.json', summary)
            print(json.dumps({'status': 'stopped', 'reason': str(error)}), flush=True)
            return 2
        print(json.dumps(summarize(manifest)), flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
