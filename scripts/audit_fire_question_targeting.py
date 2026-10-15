"""Verify saved question-targeting requests and budgets without new API calls."""
import argparse
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import socket
from urllib.parse import urlparse

import run_fire_question_targeting as exp


def partial_summary(manifest, tasks, labels):
    root = exp.ROOT
    rows = {a: [exp.read(root / 'runs' / t['id'] / a / 'result.json') for t in tasks]
            for a in exp.ARMS}
    scores = {a: exp.metrics(values, labels) for a, values in rows.items()}
    comparisons = [('generic_search', 'prose_prior'), ('generic_search', 'egab_prior'),
                   ('prose_prior', 'egab_prior')]
    comparisons += [('initial_only', a) for a in exp.SEARCH_ARMS]
    pairs, discordant = {}, []
    for control, treatment in comparisons:
        helped = harmed = 0
        for left, right in zip(rows[control], rows[treatment]):
            assert left['id'] == right['id']
            truth = labels[left['id']]
            ga, gb = left['prediction'] == truth, right['prediction'] == truth
            helped += gb and not ga
            harmed += ga and not gb
            if left['prediction'] != right['prediction']:
                discordant.append({'id': left['id'], 'control': control, 'treatment': treatment,
                                   'control_prediction': left['prediction'],
                                   'treatment_prediction': right['prediction'], 'label': truth})
        n = helped + harmed
        pairs[treatment + '_vs_' + control] = {
            'helped': helped, 'harmed': harmed, 'net': helped - harmed,
            'mcnemar_exact_p': min(1., 2 * sum(math.comb(n, k) for k in range(min(helped, harmed) + 1)) / 2 ** n) if n else 1.,
            'token_ratio': scores[treatment]['tokens'] / scores[control]['tokens']}
    flagged = {t['id'] for t in tasks if t['context_flagged']}
    strata = {name: {a: exp.metrics([r for r in rows[a] if (r['id'] in flagged) == flag], labels)
                     for a in exp.ARMS}
              for name, flag in [('context_flagged', True), ('not_flagged', False)]}
    all_responses = [exp.read(p) for p in (root / 'runs').glob('*/*/*/calls/*/response.json')]
    search_errors = []
    for p in (root / 'runs').glob('*/*/search/response.json'):
        raw = exp.read(p)
        if raw['status'] != 200:
            search_errors.append({'path': str(p.relative_to(root)), **raw})
    completed = {t['id'] for t in tasks}
    summary = {
        'status': 'incomplete_transport_stop', 'planned_tasks': len(manifest['tasks']),
        'tasks': len(tasks), 'completed_task_ids': sorted(completed),
        'pending_task_ids': [t['id'] for t in manifest['tasks'] if t['id'] not in completed],
        'selection': 'All saved complete four-arm blocks; submission followed manifest order. Not a random or outcome-selected subset.',
        'arms': scores, 'pairs': pairs, 'stratified': strata,
        'screen_status': 'Not evaluated: frozen full-183-task screens remain unchanged.',
        'saved_model_calls_including_incomplete_tasks': len(all_responses),
        'saved_tokens_including_incomplete_tasks': sum(r['usage']['total_tokens'] for r in all_responses),
        'successful_benchmark_searches_including_incomplete_tasks': len(list((root / 'runs').glob('*/*/search/sources.json'))),
        'search_errors': search_errors, 'host': socket.gethostname(),
        'slurm_job_id': os.environ.get('SLURM_JOB_ID'),
        'limitations': manifest['limitations'] + ['Interim transport-stopped subset; not the planned full result.']}
    exp.pilot.write(root / 'partial-summary.json', summary)
    exp.pilot.write(root / 'partial-discordant.json', discordant)
    return summary


