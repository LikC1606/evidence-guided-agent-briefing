#!/usr/bin/env python3
"""Test a compact rule on both archived FIRE and EGAB evidence; no new searches."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import math
import os
import socket
import threading
import time

from fire_egab_adapter import EvidenceModel, ProviderUnavailable
from fire_verdict_rule import compact_final_prompt, VERDICT_RULE
import run_fire_pilot as pilot
import run_fire_remaining_controls as statistics

ROOT = pilot.PROJECT / 'artifacts/fire-compact-rule-diagnostic-20261015'
SOURCE = pilot.PROJECT / 'artifacts/fire-egab-development-v2-20261014'
PREVIOUS = pilot.PROJECT / 'artifacts/fire-egab-final-repair-20261015'
CONDITIONS = ('fire_evidence', 'egab_evidence')
ARMS = ('native_final', 'compact_rule')


def prepare(core):
    previous = json.loads((PREVIOUS / 'manifest.json').read_text())
    source = json.loads((SOURCE / 'manifest.json').read_text())
    assert [t['id'] for t in source['tasks']] == [t['id'] for t in previous['inputs']]
    tasks = []
    for task in source['tasks']:
        evidence = {}
        for condition in CONDITIONS:
            kind = condition.removesuffix('_evidence')
            path = SOURCE / 'runs' / kind / task['id'] / 'result.json'
            row = json.loads(path.read_text())
            assert row['status'] == 'completed'
            passages = '\n'.join(s['result'] for s in row['searches']['google_searches'])
            prompt = core._MUST_HAVE_FINAL_ANSWER_FORMAT.replace(core._STATEMENT_PLACEHOLDER, task['claim'])
            prompt = core.utils.strip_string(prompt.replace(core._KNOWLEDGE_PLACEHOLDER, passages))
            evidence[condition] = {'source_result_sha256': pilot.sha(path),
                'observed_searches': len(row['searches']['google_searches']),
                'prompts': {'native_final': prompt, 'compact_rule': compact_final_prompt(prompt)}}
            if condition == 'egab_evidence':
                saved = json.loads((PREVIOUS / 'runs/native_final' / task['id'] / 'calls/001/request.json').read_text())
                assert saved['messages'][1]['content'] == prompt
                assert saved['model'] == source['model'] and saved['temperature'] == .5 and saved['max_tokens'] == 2048
        tasks.append({**task, 'evidence': evidence})
    manifest = {'version': 'fire-compact-rule-diagnostic-v1', 'tasks': tasks,
        'conditions': CONDITIONS, 'arms': ARMS, 'model': 'deepseek', 'base_url': pilot.BASE,
        'temperature': .5, 'max_tokens': 2048, 'expected_episodes': 320,
        'reused_episodes': 80, 'planned_new_model_calls': 240, 'new_searches': 0,
        'rule_word_count': len(VERDICT_RULE.split()),
        'primary': 'Fresh paired compact_rule vs native_final on all 80 FIRE evidence snapshots',
        'secondary': 'Compact_rule on all 80 EGAB snapshots; reuse unchanged earlier native responses',
        'selection': 'All 80 v2 claims, no outcome selection; preserve all labels and ambiguity cases',
        'screen': 'Adopt only if both conditions strictly improve all-80 accuracy, MacroF1 does not fall, all outputs valid, and tokens <= 1.25x native',
        'arm_order': 'Rotate native/compact order by task position; rotate evidence order; two concurrent claim blocks',
        'source_manifest_sha256': pilot.sha(SOURCE / 'manifest.json'),
        'prior_manifest_sha256': pilot.sha(PREVIOUS / 'manifest.json'),
        'code_hashes': {name: pilot.sha(pilot.PROJECT / name) for name in (
            'scripts/run_fire_compact_rule_diagnostic.py', 'scripts/fire_verdict_rule.py',
            'scripts/fire_egab_adapter.py', 'scripts/run_fire_pilot.py',
            'scripts/run_fire_remaining_controls.py')},
        'limitations': ['Reused development claims, not a held-out test',
            'Frozen evidence and a mandatory binary verdict, not end-to-end agent performance',
            'One stochastic generation per prompt; paired conditions share the same claims',
            'EGAB native responses were generated earlier; FIRE primary comparison uses fresh interleaved responses',
            'A calibration rule supplies no new external task facts or verified evidence states']}
    manifest = json.loads(json.dumps(manifest))
    path = ROOT / 'manifest.json'
    if path.exists():
        assert json.loads(path.read_text()) == manifest, 'Frozen compact diagnostic changed'
    else:
        pilot.write(path, manifest)
    return manifest


def execute(task, condition, arm, core, proxy):
    folder = ROOT / 'runs' / condition / arm / task['id']
    path = folder / 'result.json'
    if path.exists():
        row = json.loads(path.read_text())
        if row['status'] != 'infrastructure_failure':
            return row
        path.rename(folder / f'result-infrastructure-{time.time_ns()}.json')
    if condition == 'egab_evidence' and arm == 'native_final':
        source_path = PREVIOUS / 'runs/native_final' / task['id'] / 'result.json'
        row = json.loads(source_path.read_text())
        row.update(condition=condition, reused=True, reused_result_sha256=pilot.sha(source_path))
        pilot.write(path, row)
        return row
    row = {k: task[k] for k in ('id', 'claim', 'label', 'dataset', 'row_index')}
    row.update(condition=condition, arm=arm, status='infrastructure_failure', prediction=None,
               correct=None, reused=False, search_requests=0, evidence_search_count=task['evidence'][condition]['observed_searches'])
    model = EvidenceModel(folder, 'fire', '', [], [], proxy, core.utils.extract_json_from_output)
    started = time.monotonic()
    try:
        response, _ = model.generate(task['evidence'][condition]['prompts'][arm])
        payload = core.utils.extract_json_from_output(response)
        if isinstance(payload, dict) and payload.get('final_answer') in ('True', 'False') and not payload.get('search_query'):
            prediction = payload['final_answer'].lower()
            row.update(status='completed', prediction=prediction, correct=prediction == task['label'], parsed=payload)
        else:
            row['status'] = 'model_output_failure'
    except (Exception, ProviderUnavailable) as exc:
        row['error_type'] = type(exc).__name__
    finally:
        model.client.close()
    usage = [json.loads(p.read_text()).get('usage') or {} for p in folder.glob('calls/*/response.json')]
    row.update(model_calls=model.index, seconds=time.monotonic() - started,
               input_tokens=sum(u.get('prompt_tokens', 0) for u in usage),
               output_tokens=sum(u.get('completion_tokens', 0) for u in usage))
    pilot.write(path, row)
    return row


def summarize(manifest, results):
    conditions = {}
    all_valid, all_attempted = True, True
    for condition in CONDITIONS:
        arms = results[condition]
        metrics = {a: statistics.metrics(list(arms[a].values())) for a in ARMS}
        ids = [t['id'] for t in manifest['tasks'] if all(t['id'] in arms[a] for a in ARMS)]
        helped = sum(arms['compact_rule'][i]['correct'] is True and arms['native_final'][i]['correct'] is not True for i in ids)
        harmed = sum(arms['compact_rule'][i]['correct'] is not True and arms['native_final'][i]['correct'] is True for i in ids)
        n = helped + harmed
        ratio = ((metrics['compact_rule']['input_tokens'] + metrics['compact_rule']['output_tokens']) /
                 (metrics['native_final']['input_tokens'] + metrics['native_final']['output_tokens'])) if ids else None
        conditions[condition] = {'arms': metrics, 'all_80_accuracy': {
            a: sum(r['correct'] is True for r in arms[a].values()) / 80 for a in ARMS},
            'paired': {'attempted_pairs': len(ids), 'rule_only_correct': helped, 'native_only_correct': harmed,
                'mcnemar_exact_p': min(1., 2 * sum(math.comb(n, k) for k in range(min(helped, harmed)+1)) / 2**n) if n else 1.},
            'token_ratio': ratio}
        all_valid = all_valid and all(m['completed'] == 80 for m in metrics.values())
        all_attempted = all_attempted and all(m['attempted'] == 80 for m in metrics.values())
    screen = None
    if all_attempted:
        screen = all_valid and all(c['all_80_accuracy']['compact_rule'] > c['all_80_accuracy']['native_final']
            and c['arms']['compact_rule']['macro_f1'] >= c['arms']['native_final']['macro_f1']
            and c['token_ratio'] <= 1.25 for c in conditions.values())
    report = {'all_attempted': all_attempted, 'all_valid': all_valid,
        'completed_episodes': sum(m['completed'] for c in conditions.values() for m in c['arms'].values()),
        'conditions': conditions, 'screen_passed': screen, 'new_searches': 0, 'limitations': manifest['limitations']}
    pilot.write(ROOT / 'summary.json', report)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare-only', action='store_true')
    args = parser.parse_args()
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.getenv('SLURM_JOB_ID')
    os.environ.update(CUDA_VISIBLE_DEVICES='', HF_HUB_OFFLINE='1', HF_HOME=str(pilot.ROOT / 'hf-cache'))
    core = pilot.load_core()
    manifest = prepare(core)
    if args.prepare_only:
        print(json.dumps({'status': 'prepared', 'expected_episodes': 320, 'new_calls': 240, 'new_searches': 0}))
        return 0
    proxy = os.getenv('FIRE_PROXY', 'http://127.0.0.1:18488')
    results = {c: {a: {} for a in ARMS} for c in CONDITIONS}
    for task in manifest['tasks']:
        for condition in CONDITIONS:
            for arm in ARMS:
                path = ROOT / 'runs' / condition / arm / task['id'] / 'result.json'
                if path.exists():
                    results[condition][arm][task['id']] = json.loads(path.read_text())
    stopped = threading.Event()
    def block(index, task):
        rows = []
        for condition in CONDITIONS[index % 2:] + CONDITIONS[:index % 2]:
            for arm in ARMS[(index // 2) % 2:] + ARMS[:(index // 2) % 2]:
                if stopped.is_set():
                    return rows
                row = execute(task, condition, arm, core, proxy)
                rows.append(row)
                if row['status'] == 'infrastructure_failure':
                    stopped.set()
        return rows
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(block, i, t) for i, t in enumerate(manifest['tasks'])]
        for future in as_completed(futures):
            for row in future.result():
                results[row['condition']][row['arm']][row['id']] = row
            report = summarize(manifest, results)
            progress = {'completed': report['completed_episodes'], 'expected': 320,
                        'host': socket.gethostname(), 'failures': sum(m['failures'] for c in report['conditions'].values() for m in c['arms'].values())}
            pilot.write(ROOT / 'progress.json', progress)
            print(json.dumps(progress), flush=True)
    report = summarize(manifest, results)
    return 0 if report['all_valid'] else 3


if __name__ == '__main__':
    raise SystemExit(main())
