"""Independent frozen-ledger, input, public-selection and endpoint reconstruction."""

import hashlib
import json
from pathlib import Path
import struct
import zlib

import numpy as np
from threadpoolctl import threadpool_limits


REPO = Path(__file__).resolve().parents[2]
OUT = REPO / 'paper/analysis/results/prior_eeg_operational_transfer_raw'
CACHE = REPO.parent / '.cache/egab-prior-eeg-source'
REGIMES = (4, 12, 80)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def phash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def load(name):
    return json.loads((OUT / name).read_text())


def rows(name):
    return [json.loads(line) for line in (OUT / name).read_text().splitlines()]


def close(a, b):
    if a is None or b is None:
        assert a is None and b is None
    else:
        np.testing.assert_allclose(a, b, rtol=1e-10, atol=1e-11)


def metric(prediction, truth, scale, template):
    mse = np.mean((prediction - truth)**2, axis=(1, 2))
    corr = lambda x, y: None if x.std() < 1e-12 else float(np.corrcoef(x.ravel(), y.ravel())[0, 1])
    return {'normalized_rmse': float(np.sqrt(mse.mean()) / scale), 'rmse': float(np.sqrt(mse.mean())),
        'mae': float(np.mean(np.abs(prediction - truth))), 'per_stimulus_mse': mse.tolist(),
        'pearson': corr(prediction, truth), 'residual_pearson': corr(prediction - template, truth - template)}


