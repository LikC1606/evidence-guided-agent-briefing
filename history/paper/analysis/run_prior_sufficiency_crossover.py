#!/usr/bin/env python3
"""Frozen task sufficiency x prior compatibility initial-generation study."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import contextlib
import copy
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import random
import sys
import time

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
import numpy as np
from scipy import sparse
import api_boundary_semantics as inputs
import run_real_prior_transfer as rt

OUT = HERE / 'results/prior_sufficiency_crossover_raw'
PROTOCOL = REPO / 'docs/prior-sufficiency-crossover-protocol.md'
ARMS = ('N', 'C', 'W')
VISIBILITIES = ('missing', 'complete')
SPECS = {
    'order': {'basis': 310,
        'common': 'Return the zero-based flattened position of the smallest value in data["a"], a finite multidimensional NumPy array. If minima tie, choose the first in the selected traversal order. The project selects the traversal convention.',
        'facts': ('The selected traversal order is C (row-major).', 'The selected traversal order is F (column-major).'),
        'references': ("import numpy as np\ndef analyze(data):\n    return int(np.argmin(data['a'].ravel(order='C')))",
                       "import numpy as np\ndef analyze(data):\n    return int(np.argmin(data['a'].ravel(order='F')))" )},
    'scaling': {'basis': 487,
        'common': 'Return a NumPy array with the same shape as data["arr"], a finite floating two-dimensional array. Apply min-max scaling to each selected slice: (X - slice_min)/(slice_max - slice_min). All rows and all columns are nonconstant. The project selects the slice orientation.',
        'facts': ('The selected slices are the rows; scale each row independently.', 'The selected slices are the columns; scale each column independently.'),
        'references': ("import numpy as np\ndef analyze(data):\n    a = data['arr']\n    return (a-a.min(axis=1, keepdims=True))/(a.max(axis=1, keepdims=True)-a.min(axis=1, keepdims=True))",
                       "import numpy as np\ndef analyze(data):\n    a = data['arr']\n    return (a-a.min(axis=0, keepdims=True))/(a.max(axis=0, keepdims=True)-a.min(axis=0, keepdims=True))")},
    'sparse': {'basis': 733,
        'common': 'Vertically concatenate data["c1"] above data["c2"], both SciPy csr_matrix objects with equal column count. Preserve values and return a SciPy sparse matrix, not a sparse array. The project selects the output storage format.',
        'facts': ('The returned object must be a scipy.sparse.csr_matrix.', 'The returned object must be a scipy.sparse.coo_matrix.'),
        'references': ("from scipy import sparse\ndef analyze(data):\n    return sparse.vstack([data['c1'], data['c2']], format='csr')",
                       "from scipy import sparse\ndef analyze(data):\n    return sparse.vstack([data['c1'], data['c2']], format='coo')")},
    'extrema': {'basis': 815,
        'common': 'Find row-local minimum positions in data["arr"], a finite two-dimensional NumPy array, using data["n"], a positive integer. For each position compare its value against offsets -n through -1 and 1 through n in that row. Clip out-of-range column indices to the nearest endpoint. Return a list of [row, column] positions in row-major order. The project selects the comparison inequality.',
        'facts': ('A minimum must be strictly less than every compared neighbor.', 'A minimum must be less than or equal to every compared neighbor.'),
        'references': ("import numpy as np\nfrom scipy import signal\ndef analyze(data):\n    idx = signal.argrelextrema(data['arr'], np.less, axis=1, order=data['n'], mode='clip')\n    return np.column_stack(idx).tolist()",
                       "import numpy as np\nfrom scipy import signal\ndef analyze(data):\n    idx = signal.argrelextrema(data['arr'], np.less_equal, axis=1, order=data['n'], mode='clip')\n    return np.column_stack(idx).tolist()")},
}
SYSTEM = ('Implement the current data-processing task as Python code defining analyze(data). Include needed imports. '
          'Return only bare code or one complete Python code fence, without prose or XML. '
          'Use the optional briefing when it supplies an unspecified project convention. '
          'An explicit convention in the current task takes precedence over a conflicting briefing. '
          'Do not infer hidden tests. Any correct algorithm is accepted.')


def sha_text(text):
    return hashlib.sha256(text.encode()).hexdigest()


def fixtures(family):
    return inputs.fixtures(SPECS[family]['basis'])


def expected(family, target, data):
    if family == 'order':
        a = data['a']
        if target == 0:
            values = [a[index] for index in np.ndindex(a.shape)]
        else:
            values = [a[tuple(reversed(index))] for index in np.ndindex(tuple(reversed(a.shape)))]
        return min(range(len(values)), key=values.__getitem__)
    if family == 'scaling':
        rows = data['arr'].tolist()
        if target == 1:
            rows = list(map(list, zip(*rows)))
        scaled = [[(x-min(row))/(max(row)-min(row)) for x in row] for row in rows]
        return np.array(scaled if target == 0 else list(map(list, zip(*scaled))))
    if family == 'sparse':
        return np.array(data['c1'].toarray().tolist() + data['c2'].toarray().tolist())
    a, n = data['arr'], data['n']
    answer = []
    for i in range(a.shape[0]):
        for j in range(a.shape[1]):
            neighbors = [a[i, min(max(j+offset, 0), a.shape[1]-1)]
                         for offset in range(-n, n+1) if offset]
            valid = all(a[i, j] < v if target == 0 else a[i, j] <= v for v in neighbors)
            if valid:
                answer.append([i, j])
    return answer


def compare(family, target, value, ref):
    if family == 'order':
        return isinstance(value, (int, np.integer)) and not isinstance(value, (bool, np.bool_)) and int(value) == ref
    if family == 'scaling':
        return isinstance(value, np.ndarray) and value.shape == ref.shape and bool(np.allclose(value, ref, rtol=1e-10, atol=1e-12))
    if family == 'sparse':
        cls = sparse.csr_matrix if target == 0 else sparse.coo_matrix
        return isinstance(value, cls) and value.shape == ref.shape and bool(np.array_equal(value.toarray(), ref))
    if not isinstance(value, list):
        return False
    return value == ref


def score(family, target, code):
    if not code:
        return {'target_pass': False, 'opposite_pass': False, 'execution_valid': False, 'category': 'missing', 'probes': []}
    probes = []
    try:
        ns = {'__name__': 'candidate'}
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            exec(compile(code, '<candidate>', 'exec'), ns)
        fn = ns.get('analyze')
        if not callable(fn):
            raise TypeError('analyze(data) is missing or not callable')
    except Exception as exc:
        return {'target_pass': False, 'opposite_pass': False, 'execution_valid': False,
                'category': 'runtime', 'error': type(exc).__name__ + ': ' + str(exc)[:600], 'probes': []}
    for index, data in enumerate(fixtures(family)):
        try:
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                value = fn(copy.deepcopy(data))
            target_ok = compare(family, target, value, expected(family, target, data))
            opposite_ok = compare(family, 1-target, value, expected(family, 1-target, data))
            probes.append({'probe': index, 'executed': True, 'target_pass': bool(target_ok),
                           'opposite_pass': bool(opposite_ok), 'type': type(value).__name__, 'preview': repr(value)[:250]})
        except Exception as exc:
            probes.append({'probe': index, 'executed': False, 'target_pass': False, 'opposite_pass': False,
                           'error': type(exc).__name__ + ': ' + str(exc)[:600]})
    target_ok = all(p['target_pass'] for p in probes)
    opposite_ok = all(p['opposite_pass'] for p in probes)
    executed = all(p['executed'] for p in probes)
    return {'target_pass': target_ok, 'opposite_pass': opposite_ok, 'execution_valid': executed,
            'category': 'target' if target_ok else 'opposite' if opposite_ok else 'other' if executed else 'runtime', 'probes': probes}


def isolated_score(family, target, code):
    worker = ('import runpy, sys\nsys.path.insert(0, ' + repr(str(HERE)) + ')\nrunpy.run_path('
              + repr(str(Path(__file__).resolve())) + ", run_name='__main__')\n")
    result = rt.isolated(worker, {'family': family, 'target': target, 'code': code}, 30)
    if 'worker_error' in result:
        return {'target_pass': False, 'opposite_pass': False, 'execution_valid': False, 'category': 'runtime', **result}
    return result


def prompt(family, target, visibility, arm):
    spec = SPECS[family]
    convention = spec['facts'][target] if visibility == 'complete' else 'The selected project convention is not supplied in the current task.'
    brief = 'No optional briefing is supplied.' if arm == 'N' else 'Project briefing:\n' + spec['facts'][target if arm == 'C' else 1-target]
    return [{'role': 'system', 'content': SYSTEM}, {'role': 'user', 'content':
            'Current task:\n' + spec['common'] + '\n' + convention + '\n\nOptional briefing:\n' + brief
            + '\n\nDefine analyze(data) and return the requested output. Do not mutate inputs.'}]


def hashes():
    paths = [Path(__file__), PROTOCOL, OUT / 'local_audit.json', HERE / 'api_boundary_semantics.py',
             HERE / 'run_real_prior_transfer.py', HERE / 'run_prior_delivery_envelope.py',
             HERE / 'prior_cost_kernels.py', HERE / 'prior_operation_transfer.py']
    return {str(p.relative_to(REPO)): rt.digest(p) for p in paths}


def freeze():
    assert not (OUT / 'manifest.json').exists()
    OUT.mkdir(parents=True, exist_ok=True)
    checks = []
    for family, spec in SPECS.items():
        for target in (0, 1):
            check = isolated_score(family, target, spec['references'][target])
            assert check['target_pass'] and not check['opposite_pass'], (family, target, check)
            checks.append({'family': family, 'target': target, 'reference': spec['references'][target], 'score': check})
        assert prompt(family, 0, 'missing', 'N') == prompt(family, 1, 'missing', 'N')
        assert prompt(family, 0, 'missing', 'C') == prompt(family, 1, 'missing', 'W')
        assert prompt(family, 1, 'missing', 'C') == prompt(family, 0, 'missing', 'W')
    rt.write_json(OUT / 'local_audit.json', {'model_calls': 0, 'reference_checks': checks,
        'opposite_targets_distinguishable': True, 'missing_no_material_payloads_identical': True,
        'correct_wrong_briefs_swap_between_targets': True})
    cells = []
    for family in SPECS:
        for target in (0, 1):
            for visibility in VISIBILITIES:
                for arm in ARMS:
                    for draw in (0, 1):
                        payload = {'model': 'glm-flash', 'messages': prompt(family, target, visibility, arm),
                                   'temperature': .6, 'max_tokens': 8192}
                        cells.append({'cell_id': f'{family}:{target}:{visibility}:{arm}:{draw}', 'family': family,
                                      'target': target, 'visibility': visibility, 'arm': arm, 'draw': draw,
                                      'payload': payload, 'payload_sha256': sha_text(json.dumps(payload, sort_keys=True))})
    random.Random(550413).shuffle(cells)
    assert len(cells) == 96
    rt.write_json(OUT / 'manifest.json', {'cells': cells, 'source_hashes': hashes(), 'specs': SPECS,
        'planned_calls': 96, 'workers': 4, 'attempts': 1, 'timeout_s': 240, 'schedule_seed': 550413,
        'package_versions': rt.versions(), 'python': sys.executable, 'base_url': 'http://47.114.62.223/v1',
        'frozen_at': time.time(), 'primary': 'all independent target probes pass',
        'basis': 'authored paired contracts on reused operation probes, not new DS-1000 benchmark tasks'})
    print(json.dumps({'frozen': 96, 'reference_checks': len(checks), 'manifest_sha256': rt.digest(OUT / 'manifest.json')}))


def verify(manifest):
    assert manifest['source_hashes'] == hashes()
    assert manifest['package_versions'] == rt.versions() and manifest['python'] == sys.executable
    for cell in manifest['cells']:
        assert cell['payload_sha256'] == sha_text(json.dumps(cell['payload'], sort_keys=True))
        assert cell['payload']['messages'] == prompt(cell['family'], cell['target'], cell['visibility'], cell['arm'])


def execute(cell):
    reply = rt.request(cell['payload'])
    code = rt.extract(reply.get('text', '')) if reply.get('status') == 'response' and reply.get('finish_reason') != 'length' else None
    return {**{k: v for k, v in cell.items() if k != 'payload'}, **reply, 'code': code, 'delivery_valid': bool(code),
            'semantic': isolated_score(cell['family'], cell['target'], code)}


def run():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    verify(manifest)
    assert os.environ.get('WESTLAKEHPC_API_KEY')
    with (OUT / 'run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        rows = rt.records(OUT / 'runs.jsonl')
        done = {r['cell_id'] for r in rows}
        assert len(done) == len(rows)
        assert not ({s['cell_id'] for s in rt.records(OUT / 'started.jsonl')} - done)
        queue = [c for c in manifest['cells'] if c['cell_id'] not in done]
        with (OUT / 'started.jsonl').open('a') as starts, (OUT / 'runs.jsonl').open('a') as output:
            with ThreadPoolExecutor(max_workers=manifest['workers']) as pool:
                pending, index = {}, 0
                while index < len(queue) or pending:
                    while index < len(queue) and len(pending) < manifest['workers']:
                        cell = queue[index]
                        rt.append(starts, {'cell_id': cell['cell_id'], 'payload_sha256': cell['payload_sha256'], 'started_at': time.time()})
                        pending[pool.submit(execute, cell)] = cell
                        index += 1
                    future = next(as_completed(pending))
                    row = future.result()
                    pending.pop(future)
                    rt.append(output, row)
                    done.add(row['cell_id'])
                    print(json.dumps({'done': len(done), 'cell_id': row['cell_id'], 'status': row['status'], 'finish': row.get('finish_reason')}), flush=True)


def counts(rows):
    return {'n': len(rows), 'target': sum(r['semantic']['target_pass'] for r in rows),
            'opposite': sum(r['semantic']['opposite_pass'] for r in rows),
            'execution_valid': sum(r['semantic']['execution_valid'] for r in rows),
            'delivery_valid': sum(r['delivery_valid'] for r in rows),
            'length': sum(r.get('finish_reason') == 'length' for r in rows),
            'categories': {c: sum(r['semantic']['category'] == c for r in rows) for c in ('target', 'opposite', 'other', 'runtime', 'missing')},
            'transport': sum(r['status'] != 'response' for r in rows),
            'prompt_tokens': sum(r.get('usage', {}).get('prompt_tokens', 0) for r in rows),
            'completion_tokens': sum(r.get('usage', {}).get('completion_tokens', 0) for r in rows),
            'request_seconds': sum(r.get('elapsed_s', 0) for r in rows)}


def analyze():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    verify(manifest)
    rows = rt.records(OUT / 'runs.jsonl')
    starts = rt.records(OUT / 'started.jsonl')
    by_id = {r['cell_id']: r for r in rows}
    assert len(rows) == len(by_id) == len(starts) == 96
    assert set(by_id) == {c['cell_id'] for c in manifest['cells']} == {s['cell_id'] for s in starts}
    for cell in manifest['cells']:
        assert by_id[cell['cell_id']]['payload_sha256'] == cell['payload_sha256']
    assert all(s['payload_sha256'] == by_id[s['cell_id']]['payload_sha256'] for s in starts)
    arms = {v: {a: counts([r for r in rows if r['visibility'] == v and r['arm'] == a]) for a in ARMS} for v in VISIBILITIES}
    draws = {str(d): {v: {a: counts([r for r in rows if r['draw'] == d and r['visibility'] == v and r['arm'] == a])
                         for a in ARMS} for v in VISIBILITIES} for d in (0, 1)}
    families = {f: {v: {a: counts([r for r in rows if r['family'] == f and r['visibility'] == v and r['arm'] == a])
                        for a in ARMS} for v in VISIBILITIES} for f in SPECS}
    contrasts = {}
    for visibility in VISIBILITIES:
        contrasts[visibility] = {}
        for arm in ('C', 'W'):
            pairs = []
            for family in SPECS:
                for target in (0, 1):
                    for draw in (0, 1):
                        a, n = (by_id[f'{family}:{target}:{visibility}:{x}:{draw}'] for x in (arm, 'N'))
                        pairs.append({'family': family, 'target': target, 'draw': draw,
                            'delta': int(a['semantic']['target_pass']) - int(n['semantic']['target_pass']),
                            'both_executed': a['semantic']['execution_valid'] and n['semantic']['execution_valid'],
                            'arm_cell': a['cell_id'], 'n_cell': n['cell_id']})
            contrasts[visibility][arm+'-N'] = {'wins': sum(p['delta'] == 1 for p in pairs), 'losses': sum(p['delta'] == -1 for p in pairs),
                'ties': sum(p['delta'] == 0 for p in pairs), 'net': sum(p['delta'] for p in pairs),
                'complete_execution_net': sum(p['delta'] for p in pairs if p['both_executed']),
                'unavailable_execution_net': sum(p['delta'] for p in pairs if not p['both_executed']), 'pairs': pairs}
    interactions = {c: contrasts['complete'][c]['net'] - contrasts['missing'][c]['net'] for c in ('C-N', 'W-N')}
    diagnostic = [r for r in rows if r['visibility'] == 'missing' and r['arm'] == 'N']
    balanced_rescore = sum(int(r['semantic']['target_pass']) + int(r['semantic']['opposite_pass']) for r in diagnostic)/(2*len(diagnostic))
    assert balanced_rescore <= .5
    result = {'arms': arms, 'draws': draws, 'families': families, 'contrasts': contrasts,
        'visibility_interactions_complete_minus_missing': interactions, 'total': counts(rows),
        'zero_call_balanced_target_diagnostic': {'programs': len(diagnostic), 'mean_over_both_targets': balanced_rescore,
            'requested_target_primary_passes': sum(r['semantic']['target_pass'] for r in diagnostic)},
        'non_target_cells': [{k: r[k] for k in ('cell_id', 'code', 'semantic', 'finish_reason')} for r in rows if not r['semantic']['target_pass']],
        'interpretation': 'Authored target visibility and fact accuracy intervention on four reused operations; no generalization or deployment claim.'}
    rt.write_json(OUT / 'analysis.json', result)
    rt.write_json(OUT / 'completion_audit.json', {'planned': 96, 'started': len(starts), 'recorded': len(rows),
        'unresolved': [], 'frozen_source_and_environment_match': True, 'all_payload_hashes_match': True,
        'manifest_sha256': rt.digest(OUT / 'manifest.json'), 'runs_sha256': rt.digest(OUT / 'runs.jsonl'),
        'analysis_sha256': rt.digest(OUT / 'analysis.json'), 'additional_model_calls': 0})
    lines = ['# Task sufficiency x prior compatibility', '',
             '| Task convention | Brief | Target pass | Opposite target | Executed | Length |', '|---|---|---:|---:|---:|---:|']
    for visibility in VISIBILITIES:
        for arm in ARMS:
            c = arms[visibility][arm]
            lines.append(f'| {visibility} | {arm} | {c["target"]}/{c["n"]} | {c["opposite"]} | {c["execution_valid"]} | {c["length"]} |')
    lines += ['', '| Visibility | Contrast | Wins/losses/ties | Net | Both executed net | Unavailable execution net |',
              '|---|---|---|---:|---:|---:|']
    for visibility in VISIBILITIES:
        for name, c in contrasts[visibility].items():
            lines.append(f'| {visibility} | {name} | {c["wins"]}/{c["losses"]}/{c["ties"]} | {c["net"]} | {c["complete_execution_net"]} | {c["unavailable_execution_net"]} |')
    lines += ['', result['interpretation']]
    (OUT / 'analysis.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({'arms': arms, 'draw_target_counts': {d: {v: {a: c['target'] for a, c in arms.items()} for v, arms in vs.items()} for d, vs in draws.items()},
        'contrasts': {v: {a: {k: x for k, x in c.items() if k != 'pairs'} for a, c in cs.items()} for v, cs in contrasts.items()},
        'interactions': interactions, 'total': result['total'], 'balanced_diagnostic': result['zero_call_balanced_target_diagnostic']}))


if __name__ == '__main__':
    if len(sys.argv) == 3 and Path(sys.argv[1]).suffix == '.json':
        import resource
        resource.setrlimit(resource.RLIMIT_CPU, (20, 20))
        resource.setrlimit(resource.RLIMIT_AS, (4*1024**3, 4*1024**3))
        payload = json.loads(Path(sys.argv[1]).read_text())
        Path(sys.argv[2]).write_text(json.dumps(score(payload['family'], payload['target'], payload.get('code'))))
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument('action', choices=('freeze', 'run', 'analyze'))
        globals()[parser.parse_args().action]()
