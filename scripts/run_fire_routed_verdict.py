"""Freeze a textual router, then repeat both verdict policies on every routed task."""
import json
import math
from pathlib import Path
import sys

from audit_fire_felm_context import context_flags
import run_fire_constraint_verdict as intervention

exp = intervention.exp
runner = intervention.replay
SOURCE = intervention.SOURCE
ROOT = exp.pilot.PROJECT / 'artifacts/fire-routed-verdict-20261015'
ARMS = ('matched_control', 'routed_verdict')


def use_constraint_audit(response):
    """The pre-existing lexical rule uses response text only, never task IDs or labels."""
    return bool(context_flags(response))


def prepare():
    exp.prepare()
    path = ROOT / 'manifest.json'
    if path.exists():
        manifest = exp.read(path)
        for name, digest in manifest['input_hashes'].items():
            assert exp.pilot.sha(exp.pilot.PROJECT / name) == digest, name
        return manifest
    source = exp.read(SOURCE / 'manifest.json')
    tasks = source['tasks']
    routed = [t['id'] for t in tasks if use_constraint_audit(t['response_to_check'])]
    assert len(routed) == 20
    assert set(routed) == {t['id'] for t in tasks if t['context_flagged']}
    inputs = dict(source['input_hashes'])
    for p in (Path(__file__), Path(intervention.__file__), Path(runner.__file__),
              SOURCE / 'manifest.json', SOURCE / 'summary.json', SOURCE / 'audit.json',
              intervention.ROOT / 'manifest.json', intervention.ROOT / 'summary.json',
              intervention.ROOT / 'audit.json'):
        inputs[str(p.relative_to(exp.pilot.PROJECT))] = exp.pilot.sha(p)
    for t in tasks:
        old = SOURCE / 'runs' / t['id'] / 'compact_json'
        for name in ('acquired.json', 'planner/calls/001/response.json',
                     'verdict/calls/001/request.json', 'verdict/calls/001/response.json'):
            p = old / name
            inputs[str(p.relative_to(exp.pilot.PROJECT))] = exp.pilot.sha(p)
    manifest = {
        'version': 'fire-routed-verdict-v1', 'tasks': tasks, 'arms': list(ARMS),
        'input_hashes': inputs, 'routed_ids': routed,
        'context_wrapper': source['context_wrapper'],
        'control_template': source['final_template'],
        'constraint_template': intervention.FINAL_TEMPLATE,
        'router': 'bool(audit_fire_felm_context.context_flags(response)); the pre-existing rule for explicit question reference or a short verbless answer fragment.',
        'model': 'deepseek', 'temperature': .5, 'max_tokens': 2048,
        'expected_new_model_calls': 40, 'new_searches': 0,
        'replication': 'One fresh generation per policy on each of the 20 routed tasks. Retain both policies and every output. Other 163 tasks share the same frozen original verdict. This is an explicit paired repetition, not replacement of earlier successful outputs.',
        'screen': {'minimum_net_correct': 3, 'valid_per_arm': 183,
                   'meaning': 'Exploratory routing replication; at least three net additional correct predictions against the matched fresh control. No significance claim.'},
        'limitations': [
            'Routing chosen after observing a subgroup benefit on the exposed development set.',
            'Fresh paired generation checks sampling stability, not generalization to unseen tasks.',
            'The lexical router is an inspection heuristic, not a semantic classifier.',
            'Planning and all evidence are fixed; 163 final predictions are shared replay.',
            'Known source contamination and ambiguous original labels remain; report common-exclusion sensitivity.',
            'No outcome-based task selection, relabeling, JSON repair or selective repetition.']}
    exp.pilot.write(path, manifest)
    return manifest


def prompt_for(task, arm, manifest):
    old = SOURCE / 'runs' / task['id'] / 'compact_json'
    material = exp.read(old / 'acquired.json')
    template = manifest['constraint_template'] if arm == 'routed_verdict' and use_constraint_audit(task['response_to_check']) else manifest['control_template']
    knowledge = '\n'.join(x for x in (task['knowledge'], material['knowledge']) if x)
    statement = manifest['context_wrapper'].format(question=task['question'], response=task['response_to_check'])
    return template.replace('[STATEMENT]', statement).replace('[KNOWLEDGE]', knowledge).strip(' \n')


def block(task, manifest, relay):
    routed = use_constraint_audit(task['response_to_check'])
    old = SOURCE / 'runs' / task['id'] / 'compact_json'
    planner = exp.read(old / 'planner/calls/001/response.json')['usage']
    for arm in ARMS:
        folder = ROOT / 'runs' / task['id'] / arm
        if (folder / 'result.json').exists():
            continue
        if routed:
            payload = exp.call(folder / 'verdict', prompt_for(task, arm, manifest), relay, exp.author_parser())
            response = folder / 'verdict/calls/001/response.json'
        else:
            response = old / 'verdict/calls/001/response.json'
            payload = exp.author_parser()(exp.read(response)['choices'][0]['message']['content'])
        usage = exp.read(response)['usage']
        prediction = payload['final_answer'].lower() if exp.gate.verdict(payload) else None
        exp.pilot.write(folder / 'result.json', {
            'id': task['id'], 'arm': arm, 'routed': routed,
            'status': 'completed' if prediction is not None else 'invalid_verdict',
            'prediction': prediction, 'model_calls': 2, 'logical_new_searches': 1,
            'new_model_calls': int(routed), 'new_searches': 0,
            'input_tokens': planner['prompt_tokens'] + usage['prompt_tokens'],
            'output_tokens': planner['completion_tokens'] + usage['completion_tokens'],
            'new_tokens': usage['total_tokens'] if routed else 0,
            'source_response': str(response.relative_to(exp.pilot.PROJECT))})


