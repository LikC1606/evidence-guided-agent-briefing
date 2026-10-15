"""Frozen-evidence comparison of explicit per-condition states and legacy audit."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import signal
import socket
import sys

import run_fire_source_binding as previous

exp = previous.exp
ROOT = exp.pilot.PROJECT / 'artifacts/fire-condition-coverage-20261016'
ARMS = ('source_control', 'egab_condition_coverage')
COVERAGE_POLICY = '''Before the final verdict, audit every explicit factual identifying condition in the QUESTION against the proposed candidate. Combine equivalent wording, but keep independent conditions separate. A candidate's name, existence, or matching incidental biography does not establish the other conditions. Do not silently drop a role, relation, place, time or other identifying condition, or replace it by the simpler question of whether the candidate's name exists. Resolve a surname or name completion together with any first name supplied in the question.

Add a condition_audit string as the first field of the same flat JSON object. Use one line per condition, separated by escaped newlines, with this format:
condition | supported/contradicted/unresolved | S1/S2/S3/background/none | reason
Use exactly one of the three status words; cite applicable source IDs, background for reliable prior factual knowledge, or none. Keep each reason within twelve words. Attribute facts only to the record's actual subject. Preserve the question's meaning and qualifications; rhetorical praise need not become a factual requirement. A rival candidate is relevant only through a condition incompatible with the proposed answer.

Keep missing evidence as unresolved: it is neither affirmative support nor a contradiction. Do not convert that state automatically into either binary verdict. Use the complete condition audit, factual reasoning and the original decision rules below to make the best factual judgment. The final response still needs decisive_check, evidence_assessment and final_answer as specified; all four fields are strings.'''


def prepare():
    path = ROOT / 'manifest.json'
    if path.exists():
        manifest = exp.read(path)
        for name, digest in manifest['input_hashes'].items():
            assert exp.pilot.sha(exp.pilot.PROJECT / name) == digest, name
        assert manifest['coverage_policy'] == COVERAGE_POLICY
        return manifest
    source = previous.prepare()
    assert exp.read(previous.ROOT / 'audit.json')['records_valid']
    template = source['control_template']
    output_rule = 'Return only one flat JSON object with three string fields.'
    assert output_rule in template
    coverage_template = template.replace(output_rule, COVERAGE_POLICY + '\n\nReturn only one flat JSON object with four string fields.')
    hashes = dict(source['input_hashes'])
    for p in (Path(__file__), previous.ROOT / 'manifest.json', previous.ROOT / 'audit.json'):
        hashes[str(p.relative_to(exp.pilot.PROJECT))] = exp.pilot.sha(p)
    manifest = {
        'version': 'fire-condition-coverage-v1', 'tasks': source['tasks'], 'arms': list(ARMS),
        'context_wrapper': source['context_wrapper'], 'control_template': template,
        'coverage_template': coverage_template, 'coverage_policy': COVERAGE_POLICY,
        'labels_path': source['labels_path'], 'input_hashes': hashes,
        'model': 'deepseek', 'temperature': .5, 'max_tokens': 2048,
        'maximum_new_model_calls': 2 * len(source['tasks']), 'new_searches': 0,
        'ordering': 'Three concurrent task blocks; alternate arm order by task index. One fresh generation per arm, no output rerolls.',
        'primary': 'egab_condition_coverage versus fresh source_control on all 38 original responses, identical candidate-conditioned search records.',
        'screen': {'minimum_net_correct': 2, 'no_loss_of_either_class_recall': True,
                   'require_positive_both_answers_correct_gain': True, 'maximum_pipeline_token_ratio': 1.5,
                   'meaning': 'Exploratory engineering floor, not significance or independent validation.'},
        'ledger': 'Program audits syntax and reported states only. Completeness, factual truth and entailment require semantic inspection. No status rewrites or deterministic verdict overrides.',
        'limitations': ['All 38 responses are exposed development data; the intervention is motivated by prior errors.',
                       'Nineteen correlated question pairs, single stochastic run, original labels retained including ambiguity.',
                       'Instructions and one additional observable audit field change together; not an isolated formatting ablation.',
                       'Same fixed snippets and metadata; no new search or evidence acquisition, not full adaptive FIRE or complete EGAB.',
                       'A well-formed condition ledger can omit a condition or misclassify evidence; syntax is not semantic verification.']}
    exp.pilot.write(path, manifest)
    print(json.dumps({'tasks': len(source['tasks']), 'new_calls': manifest['maximum_new_model_calls'], 'new_searches': 0}), flush=True)
    return manifest


def prompt_for(task, arm, manifest):
    knowledge = json.dumps(previous.records(task), ensure_ascii=False, separators=(',', ':'))
    statement = manifest['context_wrapper'].format(question=task['question'], response=task['response_to_check'])
    template = manifest['coverage_template'] if arm == ARMS[1] else manifest['control_template']
    return template.replace('[KNOWLEDGE]', knowledge).replace('[STATEMENT]', statement).strip(' \n')


def ledger_check(payload):
    value = payload.get('condition_audit') if isinstance(payload, dict) else None
    if not isinstance(value, str) or not value.strip():
        return {'valid': False, 'conditions': [], 'reason': 'missing_condition_audit'}
    conditions = []
    for line in value.splitlines():
        parts = [v.strip() for v in line.split('|', 3)]
        if len(parts) != 4 or not all(parts) or parts[1] not in ('supported', 'contradicted', 'unresolved'):
            return {'valid': False, 'conditions': conditions, 'reason': 'invalid_condition_row'}
        conditions.append(dict(zip(('condition', 'status', 'evidence_source', 'reason'), parts)))
    return {'valid': True, 'conditions': conditions, 'reason': 'well_formed'}


def block(index, task, manifest, relay):
    for arm in ARMS if index % 2 == 0 else ARMS[::-1]:
        folder = ROOT / 'runs' / task['id'] / arm
        if (folder / 'result.json').exists():
            continue
        payload = previous.transfer.safe_call(folder / 'verdict', prompt_for(task, arm, manifest), relay)
        prediction = payload['final_answer'].lower() if exp.gate.verdict(payload) else None
        usage = exp.read(folder / 'verdict/calls/001/response.json')['usage']
        row = {'id': task['id'], 'arm': arm, 'prediction': prediction,
               'status': 'completed' if prediction is not None else 'invalid_verdict',
               'model_calls': 1, 'logical_new_searches': 0,
               'input_tokens': usage['prompt_tokens'], 'output_tokens': usage['completion_tokens']}
        if arm == ARMS[1]:
            row['ledger'] = ledger_check(payload)
        exp.pilot.write(folder / 'result.json', row)


def finish(manifest):
    labels = exp.read(exp.pilot.PROJECT / manifest['labels_path'])
    rows, hashes = {}, {}
    for arm in ARMS:
        rows[arm] = []
        for task in manifest['tasks']:
            folder = ROOT / 'runs' / task['id'] / arm
            path = folder / 'verdict/calls/001'
            assert len(list(path.parent.glob('*/response.json'))) == 1
            request, response = exp.read(path / 'request.json'), exp.read(path / 'response.json')
            assert request == {'model': 'deepseek', 'messages': [{'role': 'system', 'content': exp.pilot.SYSTEM}, {'role': 'user', 'content': prompt_for(task, arm, manifest)}], 'temperature': .5, 'max_tokens': 2048}
            row = exp.read(folder / 'result.json')
            payload = previous.decode(response)
            prediction = payload['final_answer'].lower() if exp.gate.verdict(payload) else None
            assert (row['id'], row['arm'], row['prediction'], row['status']) == (task['id'], arm, prediction, 'completed' if prediction is not None else 'invalid_verdict')
            usage = response['usage']
            assert (row['input_tokens'], row['output_tokens']) == (usage['prompt_tokens'], usage['completion_tokens'])
            assert usage['total_tokens'] == usage['prompt_tokens'] + usage['completion_tokens']
            assert row['model_calls'] == 1 and row['logical_new_searches'] == 0
            if arm == ARMS[1]:
                assert row['ledger'] == ledger_check(payload)
            for p in (path / 'request.json', path / 'response.json'):
                hashes[str(p.relative_to(ROOT))] = exp.pilot.sha(p)
            rows[arm].append(row)
    metrics = {a: exp.metrics(v, labels) for a, v in rows.items()}
    pairs = previous.transfer.clue.previous.compare(rows[ARMS[0]], rows[ARMS[1]], labels)
    questions = previous.question_comparison(rows[ARMS[0]], rows[ARMS[1]], manifest['tasks'], labels)
    replay_tokens = sum(exp.read(previous.source_folder(t) / 'planner/calls/001/response.json')['usage']['total_tokens'] for t in manifest['tasks'])
    pipeline = {a: v['tokens'] + replay_tokens for a, v in metrics.items()}
    ledgers = [r for r in rows[ARMS[1]] if r['ledger']['valid']]
    contradicted_true = [r['id'] for r in ledgers if r['prediction'] == 'true' and any(c['status'] == 'contradicted' for c in r['ledger']['conditions'])]
    summary = {'tasks': len(manifest['tasks']), 'questions': len(manifest['tasks']) // 2,
               'arms': metrics, 'paired': pairs, 'question_level': questions,
               'ledger': {'well_formed': len(ledgers), 'attempted': len(manifest['tasks']),
                          'condition_rows': sum(len(r['ledger']['conditions']) for r in ledgers),
                          'true_despite_self_reported_contradiction': contradicted_true},
               'logical_pipeline_tokens': pipeline, 'pipeline_token_ratio': pipeline[ARMS[1]] / pipeline[ARMS[0]],
               'new_model_calls': sum(v['model_calls'] for v in metrics.values()), 'new_searches': 0,
               'limitations': manifest['limitations']}
    floor = manifest['screen']
    passed = pairs['net'] >= floor['minimum_net_correct'] and all(m['valid'] == len(manifest['tasks']) for m in metrics.values())
    passed = passed and all(metrics[ARMS[1]]['confusion'][k] >= metrics[ARMS[0]]['confusion'][k] for k in ('tp', 'tn'))
    passed = passed and questions['candidate_both_correct'] > questions['control_both_correct']
    summary['engineering_screen_passed'] = bool(passed and summary['pipeline_token_ratio'] <= floor['maximum_pipeline_token_ratio'])
    assert summary['new_model_calls'] == manifest['maximum_new_model_calls']
    exp.pilot.write(ROOT / 'summary.json', summary)
    exp.pilot.write(ROOT / 'audit.json', {'records_valid': True, 'manifest_sha256': exp.pilot.sha(ROOT / 'manifest.json'), 'summary_sha256': exp.pilot.sha(ROOT / 'summary.json'), 'call_sha256': hashes})
    print(json.dumps({k: v for k, v in summary.items() if k != 'limitations'}), flush=True)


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
            exp.pilot.write(ROOT / 'progress.json', {'completed': n, 'total': len(futures)})
    finish(manifest)


if __name__ == '__main__':
    main()
