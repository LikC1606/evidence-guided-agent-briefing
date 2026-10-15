#!/usr/bin/env python3
"""Test frozen historical choices on two additional composition populations."""
import argparse
import copy
import gzip
import hashlib
import json
import os
from pathlib import Path
import time

import run_prior_utility_transfer as transfer

core, features = transfer.core, transfer.features
OUT = core.HERE / 'results/prior_utility_replication_raw'
PROTOCOL = core.REPO / 'docs/prior-utility-replication-protocol.md'
PREVIOUS = transfer.OUT
COHORTS = ('C2', 'C3')
BLOCKS = ('composition', 'neighbor')
SEEDS = (42, 73, 101)
SIZES = {'train': 1500, 'public': 256, 'final': 512}


def sources():
    paths = [Path(__file__).resolve(), PROTOCOL, Path(transfer.__file__),
             Path(features.__file__), Path(core.__file__), transfer.ARCHIVE,
             PREVIOUS / 'design.json', PREVIOUS / 'analysis.json',
             PREVIOUS / 'fits.jsonl', PREVIOUS / 'assets/evaluator_labels.json',
             transfer.PARENT / 'assets/evaluator_labels.json']
    paths += [PREVIOUS / 'programs' / f'{block}.py' for block in BLOCKS]
    paths += list((PREVIOUS / 'predictions').glob('*.npy'))
    return {str(p.relative_to(core.REPO)): core.digest(p) for p in paths}


def verify():
    design = json.loads((OUT / 'design.json').read_text())
    assert design['source_hashes'] == sources(), 'Frozen source changed.'
    for name, digest in design['asset_hashes'].items():
        assert core.digest(OUT / name) == digest, name
    return design


def prepare():
    assert not OUT.exists(), 'Refuse to replace an existing cohort.'
    previous = json.loads((PREVIOUS / 'design.json').read_text())
    assert previous['parameters']['random_state'] == 42
    for block in BLOCKS:
        name = PREVIOUS / 'programs' / f'{block}.py'
        assert core.digest(name) == previous['source_hashes'][str(name)]
    excluded_groups, excluded_indices = set(), set()
    for path in (transfer.PARENT, PREVIOUS):
        labels = json.loads((path / 'assets/evaluator_labels.json').read_text())
        excluded_groups.update(g for v in labels['assigned_composition_groups'].values() for g in v)
        excluded_indices.update(i for v in labels['source_indices'].values() for i in v)
    with gzip.open(transfer.ARCHIVE, 'rt') as stream:
        archive = json.load(stream)
    assert core.digest(transfer.ARCHIVE) == '44b113ddb7e23aa18731a62c74afa7e5aa654199e0db5f951c8248a00955c9cd'
    assert archive['columns'] == ['structure', 'log10(K_VRH)']
    groups, seen = {}, set()
    for index, (structure, target) in enumerate(archive['data']):
        group = features.composition_key(structure)
        if group in excluded_groups:
            continue
        cleaned = copy.deepcopy(structure)
        for key in ('@module', '@class', '@version', 'properties'):
            cleaned.pop(key, None)
        for site in cleaned['sites']:
            site.pop('properties', None)
        identity = core.hash_payload(cleaned)
        if identity in seen:
            continue
        seen.add(identity)
        groups.setdefault(group, []).append((index, cleaned, target))
    order = sorted(groups, key=lambda g: hashlib.sha256(
        ('prior-utility-replication-20261006:' + g).encode()).digest())
    allocations, used, used_indices = {}, set(), set()
    for cohort in COHORTS:
        splits, assigned = {}, {}
        for split, capacity in SIZES.items():
            selected, selected_groups = [], []
            for group in order:
                if group in used or len(groups[group]) > capacity - len(selected):
                    continue
                selected.extend(groups[group])
                selected_groups.append(group)
                used.add(group)
                if len(selected) == capacity:
                    break
            assert len(selected) == capacity, (cohort, split, len(selected))
            splits[split], assigned[split] = selected, selected_groups
        indices = {name: [row[0] for row in rows] for name, rows in splits.items()}
        flat_indices = {i for v in indices.values() for i in v}
        assert len(flat_indices) == sum(SIZES.values())
        assert not flat_indices & (excluded_indices | used_indices)
        used_indices.update(flat_indices)
        allocations[cohort] = (splits, assigned, indices)
    assert not used & excluded_groups
    assert len(used) == sum(len(v) for _, assigned, _ in allocations.values() for v in assigned.values())
    OUT.mkdir(parents=True)
    asset_hashes, group_counts = {}, {}
    for cohort, (splits, assigned, indices) in allocations.items():
        folder = OUT / cohort
        for name in ('assets', 'features', 'predictions', 'programs'):
            (folder / name).mkdir(parents=True)
        core.write_json(folder / 'assets/agent_data.json', {
            'train_structures': [r[1] for r in splits['train']],
            'train_y': [r[2] for r in splits['train']],
            'query_structures': [r[1] for r in splits['public'] + splits['final']]})
        core.write_json(folder / 'assets/evaluator_labels.json', {
            'public_y': [r[2] for r in splits['public']],
            'final_y': [r[2] for r in splits['final']], 'source_indices': indices,
            'assigned_composition_groups': assigned,
            'final_groups_by_row': [features.composition_key(r[1]) for r in splits['final']]})
        for block in BLOCKS:
            (folder / 'programs' / f'{block}.py').write_bytes(
                (PREVIOUS / 'programs' / f'{block}.py').read_bytes())
        for path in list((folder / 'assets').iterdir()) + list((folder / 'programs').iterdir()):
            asset_hashes[str(path.relative_to(OUT))] = core.digest(path)
        group_counts[cohort] = {name: len(v) for name, v in assigned.items()}
    source_validation = previous['source_validation']
    design = dict(frozen_at=time.time(), source_hashes=sources(), asset_hashes=asset_hashes,
                  cohorts=COHORTS, blocks=BLOCKS, seeds=SEEDS, primary_seed=42,
                  split_sizes=SIZES, assigned_group_counts=group_counts,
                  excluded_groups=len(excluded_groups), excluded_rows=len(excluded_indices),
                  eligible_rows=len(seen), eligible_groups=len(groups),
                  source_validation=source_validation,
                  source_choices={b: min(('include', 'omit'), key=lambda c:
                                         source_validation[b][c + '_mae']) for b in BLOCKS},
                  parameters=previous['parameters'], planned_fits=24, planned_model_calls=0,
                  bootstrap_draws=2000, bootstrap_seed=611052,
                  excluded_composition_overlap=0, excluded_index_overlap=0,
                  between_cohort_composition_overlap=0, within_split_composition_overlap=0)
    core.write_json(OUT / 'design.json', design)
    print(json.dumps({k: design[k] for k in ('planned_fits', 'eligible_rows', 'assigned_group_counts',
                                           'source_choices')}), flush=True)


