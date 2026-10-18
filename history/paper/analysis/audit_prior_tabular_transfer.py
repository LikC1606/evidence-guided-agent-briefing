#!/usr/bin/env python3
"""Audit fixed model-search episodes, endpoint provenance and paired contrasts."""
from collections import Counter
import json
from pathlib import Path
import statistics

import run_prior_tabular_transfer as study

core, OUT = study.core, study.OUT


def read(name):
    return json.loads((OUT / name).read_text())


def parse(reply, permitted):
    if reply.get('status') != 'response' or reply.get('finish_reason') == 'length':
        return None
    try:
        value = json.loads(reply.get('text', ''))
        if type(value) is dict and list(value) == ['candidate'] and type(value['candidate']) is str:
            return value['candidate'] if value['candidate'] in permitted else None
    except (ValueError, TypeError):
        pass
    return None


def main():
    import numpy as np
    import pandas as pd
    design, manifest, analysis = [read(n) for n in ('design.json', 'manifest.json', 'analysis.json')]
    completion = read('completion.json')
    study.verify()
    fits, requests, starts, runs = [core.records(OUT / n) for n in
                                   ('fits.jsonl', 'requests.jsonl', 'started.jsonl', 'runs.jsonl')]
    assert len(fits) == len({(f['dataset'], f['split_seed'], f['candidate']) for f in fits}) == 140
    assert len(runs) == len({r['episode_id'] for r in runs}) == completion['completed_episodes']
    assert len(requests) == len(starts) == 3 * len(runs)
    assert len({r['request_id'] for r in requests}) == len(requests)
    assert set(r['request_id'] for r in requests) == set(r['request_id'] for r in starts)
    assert all(design['frozen_at'] < f['started_at'] <= f['finished_at'] < manifest['frozen_at']
               and f['cpu_affinity_count'] == 1 for f in fits)
    request_map = {r['request_id']: r for r in requests}
    start_map = {r['request_id']: r for r in starts}
    fit_map = {(f['dataset'], f['split_seed'], f['candidate']): f for f in fits}
    initial_map = {e['episode_id']: e for e in manifest['episodes']}
    run_map = {r['episode_id']: r for r in runs}
    analyzed = {r['episode_id']: r for r in analysis['rows']}
    assert set(analyzed) == set(run_map)
    for name, expected in analysis['source_hashes'].items():
        assert core.digest(core.REPO / name) == expected, name
    for request_id, record in request_map.items():
        assert record['payload_sha256'] == start_map[request_id]['payload_sha256'] == core.hash_payload(record['payload'])
        assert manifest['frozen_at'] < start_map[request_id]['started_at'] < record['finished_at'] <= completion['finished_at']
    for row in runs:
        episode = initial_map[row['episode_id']]
        messages = episode['initial_messages'].copy()
        evaluated = {'ridge': episode['baseline_validation_nmae']}
        proposals = []
        previous_finished = None
        for stage in range(3):
            request_id = f'{row["episode_id"]}:{stage}'
            record = request_map[request_id]
            assert record['payload']['messages'] == messages
            assert record['payload']['model'] == row['model']
            assert {k: record['payload'][k] for k in study.PARAMETERS} == study.PARAMETERS
            if previous_finished is not None:
                assert previous_finished < start_map[request_id]['started_at']
            previous_finished = record['finished_at']
            permitted = [c for c in study.REGISTRY if c not in evaluated] if stage < 2 else list(evaluated)
            choice = parse(record['reply'], permitted)
            if stage < 2:
                proposals.append(choice)
                if choice:
                    score = fit_map[(row['dataset'], row['split_seed'], choice)]['validation_nmae']
                    evaluated[choice] = score
                    feedback = dict(candidate=choice, current_validation_nmae=score)
                else:
                    feedback = dict(error='Invalid JSON, response or proposal; opportunity consumed.')
                command = ('Second proposal: choose an unevaluated method.' if stage == 0 else
                           'Budget complete. Select a final method among the evaluated methods.')
                messages += [dict(role='assistant', content=record['reply'].get('text', '') or '{}'),
                             dict(role='user', content=json.dumps(feedback) +
                                  '\nEvaluated current validation results: ' + json.dumps(evaluated) +
                                  '\n' + command + '\nReturn only candidate JSON.')]
            else:
                assert row['final_choice'] == choice
        assert row['proposals'] == proposals and row['evaluated'] == evaluated
        assert row['proposal_valid'] == sum(x is not None for x in proposals)
        assert row['final_valid'] == (row['final_choice'] is not None)
        assert row['validation_minimum_choice'] == min(evaluated, key=evaluated.get)
    for name, meta in design['datasets'].items():
        frame = pd.read_csv(OUT / 'assets' / (name + '.tsv.gz'), sep='\t')
        y = frame.pop('target').to_numpy(dtype=float)
        x = frame.to_numpy(dtype=float)
        assert x.shape == (meta['rows'], meta['features'])
        assert np.isnan(x).sum() == meta['missing_feature_values']
        groups = [core.hash_payload(r.tolist()) for r in x]
        for seed, split in meta['splits'].items():
            seen_groups, seen_indices = set(), set()
            for partition, indices in split['indices'].items():
                current = {groups[i] for i in indices}
                assert not current & seen_groups and not set(indices) & seen_indices
                seen_groups.update(current)
                seen_indices.update(indices)
                assert len(indices) == split['rows'][partition]
            assert len(seen_indices) == len(y)
            assert abs(np.std(y[split['indices']['train']]) - split['target_scale']) < 1e-12
            for candidate in study.REGISTRY:
                fit = fit_map[(name, int(seed), candidate)]
                path = OUT / fit['prediction_file']
                assert core.digest(path) == fit['prediction_sha256']
                prediction = np.load(path, allow_pickle=False)
                n = split['rows']['validation']
                expected = float(np.abs(prediction[:n] - y[split['indices']['validation']]).mean() / split['target_scale'])
                assert abs(expected - fit['validation_nmae']) < 1e-12
                if name in study.TARGETS:
                    error = float(np.abs(prediction[n:] - y[split['indices']['final']]).mean())
                    metric = analysis['final_metrics'][f'{name}:{seed}:{candidate}']
                    assert abs(metric['mae'] - error) < 1e-12
                    assert abs(metric['nmae'] - error / split['target_scale']) < 1e-12
    for row in analysis['rows']:
        if row['final_valid']:
            key = f'{row["dataset"]}:{row["split_seed"]}:{row["final_choice"]}'
            assert abs(row['final_nmae'] - analysis['final_metrics'][key]['nmae']) < 1e-12
        else:
            assert row['final_nmae'] is None
        key = f'{row["dataset"]}:{row["split_seed"]}:{row["validation_minimum_choice"]}'
        assert abs(row['selected_validator_final_nmae'] - analysis['final_metrics'][key]['nmae']) < 1e-12
    task_rows, contrasts = [], []
    summaries = {(r['model'], r['dataset'], r['arm']): r for r in analysis['summaries']}
    for model in study.MODELS:
        for dataset in study.TARGETS:
            for arm in study.ARMS:
                group = [r for r in analysis['rows'] if (r['model'], r['dataset'], r['arm']) == (model, dataset, arm)]
                valid = [r for r in group if r['final_valid']]
                summary = summaries[(model, dataset, arm)]
                assert len(group) == summary['completed'] and len(valid) == summary['valid']
                if valid:
                    assert abs(statistics.mean(r['final_nmae'] for r in valid) - summary['mean_final_nmae']) < 1e-12
                for seed in study.SPLIT_SEEDS:
                    split_group = [r for r in valid if r['split_seed'] == seed]
                    task_rows.append(dict(model=model, dataset=dataset, arm=arm, split_seed=seed,
                        planned=2, valid=len(split_group),
                        final_nmae=statistics.mean(r['final_nmae'] for r in split_group) if split_group else None))
            for left, right in (('W', 'N'), ('F', 'N'), ('F', 'W')):
                pairs = []
                for seed in study.SPLIT_SEEDS:
                    for draw in (0, 1):
                        ids = [f'{model}:{dataset}:{seed}:{a}:{draw}' for a in (left, right)]
                        if not all(k in analyzed for k in ids):
                            continue
                        a, b = [analyzed[k] for k in ids]
                        if a['final_valid'] and b['final_valid']:
                            pairs.append(dict(split_seed=seed, draw=draw,
                                nmae_delta=a['final_nmae'] - b['final_nmae'],
                                selected_validator_delta=a['selected_validator_final_nmae'] - b['selected_validator_final_nmae'],
                                first_proposal_changed=a['proposals'][0] != b['proposals'][0],
                                final_choice_changed=a['final_choice'] != b['final_choice']))
                contrasts.append(dict(model=model, dataset=dataset, contrast=left + '-' + right,
                                      matched_delivered=len(pairs), planned_pairs=4,
                                      mean_nmae_delta=statistics.mean(p['nmae_delta'] for p in pairs) if pairs else None,
                                      pairs=pairs))
    macro = []
    for model in study.MODELS:
        for contrast in ('W-N', 'F-N', 'F-W'):
            group = [r for r in contrasts if r['model'] == model and r['contrast'] == contrast
                     and r['matched_delivered'] == 4]
            deltas = [r['mean_nmae_delta'] for r in group]
            family = {}
            for r in group:
                family.setdefault('insurance' if r['dataset'].startswith('auto_insurance_') else r['dataset'], []).append(r['mean_nmae_delta'])
            macro.append(dict(model=model, contrast=contrast, complete_datasets=len(group), planned_datasets=12,
                              mean_delta=statistics.mean(deltas) if deltas else None,
                              win=sum(v < -1e-12 for v in deltas), tie=sum(abs(v) <= 1e-12 for v in deltas),
                              loss=sum(v > 1e-12 for v in deltas),
                              insurance_collapsed_mean=statistics.mean(statistics.mean(v) for v in family.values()) if family else None))
    usage = dict(prompt_tokens=sum(r['reply'].get('usage', {}).get('prompt_tokens', 0) for r in requests),
                 completion_tokens=sum(r['reply'].get('usage', {}).get('completion_tokens', 0) for r in requests),
                 response_models=dict(Counter(r['reply'].get('body', {}).get('model') for r in requests)),
                 service_status=dict(Counter(r['reply'].get('status') for r in requests)))
    source_hashes = dict(analysis['source_hashes'])
    source_hashes.update({str((OUT / f['prediction_file']).relative_to(core.REPO)): f['prediction_sha256'] for f in fits})
    for path in (OUT / 'analysis.json', Path(__file__).resolve()):
        source_hashes[str(path.relative_to(core.REPO))] = core.digest(path)
    arm_totals = []
    for model in study.MODELS:
        for arm in study.ARMS:
            group = [r for r in analysis['rows'] if (r['model'], r['arm']) == (model, arm)]
            complete_tasks = [s for s in analysis['summaries'] if (s['model'], s['arm']) == (model, arm) and s['valid'] == 4]
            arm_totals.append(dict(model=model, arm=arm, planned=48, delivered=sum(r['final_valid'] for r in group),
                valid_proposals=sum(r['proposal_valid'] for r in group),
                first_choices=dict(Counter(r['proposals'][0] for r in group)),
                final_validator_disagreements=sum(r['final_valid'] and r['final_choice'] != r['validation_minimum_choice'] for r in group),
                complete_tasks=len(complete_tasks),
                complete_task_mean_nmae=statistics.mean(s['mean_final_nmae'] for s in complete_tasks) if complete_tasks else None))
    policy_totals = []
    for name in ('ridge_baseline', 'fixed_forest_svr', 'source_winner_vote', 'source_full_mean', 'all_validation_budget_unmatched'):
        group = [r for r in analysis['policies'] if r['policy'] == name]
        assert len(group) == 24
        policy_totals.append(dict(policy=name, tasks=12, splits=24,
                                 mean_final_nmae=statistics.mean(r['final_nmae'] for r in group),
                                 proposals=group[0]['proposals']))
    audit = dict(status='passed_zero_model_calls_zero_fits', episodes=len(runs), requests=len(requests),
                 final_valid=sum(r['final_valid'] for r in runs), task_rows=task_rows,
                 contrasts=contrasts, macro=macro, arm_totals=arm_totals, policy_totals=policy_totals,
                 usage=usage, source_hashes=source_hashes,
                 limitations='Fixed registry; related datasets; no shared call randomness; split/draw repetitions '
                 'are not new datasets; complete-pair contrasts retain their coverage denominators.')
    core.write_json(OUT / 'episode_and_endpoint_audit.json', audit)
    print(json.dumps({'status': audit['status'], 'episodes': len(runs), 'requests': len(requests),
                      'final_valid': audit['final_valid'], 'macro': macro}), flush=True)


if __name__ == '__main__':
    main()
