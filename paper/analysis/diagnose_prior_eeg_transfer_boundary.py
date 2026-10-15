#!/usr/bin/env python3
"""Post-hoc boundary sensitivity from frozen predictions; no fitting or API calls."""

import json
from pathlib import Path

import numpy as np


REPO = Path(__file__).resolve().parents[2]
OUT = REPO / 'paper/analysis/results/prior_eeg_condition_transfer_raw'


def main():
    assert not (OUT / 'boundary_sensitivity.json').exists()
    data = json.loads((OUT / 'analysis.json').read_text())
    selection = json.loads((OUT / 'selection.json').read_text())
    manifest = json.loads((OUT / 'manifest.json').read_text())
    source_candidate = manifest['source_candidate']
    curves, summaries = [], []
    for direction, decision in selection['decisions'].items():
        registry = decision['candidate_scores']
        order = list(registry)
        targets = {row['candidate']: row for row in data['endpoints']
                   if row['direction'] == direction and row['repetitions'] == 80 and 'policy' not in row}
        raw = decision['policy_choices']['4']['raw_validation']
        for r in range(1, 81):
            adjusted = min(order, key=lambda name: (
                registry[name]['validation_normalized_mse'] + (1/r - 1/4) * registry[name]['normalized_mapped_source_trial_variance'],
                order.index(name)))
            chosen = dict(raw_validation=raw, unconditional_source=source_candidate,
                source_condition=source_candidate if r >= manifest['source_threshold'] else 'template',
                adjusted_validation=adjusted)
            outcomes = {}
            for policy, candidate in chosen.items():
                row = targets[candidate]
                outcomes[policy] = dict(candidate=candidate, root_expected_normalized_mse=float(np.sqrt(
                    row['root_expected_normalized_mse'] ** 2 + (1/r - 1/80) * row['mean_single_trial_prediction_variance'])))
            template = targets['template']['root_expected_normalized_mse']
            source_value = outcomes['source_condition']['root_expected_normalized_mse']
            curves.append(dict(direction=direction, repetitions=r, policies=outcomes,
                template_root_expected_normalized_mse=template,
                source_condition_minus_template=source_value - template))
        own = [row for row in curves if row['direction'] == direction]
        harmful = [row['repetitions'] for row in own if row['source_condition_minus_template'] > 1e-12]
        full = targets[source_candidate]
        aa = np.array(full['per_stimulus_expected_normalized_mse'])
        tt = np.array(targets['template']['per_stimulus_expected_normalized_mse'])
        query = np.load(OUT / 'predictions.npz', allow_pickle=False)
        scale = decision['target_train_scale']
        var = query[direction + '::' + source_candidate + '::high_variance'].mean(1) / scale ** 2
        idx = np.random.default_rng(611087).integers(0, len(aa), (2000, len(aa)))
        gains = tt[idx].mean(1) - aa[idx].mean(1)
        vv = var[idx].mean(1)
        crosses = 1 / (gains[gains > 0] / vv[gains > 0] + 1/80)
        summaries.append(dict(direction=direction,
            retrospective_crossing=data['decisions'][direction]['retrospective_target_crossing'],
            crossing_bootstrap_95_interval_conditional_on_crossing=np.quantile(crosses, [.025, .975]).tolist(),
            bootstrap_samples_without_crossing=int(np.sum(gains <= 0)),
            source_rule_harmful_repetition_counts=harmful,
            detailed_points=[row for row in own if row['repetitions'] in [4, 11, 16, 80]]))
    result = dict(post_hoc=True, fit_calls=0, llm_requests=0, source_threshold=manifest['source_threshold'],
        purpose='Expose transfer failure near the source threshold; query outcomes cannot tune a deployable policy.',
        summaries=summaries, curves=curves)
    (OUT / 'boundary_sensitivity.json').write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    for s in summaries:
        print(json.dumps({k: s[k] for k in ['direction', 'retrospective_crossing',
              'crossing_bootstrap_95_interval_conditional_on_crossing', 'bootstrap_samples_without_crossing',
              'source_rule_harmful_repetition_counts']}))


if __name__ == '__main__':
    main()
