"""Exploratory implementation/decision diagnostic; no LLM calls or new cohort."""

import hashlib
import json
from pathlib import Path
import time

import numpy as np
from threadpoolctl import threadpool_limits


REPO = Path(__file__).resolve().parents[2]
SOURCE = REPO / 'paper/analysis/results/prior_eeg_agent_calibration_raw'
OUT = REPO / 'paper/analysis/results/prior_eeg_implementation_diagnostic_raw'
REGIMES = (4, 12, 80)
VARIANTS = {
    'averaged_standardized': ('average', True),
    'averaged_native': ('average', False),
    'trials_standardized': ('trials', True),
    'trials_native': ('trials', False),
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def summaries(prediction, truth, scale):
    mse = np.mean((prediction - truth) ** 2, axis=(1, 2))
    return {'normalized_rmse': float(np.sqrt(mse.mean()) / scale),
            'per_stimulus_mse': mse.tolist()}


def contrast(a, b, scale):
    am, bm = np.asarray(a['per_stimulus_mse']), np.asarray(b['per_stimulus_mse'])
    indices = np.random.default_rng(611098).integers(0, len(am), (2000, len(am)))
    samples = (np.sqrt(am[indices].mean(1)) - np.sqrt(bm[indices].mean(1))) / scale
    return {'delta': a['normalized_rmse'] - b['normalized_rmse'],
            'conditional_95_interval': np.quantile(samples, [.025, .975]).tolist()}


def main():
    assert not OUT.exists(), 'Keep completed diagnostic artifacts immutable.'
    initial = json.loads((SOURCE / 'initial_manifest.json').read_text())
    audit = json.loads((SOURCE / 'independent_audit.json').read_text())
    assert audit['passed'] and audit['requests'] == 20
    for path, expected in initial['asset_hashes'].items():
        assert sha(SOURCE / path) == expected
    OUT.mkdir()
    (OUT / 'predictions').mkdir()
    manifest = {
        'frozen_at': time.time(), 'script_sha256': sha(Path(__file__)),
        'source_audit_sha256': sha(SOURCE / 'independent_audit.json'),
        'asset_hashes': initial['asset_hashes'], 'regimes': list(REGIMES),
        'variants': VARIANTS, 'alpha': 10000, 'bootstrap_seed': 611098,
        'bootstrap_resamples': 2000,
        'policies': ['source_rule', 'validation_hard', 'matched_hard', 'matched_shrink'],
        'fit': 'Train-only coordinate templates. Average rows or flatten repeats. '
               'Standardized variants use source/target scalar SD of train stimulus means. '
               'Fixed alpha, unnormalized squared-loss sum, no intercept after centering.',
        'selection': 'For each estimator, compare with train template. Hard policies '
                     'use validation MSE or source-repeat-matched calibration MSE. '
                     'Shrink weight = clip(sum(map_residual * target_residual) / '
                     'sum(map_residual ** 2), 0, 1), using matched calibration only.',
        'status': 'Exploratory: cohort outcomes already observed before this diagnostic. '
                  'No new agent/material intervention, prospective test or optimizer novelty.',
    }
    write(OUT / 'manifest.json', manifest)
    choices, scales, hashes, recovery = {}, {}, {}, []
    for direction in ['05_to_06', '06_to_05']:
        data = np.load(SOURCE / 'assets' / (direction + '_agent.npz'), allow_pickle=False)
        ts, tt = data['train_source'], data['train_target']
        sx, sy = float(ts.mean(1).std()), float(tt.mean(1).std())
        source_template, target_template = ts.mean((0, 1)), tt.mean((0, 1))
        scales[direction] = sy
        choices[direction] = {}
        order = np.argsort(np.random.default_rng(611094).random((24, 80)), axis=1)
        calibration = {r: data['calibration_source'][np.arange(24)[:, None], order[:, :r]]
                       for r in REGIMES}
        calibration_truth = data['calibration_target'].mean(1)
        validation_truth = data['validation_target'].mean(1)
        ref = np.load(SOURCE / 'predictions' / ('reference_' + direction + '_unconditional_source.npz'),
                      allow_pickle=False)
        for variant, (rows, standardized) in VARIANTS.items():
            xx, yy = (ts.mean(1), tt.mean(1)) if rows == 'average' else (ts, tt)
            xx = (xx - source_template).reshape(-1, 1700)
            yy = (yy - target_template).reshape(-1, 1700)
            xs, ys = (sx, sy) if standardized else (1., 1.)
            x, y = xx / xs, yy / ys
            w = x.T @ np.linalg.solve(x @ x.T + 10000 * np.eye(len(x)), y)

            def predict(query):
                z = (query.mean(1) - source_template).reshape(-1, 1700) / xs
                return (z @ w * ys).reshape(-1, 17, 100) + target_template

            validation_map = predict(data['validation_source'])
            validation_gain = float(np.mean((validation_truth - target_template) ** 2)
                                    - np.mean((validation_truth - validation_map) ** 2))
            predictions, selection = {}, {}
            for r in REGIMES:
                cp, qp = predict(calibration[r]), predict(data['query_' + str(r)])
                map_residual, target_residual = cp - target_template, calibration_truth - target_template
                denominator = float(np.sum(map_residual ** 2))
                weight = float(np.clip(np.sum(map_residual * target_residual) / denominator, 0, 1)) \
                    if denominator else 0.
                cal_gain = float(np.mean(target_residual ** 2) - np.mean((calibration_truth - cp) ** 2))
                weights = {'source_rule': float(r >= 11),
                           'validation_hard': float(validation_gain > 0),
                           'matched_hard': float(cal_gain > 0), 'matched_shrink': weight}
                selection[str(r)] = {'weights': weights, 'calibration_mse_gain': cal_gain,
                                     'validation_mse_gain': validation_gain}
                predictions['public_map_' + str(r)] = cp
                predictions['final_map_' + str(r)] = qp
                for policy, coefficient in weights.items():
                    for phase, mapped in [('public', cp), ('final', qp)]:
                        predictions[phase + '_' + policy + '_' + str(r)] = \
                            target_template + coefficient * (mapped - target_template)
                for phase, mapped in [('public', cp), ('final', qp)]:
                    if variant == 'averaged_standardized':
                        np.testing.assert_allclose(mapped, ref[phase + '_' + str(r)], rtol=1e-9, atol=1e-10)
                    if variant == 'trials_native' and direction == '06_to_05' and r >= 11:
                        generated = np.load(SOURCE / 'predictions' / 'revision_06_to_05_0_C.npz',
                                            allow_pickle=False)
                        np.testing.assert_allclose(mapped, generated[phase + '_' + str(r)],
                                                   rtol=1e-9, atol=1e-10)
                # The reference standardized fit has the same native-unit ridge penalty.
                if variant == 'averaged_standardized' and r == 80:
                    w_native = xx.T @ np.linalg.solve(xx @ xx.T + 10000 * sx ** 2 * np.eye(len(xx)), yy)
                    check = ((data['query_80'].mean(1) - source_template).reshape(-1, 1700) @ w_native) \
                        .reshape(-1, 17, 100) + target_template
                    np.testing.assert_allclose(check, qp, rtol=1e-9, atol=1e-10)
            path = OUT / 'predictions' / (direction + '_' + variant + '.npz')
            np.savez_compressed(path, **predictions)
            hashes[str(path.relative_to(OUT))] = sha(path)
            choices[direction][variant] = {'rows': len(x), 'source_mean_sd': sx,
                'target_mean_sd': sy, 'native_alpha': 10000 * xs ** 2,
                'mean_loss_native_alpha': 10000 * xs ** 2 / len(x), 'selection': selection}
        recovery.append({'direction': direction, 'reference_all_regimes_reconstructed': True,
                         'generated_C_map_reconstructed': direction == '06_to_05',
                         'ridge_units_identity_verified': True})
    write(OUT / 'prediction_manifest.json', {'frozen_at': time.time(), 'choices': choices,
          'prediction_hashes': hashes, 'reconstruction_checks': recovery,
          'primary_fits': 8, 'algebra_check_fits': 2, 'final_scores_computed': False})
    # Selection and every final prediction are frozen before loading final target labels.
    endpoints, comparisons = {}, []
    for direction in choices:
        truth = np.load(SOURCE / 'assets' / (direction + '_final_targets.npy'), allow_pickle=False)
        data = np.load(SOURCE / 'assets' / (direction + '_agent.npz'), allow_pickle=False)
        template = np.broadcast_to(data['train_target'].mean((0, 1)), truth.shape)
        template_metric = summaries(template, truth, scales[direction])
        endpoints[direction] = {'template': template_metric, 'variants': {}}
        for variant in VARIANTS:
            path = OUT / 'predictions' / (direction + '_' + variant + '.npz')
            assert sha(path) == hashes[str(path.relative_to(OUT))]
            saved = np.load(path, allow_pickle=False)
            values = {}
            for policy in ['source_rule', 'validation_hard', 'matched_hard', 'matched_shrink']:
                regimes = {str(r): summaries(saved['final_' + policy + '_' + str(r)], truth, scales[direction])
                           for r in REGIMES}
                aggregate = float(np.mean([m['normalized_rmse'] for m in regimes.values()]))
                values[policy] = {'regimes': regimes, 'aggregate_normalized_rmse': aggregate}
            endpoints[direction]['variants'][variant] = values
            comparisons.append({'direction': direction, 'variant': variant,
                'contrast': 'matched_shrink-source_rule',
                'aggregate_delta': values['matched_shrink']['aggregate_normalized_rmse']
                                   - values['source_rule']['aggregate_normalized_rmse'],
                'regimes': {str(r): contrast(values['matched_shrink']['regimes'][str(r)],
                                             values['source_rule']['regimes'][str(r)], scales[direction])
                            for r in REGIMES}})
        a = endpoints[direction]['variants']['averaged_standardized']['source_rule']
        b = endpoints[direction]['variants']['trials_native']['source_rule']
        comparisons.append({'direction': direction, 'contrast': 'trials_native-averaged_standardized',
            'aggregate_delta': b['aggregate_normalized_rmse'] - a['aggregate_normalized_rmse'],
            'regimes': {str(r): contrast(b['regimes'][str(r)], a['regimes'][str(r)], scales[direction])
                        for r in REGIMES}})
    result = {'endpoints': endpoints, 'comparisons': comparisons, 'llm_calls': 0,
              'prediction_manifest_sha256': sha(OUT / 'prediction_manifest.json'),
              'interpretation': 'Exploratory fixed-cohort sensitivity, not an agent-prior effect. '
                                'Stimulus intervals do not measure task/subject uncertainty.'}
    write(OUT / 'analysis.json', result)
    print(json.dumps({'primary_fits': 8, 'algebra_check_fits': 2, 'llm_calls': 0,
          'reconstruction_checks': recovery, 'analysis_sha256': sha(OUT / 'analysis.json')}))


if __name__ == '__main__':
    with threadpool_limits(limits=1):
        main()
