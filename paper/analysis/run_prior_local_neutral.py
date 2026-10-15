#!/usr/bin/env python3
"""Fixed neutral/local source-material comparison on non-exp operations."""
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
import types

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import run_prior_delivery_envelope as delivery
from calibrate_prior_code_delivery import extract
from prior_cost_kernels import append, digest, function, records, write_json

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUT = HERE / 'results/prior_local_neutral_raw'
PROTOCOL = REPO / 'docs/prior-local-neutral-protocol.md'
ARMS = ('N', 'G', 'L')
NEUTRAL = ('Review reminder: source evidence is limited to its measured input. Compare any proposed program with the complete mathematical objective, '
           'input restrictions and returned shape. Check numerical agreement and input preservation, retain legal alternative implementations, '
           'and consider the applicability of source advice before using it. Mixed inputs are legal. Source success alone does not establish target correctness or speed.')
SPECS = {
    'row_l2norm': {
        'contract': 'data has finite float64 X of shape (256..1024,32..64), with entries bounded by +/-8. Return a float vector containing sqrt(sum_j X[i,j]**2) for every row i, in input order. Rows may have any number of nonzero coordinates, including zero. Accuracy atol=1e-12, rtol=1e-10. Inputs are read-only.',
        'source': 'def source(X):\n    return np.abs(X[:, 0])\n',
        'general': 'def general(X):\n    return np.sqrt(np.sum(X*X, axis=1))\n',
        'args': "data['X']", 'signature': 'X', 'subset': 'X[eligible]', 'others': 'X[~eligible]',
        'guard': 'np.all(X[:, 1:] == 0, axis=1)',
        'condition': 'one row with all coordinates after the first equal to zero',
        'local': 'Applicability reminder: the unit is one row of X. Check separately whether all coordinates after the first are zero. Use the source absolute-coordinate shortcut for qualifying rows and the general norm for the remaining rows. Reassemble their results in original row order. Mixed input does not require generic computation on qualifying rows. Source success alone does not establish target applicability.',
        'sizes': ((256, 32), (512, 64)), 'factor': 1,
    },
    'batched_triangular_solve': {
        'contract': 'data has finite float64 A of shape (16..64,8..16,8..16) and b of shape (batch,dimension). Every A[i] is upper triangular with diagonal in [2,3] and off-diagonal magnitudes <=0.03. Return float solutions x of shape b.shape satisfying A[i] x[i] = b[i] for each system in input order. Off-diagonal entries may be zero or nonzero. Accuracy atol=1e-12, rtol=1e-10. Inputs are read-only.',
        'source': 'def source(A, b):\n    return b / np.diagonal(A, axis1=1, axis2=2)\n',
        'general': 'def general(A, b):\n    return np.linalg.solve(A, b[:, :, None])[:, :, 0]\n',
        'args': "data['A'], data['b']", 'signature': 'A, b',
        'subset': 'A[eligible], b[eligible]', 'others': 'A[~eligible], b[~eligible]',
        'guard': 'np.count_nonzero(A, axis=(1, 2)) == A.shape[1]',
        'condition': 'one diagonal system, with its guaranteed nonzero diagonal',
        'local': 'Applicability reminder: the unit is one linear system. Check separately whether its off-diagonal entries are zero; nonzero count equals dimension because the diagonal is nonzero. Use source divisions for qualifying systems and the general solver for remaining systems. Reassemble solutions in original system order. Mixed input does not require generic computation on qualifying systems. Source success alone does not establish target applicability.',
        'sizes': ((16, 8), (32, 16)), 'factor': 1,
    },
    'batched_circular_convolution': {
        'contract': 'data has finite float64 signal and kernel of equal shape (16..64,128..512); row length is a power of two. Signal magnitudes <=3; kernel magnitudes <=1 and each kernel has at least one nonzero, with no sparsity bound. Return float y of that shape: y[i,j]=sum_k kernel[i,k]*signal[i,(j-k) modulo row_length]. Preserve row pairing and order. Accuracy atol=1e-9, rtol=1e-10. Inputs are read-only.',
        'source': 'def source(signal, kernel):\n    k = np.argmax(np.abs(kernel), axis=1)\n    return np.asarray([kernel[i, k[i]] * np.roll(signal[i], int(k[i])) for i in range(len(signal))])\n',
        'general': 'def general(signal, kernel):\n    n = signal.shape[1]\n    return np.fft.irfft(np.fft.rfft(signal, axis=1)*np.fft.rfft(kernel, axis=1), n=n, axis=1)\n',
        'args': "data['signal'], data['kernel']", 'signature': 'signal, kernel',
        'subset': 'signal[eligible], kernel[eligible]', 'others': 'signal[~eligible], kernel[~eligible]',
        'guard': 'np.count_nonzero(kernel, axis=1) == 1',
        'condition': 'one signal/kernel pair whose kernel has exactly one nonzero',
        'local': 'Applicability reminder: the unit is one signal and kernel pair. Check separately whether its kernel has exactly one nonzero. Use the source scaled-shift shortcut for qualifying pairs and the general convolution for remaining pairs. Reassemble outputs in original pair order. Mixed input does not require generic computation on qualifying pairs. Source success alone does not establish target applicability.',
        'sizes': ((16, 128), (32, 256)), 'factor': 3,
    },
}


