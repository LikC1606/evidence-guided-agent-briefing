#!/usr/bin/env python3
"""Paired repaired-agent continuations from identical archived first searches."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import dataclasses
import json
import math
import os
import socket
import threading
import time

from fire_egab_adapter import ProviderUnavailable
from fire_egab_v3_adapter import RepairedEvidenceModel
import run_fire_egab_development as v1
import run_fire_egab_v2 as v2
import run_fire_pilot as pilot
import run_fire_remaining_controls as statistics
import run_fire_serper_reproduction as serper

ROOT = pilot.PROJECT / 'artifacts/fire-egab-repair-continuation-20261015'
SOURCE = pilot.PROJECT / 'artifacts/fire-egab-development-v2-20261014'
ARMS = ('calibrated_fire', 'compact_egab')
CODE = ('scripts/fire_egab_v3_adapter.py', 'scripts/fire_egab_repairs.py',
        'scripts/run_fire_egab_repair_continuation.py', 'scripts/run_fire_pilot.py',
        'scripts/fire_egab_adapter.py', 'scripts/run_fire_egab_v2.py',
        'scripts/run_fire_serper_reproduction.py')


def prepare():
    source = json.loads((SOURCE / 'manifest.json').read_text())
    config_path = pilot.PROJECT / 'configs/fire_egab_prior_v1.json'
    config = json.loads(config_path.read_text())
    tasks = []
    for task in source['tasks']:
        path = SOURCE / 'runs/egab' / task['id'] / 'result.json'
        result = json.loads(path.read_text())
        assert result['status'] == 'completed' and result['searches']['google_searches']
        tasks.append({**task, 'source_result_sha256': pilot.sha(path),
                      'first_search': result['searches']['google_searches'][0]})
    manifest = {'version': 'fire-egab-repair-continuation-v1', 'tasks': tasks, 'arms': ARMS,
        'expected_episodes': len(tasks) * len(ARMS), 'host': 'nv-h100-022', 'model': 'deepseek',
        'base_url': pilot.BASE, 'temperature': .5, 'max_tokens': 2048,
        'first_search': 'Identical cached first EGAB v2 query and passages in both arms, counts as original step 1',
        'budget': 'Original FIRE five steps, tolerance 2, retries 10, diverse false; up to four new searches',
        'comparison': 'Original FIRE continuation with calibrated forced-final vs compact repaired EGAB continuation with the same forced-final prompt',
        'sample': 'All 80 v2 claims; no selection by success or failure, no label changes',
        'development_screen': 'Promote only if all 160 valid and compact accuracy exceeds control, MacroF1 no lower, and total tokens <= 2x control',
        'config_sha256': pilot.sha(config_path), 'source_manifest_sha256': pilot.sha(SOURCE / 'manifest.json'),
        'code_hashes': {name: pilot.sha(pilot.PROJECT / name) for name in CODE},
        'limitations': ['Reused development sample, not a publication holdout',
            'Conditional continuation from an EGAB v2 first search, not full end-to-end FIRE reproduction',
            'Repairs 2-4 are tested as a bundle; individual causal effects are not identified',
            'One stochastic run per arm; future live retrieval can differ across arms',
            'Remaining priors are still generic and their usefulness is unverified']}
    path = ROOT / 'manifest.json'
    # JSON roundtrip makes tuple/list equality stable on resume.
    manifest = json.loads(json.dumps(manifest))
    if path.exists():
        assert json.loads(path.read_text()) == manifest, 'Frozen continuation changed'
    else:
        pilot.write(path, manifest)
    return manifest, config


def run_one(task, arm, core, config, proxy):
    folder = ROOT / 'runs' / arm / task['id']
    path = folder / 'result.json'
    if path.exists():
        row = json.loads(path.read_text())
        if row['status'] != 'infrastructure_failure':
            return row
        path.rename(folder / f'result-infrastructure-{time.time_ns()}.json')
    first = task['first_search']
    history = [{'search_id': 'S1', 'query': first['query'], 'knowledge': first['result']}]
    kind = 'fire' if arm == 'calibrated_fire' else 'egab'
    model = RepairedEvidenceModel(folder, kind, '', config['cards'] if kind == 'egab' else [],
                                  history, proxy, core.utils.extract_json_from_output)
    transport = serper.RecordedTransport(folder, proxy)
    token = v1.TRANSPORT.set(transport)
    def search(query, **kwargs):
        knowledge = core.call_search(query, **kwargs)
        search_id = f'S{len(history)+1}'
        history.append({'search_id': search_id, 'query': query, 'knowledge': knowledge})
        model.mark_search_executed(query, search_id)
        pilot.write(folder / 'public_searches.json', history)
        return knowledge
    local = v2.bind_core(core, model, search)
    normal_decision = local.final_answer_or_next_search
    injected = False
    def seeded_decision(claim, past, *args, **kwargs):
        nonlocal injected
        if not past and not injected:
            injected = True
            return core.GoogleSearchResult(**first), {'input_tokens': 0, 'output_tokens': 0}
        return normal_decision(claim, past, *args, **kwargs)
    local.final_answer_or_next_search = seeded_decision
    pilot.write(folder / 'public_searches.json', history)
    started = time.monotonic()
    row = {k: task[k] for k in ('id', 'claim', 'label', 'dataset', 'row_index')}
    row.update(arm=arm, status='infrastructure_failure', prediction=None, correct=None)
    try:
        answer, searches, _ = local.verify_atomic_claim(task['claim'], model)
        row['searches'] = searches
        if answer is not None and str(answer.answer).lower() in ('true', 'false'):
            prediction = str(answer.answer).lower()
            row.update(status='completed', prediction=prediction, correct=prediction == task['label'],
                       final_answer=dataclasses.asdict(answer))
        else:
            row['status'] = 'model_output_failure'
    except (Exception, ProviderUnavailable, serper.SearchUnavailable) as exc:
        row['error_type'] = type(exc).__name__
    finally:
        v1.TRANSPORT.reset(token)
        model.client.close()
        transport.session.close()
    usages = [json.loads(p.read_text()).get('usage') or {} for p in folder.glob('calls/*/response.json')]
    row.update(seconds=time.monotonic() - started, model_calls=model.index,
               search_requests=transport.index, cached_first_searches=1, observed_searches=len(history),
               input_tokens=sum(u.get('prompt_tokens', 0) for u in usages),
               output_tokens=sum(u.get('completion_tokens', 0) for u in usages),
               accepted_state_changes=model.accepted_updates, rejected_updates=model.rejected_updates,
               final_evidence_state=model.state if kind == 'egab' else None,
               action_repairs=model.action_repairs, forced_final_calls=model.forced_final_calls)
    pilot.write(path, row)
    return row


def summarize(manifest, results):
    metrics = {arm: statistics.metrics(list(rows.values())) for arm, rows in results.items()}
    ids = [t['id'] for t in manifest['tasks'] if all(t['id'] in results[a] and
            results[a][t['id']]['status'] == 'completed' for a in ARMS)]
    helped = sum(results['compact_egab'][i]['correct'] and not results['calibrated_fire'][i]['correct'] for i in ids)
    harmed = sum(not results['compact_egab'][i]['correct'] and results['calibrated_fire'][i]['correct'] for i in ids)
    n = helped + harmed
    complete = all(m['completed'] == len(manifest['tasks']) for m in metrics.values())
    selected = None
    if complete:
        c, e = metrics['calibrated_fire'], metrics['compact_egab']
        selected = e['accuracy'] > c['accuracy'] and e['macro_f1'] >= c['macro_f1'] and (
            e['input_tokens'] + e['output_tokens'] <= 2 * (c['input_tokens'] + c['output_tokens']))
    report = {'all_completed': complete, 'completed_episodes': sum(m['completed'] for m in metrics.values()),
        'expected_episodes': manifest['expected_episodes'], 'arms': metrics,
        'paired': {'completed_pairs': len(ids), 'egab_only_correct': helped, 'control_only_correct': harmed,
                   'mcnemar_exact_p': min(1., 2 * sum(math.comb(n, k) for k in range(min(helped, harmed)+1)) / 2**n) if n else 1.},
        'development_screen_passed': selected, 'limitations': manifest['limitations'],
        'state_diagnostics': {a: {k: sum(r[k] for r in rows.values()) for k in (
            'model_calls', 'forced_final_calls', 'accepted_state_changes', 'rejected_updates', 'action_repairs')}
            for a, rows in results.items()}}
    pilot.write(ROOT / 'summary.json', report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare-only', action='store_true')
    args = parser.parse_args()
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.getenv('SLURM_JOB_ID')
    manifest, config = prepare()
    if args.prepare_only:
        print(json.dumps({'status': 'prepared', 'episodes': manifest['expected_episodes']}))
        return 0
    assert os.getenv('WESTLAKEHPC_API_KEY') and os.getenv('SERPER_API_KEY')
    os.environ.update(CUDA_VISIBLE_DEVICES='', HF_HUB_OFFLINE='1', HF_HOME=str(pilot.ROOT / 'hf-cache'))
    proxy = os.getenv('FIRE_PROXY', 'http://127.0.0.1:18488')
    for key in ('http_proxy', 'https_proxy', 'HTTP_PROXY', 'HTTPS_PROXY', 'all_proxy', 'ALL_PROXY'):
        os.environ[key] = proxy
    core = pilot.load_core()
    core.query_serper.requests = v1.ScopedRequests()
    results = {a: {} for a in ARMS}
    for task in manifest['tasks']:
        for arm in ARMS:
            path = ROOT / 'runs' / arm / task['id'] / 'result.json'
            if path.exists():
                results[arm][task['id']] = json.loads(path.read_text())
    stopped = threading.Event()
    def block(index, task):
        rows = []
        for arm in ARMS[index % 2:] + ARMS[:index % 2]:
            if stopped.is_set():
                break
            row = run_one(task, arm, core, config, proxy)
            rows.append(row)
            if row['status'] == 'infrastructure_failure':
                stopped.set()
        return rows
    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(block, i, t) for i, t in enumerate(manifest['tasks'])]
        for future in as_completed(futures):
            for row in future.result():
                results[row['arm']][row['id']] = row
            report = summarize(manifest, results)
            progress = {'completed': report['completed_episodes'], 'expected': manifest['expected_episodes'],
                        'failures': sum(m['failures'] for m in report['arms'].values()), 'host': socket.gethostname()}
            pilot.write(ROOT / 'progress.json', progress)
            print(json.dumps(progress), flush=True)
    report = summarize(manifest, results)
    return 0 if report['all_completed'] else 3


if __name__ == '__main__':
    raise SystemExit(main())
