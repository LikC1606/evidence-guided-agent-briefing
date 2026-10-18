#!/usr/bin/env python3
"""Post-hoc fixed-map finite-population repetition diagnostic, without LLM calls."""

import hashlib
import json
from pathlib import Path
import shutil
import time

import numpy as np
from threadpoolctl import threadpool_limits

import run_prior_eeg_admission as admission


OUT = admission.OUT
PROTOCOL = admission.REPO / 'docs/prior-eeg-repetition-diagnostic-protocol.md'
REPETITIONS = (1, 2, 4, 8, 16, 32, 40, 80)


def main():
    assert not (OUT / 'repetition_diagnostic.json').exists(), 'Do not overwrite diagnostics.'
    manifest = json.loads((OUT / 'manifest.json').read_text())
    analysis = json.loads((OUT / 'analysis.json').read_text())
    assert analysis['manifest_sha256'] == admission.sha(OUT / 'manifest.json')
    assert manifest['arrays_sha256'] == admission.sha(OUT / 'arrays.npz')
    selection = json.loads((OUT / 'selection.json').read_text())
    assert selection['predictions_sha256'] == admission.sha(OUT / 'predictions.npz')
    data = np.load(OUT / 'arrays.npz', allow_pickle=False)
    saved = np.load(OUT / 'predictions.npz', allow_pickle=False)
    # Preserve directly read author sources with hashes and their public origins.
    evidence = {}
    for local, url in [
        ('/tmp/egab-eeg-official-preprocessing-utils.py',
         'https://files.osf.io/v1/resources/65h4p/providers/github/02_eeg_preprocessing/preprocessing_utils.py'),
        ('/tmp/egab-eeg-official-preprocessing.py',
         'https://files.osf.io/v1/resources/65h4p/providers/github/02_eeg_preprocessing/preprocessing.py'),
        ('/tmp/egab-eeg-official-readme.md',
         'https://files.osf.io/v1/resources/65h4p/providers/github/README.md'),
    ]:
        p = Path(local)
        target = OUT / 'sources' / p.name
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(p, target)
        evidence[str(target.relative_to(OUT))] = dict(url=url, sha256=admission.sha(target))
    text = Path('/tmp/egab-eeg-official-preprocessing-utils.py').read_text()
    assert 'np.unique(events)' in text and 'img_cond == i+1' in text
    assert 'session_data = [epoched_test[s], epoched_train[s]]' in text
    assert 'sigma_tot = sigma_part.mean(axis=0)' in text
    curves = []
    for src, dst in [('01', '03'), ('03', '01')]:
        direction = src + '_to_' + dst
        xx = data[src + '_training'][:384].mean(1).reshape(384, -1)
        yy = data[dst + '_training'][:384].mean(1).reshape(384, -1)
        mx, sx, my, sy = xx.mean(), xx.std(), yy.mean(), yy.std()
        x, y = (xx - mx) / sx, (yy - my) / sy
        source = data[src + '_test']
        truth = data[dst + '_test'].mean(1).reshape(24, -1)
        template = yy.mean(0)
        template_mse = float(np.mean((template - truth) ** 2) / sy ** 2)
        for kind in ['channel', 'full', 'centered_full']:
            alpha = selection['decisions'][direction]['chosen'][kind]['alpha']
            fn = admission.fit_mapper(kind, x, y, alpha)
            pred_trials = fn((source.reshape(-1, 1700) - mx) / sx) * sy + my
            pred_trials = pred_trials.reshape(24, 80, 1700)
            mean_pred = pred_trials.mean(1)
            np.testing.assert_allclose(mean_pred, saved[direction + '__' + kind + '__high_repeat'],
                                       rtol=1e-10, atol=1e-10)
            full_mse = float(np.mean((mean_pred - truth) ** 2) / sy ** 2)
            pred_var = float(np.mean(np.var(pred_trials, axis=1, ddof=1)) / sy ** 2)
            one_mse = float(np.mean((pred_trials - truth[:, None, :]) ** 2) / sy ** 2)
            np.testing.assert_allclose(one_mse, full_mse + (1 - 1/80) * pred_var,
                                       rtol=1e-11, atol=1e-11)
            curve = [dict(repetitions=r, expected_normalized_mse=full_mse + (1/r - 1/80) * pred_var,
                          root_expected_normalized_mse=float(np.sqrt(full_mse + (1/r - 1/80) * pred_var)),
                          template_normalized_mse=template_mse,
                          template_normalized_rmse=float(np.sqrt(template_mse))) for r in REPETITIONS]
            sims = []
            for r in (4, 16):
                rng = np.random.default_rng(611074)
                vals = np.empty(2000)
                for b in range(2000):
                    # Uniform independent subset within each stimulus.
                    orders = np.argsort(rng.random((24, 80)), axis=1)[:, :r]
                    subset = pred_trials[np.arange(24)[:, None], orders].mean(1)
                    vals[b] = np.mean((subset - truth) ** 2) / sy ** 2
                sims.append(dict(repetitions=r, simulations=len(vals),
                    monte_carlo_mean_mse=float(vals.mean()), monte_carlo_standard_error=float(vals.std(ddof=1) / np.sqrt(len(vals))),
                    exact_expected_mse=full_mse + (1/r - 1/80) * pred_var))
            crossing = None if full_mse >= template_mse else float(1 / ((template_mse - full_mse) / pred_var + 1/80))
            curves.append(dict(direction=direction, kind=kind, alpha=alpha,
                normalized_prediction_variance=pred_var, exact_single_trial_mse=one_mse,
                full_normalized_mse=full_mse, template_normalized_mse=template_mse,
                template_crossing_repetition_count=crossing, curve=curve, monte_carlo_checks=sims))
            print(json.dumps(dict(direction=direction, kind=kind, crossing=crossing,
                                  four_repeat_root_mse=curve[2]['root_expected_normalized_mse'],
                                  eighty_repeat_root_mse=curve[-1]['root_expected_normalized_mse'])), flush=True)
    admission.write_json(OUT / 'repetition_diagnostic.json', dict(completed_at=time.time(),
        source_hashes={str(p.relative_to(admission.REPO)): admission.sha(p) for p in (Path(__file__), PROTOCOL)},
        input_hashes={n: admission.sha(OUT / n) for n in ['manifest.json', 'selection.json', 'analysis.json', 'arrays.npz', 'predictions.npz']},
        evidence=evidence, curves=curves, llm_requests=0, aligned_refits=6,
        upstream_preprocessing='Author MVNN code uses both partitions; no raw-data inductive claim.',
        interpretation='Conditional post-hoc source-repetition diagnostic, not independent prior efficacy.'))


if __name__ == '__main__':
    with threadpool_limits(limits=1):
        main()
