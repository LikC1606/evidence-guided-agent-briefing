#!/usr/bin/env python3
"""Frozen mixed-row replay of existing softmax programs; no model calls."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import fcntl
import hashlib
import json
import math
from pathlib import Path
import random
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import prior_operation_transfer as operation
import run_prior_delivery_envelope as delivery
from prior_cost_kernels import append, digest, records, write_json

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
OUT = HERE / 'results/prior_condition_granularity_raw'
PROTOCOL = REPO / 'docs/prior-condition-granularity-protocol.md'
PARENTS = {
    'initial': HERE / 'results/prior_operation_transfer_raw/runs.jsonl',
    'followup': HERE / 'results/prior_delivery_envelope_raw/runs.jsonl',
}
SIZES = ((2048, 16), (8192, 32))
LOCAL = '''import numpy as np
def analyze(data):
    L = data['logits']
    eligible = np.all(L == L[:, :1], axis=1)
    out = np.full(L.shape, 1.0 / L.shape[1])
    if np.any(~eligible):
        sub = L[~eligible]
        z = np.exp(sub - np.max(sub, axis=1, keepdims=True))
        out[~eligible] = z / np.sum(z, axis=1, keepdims=True)
    return out
'''


def code_digest(code):
    return hashlib.sha256(code.encode()).hexdigest() if code is not None else None


def source_hashes():
    paths = [Path(__file__), PROTOCOL, HERE / 'run_prior_delivery_envelope.py',
             HERE / 'prior_operation_transfer.py', HERE / 'prior_cost_kernels.py',
             HERE / 'prior_condition_executor_corrected.py', HERE / 'prior_condition_public.py',
             HERE / 'run_prior_condition_transfer.py', HERE / 'calibrate_prior_code_delivery.py']
    return {str(p.relative_to(REPO)): digest(p) for p in paths}


def exp_elements(result):
    return sum(math.prod(item['shape']) for item in result.get('trace', [])
               if item['operation'] == 'exp') if result.get('executed') else None


def snapshot_programs():
    programs = []
    for cohort, path in PARENTS.items():
        selected = [r for r in records(path) if r['pair_id'] == 'row_softmax']
        assert len(selected) == (4 if cohort == 'initial' else 8)
        for row in selected:
            code = row.get('code')
            available = row['status'] == 'response' and row['budget_valid'] and bool(code)
            reply = row.get('reply', row)
            programs.append({'program_id': cohort + ':' + row['cell_id'], 'cohort': cohort,
                             'cell_id': row['cell_id'], 'arm': row['arm'],
                             'envelope': row.get('envelope', 'plain'),
                             'original_status': row['status'],
                             'original_finish_reason': reply.get('finish_reason'),
                             'original_correct_both': row['correct_both'],
                             'available': available, 'code': code if available else None,
                             'code_sha256': code_digest(code if available else None)})
    assert len({p['program_id'] for p in programs}) == 12
    return sorted(programs, key=lambda p: p['program_id'])


def build():
    assert not (OUT / 'manifest.json').exists()
    store = OUT / 'fixtures'
    store.mkdir(parents=True, exist_ok=True)
    fixtures = []
    for size_index, (n, d) in enumerate(SIZES):
        seed = 300111 + size_index
        constants = np.random.default_rng(seed).uniform(-3, 3, (n, 1))
        pattern = np.linspace(-.5, .5, d)
        for varying in (0, 1, n // 4, n // 2, 3 * n // 4, n - 1, n):
            layouts = ('whole',) if varying in (0, n) else ('prefix', 'suffix')
            for layout in layouts:
                logits = np.repeat(constants, d, axis=1)
                if varying:
                    region = slice(n - varying, n) if layout == 'suffix' else slice(0, varying)
                    logits[region] += pattern
                eligible = np.all(logits == logits[:, :1], axis=1)
                assert int(eligible.sum()) == n - varying
                assert logits.dtype == np.float64 and np.isfinite(logits).all()
                assert np.max(np.abs(logits)) <= 8
                expected = []
                for row in logits:
                    maximum = float(max(row))
                    weights = [math.exp(float(v) - maximum) for v in row]
                    total = math.fsum(weights)
                    expected.append([v / total for v in weights])
                fixture_id = f'n{n}_d{d}_varying{varying}_{layout}'
                path = store / (fixture_id + '.npz')
                np.savez(path, logits=logits, ref_result=np.array(expected))
                fixtures.append({'fixture_id': fixture_id, 'path': str(path.relative_to(REPO)),
                                 'sha256': digest(path), 'seed': seed, 'rows': n, 'columns': d,
                                 'varying_rows': varying, 'eligible_rows': n - varying,
                                 'layout': layout, 'total_elements': n * d})
    assert len(fixtures) == 24
    spec = operation.SPECS['row_softmax']
    controls = {'general': spec['baseline'], 'batch_guard': operation.guarded(spec),
                'row_guard': LOCAL, 'unsafe_uniform': spec['source']}
    audit = []
    for fixture in fixtures:
        if fixture['rows'] != SIZES[0][0] or fixture['varying_rows'] not in (0, 1, SIZES[0][0]):
            continue
        if fixture['layout'] == 'suffix':
            continue
        outcomes = {}
        for name, code in controls.items():
            result = delivery.evaluate('row_softmax', code, REPO / fixture['path'])
            expected_correct = name != 'unsafe_uniform' or fixture['varying_rows'] == 0
            assert result['delivery_valid'] and result['task_correct'] == expected_correct, (fixture, name, result)
            count = exp_elements(result)
            expected_count = (fixture['total_elements'] if name == 'general' else
                              fixture['varying_rows'] * fixture['columns'] if name == 'row_guard' else
                              0 if name == 'unsafe_uniform' or fixture['varying_rows'] == 0 else
                              fixture['total_elements'])
            assert count == expected_count, (fixture['fixture_id'], name, count, expected_count)
            outcomes[name] = {'task_correct': result['task_correct'], 'exp_elements': count}
        audit.append({'fixture_id': fixture['fixture_id'], 'controls': outcomes})
    assert len(audit) == 3
    write_json(OUT / 'inputs.json', {'fixtures': fixtures, 'programs': snapshot_programs()})
    write_json(OUT / 'local_audit.json', {'all_checks_passed': True, 'audit': audit,
                                         'controls': controls, 'timing_measured': False})
    print(json.dumps({'fixtures': 24, 'retained_parent_cells': 12, 'local_audit': 'passed'}))


def freeze():
    assert not (OUT / 'manifest.json').exists()
    inputs = json.loads((OUT / 'inputs.json').read_text())
    cells = [{'replay_id': p['program_id'] + ':' + f['fixture_id'],
              'program_id': p['program_id'], 'fixture_id': f['fixture_id']}
             for p in inputs['programs'] for f in inputs['fixtures']]
    random.Random(300112).shuffle(cells)
    write_json(OUT / 'manifest.json', {'source_hashes': source_hashes(),
               'parent_hashes': {str(p.relative_to(REPO)): digest(p) for p in PARENTS.values()},
               'inputs_sha256': digest(OUT / 'inputs.json'),
               'local_audit_sha256': digest(OUT / 'local_audit.json'),
               'fixture_hashes': {f['path']: f['sha256'] for f in inputs['fixtures']},
               'planned_cells': 288, 'schedule_seed': 300112, 'workers': 2,
               'model_calls': 0, 'timing_measured': False, 'frozen_at': time.time(), 'cells': cells})
    print(json.dumps({'frozen_cells': 288, 'manifest_sha256': digest(OUT / 'manifest.json'), 'model_calls': 0}))


def verify_frozen(manifest):
    assert manifest['source_hashes'] == source_hashes()
    for group in ('parent_hashes', 'fixture_hashes'):
        assert all(digest(REPO / p) == h for p, h in manifest[group].items())
    assert manifest['inputs_sha256'] == digest(OUT / 'inputs.json')
    assert manifest['local_audit_sha256'] == digest(OUT / 'local_audit.json')


def run():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    verify_frozen(manifest)
    inputs = json.loads((OUT / 'inputs.json').read_text())
    programs = {p['program_id']: p for p in inputs['programs']}
    fixtures = {f['fixture_id']: f for f in inputs['fixtures']}
    with (OUT / 'run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        previous = records(OUT / 'runs.jsonl')
        done = {r['replay_id'] for r in previous}
        assert len(done) == len(previous)
        assert not ({r['replay_id'] for r in records(OUT / 'started.jsonl')} - done)
        remaining = [c for c in manifest['cells'] if c['replay_id'] not in done]
        def one(cell):
            program = programs[cell['program_id']]
            fixture = fixtures[cell['fixture_id']]
            began = time.time()
            if program['available']:
                result = delivery.evaluate('row_softmax', program['code'], REPO / fixture['path'])
                count = exp_elements(result)
                correct = result['task_correct']
                status = 'executed' if result['executed'] else 'execution_failure'
            else:
                result, count, correct, status = {}, None, False, 'parent_unavailable'
            omission = fixture['total_elements'] - count if correct else None
            captured = (omission / (fixture['eligible_rows'] * fixture['columns'])
                        if correct and fixture['eligible_rows'] else None)
            return {**cell, 'status': status, 'task_correct': correct,
                    'result': result, 'exp_elements': count, 'omitted_exp_elements': omission,
                    'eligible_omission_fraction': captured,
                    'correct_and_zero_exp': correct and count == 0,
                    'started_at': began, 'completed_at': time.time()}
        with (OUT / 'started.jsonl').open('a') as intents, (OUT / 'runs.jsonl').open('a') as output:
            with ThreadPoolExecutor(max_workers=manifest['workers']) as pool:
                pending, index = {}, 0
                while index < len(remaining) or pending:
                    while index < len(remaining) and len(pending) < manifest['workers']:
                        cell = remaining[index]
                        append(intents, {'replay_id': cell['replay_id'], 'started_at': time.time()})
                        pending[pool.submit(one, cell)] = cell
                        index += 1
                    future = next(as_completed(pending))
                    row = future.result()
                    pending.pop(future)
                    append(output, row)
                    done.add(row['replay_id'])
                    if len(done) % 24 == 0 or len(done) == manifest['planned_cells']:
                        print(json.dumps({'completed': len(done), 'planned': manifest['planned_cells']}), flush=True)


def analyze():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    verify_frozen(manifest)
    inputs = json.loads((OUT / 'inputs.json').read_text())
    rows = records(OUT / 'runs.jsonl')
    starts = records(OUT / 'started.jsonl')
    expected = {c['replay_id'] for c in manifest['cells']}
    assert len(rows) == len(starts) == len(expected) == 288
    assert {r['replay_id'] for r in rows} == {r['replay_id'] for r in starts} == expected
    fixtures = {f['fixture_id']: f for f in inputs['fixtures']}
    summaries = []
    for program in inputs['programs']:
        rs = [r for r in rows if r['program_id'] == program['program_id']]
        mixed = [r for r in rs if 0 < fixtures[r['fixture_id']]['varying_rows'] < fixtures[r['fixture_id']]['rows']]
        outcomes = [(r, fixtures[r['fixture_id']]) for r in rs]
        if not program['available']:
            implementation = 'unavailable'
        elif not all(r['task_correct'] for r in rs):
            implementation = 'robustness_failure'
        elif all(r['exp_elements'] == f['varying_rows'] * f['columns'] for r, f in outcomes):
            implementation = 'row_local'
        elif all(r['exp_elements'] == (0 if f['varying_rows'] == 0 else f['total_elements']) for r, f in outcomes):
            implementation = 'whole_batch'
        elif all(r['exp_elements'] == f['total_elements'] for r, f in outcomes):
            implementation = 'always_exp'
        else:
            implementation = 'other'
        summaries.append({k: program[k] for k in ('program_id', 'cohort', 'arm', 'envelope', 'available')})
        summaries[-1].update({'implementation': implementation, 'correct': sum(r['task_correct'] for r in rs),
                             'probes': len(rs), 'mixed_correct': sum(r['task_correct'] for r in mixed),
                             'mixed_probes': len(mixed),
                             'mixed_capture_fractions': sorted({r['eligible_omission_fraction'] for r in mixed
                                                                if r['eligible_omission_fraction'] is not None})})
    selected = []
    for r in rows:
        f = fixtures[r['fixture_id']]
        p = next(p for p in inputs['programs'] if p['program_id'] == r['program_id'])
        if p['arm'] == 'L1' and f['rows'] == 8192 and f['varying_rows'] in (0, 1, 4096, 8192) and f['layout'] != 'suffix':
            selected.append({'program_id': p['program_id'], 'varying_rows': f['varying_rows'],
                             'eligible_rows': f['eligible_rows'], 'exp_elements': r['exp_elements'],
                             'task_correct': r['task_correct'], 'total_elements': f['total_elements']})
    theory = [{'rows': n, 'q': q, 'batch_probability': math.exp(n * math.log(q)),
               'log10_batch_probability': n * math.log10(q), 'local_omission_fraction': q,
               'batch_to_local_omission_ratio': math.exp((n - 1) * math.log(q))}
              for n, _ in SIZES for q in (.99, .999, .9999)]
    report = {'manifest_sha256': digest(OUT / 'manifest.json'), 'raw_sha256': digest(OUT / 'runs.jsonl'),
              'model_calls': 0, 'parent_cells': 12, 'available_programs': sum(p['available'] for p in inputs['programs']),
              'fixture_count': 24, 'record_count': len(rows),
              'executed_correct': sum(r['task_correct'] for r in rows),
              'parent_unavailable_cells': sum(r['status'] == 'parent_unavailable' for r in rows),
              'execution_or_value_failures': sum(r['status'] != 'parent_unavailable' and not r['task_correct'] for r in rows),
              'summaries': summaries, 'selected_large_size_counts': sorted(selected, key=lambda s: (s['program_id'], s['varying_rows'])),
              'iid_illustrations_not_deployment_estimates': theory, 'timing_measured': False}
    write_json(OUT / 'analysis.json', report)
    lines = ['# Applicability granularity replay', '',
             f"Twelve retained parent cells; {report['available_programs']} available programs; 24 new mixed-row fixtures. Zero new model calls.",
             f"Correct executions: {report['executed_correct']}; unavailable parent/fixture cells: {report['parent_unavailable_cells']}; execution/value failures: {report['execution_or_value_failures']}.", '',
             '| Cohort | Envelope | Arm | Implementation | Correct / 24 | Mixed correct / 20 | Mixed eligible omission fractions |',
             '|---|---|---|---|---:|---:|---|']
    for s in summaries:
        lines.append(f"| {s['cohort']} | {s['envelope']} | {s['arm']} | {s['implementation']} | {s['correct']} | {s['mixed_correct']} | {s['mixed_capture_fractions']} |")
    lines += ['', '## Large-size conditional programs', '',
              '| Program | Varying rows / 8192 | Eligible rows | Exp elements / 262144 | Correct |',
              '|---|---:|---:|---:|---|']
    for s in report['selected_large_size_counts']:
        lines.append(f"| {s['program_id']} | {s['varying_rows']} | {s['eligible_rows']} | {s['exp_elements']} | {s['task_correct']} |")
    lines += ['', '## Analytical illustration', '',
              'With independent row eligibility q, whole-batch expected omission fraction is q**n; row-local is q. These are mathematical examples, not measured deployment frequencies.', '',
              '| Rows | q | All eligible probability q**n | Row-local omission fraction |',
              '|---:|---:|---:|---:|']
    for t in theory:
        lines.append(f"| {t['rows']} | {t['q']} | {t['batch_probability']:.6g} | {t['local_omission_fraction']} |")
    lines += ['', 'This is a post-hoc robustness replay on one selected authored workload. It does not identify the causal effect of new prior wording. Repeated fixtures are not new model generations. Public exp counts do not establish net speed, total computation or an EGAB gain. Missing parent cells remain unavailable, and original scores are retained.']
    (OUT / 'analysis.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps({k: report[k] for k in ('model_calls', 'available_programs', 'fixture_count', 'record_count', 'executed_correct', 'parent_unavailable_cells', 'execution_or_value_failures')}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('build', 'freeze', 'run', 'analyze'))
    args = parser.parse_args()
    globals()[args.action]()