def fit():
    import numpy as np
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.impute import SimpleImputer
    design = verify()
    assert not (OUT / 'fit_started.json').exists(), 'Do not silently repeat fits.'
    core.write_json(OUT / 'fit_started.json', {'started_at': time.time()})
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    for cohort in COHORTS:
        folder = OUT / cohort
        data = json.loads((folder / 'assets/agent_data.json').read_text())
        transfer.OUT, transfer.ASSETS = folder, folder / 'assets'
        for block in BLOCKS:
            outcome = transfer.extract(block)
            core.write_json(folder / f'{block}_extraction.json', outcome)
            original = np.load(folder / outcome['features_file'], allow_pickle=False)
            assert original.shape == (2268, 165 if block == 'composition' else 152)
            for seed in SEEDS:
                for choice in ('include', 'omit'):
                    began = time.time()
                    parameters = {**design['parameters'], 'random_state': seed}
                    path = folder / 'predictions' / f'{block}_{choice}_{seed}.npy'
                    if seed == 42 and choice == 'include':
                        assert path == folder / outcome['predictions_file']
                        actual = outcome['actual_regressor_parameters']
                        began = outcome['fit_started_at']
                    else:
                        matrix = original.copy()
                        if choice == 'omit':
                            if block == 'composition':
                                matrix[:, :132] = 0
                                assert np.array_equal(matrix[:, 132:], original[:, 132:], equal_nan=True)
                            else:
                                matrix[:, 149:152] = 0
                                assert np.array_equal(matrix[:, :149], original[:, :149], equal_nan=True)
                        matrix[~np.isfinite(matrix)] = np.nan
                        imputer = SimpleImputer(strategy='median', keep_empty_features=True)
                        train = imputer.fit_transform(matrix[:1500])
                        query = imputer.transform(matrix[1500:])
                        model = RandomForestRegressor(**parameters)
                        model.fit(train, np.asarray(data['train_y'], dtype=float))
                        np.save(path, model.predict(query), allow_pickle=False)
                        actual = model.get_params(deep=False)
                    assert actual == parameters
                    prediction = np.load(path, allow_pickle=False)
                    assert prediction.shape == (768,) and np.isfinite(prediction).all()
                    row = dict(cohort=cohort, block=block, choice=choice, seed=seed,
                               prediction_file=str(path.relative_to(OUT)),
                               prediction_sha256=core.digest(path), parameters=actual,
                               started_at=began, finished_at=time.time(),
                               cpu_affinity_count=len(os.sched_getaffinity(0)))
                    core.append(OUT / 'fits.jsonl', row)
                    print(json.dumps({'fit': f'{cohort}:{block}:{choice}:{seed}',
                                      'query_labels_scored': False}), flush=True)
    core.write_json(OUT / 'fits_complete.json', {
        'finished_at': time.time(), 'fits': 24, 'model_calls': 0,
        'fits_sha256': core.digest(OUT / 'fits.jsonl')})


