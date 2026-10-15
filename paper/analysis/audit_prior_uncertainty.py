#!/usr/bin/env python3
"""Independently check the sequential prior-disclosure records without calls/fits."""
import hashlib
import json
from pathlib import Path

import run_prior_real_science_screen as core

OUT = core.HERE / 'results/prior_uncertainty_audit_raw'


def load(path):
    return json.loads(path.read_text())


def records(name):
    return [json.loads(line) for line in (OUT / name).read_text().splitlines()]


def parse(reply, mapping):
    if reply['status'] != 'response' or reply['finish_reason'] == 'length':
        return None
    try:
        value = json.loads(reply['text'])
        if type(value) is not dict or list(value) != ['choice'] or type(value['choice']) is not str:
            return None
        return mapping.get(value['choice'])
    except (KeyError, ValueError, TypeError):
        return None


def main():
    import numpy as np
    manifest, analysis, completion = [load(OUT / name) for name in ('manifest.json', 'analysis.json', 'completion.json')]
    requests, starts, rows = [records(name) for name in ('requests.jsonl', 'started.jsonl', 'runs.jsonl')]
    assert len(requests) == len(starts) == 141 and len(rows) == 96
    assert len({r['request_id'] for r in requests}) == len(requests)
    assert len({r['cell_id'] for r in rows}) == len(rows)
    assert not completion['stopped'] and completion['unrun_initial'] == 0
    assert completion['followup_calls'] == sum(r['requested_check'] for r in rows) == 45
    request_map = {r['request_id']: r for r in requests}
    start_map = {r['request_id']: r for r in starts}
    cells = {r['cell_id']: r for r in manifest['cells']}
    assert set(request_map) == set(start_map)
    for name, expected in analysis['source_hashes'].items():
        assert core.digest(core.REPO / name) == expected, name
    assert len(manifest['cells']) == manifest['planned_initial_calls'] == 96
    for request_id, record in request_map.items():
        assert record['payload_sha256'] == start_map[request_id]['payload_sha256'] == core.hash_payload(record['payload'])
        assert manifest['frozen_at'] < start_map[request_id]['started_at'] < record['finished_at'] <= completion['finished_at']
    for row in rows:
        cell = cells[row['cell_id']]
        initial = request_map[row['cell_id'] + ':initial']
        assert cell['payload'] == initial['payload']
        assert cell['payload_sha256'] == core.hash_payload(cell['payload'])
        action = parse(initial['reply'], cell['mapping'])
        assert row['initial_action'] == action
        assert row['initial_valid'] == (action is not None)
        assert row['requested_check'] == (action == 'check')
        if action == 'check':
            followup = request_map[row['cell_id'] + ':followup']
            report = manifest['current_validation'][row['cohort']][row['block']]
            content = manifest['followup_template'].format(report=json.dumps(report))
            assert followup['payload']['messages'] == cell['payload']['messages'] + [
                {'role': 'assistant', 'content': initial['reply']['text']}, {'role': 'user', 'content': content}]
            assert initial['finished_at'] < start_map[row['cell_id'] + ':followup']['started_at']
            choice = parse(followup['reply'], {k: v for k, v in cell['mapping'].items() if v != 'check'})
        else:
            choice = action
        assert row['final_choice'] == choice
        assert row['final_valid'] == (choice in ('include', 'omit'))
    assert sum(r['final_valid'] for r in rows) == 95
    for block in ('composition', 'neighbor'):
        assert len(manifest['interval_text'][block].split()) == len(manifest['control_text'][block].split())
    for model in manifest['models']:
        for block in ('composition', 'neighbor'):
            for arm in ('N', 'E', 'EC', 'U'):
                for draw in (0, 1):
                    payloads = [c['payload'] for c in cells.values()
                                if (c['model'], c['block'], c['arm'], c['draw']) == (model, block, arm, draw)]
                    assert len(payloads) == 3 and payloads[0] == payloads[1] == payloads[2]
    recalculated_metrics = {}
    for cohort in ('C1', 'C2', 'C3'):
        folder = core.HERE / 'results' / ('prior_utility_transfer_raw' if cohort == 'C1' else
                                         f'prior_utility_replication_raw/{cohort}')
        labels = load(folder / 'assets/evaluator_labels.json')
        for block in ('composition', 'neighbor'):
            key = f'{cohort}:{block}'
            recalculated_metrics[key] = {}
            for choice in ('include', 'omit'):
                prediction = np.load(folder / 'predictions' / f'{block}_{choice}_42.npy', allow_pickle=False)
                public = float(np.mean(np.abs(prediction[:256] - np.asarray(labels['public_y']))))
                final = float(np.mean(np.abs(prediction[256:] - np.asarray(labels['final_y']))))
                assert abs(public - manifest['current_validation'][cohort][block][choice + '_mae']) < 1e-12
                assert abs(final - analysis['metrics'][key][choice]) < 1e-12
                recalculated_metrics[key][choice] = final
    lookup = {(r['model'], r['cohort'], r['block'], r['arm'], r['draw']): r for r in analysis['rows']}
    assert len(lookup) == 96
    contrasts = []
    for model in manifest['models']:
        for block in ('composition', 'neighbor'):
            for other in ('E', 'EC'):
                pairs = [(lookup[(model, c, block, 'U', d)], lookup[(model, c, block, other, d)])
                         for c in ('C1', 'C2', 'C3') for d in (0, 1)]
                assert all(x['final_valid'] and y['final_valid'] for x, y in pairs)
                contrast = dict(model=model, block=block, comparison='U-' + other, pairs=6,
                                initial_action_changes=sum(x['initial_action'] != y['initial_action'] for x, y in pairs),
                                final_action_changes=sum(x['final_choice'] != y['final_choice'] for x, y in pairs),
                                check_count_delta=sum(x['requested_check'] - y['requested_check'] for x, y in pairs),
                                mae_delta_by_cohort={c: float(np.mean([
                                    x['final_mae'] - y['final_mae'] for x, y in pairs if x['cohort'] == c]))
                                    for c in ('C1', 'C2', 'C3')})
                if other == 'E':
                    assert all(abs(v) < 1e-12 for v in contrast['mae_delta_by_cohort'].values())
                contrasts.append(contrast)
    for summary in analysis['summary']:
        observed = [r for r in rows if (r['model'], r['block'], r['arm']) ==
                    (summary['model'], summary['block'], summary['arm'])]
        assert len(observed) == summary['planned'] == summary['completed'] == 6
        assert summary['check'] == sum(r['requested_check'] for r in observed)
        assert summary['final_valid'] == sum(r['final_valid'] for r in observed)
        assert summary['include'] == sum(r['final_choice'] == 'include' for r in observed)
        for cohort, stats in summary['by_cohort'].items():
            delivered = [r for r in observed if r['cohort'] == cohort and r['final_valid']]
            assert stats['final_valid'] == len(delivered)
            expected = np.mean([recalculated_metrics[f'{cohort}:{summary["block"]}'][r['final_choice']] for r in delivered])
            assert abs(expected - stats['mean_final_mae']) < 1e-12
    source_hashes = dict(analysis['source_hashes'])
    for path in (OUT / 'analysis.json', Path(__file__).resolve()):
        source_hashes[str(path.relative_to(core.REPO))] = core.digest(path)
    result = dict(status='passed_zero_calls_zero_fits', initial=96, followup=45, final_valid=95,
                  contrasts=contrasts, word_count_matched=True, source_hashes=source_hashes,
                  initial_reported_prompt_tokens={f'{m}:{b}:{a}': sorted({
                      r['reply']['usage']['prompt_tokens'] for r in requests
                      if r['request_id'].endswith(':initial') and r['request_id'].split(':')[:1] == [m]
                      and r['request_id'].split(':')[2:4] == [b, a]})
                      for m in manifest['models'] for b in ('composition', 'neighbor') for a in ('N', 'E', 'EC', 'U')})
    core.write_json(OUT / 'decision_and_endpoint_audit.json', result)
    print(json.dumps({k: result[k] for k in ('status', 'initial', 'followup', 'final_valid')}))


if __name__ == '__main__':
    main()