def compare(control, candidate, labels):
    changes = []
    helped = harmed = 0
    for a, b in zip(control, candidate):
        assert a['id'] == b['id']
        ga, gb = a['prediction'] == labels[a['id']], b['prediction'] == labels[b['id']]
        helped += gb and not ga
        harmed += ga and not gb
        if a['prediction'] != b['prediction']:
            changes.append({'id': a['id'], 'control': a['prediction'], 'candidate': b['prediction'], 'label': labels[a['id']]})
    n = helped + harmed
    return {'helped': helped, 'harmed': harmed, 'net': helped - harmed,
            'mcnemar_exact_p': min(1., 2 * sum(math.comb(n, k) for k in range(min(helped, harmed) + 1)) / 2 ** n) if n else 1.,
            'discordant': changes}


def finish(manifest):
    labels = {t['id']: t['label'] for t in exp.read(exp.context.BASE / 'manifest.json')['tasks']}
    rows = {a: [exp.read(ROOT / 'runs' / t['id'] / a / 'result.json') for t in manifest['tasks']] for a in ARMS}
    hashes, new_calls = {}, 0
    for arm in ARMS:
        for task, row in zip(manifest['tasks'], rows[arm]):
            routed = use_constraint_audit(task['response_to_check'])
            assert routed == row['routed'] == task['context_flagged']
            expected = ROOT / 'runs' / task['id'] / arm / 'verdict/calls/001/response.json' if routed else SOURCE / 'runs' / task['id'] / 'compact_json/verdict/calls/001/response.json'
            assert row['source_response'] == str(expected.relative_to(exp.pilot.PROJECT))
            request, response = exp.read(expected.with_name('request.json')), exp.read(expected)
            assert request == {'model': 'deepseek', 'messages': [
                {'role': 'system', 'content': exp.pilot.SYSTEM},
                {'role': 'user', 'content': prompt_for(task, arm, manifest)}], 'temperature': .5, 'max_tokens': 2048}
            assert len(list(expected.parent.parent.glob('*/response.json'))) == 1
            payload = exp.author_parser()(response['choices'][0]['message']['content'])
            prediction = payload['final_answer'].lower() if exp.gate.verdict(payload) else None
            assert prediction == row['prediction']
            planner = exp.read(SOURCE / 'runs' / task['id'] / 'compact_json/planner/calls/001/response.json')['usage']
            usage = response['usage']
            assert usage['total_tokens'] == usage['prompt_tokens'] + usage['completion_tokens']
            assert row['input_tokens'] == planner['prompt_tokens'] + usage['prompt_tokens']
            assert row['output_tokens'] == planner['completion_tokens'] + usage['completion_tokens']
            assert row['new_tokens'] == (usage['total_tokens'] if routed else 0)
            assert row['new_model_calls'] == int(routed)
            new_calls += int(routed)
            for p in (expected, expected.with_name('request.json')):
                hashes[str(p.relative_to(exp.pilot.PROJECT))] = exp.pilot.sha(p)
    assert new_calls == manifest['expected_new_model_calls']
    pairs = compare(rows[ARMS[0]], rows[ARMS[1]], labels)
    excluded = set(exp.read(SOURCE / 'summary.json')['sensitivity']['excluded_ids'])
    retained = {a: [r for r in rows[a] if r['id'] not in excluded] for a in ARMS}
    metrics = {a: exp.metrics(rows[a], labels) for a in ARMS}
    result = {'tasks': len(manifest['tasks']), 'arms': metrics,
        'routed_subset': {a: exp.metrics([r for r in rows[a] if r['routed']], labels) for a in ARMS},
        'paired': pairs, 'accuracy_screen_passed': pairs['net'] >= manifest['screen']['minimum_net_correct'] and all(x['valid'] == manifest['screen']['valid_per_arm'] for x in metrics.values()),
        'actual_new': {a: {'model_calls': sum(r['new_model_calls'] for r in rows[a]), 'tokens': sum(r['new_tokens'] for r in rows[a]), 'searches': 0} for a in ARMS},
        'sensitivity': {'excluded_ids': sorted(excluded), 'tasks': len(retained[ARMS[0]]),
            'arms': {a: exp.metrics(retained[a], labels) for a in ARMS},
            'paired': compare(retained[ARMS[0]], retained[ARMS[1]], labels)},
        'historical_best': exp.read(SOURCE / 'summary.json')['compact'],
        'limitations': manifest['limitations']}
    exp.pilot.write(ROOT / 'summary.json', result)
    exp.pilot.write(ROOT / 'audit.json', {'records_valid': True, 'source_evidence_frozen': True,
        'router_recomputed_from_text': True, 'tasks_per_arm': len(manifest['tasks']),
        'new_model_calls': new_calls, 'new_searches': 0,
        'manifest_sha256': exp.pilot.sha(ROOT / 'manifest.json'),
        'summary_sha256': exp.pilot.sha(ROOT / 'summary.json'), 'artifact_sha256': hashes})
    print(json.dumps({k: v for k, v in result.items() if k not in ('limitations', 'historical_best')}), flush=True)


if __name__ == '__main__':
    runner.ROOT = ROOT
    runner.prepare, runner.block, runner.finish = prepare, block, finish
    if '--audit' in sys.argv:
        finish(prepare())
    else:
        runner.main()