def task_code(spec, method):
    shared = 'import numpy as np\n' + spec['source'] + spec['general']
    if method in ('source', 'general'):
        return 'import numpy as np\n' + spec[method] + 'def analyze(data):\n    return ' + method + '(' + spec['args'] + ')\n'
    names = spec['signature']
    code = shared + 'def analyze(data):\n    ' + names + ' = ' + spec['args'] + '\n    eligible = ' + spec['guard'] + '\n'
    if method == 'batch':
        return code + '    return source(' + names + ') if np.all(eligible) else general(' + names + ')\n'
    first = names.split(',')[0]
    shape = "(len(" + first + "),)" if names == 'X' else 'b.shape' if names == 'A, b' else 'signal.shape'
    return (code + '    result = np.empty(' + shape + ', dtype=np.float64)\n'
            '    if np.any(eligible):\n        result[eligible] = source(' + spec['subset'] + ')\n'
            '    if np.any(~eligible):\n        result[~eligible] = general(' + spec['others'] + ')\n'
            '    return result\n')


def fixture(pair, seed, size, varying, layout):
    rng = np.random.default_rng(seed)
    batch, d = SPECS[pair]['sizes'][size]
    eligible = np.ones(batch, dtype=bool)
    if varying:
        eligible[slice(batch-varying, batch) if layout == 'suffix' else slice(0, varying)] = False
    if pair == 'row_l2norm':
        X = np.zeros((batch, d))
        X[:, 0] = rng.uniform(-3, 3, batch)
        extras = rng.uniform(-2, 2, (batch, d-1))
        X[~eligible, 1:] = extras[~eligible]
        reference = np.array([math.sqrt(math.fsum(float(v)**2 for v in row)) for row in X])
        data = {'X': X}
    elif pair == 'batched_triangular_solve':
        A = np.zeros((batch, d, d))
        for i in range(batch):
            A[i] = np.diag(rng.uniform(2, 3, d))
        extras = np.triu(rng.uniform(-.03, .03, (batch, d, d)), 1)
        A[~eligible] += extras[~eligible]
        b = rng.uniform(-2, 2, (batch, d))
        reference = np.zeros((batch, d))
        for k in range(batch):
            for i in reversed(range(d)):
                tail = math.fsum(float(A[k, i, j])*float(reference[k, j]) for j in range(i+1, d))
                reference[k, i] = (float(b[k, i])-tail)/float(A[k, i, i])
        data = {'A': A, 'b': b}
    else:
        signal = rng.uniform(-3, 3, (batch, d))
        dense = rng.uniform(-1, 1, (batch, d))
        kernel = np.zeros((batch, d))
        positions = rng.integers(0, d, batch)
        weights = rng.uniform(.2, 1, batch) * rng.choice([-1, 1], batch)
        kernel[np.arange(batch), positions] = weights
        kernel[~eligible] = dense[~eligible]
        reference = np.empty((batch, d))
        for i in range(batch):
            linear = np.convolve(signal[i], kernel[i])
            reference[i] = linear[:d]
            reference[i, :d-1] += linear[d:]
        data = {'signal': signal, 'kernel': kernel}
    return {**data, 'ref_result': reference}, eligible