def interval(delta, groups, salt, design):
    import numpy as np
    unique = sorted(set(groups))
    sums = np.asarray([delta[np.asarray(groups) == g].sum() for g in unique])
    counts = np.asarray([groups.count(g) for g in unique])
    seed = design['bootstrap_seed'] + int.from_bytes(hashlib.sha256(salt.encode()).digest()[:4], 'big')
    rng = np.random.default_rng(seed)
    draws = rng.integers(len(unique), size=(design['bootstrap_draws'], len(unique)))
    distribution = sums[draws].sum(axis=1) / counts[draws].sum(axis=1)
    return dict(groups=len(unique), percentile_95=np.quantile(distribution, [.025, .975]).tolist(),
                scope='Paired final-composition resampling conditional on these fixed predictors.')


def analyze():
    import numpy as np
    design = verify()
    complete = json.loads((OUT / 'fits_complete.json').read_text())
    assert complete['fits_sha256'] == core.digest(OUT / 'fits.jsonl')
    fits = core.records(OUT / 'fits.jsonl')
    assert len(fits) == len({(r['cohort'], r['block'], r['choice'], r['seed']) for r in fits}) == 24
    source_hashes = {str((OUT / 'design.json').relative_to(core.REPO)): core.digest(OUT / 'design.json'),
                     str((OUT / 'fits.jsonl').relative_to(core.REPO)): core.digest(OUT / 'fits.jsonl')}
    for row in fits:
        assert design['frozen_at'] < row['started_at'] <= row['finished_at'] <= complete['finished_at']
        assert row['cpu_affinity_count'] == 1
        assert row['parameters'] == {**design['parameters'], 'random_state': row['seed']}
        path = OUT / row['prediction_file']
        assert core.digest(path) == row['prediction_sha256']
        source_hashes[str(path.relative_to(core.REPO))] = row['prediction_sha256']
    rows = []
    for cohort, folder in [('C1', PREVIOUS)] + [(c, OUT / c) for c in COHORTS]:
        labels = json.loads((folder / 'assets/evaluator_labels.json').read_text())
        if cohort == 'C1':
            agent_data = json.loads((folder / 'assets/agent_data.json').read_text())
            groups = [features.composition_key(s) for s in agent_data['query_structures'][256:]]
        else:
            groups = labels['final_groups_by_row']
        public_y, final_y = [np.asarray(labels[k], dtype=float) for k in ('public_y', 'final_y')]
        assert len(groups) == len(final_y) == 512
        for block in BLOCKS:
            for seed in SEEDS:
                errors, metrics = {}, {}
                for choice in ('include', 'omit'):
                    path = folder / 'predictions' / f'{block}_{choice}_{seed}.npy'
                    source_hashes[str(path.relative_to(core.REPO))] = core.digest(path)
                    prediction = np.load(path, allow_pickle=False)
                    errors[choice] = np.abs(prediction[256:] - final_y)
                    metrics[choice] = dict(public_mae=float(np.abs(prediction[:256] - public_y).mean()),
                                           final_mae=float(errors[choice].mean()))
                source_choice = design['source_choices'][block]
                public_choice = min(('include', 'omit'), key=lambda c: metrics[c]['public_mae'])
                best = min(('include', 'omit'), key=lambda c: metrics[c]['final_mae'])
                delta = errors['omit'] - errors['include']
                rows.append(dict(cohort=cohort, retrospective=(cohort == 'C1'), block=block, seed=seed,
                                 metrics=metrics, final_omit_minus_include=float(delta.mean()),
                                 interval=interval(delta, groups, f'{cohort}:{block}:{seed}', design),
                                 source_choice=source_choice, target_public_choice=public_choice,
                                 final_best_choice=best, source_order_transfers=(source_choice == best),
                                 source_rule_final_mae=metrics[source_choice]['final_mae'],
                                 public_rule_final_mae=metrics[public_choice]['final_mae'],
                                 source_rule_regret=metrics[source_choice]['final_mae'] - metrics[best]['final_mae'],
                                 omit_record_wins=int((delta < 0).sum()), include_record_wins=int((delta > 0).sum())))
    result = dict(analyzed_at=time.time(), model_calls=0, new_fits=24, rows=rows,
                  source_hashes={**design['source_hashes'], **source_hashes},
                  limitations='Selected pipelines in one dataset; C1 inspected earlier; seeds share splits; '
                  'bootstrap excludes training variability; target-public rule uses additional feedback.')
    core.write_json(OUT / 'analysis.json', result)
    print(json.dumps({'status': 'complete', 'new_fits': 24, 'model_calls': 0,
                      'primary_rows': [{k: r[k] for k in ('cohort', 'block', 'final_omit_minus_include',
                                                       'source_order_transfers', 'target_public_choice')}
                                       for r in rows if r['seed'] == 42]}), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'fit', 'analyze'))
    args = parser.parse_args()
    {'prepare': prepare, 'fit': fit, 'analyze': analyze}[args.action]()