def main():
    args = argparse.ArgumentParser()
    args.add_argument('--partial', action='store_true', help='Audit all complete blocks without treating the planned experiment as finished.')
    partial = args.parse_args().partial
    manifest = exp.prepare()
    root = exp.ROOT
    labels = {t['id']: t['label'] for t in exp.read(exp.context.BASE / 'manifest.json')['tasks']}
    tasks = [t for t in manifest['tasks'] if (root / 'runs' / t['id'] / 'block.json').exists()] if partial else manifest['tasks']
    assert tasks
    summary_path = root / ('partial-summary.json' if partial else 'summary.json')
    summary = partial_summary(manifest, tasks, labels) if partial else exp.read(summary_path)
    parse = exp.author_parser()
    spec = importlib.util.spec_from_file_location('audit_question_serper', exp.pilot.UPSTREAM / 'eval/fire/query_serper.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    parser = module.SerperAPI('offline-parser-only', k=3)
    counters = {a: {'valid': 0, 'correct': 0, 'tokens': 0, 'calls': 0, 'searches': 0,
                    'tp': 0, 'tn': 0, 'fp': 0, 'fn': 0} for a in exp.ARMS}
    hashes, invalid, fixed_prompts, source_flags = {}, [], {}, []
    same_input_comparisons = {(a, b): {'identical_final_prompts': 0, 'prediction_disagreements': 0,
                                       'treatment_only_correct': 0, 'control_only_correct': 0}
                             for a, b in [('generic_search', 'prose_prior'),
                                          ('generic_search', 'egab_prior'), ('prose_prior', 'egab_prior')]}

    def check_call(folder, prompt):
        request_path, response_path = folder / 'calls/001/request.json', folder / 'calls/001/response.json'
        request, response = exp.read(request_path), exp.read(response_path)
        assert request == {'model': 'deepseek', 'messages': [
            {'role': 'system', 'content': exp.pilot.SYSTEM}, {'role': 'user', 'content': prompt}],
            'temperature': .5, 'max_tokens': 2048}
        assert len(list((folder / 'calls').glob('*/response.json'))) == 1
        for p in (request_path, response_path):
            hashes[str(p.relative_to(exp.pilot.PROJECT))] = exp.pilot.sha(p)
        return parse(response['choices'][0]['message']['content']), response['usage']['total_tokens']

    for task in tasks:
        folder = root / 'runs' / task['id']
        material_by_query = {}
        for p in folder.glob('*/search/sources.json'):
            material = exp.read(p)
            raw = exp.read(p.with_name('response.json'))
            assert raw['status'] == 200
            assert parser._parse_results(raw['body']) == material['knowledge']
            assert raw['body'].get('organic', [])[:3] == material['sources']
            assert exp.read(p.with_name('request.json'))['params'] == {'q': material['query'], **manifest['search_parameters']}
            material_by_query[material['query']] = material
            for path in (p, p.with_name('response.json'), p.with_name('request.json')):
                hashes[str(path.relative_to(exp.pilot.PROJECT))] = exp.pilot.sha(path)
        statement = manifest['context_wrapper'].format(question=task['question'], response=task['response_to_check'])
        for arm in exp.ARMS:
            arm_folder = folder / arm
            row = exp.read(arm_folder / 'result.json')
            assert row['id'] == task['id'] and row['arm'] == arm
            assert not set(row) & {'label', 'correct', 'original_comment', 'reference_answer'}
            knowledge = task['knowledge']
            calls = tokens = searches = 0
            planner_valid = True
            if arm in exp.SEARCH_ARMS:
                prompt = manifest['query_template'].format(prior=manifest['priors'][arm],
                    question=task['question'], response=task['response_to_check'], knowledge=task['knowledge'])
                payload, cost = check_call(arm_folder / 'planner', prompt)
                calls, tokens = 1, cost
                query = payload.get('search_query') if isinstance(payload, dict) else None
                planner_valid = isinstance(query, str) and bool(query.strip()) and not payload.get('final_answer')
                if planner_valid:
                    assert row['query'] == query.strip()
                    acquired = exp.read(arm_folder / 'acquired.json')
                    assert acquired == material_by_query[query.strip()]
                    for source in acquired['sources']:
                        url = urlparse(source.get('link', ''))
                        dataset_page = (url.hostname in ('huggingface.co', 'www.huggingface.co')
                                        and url.path.startswith('/datasets/'))
                        normalize = lambda text: ' '.join(re.findall(r'\w+', text.casefold()))
                        question = normalize(task['question'])
                        same_question = len(question) >= 35 and question in normalize(source.get('snippet', ''))
                        if dataset_page or same_question:
                            source_flags.append({'id': task['id'], 'arm': arm, 'query': query.strip(),
                                                 'dataset_page': dataset_page,
                                                 'same_question_in_snippet': same_question, 'source': source})
                    knowledge = '\n'.join(x for x in (knowledge, acquired['knowledge']) if x)
                    searches = 1
                else:
                    assert row['status'] == 'invalid_planner' and row['prediction'] is None
            if planner_valid:
                prompt = manifest['final_template'].replace('[STATEMENT]', statement).replace('[KNOWLEDGE]', knowledge).strip(' \n')
                fixed_prompts[(task['id'], arm)] = prompt
                payload, cost = check_call(arm_folder / 'verdict', prompt)
                calls += 1
                tokens += cost
                if exp.gate.verdict(payload):
                    assert row['status'] == 'completed' and row['prediction'] == payload['final_answer'].lower()
                else:
                    assert row['status'] == 'invalid_verdict' and row['prediction'] is None
            assert (row['model_calls'], row['input_tokens'] + row['output_tokens'], row['logical_new_searches']) == (calls, tokens, searches)
            c = counters[arm]
            c['calls'] += calls
            c['tokens'] += tokens
            c['searches'] += searches
            if row['status'] == 'completed':
                truth, pred = labels[row['id']], row['prediction']
                c['valid'] += 1
                c['correct'] += truth == pred
                c[('tp' if pred == 'true' else 'fn') if truth == 'true' else ('fp' if pred == 'true' else 'tn')] += 1
            else:
                invalid.append({'id': row['id'], 'arm': arm, 'status': row['status']})
        assert exp.read(folder / 'block.json') == [exp.read(folder / a / 'result.json')
                                                 for a in exp.ARMS[manifest['tasks'].index(task) % 4:] + exp.ARMS[:manifest['tasks'].index(task) % 4]]
        for (a, b), counts in same_input_comparisons.items():
            left, right = fixed_prompts.get((task['id'], a)), fixed_prompts.get((task['id'], b))
            if left is not None and left == right:
                ra = exp.read(folder / a / 'result.json')
                rb = exp.read(folder / b / 'result.json')
                ga, gb = ra['prediction'] == labels[task['id']], rb['prediction'] == labels[task['id']]
                counts['identical_final_prompts'] += 1
                counts['prediction_disagreements'] += ra['prediction'] != rb['prediction']
                counts['treatment_only_correct'] += gb and not ga
                counts['control_only_correct'] += ga and not gb
    class_f1 = {}
    for arm, c in counters.items():
        s = summary['arms'][arm]
        assert all(c[k] == s[k] for k in ('correct', 'valid', 'tokens'))
        assert c['calls'] == s['model_calls'] and c['searches'] == s['logical_new_searches']
        assert s['accuracy_all_tasks'] == c['correct'] / len(tasks)
        assert s['confusion'] == {k: c[k] for k in ('tp', 'tn', 'fp', 'fn')}
        f1_true = 2 * c['tp'] / (2 * c['tp'] + c['fp'] + c['fn'])
        f1_false = 2 * c['tn'] / (2 * c['tn'] + c['fp'] + c['fn'])
        assert s['macro_f1'] == (f1_true + f1_false) / 2
        class_f1[arm] = {'true_f1': f1_true, 'false_f1': f1_false}
    dataset_tasks = {item['id'] for item in source_flags if item['dataset_page']}
    retained = [t for t in tasks if t['id'] not in dataset_tasks]
    sensitivity_rows = {a: [exp.read(root / 'runs' / t['id'] / a / 'result.json') for t in retained]
                        for a in exp.ARMS}
    sensitivity_pairs = {}
    for control, treatment in same_input_comparisons:
        helped = harmed = 0
        for left, right in zip(sensitivity_rows[control], sensitivity_rows[treatment]):
            truth = labels[left['id']]
            ga, gb = left['prediction'] == truth, right['prediction'] == truth
            helped += gb and not ga
            harmed += ga and not gb
        sensitivity_pairs[treatment + '_vs_' + control] = {'helped': helped, 'harmed': harmed, 'net': helped - harmed}
    source_review = {
        'heuristic_flags': source_flags,
        'boundary': 'A dataset URL or repeated question flags possible benchmark lookup; it does not by itself establish answer leakage. Manual source inspection is required.',
        'posthoc_sensitivity': {
            'criterion': 'Exclude a task from all arms if any arm retrieved a Hugging Face dataset page. Main scores remain unchanged.',
            'excluded_ids': sorted(dataset_tasks), 'tasks': len(retained),
            'arms': {a: exp.metrics(values, labels) for a, values in sensitivity_rows.items()} if retained else {},
            'pairs': sensitivity_pairs}}
    report = {'records_valid': True, 'tasks': len(tasks), 'planned_tasks': len(manifest['tasks']),
              'partial': partial, 'counters': counters, 'invalid_outputs': invalid,
              'new_model_calls': sum(c['calls'] for c in counters.values()),
              'unique_benchmark_searches': len(list((root / 'runs').glob('*/*/search/sources.json'))),
              'class_f1': class_f1,
              'source_review': source_review,
              'same_input_comparisons': {b + '_vs_' + a: v for (a, b), v in same_input_comparisons.items()},
              'checks': ['Frozen implementation and input hashes', 'Identical question wrapper and author final template in all arms',
                         'Equivalent prior values, no prior in final prompts', 'Exact planner prompts, returned queries and executed search responses',
                         'Unmodified author Serper parser including answer boxes and knowledge graphs',
                         'One successful generation per stage, cached-query sharing only within task',
                         'Invalid outputs retained and charged', 'Independent correctness, confusion, F1 and token sums'],
              'manifest_sha256': exp.pilot.sha(root / 'manifest.json'),
              'summary_sha256': exp.pilot.sha(summary_path),
              'audit_script_sha256': exp.pilot.sha(Path(__file__)),
              'artifact_sha256': hashes,
              'boundary': 'Record validity does not establish source truth, annotation correctness, mechanism or independent generalization.'}
    exp.pilot.write(root / ('partial-audit.json' if partial else 'audit.json'), report)
    print(json.dumps({k: v for k, v in report.items() if k != 'artifact_sha256'}))


if __name__ == '__main__':
    main()
