#!/usr/bin/env python3
"""Two-task, 80-trajectory ablation of manually verified API boundary evidence."""
import argparse
import json
import math
import re
import shutil
from pathlib import Path

import run_sab_source_audit_expansion as previous

sab, native, transfer = previous.sab, previous.native, previous.transfer
OUT = sab.ROOT / 'execution/boundary-ablation'
IDS, REPEATS = [35, 45], 10
ARMS = ['source_closure', 'boundary_full', 'without_imports', 'without_objects']
IMPORTS = {
    35: 'Import/export evidence:\nimport neurokit2 as nk\n'
        'The named rsp functions are callable attributes exported by neurokit2.\n',
    45: 'Import/export evidence:\nfrom biopsykit.questionnaires import pss\n'
        'pss is the exported callable, defined in biopsykit.questionnaires.questionnaires.\n',
}
OBJECTS = {
    35: '''Input/output object evidence:
- rsp_clean consumes the one-dimensional respiration samples and returns a cleaned sample array.
- rsp_peaks returns (peak_signal, info) in that order. peak_signal is a DataFrame with one row per signal sample and binary RSP_Peaks/RSP_Troughs markers. info is a dictionary; info['RSP_Peaks'] and info['RSP_Troughs'] are event sample positions, not full-length marker arrays.
- With the default method='trough', rsp_rate reads troughs['RSP_Troughs']. A supplied troughs object can be the info dictionary of positions; a bare array of positions cannot satisfy that string lookup. Leaving troughs=None triggers internal detection. The return is a rate array with one element per cleaned sample.
- rsp_rrv accepts the continuous respiratory rate plus respiration trough information. The info dictionary can supply trough event positions. It returns a one-row DataFrame of feature columns. A sample marker and an event position array represent different objects.
''',
    45: '''Input/output object evidence:
- pss consumes a DataFrame of exactly ten PSS items in questionnaire order, or selects those items from a mixed table through its columns argument. The default expects item values in [0, 4]. Subject identifiers remain in the DataFrame index.
- The default return is a DataFrame with the same index and columns PSS_Helpless, PSS_SelfEff, PSS_Total, in that order. The docstring's subscale abbreviation Helpness is not an actual default return column.
- These values are scores; the function performs scoring internally. Preserve the input index when exporting subject identifiers.
''',
}