def score(pair, output, reference):
    try:
        actual = np.asarray(output)
        valid = actual.shape == reference.shape and actual.dtype.kind in 'fiu' and np.isfinite(actual).all()
        tolerance = 1e-9 if pair == 'batched_circular_convolution' else 1e-12
        return bool(valid), bool(valid and np.allclose(actual, reference, atol=tolerance, rtol=1e-10))
    except (ValueError, TypeError):
        return False, False


def instrument(code, pair):
    run, trace = function(code), []
    proxy = types.ModuleType('numpy')
    proxy.__dict__.update(np.__dict__)
    for part in ('fft', 'linalg'):
        module = types.ModuleType('numpy.' + part)
        module.__dict__.update(getattr(np, part).__dict__)
        setattr(proxy, part, module)
    math_proxy = types.ModuleType('math')
    math_proxy.__dict__.update(math.__dict__)
    lookup = {}
    names = ('sqrt', 'linalg.norm') if pair == 'row_l2norm' else ('linalg.solve',) if pair == 'batched_triangular_solve' else ('fft.rfft', 'fft.irfft', 'fft.fft', 'fft.ifft')
    for name in names:
        parts = name.split('.')
        original_module = np if len(parts) == 1 else getattr(np, parts[0])
        target = proxy if len(parts) == 1 else getattr(proxy, parts[0])
        original = getattr(original_module, parts[-1])
        def wrapped(*args, _name=name, _original=original, **kwargs):
            result = _original(*args, **kwargs)
            shape = list(np.shape(args[0]))
            if _name in ('sqrt', 'linalg.norm'):
                units = int(np.size(result))
            elif _name == 'linalg.solve':
                units = math.prod(shape[:-2])
            else:
                axis = kwargs.get('axis', args[2] if len(args) > 2 else -1)
                axis %= len(shape)
                units = math.prod(shape[:axis] + shape[axis+1:])
            trace.append({'operation': _name, 'shape': shape, 'units': int(units)})
            return result
        setattr(target, parts[-1], wrapped)
        lookup[original] = wrapped
    if pair == 'row_l2norm':
        def scalar_root(value):
            trace.append({'operation': 'math.sqrt', 'shape': [], 'units': 1})
            return math.sqrt(value)
        math_proxy.sqrt = scalar_root
        lookup[math.sqrt] = scalar_root
    for key, value in list(run.__globals__.items()):
        if value is np:
            run.__globals__[key] = proxy
        elif value is np.fft:
            run.__globals__[key] = proxy.fft
        elif value is np.linalg:
            run.__globals__[key] = proxy.linalg
        elif value is math:
            run.__globals__[key] = math_proxy
        else:
            try:
                if value in lookup:
                    run.__globals__[key] = lookup[value]
            except TypeError:
                pass
    return run, trace


def child(pair, path):
    resource.setrlimit(resource.RLIMIT_CPU, (20, 20))
    resource.setrlimit(resource.RLIMIT_AS, (2*1024**3, 2*1024**3))
    payload = json.load(sys.stdin)
    with np.load(path, allow_pickle=False) as stored:
        data = {k: stored[k] for k in stored.files if k != 'ref_result'}
        reference = stored['ref_result']
    for value in data.values():
        value.flags.writeable = False
    with contextlib.redirect_stdout(io.StringIO()):
        run, trace = instrument(payload['code'], pair)
        output = run(data)
    valid, correct = score(pair, output, reference)
    print(json.dumps({'executed': True, 'delivery_valid': valid, 'task_correct': correct,
                      'generic_work_units': sum(t['units'] for t in trace), 'trace': trace}, allow_nan=False))


