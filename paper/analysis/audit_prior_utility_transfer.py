#!/usr/bin/env python3
"""Independent zero-call audit of the frozen utility-transfer cohort."""
import json
from pathlib import Path
import time

import audit_prior_diagnosis_recipe as realization
import run_prior_utility_transfer as experiment
import run_prior_real_science_screen as core


def main():
    import numpy as np
    from pymatgen.core import Structure
    experiment.configure()
    manifest = experiment.verify()
    out = experiment.OUT
    design = json.loads((out/'design.json').read_text())
    analysis = json.loads((out/'analysis.json').read_text())
    completion = json.loads((out/'completion_audit.json').read_text())
    runs, starts = core.records(out/'runs.jsonl'), core.records(out/'started.jsonl')
    assert len(runs) == len(starts) == 32
    assert all(r['status'] == 'response' and r['finish_reason'] == 'stop' for r in runs)
    assert all(r['decision_valid'] for r in runs)
    assert core.digest(out/'analysis.json') == completion['analysis_sha256']
    assert core.digest(out/'runs.jsonl') == completion['runs_sha256']
    provenance = []
    for block in experiment.BLOCKS:
        for draw in range(4):
            cells = [c for c in manifest['cells'] if c['block'] == block and c['draw'] == draw]
            assert len(cells) == 4 and {c['arm'] for c in cells} == set(experiment.ARMS)
            prefixes = []
            for cell in cells:
                prefix, material = cell['payload']['messages'][1]['content'].rsplit('\n\nOptional material:\n', 1)
                expected = []
                if cell['arm'] in ['R', 'RE']:
                    expected.append('Supported API reference:\n'+design['recipe'])
                if cell['arm'] in ['E', 'RE']:
                    expected.append(manifest['evidence_reports'][block])
                assert material == ('\n\n'.join(expected) or 'No optional material is supplied.')
                mapping = {'A': 'include', 'B': 'omit'} if draw % 2 == 0 else {'A': 'omit', 'B': 'include'}
                assert cell['choice_mapping'] == mapping
                prefixes.append(prefix)
            assert len(set(prefixes)) == 1
            provenance.append(dict(block=block, draw=draw, shared_context=True, exact_material_components=True))
    old = json.loads((experiment.PARENT/'assets/evaluator_labels.json').read_text())
    labels = json.loads((experiment.ASSETS/'evaluator_labels.json').read_text())
    group_sets = {k: set(v) for k, v in labels['assigned_composition_groups'].items()}
    old_groups = {g for values in old['assigned_composition_groups'].values() for g in values}
    new_groups = set.union(*group_sets.values())
    assert not old_groups & new_groups
    assert sum(map(len, group_sets.values())) == len(new_groups)
    old_indices = {i for values in old['source_indices'].values() for i in values}
    new_indices = {i for values in labels['source_indices'].values() for i in values}
    assert len(new_indices) == 2268 and not old_indices & new_indices
    data = json.loads((experiment.ASSETS/'agent_data.json').read_text())
    all_structures = data['train_structures']+data['query_structures']
    for name, rows in [('train', all_structures[:1500]), ('public', all_structures[1500:1756]), ('final', all_structures[1756:])]:
        assert {experiment.features.composition_key(s) for s in rows} == group_sets[name]
    helper_code = (out/'programs/neighbor.py').read_text()
    traces = realization.trace_helper(helper_code, [Structure.from_dict(s) for s in all_structures])
    caught_errors = sum(len(r['exceptions']) for r in traces)
    assert caught_errors == 0
    matrix = np.load(out/manifest['extraction']['neighbor']['features_file'], allow_pickle=False)
    assert np.array_equal(np.asarray([r['neighbor_values'] for r in traces]), matrix[:, 149:152], equal_nan=True)
    assert manifest['extraction']['composition']['feature_call_trace']['ElementProperty']['errors'] == 0
    matched = json.loads((experiment.INTERVENTION/'analysis.json').read_text())['outputs']
    source = design['source_validation']['composition']
    assert source == dict(include_mae=matched['repair']['public']['mae'], omit_mae=matched['zero_composition']['public']['mae'])
    y = np.asarray(labels['final_y'])
    record_errors = []
    for block in experiment.BLOCKS:
        for seed in experiment.SEEDS:
            include = np.load(out/'predictions'/f'{block}_include_{seed}.npy', allow_pickle=False)[256:]
            omit = np.load(out/'predictions'/f'{block}_omit_{seed}.npy', allow_pickle=False)[256:]
            delta = np.abs(omit-y)-np.abs(include-y)
            include_mae = float(np.abs(include-y).mean())
            omit_mae = float(np.abs(omit-y).mean())
            assert np.isclose(include_mae, analysis['predictor_metrics'][f'{block}:include:{seed}']['final']['mae'])
            assert np.isclose(omit_mae, analysis['predictor_metrics'][f'{block}:omit:{seed}']['final']['mae'])
            record_errors.append(dict(block=block, seed=seed, contrast='omit-include',
                include_mae=include_mae, omit_mae=omit_mae, delta=float(delta.mean()),
                relative_mae_change_percent=100*(omit_mae-include_mae)/include_mae,
                omit_wins=int((delta < 0).sum()), omit_losses=int((delta > 0).sum()), ties=int((delta == 0).sum())))
    evidence_decisions = [r for r in runs if r['arm'] in ['E', 'RE']]
    rule_matches = sum(r['choice'] == analysis['baselines'][r['block']]['source_validation_rule']['choice'] for r in evidence_decisions)
    assert rule_matches == len(evidence_decisions) == 16
    result = dict(audited_at=time.time(), model_calls=0, forest_fits=0, primary_scores_changed=False,
                  requests=32, valid_decisions=32, fixed_predictors=12, material_checks=provenance,
                  old_composition_overlap=0, old_source_index_overlap=0, within_split_composition_overlap=0,
                  current_neighbor_helper_rows=2268, caught_neighbor_helper_errors=caught_errors,
                  helper_values_match_saved_matrix=True, composition_featurizer_errors=0,
                  paired_record_errors=record_errors, evidence_decisions_matching_simple_rule=rule_matches,
                  reasoning_tokens=sum((r.get('usage') or {}).get('completion_tokens_details', {}).get('reasoning_tokens', 0) for r in runs),
                  summed_request_seconds=sum(r['elapsed_s'] for r in runs),
                  source_hashes={str(p): core.digest(p) for p in [Path(__file__).resolve(),
                      Path(realization.__file__), out/'design.json', out/'manifest.json', out/'runs.jsonl', out/'analysis.json']})
    core.write_json(out/'selection_and_transfer_audit.json', result)
    print(json.dumps(dict(audit='pass', model_calls=0, forest_fits=0, neighbor_helper_rows=2268,
                         helper_errors=0, source_rule_matches=rule_matches, record_errors=record_errors,
                         prompt_tokens=analysis['prompt_tokens'], completion_tokens=analysis['completion_tokens'],
                         summed_request_seconds=result['summed_request_seconds'])), flush=True)


if __name__ == '__main__':
    main()