def collect_and_probe():
    job = OUT / 'public-verification'
    sab.setup(job)
    code = '''import ast, importlib, inspect, json, textwrap
from pathlib import Path
import numpy as np, pandas as pd, neurokit2 as nk
import biopsykit.questionnaires as q

def entry(obj):
    return {'signature': str(inspect.signature(obj)), 'doc': inspect.getdoc(obj) or '',
            'source': textwrap.dedent(inspect.getsource(obj))}

module = importlib.import_module('biopsykit.questionnaires.questionnaires')
corpus = {'biopsykit.questionnaires._compute_questionnaire_subscales': entry(module._compute_questionnaire_subscales)}
init_source = Path(q.__file__).read_text()
exports = []
for node in ast.parse(init_source).body:
    if isinstance(node, (ast.Import, ast.ImportFrom)) and any(a.name == 'pss' for a in node.names):
        exports.append(ast.unparse(node))
assert exports and callable(q.pss)

# Capture immediate local private helper definitions, rather than a task answer.
for name in ['rsp_clean', 'rsp_peaks', 'rsp_rate', 'rsp_rrv']:
    obj = getattr(nk, name)
    source = textwrap.dedent(inspect.getsource(obj))
    calls = {n.func.id for n in ast.walk(ast.parse(source))
             if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id.startswith('_')}
    for helper in sorted(calls):
        fn = obj.__globals__.get(helper)
        if inspect.isfunction(fn) and fn.__module__ == obj.__module__:
            corpus[obj.__module__ + '.' + helper] = entry(fn)

data = pd.DataFrame([[1]*10, [2]*10], columns=[f'item_{i}' for i in range(1,11)], index=['synthetic_a','synthetic_b'])
result = q.pss(data)
assert list(result.columns) == ['PSS_Helpless', 'PSS_SelfEff', 'PSS_Total'] and result.index.equals(data.index)
pss_probe = {'import_callable': callable(q.pss), 'defining_module': q.pss.__module__,
             'columns': list(result.columns), 'index_preserved': result.index.equals(data.index)}

sampling_rate = 25
signal = np.sin(2*np.pi*.2*np.arange(90*sampling_rate)/sampling_rate)
clean = nk.rsp_clean(signal, sampling_rate=sampling_rate)
marks, info = nk.rsp_peaks(clean, sampling_rate=sampling_rate)
rate = nk.rsp_rate(clean, troughs=info, sampling_rate=sampling_rate)
features = nk.rsp_rrv(rate, troughs=info, sampling_rate=sampling_rate, show=False)
try:
    nk.rsp_rate(clean, troughs=info['RSP_Troughs'], sampling_rate=sampling_rate)
except Exception as exc:
    bare_positions_error = type(exc).__name__
else:
    bare_positions_error = None
assert isinstance(marks,pd.DataFrame) and isinstance(info,dict) and len(rate)==len(signal)
assert isinstance(features,pd.DataFrame) and bare_positions_error == 'IndexError'
rsp_probe = {'marker_type': type(marks).__name__, 'info_type': type(info).__name__,
             'positions_ndim': info['RSP_Troughs'].ndim, 'marker_rows_match_signal': len(marks)==len(signal),
             'rate_rows_match_signal': len(rate)==len(signal), 'feature_type':type(features).__name__,
             'bare_positions_error': bare_positions_error}
Path('corpus-extra.json').write_text(json.dumps(corpus,indent=2))
Path('exports.txt').write_text('\\n'.join(exports)+'\\n')
Path('probes.json').write_text(json.dumps({'synthetic_only':True,'pss':pss_probe,'rrv':rsp_probe},indent=2))
print('Public exports and synthetic object probes passed')
'''
    (job / 'verify.py').write_text(code)
    row = next(r for r in sab.read(sab.ROOT / 'primary/sab-verified-all.json') if r['instance_id'] == 45)
    proc = sab.execute(row, job, ['python', 'verify.py'])
    (job / 'stderr.txt').write_bytes(proc.stderr)
    assert proc.returncode == 0, proc.stderr.decode(errors='replace')[-1800:]
    print(proc.stdout.decode()[:200], flush=True)


def packets():
    corpus = sab.read(previous.OUT / 'public-corpus.json')
    extra = sab.read(OUT / 'public-verification/corpus-extra.json')
    exports = (OUT / 'public-verification/exports.txt').read_text()
    probes = sab.read(OUT / 'public-verification/probes.json')
    assert probes['synthetic_only']
    output = {arm: {} for arm in ARMS}
    for iid in IDS:
        names = previous.SELECTED[iid]
        heading = ('Public API evidence for the frozen BioPsyKit 0.14.0 / NeuroKit2 0.2.10 runtime.\n'
                   'Selected callable paths: ' + ', '.join(names) + '.\n')
        signatures = 'Callable signatures:\n' + '\n'.join(n + corpus[n]['signature'] for n in names) + '\n'
        full = heading + signatures + '\n' + IMPORTS[iid] + '\n' + OBJECTS[iid]
        output['boundary_full'][iid] = full
        output['without_imports'][iid] = heading + signatures + '\n' + OBJECTS[iid]
        output['without_objects'][iid] = heading + signatures + '\n' + IMPORTS[iid]
        source = heading + '\nPublic docs and implementations:\n'
        for name in names:
            item = corpus[name]
            source += name + item['signature'] + '\n' + item['doc'] + '\n```python\n' + previous.checker.implementation(item) + '\n```\n\n'
        closure = {k: v for k, v in extra.items() if k.startswith('biopsykit') == (iid == 45)}
        for name, item in sorted(closure.items()):
            source += name + '\n```python\n' + previous.checker.implementation(item) + '\n```\n\n'
        if iid == 45:
            source += 'Package export definition, biopsykit.questionnaires.__init__:\n```python\n' + exports + '\n```\n'
        else:
            source += 'Package export binding verified in this runtime: import neurokit2 as nk; the selected callables are nk attributes.\n'
        output['source_closure'][iid] = source
        assert output['boundary_full'][iid].replace(IMPORTS[iid] + '\n', '', 1) == output['without_imports'][iid]
        assert output['boundary_full'][iid].replace('\n' + OBJECTS[iid], '', 1) == output['without_objects'][iid]
        for arm in ARMS:
            text = output[arm][iid]
            assert len(transfer.ENCODING.encode(text)) <= 14000
            path = OUT / 'evidence' / str(iid) / (arm + '.txt')
            if path.exists():
                assert path.read_text() == text, 'evidence changed'
            else:
                path.parent.mkdir(parents=True, exist_ok=True); path.write_text(text)
    return output


