#!/usr/bin/env python3
"""Reconstruct EEG development endpoints and frozen choices without fitting."""

import hashlib
import json
from pathlib import Path
import struct
import zlib

import numpy as np
from scipy.stats import spearmanr
from threadpoolctl import threadpool_limits


REPO = Path(__file__).resolve().parents[2]
OUT = REPO / 'paper/analysis/results/prior_eeg_admission_raw'
CACHE = REPO.parent / '.cache/egab-prior-eeg-source'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def corr(a, b):
    if a.std() < 1e-12 or b.std() < 1e-12:
        return None
    return float(np.corrcoef(a.ravel(), b.ravel())[0, 1])


def equal_number(a, b):
    if a is None or b is None:
        assert a is None and b is None
    else:
        np.testing.assert_allclose(a, b, rtol=1e-10, atol=1e-11)


def main():
    manifest = json.loads((OUT / 'manifest.json').read_text())
    selection = json.loads((OUT / 'selection.json').read_text())
    analysis = json.loads((OUT / 'analysis.json').read_text())
    diagnostic = json.loads((OUT / 'repetition_diagnostic.json').read_text())
    for p, expected in manifest['protocol_sources'].items():
        assert digest(REPO / p) == expected
    assert digest(OUT / 'arrays.npz') == manifest['arrays_sha256']
    assert digest(OUT / 'predictions.npz') == selection['predictions_sha256']
    assert digest(OUT / 'manifest.json') == analysis['manifest_sha256']
    assert digest(OUT / 'selection.json') == analysis['selection_sha256']
    assert manifest['frozen_at'] <= selection['frozen_at'] <= analysis['completed_at']
    for p, expected in diagnostic['source_hashes'].items():
        assert digest(REPO / p) == expected
    for p, expected in diagnostic['input_hashes'].items():
        assert digest(OUT / p) == expected
    for p, provenance in diagnostic['evidence'].items():
        assert digest(OUT / p) == provenance['sha256']
    arrays = np.load(OUT / 'arrays.npz', allow_pickle=False)
    predictions = np.load(OUT / 'predictions.npz', allow_pickle=False)
    for key, prov in manifest['prefix_provenance'].items():
        blob = (CACHE / prov['path']).read_bytes()
        assert hashlib.sha256(blob).hexdigest() == prov['sha256']
        h = struct.unpack_from('<4s5H3I2H', blob)
        raw = zlib.decompressobj(-15).decompress(blob[30 + h[-2] + h[-1]:])
        assert hashlib.sha256(raw[:prov['raw_offset']]).hexdigest() == prov['prefix_header_sha256']
        expected = np.frombuffer(raw, dtype='<f8', offset=prov['raw_offset'], count=arrays[key].size)
        assert np.array_equal(expected.reshape(arrays[key].shape), arrays[key])
        assert np.isfinite(arrays[key]).all()
    tr, val, test = [set(manifest[k]) for k in
                     ['training_indices', 'validation_indices', 'exploratory_holdout_indices']]
    assert (len(tr), len(val), len(test)) == (384, 128, 128)
    assert not tr & val and not tr & test and not val & test
    assert tr | val | test == set(range(640))
    assert manifest['high_repeat_test_indices'] == list(range(24))
    records = {(r['direction'], r['kind'], r['query']): r for r in analysis['records'] if 'query' in r}
    assert len(records) == len(predictions.files) == 72
    for key in predictions.files:
        direction, kind, query = key.split('__')
        dst = direction[-2:]
        train = arrays[dst + '_training'].mean(1).reshape(640, -1)
        template = train[:384].mean(0)
        scale = float(train[:384].std())
        y = train[384:512] if query == 'validation' else train[512:640] if query == 'exploratory' else arrays[dst + '_test'].mean(1).reshape(24, -1)
        p = predictions[key]
        assert p.shape == y.shape and np.isfinite(p).all()
        r = records[direction, kind, query]
        mse = np.mean((p - y) ** 2, axis=1)
        equal_number(r['normalized_rmse'], float(np.sqrt(mse.mean()) / scale))
        equal_number(r['rmse'], float(np.sqrt(mse.mean())))
        equal_number(r['mae'], float(np.mean(np.abs(p - y))))
        equal_number(r['pearson'], corr(p, y))
        equal_number(r['residual_pearson'], corr(p - template, y - template))
        equal_number(r['spearman'], None if p.std() < 1e-12 else float(spearmanr(p.ravel(), y.ravel()).statistic))
        np.testing.assert_allclose(mse, r['per_stimulus_mse'], rtol=1e-10, atol=1e-11)
        if kind.endswith('_query_permuted'):
            base = kind.removesuffix('_query_permuted')
            order = np.random.default_rng(611072).permutation(len(p))
            np.testing.assert_allclose(p, predictions[direction + '__' + base + '__' + query][order],
                                       rtol=1e-10, atol=1e-10)
        if kind == 'template':
            np.testing.assert_array_equal(p, np.broadcast_to(template, y.shape))
    for direction, decision in selection['decisions'].items():
        for kind in ['channel', 'full', 'centered_full']:
            rows = [r for r in analysis['records'] if r['direction'] == direction
                    and r['kind'] == kind and 'alpha' in r]
            assert len(rows) == 3
            best = min(rows, key=lambda r: (r['validation']['normalized_rmse'], r['alpha']))
            assert decision['chosen'][kind]['alpha'] == best['alpha']
            equal_number(decision['chosen'][kind]['validation_normalized_rmse'],
                         records[direction, kind, 'validation']['normalized_rmse'])
        winner = min(decision['chosen'], key=lambda k: decision['chosen'][k]['validation_normalized_rmse'])
        assert decision['validation_selector'] == winner
        for query in ['validation', 'exploratory', 'high_repeat']:
            np.testing.assert_array_equal(predictions[direction + '__validation_selector__' + query],
                                          predictions[direction + '__' + winner + '__' + query])
    for c in analysis['contrasts']:
        a = np.array(records[c['direction'], c['kind'], c['query']]['per_stimulus_mse'])
        b = np.array(records[c['direction'], c['control'], c['query']]['per_stimulus_mse'])
        scale = selection['decisions'][c['direction']]['target_train_scale']
        equal_number(c['normalized_rmse_difference'], (np.sqrt(a.mean()) - np.sqrt(b.mean())) / scale)
        idx = np.random.default_rng(611073).integers(0, len(a), (2000, len(a)))
        bootstrap = (np.sqrt(a[idx].mean(1)) - np.sqrt(b[idx].mean(1))) / scale
        np.testing.assert_allclose(np.quantile(bootstrap, [.025, .975]), c['bootstrap_95_interval'],
                                   rtol=1e-10, atol=1e-11)
    maximum_mc_z = 0.
    for curve in diagnostic['curves']:
        base = records[curve['direction'], curve['kind'], 'high_repeat']['normalized_rmse'] ** 2
        equal_number(base, curve['full_normalized_mse'])
        for row in curve['curve']:
            expected = base + (1/row['repetitions'] - 1/80) * curve['normalized_prediction_variance']
            equal_number(row['expected_normalized_mse'], expected)
            equal_number(row['root_expected_normalized_mse'], float(np.sqrt(expected)))
        equal_number(curve['exact_single_trial_mse'], curve['curve'][0]['expected_normalized_mse'])
        for check in curve['monte_carlo_checks']:
            z = abs(check['monte_carlo_mean_mse'] - check['exact_expected_mse']) / check['monte_carlo_standard_error']
            maximum_mc_z = max(maximum_mc_z, z)
            assert z < 5, 'Monte Carlo contradicts finite-population expected MSE.'
    result = dict(passed=True, prefix_arrays_verified=4, predictions_scored=72,
                  validation_candidate_records=18, bootstrap_contrasts=36, fixed_model_noise_curves=6,
                  maximum_monte_carlo_z=maximum_mc_z, refits=0, llm_requests=0,
                  checked='Bytes, saved endpoints, alpha choices, permutations, selector, intervals and noise-curve identities.',
                  limits='Does not establish full-archive integrity, independently validate every fit, or prove prior efficacy.',
                  audit_script_sha256=digest(Path(__file__)),
                  result_hashes={p: digest(OUT / p) for p in ['manifest.json', 'selection.json', 'analysis.json', 'repetition_diagnostic.json']})
    (OUT / 'endpoint_audit.json').write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps(result))


if __name__ == '__main__':
    with threadpool_limits(limits=1):
        main()
