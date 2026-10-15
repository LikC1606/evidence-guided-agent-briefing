"""Three fresh identical-prompt verdicts on all original FacTool-QA claims."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import itertools
import json
import os
from pathlib import Path
import signal
import socket
import sys

import run_fire_question_targeting as exp

ROOT = exp.pilot.PROJECT / 'artifacts/fire-claim-stability-20261016'
BASE = exp.pilot.PROJECT / 'artifacts/fire-serper-reproduction-20261014'
REPEATS = ('repeat_1', 'repeat_2', 'repeat_3')


def prepare():
    path = ROOT / 'manifest.json'
    if path.exists():
        manifest = exp.read(path)
        for name, digest in manifest['input_hashes'].items():
            assert exp.pilot.sha(exp.pilot.PROJECT / name) == digest, name
        return manifest
    source = exp.read(BASE / 'manifest.json')
    tasks, labels = [], {}
    files = [Path(__file__), BASE / 'manifest.json', Path(exp.__file__),
             Path(exp.pilot.__file__), Path(exp.gate.__file__), Path(exp.context.__file__),
             Path(exp.relay_base.__file__), exp.pilot.PROJECT / 'scripts/fire_egab_adapter.py',
             exp.pilot.UPSTREAM / 'eval/fire/verify_atomic_claim.py',
             exp.pilot.UPSTREAM / 'common/utils.py', exp.pilot.UPSTREAM / 'datasets/factool_qa/data.jsonl']
    for task in source['tasks']:
        if task['dataset'] != 'factool_qa':
            continue
        result_path = BASE / 'runs' / task['id'] / 'result.json'
        result = exp.read(result_path)
        assert result['status'] == 'completed'
        assert (result['claim'], result['label']) == (task['claim'], task['label'])
        knowledge = '\n'.join(s['result'] for s in result['searches']['google_searches'])
        tasks.append({k: task[k] for k in ('id', 'dataset', 'row_index', 'claim')} | {'knowledge': knowledge})
        labels[task['id']] = task['label']
        files.append(result_path)
    assert len(tasks) == 233 and len({t['claim'] for t in tasks}) == 233
    assert sum(v == 'true' for v in labels.values()) == 177
    labels_path = ROOT / 'labels.json'
    exp.pilot.write(labels_path, labels)
    files.append(labels_path)
    _, template = exp.gate.author_templates()
    manifest = {
        'version': 'fire-claim-stability-v1', 'tasks': tasks, 'repeats': list(REPEATS),
        'final_template': template, 'labels_path': str(labels_path.relative_to(exp.pilot.PROJECT)),
        'input_hashes': {str(p.relative_to(exp.pilot.PROJECT)): exp.pilot.sha(p) for p in files},
        'model': 'deepseek', 'base_url': exp.pilot.BASE, 'temperature': .5, 'max_tokens': 2048,
        'maximum_model_calls': 3 * len(tasks), 'new_searches': 0,
        'selection': 'All 233 original FacTool-QA claims, including three with empty historical search evidence. No label, outcome or difficulty filtering.',
        'evidence': 'Exact concatenation of each author-baseline result.google_searches result strings. Same evidence and author mandatory-final-answer prompt in all repetitions.',
        'ordering': 'Three concurrent claim blocks. Rotate repetition execution order by claim index. One fresh output per repetition; no successful-output rerolls or parse repair.',
        'primary': 'Three single-run scores, claim-level prediction changes, pairwise disagreement and score spread. Repetition is not a new method.',
        'secondary': 'Stable wrong claims, correctness histogram, majority-of-three diagnostic; majority requires all three valid and costs three verdict calls.',
        'limitations': ['Previously used original baseline benchmark, not unseen or held-out validation. No new prior is tested.',
                       'Fixed evidence and mandatory final verdicts isolate final-judgment variability, not the adaptive FIRE loop or retrieval variability.',
                       'Only three generations at one temperature and current provider configuration; no guarantee of future noise bounds or model version stability.',
                       'Original labels and historical evidence retained, including possible time drift, ambiguous claims, contaminated snippets and shared source questions.',
                       'Class imbalance: 177 True and 56 False. Report Macro-F1 and class recall, not accuracy alone.',
                       'Descriptive stability counts are not independent statistical power estimates; gains within observed spread require further matched replication.']}
    exp.pilot.write(path, manifest)
    print(json.dumps({'claims': len(tasks), 'repetitions': len(REPEATS), 'calls': manifest['maximum_model_calls'], 'new_searches': 0}), flush=True)
    return manifest


def prompt_for(task, manifest):
    return manifest['final_template'].replace('[STATEMENT]', task['claim']).replace('[KNOWLEDGE]', task['knowledge']).strip(' \n')


def decode(response):
    content = response['choices'][0]['message']['content']
    return exp.author_parser()(content) if isinstance(content, str) else None


def block(index, task, manifest, relay):
    order = REPEATS[index % 3:] + REPEATS[:index % 3]
    for repeat in order:
        folder = ROOT / 'runs' / task['id'] / repeat
        if (folder / 'result.json').exists():
            continue
        try:
            payload = exp.call(folder / 'verdict', prompt_for(task, manifest), relay, exp.author_parser())
        except (ValueError, TypeError, RuntimeError) as exc:
            if not (folder / 'verdict/calls/001/response.json').exists():
                raise
            exp.pilot.write(folder / 'output_error.json', {'type': type(exc).__name__})
            payload = None
        prediction = payload['final_answer'].lower() if exp.gate.verdict(payload) else None
        usage = exp.read(folder / 'verdict/calls/001/response.json')['usage']
        exp.pilot.write(folder / 'result.json', {'id': task['id'], 'arm': repeat,
            'prediction': prediction, 'status': 'completed' if prediction is not None else 'invalid_verdict',
            'model_calls': 1, 'logical_new_searches': 0,
            'input_tokens': usage['prompt_tokens'], 'output_tokens': usage['completion_tokens']})


def finish(manifest):
    labels = exp.read(exp.pilot.PROJECT / manifest['labels_path'])
    rows, hashes = {r: [] for r in REPEATS}, {}
    claims, majority = [], []
    for task in manifest['tasks']:
        predictions = []
        expected = {'model': 'deepseek', 'messages': [{'role': 'system', 'content': exp.pilot.SYSTEM}, {'role': 'user', 'content': prompt_for(task, manifest)}], 'temperature': .5, 'max_tokens': 2048}
        tokens = {'input_tokens': 0, 'output_tokens': 0}
        for repeat in REPEATS:
            folder = ROOT / 'runs' / task['id'] / repeat
            path = folder / 'verdict/calls/001'
            assert len(list(path.parent.glob('*/response.json'))) == 1
            request, response = exp.read(path / 'request.json'), exp.read(path / 'response.json')
            assert request == expected
            payload = decode(response)
            prediction = payload['final_answer'].lower() if exp.gate.verdict(payload) else None
            row = exp.read(folder / 'result.json')
            assert (row['id'], row['arm'], row['prediction'], row['status']) == (task['id'], repeat, prediction, 'completed' if prediction is not None else 'invalid_verdict')
            usage = response['usage']
            assert usage['total_tokens'] == usage['prompt_tokens'] + usage['completion_tokens']
            assert (row['input_tokens'], row['output_tokens']) == (usage['prompt_tokens'], usage['completion_tokens'])
            assert row['model_calls'] == 1 and row['logical_new_searches'] == 0
            for p in (path / 'request.json', path / 'response.json'):
                hashes[str(p.relative_to(ROOT))] = exp.pilot.sha(p)
            for k in tokens:
                tokens[k] += row[k]
            rows[repeat].append(row)
            predictions.append(prediction)
        all_valid = all(p in ('true', 'false') for p in predictions)
        stable = all_valid and len(set(predictions)) == 1
        vote = ('true' if predictions.count('true') >= 2 else 'false') if all_valid else None
        claims.append({'id': task['id'], 'claim': task['claim'], 'label': labels[task['id']],
                       'predictions': dict(zip(REPEATS, predictions)), 'all_valid': all_valid,
                       'stable': stable, 'stable_wrong': stable and predictions[0] != labels[task['id']],
                       'correct_repetitions': sum(p == labels[task['id']] for p in predictions),
                       'majority_prediction': vote})
        majority.append({'id': task['id'], 'prediction': vote,
                         'status': 'completed' if vote is not None else 'invalid_verdict',
                         'model_calls': 3, 'logical_new_searches': 0, **tokens})
    metrics = {r: exp.metrics(v, labels) for r, v in rows.items()}
    pairs = {}
    for a, b in itertools.combinations(REPEATS, 2):
        changed = [ca['id'] for ca, cb in zip(rows[a], rows[b]) if ca['prediction'] != cb['prediction']]
        pairs[a + '_vs_' + b] = {'prediction_changes': len(changed), 'changed_ids': changed,
                                'correct_count_difference_b_minus_a': metrics[b]['correct'] - metrics[a]['correct']}
    stable_wrong = [c['id'] for c in claims if c['stable_wrong']]
    unstable = [c['id'] for c in claims if c['all_valid'] and not c['stable']]
    accuracy_values = [v['accuracy_all_tasks'] for v in metrics.values()]
    summary = {
        'claims': len(claims), 'repetitions': len(REPEATS), 'repeats': metrics,
        'prediction_stability': {'all_three_same': sum(c['stable'] for c in claims),
                                 'changed_with_all_three_valid': len(unstable), 'changed_ids': unstable,
                                 'claims_with_invalid_output': sum(not c['all_valid'] for c in claims),
                                 'stable_wrong': len(stable_wrong), 'stable_wrong_ids': stable_wrong,
                                 'correctness_histogram': {str(k): sum(c['correct_repetitions'] == k for c in claims) for k in range(4)}},
        'same_policy_pairwise': pairs,
        'single_run_accuracy_min': min(accuracy_values), 'single_run_accuracy_max': max(accuracy_values),
        'observed_accuracy_spread': max(accuracy_values) - min(accuracy_values),
        'majority_of_three_diagnostic': exp.metrics(majority, labels),
        'actual_new_model_calls': sum(v['model_calls'] for v in metrics.values()),
        'actual_new_tokens': sum(v['tokens'] for v in metrics.values()), 'new_searches': 0,
        'limitations': manifest['limitations']}
    assert summary['actual_new_model_calls'] == manifest['maximum_model_calls']
    exp.pilot.write(ROOT / 'claim-results.json', claims)
    exp.pilot.write(ROOT / 'summary.json', summary)
    exp.pilot.write(ROOT / 'audit.json', {'records_valid': True, 'identical_request_per_claim_verified': True,
        'manifest_sha256': exp.pilot.sha(ROOT / 'manifest.json'), 'summary_sha256': exp.pilot.sha(ROOT / 'summary.json'),
        'claim_results_sha256': exp.pilot.sha(ROOT / 'claim-results.json'), 'call_sha256': hashes})
    print(json.dumps({k: v for k, v in summary.items() if k not in ('limitations', 'same_policy_pairwise', 'prediction_stability')}
                     | {'stability_counts': {k: v for k, v in summary['prediction_stability'].items() if not k.endswith('_ids')}}), flush=True)


def main():
    manifest = prepare()
    if '--prepare' in sys.argv:
        return
    if '--audit' in sys.argv:
        finish(manifest)
        return
    if '--relay' in sys.argv:
        assert socket.gethostname().split('.')[0] == 'login01'
        server = exp.relay_base.ThreadingHTTPServer((socket.gethostbyname('login01'), 0), exp.relay_base.Handler)
        exp.pilot.write(ROOT / 'relay.json', {'url': f'http://{server.server_address[0]}:{server.server_address[1]}', 'pid': os.getpid()})
        print(json.dumps({'relay_ready': True}), flush=True)
        signal.alarm(1800)
        server.serve_forever()
        return
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.environ.get('SLURM_JOB_ID')
    relay = exp.read(ROOT / 'relay.json')['url']
    exp.pilot.write(ROOT / 'runtime.json', {'host': socket.gethostname(), 'slurm_job_id': os.environ['SLURM_JOB_ID'], 'manifest_sha256': exp.pilot.sha(ROOT / 'manifest.json')})
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(block, i, t, manifest, relay) for i, t in enumerate(manifest['tasks'])]
        for n, future in enumerate(as_completed(futures), 1):
            future.result()
            exp.pilot.write(ROOT / 'progress.json', {'completed_claims': n, 'expected_claims': len(futures)})
    finish(manifest)


if __name__ == '__main__':
    main()