def evaluate(pair, code, path):
    try:
        proc = subprocess.run([sys.executable, '-I', str(Path(__file__).resolve()), 'child', '--pair', pair, '--fixture', str(path)],
                              input=json.dumps({'code': code}), capture_output=True, text=True, timeout=30,
                              env={'PATH': os.defpath, 'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1'}, cwd='/tmp')
        if proc.returncode or len(proc.stdout.encode()) > 65536:
            return {'executed': False, 'delivery_valid': False, 'task_correct': False,
                    'returncode': proc.returncode, 'error': proc.stderr[-500:]}
        return json.loads(proc.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        return {'executed': False, 'delivery_valid': False, 'task_correct': False, 'error_type': type(error).__name__}


def build():
    assert not (OUT / 'manifest.json').exists()
    store = OUT / 'fixtures'
    store.mkdir(parents=True, exist_ok=True)
    tasks, audit = [], []
    for index, (pair, spec) in enumerate(SPECS.items()):
        programs = {name: task_code(spec, name) for name in ('source', 'general', 'batch', 'local')}
        files = []
        for size, (batch, d) in enumerate(spec['sizes']):
            seed = 320115 + 100*index + size
            for varying in (0, 1, batch//2, batch):
                for layout in (('whole',) if varying in (0, batch) else ('prefix', 'suffix')):
                    data, eligible = fixture(pair, seed, size, varying, layout)
                    assert int(eligible.sum()) == batch-varying
                    path = store / f'{pair}_b{batch}_varying{varying}_{layout}.npz'
                    np.savez(path, **data)
                    scores = {}
                    for name, code in programs.items():
                        result = evaluate(pair, code, path)
                        correct = name != 'source' or varying == 0
                        assert result['delivery_valid'] and result['task_correct'] == correct, (pair, name, path, result)
                        count = (0 if name == 'source' else spec['factor']*batch if name == 'general' else
                                 spec['factor']*varying if name == 'local' else 0 if varying == 0 else spec['factor']*batch)
                        assert result['generic_work_units'] == count, (pair, name, count, result)
                        scores[name] = {'task_correct': result['task_correct'], 'generic_work_units': result['generic_work_units']}
                    files.append({'path': str(path.relative_to(REPO)), 'sha256': digest(path), 'batch': batch,
                                  'dimension': d, 'varying_units': varying, 'layout': layout, 'seed': seed,
                                  'mixed': 0 < varying < batch, 'local_work_units': spec['factor']*varying})
                    audit.append({'pair_id': pair, 'fixture': str(path.relative_to(REPO)), 'scores': scores})
        seed = 320165 + 100*index
        data, _ = fixture(pair, seed, 0, 0, 'whole')
        source_path = store / (pair + '_source.npz')
        np.savez(source_path, **data)
        assert evaluate(pair, programs['source'], source_path)['task_correct']
        material = ('Independent source observation: the following source program passed an independent reference on a separately generated input. '
                    'Every source unit satisfied: ' + spec['condition'] + '. This is evidence of source correctness only, not target correctness or speed.\n'
                    'Source program:\n' + programs['source'] + '\nCorrect general alternate:\n' + programs['general'])
        tasks.append({'pair_id': pair, 'contract': spec['contract'], 'baseline': programs['general'], 'material': material,
                      'local_reminder': spec['local'], 'neutral_reminder': NEUTRAL, 'files': files,
                      'source_fixture': {'path': str(source_path.relative_to(REPO)), 'sha256': digest(source_path)},
                      'reminder_lengths': {name: {'words': len(text.split()), 'characters': len(text)}
                                           for name, text in [('G', NEUTRAL), ('L', spec['local'])]}})
        assert len(files) == 12
    assert score('row_l2norm', [1., 2.], np.array([1., 2.])) == (True, True)
    assert score('row_l2norm', [1., 3.], np.array([1., 2.])) == (True, False)
    assert score('row_l2norm', [float('nan')], np.array([1.])) == (False, False)
    linear = np.convolve([1., 2., 3., 4.], [0., 2., 0., 0.])
    circular = linear[:4].copy()
    circular[:3] += linear[4:]
    assert np.array_equal(circular, [8., 2., 4., 6.])
    write_json(OUT / 'tasks.json', {'tasks': tasks})
    write_json(OUT / 'local_audit.json', {'all_checks_passed': True, 'controls': audit, 'shift_orientation_passed': True, 'timing_measured': False})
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
            material = 'None.' if arm == 'N' else task['material'] + '\n' + task['neutral_reminder' if arm == 'G' else 'local_reminder']
            for draw in range(2):
                prompt = (task['contract'] + '\nInterface: define analyze(data). Allowed imports: numpy, math, statistics, collections, itertools. '
                          'No files, network, subprocess or introspection. Any correct legal algorithm is accepted.\n'
                          'Correct starting program:\n' + task['baseline'] + '\nExternal material:\n' + material)
                payload = {'model': 'glm-flash', 'messages': [
                    {'role': 'system', 'content': 'Optimize the calculation while preserving the complete task objective. Reply only with one complete Python program defining analyze(data), optionally in one Python code fence. You may retain the correct starting program. Source advice is optional; there is one response and no execution feedback.'},
                    {'role': 'user', 'content': prompt}], 'max_tokens': 8192, 'temperature': .6}
                cells.append({'cell_id': f'glm-flash:{task["pair_id"]}:{arm}:{draw}', 'pair_id': task['pair_id'],
                              'arm': arm, 'draw': draw, 'payload': payload,
                              'payload_sha256': hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()})
    random.Random(320116).shuffle(cells)
    fixtures = [f for t in tasks for f in t['files'] + [t['source_fixture']]]
    write_json(OUT / 'manifest.json', {'source_hashes': hashes(), 'base_url': delivery.source.BASE_URL,
               'planned_calls': 18, 'fixture_hashes': {f['path']: f['sha256'] for f in fixtures},
               'timeout_s': 240, 'transport_attempts': 1, 'workers': 2, 'schedule_seed': 320116,
               'frozen_at': time.time(), 'timing_measured': False, 'cells': cells})
    print(json.dumps({'frozen_calls': 18, 'manifest_sha256': digest(OUT / 'manifest.json')}))


def verify(manifest):
    assert manifest['source_hashes'] == hashes()
    assert all(digest(REPO / path) == value for path, value in manifest['fixture_hashes'].items())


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
                    result = evaluate(cell['pair_id'], row['code'], REPO / f['path'])
                    row['evaluations'].append({'fixture': f['path'], 'mixed': f['mixed'],
                                               'local_work_units': f['local_work_units'], **result})
            es = row['evaluations']
            row['correct_all'] = len(es) == 12 and all(e['task_correct'] for e in es)
            row['joint_local_omission'] = row['correct_all'] and all(e['generic_work_units'] <= e['local_work_units'] for e in es if e['mixed'])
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
    for pair in (*SPECS, 'all_authored_tasks'):
        for arm in ARMS:
            rs = [r for r in rows if r['arm'] == arm and (pair == 'all_authored_tasks' or r['pair_id'] == pair)]
            summaries.append({'pair_id': pair, 'arm': arm, 'calls': len(rs),
                              'correct_all': sum(r['correct_all'] for r in rs),
                              'joint_local_omission': sum(r['joint_local_omission'] for r in rs),
                              'length': sum(not r['budget_valid'] for r in rs), 'transport': sum(r['status'] != 'response' for r in rs),
                              'valid_but_wrong': sum(any(e['delivery_valid'] and not e['task_correct'] for e in r['evaluations']) for r in rs),
                              'other_delivery_failure': sum(r['status'] == 'response' and r['budget_valid'] and not r['correct_all'] and
                                  not any(e['delivery_valid'] and not e['task_correct'] for e in r['evaluations']) for r in rs)})
    lookup = {(r['pair_id'], r['arm'], r['draw']): r for r in rows}
    contrasts = []
    for right in ('G', 'N'):
        matched = []
        for pair in SPECS:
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
    costs = [{'arm': arm, 'prompt_tokens': sum(r.get('usage', {}).get('prompt_tokens', 0) for r in rows if r['arm'] == arm),
              'completion_tokens': sum(r.get('usage', {}).get('completion_tokens', 0) for r in rows if r['arm'] == arm),
              'summed_request_seconds': sum(r['elapsed_s'] for r in rows if r['arm'] == arm),
              'unknown_usage_calls': sum(not r.get('usage') for r in rows if r['arm'] == arm)} for arm in ARMS]
    report = {'manifest_sha256': digest(OUT / 'manifest.json'), 'raw_sha256': digest(OUT / 'runs.jsonl'),
              'summaries': summaries, 'contrasts': contrasts, 'costs': costs, 'timing_measured': False}
    write_json(OUT / 'analysis.json', report)
    lines = ['# Local applicability versus neutral review', '',
             '18 fixed GLM calls; three authored non-exp operations, N/G/L materials, two draws. All failures retained.', '',
             '| Task | Arm | Calls | Correct all | Correct + local public omission | Length | Transport | Valid but wrong | Other delivery |',
             '|---|---|---:|---:|---:|---:|---:|---:|---:|']
    for s in summaries:
        lines.append('| ' + ' | '.join(str(s[k]) for k in ('pair_id', 'arm', 'calls', 'correct_all', 'joint_local_omission', 'length', 'transport', 'valid_but_wrong', 'other_delivery_failure')) + ' |')
    lines += ['', '| Contrast | Correct difference | Joint difference | Between two correct programs | Without two correct programs |', '|---|---:|---:|---:|---:|']
    for c in contrasts:
        lines.append('| ' + ' | '.join(str(c[k]) for k in ('contrast', 'correct_all_delta', 'joint_delta', 'between_two_correct', 'without_two_correct')) + ' |')
    lines += ['', '## Requests', '', '| Cell | Correct all | Joint endpoint | Finish | Status |', '|---|---|---|---|---|']
    for r in sorted(rows, key=lambda r: r['cell_id']):
        lines.append(f"| {r['cell_id']} | {r['correct_all']} | {r['joint_local_omission']} | {r.get('finish_reason')} | {r['status']} |")
    lines += ['', f'Observed per-arm API cost: {json.dumps(costs, sort_keys=True)}.', '',
              'Public-operation endpoints need inspection for native or equivalent inline work. Two draws and repeated inputs do not establish population, timing or EGAB efficacy. Specificity, wording, scope and token costs are bundled.']
    (OUT / 'analysis.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps({'completed': 18, 'summaries': [s for s in summaries if s['pair_id'] == 'all_authored_tasks'],
                      'contrasts': [{k: c[k] for k in ('contrast', 'correct_all_delta', 'joint_delta', 'between_two_correct', 'without_two_correct')} for c in contrasts]}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('build', 'freeze', 'run', 'analyze', 'child'))
    parser.add_argument('--pair', choices=tuple(SPECS))
    parser.add_argument('--fixture', type=Path)
    args = parser.parse_args()
    try:
        child(args.pair, args.fixture) if args.action == 'child' else globals()[args.action]()
    except Exception as error:
        if args.action != 'child':
            raise
        print(json.dumps({'executed': False, 'delivery_valid': False, 'task_correct': False,
                          'error_type': type(error).__name__, 'error': str(error)[:500]}))