def run(freeze_only=False, worker=None):
    evidence = packets()
    extra = {
        'experiment': 'Public API boundary evidence ablation, 80 new trajectories',
        'primary_estimand': 'First-call jointly official/finite correctness and repair calls; final correctness and tokens secondary.',
        'runner_sha256': sab.checksum(Path(__file__)),
        'evidence_source_sha256': sab.checksum(previous.OUT / 'public-corpus.json'),
        'closure_source_sha256': sab.checksum(OUT / 'public-verification/corpus-extra.json'),
        'exports_sha256': sab.checksum(OUT / 'public-verification/exports.txt'),
        'probes_sha256': sab.checksum(OUT / 'public-verification/probes.json'),
        'evidence_tokens': {a: {i: len(transfer.ENCODING.encode(t)) for i, t in g.items()} for a, g in evidence.items()},
        'evidence_token_ceiling': 14000,
        'selected_interfaces': {i: previous.SELECTED[i] for i in IDS},
        'manually_authored': True,
        'source_baseline': 'Same selected docs and implementations plus immediate local private RRV helpers, PSS output helper and package export definition. Not a whole-repository or adaptive-browsing baseline.',
        'ablations': {'without_imports': 'Exactly remove the import/export block; retain callable paths/signatures.',
                     'without_objects': 'Exactly remove explicit object/field block; retain callable paths/signatures.'},
        'schema_controls': {'45': 'Unchanged shared subject-index clarification from prior runs.'},
        'exclusions': {},
        'limits': ['Two already-explored tasks selected after prior error analysis; diagnostic intervention, not held-out generalization.',
                   'Contract blocks are manually written and source/synthetic-verified; not an automatic evidence compiler.',
                   'No scientific formulas or participant-specific results in compact contracts; default value range and item count are public preconditions.',
                   'Signature annotations and callable paths remain in ablations, so information removal is partial.',
                   'Different actual material lengths under common ceiling; no equal-token claim.',
                   'Ten new stochastic draws per task/arm; repeat labels are not paired random seeds.',
                   'RRV official/finite diagnostic accepts partial column agreement; not complete scientific validity.',
                   'No target data, gold, reference program or evaluator used for synthetic probes. Probe output records schemas, not score values.'],
        'decision_rule': 'Report all frozen arms and negative ablations; no revisions or extra draws based on outcomes.',
        'evidence_preparation_cost': 'Zero LLM calls; manual writing/selection and synthetic runtime probe cost not included in inference tokens.',
    }
    filt = None if worker is None else lambda iid, rep, arm: (IDS.index(iid) * REPEATS + rep) % 3 == worker
    native.infer(condition_evidence=evidence, qualification_path=previous.OUT / 'qualification.json',
                 protocol_extra=extra, freeze_only=freeze_only, evaluate_attempt=previous.evaluate,
                 job_filter=filt, summarize_when_done=False)


