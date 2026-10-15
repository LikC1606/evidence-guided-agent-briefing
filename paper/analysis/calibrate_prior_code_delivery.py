#!/usr/bin/env python3
"""Task-independent service calibration with frozen cost-based selection."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
import json
import os
from pathlib import Path
import random
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parent))
import prior_condition_evaluator as evaluator
from prior_cost_kernels import append, digest, records, write_json
from run_prior_condition_transfer import extract_code

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUT = HERE / 'results/prior_code_delivery_calibration_raw'
PROTOCOL = REPO / 'docs/prior-code-delivery-calibration-protocol.md'
BASE_URL = 'http://47.114.62.223/v1'
CONFIGS = {
    'glm_default': {'model': 'glm-flash', 'envelope': 'plain', 'extra': {}},
    'glm_disabled': {'model': 'glm-flash', 'envelope': 'plain', 'extra': {'thinking': {'type': 'disabled'}}},
    'glm_json': {'model': 'glm-flash', 'envelope': 'json', 'extra': {'response_format': {'type': 'json_object'}}},
    'deepseek_default': {'model': 'deepseek', 'envelope': 'plain', 'extra': {}},
}
TASKS = {
    'character_runs': {
        'contract': "Define analyze(data). data is an ASCII string. Return a list of [character, positive integer count] lists for its maximal consecutive runs, in original order. Empty input returns []. Example: 'aaBaa!' returns [['a',2],['B',1],['a',2],['!',1]]. No external files or tools.",
        'fixtures': [('', []), ('a', [['a', 1]]), ('zzZZzz', [['z', 2], ['Z', 2], ['z', 2]]), ('  A\n\nA', [[' ', 2], ['A', 1], ['\n', 2], ['A', 1]])],
    },
    'nested_integer_list': {
        'contract': "Define analyze(data). data is an arbitrarily nested list containing only lists and integers (no bools). Nesting depth is <=20. Return all integer leaves in left-to-right order as one flat list. Empty lists contribute nothing. Example: [1,[2,[],[3]],4] returns [1,2,3,4]. The input must not be mutated. No external files or tools.",
        'fixtures': [([], []), ([1, [2, [], [3]], 4], [1, 2, 3, 4]), ([[[[0]]], [-1, [7]], []], [0, -1, 7]), ([5, 5, [5]], [5, 5, 5])],
    },
    'ascii_word_counts': {
        'contract': "Define analyze(data). data is an ASCII string. A word is a maximal consecutive run of letters A-Z or a-z. All other characters, including digits and underscore, separate words. Return a dictionary mapping each lowercased word to its integer frequency; no word ordering requirement. Example: 'Hi_hi2HI!' returns {'hi':3}. Empty input returns {}. No external files or tools.",
        'fixtures': [('', {}), ('Hi_hi2HI!', {'hi': 3}), ('123__\n', {}), ('ABC xyz abc\tXyZ Q', {'abc': 2, 'xyz': 2, 'q': 1})],
    },
}


def hashes():
    return {str(p.relative_to(REPO)): digest(p) for p in [Path(__file__), PROTOCOL,
            HERE / 'prior_condition_evaluator.py', HERE / 'prior_condition_executor_corrected.py',
            HERE / 'prior_condition_public.py', HERE / 'prior_cost_kernels.py', HERE / 'run_prior_condition_transfer.py']}


def payload(config, task):
    mode = 'Return only one JSON object with exactly the key code, whose string value is the complete Python program.' if config['envelope'] == 'json' else 'Return only a Python program, bare or inside one complete Python code fence.'
    return {'model': config['model'], 'messages': [
        {'role': 'system', 'content': 'Implement a small utility function exactly as specified. ' + mode},
        {'role': 'user', 'content': task['contract']}], 'max_tokens': 4096, 'temperature': .6, **config['extra']}


def request(payload):
    started = time.monotonic()
    req = urllib.request.Request(BASE_URL + '/chat/completions', data=json.dumps(payload).encode(),
                                headers={'Authorization': 'Bearer ' + os.environ['WESTLAKEHPC_API_KEY'], 'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req, timeout=120) as response:
            raw = response.read(2_000_001)
        if len(raw) > 2_000_000:
            return {'status': 'oversize_unknown', 'elapsed_s': time.monotonic()-started}
        body = json.loads(raw)
        choice = (body.get('choices') or [{}])[0]
        message = choice.get('message') or {}
        return {'status': 'response', 'body': body, 'text': message.get('content') or '',
                'reasoning_chars': len(message.get('reasoning_content') or message.get('reasoning') or ''),
                'finish_reason': choice.get('finish_reason'), 'usage': body.get('usage') or {},
                'elapsed_s': time.monotonic()-started}
    except urllib.error.HTTPError as e:
        return {'status': 'http_error', 'http_status': e.code, 'error': e.read(1500).decode(errors='replace'), 'elapsed_s': time.monotonic()-started}
    except Exception as e:
        return {'status': 'transport_unknown', 'error_type': type(e).__name__, 'elapsed_s': time.monotonic()-started}


def extract(text, envelope):
    if envelope == 'plain':
        return extract_code(text)
    try:
        obj = json.loads(text)
        return obj['code'] if isinstance(obj, dict) and set(obj) == {'code'} and isinstance(obj['code'], str) else None
    except ValueError:
        return None


def evaluate(code, fixtures):
    evaluator.EXECUTOR = HERE / 'prior_condition_executor_corrected.py'
    if not code:
        return []
    result = []
    def exact(actual, expected):
        if type(actual) is not type(expected):
            return False
        if isinstance(expected, list):
            return len(actual) == len(expected) and all(exact(a, b) for a, b in zip(actual, expected))
        if isinstance(expected, dict):
            return set(actual) == set(expected) and all(exact(actual[k], v) for k, v in expected.items())
        return actual == expected
    for data, expected in fixtures:
        run = evaluator.execute(code, data)
        result.append({**run, 'correct': run['executed'] and exact(run['output'], expected)})
    return result


def freeze():
    assert not (OUT / 'manifest.json').exists()
    cells = [{'cell_id': config_id + ':' + task_id, 'config_id': config_id, 'task_id': task_id,
              'payload': payload(config, task)} for config_id, config in CONFIGS.items() for task_id, task in TASKS.items()]
    random.Random(280108).shuffle(cells)
    OUT.mkdir(parents=True, exist_ok=True)
    write_json(OUT / 'manifest.json', {'source_hashes': hashes(), 'base_url': BASE_URL, 'configs': CONFIGS,
                                     'tasks': TASKS, 'cells': cells, 'planned_calls': 12, 'frozen_at': time.time()})
    print(json.dumps({'frozen_calls': 12, 'manifest_sha256': digest(OUT / 'manifest.json')}))


def run():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    assert manifest['source_hashes'] == hashes()
    with (OUT / 'run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        previous = records(OUT / 'runs.jsonl')
        done = {r['cell_id'] for r in previous}
        assert len(done) == len(previous)
        assert not ({r['cell_id'] for r in records(OUT / 'started.jsonl')} - done)
        remaining = [c for c in manifest['cells'] if c['cell_id'] not in done]
        def one(cell):
            response = request(cell['payload'])
            code = extract(response.get('text', ''), CONFIGS[cell['config_id']]['envelope'])
            valid_budget = response.get('finish_reason') != 'length'
            scores = evaluate(code, TASKS[cell['task_id']]['fixtures']) if response['status'] == 'response' and valid_budget else []
            return {**{k: v for k, v in cell.items() if k != 'payload'}, **response, 'code': code,
                    'scores': scores, 'budget_valid': valid_budget,
                    'task_correct': len(scores) == len(TASKS[cell['task_id']]['fixtures']) and all(s['correct'] for s in scores)}
        with (OUT / 'started.jsonl').open('a') as intents, (OUT / 'runs.jsonl').open('a') as output:
            with ThreadPoolExecutor(max_workers=2) as pool:
                pending, index = {}, 0
                while index < len(remaining) or pending:
                    while len(pending) < 2 and index < len(remaining):
                        cell = remaining[index]
                        append(intents, {'cell_id': cell['cell_id'], 'started_at': time.time()})
                        pending[pool.submit(one, cell)] = cell
                        index += 1
                    future = next(as_completed(pending))
                    row = future.result()
                    pending.pop(future)
                    append(output, row)
                    done.add(row['cell_id'])
                    print(json.dumps({'completed': len(done), 'planned': 12, 'cell_id': row['cell_id'],
                                      'status': row['status'], 'correct': row['task_correct']}), flush=True)


def analyze():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    rows = records(OUT / 'runs.jsonl')
    assert len(rows) == 12 and {r['cell_id'] for r in rows} == {c['cell_id'] for c in manifest['cells']}
    summary = []
    for config_id in CONFIGS:
        group = [r for r in rows if r['config_id'] == config_id]
        eligible = all(r['status'] == 'response' and r['task_correct'] and r['budget_valid'] and
                       'completion_tokens' in r.get('usage', {}) for r in group)
        summary.append({'config_id': config_id, 'correct': sum(r['task_correct'] for r in group),
                        'responses': sum(r['status'] == 'response' for r in group),
                        'length': sum(not r['budget_valid'] for r in group),
                        'reasoning_chars': sum(r.get('reasoning_chars', 0) for r in group),
                        'completion_tokens': sum(r.get('usage', {}).get('completion_tokens', 0) for r in group),
                        'elapsed_s': sum(r['elapsed_s'] for r in group), 'eligible': eligible})
    eligible = sorted([r for r in summary if r['eligible']], key=lambda r: (r['completion_tokens'], r['elapsed_s'], r['config_id']))
    selected = eligible[0]['config_id'] if eligible else None
    report = {'manifest_sha256': digest(OUT / 'manifest.json'), 'raw_sha256': digest(OUT / 'runs.jsonl'),
              'summary': summary, 'selected_config_id': selected, 'selected_config': CONFIGS[selected] if selected else None,
              'limitation': 'Three small non-scientific utilities do not establish scientific-program delivery reliability.'}
    write_json(OUT / 'analysis.json', report)
    lines = ['# Task-independent delivery calibration', '',
             '12 frozen gateway requests, three utility tasks per configuration. All expected outputs were host-only. Old scientific responses are unchanged.', '',
             '| Configuration | Correct / 3 | Responses | Length | Reasoning characters | Completion tokens | Eligible |',
             '|---|---:|---:|---:|---:|---:|---|']
    for r in summary:
        lines.append(f"| {r['config_id']} | {r['correct']} | {r['responses']} | {r['length']} | {r['reasoning_chars']} | {r['completion_tokens']} | {r['eligible']} |")
    lines += ['', f'Fixed-rule selection: {selected or "none"}.', '',
              'Requested optional fields are preserved in the manifest. Reasoning fields and returned content must be inspected before claiming a mode is active. Calibration selection is based on correctness and observed token cost, not on scientific results. Eligibility on three utilities is not a reliability guarantee or an effectiveness result.']
    (OUT / 'analysis.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps({'summary': summary, 'selected_config_id': selected, 'selected_config': report['selected_config']}))


def main():
    action = sys.argv[1]
    {'freeze': freeze, 'run': run, 'analyze': analyze}[action]()


if __name__ == '__main__':
    main()
