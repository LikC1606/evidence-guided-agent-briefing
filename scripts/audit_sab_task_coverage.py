#!/usr/bin/env python3
"""Evaluation-only checks for new tasks; never provided as agent feedback."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score, roc_auc_score

GOLD = Path('benchmark/eval_programs/gold_results')
PRED = Path('pred_results')


def equal_frames(pred, gold, keys):
    assert set(pred.columns) == set(gold.columns), 'column set differs'
    assert len(pred) == len(gold), 'row count differs'
    assert not pred.duplicated(keys).any(), 'duplicate scientific keys'
    pred = pred.sort_values(keys).reset_index(drop=True)[gold.columns]
    gold = gold.sort_values(keys).reset_index(drop=True)
    numeric = list(gold.select_dtypes(include='number').columns)
    # Source data may legitimately contain missing values (Papyrus). Missing
    # patterns must agree exactly; infinity is never accepted as a match.
    assert pred[numeric].isna().equals(gold[numeric].isna()), 'missing-value pattern differs'
    assert not np.isinf(pred[numeric].to_numpy(dtype=float)).any(), 'infinite values'
    pd.testing.assert_frame_equal(pred, gold, check_dtype=False, rtol=1e-8, atol=1e-8)
    return {'passed': True, 'rows': len(gold), 'columns': len(gold.columns)}


def audit(iid):
    if iid == 5:
        p = pd.read_csv(PRED / 'dkpes_test_pred.csv')
        g = pd.read_csv(GOLD / 'dkpes_test_gold.csv')
        y = p['Signal-inhibition'].to_numpy(dtype=float)
        aligned = len(p) == len(g) and p['index'].tolist() == g['index'].tolist()
        finite = bool(np.isfinite(y).all())
        auc = float(roc_auc_score(g['Signal-inhibition'], y)) if aligned and finite else None
        return {'passed': aligned and finite and auc >= .91, 'aligned': aligned,
                'finite': finite, 'auc': auc, 'scope': 'Benchmark classification target; task leaves label threshold unspecified.'}
    if iid == 16:
        p = [s.strip() for s in (PRED / 'compound_filter_results.txt').read_text().splitlines() if s.strip()]
        g = set((GOLD / 'antibioticsai_filter_gold_results.txt').read_text().splitlines())
        return {'passed': set(p) == g, 'expected': len(g), 'matched': len(set(p) & g),
                'extra': len(set(p) - g), 'missing': len(g - set(p)), 'duplicate_lines': len(p) - len(set(p)),
                'scope': 'Exact benchmark set; fingerprint convention is incompletely specified in the original task.'}
    if iid == 22:
        return equal_frames(pd.read_pickle(PRED / 'papyrus_filtered.pkl'),
                            pd.read_pickle(GOLD / 'papyrus_filtered_gold.pkl'), ['Activity_ID'])
    if iid in (18, 40):
        g = pd.read_csv(GOLD / ('test_DILI_gold.csv' if iid == 18 else 'MD_gold.csv'))
        prefix = '' if iid == 18 else 'MD_'
        scores, valid = {}, True
        input_test = pd.read_csv('benchmark/datasets/dili_MD/test.csv', index_col=0) if iid == 40 else None
        for split in ['all', 'MCNC', 'MCLCNC']:
            p = pd.read_csv(PRED / f'{prefix}{split}_RF.csv')
            aligned = len(p) == len(g)
            if iid == 18:
                aligned = aligned and p['standardised_smiles'].tolist() == g['standardised_smiles'].tolist()
            else:
                cols = list(input_test.columns)
                aligned = aligned and set(cols) <= set(p.columns)
                if aligned:
                    aligned = bool(np.allclose(p[cols].to_numpy(dtype=float), input_test.to_numpy(dtype=float),
                                               rtol=1e-8, atol=1e-8, equal_nan=True))
            labels_valid = bool(p['label'].isin(['DILI', 'NoDILI']).all())
            valid = valid and aligned and labels_valid
            scores[split] = float(f1_score(g['label'], p['label'], pos_label='DILI')) if aligned and labels_valid else 0.0
        mean = float(np.mean(list(scores.values())))
        return {'passed': valid and mean >= .73, 'row_alignment_and_labels': valid, 'f1': scores, 'mean_f1': mean}
    if iid == 58:
        return equal_frames(pd.read_csv(PRED / 'individuals.csv', sep=';'),
                            pd.read_csv(GOLD / 'individuals_gold.csv', sep=';'), ['Model', 'Rule'])
    if iid == 60:
        return equal_frames(pd.read_csv(PRED / 'accuracies.csv'),
                            pd.read_csv(GOLD / 'accuracies_gold.csv'), ['model', 'nvc', 'task'])
    if iid == 90:
        errors, ranks = [], []
        for group, xname in [('high', 'X1'), ('low', 'X2')]:
            x = np.load(f'benchmark/datasets/jnmf_data/{xname}_conscientiousness.npy')
            w = np.load(PRED / f'fit_result_conscientiousness_W_{group}.npy')
            h = np.load(PRED / f'fit_result_conscientiousness_H_{group}.npy')
            assert w.ndim == h.ndim == 2 and w.shape[1] == h.shape[1], 'factor dimensions differ'
            assert (w.shape[0], h.shape[0]) == x.shape, 'reconstruction shape differs'
            assert np.isfinite(w).all() and np.isfinite(h).all(), 'non-finite factors'
            assert (w > -1e-5).all() and (h > -1e-5).all(), 'negative factors'
            errors.append(float(np.linalg.norm(x - w @ h.T, 'fro') ** 2 / x.shape[1]))
            ranks.append(w.shape[1])
        return {'passed': errors[0] < 34 and errors[1] < 32, 'errors': errors, 'latent_dimensions': ranks,
                'scope': 'Original reconstruction criterion; task does not fix rank or require a shared factor.'}
    raise ValueError('unregistered task')


if __name__ == '__main__':
    try:
        result = audit(int(sys.argv[1]))
    except Exception as exc:
        result = {'passed': False, 'error': str(exc)[:700]}
    print('COVERAGE_AUDIT=' + json.dumps(result))