def summarize_and_validate():
    native.summarize()
    protocol = sab.read(OUT / 'protocol.json')
    for path, key in [(sab.UPSTREAM / 'agent.py', 'agent_sha256'), (Path(__file__), 'runner_sha256'),
                      (previous.OUT / 'public-corpus.json', 'evidence_source_sha256'),
                      (OUT / 'public-verification/corpus-extra.json', 'closure_source_sha256'),
                      (OUT / 'public-verification/exports.txt', 'exports_sha256'),
                      (OUT / 'public-verification/probes.json', 'probes_sha256')]:
        assert sab.checksum(path) == protocol[key]
    rows = sab.read(OUT / 'summary.json')['rows']
    expected = {(i, rep, a) for i in IDS for rep in range(REPEATS) for a in ARMS}
    assert len(rows) == len(expected) == 80
    assert {(r['instance_id'], r['repeat'], r['arm']) for r in rows} == expected
    first, truncated, errors, numeric = {}, [], [], []
    taskrows = sab.read(sab.ROOT / 'primary/sab-verified-all.json')
    for row in rows:
        assert 'agent_error' not in row, row
        iid, rep, arm = row['instance_id'], row['repeat'], row['arm']
        job = OUT / 'jobs' / str(iid) / str(rep) / arm
        paths = sorted((job / 'calls').glob('*/response.json'))
        assert len(paths) == row['calls']
        assert row['tokens'] == sum(sab.read(p)['usage']['total_tokens'] for p in paths)
        first[iid, rep, arm] = sab.read(job / 'calls/01/request.json')
        for path in paths:
            res = sab.read(path); request = sab.read(path.parent / 'request.json')
            text = '\n'.join(m['content'] for m in request['messages'])
            assert not any(p in text for p in ['gold_programs/', 'gold_results/', 'benchmark/eval_programs'])
            reason = res['choices'][0]['finish_reason']; assert reason in ('stop', 'length')
            if reason == 'length': truncated.append([iid, rep, arm, int(path.parent.name)])
            program = job / 'attempts' / path.parent.name / 'program.py'
            if program.exists():
                match = re.search(r'```python(.*?)```', res['choices'][0]['message']['content'], re.DOTALL)
                assert program.read_text() == (match.group(1).strip() if match else 'ERROR')
        for p in sorted((job / 'execution').glob('*/stderr.txt')):
            lines = [l for l in p.read_text().splitlines() if re.match(r'\w*Error:', l)]
            if lines: errors.append({'instance_id': iid, 'repeat': rep, 'arm': arm, 'call': int(p.parent.name), 'error': lines[-1][:350]})
        if row['execution_success']:
            task = next(t for t in taskrows if t['instance_id'] == iid)
            check = native.numeric_audit(task, job)
            assert check['passed'] == row['numeric_audit']['passed']
            numeric.append({'instance_id': iid, 'repeat': rep, 'arm': arm, 'passed': check['passed']})
    for iid in IDS:
        for rep in range(REPEATS):
            base = None
            for arm in ARMS:
                clone = json.loads(json.dumps(first[iid, rep, arm])); packet = protocol['evidence'][arm][str(iid)]
                assert sum(m['content'].count(packet) for m in clone['messages']) == 1
                for m in clone['messages']: m['content'] = m['content'].replace('\n\n' + packet, '', 1)
                if base is None: base = clone
                assert clone == base
    result = {'passed': True, 'trajectories': 80, 'calls': sum(r['calls'] for r in rows),
              'tokens': sum(r['tokens'] for r in rows), 'length_limited_responses': truncated,
              'errors': errors, 'numeric_checks': numeric, 'paired_initial_requests_checked': 60}
    sab.write(OUT / 'validation.json', result)
    print(json.dumps({k: v for k, v in result.items() if k not in ('errors', 'numeric_checks')}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', choices=['verify', 'prepare', 'infer', 'summarize'])
    parser.add_argument('--worker', type=int, choices=[0, 1, 2])
    args = parser.parse_args()
    sab.IMAGE = native.IMAGE
    native.OUT, native.IDS, native.REPEATS = OUT, IDS, REPEATS
    if args.mode == 'verify': collect_and_probe()
    elif args.mode == 'prepare': run(freeze_only=True)
    elif args.mode == 'infer': run(worker=args.worker)
    else: summarize_and_validate()
