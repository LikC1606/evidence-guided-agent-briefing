"""Compress final instructions with fixed, replayed planning and evidence."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import signal
import socket
import sys

import run_fire_compact_json as baseline

exp = baseline.exp
compact = baseline.previous.compact
SOURCE = baseline.ROOT
ROOT = exp.pilot.PROJECT / 'artifacts/fire-lean-verdict-20261015'
ARM = 'lean_verdict'
FINAL_TEMPLATE = '''Assess STATEMENT's factual accuracy using KNOWLEDGE, in the original question's context.
Reason step by step and summarize key evidence internally. Return only JSON: {"final_answer":"True" or "False"}.

KNOWLEDGE:
[KNOWLEDGE]

STATEMENT:
[STATEMENT]'''


def prepare():
    exp.prepare()
    path = ROOT / 'manifest.json'
    if path.exists():
        manifest = exp.read(path)
        for name, digest in manifest['input_hashes'].items():
            assert exp.pilot.sha(exp.pilot.PROJECT / name) == digest, name
        assert manifest['final_template'] == FINAL_TEMPLATE
        return manifest
    manifest = dict(exp.read(SOURCE / 'manifest.json'))
    inputs = dict(manifest['input_hashes'])
    for p in (Path(__file__), SOURCE / 'manifest.json', SOURCE / 'summary.json', SOURCE / 'audit.json'):
        inputs[str(p.relative_to(exp.pilot.PROJECT))] = exp.pilot.sha(p)
    manifest.update({
        'version': 'fire-lean-verdict-v1', 'arms': [ARM],
        'priors': {ARM: manifest['priors']['compact_json']},
        'final_template': FINAL_TEMPLATE, 'input_hashes': inputs,
        'source_arm': 'compact_json', 'source_metrics': exp.read(SOURCE / 'summary.json')['compact'],
        'expected_new_model_calls': 183, 'new_searches': 0,
        'logical_pipeline_model_calls': 366, 'logical_pipeline_searches': 183,
        'screen': {'valid_minimum': 180, 'minimum_correct': 143,
                   'maximum_pipeline_tokens_vs_source': .94,
                   'meaning': 'Exploratory engineering floor, not statistical non-inferiority.'},
        'change': 'Only shorten final-verdict instructions and make reasoning internal. Public question, response, prior, planned query and all evidence remain fixed.',
        'replay': 'Copy each source planner request/response and complete parsed search response exactly; charge their original planning tokens in the logical pipeline cost. Generate a fresh final verdict once.',
        'limitations': [
            'Fourth sequential cost candidate on exposed development tasks, using historical controls.',
            'Same task/evidence comparison, but one stochastic generation per condition.',
            'Final instructions and reasoning-output policy change; not lossless compression or original FIRE reproduction.',
            'Source contamination and evidence-applicability issues are inherited.',
            'No task filtering, relabeling, parse repair, successful-output reroll or new search.']})
    exp.pilot.write(path, manifest)
    return manifest


def copy_record(source, target, hashes):
    value = exp.read(source)
    if target.exists():
        assert exp.read(target) == value
    else:
        exp.pilot.write(target, value)
    hashes[str(source.relative_to(exp.pilot.PROJECT))] = exp.pilot.sha(source)


def block(task, manifest, relay):
    folder = ROOT / 'runs' / task['id'] / ARM
    if (folder / 'result.json').exists():
        return
    old = SOURCE / 'runs' / task['id'] / manifest['source_arm']
    copied = {}
    for name in ('request.json', 'response.json'):
        copy_record(old / 'planner/calls/001' / name, folder / 'planner/calls/001' / name, copied)
    for name in ('request.json', 'response.json', 'sources.json'):
        copy_record(old / 'search' / name, folder / 'search' / name, copied)
    copy_record(old / 'acquired.json', folder / 'acquired.json', copied)
    exp.pilot.write(folder / 'replay.json', {'source_sha256': copied,
        'new_planner_calls': 0, 'new_searches': 0, 'planner_tokens_charged': True})
    material = exp.read(folder / 'acquired.json')
    knowledge = '\n'.join(x for x in (task['knowledge'], material['knowledge']) if x)
    statement = manifest['context_wrapper'].format(question=task['question'], response=task['response_to_check'])
    prompt = FINAL_TEMPLATE.replace('[STATEMENT]', statement).replace('[KNOWLEDGE]', knowledge).strip(' \n')
    payload = exp.call(folder / 'verdict', prompt, relay, exp.author_parser())
    prediction = payload['final_answer'].lower() if exp.gate.verdict(payload) else None
    planner = exp.read(folder / 'planner/calls/001/response.json')['usage']
    verdict = exp.read(folder / 'verdict/calls/001/response.json')['usage']
    row = {'id': task['id'], 'arm': ARM, 'status': 'completed' if prediction is not None else 'invalid_verdict',
           'prediction': prediction, 'query': material['query'], 'model_calls': 2,
           'logical_new_searches': 1, 'new_model_calls': 1, 'new_searches': 0,
           'input_tokens': planner['prompt_tokens'] + verdict['prompt_tokens'],
           'output_tokens': planner['completion_tokens'] + verdict['completion_tokens']}
    exp.pilot.write(folder / 'result.json', row)


def finish(manifest):
    compact.ROOT, compact.ARM = ROOT, ARM
    compact.analyze(manifest)
    result = exp.read(ROOT / 'summary.json')
    labels = {t['id']: t['label'] for t in exp.read(exp.context.BASE / 'manifest.json')['tasks']}
    rows = [exp.read(ROOT / 'runs' / t['id'] / ARM / 'result.json') for t in manifest['tasks']]
    old_source = compact.SOURCE
    try:
        compact.SOURCE = SOURCE
        pairs = compact.paired(manifest['source_arm'], rows, labels)
    finally:
        compact.SOURCE = old_source
    pairs['token_ratio'] = result['compact']['tokens'] / manifest['source_metrics']['tokens']
    result['historical_comparisons'][manifest['source_arm']] = pairs
    excluded = set(result['sensitivity']['excluded_ids'])
    excluded.update(exp.read(SOURCE / 'summary.json')['sensitivity']['excluded_ids'])
    retained = [r for r in rows if r['id'] not in excluded]
    result['sensitivity'] = {
        'excluded_ids': sorted(excluded), 'tasks': len(retained),
        'compact': exp.metrics(retained, labels),
        'source': exp.metrics([exp.read(SOURCE / 'runs' / r['id'] / manifest['source_arm'] / 'result.json') for r in retained], labels),
        'boundary': 'Posthoc common exclusions of Hugging Face dataset hits; other leakage may remain.'}
    passed = (result['compact']['valid'] >= manifest['screen']['valid_minimum']
              and result['compact']['correct'] >= manifest['screen']['minimum_correct']
              and pairs['token_ratio'] <= manifest['screen']['maximum_pipeline_tokens_vs_source'])
    result.update({'candidate_name': ARM, 'compression_screen_passed': passed,
        'cost_basis': 'Pipeline totals include the replayed planner; actual new spend is the verdict stage only.',
        'new_model_calls': result['stages']['verdict']['calls'], 'new_searches': 0,
        'new_tokens': result['stages']['verdict']['input'] + result['stages']['verdict']['output'],
        'replayed_planner_calls': result['stages']['planner']['calls'],
        'replayed_search_responses': len(rows)})
    exp.pilot.write(ROOT / 'summary.json', result)
    compact.audit(manifest)
    hashes = {}
    for task in manifest['tasks']:
        folder = ROOT / 'runs' / task['id'] / ARM
        for name, digest in exp.read(folder / 'replay.json')['source_sha256'].items():
            source = exp.pilot.PROJECT / name
            assert exp.pilot.sha(source) == digest
            relative = source.relative_to(SOURCE / 'runs' / task['id'] / manifest['source_arm'])
            assert exp.read(source) == exp.read(folder / relative)
            hashes[name] = digest
    audit = exp.read(ROOT / 'audit.json')
    audit.update({'source_replay_verified': True, 'replayed_source_sha256': hashes,
                  'new_model_calls': result['new_model_calls'], 'new_searches': 0,
                  'logical_pipeline_calls': result['compact']['model_calls']})
    exp.pilot.write(ROOT / 'audit.json', audit)
    print(json.dumps({'metrics': result['compact'], 'compression_screen_passed': passed}), flush=True)


def main():
    manifest = prepare()
    if '--prepare' in sys.argv:
        return
    if '--relay' in sys.argv:
        server = exp.relay_base.ThreadingHTTPServer((socket.gethostbyname('login01'), 0), exp.relay_base.Handler)
        exp.pilot.write(ROOT / 'relay.json', {'url': f'http://{server.server_address[0]}:{server.server_address[1]}', 'pid': os.getpid()})
        signal.alarm(3600)
        server.serve_forever()
        return
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.environ.get('SLURM_JOB_ID')
    relay = exp.read(ROOT / 'relay.json')['url']
    exp.pilot.write(ROOT / 'runtime.json', {'host': socket.gethostname(), 'slurm_job_id': os.environ['SLURM_JOB_ID'],
                                          'manifest_sha256': exp.pilot.sha(ROOT / 'manifest.json')})
    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(block, t, manifest, relay) for t in manifest['tasks']]
        for n, future in enumerate(as_completed(futures), 1):
            future.result()
            exp.pilot.write(ROOT / 'progress.json', {'completed_blocks': n, 'expected_blocks': len(futures)})
    finish(manifest)


if __name__ == '__main__':
    main()
