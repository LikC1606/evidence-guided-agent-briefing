"""Independently audit frozen coverage-prior episodes and prediction endpoints."""

from collections import Counter
import itertools
import json
from statistics import mean, median

import run_prior_coverage_transfer as study


core, OUT = study.core, study.OUT


def parse(reply, permitted):
    if reply.get('status') != 'response' or reply.get('finish_reason') == 'length':
        return None
    try:
        value = json.loads(reply.get('text', ''))
        if type(value) is dict and set(value) == {'candidate'} and value['candidate'] in permitted:
            return value['candidate']
    except (ValueError, TypeError):
        pass
    return None


def main():
    import numpy as np
    import pandas as pd
    design = json.loads((OUT / 'design.json').read_text())
    manifest = json.loads((OUT / 'manifest.json').read_text())
    analysis = json.loads((OUT / 'analysis.json').read_text())
    completion = json.loads((OUT / 'completion.json').read_text())
    for name, expected in analysis['source_hashes'].items():
        assert core.digest(core.REPO / name) == expected, name
    for name, expected in design['asset_hashes'].items():
        assert core.digest(OUT / name) == expected, name
    fits = core.records(OUT / 'fits.jsonl')
    starts, requests, runs = [core.records(OUT / name) for name in ('started.jsonl', 'requests.jsonl', 'runs.jsonl')]
    assert len(fits) == design['planned_fits'] == 120
    assert core.digest(OUT / 'design.json') == manifest['design_sha256']
    assert core.digest(OUT / 'fits.jsonl') == manifest['fits_sha256']
    assert manifest['source_hashes'] == design['source_hashes']
    for name in ('manifest', 'requests', 'runs'):
        suffix = '.json' if name == 'manifest' else '.jsonl'
        assert core.digest(OUT / (name + suffix)) == completion[name + '_sha256']
    assert len(runs) == completion['completed_episodes'] == analysis['completed_episodes']
    assert len(requests) == len(starts) == len(runs) * 3
    start_map, request_map = [{r['request_id']: r for r in rows} for rows in (starts, requests)]
    assert len(start_map) == len(starts) and len(request_map) == len(requests)
    assert set(start_map) == set(request_map)
    episodes = {e['episode_id']: e for e in manifest['episodes']}
    assert len(episodes) == len(manifest['episodes']) == design['planned_episodes'] == 256
    assert len({r['episode_id'] for r in runs}) == len(runs)
    assert not set(design['sources']) & set(design['targets'])
    assert manifest['frozen_at'] > max(r['finished_at'] for r in fits)
    assert min(r['started_at'] for r in starts) > manifest['frozen_at']
    assert completion['finished_at'] >= max(r['finished_at'] for r in requests)
    fit_map = {(r['dataset'], r['split_seed'], r['candidate']): r for r in fits}
    assert len(fit_map) == len(fits)
    shared_contexts = {}
    for episode in episodes.values():
        assert core.hash_payload(episode) == manifest['episode_hashes'][episode['episode_id']]
        assert episode['initial_messages'][0] == dict(role='system', content=study.SYSTEM)
        text = episode['initial_messages'][1]['content']
        context, material = text.split('\nSource material:\n', 1)
        assert material == manifest['material_texts'][episode['arm']] + '\nFirst proposal: choose an unevaluated method.'
        identity = (episode['model'], episode['dataset'], episode['split_seed'], episode['draw'])
        assert shared_contexts.setdefault(identity, context) == context
    audited_rows = []
    for run in runs:
        episode = episodes[run['episode_id']]
        messages = episode['initial_messages'].copy()
        evaluated = {'ridge': fit_map[run['dataset'], run['split_seed'], 'ridge']['validation_nmae']}
        assert evaluated['ridge'] == episode['baseline_validation_nmae']
        proposals, final = [], None
        for stage in range(3):
            key = f'{run["episode_id"]}:{stage}'
            request, start = request_map[key], start_map[key]
            payload = dict(model=run['model'], **manifest['parameters'], messages=messages)
            assert request['payload'] == payload
            assert request['payload_sha256'] == start['payload_sha256'] == core.hash_payload(payload)
            assert start['started_at'] <= request['finished_at'] <= completion['finished_at']
            if stage:
                assert start['started_at'] >= request_map[f'{run["episode_id"]}:{stage - 1}']['finished_at']
            permitted = [c for c in study.REGISTRY if c not in evaluated] if stage < 2 else list(evaluated)
            choice = parse(request['reply'], permitted)
            if stage < 2:
                proposals.append(choice)
                if choice:
                    evaluated[choice] = fit_map[run['dataset'], run['split_seed'], choice]['validation_nmae']
                    feedback = dict(candidate=choice, current_validation_nmae=evaluated[choice])
                else:
                    feedback = dict(error='Invalid JSON, response or proposal; opportunity consumed.')
                action = ('Second proposal: choose an unevaluated method.' if stage == 0 else
                          'Budget complete. Select a final method among the evaluated methods.')
                messages += [dict(role='assistant', content=request['reply'].get('text', '') or '{}'),
                    dict(role='user', content=json.dumps(feedback) + '\nEvaluated current validation results: ' +
                         json.dumps(evaluated) + '\n' + action + '\nReturn only candidate JSON.')]
            else:
                final = choice
        assert run['evaluated'] == evaluated and run['proposals'] == proposals and run['final_choice'] == final
        assert run['final_valid'] == (final is not None)
        assert run['proposal_valid'] == sum(c is not None for c in proposals)
        assert run['validation_minimum_choice'] == min(evaluated, key=evaluated.get)
        audited_rows.append(run)
    for name, meta in design['datasets'].items():
        frame = pd.read_csv(OUT / 'assets' / (name + '.tsv.gz'), sep='\t')
        y, x = frame.pop('target').to_numpy(dtype=float), frame.to_numpy(dtype=float)
        groups = [core.hash_payload(r.tolist()) for r in x]
        assert x.shape == (meta['rows'], meta['features'])
        for seed, split in meta['splits'].items():
            seen_groups, seen_indices = set(), set()
            for partition, indices in split['indices'].items():
                current = {groups[i] for i in indices}
                assert not current & seen_groups and not set(indices) & seen_indices
                assert len(indices) == split['rows'][partition]
                assert len(current) == split['group_counts'][partition]
                seen_groups.update(current)
                seen_indices.update(indices)
            assert len(seen_indices) == len(y)
            assert abs(float(np.std(y[split['indices']['train']])) - split['target_scale']) < 1e-12
            n = split['rows']['validation']
            for candidate in study.REGISTRY:
                fit = fit_map[name, int(seed), candidate]
                path = OUT / fit['prediction_file']
                assert core.digest(path) == fit['prediction_sha256']
                prediction = np.load(path, allow_pickle=False)
                assert prediction.shape == (n + split['rows']['final'],) and np.isfinite(prediction).all()
                score = float(np.abs(prediction[:n] - y[split['indices']['validation']]).mean() / split['target_scale'])
                assert abs(score - fit['validation_nmae']) < 1e-12
                if name in design['targets']:
                    mae = float(np.abs(prediction[n:] - y[split['indices']['final']]).mean())
                    metric = analysis['final_metrics'][f'{name}:{seed}:{candidate}']
                    assert abs(mae - metric['mae']) < 1e-12 and abs(mae / split['target_scale'] - metric['nmae']) < 1e-12
    threshold = median(design['datasets'][name]['features'] for name in design['sources'])
    assert threshold == manifest['portfolio']['feature_count_threshold']
    assert len(manifest['source_table']) == len(design['sources']) == 8
    for row in manifest['source_table']:
        name = row['dataset']
        table = {c: fit_map[name, study.SPLIT_SEEDS[0], c]['validation_nmae'] for c in study.REGISTRY}
        assert row['validation_nmae'] == table and row['winner'] == min(table, key=table.get)
        assert row['features'] == design['datasets'][name]['features']
    caveat = ('Historical source-validation evidence under the exact registry and normalized MAE. '
              'Lower is better; neither source rankings nor feature-count strata guarantee target transfer. '
              'Numeric encodings and random whole-feature-group splits are used.')
    winner_rows = [{**{k: v for k, v in r.items() if k != 'validation_nmae'},
                    'winner_validation_nmae': r['validation_nmae'][r['winner']]} for r in manifest['source_table']]
    assert manifest['material_texts'] == dict(N='No source evidence supplied.',
        W=caveat + '\n' + json.dumps(winner_rows), F=caveat + '\n' + json.dumps(manifest['source_table']),
        C=caveat + '\n' + json.dumps(manifest['portfolio']))
    for stratum, rule in manifest['portfolio']['rules'].items():
        group = [name for name in design['sources'] if (
            'compact' if design['datasets'][name]['features'] <= threshold else 'wide') == stratum]
        if len(group) < 2:
            group = list(design['sources'])
        assert group == rule['source_datasets']
        comparisons = [dict(candidates=list(pair), coverage_nmae=mean(
            min(fit_map[name, study.SPLIT_SEEDS[0], c]['validation_nmae'] for c in ('ridge', *pair))
            for name in group)) for pair in itertools.combinations(study.REGISTRY[1:], 2)]
        assert comparisons == rule['all_pairs']
        best = min(comparisons, key=lambda r: r['coverage_nmae'])
        assert best['candidates'] == rule['candidates'] and best['coverage_nmae'] == rule['coverage_nmae']
    analysis_rows = {r['episode_id']: r for r in analysis['rows']}
    for row in runs:
        result = analysis_rows[row['episode_id']]
        scores = {c: analysis['final_metrics'][f'{row["dataset"]}:{row["split_seed"]}:{c}']['nmae'] for c in study.REGISTRY}
        available = min(scores[c] for c in row['evaluated'])
        assert abs(result['search_gap'] - (available - min(scores.values()))) < 1e-12
        if row['final_valid']:
            assert result['final_nmae'] == scores[row['final_choice']]
            assert abs(result['selection_gap'] - (scores[row['final_choice']] - available)) < 1e-12
        else:
            assert result['final_nmae'] is None and result['selection_gap'] is None
    assert len(analysis['policies']) == 8 * 2 * 4
    assert len({(p['dataset'], p['split_seed'], p['policy']) for p in analysis['policies']}) == len(analysis['policies'])
    for policy in analysis['policies']:
        name, seed = policy['dataset'], policy['split_seed']
        if policy['policy'] == 'source_conditional_portfolio':
            stratum = 'compact' if design['datasets'][name]['features'] <= threshold else 'wide'
            assert policy['proposals'] == manifest['portfolio']['rules'][stratum]['candidates']
        else:
            expected = {'ridge_baseline': [], 'fixed_forest_svr': ['forest', 'svr'],
                        'all_validation_budget_unmatched': list(study.REGISTRY[1:])}[policy['policy']]
            assert policy['proposals'] == expected
        best = min(['ridge', *policy['proposals']], key=lambda c: fit_map[name, seed, c]['validation_nmae'])
        assert best == policy['final_choice']
        assert policy['final_nmae'] == analysis['final_metrics'][f'{name}:{seed}:{best}']['nmae']
    summaries, contrasts, task_rows = [], [], []
    for model in study.MODELS:
        for arm in study.ARMS:
            group = [r for r in analysis['rows'] if r['model'] == model and r['arm'] == arm]
            complete = []
            for name in study.TARGETS:
                task = [r for r in group if r['dataset'] == name]
                valid = [r for r in task if r['final_valid']]
                task_rows.append(dict(model=model, dataset=name, arm=arm, planned=4, completed=len(task),
                    valid=len(valid), final_nmae=mean(r['final_nmae'] for r in valid) if valid else None,
                    search_gap=mean(r['search_gap'] for r in task) if task else None,
                    selection_gap=mean(r['selection_gap'] for r in valid) if valid else None))
                if len(task) == 4 and all(r['final_valid'] for r in task):
                    complete.append(mean(r['final_nmae'] for r in task))
            summaries.append(dict(model=model, arm=arm, planned=32, completed=len(group),
                delivered=sum(r['final_valid'] for r in group), valid_proposals=sum(r['proposal_valid'] for r in group),
                first_choices=dict(Counter(r['proposals'][0] for r in group)), complete_datasets=len(complete),
                mean_final_nmae=mean(complete) if complete else None,
                final_validator_disagreements=sum(r['final_valid'] and r['final_choice'] != r['validation_minimum_choice'] for r in group)))
        for comparison in ('N', 'W', 'F'):
            tasks = []
            for name in study.TARGETS:
                arm_rows = {arm: [r for r in analysis['rows'] if
                    (r['model'], r['dataset'], r['arm']) == (model, name, arm)] for arm in ('C', comparison)}
                if all(len(rows) == 4 and all(r['final_valid'] for r in rows) for rows in arm_rows.values()):
                    tasks.append(dict(dataset=name, delta=mean(r['final_nmae'] for r in arm_rows['C']) -
                                      mean(r['final_nmae'] for r in arm_rows[comparison])))
            family_values = {}
            for task in tasks:
                family = next((k for k, names in design['related_target_families'].items() if task['dataset'] in names), task['dataset'])
                family_values.setdefault(family, []).append(task['delta'])
            contrasts.append(dict(model=model, contrast='C-' + comparison, complete_datasets=len(tasks),
                planned_datasets=8, mean_delta=mean(t['delta'] for t in tasks) if tasks else None,
                family_collapsed_mean=mean(mean(v) for v in family_values.values()) if family_values else None,
                win=sum(t['delta'] < -1e-12 for t in tasks), tie=sum(abs(t['delta']) <= 1e-12 for t in tasks),
                loss=sum(t['delta'] > 1e-12 for t in tasks), tasks=tasks))
    policy_totals = [dict(policy=policy, mean_final_nmae=mean(r['final_nmae'] for r in analysis['policies']
                    if r['policy'] == policy)) for policy in sorted({r['policy'] for r in analysis['policies']})]
    adherence = []
    for model in study.MODELS:
        for stratum in ('compact', 'wide'):
            group = [r for r in runs if r['model'] == model and r['arm'] == 'C' and
                     ('compact' if design['datasets'][r['dataset']]['features'] <= threshold else 'wide') == stratum]
            pair = manifest['portfolio']['rules'][stratum]['candidates']
            adherence.append(dict(model=model, stratum=stratum, planned=len(group),
                                  exact_pair=sum(set(r['proposals']) == set(pair) for r in group),
                                  delivered=sum(r['final_valid'] for r in group)))
    tied_portfolios = []
    compact = manifest['portfolio']['rules']['compact']
    for comparison in compact['all_pairs']:
        if comparison['coverage_nmae'] != compact['coverage_nmae']:
            continue
        task_values = []
        for name in study.TARGETS:
            pair = comparison['candidates'] if design['datasets'][name]['features'] <= threshold else manifest['portfolio']['rules']['wide']['candidates']
            values = []
            for seed in study.SPLIT_SEEDS:
                selected = min(['ridge', *pair], key=lambda c: fit_map[name, seed, c]['validation_nmae'])
                values.append(analysis['final_metrics'][f'{name}:{seed}:{selected}']['nmae'])
            task_values.append(dict(dataset=name, final_nmae=mean(values)))
        tied_portfolios.append(dict(compact_pair=comparison['candidates'],
            wide_pair=manifest['portfolio']['rules']['wide']['candidates'],
            mean_final_nmae=mean(r['final_nmae'] for r in task_values), tasks=task_values,
            retrospective=True))
    rule_tasks = []
    for name in study.TARGETS:
        scores = {p: mean(r['final_nmae'] for r in analysis['policies'] if r['dataset'] == name and r['policy'] == p)
                  for p in ('source_conditional_portfolio', 'fixed_forest_svr')}
        rule_tasks.append(dict(dataset=name, delta=scores['source_conditional_portfolio'] - scores['fixed_forest_svr']))
    family_rule_deltas = {}
    for row in rule_tasks:
        family = next((k for k, names in design['related_target_families'].items() if row['dataset'] in names), row['dataset'])
        family_rule_deltas.setdefault(family, []).append(row['delta'])
    rule_contrast = dict(mean_delta=mean(r['delta'] for r in rule_tasks),
        family_collapsed_mean=mean(mean(v) for v in family_rule_deltas.values()),
        win=sum(r['delta'] < -1e-12 for r in rule_tasks), tie=sum(abs(r['delta']) <= 1e-12 for r in rule_tasks),
        loss=sum(r['delta'] > 1e-12 for r in rule_tasks), tasks=rule_tasks)
    usage = {key: sum(r['reply'].get('usage', {}).get(key, 0) for r in requests)
             for key in ('prompt_tokens', 'completion_tokens')}
    policy_contrasts = []
    for model in study.MODELS:
        for arm in study.ARMS:
            complete = [r for r in task_rows if r['model'] == model and r['arm'] == arm and r['valid'] == 4]
            for policy in ('fixed_forest_svr', 'source_conditional_portfolio'):
                differences = []
                for task in complete:
                    rule = [r for r in analysis['policies'] if r['dataset'] == task['dataset'] and r['policy'] == policy]
                    assert len(rule) == 2
                    differences.append(dict(dataset=task['dataset'], delta=task['final_nmae'] - mean(r['final_nmae'] for r in rule)))
                policy_contrasts.append(dict(model=model, arm=arm, comparison=policy, complete_datasets=len(complete),
                    planned_datasets=8, mean_agent_minus_rule=mean(r['delta'] for r in differences) if differences else None,
                    tasks=differences))
    source_hashes = dict(analysis['source_hashes'])
    source_hashes.update({str((OUT / name).relative_to(core.REPO)): expected
                         for name, expected in design['asset_hashes'].items()})
    source_hashes.update({str((OUT / r['prediction_file']).relative_to(core.REPO)): r['prediction_sha256'] for r in fits})
    source_hashes[str((OUT / 'analysis.json').relative_to(core.REPO))] = core.digest(OUT / 'analysis.json')
    core.write_json(OUT / 'episode_and_endpoint_audit.json', dict(status='passed_zero_calls_zero_fits',
        episodes=len(runs), requests=len(requests), final_valid=sum(r['final_valid'] for r in runs),
        arm_totals=summaries, task_rows=task_rows, contrasts=contrasts, policy_totals=policy_totals,
        agent_policy_contrasts=policy_contrasts, adherence=adherence, tied_portfolio_sensitivity=tied_portfolios,
        conditional_rule_minus_fixed=rule_contrast, usage=usage, source_hashes=source_hashes,
        limitations='Finite fixed registry; deliberately selected related tasks; source strata do not establish causal applicability. '
                    'Contrasts require full draw/split delivery; final minima are diagnostic only.'))
    print(json.dumps(dict(status='passed_zero_calls_zero_fits', episodes=len(runs), requests=len(requests),
        arm_totals=summaries, contrasts=[{k: v for k, v in r.items() if k != 'tasks'} for r in contrasts],
        policy_totals=policy_totals)), flush=True)


if __name__ == '__main__':
    main()
