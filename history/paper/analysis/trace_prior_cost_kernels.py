#!/usr/bin/env python3
"""Offline public NumPy call tracing; no new model calls or corrected scores."""
import json
from pathlib import Path
import statistics
import types

import numpy as np
from prior_cost_kernels import ARMS, OUT, REGIMES, REPO, TASKS, digest, function, records, write_json


def trace(code, path):
    with np.load(path, allow_pickle=False) as stored:
        data = {k: stored[k] for k in stored.files if not k.startswith('ref_')}
    for v in data.values():
        v.flags.writeable = False
    operations = []
    proxy = types.ModuleType('numpy')
    proxy.__dict__.update(np.__dict__)
    names = ['sort', 'argsort', 'unique', 'bincount', 'searchsorted']
    for name in names:
        operation = getattr(np, name)
        def wrapped(*args, _name=name, _operation=operation, **kwargs):
            operations.append({'operation': _name, 'first_arg_shape': list(np.shape(args[0]))})
            return _operation(*args, **kwargs)
        setattr(proxy, name, wrapped)
    run = function(code)
    for name, value in list(run.__globals__.items()):
        if value is np:
            run.__globals__[name] = proxy
        else:
            for operation in names:
                if value is getattr(np, operation):
                    run.__globals__[name] = getattr(proxy, operation)
    run(data)
    return operations


def main():
    tasks = {t['pair_id']: t for t in json.loads(TASKS.read_text())['tasks']}
    rows = records(OUT / 'runs.jsonl')
    assert len(rows) == 36
    traced = []
    for r in rows:
        if not r['task_correct']:
            continue
        operations = {regime: trace(r['code'], REPO / tasks[r['pair_id']]['files'][regime][0]['path'])
                      for regime in REGIMES}
        traced.append({'cell_id': r['cell_id'], 'pair_id': r['pair_id'], 'arm': r['arm'], 'draw': r['draw'],
                       'code_sha256': __import__('hashlib').sha256(r['code'].encode()).hexdigest(),
                       'operations': operations})
    range_summary = []
    for arm in ARMS:
        rs = [r for r in rows if r['pair_id'] == 'range_count' and r['arm'] == arm]
        ts = [t for t in traced if t['pair_id'] == 'range_count' and t['arm'] == arm]
        speeds = {regime: [r['regime_scores'][regime]['speedup_if_correct'] for r in rs if r['task_correct']]
                  for regime in REGIMES}
        range_summary.append({'arm': arm, 'calls': len(rs), 'correct_both': sum(r['task_correct'] for r in rs),
                              'skip_sort_applicable': sum(not any(o['operation'] in ['sort', 'argsort'] for o in t['operations']['applicable']) for t in ts),
                              'sort_inapplicable': sum(any(o['operation'] in ['sort', 'argsort'] for o in t['operations']['inapplicable']) for t in ts),
                              'median_speedup_correct': {k: statistics.median(v) if v else None for k, v in speeds.items()}})
    write_json(OUT / 'operation_trace.json', {'raw_sha256': digest(OUT / 'runs.jsonl'), 'script_sha256': digest(Path(__file__)),
                                             'instrumented': 'public NumPy operations, first fixture per regime, only correct-both outputs',
                                             'traced': traced, 'range_summary': range_summary, 'new_api_calls': 0})
    lines = ['# Observed preprocessing in delivered range-count programs', '',
             'Post-output descriptive trace, not a preregistered mechanism test. NumPy calls were instrumented on the first input per regime; original correctness and timing scores were not changed. Traces refer to execution of delivered programs, not model reasoning.', '',
             '| Arm | Correct both / 2 | Skips sorting ordered input | Sorts permuted input | Median speedup ordered | Median speedup permuted |',
             '|---|---:|---:|---:|---:|---:|']
    for r in range_summary:
        speeds = ['n/a' if r['median_speedup_correct'][k] is None else f"{r['median_speedup_correct'][k]:.2f}x" for k in REGIMES]
        lines.append(f"| {r['arm']} | {r['correct_both']} | {r['skip_sort_applicable']} | {r['sort_inapplicable']} | {speeds[0]} | {speeds[1]} |")
    lines += ['', 'N and generic review programs sort every input. Delivered L1 programs check order and sort only when needed. L0 independently discovers the same conditional optimization in one draw, so explicit conditions are not necessary for this behavior. One H1 response is length-terminated. The small sample describes a local implementation difference, with no population significance claim.', '',
              'The possible material benefit here is avoiding unnecessary normalization when a public condition permits the cheaper route. The target contract is complete and all routes remain legal. This is distinct from supplying an otherwise unknown algorithm, fixing incorrect outputs, or saving generation-time search. The same conditional advantage needs held-out workloads and stable cost measurement before serving as a paper contribution.']
    (OUT / 'operation_trace.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps({'traced_correct_programs':len(traced), 'range_summary':range_summary}))


if __name__ == '__main__':
    main()
