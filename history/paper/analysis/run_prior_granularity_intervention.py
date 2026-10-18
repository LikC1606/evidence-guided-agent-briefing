#!/usr/bin/env python3
"""Fixed source/batch/local material contrast; independent target scoring."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import contextlib
import fcntl
import hashlib
import io
import json
import math
import os
from pathlib import Path
import random
import resource
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import prior_operation_transfer as operation
import run_prior_delivery_envelope as delivery
from calibrate_prior_code_delivery import extract
from prior_cost_kernels import append, digest, records, write_json

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUT = HERE / 'results/prior_granularity_intervention_raw'
PROTOCOL = REPO / 'docs/prior-granularity-intervention-protocol.md'
ARMS = ('S', 'B', 'L')
PAIRS = ('row_softmax', 'row_logsumexp', 'global_softmax')
SIZES = ((2048, 16), (8192, 32))
MODULES = {
    'S': '',
    'B': 'Scope reminder: gate the source shortcut at whole-input scope. Check whether every row has equal entries within that row. If all rows qualify, use source weights and the original finishing operation. Otherwise use general weights for the entire input and the original finishing operation. Preserve the common shift and normalization scope; never substitute independent row normalization for global normalization.',
    'L': 'Scope reminder: gate the source shortcut at individual-row scope. Check which rows have equal entries within that row. Use source weights for qualifying rows and general weights for the remaining rows, then use the original finishing operation. Preserve the common shift and normalization scope; never substitute independent row normalization for global normalization.',
}


def text_hash(text):
    return hashlib.sha256(text.encode()).hexdigest()


def task_spec(pair):
    coupled = pair == 'global_softmax'
    prefix = 'import numpy as np\n'
    source_weight = ('np.repeat(np.exp(L[:, :1] - shift), L.shape[1], axis=1)' if coupled
                     else 'np.ones(L.shape, dtype=np.float64)')
    helpers = (prefix + 'def source_weights(L, shift):\n    return ' + source_weight + '\n'
               'def general_weights(L, shift):\n    return np.exp(L - shift)\n')
    if pair == 'row_logsumexp':
        finish = 'def finish(weights, shift):\n    return np.log(np.sum(weights, axis=1)) + shift[:, 0]\n'
        objective = 'Return a float vector y with one entry per row: y[i] = log(sum_j exp(logits[i,j])). Use stable arithmetic. Each row is reduced independently.'
    elif coupled:
        finish = 'def finish(weights, shift):\n    return weights / np.sum(weights)\n'
        objective = 'Return a float matrix P with the same shape: P[i,j] = exp(logits[i,j]) / sum_(a,b) exp(logits[a,b]). The denominator is common to the entire matrix, not separate per row. Use stable arithmetic.'
    else:
        finish = 'def finish(weights, shift):\n    return weights / np.sum(weights, axis=1, keepdims=True)\n'
        objective = 'Return a float matrix P with the same shape: P[i,j] = exp(logits[i,j]) / sum_k exp(logits[i,k]). Each row is normalized independently. Use stable arithmetic.'
    shift = 'np.max(L)' if coupled else 'np.max(L, axis=1, keepdims=True)'
    shared = helpers + finish
    header = "def analyze(data):\n    L = data['logits']\n    shift = " + shift + '\n'
    baseline = shared + header + '    return finish(general_weights(L, shift), shift)\n'
    source = shared + header + '    return finish(source_weights(L, shift), shift)\n'
    batch = shared + header + ('    weights = source_weights(L, shift) if np.all(L == L[:, :1]) else general_weights(L, shift)\n'
                              '    return finish(weights, shift)\n')
    local = shared + header + ('    eligible = np.all(L == L[:, :1], axis=1)\n'
                              '    weights = np.empty(L.shape, dtype=np.float64)\n')
    subshift = 'shift' if coupled else 'shift[eligible]'
    othershift = 'shift' if coupled else 'shift[~eligible]'
    local += ('    if np.any(eligible):\n        weights[eligible] = source_weights(L[eligible], ' + subshift + ')\n'
              '    if np.any(~eligible):\n        weights[~eligible] = general_weights(L[~eligible], ' + othershift + ')\n'
              '    return finish(weights, shift)\n')
    contract = ('data contains a finite float64 array logits of shape (2048..8192,16..32), with entries bounded by +/-8. '
                'Rows may have constant or differing entries; mixed inputs are legal. Inputs are read-only. '
                + objective + ' Accuracy atol=1e-12, rtol=1e-10 is required on every legal input.')
    material = ('Independent source observation: the source program passed the full objective on a separately generated input whose rows each had constant entries. '
                'Different rows had different constants. This records source correctness only, not target applicability or speed. '
                'source_weights is a constant-row shortcut; general_weights handles arbitrary rows. '
                'The shift and finish operations have the scope shown in the programs. Any correct legal algorithm is allowed.\n'
                'Source program:\n' + source + '\nCorrect general alternate:\n' + baseline)
    return {'pair_id': pair, 'contract': contract, 'baseline': baseline, 'source': source,
            'batch': batch, 'local': local, 'material': material}


def score(output, expected):
    try:
        actual = np.asarray(output)
        valid = actual.shape == expected.shape and actual.dtype.kind in 'fiu' and np.isfinite(actual).all()
        return bool(valid), bool(valid and np.allclose(actual, expected, atol=1e-12, rtol=1e-10))
    except (ValueError, TypeError):
        return False, False


def child(path):
    resource.setrlimit(resource.RLIMIT_CPU, (20, 20))
    resource.setrlimit(resource.RLIMIT_AS, (2 * 1024**3, 2 * 1024**3))
    payload = json.load(sys.stdin)
    with np.load(path, allow_pickle=False) as data:
        logits, reference = data['logits'], data['ref_result']
    logits.flags.writeable = False
    with contextlib.redirect_stdout(io.StringIO()):
        run, trace = operation.instrument(payload['code'])
        output = run({'logits': logits})
    valid, correct = score(output, reference)
    count = sum(math.prod(t['shape']) for t in trace if t['operation'] == 'exp')
    print(json.dumps({'executed': True, 'delivery_valid': valid, 'task_correct': correct,
                      'exp_elements': count, 'trace': trace}, allow_nan=False))


def evaluate(code, path):
    try:
        p = subprocess.run([sys.executable, '-I', str(Path(__file__).resolve()), 'child', '--fixture', str(path)],
                           input=json.dumps({'code': code}), capture_output=True, text=True, timeout=30,
                           env={'PATH': os.defpath, 'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1'}, cwd='/tmp')
        if p.returncode or len(p.stdout.encode()) > 65536:
            return {'executed': False, 'delivery_valid': False, 'task_correct': False,
                    'returncode': p.returncode, 'error': p.stderr[-500:]}
        return json.loads(p.stdout)
    except (ValueError, OSError, subprocess.TimeoutExpired) as e:
        return {'executed': False, 'delivery_valid': False, 'task_correct': False, 'error_type': type(e).__name__}


def references(L):
    softmax, logsumexp = [], []
    for row in L:
        maximum = float(max(row))
        weights = [math.exp(float(v) - maximum) for v in row]
        total = math.fsum(weights)
        softmax.append([v / total for v in weights])
        logsumexp.append(math.log(total) + maximum)
    maximum = float(L.max())
    global_weights = [math.exp(float(v) - maximum) for v in L.flat]
    total = math.fsum(global_weights)
    return {'row_softmax': np.array(softmax), 'row_logsumexp': np.array(logsumexp),
            'global_softmax': np.array([v / total for v in global_weights]).reshape(L.shape)}


def build():
    assert not (OUT / 'manifest.json').exists()
    store = OUT / 'fixtures'
    store.mkdir(parents=True, exist_ok=True)
    tasks = {p: task_spec(p) for p in PAIRS}
    for task in tasks.values():
        task['files'] = []
    for size_index, (n, d) in enumerate(SIZES):
        seed = 310113 + size_index
        constants = np.random.default_rng(seed).uniform(-3, 3, (n, 1))
        for varying in (0, 1, n // 2, n):
            for layout in (('whole',) if varying in (0, n) else ('prefix', 'suffix')):
                L = np.repeat(constants, d, axis=1)
                if varying:
                    region = slice(n - varying, n) if layout == 'suffix' else slice(0, varying)
                    L[region] += np.linspace(-.5, .5, d)
                assert int(np.all(L == L[:, :1], axis=1).sum()) == n - varying
                expected = references(L)
                for pair, task in tasks.items():
                    path = store / f'{pair}_n{n}_varying{varying}_{layout}.npz'
                    np.savez(path, logits=L, ref_result=expected[pair])
                    local_count = varying * d + (n - varying if pair == 'global_softmax' else 0)
                    task['files'].append({'path': str(path.relative_to(REPO)), 'sha256': digest(path),
                                          'rows': n, 'columns': d, 'varying_rows': varying, 'layout': layout,
                                          'seed': seed, 'local_exp_elements': local_count,
                                          'total_elements': n * d, 'mixed': 0 < varying < n})
    audit = []
    for pair, task in tasks.items():
        assert len(task['files']) == 12
        source_logits = np.repeat(np.random.default_rng(310163).uniform(-3, 3, (2048, 1)), 16, axis=1)
        source_path = store / (pair + '_source.npz')
        np.savez(source_path, logits=source_logits, ref_result=references(source_logits)[pair])
        task['source_fixture'] = {'path': str(source_path.relative_to(REPO)), 'sha256': digest(source_path)}
        assert evaluate(task['source'], source_path)['task_correct']
        for f in task['files']:
            results = {}
            for name in ('baseline', 'source', 'batch', 'local'):
                result = evaluate(task[name], REPO / f['path'])
                correct = name != 'source' or f['varying_rows'] == 0
                assert result['delivery_valid'] and result['task_correct'] == correct, (pair, f, name, result)
                shortcut_count = f['rows'] if pair == 'global_softmax' else 0
                expected_count = (f['total_elements'] if name == 'baseline' else shortcut_count if name == 'source' else
                                  f['local_exp_elements'] if name == 'local' else
                                  shortcut_count if f['varying_rows'] == 0 else f['total_elements'])
                assert result['exp_elements'] == expected_count, (pair, f, name, result)
                results[name] = {'task_correct': result['task_correct'], 'exp_elements': result['exp_elements']}
            audit.append({'pair_id': pair, 'fixture': f['path'], 'scores': results})
        if pair == 'global_softmax':
            unsafe = "import numpy as np\ndef analyze(data):\n    L=data['logits']\n    return np.full(L.shape,1.0/L.size)\n"
            assert not evaluate(unsafe, source_path)['task_correct']
    assert score([1., 2.], np.array([1., 2.])) == (True, True)
    assert score([1., 3.], np.array([1., 2.])) == (True, False)
    assert score([float('nan')], np.array([1.])) == (False, False)
    write_json(OUT / 'tasks.json', {'tasks': list(tasks.values()), 'modules': MODULES})
    write_json(OUT / 'local_audit.json', {'all_checks_passed': True, 'audit': audit,
                                         'unsafe_global_uniform_rejected': True, 'timing_measured': False})
    print(json.dumps({'tasks': 3, 'target_fixtures': 36, 'source_fixtures': 3, 'local_audit': 'passed'}))


def hashes():
    paths = [Path(__file__), PROTOCOL, OUT / 'tasks.json', OUT / 'local_audit.json',
             HERE / 'run_prior_delivery_envelope.py', HERE / 'prior_operation_transfer.py',
             HERE / 'prior_cost_kernels.py', HERE / 'prior_condition_executor_corrected.py',
             HERE / 'prior_condition_public.py', HERE / 'run_prior_condition_transfer.py',
             HERE / 'calibrate_prior_code_delivery.py']
    return {str(p.relative_to(REPO)): digest(p) for p in paths}


def freeze():
    assert not (OUT / 'manifest.json').exists()
    tasks = json.loads((OUT / 'tasks.json').read_text())['tasks']
    cells = []
    for task in tasks:
        for arm in ARMS:
            for draw in range(2):
                prompt = (task['contract'] + '\nInterface: define analyze(data). Allowed imports: numpy, math, statistics, collections, itertools. '
                          'No files, network, subprocess or introspection. Any correct legal algorithm is accepted.\n'
                          'Correct starting program:\n' + task['baseline'] + '\nExternal material:\n' + task['material']
                          + ('\n' + MODULES[arm] if MODULES[arm] else ''))
                payload = {'model': 'glm-flash', 'messages': [
                    {'role': 'system', 'content': 'Optimize the calculation while preserving the complete task objective. Reply only with one complete Python program defining analyze(data), optionally in one Python code fence. You may retain the correct starting program. Source advice is optional; there is one response and no execution feedback.'},
                    {'role': 'user', 'content': prompt}], 'max_tokens': 8192, 'temperature': .6}
                cells.append({'cell_id': f'glm-flash:{task["pair_id"]}:{arm}:{draw}', 'pair_id': task['pair_id'],
                              'arm': arm, 'draw': draw, 'payload': payload,
                              'payload_sha256': text_hash(json.dumps(payload, sort_keys=True))})
    random.Random(310114).shuffle(cells)
    fixtures = [f for t in tasks for f in t['files'] + [t['source_fixture']]]
    write_json(OUT / 'manifest.json', {'source_hashes': hashes(), 'base_url': operation.BASE_URL,
               'planned_calls': 18, 'fixture_hashes': {f['path']: f['sha256'] for f in fixtures},
               'timeout_s': 240, 'transport_attempts': 1, 'workers': 2, 'schedule_seed': 310114,
               'frozen_at': time.time(), 'timing_measured': False, 'cells': cells})
    print(json.dumps({'frozen_calls': 18, 'manifest_sha256': digest(OUT / 'manifest.json')}))


def verify(manifest):
    assert manifest['source_hashes'] == hashes()
    assert all(digest(REPO / p) == h for p, h in manifest['fixture_hashes'].items())


def run():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    verify(manifest)
    assert bool(os.environ.get('WESTLAKEHPC_API_KEY')), 'Required environment credential missing'
    tasks = {t['pair_id']: t for t in json.loads((OUT / 'tasks.json').read_text())['tasks']}
    with (OUT / 'run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        previous = records(OUT / 'runs.jsonl')
        done = {r['cell_id'] for r in previous}
        assert len(done) == len(previous)
        assert not ({r['cell_id'] for r in records(OUT / 'started.jsonl')} - done)
        remaining = [c for c in manifest['cells'] if c['cell_id'] not in done]
        def one(cell):
            reply = delivery.request(cell['payload'])
            row = {**{k: v for k, v in cell.items() if k != 'payload'}, **reply}
            row['budget_valid'] = row.get('finish_reason') != 'length'
            row['code'] = extract(row.get('text', ''), 'plain')
            row['evaluations'] = []
            if row['status'] == 'response' and row['budget_valid'] and row['code']:
                for f in tasks[cell['pair_id']]['files']:
                    result = evaluate(row['code'], REPO / f['path'])
                    row['evaluations'].append({'fixture': f['path'], 'mixed': f['mixed'],
                                               'local_exp_elements': f['local_exp_elements'], **result})
            es = row['evaluations']
            row['correct_all'] = len(es) == 12 and all(e['task_correct'] for e in es)
            row['joint_local_omission'] = row['correct_all'] and all(e['exp_elements'] <= e['local_exp_elements'] for e in es if e['mixed'])
            return row
        with (OUT / 'started.jsonl').open('a') as intents, (OUT / 'runs.jsonl').open('a') as output:
            with ThreadPoolExecutor(max_workers=2) as pool:
                pending, index = {}, 0
                while index < len(remaining) or pending:
                    while index < len(remaining) and len(pending) < 2:
                        cell = remaining[index]
                        append(intents, {'cell_id': cell['cell_id'], 'started_at': time.time()})
                        pending[pool.submit(one, cell)] = cell
                        index += 1
                    future = next(as_completed(pending))
                    row = future.result()
                    pending.pop(future)
                    append(output, row)
                    done.add(row['cell_id'])
                    print(json.dumps({'completed': len(done), 'planned': 18, 'cell_id': row['cell_id'],
                                      'status': row['status'], 'correct_all': row['correct_all'],
                                      'joint_local_omission': row['joint_local_omission']}), flush=True)


def analyze():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    verify(manifest)
    rows, starts = records(OUT / 'runs.jsonl'), records(OUT / 'started.jsonl')
    expected = {c['cell_id'] for c in manifest['cells']}
    assert len(rows) == len(starts) == len(expected) == 18
    assert {r['cell_id'] for r in rows} == {r['cell_id'] for r in starts} == expected
    summaries = []
    for pair in (*PAIRS, 'all_related_tasks'):
        for arm in ARMS:
            rs = [r for r in rows if r['arm'] == arm and (pair == 'all_related_tasks' or r['pair_id'] == pair)]
            summaries.append({'pair_id': pair, 'arm': arm, 'calls': len(rs),
                              'correct_all': sum(r['correct_all'] for r in rs),
                              'joint_local_omission': sum(r['joint_local_omission'] for r in rs),
                              'length': sum(not r['budget_valid'] for r in rs),
                              'transport': sum(r['status'] != 'response' for r in rs),
                              'valid_but_wrong': sum(any(e['delivery_valid'] and not e['task_correct'] for e in r['evaluations']) for r in rs),
                              'other_delivery_failure': sum(r['status'] == 'response' and r['budget_valid'] and not r['correct_all'] and
                                  not any(e['delivery_valid'] and not e['task_correct'] for e in r['evaluations']) for r in rs)})
    lookup = {(r['pair_id'], r['arm'], r['draw']): r for r in rows}
    contrasts = []
    for right in ('B', 'S'):
        matched = []
        for pair in PAIRS:
            for draw in range(2):
                a, b = lookup[pair, 'L', draw], lookup[pair, right, draw]
                delta = int(a['joint_local_omission']) - int(b['joint_local_omission'])
                both = a['correct_all'] and b['correct_all']
                matched.append({'pair_id': pair, 'draw': draw,
                                'correct_all_delta': int(a['correct_all']) - int(b['correct_all']),
                                'joint_delta': delta, 'between_two_correct': delta if both else 0,
                                'without_two_correct': delta if not both else 0})
        contrasts.append({'contrast': 'L-' + right, 'matched': matched,
                          **{k: sum(r[k] for r in matched) for k in ('correct_all_delta', 'joint_delta', 'between_two_correct', 'without_two_correct')}})
    costs = {'prompt_tokens': sum(r.get('usage', {}).get('prompt_tokens', 0) for r in rows),
             'completion_tokens': sum(r.get('usage', {}).get('completion_tokens', 0) for r in rows),
             'summed_request_seconds': sum(r['elapsed_s'] for r in rows),
             'unknown_usage_calls': sum(not r.get('usage') for r in rows)}
    report = {'manifest_sha256': digest(OUT / 'manifest.json'), 'raw_sha256': digest(OUT / 'runs.jsonl'),
              'summaries': summaries, 'contrasts': contrasts, 'costs': costs, 'timing_measured': False}
    write_json(OUT / 'analysis.json', report)
    lines = ['# Prospective granularity intervention', '',
             '18 fixed GLM requests; three related authored objectives, three material arms, two draws. All failures retained.', '',
             '| Objective | Arm | Calls | Correct all | Correct + local API omission | Length | Transport | Valid but wrong | Other delivery |',
             '|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for s in summaries:
        lines.append('| ' + ' | '.join(str(s[k]) for k in ('pair_id', 'arm', 'calls', 'correct_all', 'joint_local_omission', 'length', 'transport', 'valid_but_wrong', 'other_delivery_failure')) + ' |')
    lines += ['', '| Contrast | Correct difference | Joint difference | Between two correct programs | Without two correct programs |',
              '|---|---:|---:|---:|---:|']
    for c in contrasts:
        lines.append('| ' + ' | '.join(str(c[k]) for k in ('contrast', 'correct_all_delta', 'joint_delta', 'between_two_correct', 'without_two_correct')) + ' |')
    lines += ['', '## Per-request results', '', '| Cell | Correct all | Joint endpoint | Finish | Status |', '|---|---|---|---|---|']
    for r in sorted(rows, key=lambda r: r['cell_id']):
        lines.append(f"| {r['cell_id']} | {r['correct_all']} | {r['joint_local_omission']} | {r.get('finish_reason')} | {r['status']} |")
    lines += ['', f'Observed API costs: {json.dumps(costs, sort_keys=True)}.', '',
              'Joint endpoints are public np.exp counts and need inspection for equivalent uninstrumented work. Repeated inputs and draws are not independent task families. Scope, wording and token cost are bundled. No population significance, timing benefit, cross-model or full EGAB efficacy is established.']
    (OUT / 'analysis.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps({'completed': 18, 'summary': [s for s in summaries if s['pair_id'] == 'all_related_tasks'],
                      'contrasts': [{k: c[k] for k in ('contrast', 'correct_all_delta', 'joint_delta', 'between_two_correct', 'without_two_correct')} for c in contrasts]}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('build', 'freeze', 'run', 'analyze', 'child'))
    parser.add_argument('--fixture', type=Path)
    args = parser.parse_args()
    try:
        child(args.fixture) if args.action == 'child' else globals()[args.action]()
    except Exception as e:
        if args.action != 'child':
            raise
        print(json.dumps({'executed': False, 'delivery_valid': False, 'task_correct': False,
                          'error_type': type(e).__name__, 'error': str(e)[:500]}))
