#!/usr/bin/env python3
"""Complete existing no-retrieval controls and compare all three FIRE test sets."""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import socket
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import run_fire_factool_comparison as control
import run_fire_pilot as pilot

FIRE = pilot.PROJECT / 'artifacts/fire-serper-reproduction-20261014'
PREVIOUS = control.ROOT
ROOT = FIRE / 'no-retrieval-controls'
DATASETS = ('factool_qa', 'felm_wk', 'bingcheck')


def prepare():
    fire = json.loads((FIRE / 'manifest.json').read_text())
    previous = json.loads((PREVIOUS / 'manifest.json').read_text())
    assert fire['model'] == previous['model'] == 'deepseek'
    assert fire['base_url'] == previous['base_url'] == pilot.BASE
    assert fire['upstream_commit'] == previous['upstream_commit']
    assert fire['datasets']['factool_qa']['sha256'] == previous['dataset_sha256']
    for name, expected in fire['source_hashes'].items():
        assert pilot.sha(pilot.UPSTREAM / name) == expected
    for name, data in fire['datasets'].items():
        assert pilot.sha(pilot.UPSTREAM / 'datasets' / name / 'data.jsonl') == data['sha256']
    manifest = {'tasks': fire['tasks'], 'datasets': fire['datasets'], 'model': fire['model'],
        'base_url': fire['base_url'], 'upstream_commit': fire['upstream_commit'],
        'source_hashes': fire['source_hashes'], 'parameters': fire['parameters'],
        'control_implementation': previous['no_retrieval'],
        'control_source_sha256': pilot.sha(Path(control.__file__)),
        'new_requests_expected': 326, 'reused_factool_controls': 233,
        'primary_metrics': ['accuracy', 'macro_f1', 'false_recall'],
        'comparison': 'Same completed claims; exact paired McNemar tests per dataset and pooled',
        'limitations': ['Single stochastic run per arm, performed at different times',
                       'Control uses must_get_final_answer with empty search history; not the paper No Search baseline',
                       'Author FIRE baseline only; no new EGAB method tested']}
    path = ROOT / 'manifest.json'
    if path.exists():
        assert json.loads(path.read_text()) == manifest
    else:
        pilot.write(path, manifest)
    arms = {'no_retrieval': {}, 'fire_serper': {}}
    for task in manifest['tasks']:
        fire_path = FIRE / 'runs' / task['id'] / 'result.json'
        row = json.loads(fire_path.read_text())
        assert row['status'] == 'completed'
        arms['fire_serper'][task['id']] = row
        folder = PREVIOUS if task['dataset'] == 'factool_qa' else ROOT
        path = folder / 'runs/no_retrieval' / task['id'] / 'result.json'
        if path.exists():
            arms['no_retrieval'][task['id']] = json.loads(path.read_text())
        for arm in arms:
            if task['id'] in arms[arm]:
                result = arms[arm][task['id']]
                assert result['claim'] == task['claim'] and result['label'] == task['label']
                if result['status'] == 'completed':
                    assert result['correct'] == (result['prediction'] == task['label'])
    return manifest, arms


def metrics(rows):
    result = control.metrics(rows)
    tp, tn, fp, fn = (result['confusion'][k] for k in ('tp', 'tn', 'fp', 'fn'))
    ratio = lambda a, b: a / b if b else 0.0
    result.update(true_precision=ratio(tp, tp + fp), true_recall=ratio(tp, tp + fn),
                  true_f1=ratio(2 * tp, 2 * tp + fp + fn),
                  false_precision=ratio(tn, tn + fn), false_f1=ratio(2 * tn, 2 * tn + fp + fn))
    return result


