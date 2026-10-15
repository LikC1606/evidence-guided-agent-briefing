#!/usr/bin/env python3
"""Prespecified evaluation-only separation of numerical and format outcomes."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, roc_auc_score

PRED = Path('pred_results')
GOLD = Path('benchmark/eval_programs/gold_results')


def audit(iid):
    if iid == 5:
        p = pd.read_csv(PRED / 'dkpes_test_pred.csv')
        g = pd.read_csv(GOLD / 'dkpes_test_gold.csv')
        candidates = [c for c in p if c != 'index' and not c.startswith('Unnamed:')]
        name = 'Signal-inhibition' if 'Signal-inhibition' in p else candidates[0] if len(candidates) == 1 else None
        assert name is not None, 'prediction column not uniquely identifiable'
        assert len(p) == len(g) and p['index'].tolist() == g['index'].tolist(), 'sample alignment differs'
        y = p[name].to_numpy(dtype=float)
        assert np.isfinite(y).all(), 'nonfinite predictions'
        auc = float(roc_auc_score(g['Signal-inhibition'], y))
        return {'passed': auc >= .91, 'auc': auc, 'prediction_column': name,
                'benchmark_column_convention': name == 'Signal-inhibition',
                'scope': 'Benchmark AUC after unambiguous column normalization; the task omits a unique label threshold.'}
    if iid == 40:
        g = pd.read_csv(GOLD / 'MD_gold.csv')
        scores = {}
        for split in ['all', 'MCNC', 'MCLCNC']:
            p = pd.read_csv(PRED / f'MD_{split}_RF.csv')
            assert len(p) == len(g), 'sample count differs'
            assert p['label'].isin(['DILI', 'NoDILI']).all(), 'invalid labels'
            scores[split] = float(f1_score(g['label'], p['label'], pos_label='DILI'))
        mean = float(np.mean(list(scores.values())))
        return {'passed': mean >= .73, 'mean_f1': mean, 'f1': scores,
                'scope': 'Original benchmark positional sample alignment; descriptor columns are not required.'}
    if iid == 90:
        groups = {}
        for group, xname in [('high', 'X1'), ('low', 'X2')]:
            x = np.load(f'benchmark/datasets/jnmf_data/{xname}_conscientiousness.npy')
            w = np.load(PRED / f'fit_result_conscientiousness_W_{group}.npy')
            h = np.load(PRED / f'fit_result_conscientiousness_H_{group}.npy')
            assert w.ndim == h.ndim == 2 and w.shape[0] == x.shape[0], 'invalid factor shapes'
            assert np.isfinite(w).all() and np.isfinite(h).all(), 'nonfinite factors'
            assert (w > -1e-5).all() and (h > -1e-5).all(), 'negative factors'
            target = (x.shape[1], w.shape[1])
            errors = {label: float(np.linalg.norm(x - w @ value.T, 'fro') ** 2 / x.shape[1])
                      for label, value in [('as_saved', h), ('transposed', h.T)] if value.shape == target}
            assert errors, 'no compatible orientation'
            best = min(errors, key=errors.get)
            groups[group] = {'error': errors[best], 'orientation': best, 'orientation_errors': errors,
                             'latent_dimensions': w.shape[1],
                             'task_orientation_passed': errors.get('as_saved', float('inf')) < (34 if group == 'high' else 32)}
        return {'passed': groups['high']['error'] < 34 and groups['low']['error'] < 32,
                'task_orientation_passed': all(g['task_orientation_passed'] for g in groups.values()),
                'groups': groups, 'scope': 'Numerical reconstruction with compatible orientation, including square factors; no rank/shared-factor claim.'}
    raise ValueError('unregistered normalization')


if __name__ == '__main__':
    try:
        result = audit(int(sys.argv[1]))
    except Exception as exc:
        result = {'passed': False, 'error': str(exc)[:600]}
    print('ROLE_AUDIT=' + json.dumps(result))
