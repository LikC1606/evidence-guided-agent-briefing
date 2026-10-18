#!/usr/bin/env python3
"""Reconstruct saved EEG transfer decisions/endpoints without fitting or API calls."""

import hashlib
import json
import math
from pathlib import Path
import struct
import zlib

import numpy as np
from scipy.stats import spearmanr
from threadpoolctl import threadpool_limits


REPO = Path(__file__).resolve().parents[2]
OUT = REPO / 'paper/analysis/results/prior_eeg_condition_transfer_raw'
CACHE = REPO.parent / '.cache/egab-prior-eeg-source'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def close(a, b):
    if a is None or b is None:
        assert a is None and b is None
    else:
        np.testing.assert_allclose(a, b, rtol=1e-10, atol=1e-11)


def correlation(a, b):
    return None if a.std() < 1e-12 else float(np.corrcoef(a.ravel(), b.ravel())[0, 1])


def main():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    selection = json.loads((OUT / 'selection.json').read_text())
    analysis = json.loads((OUT / 'analysis.json').read_text())
    for p, h in manifest['source_hashes'].items():
        assert sha(REPO / p) == h
    for p, h in manifest['source_snapshots'].items():
        assert sha(OUT / p) == h
    assert selection['manifest_sha256'] == analysis['manifest_sha256'] == sha(OUT / 'manifest.json')
    assert analysis['selection_sha256'] == sha(OUT / 'selection.json')
    assert manifest['arrays_sha256'] == sha(OUT / 'arrays.npz')
    assert selection['predictions_sha256'] == sha(OUT / 'predictions.npz')
    assert manifest['frozen_at'] <= selection['frozen_at'] <= analysis['completed_at']
    diagnostic = json.loads((OUT / 'source_repetition_diagnostic.json').read_text())
    threshold = math.ceil(max(c['template_crossing_repetition_count'] for c in diagnostic['curves']
                             if c['kind'] == 'centered_full'))
    assert manifest['source_threshold'] == threshold == 11
    assert manifest['query_indices'] == list(range(24, 48))
    assert not set(manifest['query_indices']) & set(manifest['source_query_indices'])
    data = np.load(OUT / 'arrays.npz', allow_pickle=False)
    predictions = np.load(OUT / 'predictions.npz', allow_pickle=False)
    assert len(predictions.files) == 104
    for key, prov in manifest['prefix_provenance'].items():
        blob = (CACHE / prov['file']).read_bytes()
        assert hashlib.sha256(blob).hexdigest() == prov['sha256']
        h = struct.unpack_from('<4s5H3I2H', blob)
        assert h[0] == b'PK\x03\x04' and h[3] == 8
        raw = zlib.decompressobj(-15).decompress(blob[30 + h[-2] + h[-1]:])
        native = prov['native_preamble']
        assert hashlib.sha256(raw[:native['raw_offset']]).hexdigest() == native['prefix_header_sha256']
        count = 640 if key.endswith('training') else 48
        shape = (count,) + tuple(native['native_shape'][1:])
        arr = np.frombuffer(raw, dtype='<f8', offset=native['raw_offset'], count=int(np.prod(shape))).reshape(shape)
        expected = arr if key.endswith('training') else arr[24:48]
        np.testing.assert_array_equal(expected, data[key])
    tr, va, low = [set(manifest[k]) for k in ['training_indices', 'validation_indices', 'low_repeat_holdout_indices']]
    assert len(tr) == 384 and len(va) == len(low) == 128
    assert not tr & va and not tr & low and not va & low and tr | va | low == set(range(640))
    records = {(r['direction'], r['candidate'], r['repetitions']): r for r in analysis['endpoints'] if 'policy' not in r}
    assert len(records) == 84
    for direction, decision in selection['decisions'].items():
        src, dst = direction.split('_to_')
        train = data[dst + '_training'].mean(1).reshape(640, 1700)
        scale = float(train[:384].std())
        template = train[:384].mean(0)
        close(decision['target_train_scale'], scale)
        source_trial_var = np.mean(data[dst + '_training'][384:512].reshape(128, 4, 1700).var(axis=1, ddof=1)) / scale ** 2
        close(decision['normalized_target_trial_variance'], source_trial_var)
        candidates = list(decision['candidate_scores'])
        assert len(candidates) == 10
        for candidate in candidates:
            scores = decision['candidate_scores'][candidate]
            vp = predictions[direction + '::' + candidate + '::validation']
            mse = np.mean((vp - train[384:512]) ** 2) / scale ** 2
            close(scores['validation_normalized_mse'], float(mse))
            variance = scores['normalized_mapped_source_trial_variance']
            assert variance >= 0
            for r in [4, 80]:
                close(scores['adjusted_normalized_mse'][str(r)], float(mse + (1/r - 1/4) * variance))
        for r in [4, 80]:
            chosen = decision['policy_choices'][str(r)]
            raw = min(candidates, key=lambda name: (decision['candidate_scores'][name]['validation_normalized_mse'], candidates.index(name)))
            adjusted = min(candidates, key=lambda name: (decision['candidate_scores'][name]['adjusted_normalized_mse'][str(r)], candidates.index(name)))
            assert chosen['raw_validation'] == raw
            assert chosen['adjusted_validation'] == adjusted
            assert chosen['unconditional_source'] == manifest['source_candidate']
            assert chosen['source_condition'] == (manifest['source_candidate'] if r >= threshold else 'template')
        query = data[dst + '_test'].mean(1).reshape(24, 1700)
        for candidate in candidates + ['source_query_permuted']:
            mean = predictions[direction + '::' + candidate + '::high_mean']
            variance = predictions[direction + '::' + candidate + '::high_variance']
            assert np.isfinite(mean).all() and np.isfinite(variance).all() and np.all(variance >= 0)
            if candidate == 'source_query_permuted':
                idx = np.random.default_rng(611085).permutation(24)
                for suffix in ['high_mean', 'high_variance']:
                    np.testing.assert_array_equal(predictions[direction + '::' + candidate + '::' + suffix],
                                                  predictions[direction + '::' + manifest['source_candidate'] + '::' + suffix][idx])
            if candidate == 'template':
                np.testing.assert_array_equal(mean, np.broadcast_to(template, mean.shape))
                assert np.all(variance == 0)
            per_mse = np.mean((mean - query) ** 2, axis=1) / scale ** 2
            per_var = variance.mean(1) / scale ** 2
            for r in [4, 80]:
                expected = per_mse + (1/r - 1/80) * per_var
                row = records[direction, candidate, r]
                close(row['root_expected_normalized_mse'], float(np.sqrt(expected.mean())))
                close(row['mean_single_trial_prediction_variance'], float(per_var.mean()))
                np.testing.assert_allclose(row['per_stimulus_expected_normalized_mse'], expected,
                                           rtol=1e-10, atol=1e-11)
            groups = [(80, mean, query)]
            if candidate != 'source_query_permuted':
                groups += [('fixed_four_subset', predictions[direction + '::' + candidate + '::fixed_four'], query),
                           ('low_repeat_holdout', predictions[direction + '::' + candidate + '::low_holdout'], train[512:640])]
            for r, pred, truth in groups:
                row = records[direction, candidate, r]
                if r == 80:
                    row = row['ordinary_prediction_metrics']
                close(row['normalized_rmse'], float(np.sqrt(np.mean((pred - truth) ** 2)) / scale))
                close(row['rmse'], float(np.sqrt(np.mean((pred - truth) ** 2))))
                close(row['mae'], float(np.mean(np.abs(pred - truth))))
                close(row['pearson'], correlation(pred, truth))
                close(row['residual_pearson'], correlation(pred - template, truth - template))
                close(row['spearman'], None if pred.std() < 1e-12 else float(spearmanr(pred.ravel(), truth.ravel()).statistic))
    policies = [r for r in analysis['endpoints'] if 'policy' in r]
    assert len(policies) == 16
    policy_by_key = {(r['direction'], r['policy'], r['repetitions']): r for r in policies}
    for row in policies:
        selected = selection['decisions'][row['direction']]['policy_choices'][str(row['repetitions'])][row['policy']]
        assert row['candidate'] == selected
        reference = records[row['direction'], selected, row['repetitions']]
        close(row['root_expected_normalized_mse'], reference['root_expected_normalized_mse'])
        np.testing.assert_array_equal(row['per_stimulus_expected_normalized_mse'], reference['per_stimulus_expected_normalized_mse'])
    assert len(analysis['contrasts']) == 12
    for c in analysis['contrasts']:
        a = np.array(policy_by_key[c['direction'], c['policy'], c['repetitions']]['per_stimulus_expected_normalized_mse'])
        b = np.array(policy_by_key[c['direction'], c['control'], c['repetitions']]['per_stimulus_expected_normalized_mse'])
        close(c['difference'], float(np.sqrt(a.mean()) - np.sqrt(b.mean())))
        indices = np.random.default_rng(611086).integers(0, len(a), (2000, len(a)))
        delta = np.sqrt(a[indices].mean(1)) - np.sqrt(b[indices].mean(1))
        np.testing.assert_allclose(c['bootstrap_95_interval'], np.quantile(delta, [.025, .975]),
                                   rtol=1e-10, atol=1e-11)
    result = dict(passed=True, prefix_arrays=4, prediction_statistics=104, candidate_endpoint_records=84,
        policy_endpoint_records=16, validation_candidates=20, contrasts=12, refits=0, llm_requests=0,
        result_hashes={p: sha(OUT / p) for p in ['manifest.json', 'selection.json', 'analysis.json', 'arrays.npz', 'predictions.npz']},
        audit_script_sha256=sha(Path(__file__)),
        limits='Saved prediction variance is not independently refit; partial archive integrity and modeling assumptions remain.')
    (OUT / 'endpoint_audit.json').write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps(result))


if __name__ == '__main__':
    with threadpool_limits(limits=1):
        main()
