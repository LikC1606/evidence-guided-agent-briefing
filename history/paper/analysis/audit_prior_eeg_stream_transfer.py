"""Independent streamed-cohort ledger, prefix, intervention and endpoint checks."""

import hashlib
import json
from pathlib import Path
import struct
import zlib

import numpy as np
from threadpoolctl import threadpool_limits

from audit_prior_eeg_operational_transfer import metric, close


REPO = Path(__file__).resolve().parents[2]
OUT = REPO / 'paper/analysis/results/prior_eeg_stream_transfer_raw'
CACHE = REPO.parent / '.cache/egab-prior-eeg-source'
REGIMES = (4, 12, 80)
DIRECTIONS = ('09_to_10', '10_to_09')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def phash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def load(name):
    return json.loads((OUT / name).read_text())


def rows(name):
    return [json.loads(line) for line in (OUT / name).read_text().splitlines()]


def main():
    initial, refs, analysis = [load(n + '.json') for n in ['initial_manifest', 'reference_manifest', 'analysis']]
    for p, h in initial['source_hashes'].items():
        assert sha(Path(p)) == h
    for p, h in initial['asset_hashes'].items():
        assert sha(OUT / p) == h
    assert refs['source_hashes'] == initial['source_hashes']
    assert load('completion_audit.json')['analysis_sha256'] == sha(OUT / 'analysis.json')
    assert load('completion_audit.json')['runs_sha256'] == sha(OUT / 'runs.jsonl')
    starts, runs = rows('started.jsonl'), rows('runs.jsonl')
    ids = {r['cell_id'] for r in runs}
    assert len(ids) == len(starts) == len(runs) and ids == {r['cell_id'] for r in starts}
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
    for row in starts + runs:
        payload = cells[row['cell_id']]['payload']
        assert row['payload_sha256'] == cells[row['cell_id']]['payload_sha256'] == phash(payload)
        assert payload['stream'] and payload['stream_options'] == {'include_usage': True}
        assert payload['model'] == 'deepseek-flash' and payload['max_tokens'] == 32768
    byid = {r['cell_id']: r for r in runs}
    if len(manifests) == 2:
        for direction in DIRECTIONS:
            parent = byid['initial:' + direction + ':0']
            feedback = {k: v for k, v in parent['execution'].items() if k in ['execution_valid', 'error', 'public', 'public_aggregate']}
            for arm in ['N', 'B', 'I', 'D', 'ID']:
                cell = cells['revision:' + direction + ':0:' + arm]
                assert cell['parent_program_sha256'] == hashlib.sha256((parent['code'] or '').encode()).hexdigest()
                assert cell['public_feedback_sha256'] == phash(feedback)
                expected = (initial['context'] + '\nCurrent candidate:\n' + (parent['code'] or '(No complete initial program.)')
                    + '\nPublic feedback:\n' + json.dumps(feedback) + '\nOptional material:\n' + initial['materials'][arm]
                    + '\nReturn the full revised program. Actual revisions are evaluated, including regressions.')
                assert cell['payload']['messages'] == [{'role': 'system', 'content': initial['system']}, {'role': 'user', 'content': expected}]
                assert revision['frozen_at'] < next(s['started_at'] for s in starts if s['cell_id'] == cell['cell_id'])
    materials = initial['materials']
    assert materials['ID'] == materials['I'] + '\n' + materials['D'][len(materials['B']) + 1:]
    native = {}
    for key, provenance in initial['prefix_provenance'].items():
        blob = (CACHE / provenance['path']).read_bytes()
        assert hashlib.sha256(blob).hexdigest() == provenance['sha256']
        assert sha(CACHE / provenance['tail_path']) == provenance['tail_sha256']
        h = struct.unpack_from('<4s5H3I2H', blob)
        assert h[0] == b'PK\x03\x04' and h[3] == 8
        raw = zlib.decompressobj(-15).decompress(blob[30 + h[-2] + h[-1]:])
        preamble = provenance['numeric_preamble']
        offset = preamble['raw_offset']
        assert hashlib.sha256(raw[:offset]).hexdigest() == preamble['prefix_header_sha256']
        n = 512 if key.endswith('training') else 96
        shape = (n,) + tuple(preamble['native_shape'][1:])
        native[key] = np.frombuffer(raw, dtype='<f8', offset=offset, count=int(np.prod(shape))).reshape(shape).copy()
    datasets = {}
    for direction in DIRECTIONS:
        src, dst = direction.split('_to_')
        data = np.load(OUT / 'assets' / (direction + '_agent.npz'), allow_pickle=False)
        assert set(data.files) == {'train_source', 'train_target', 'validation_source', 'validation_target',
                                  'calibration_source', 'calibration_target', 'query_4', 'query_12', 'query_80'}
        for sub, role in [(src, 'source'), (dst, 'target')]:
            np.testing.assert_array_equal(data['train_' + role], native[sub + '_training'][:384])
            np.testing.assert_array_equal(data['validation_' + role], native[sub + '_training'][384:512])
            np.testing.assert_array_equal(data['calibration_' + role], native[sub + '_test'][:24])
        order = np.argsort(np.random.default_rng(611100).random((24, 80)), axis=1)
        for k in REGIMES:
            np.testing.assert_array_equal(data['query_' + str(k)], native[src + '_test'][72:96][np.arange(24)[:, None], order[:, :k]])
        truth = np.load(OUT / 'assets' / (direction + '_final_targets.npy'), allow_pickle=False)
        np.testing.assert_array_equal(truth, native[dst + '_test'][72:96].mean(1))
        datasets[direction] = (data, truth, float(data['train_target'].mean(1).std()), data['train_target'].mean((0, 1)))
    assert initial['final_indices'] == list(range(72, 96))
    assert not set(initial['final_indices']) & set(initial['calibration_indices'])
    outputs = {r['cell_id']: r for r in analysis['outputs']}
    verified, streams = 0, []
    for row in runs:
        events = row['stream_events']
        assert all(a['at_seconds'] <= b['at_seconds'] for a, b in zip(events, events[1:]))
        chunks, reasoning = [], []
        usage = {}
        finish = None
        for event in events:
            body = event.get('body', {})
            if body.get('usage'):
                usage = body['usage']
            for c in body.get('choices') or []:
                chunks.append((c.get('delta') or {}).get('content') or '')
                reasoning.append((c.get('delta') or {}).get('reasoning_content') or (c.get('delta') or {}).get('reasoning') or '')
                finish = c.get('finish_reason') or finish
        assert ''.join(chunks) == row['text'] and usage == row['usage'] and finish == row['finish_reason']
        assert ''.join(reasoning) == row['body']['choices'][0]['message']['reasoning_content']
        if row['status'] == 'response':
            assert row['terminal_done'] and events[-1]['terminal'] == '[DONE]'
        streams.append({'cell_id': row['cell_id'], 'status': row['status'], 'terminal_done': row['terminal_done'],
                        'seconds': row['elapsed_seconds'], 'events': len(events)})
        result, ex = outputs[row['cell_id']], row['execution']
        assert result['execution_valid'] == ex['execution_valid']
        if not ex['execution_valid']:
            continue
        path = OUT / ex['prediction_file']
        assert sha(path) == ex['prediction_sha256']
        assert (OUT / 'programs' / (row['cell_id'].replace(':', '_') + '.py')).read_text() == row['code']
        saved = np.load(path, allow_pickle=False)
        data, truth, scale, template = datasets[row['direction']]
        for k in REGIMES:
            for phase, target in [('public', data['calibration_target'].mean(1)), ('final', truth)]:
                m = metric(saved[phase + '_' + str(k)], target, scale, template)
                record = ex['public'][str(k)] if phase == 'public' else result['regimes'][str(k)]
                for field, value in record.items():
                    close(value, m[field])
                verified += 1
        close(result['aggregate_normalized_rmse'], np.mean([m['normalized_rmse'] for m in result['regimes'].values()]))
    for path, h in refs['prediction_files'].items():
        assert sha(OUT / path) == h
        direction = next(d for d in DIRECTIONS if d in path)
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
        raw = min(names, key=lambda n: (scores[n]['validation_normalized_mse'], names.index(n)))
        data, _, _, template = datasets[direction]
        source = np.load(OUT / 'predictions' / ('reference_' + direction + '_unconditional_source.npz'), allow_pickle=False)
        blend = np.load(OUT / 'predictions' / ('reference_' + direction + '_matched_shrinkage.npz'), allow_pickle=False)
        for k in REGIMES:
            best = min(names, key=lambda n: (scores[n]['calibration'][str(k)], names.index(n)))
            assert selection['hard_choices'][str(k)] == {'template': 'template', 'unconditional_source': 'centered_full__10000',
                'source_condition': 'centered_full__10000' if k >= 11 else 'template', 'raw_validation': raw, 'matched_calibration': best}
            d, e = source['public_' + str(k)] - template, data['calibration_target'].mean(1) - template
            weight = float(np.clip(np.sum(d * e) / np.sum(d * d), 0, 1))
            close(weight, selection['shrinkage_weights'][str(k)])
            for phase in ['public', 'final']:
                np.testing.assert_allclose(blend[phase + '_' + str(k)], template + weight * (source[phase + '_' + str(k)] - template),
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
            assert c['aggregate_delta'] is None
            continue
        close(c['aggregate_delta'], sum(sign * r['aggregate_normalized_rmse'] for r, sign in selected))
        samples = []
        idx = np.random.default_rng(611101).integers(0, 24, (2000, 24))
        for k in REGIMES:
            close(c['regime_deltas'][str(k)], sum(sign * r['regimes'][str(k)]['normalized_rmse'] for r, sign in selected))
            samples.append(sum(sign * np.sqrt(np.asarray(r['regimes'][str(k)]['per_stimulus_mse'])[idx].mean(1))
                               / datasets[c['direction']][2] for r, sign in selected))
        intervals.append({'direction': c['direction'], 'contrast': c['contrast'], 'aggregate_delta': c['aggregate_delta'],
                          'conditional_95_interval': np.quantile(np.mean(samples, axis=0), [.025, .975]).tolist()})
    assert analysis['calls'] == len(runs) and analysis['valid_programs'] == sum(r['execution_valid'] for r in outputs.values())
    assert analysis['prompt_tokens'] == sum((r.get('usage') or {}).get('prompt_tokens', 0) for r in runs)
    assert analysis['completion_tokens'] == sum((r.get('usage') or {}).get('completion_tokens', 0) for r in runs)
    result = {'passed': True, 'requests': len(runs), 'prefixes_verified': 4, 'scored_prediction_sets': verified,
        'streams': streams, 'final_targets_absent_from_worker_inputs': True, 'refits': 0, 'llm_calls': 0,
        'audit_script_sha256': sha(Path(__file__)), 'metric_source_sha256': sha(REPO / 'paper/analysis/audit_prior_eeg_operational_transfer.py'),
        'source_analysis_sha256': sha(OUT / 'analysis.json'),
        'limits': 'No independent program reexecution/map refits; stimulus intervals omit subject/calibration uncertainty.'}
    (OUT / 'independent_audit.json').write_text(json.dumps(result, indent=2) + '\n')
    (OUT / 'conditional_bootstrap.json').write_text(json.dumps({'seed': 611101, 'resamples': 2000, 'contrasts': intervals}, indent=2) + '\n')
    print(json.dumps({k: v for k, v in result.items() if k != 'streams'}))


if __name__ == '__main__':
    with threadpool_limits(limits=1):
        main()
