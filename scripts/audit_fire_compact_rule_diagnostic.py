#!/usr/bin/env python3
"""Audit the completed frozen-evidence diagnostic without additional model calls."""
import hashlib
import json
import math
import os
from pathlib import Path
import socket
from collections import Counter

from fire_verdict_rule import VERDICT_RULE

PROJECT = Path(__file__).resolve().parents[1]
ROOT = PROJECT / 'artifacts/fire-compact-rule-diagnostic-20261015'
SOURCE = PROJECT / 'artifacts/fire-egab-development-v2-20261014'
PREVIOUS = PROJECT / 'artifacts/fire-egab-final-repair-20261015'


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    assert socket.gethostname().split('.')[0] == 'nv-h100-022'
    assert os.environ.get('SLURM_JOB_ID')
    manifest, summary = read(ROOT / 'manifest.json'), read(ROOT / 'summary.json')
    assert summary['all_attempted'] and summary['all_valid']
    assert (ROOT / 'exitcode').read_text().strip() == '0'
    assert sha(SOURCE / 'manifest.json') == manifest['source_manifest_sha256']
    assert sha(PREVIOUS / 'manifest.json') == manifest['prior_manifest_sha256']
    for name, digest in manifest['code_hashes'].items():
        assert sha(PROJECT / name) == digest, name
    tasks = manifest['tasks']
    assert len(tasks) == len({t['id'] for t in tasks}) == 80
    assert len(list((ROOT / 'runs').glob('*/*/*/result.json'))) == 320
    source_tasks = read(SOURCE / 'manifest.json')['tasks']
    assert [{k: t[k] for k in ('id', 'claim', 'label', 'dataset', 'row_index')} for t in tasks] == source_tasks
    report = {'host': socket.gethostname(), 'slurm_job_id': os.environ['SLURM_JOB_ID'],
        'manifest_sha256': sha(ROOT / 'manifest.json'),
        'summary_sha256': sha(ROOT / 'summary.json'), 'frozen_hashes_match': True,
        'labels_and_inputs_match': True, 'paired_prompts_match': True,
        'recorded_responses_match': True, 'new_model_calls': 0, 'reused_episodes': 0,
        'new_searches': 0, 'conditions': {}}
    screen = True
    for condition in manifest['conditions']:
        rows, arms, fingerprints, discordant = {}, {}, {}, []
        for arm in manifest['arms']:
            rows[arm] = {}
            signatures = Counter()
            for task in tasks:
                evidence = task['evidence'][condition]
                source_path = SOURCE / 'runs' / condition.removesuffix('_evidence') / task['id'] / 'result.json'
                assert sha(source_path) == evidence['source_result_sha256']
                assert evidence['prompts']['compact_rule'] == evidence['prompts']['native_final'] + VERDICT_RULE
                folder = ROOT / 'runs' / condition / arm / task['id']
                row = read(folder / 'result.json')
                for key in ('id', 'claim', 'label', 'dataset', 'row_index'):
                    assert row[key] == task[key], (condition, arm, task['id'], key)
                assert row['condition'] == condition and row['arm'] == arm
                assert row['status'] == 'completed' and row['search_requests'] == 0
                assert row['correct'] == (row['prediction'] == task['label'])
                if row['reused']:
                    assert condition == 'egab_evidence' and arm == 'native_final'
                    original = PREVIOUS / 'runs/native_final' / task['id']
                    assert sha(original / 'result.json') == row['reused_result_sha256']
                    original_row = read(original / 'result.json')
                    assert all(row[k] == v for k, v in original_row.items())
                    assert not list(folder.glob('calls/*/request.json'))
                    report['reused_episodes'] += 1
                    call_folder = original / 'calls/001'
                else:
                    assert row['model_calls'] == 1
                    assert len(list(folder.glob('calls/*/request.json'))) == 1
                    report['new_model_calls'] += 1
                    call_folder = folder / 'calls/001'
                request, response = read(call_folder / 'request.json'), read(call_folder / 'response.json')
                assert request['model'] == manifest['model']
                assert request['temperature'] == manifest['temperature']
                assert request['max_tokens'] == manifest['max_tokens']
                assert request['messages'][1]['content'] == evidence['prompts'][arm]
                content = response['choices'][0]['message']['content']
                payload, _ = json.JSONDecoder().raw_decode(content[content.index('{'):])
                assert payload == row['parsed']
                assert payload['final_answer'].lower() == row['prediction'] and not payload.get('search_query')
                assert response['usage']['prompt_tokens'] == row['input_tokens']
                assert response['usage']['completion_tokens'] == row['output_tokens']
                signatures[(response.get('model'), response.get('system_fingerprint'))] += 1
                rows[arm][task['id']] = row
            confusion = {k: 0 for k in ('tp', 'tn', 'fp', 'fn')}
            for row in rows[arm].values():
                key = ('tp' if row['prediction'] == 'true' else 'fn') if row['label'] == 'true' else ('fp' if row['prediction'] == 'true' else 'tn')
                confusion[key] += 1
            tp, tn, fp, fn = (confusion[k] for k in ('tp', 'tn', 'fp', 'fn'))
            correct = tp + tn
            macro_f1 = (2 * tp / (2 * tp + fp + fn) + 2 * tn / (2 * tn + fp + fn)) / 2
            tokens = sum(r['input_tokens'] + r['output_tokens'] for r in rows[arm].values())
            expected = summary['conditions'][condition]['arms'][arm]
            assert expected['completed'] == expected['attempted'] == 80 and expected['failures'] == 0
            assert expected['confusion'] == confusion and expected['accuracy'] == correct / 80
            assert abs(expected['macro_f1'] - macro_f1) < 1e-12
            assert expected['input_tokens'] + expected['output_tokens'] == tokens
            arms[arm] = {'correct': correct, 'accuracy': correct / 80, 'macro_f1': macro_f1,
                         'confusion': confusion, 'tokens': tokens}
            fingerprints[arm] = [{'model': k[0], 'system_fingerprint': k[1], 'count': v} for k, v in signatures.items()]
        helped = harmed = 0
        for task in tasks:
            native, rule = (rows[a][task['id']] for a in manifest['arms'])
            if native['prediction'] != rule['prediction']:
                helped += int(rule['correct'])
                harmed += int(native['correct'])
                discordant.append({k: task[k] for k in ('id', 'claim', 'label')} | {
                    'native_prediction': native['prediction'], 'rule_prediction': rule['prediction'],
                    'effect': 'helped' if rule['correct'] else 'harmed',
                    'observed_searches': task['evidence'][condition]['observed_searches']})
        n = helped + harmed
        p = min(1., 2 * sum(math.comb(n, k) for k in range(min(helped, harmed) + 1)) / 2**n) if n else 1.
        paired = summary['conditions'][condition]['paired']
        assert paired == {'attempted_pairs': 80, 'rule_only_correct': helped,
                          'native_only_correct': harmed, 'mcnemar_exact_p': p}
        ratio = arms['compact_rule']['tokens'] / arms['native_final']['tokens']
        assert ratio == summary['conditions'][condition]['token_ratio']
        passed = (arms['compact_rule']['accuracy'] > arms['native_final']['accuracy']
                  and arms['compact_rule']['macro_f1'] >= arms['native_final']['macro_f1'] and ratio <= 1.25)
        screen = screen and passed
        report['conditions'][condition] = {'arms': arms, 'paired': paired, 'token_ratio': ratio,
            'screen_passed': passed, 'discordant': discordant, 'provider_signatures': fingerprints}
    assert report['new_model_calls'] == 240 and report['reused_episodes'] == 80
    assert summary['completed_episodes'] == 320 and summary['screen_passed'] == screen
    report['screen_passed'] = screen
    (ROOT / 'audit.json').write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(report, ensure_ascii=False))


if __name__ == '__main__':
    main()