def main():
    initial, refs, analysis, completion = [load(name + '.json') for name in
                                         ['initial_manifest', 'reference_manifest', 'analysis', 'completion_audit']]
    for path, h in initial['source_hashes'].items():
        assert sha(Path(path)) == h
    for path, h in initial['asset_hashes'].items():
        assert sha(OUT / path) == h
    assert refs['source_hashes'] == initial['source_hashes']
    assert completion['analysis_sha256'] == sha(OUT / 'analysis.json')
    assert completion['runs_sha256'] == sha(OUT / 'runs.jsonl')
    starts, runs = rows('started.jsonl'), rows('runs.jsonl')
    ids = {r['cell_id'] for r in runs}
    assert len(ids) == len(runs) == len(starts) and ids == {s['cell_id'] for s in starts}
    assert refs['frozen_at'] < min(s['started_at'] for s in starts)
    manifests = [initial]
    if (OUT / 'revision_manifest.json').exists():
        revision = load('revision_manifest.json')
        manifests.append(revision)
        assert len(runs) == 12 and revision['source_hashes'] == initial['source_hashes']
        raw = ''.join(json.dumps(r, allow_nan=False) + '\n' for r in runs if r['cell_id'].startswith('initial:'))
        assert hashlib.sha256(raw.encode()).hexdigest() == revision['initial_runs_sha256']
        assert revision['parent_manifest_sha256'] == sha(OUT / 'initial_manifest.json')
    else:
        assert len(runs) == 2 and (OUT / 'delivery_stop.json').exists()
    cells = {c['cell_id']: c for m in manifests for c in m['cells']}
    assert set(cells) == ids
    byid = {r['cell_id']: r for r in runs}
    for r in starts + runs:
        payload = cells[r['cell_id']]['payload']
        assert r['payload_sha256'] == cells[r['cell_id']]['payload_sha256'] == phash(payload)
        assert payload['model'] == 'deepseek-flash' and payload['max_tokens'] == 32768
    if len(manifests) == 2:
        for direction in ['07_to_08', '08_to_07']:
            parent = byid['initial:' + direction + ':0']
            public = {k: v for k, v in parent['execution'].items() if k in ['execution_valid', 'error', 'public', 'public_aggregate']}
            for arm in ['N', 'B', 'I', 'D', 'ID']:
                cell = cells['revision:' + direction + ':0:' + arm]
                assert cell['parent_program_sha256'] == hashlib.sha256((parent['code'] or '').encode()).hexdigest()
                assert cell['public_feedback_sha256'] == phash(public)
                expected = (initial['context'] + '\nCurrent candidate:\n' + (parent['code'] or '(No complete initial program.)')
                    + '\nPublic feedback:\n' + json.dumps(public) + '\nOptional material:\n' + initial['materials'][arm]
                    + '\nReturn the full revised program. Actual revisions are evaluated, including regressions.')
                assert cell['payload']['messages'] == [{'role': 'system', 'content': initial['system']}, {'role': 'user', 'content': expected}]
                assert revision['frozen_at'] < next(s['started_at'] for s in starts if s['cell_id'] == cell['cell_id'])
    material = initial['materials']
    b = material['B']
    assert material['I'].startswith(b + '\n') and material['D'].startswith(b + '\n')
    assert material['ID'] == material['I'] + '\n' + material['D'][len(b) + 1:]
    native = {}
    for key, provenance in initial['prefix_provenance'].items():
        blob = (CACHE / provenance['path']).read_bytes()
        assert hashlib.sha256(blob).hexdigest() == provenance['sha256']
        assert sha(CACHE / provenance['tail_path']) == provenance['tail_sha256']
        header = struct.unpack_from('<4s5H3I2H', blob)
        assert header[0] == b'PK\x03\x04' and header[3] == 8
        raw = zlib.decompressobj(-15).decompress(blob[30 + header[-2] + header[-1]:])
        preamble = provenance['numeric_preamble']
        offset = preamble['raw_offset']
        assert hashlib.sha256(raw[:offset]).hexdigest() == preamble['prefix_header_sha256']
        n = 512 if key.endswith('training') else 96
        shape = (n,) + tuple(preamble['native_shape'][1:])
        native[key] = np.frombuffer(raw, dtype='<f8', offset=offset, count=int(np.prod(shape))).reshape(shape).copy()
    assert initial['final_indices'] == list(range(72, 96))
    assert not set(initial['calibration_indices']) & set(initial['final_indices'])
    datasets, scales = {}, {}
    for direction in ['07_to_08', '08_to_07']:
        src, dst = direction.split('_to_')
        data = np.load(OUT / 'assets' / (direction + '_agent.npz'), allow_pickle=False)
        assert set(data.files) == {'train_source', 'train_target', 'validation_source', 'validation_target',
                                  'calibration_source', 'calibration_target', 'query_4', 'query_12', 'query_80'}
        for sub, role in [(src, 'source'), (dst, 'target')]:
            np.testing.assert_array_equal(data['train_' + role], native[sub + '_training'][:384])
            np.testing.assert_array_equal(data['validation_' + role], native[sub + '_training'][384:512])
            np.testing.assert_array_equal(data['calibration_' + role], native[sub + '_test'][:24])
        order = np.argsort(np.random.default_rng(611100).random((24, 80)), axis=1)
        for r in REGIMES:
            np.testing.assert_array_equal(data['query_' + str(r)], native[src + '_test'][72:96][np.arange(24)[:, None], order[:, :r]])
        truth = np.load(OUT / 'assets' / (direction + '_final_targets.npy'), allow_pickle=False)
        np.testing.assert_array_equal(truth, native[dst + '_test'][72:96].mean(1))
        scale = float(data['train_target'].mean(1).std())
        scales[direction] = scale
        datasets[direction] = (data, truth, scale, data['train_target'].mean((0, 1)))
    outputs = {r['cell_id']: r for r in analysis['outputs']}
    verified = 0
    for r in runs:
        ex, result = r['execution'], outputs[r['cell_id']]
        assert ex['execution_valid'] == result['execution_valid'] and r['status'] == result['status']
        if not ex['execution_valid']:
            continue
        path = OUT / ex['prediction_file']
        assert sha(path) == ex['prediction_sha256']
        program = OUT / 'programs' / (r['cell_id'].replace(':', '_') + '.py')
        assert program.read_text() == r['code']
        saved = np.load(path, allow_pickle=False)
        assert set(saved.files) == {phase + '_' + str(k) for phase in ['public', 'final'] for k in REGIMES}
        data, truth, scale, template = datasets[r['direction']]
        for k in REGIMES:
            for phase, target in [('public', data['calibration_target'].mean(1)), ('final', truth)]:
                pred = saved[phase + '_' + str(k)]
                assert pred.shape == (24, 17, 100) and np.isfinite(pred).all()
                m = metric(pred, target, scale, template)
                record = ex['public'][str(k)] if phase == 'public' else result['regimes'][str(k)]
                for field, value in record.items():
                    close(value, m[field])
                verified += 1
        close(result['aggregate_normalized_rmse'], np.mean([m['normalized_rmse'] for m in result['regimes'].values()]))
        close(ex['public_aggregate'], np.mean([m['normalized_rmse'] for m in ex['public'].values()]))
    for path, expected in refs['prediction_files'].items():
        assert sha(OUT / path) == expected
        direction = next(d for d in datasets if d in path)
        data, truth, scale, template = datasets[direction]
        saved = np.load(OUT / path, allow_pickle=False)
        record = analysis['references'][path]
        for k in REGIMES:
            m = metric(saved['final_' + str(k)], truth, scale, template)
            for field, value in record['regimes'][str(k)].items():
                close(value, m[field])
            verified += 1
        close(record['aggregate_normalized_rmse'], np.mean([m['normalized_rmse'] for m in record['regimes'].values()]))
    for direction, selection in refs['choices'].items():
        scores = refs['candidate_scores'][direction]
        names = list(scores)
        raw_choice = min(names, key=lambda n: (scores[n]['validation_normalized_mse'], names.index(n)))
        data, _, scale, template = datasets[direction]
        unconditional = np.load(OUT / 'predictions' / ('reference_' + direction + '_unconditional_source.npz'), allow_pickle=False)
        blended = np.load(OUT / 'predictions' / ('reference_' + direction + '_matched_shrinkage.npz'), allow_pickle=False)
        for k in REGIMES:
            choice = min(names, key=lambda n: (scores[n]['calibration'][str(k)], names.index(n)))
            assert selection['hard_choices'][str(k)] == {'template': 'template', 'unconditional_source': 'centered_full__10000',
                'source_condition': 'centered_full__10000' if k >= 11 else 'template',
                'raw_validation': raw_choice, 'matched_calibration': choice}
            d = unconditional['public_' + str(k)] - template
            e = data['calibration_target'].mean(1) - template
            w = float(np.clip(np.sum(d * e) / np.sum(d * d), 0, 1))
            close(w, selection['shrinkage_weights'][str(k)])
            for phase in ['public', 'final']:
                np.testing.assert_allclose(blended[phase + '_' + str(k)], template + w * (unconditional[phase + '_' + str(k)] - template),
                                           rtol=1e-10, atol=1e-11)
    intervals = []
    for c in analysis['contrasts']:
        terms = [('ID', 1), ('I', -1), ('D', -1), ('B', 1)] if c['contrast'] == 'ID-I-D+B' else \
            [(c['contrast'].split('-')[0], 1), (c['contrast'].split('-')[1], -1)]
        selected = [(outputs['revision:' + c['direction'] + ':0:' + arm], sign) for arm, sign in terms]
        complete = all(r['execution_valid'] for r, _ in selected)
        assert c['complete'] == complete
        assert c['delivery_delta'] == sum(sign * int(r['execution_valid']) for r, sign in selected)
        if not complete:
            assert c['aggregate_delta'] is None and c['regime_deltas'] is None
            continue
        close(c['aggregate_delta'], sum(sign * r['aggregate_normalized_rmse'] for r, sign in selected))
        for k in REGIMES:
            close(c['regime_deltas'][str(k)], sum(sign * r['regimes'][str(k)]['normalized_rmse'] for r, sign in selected))
        if c['contrast'] not in ['ID-N', 'I-B', 'D-B']:
            continue
        idx = np.random.default_rng(611101).integers(0, 24, (2000, 24))
        samples = []
        for k in REGIMES:
            samples.append(sum(sign * np.sqrt(np.asarray(r['regimes'][str(k)]['per_stimulus_mse'])[idx].mean(1))
                               / scales[c['direction']] for r, sign in selected))
        intervals.append({'direction': c['direction'], 'contrast': c['contrast'], 'aggregate_delta': c['aggregate_delta'],
                          'conditional_95_interval': np.quantile(np.mean(samples, axis=0), [.025, .975]).tolist()})
    assert analysis['calls'] == completion['requests'] == len(runs)
    assert analysis['valid_programs'] == sum(r['execution_valid'] for r in outputs.values())
    assert analysis['prompt_tokens'] == sum((r.get('usage') or {}).get('prompt_tokens', 0) for r in runs)
    assert analysis['completion_tokens'] == sum((r.get('usage') or {}).get('completion_tokens', 0) for r in runs)
    reference_intervals = []
    for direction in datasets:
        for a, b in [('source_condition', 'template'), ('matched_shrinkage', 'source_condition'),
                     ('matched_shrinkage', 'template'), ('matched_shrinkage', 'unconditional_source')]:
            left, right = [analysis['references']['predictions/reference_' + direction + '_' + policy + '.npz']
                           for policy in [a, b]]
            idx = np.random.default_rng(611101).integers(0, 24, (2000, 24))
            samples, regimes = [], {}
            for k in REGIMES:
                am = np.asarray(left['regimes'][str(k)]['per_stimulus_mse'])
                bm = np.asarray(right['regimes'][str(k)]['per_stimulus_mse'])
                diff = (np.sqrt(am[idx].mean(1)) - np.sqrt(bm[idx].mean(1))) / scales[direction]
                samples.append(diff)
                regimes[str(k)] = {'delta': left['regimes'][str(k)]['normalized_rmse'] - right['regimes'][str(k)]['normalized_rmse'],
                                   'conditional_95_interval': np.quantile(diff, [.025, .975]).tolist()}
            reference_intervals.append({'direction': direction, 'contrast': a + '-' + b,
                'aggregate_delta': left['aggregate_normalized_rmse'] - right['aggregate_normalized_rmse'],
                'conditional_95_interval': np.quantile(np.mean(samples, axis=0), [.025, .975]).tolist(), 'regimes': regimes})
    result = {'passed': True, 'requests': len(runs), 'prefixes_verified': 4, 'shared_revision_blocks': len(manifests) - 1 and 2,
        'scored_prediction_sets': verified, 'final_targets_absent_from_worker_inputs': True, 'refits': 0, 'llm_calls': 0,
        'audit_script_sha256': sha(Path(__file__)), 'source_analysis_sha256': sha(OUT / 'analysis.json'),
        'limits': 'No independent program reexecution or map refits. Stimulus bootstrap omits subject/calibration uncertainty.'}
    (OUT / 'independent_audit.json').write_text(json.dumps(result, indent=2) + '\n')
    (OUT / 'conditional_bootstrap.json').write_text(json.dumps({'seed': 611101, 'resamples': 2000,
        'agent_contrasts': intervals, 'reference_contrasts': reference_intervals,
        'reference_analysis_status': 'Post-scoring descriptive intervals for all four retained reference comparisons; not independent-task inference.'}, indent=2) + '\n')
    print(json.dumps(result))


if __name__ == '__main__':
    with threadpool_limits(limits=1):
        main()