def summarize(manifest, arms):
    def subset(tasks):
        paired_ids = [t['id'] for t in tasks if all(
            t['id'] in arms[a] and arms[a][t['id']]['status'] == 'completed' for a in arms)]
        helped = sum(arms['fire_serper'][i]['correct'] and not arms['no_retrieval'][i]['correct']
                     for i in paired_ids)
        harmed = sum(not arms['fire_serper'][i]['correct'] and arms['no_retrieval'][i]['correct']
                     for i in paired_ids)
        discordant = helped + harmed
        paired_metrics = {a: metrics([arms[a][i] for i in paired_ids]) for a in arms}
        differences = {key: paired_metrics['fire_serper'][key] - paired_metrics['no_retrieval'][key]
                       if paired_ids and paired_metrics['fire_serper'][key] is not None
                       and paired_metrics['no_retrieval'][key] is not None else None
                       for key in ('accuracy', 'macro_f1', 'false_recall')}
        return {'expected_pairs': len(tasks), 'completed_pairs': len(paired_ids),
            'arms': {a: metrics([arms[a][t['id']] for t in tasks if t['id'] in arms[a]]) for a in arms},
            'paired': {'fire_only_correct': helped, 'control_only_correct': harmed,
                'arms_on_same_pairs': paired_metrics, 'differences': differences,
                'mcnemar_exact_two_sided_p': min(1.0, 2 * sum(math.comb(discordant, i)
                    for i in range(min(helped, harmed) + 1)) / 2 ** discordant) if discordant else 1.0}}
    report = {'captured_at': time.time(), 'model': manifest['model'],
        'control': manifest['control_implementation'], 'limitations': manifest['limitations'],
        'new_controls_expected': 326, 'new_controls_completed': sum(
            r['dataset'] != 'factool_qa' and r['status'] == 'completed' for r in arms['no_retrieval'].values()),
        'overall': subset(manifest['tasks']), 'datasets': {
            name: subset([t for t in manifest['tasks'] if t['dataset'] == name]) for name in DATASETS}}
    report['all_pairs_completed'] = report['overall']['completed_pairs'] == len(manifest['tasks'])
    pilot.write(ROOT / 'comparison.json', report)
    return report


def run_control(task, core, proxy):
    folder = ROOT / 'runs/no_retrieval' / task['id']
    for attempt in range(3):
        path = folder / 'result.json'
        if path.exists():
            previous = json.loads(path.read_text())
            if previous['status'] != 'infrastructure_failure':
                return previous
            error = previous.get('error') or {}
            status = error.get('status_code')
            if status is not None and status not in (408, 429, 500, 502, 503, 504):
                return previous
            errors = {str(p.relative_to(folder)): json.loads(p.read_text())
                      for p in folder.glob('calls/*/error.json')}
            pilot.write(folder / 'recoveries' / f'{time.time_ns()}.json',
                        {'result': previous, 'errors': errors})
            path.rename(folder / f'result-infrastructure-{time.time_ns()}.json')
        row = control.direct(task, core, 'deepseek', proxy)
        if row['status'] != 'infrastructure_failure':
            return row
        if attempt < 2:
            time.sleep(2 ** (attempt + 1))
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workers', type=int, default=2)
    args = parser.parse_args()
    assert 1 <= args.workers <= 2
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.environ.get('SLURM_JOB_ID')
    assert os.environ.get('WESTLAKEHPC_API_KEY')
    proxy = os.environ.get('FIRE_PROXY', 'http://127.0.0.1:18487')
    os.environ.update(CUDA_VISIBLE_DEVICES='', HF_HOME=str(pilot.ROOT / 'hf-cache'),
                      HF_HUB_OFFLINE='1', HF_HUB_DISABLE_XET='1')
    for key in ('http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY', 'all_proxy', 'ALL_PROXY'):
        os.environ[key] = proxy
    manifest, arms = prepare()
    control.ROOT = ROOT
    summarize(manifest, arms)
    pending = [t for t in manifest['tasks'] if t['dataset'] != 'factool_qa' and
               (t['id'] not in arms['no_retrieval'] or
                arms['no_retrieval'][t['id']]['status'] == 'infrastructure_failure')]
    pilot.write(ROOT / 'progress.json', {'phase': 'loading_encoder', 'pending': len(pending),
                'host': socket.gethostname(), 'job_id': os.environ['SLURM_JOB_ID']})
    core = pilot.load_core()
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        futures = [executor.submit(run_control, task, core, proxy) for task in pending]
        for future in as_completed(futures):
            row = future.result()
            arms['no_retrieval'][row['id']] = row
            report = summarize(manifest, arms)
            progress = {'phase': 'running', 'id': row['id'], 'status': row['status'],
                        'completed_pairs': report['overall']['completed_pairs'],
                        'new_controls_completed': report['new_controls_completed']}
            pilot.write(ROOT / 'progress.json', progress)
            print(json.dumps(progress), flush=True)
    report = summarize(manifest, arms)
    pilot.write(ROOT / 'progress.json', {'phase': 'finished',
                'all_pairs_completed': report['all_pairs_completed'],
                'completed_pairs': report['overall']['completed_pairs']})
    return 0 if report['all_pairs_completed'] else 3


if __name__ == '__main__':
    raise SystemExit(main())
