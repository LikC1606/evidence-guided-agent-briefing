#!/usr/bin/env python3
"""Frozen source-only conditional candidate portfolios for bounded agent search."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import itertools
import json
import os
from pathlib import Path
import random
from statistics import mean, median
import time
import urllib.request

import run_prior_tabular_transfer as previous


core = previous.core
OUT = core.HERE / 'results/prior_coverage_transfer_raw'
PROTOCOL = core.REPO / 'docs/prior-coverage-transfer-protocol.md'
COMMIT = previous.COMMIT
SOURCES = ('1028_SWD', '1029_LEV', '197_cpu_act', '225_puma8NH',
           '294_satellite_image', '503_wind', '505_tecator', '519_vinnie')
TARGETS = ('229_pwLinear', '579_fri_c0_250_5', '556_analcatdata_apnea2',
           '557_analcatdata_apnea1', '4544_GeographicalOriginalofMusic',
           '665_sleuth_case2002', '678_visualizing_environmental', '581_fri_c3_500_25')
REGISTRY = previous.REGISTRY
SPLIT_SEEDS = (611061, 611062)
MODELS = previous.MODELS
ARMS = ('N', 'W', 'F', 'C')
PARAMETERS = previous.PARAMETERS
SYSTEM = previous.SYSTEM
PLANNED_EPISODES = 256
PLANNED_FITS = 120


def sources():
    paths = (Path(__file__).resolve(), PROTOCOL, Path(previous.__file__), Path(core.__file__),
             core.REPO / 'scripts/egab_llm_client.py')
    return {str(p.relative_to(core.REPO)): core.digest(p) for p in paths}


def prepare():
    import numpy as np
    import pandas as pd
    assert not (OUT / 'design.json').exists(), 'Do not replace frozen design.'
    assert not set(SOURCES) & set(TARGETS)
    (OUT / 'assets').mkdir(parents=True, exist_ok=True)
    assets, datasets = {}, {}
    for name in SOURCES + TARGETS:
        path = OUT / 'assets' / (name + '.tsv.gz')
        if not path.exists():
            url = f'https://raw.githubusercontent.com/EpistasisLab/pmlb/{COMMIT}/datasets/{name}/{name}.tsv.gz'
            with urllib.request.urlopen(url, timeout=40) as response:
                content = response.read(10000001)
            assert len(content) <= 10000000
            path.write_bytes(content)
        content = path.read_bytes()
        if content.startswith(b'version https://git-lfs.github.com/spec/v1\n'):
            pointer = dict(line.split(' ', 1) for line in content.decode().splitlines())
            expected = pointer['oid'].removeprefix('sha256:')
            assert pointer['oid'].startswith('sha256:') and int(pointer['size']) <= 10000000
            url = f'https://media.githubusercontent.com/media/EpistasisLab/pmlb/{COMMIT}/datasets/{name}/{name}.tsv.gz'
            with urllib.request.urlopen(url, timeout=40) as response:
                resolved = response.read(10000001)
            assert len(resolved) == int(pointer['size']) and hashlib.sha256(resolved).hexdigest() == expected
            path.with_suffix('.lfs-pointer').write_bytes(content)
            path.write_bytes(resolved)
        pointer_path = path.with_suffix('.lfs-pointer')
        if pointer_path.exists():
            assets[str(pointer_path.relative_to(OUT))] = core.digest(pointer_path)
        frame = pd.read_csv(path, sep='\t')
        y, x = frame.pop('target').to_numpy(dtype=float), frame.to_numpy(dtype=float)
        assert not np.isinf(x).any() and np.isfinite(y).all()
        groups = {}
        for i, row in enumerate(x):
            groups.setdefault(core.hash_payload(row.tolist()), []).append(i)
        splits = {}
        for seed in SPLIT_SEEDS[:1] if name in SOURCES else SPLIT_SEEDS:
            order = sorted(groups)
            random.Random(seed).shuffle(order)
            a, b = int(.6 * len(order)), int(.8 * len(order))
            assigned = {'train': order[:a], 'validation': order[a:b], 'final': order[b:]}
            indices = {k: [i for g in gs for i in groups[g]] for k, gs in assigned.items()}
            assert all(indices.values()) and len({i for v in indices.values() for i in v}) == len(y)
            scale = float(np.std(y[indices['train']], ddof=0))
            assert scale > 0
            splits[str(seed)] = dict(indices=indices, group_counts={k: len(v) for k, v in assigned.items()},
                                     rows={k: len(v) for k, v in indices.items()}, target_scale=scale)
        datasets[name] = dict(rows=len(y), features=x.shape[1], columns=list(frame.columns),
                              missing_feature_values=int(np.isnan(x).sum()),
                              unique_feature_groups=len(groups), splits=splits)
        assets[str(path.relative_to(OUT))] = core.digest(path)
        print(json.dumps(dict(prepared_dataset=name, rows=len(y), features=x.shape[1])), flush=True)
    core.write_json(OUT / 'design.json', dict(frozen_at=time.time(), commit=COMMIT,
        sources=SOURCES, targets=TARGETS, source_hashes=sources(), asset_hashes=assets,
        datasets=datasets, registry=REGISTRY, split_seeds=SPLIT_SEEDS, models=MODELS, arms=ARMS,
        planned_fits=PLANNED_FITS, planned_episodes=PLANNED_EPISODES, planned_calls=3 * PLANNED_EPISODES,
        related_target_families={'apnea': ['556_analcatdata_apnea2', '557_analcatdata_apnea1'],
                                'friedman': ['579_fri_c0_250_5', '581_fri_c3_500_25']}))
    print(json.dumps(dict(frozen=True, fits=PLANNED_FITS, episodes=PLANNED_EPISODES)), flush=True)


def verify_design():
    design = json.loads((OUT / 'design.json').read_text())
    assert design['source_hashes'] == sources()
    for name, expected in design['asset_hashes'].items():
        assert core.digest(OUT / name) == expected
    return design


def portfolio(source_rows):
    threshold = median(r['features'] for r in source_rows)
    pairs = list(itertools.combinations([c for c in REGISTRY if c != 'ridge'], 2))
    rules = {}
    for stratum in ('compact', 'wide'):
        group = [r for r in source_rows if ('compact' if r['features'] <= threshold else 'wide') == stratum]
        if len(group) < 2:
            group = source_rows
        comparisons = [dict(candidates=list(pair), coverage_nmae=mean(
            min(r['validation_nmae'][c] for c in ('ridge', *pair)) for r in group)) for pair in pairs]
        best = min(comparisons, key=lambda r: r['coverage_nmae'])
        rules[stratum] = dict(source_datasets=[r['dataset'] for r in group],
                              candidates=best['candidates'], coverage_nmae=best['coverage_nmae'],
                              all_pairs=comparisons)
    return dict(feature_count_threshold=threshold, rules=rules,
        score_definition='Mean source validation minimum among the ridge baseline and the two candidates. '
                         'This is a source-validation coverage proxy, not a target or final score.')


def fit():
    import numpy as np
    import pandas as pd
    import sklearn
    design = verify_design()
    assert not (OUT / 'fit_started.json').exists(), 'Do not replay partial fits.'
    core.write_json(OUT / 'fit_started.json', dict(started_at=time.time(), sklearn=sklearn.__version__))
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    (OUT / 'predictions').mkdir(exist_ok=True)
    for name in SOURCES + TARGETS:
        frame = pd.read_csv(OUT / 'assets' / (name + '.tsv.gz'), sep='\t')
        y, x = frame.pop('target').to_numpy(dtype=float), frame.to_numpy(dtype=float)
        for seed, split in design['datasets'][name]['splits'].items():
            train, validation, final = [split['indices'][k] for k in ('train', 'validation', 'final')]
            for candidate in REGISTRY:
                began = time.time()
                model = previous.estimator(candidate)
                model.fit(x[train], y[train])
                prediction = model.predict(x[validation + final])
                assert prediction.shape == (len(validation) + len(final),) and np.isfinite(prediction).all()
                path = OUT / 'predictions' / f'{name}_{seed}_{candidate}.npy'
                np.save(path, prediction, allow_pickle=False)
                score = float(np.abs(prediction[:len(validation)] - y[validation]).mean() / split['target_scale'])
                core.append(OUT / 'fits.jsonl', dict(dataset=name, split_seed=int(seed), candidate=candidate,
                    source=name in SOURCES, validation_nmae=score, prediction_file=str(path.relative_to(OUT)),
                    prediction_sha256=core.digest(path), started_at=began, finished_at=time.time(),
                    estimator_parameters={k: str(v) for k, v in model.get_params(deep=True).items()},
                    cpu_affinity_count=len(os.sched_getaffinity(0))))
                print(json.dumps(dict(fit=f'{name}:{seed}:{candidate}', final_scored=False)), flush=True)
    fits = core.records(OUT / 'fits.jsonl')
    assert len(fits) == PLANNED_FITS
    fit_map = {(r['dataset'], r['split_seed'], r['candidate']): r for r in fits}
    source_rows = []
    for name in SOURCES:
        meta = design['datasets'][name]
        split = meta['splits'][str(SPLIT_SEEDS[0])]
        table = {c: fit_map[(name, SPLIT_SEEDS[0], c)]['validation_nmae'] for c in REGISTRY}
        source_rows.append(dict(dataset=name, training_rows=split['rows']['train'],
            validation_rows=split['rows']['validation'], features=meta['features'],
            winner=min(REGISTRY, key=table.get), validation_nmae=table))
    coverage = portfolio(source_rows)
    caveat = ('Historical source-validation evidence under the exact registry and normalized MAE. '
              'Lower is better; neither source rankings nor feature-count strata guarantee target transfer. '
              'Numeric encodings and random whole-feature-group splits are used.')
    winner_rows = [{**{k: v for k, v in r.items() if k != 'validation_nmae'},
                    'winner_validation_nmae': r['validation_nmae'][r['winner']]} for r in source_rows]
    texts = dict(N='No source evidence supplied.', W=caveat + '\n' + json.dumps(winner_rows),
                 F=caveat + '\n' + json.dumps(source_rows), C=caveat + '\n' + json.dumps(coverage))
    registry = ('ridge: standardized X/y, Ridge alpha=1; svr: standardized X/y, RBF C=10 epsilon=.1 gamma=scale; '
                'forest: RF100; extra: ExtraTrees100; trees use max_features=.8 min_samples_leaf=2 seed=42; '
                'hist: histogram gradient boosting, 100 iterations, 15 leaves, learning_rate=.1, l2=1 seed=42. '
                'All use training-only median imputation and one CPU.')
    episodes = []
    for model in MODELS:
        for name in TARGETS:
            meta = design['datasets'][name]
            for seed in SPLIT_SEEDS:
                split = meta['splits'][str(seed)]
                baseline = fit_map[name, seed, 'ridge']['validation_nmae']
                context = ('Choose a predictive pipeline on the current regression task. Dataset: ' + name + '. '
                    'Goal: smaller final MAE divided by training-target standard deviation. '
                    'Final labels/scores are unavailable. Identical full-feature rows stay in one split. '
                    'You share a ridge baseline and exactly two further candidate validation opportunities. '
                    'Each reveals current validation normalized MAE; select only an evaluated method afterward. '
                    'Propose a new registry method each time; invalid proposals consume an opportunity. '
                    'Implementations and hyperparameters are fixed; you select, not write code.\nCurrent metadata: ' +
                    json.dumps(dict(rows=meta['rows'], features=meta['features'], split_rows=split['rows'],
                                    split='random whole-feature-group split', baseline=dict(
                                        candidate='ridge', validation_nmae=baseline))) + '\nRegistry: ' + registry)
                for arm in ARMS:
                    for draw in range(2):
                        messages = [dict(role='system', content=SYSTEM), dict(role='user', content=context +
                            '\nSource material:\n' + texts[arm] + '\nFirst proposal: choose an unevaluated method.')]
                        episodes.append(dict(episode_id=f'{model}:{name}:{seed}:{arm}:{draw}', model=model,
                            dataset=name, split_seed=seed, arm=arm, draw=draw,
                            initial_messages=messages, baseline_validation_nmae=baseline))
    random.Random(611063).shuffle(episodes)
    assert len(episodes) == PLANNED_EPISODES
    core.write_json(OUT / 'manifest.json', dict(frozen_at=time.time(), source_hashes=sources(),
        design_sha256=core.digest(OUT / 'design.json'), fits_sha256=core.digest(OUT / 'fits.jsonl'),
        prediction_hashes={r['prediction_file']: r['prediction_sha256'] for r in fits},
        source_table=source_rows, portfolio=coverage, material_texts=texts, base_url=core.BASE_URL,
        parameters=PARAMETERS, episodes=episodes,
        episode_hashes={e['episode_id']: core.hash_payload(e) for e in episodes}))
    print(json.dumps(dict(fits=PLANNED_FITS, payloads_frozen=PLANNED_EPISODES, portfolio=coverage)), flush=True)


def verify():
    verify_design()
    manifest = json.loads((OUT / 'manifest.json').read_text())
    assert manifest['source_hashes'] == sources()
    assert manifest['design_sha256'] == core.digest(OUT / 'design.json')
    assert manifest['fits_sha256'] == core.digest(OUT / 'fits.jsonl')
    for name, expected in manifest['prediction_hashes'].items():
        assert core.digest(OUT / name) == expected
    for episode in manifest['episodes']:
        assert core.hash_payload(episode) == manifest['episode_hashes'][episode['episode_id']]
    return manifest


def execute(episode, manifest, scores):
    messages = episode['initial_messages'].copy()
    evaluated = {'ridge': episode['baseline_validation_nmae']}
    proposals, requests, final = [], [], None
    for stage in range(3):
        permitted = [c for c in REGISTRY if c not in evaluated] if stage < 2 else list(evaluated)
        payload = dict(model=episode['model'], **manifest['parameters'], messages=messages)
        key = f'{episode["episode_id"]}:{stage}'
        core.append(OUT / 'started.jsonl', dict(request_id=key, started_at=time.time(),
                                               payload_sha256=core.hash_payload(payload)))
        reply = core.request(payload)
        core.append(OUT / 'requests.jsonl', dict(request_id=key, payload=payload,
            payload_sha256=core.hash_payload(payload), reply=reply, finished_at=time.time()))
        requests.append(reply)
        choice = previous.parsed(reply, permitted)
        if stage < 2:
            proposals.append(choice)
            if choice:
                evaluated[choice] = scores[episode['dataset'], episode['split_seed'], choice]
                feedback = dict(candidate=choice, current_validation_nmae=evaluated[choice])
            else:
                feedback = dict(error='Invalid JSON, response or proposal; opportunity consumed.')
            action = ('Second proposal: choose an unevaluated method.' if stage == 0 else
                      'Budget complete. Select a final method among the evaluated methods.')
            messages += [dict(role='assistant', content=reply.get('text', '') or '{}'), dict(role='user',
                content=json.dumps(feedback) + '\nEvaluated current validation results: ' + json.dumps(evaluated) +
                        '\n' + action + '\nReturn only candidate JSON.')]
        else:
            final = choice
    return dict(**{k: v for k, v in episode.items() if k != 'initial_messages'}, proposals=proposals,
        evaluated=evaluated, final_choice=final, final_valid=final is not None,
        proposal_valid=sum(c is not None for c in proposals),
        all_service_failure=all(r.get('status') != 'response' for r in requests),
        selected_validation_nmae=evaluated[final] if final else None,
        validation_minimum_choice=min(evaluated, key=evaluated.get))


def run():
    manifest = verify()
    with (OUT / 'run.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert not (OUT / 'started.jsonl').exists(), 'Do not replay requests.'
        scores = {(r['dataset'], r['split_seed'], r['candidate']): r['validation_nmae']
                  for r in core.records(OUT / 'fits.jsonl')}
        done, stopped = [], {}
        with ThreadPoolExecutor(max_workers=2) as pool:
            for model in MODELS:
                episodes = [e for e in manifest['episodes'] if e['model'] == model]
                for position in range(0, len(episodes), 2):
                    futures = [pool.submit(execute, e, manifest, scores) for e in episodes[position:position + 2]]
                    batch = []
                    for future in futures:
                        row = future.result()
                        core.append(OUT / 'runs.jsonl', row)
                        done.append(row)
                        batch.append(row)
                        print(json.dumps({k: row[k] for k in ('episode_id', 'proposals', 'final_choice', 'final_valid')}), flush=True)
                    if position == 0 and all(r['all_service_failure'] for r in batch):
                        stopped[model] = len(episodes) - 2
                        break
        core.write_json(OUT / 'completion.json', dict(finished_at=time.time(), completed_episodes=len(done),
            unrun_episodes=PLANNED_EPISODES - len(done), stopped=stopped,
            manifest_sha256=core.digest(OUT / 'manifest.json'),
            requests_sha256=core.digest(OUT / 'requests.jsonl'), runs_sha256=core.digest(OUT / 'runs.jsonl')))
    analyze()


def analyze():
    import numpy as np
    import pandas as pd
    design, manifest = verify_design(), verify()
    completion = json.loads((OUT / 'completion.json').read_text())
    for name in ('manifest', 'requests', 'runs'):
        suffix = '.json' if name == 'manifest' else '.jsonl'
        assert completion[name + '_sha256'] == core.digest(OUT / (name + suffix))
    requests, starts, runs = [core.records(OUT / n) for n in ('requests.jsonl', 'started.jsonl', 'runs.jsonl')]
    assert len(runs) == len({r['episode_id'] for r in runs}) == completion['completed_episodes']
    assert len(requests) == len(starts) == 3 * len(runs)
    assert {r['request_id'] for r in requests} == {r['request_id'] for r in starts}
    fits = core.records(OUT / 'fits.jsonl')
    validation = {(r['dataset'], r['split_seed'], r['candidate']): r['validation_nmae'] for r in fits}
    final_metrics = {}
    for name in TARGETS:
        y = pd.read_csv(OUT / 'assets' / (name + '.tsv.gz'), sep='\t')['target'].to_numpy(dtype=float)
        for seed in SPLIT_SEEDS:
            split = design['datasets'][name]['splits'][str(seed)]
            for candidate in REGISTRY:
                prediction = np.load(OUT / 'predictions' / f'{name}_{seed}_{candidate}.npy', allow_pickle=False)
                mae = float(np.abs(prediction[split['rows']['validation']:] - y[split['indices']['final']]).mean())
                final_metrics[f'{name}:{seed}:{candidate}'] = dict(mae=mae, nmae=mae / split['target_scale'])
    policies = []
    for name in TARGETS:
        stratum = 'compact' if design['datasets'][name]['features'] <= manifest['portfolio']['feature_count_threshold'] else 'wide'
        pair = manifest['portfolio']['rules'][stratum]['candidates']
        for seed in SPLIT_SEEDS:
            for policy, proposals in (('ridge_baseline', []), ('fixed_forest_svr', ['forest', 'svr']),
                                      ('source_conditional_portfolio', pair),
                                      ('all_validation_budget_unmatched', [c for c in REGISTRY if c != 'ridge'])):
                evaluated = ['ridge', *proposals]
                best = min(evaluated, key=lambda c: validation[name, seed, c])
                policies.append(dict(dataset=name, split_seed=seed, policy=policy, proposals=proposals,
                    final_choice=best, final_nmae=final_metrics[f'{name}:{seed}:{best}']['nmae']))
    for row in runs:
        row['final_nmae'] = final_metrics[f'{row["dataset"]}:{row["split_seed"]}:{row["final_choice"]}']['nmae'] if row['final_valid'] else None
        best = row['validation_minimum_choice']
        row['selected_validator_final_nmae'] = final_metrics[f'{row["dataset"]}:{row["split_seed"]}:{best}']['nmae']
        final = {c: final_metrics[f'{row["dataset"]}:{row["split_seed"]}:{c}']['nmae'] for c in REGISTRY}
        available = min(final[c] for c in row['evaluated'])
        row['search_gap'] = available - min(final.values())
        row['selection_gap'] = row['final_nmae'] - available if row['final_valid'] else None
    summaries = []
    for model in MODELS:
        for name in TARGETS:
            for arm in ARMS:
                group = [r for r in runs if (r['model'], r['dataset'], r['arm']) == (model, name, arm)]
                valid = [r for r in group if r['final_valid']]
                summaries.append(dict(model=model, dataset=name, arm=arm, planned=4, completed=len(group),
                    valid=len(valid), mean_final_nmae=mean(r['final_nmae'] for r in valid) if valid else None,
                    selected=dict(Counter(r['final_choice'] for r in valid)),
                    proposal_valid=sum(r['proposal_valid'] for r in group)))
    core.write_json(OUT / 'analysis.json', dict(completed_episodes=len(runs), planned_episodes=PLANNED_EPISODES,
        calls=len(requests), fits=PLANNED_FITS, final_valid=sum(r['final_valid'] for r in runs), rows=runs,
        summaries=summaries, final_metrics=final_metrics, policies=policies, completion=completion,
        source_hashes={**manifest['source_hashes'], **{str((OUT / name).relative_to(core.REPO)): core.digest(OUT / name)
            for name in ('design.json', 'manifest.json', 'fits.jsonl', 'started.jsonl', 'requests.jsonl', 'runs.jsonl', 'completion.json')}}))
    print(json.dumps(dict(completed=len(runs), calls=len(requests), delivered=sum(r['final_valid'] for r in runs))), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('prepare', 'fit', 'run', 'analyze'))
    action = parser.parse_args().action
    {'prepare': prepare, 'fit': fit, 'run': run, 'analyze': analyze}[action]()
