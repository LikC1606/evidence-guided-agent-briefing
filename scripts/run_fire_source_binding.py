"""Matched fresh verdicts: anonymous evidence, source records, entity binding."""
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import os
from pathlib import Path
import signal
import socket
import sys

import run_fire_clue_transfer as transfer

exp = transfer.exp
ROOT = exp.pilot.PROJECT / 'artifacts/fire-source-binding-20261015'
SOURCE_ARM = 'routed_control'
ARMS = ('anonymous_control', 'source_records', 'egab_source_binding')
BINDING_TEMPLATE = '''Verify the RESPONSE as an answer to the original QUESTION using the numbered source records and factual reasoning.

Resolve the response candidate in the question's context first. A surname or name completion can answer a question that already supplies the first name; do not demand that it repeat supplied words. Preserve the question's explicit identifying conditions without inventing extra ones or assuming its premises are true.

Keep each factual passage attached to its source and subject. A page title is a subject hint, not proof of every requested condition. Do not transfer facts between people, infer that a famous namesake is the only possible candidate, or substitute a rival for the proposed answer. A rival matters only through an incompatible defining condition. Missing support or an irrelevant result is not counterevidence. Use reliable background knowledge if necessary, and identify it as background rather than claiming a snippet said it. Still give your best binary factual verdict; do not automatically accept an unverified answer.

Return only one flat JSON object with five string fields, with no nested objects or arrays:
- decisive_check: in one sentence, identify the response candidate and the decisive answer condition.
- evidence_assessment: in at most two sentences, say whether the evidence supports, contradicts, or leaves that condition unresolved, keeping the source subject explicit.
- evidence_source: the ID S1, S2 or S3 of the single most decisive passage, or background or none when appropriate.
- evidence_quote: one short verbatim substring of that record's snippet, title or attribute value; empty for background or none. This records provenance, not independent truth verification.
- final_answer: exactly True or False as a string. A material factual error makes the response False; harmless wording differences do not. Escape quotation marks within strings.

KNOWLEDGE:
[KNOWLEDGE]

STATEMENT:
[STATEMENT]'''


def source_folder(task):
    return transfer.ROOT / 'runs' / task['id'] / SOURCE_ARM


def records(task):
    material = exp.read(source_folder(task) / 'acquired.json')
    return [dict(source_id=f'S{i}', title=s.get('title', ''), url=s.get('link', ''),
                 snippet=s.get('snippet', ''), attributes=s.get('attributes', {}))
            for i, s in enumerate(material['sources'], 1)]


def prepare():
    path = ROOT / 'manifest.json'
    if path.exists():
        manifest = exp.read(path)
        for name, digest in manifest['input_hashes'].items():
            assert exp.pilot.sha(exp.pilot.PROJECT / name) == digest, name
        assert manifest['binding_template'] == BINDING_TEMPLATE
        return manifest
    old = transfer.prepare()
    assert exp.read(transfer.ROOT / 'audit.json')['records_valid']
    files = [Path(__file__), transfer.ROOT / 'manifest.json', transfer.ROOT / 'audit.json']
    for task in old['tasks']:
        folder = source_folder(task)
        assert exp.read(folder / 'result.json')['status'] == 'completed'
        files.extend(folder / name for name in ('acquired.json', 'search/request.json',
                     'search/response.json', 'planner/calls/001/response.json'))
    hashes = dict(old['input_hashes'])
    hashes.update({str(p.relative_to(exp.pilot.PROJECT)): exp.pilot.sha(p) for p in files})
    manifest = {
        'version': 'fire-source-binding-v1', 'tasks': old['tasks'], 'arms': list(ARMS),
        'source_arm': SOURCE_ARM, 'context_wrapper': old['context_wrapper'],
        'control_template': old['final_template'], 'binding_template': BINDING_TEMPLATE,
        'input_hashes': hashes, 'labels_path': str((transfer.ROOT / 'labels.json').relative_to(exp.pilot.PROJECT)),
        'model': 'deepseek', 'temperature': .5, 'max_tokens': 2048,
        'maximum_new_model_calls': 3 * len(old['tasks']), 'new_searches': 0,
        'ordering': 'Three concurrent task blocks; rotate all three verdict arms by task index. One fresh final generation per arm; no selective rerolls.',
        'primary': 'egab_source_binding vs source_records: same retrieved records and available source metadata. Report anonymous_control as the fresh legacy reference.',
        'screen': 'At least two net correct improvements over both fresh references, no loss in either class recall, positive question-pair gain over source_records, all outputs valid. Exploratory engineering floor, not statistical power or publication evidence.',
        'provenance': 'Audit a cited source ID and exact quote against only that record. Background/none require empty quotes. Quote validity is not semantic verification and does not change the prediction.',
        'limitations': ['All 38 responses are exposed development data. The intervention was motivated by observed failures; this is not held-out validation.',
                       'Source-record arm exposes existing title/URL metadata absent from the anonymous baseline; it changes available information as well as boundaries.',
                       'Binding vs source-record arm changes instructions and adds two flat citation fields; their effects are not separated.',
                       'One stochastic generation, 19 question pairs with entity/template overlap, original ambiguous labels retained.',
                       'Fixed evidence and one-search logical pipeline; not original adaptive FIRE or the full EGAB system.'],
    }
    exp.pilot.write(path, manifest)
    print(json.dumps({'tasks': len(old['tasks']), 'new_calls': manifest['maximum_new_model_calls'], 'new_searches': 0}), flush=True)
    return manifest


def prompt_for(task, arm, manifest):
    if arm == ARMS[0]:
        knowledge = exp.read(source_folder(task) / 'acquired.json')['knowledge']
    else:
        knowledge = json.dumps(records(task), ensure_ascii=False, separators=(',', ':'))
    template = manifest['binding_template'] if arm == ARMS[2] else manifest['control_template']
    statement = manifest['context_wrapper'].format(question=task['question'], response=task['response_to_check'])
    return template.replace('[KNOWLEDGE]', knowledge).replace('[STATEMENT]', statement).strip(' \n')


def decode(response):
    content = response['choices'][0]['message']['content']
    return exp.author_parser()(content) if isinstance(content, str) else None


def citation_check(task, payload):
    if not isinstance(payload, dict):
        return {'valid': False, 'reason': 'invalid_output'}
    source, quote = payload.get('evidence_source'), payload.get('evidence_quote')
    if source in ('background', 'none'):
        return {'valid': quote == '', 'reason': source}
    record = next((r for r in records(task) if r['source_id'] == source), None)
    if record is None or not isinstance(quote, str) or not quote.strip():
        return {'valid': False, 'reason': 'missing_source_or_quote'}
    fields = [record['title'], record['snippet']] + [str(v) for v in record['attributes'].values()]
    return {'valid': any(quote in value for value in fields), 'reason': 'source_quote'}


def block(index, task, manifest, relay):
    shift = index % len(ARMS)
    for arm in ARMS[shift:] + ARMS[:shift]:
        folder = ROOT / 'runs' / task['id'] / arm
        if (folder / 'result.json').exists():
            continue
        payload = transfer.safe_call(folder / 'verdict', prompt_for(task, arm, manifest), relay)
        prediction = payload['final_answer'].lower() if exp.gate.verdict(payload) else None
        usage = exp.read(folder / 'verdict/calls/001/response.json')['usage']
        row = {'id': task['id'], 'arm': arm, 'prediction': prediction,
               'status': 'completed' if prediction is not None else 'invalid_verdict',
               'model_calls': 1, 'logical_new_searches': 0,
               'input_tokens': usage['prompt_tokens'], 'output_tokens': usage['completion_tokens']}
        if arm == ARMS[2]:
            row['citation'] = citation_check(task, payload)
        exp.pilot.write(folder / 'result.json', row)


def question_comparison(control, candidate, tasks, labels):
    ca = {r['id']: r for r in control}
    cb = {r['id']: r for r in candidate}
    groups = {}
    for task in tasks:
        groups.setdefault(task['question_id'], []).append(task['id'])
    a = {q: sum(ca[i]['prediction'] == labels[i] for i in ids) for q, ids in groups.items()}
    b = {q: sum(cb[i]['prediction'] == labels[i] for i in ids) for q, ids in groups.items()}
    changes = {q: b[q] - a[q] for q in groups}
    distribution = {0: 1}
    diffs = [abs(d) for d in changes.values() if d]
    for d in diffs:
        nxt = {}
        for total, count in distribution.items():
            for sign in (-1, 1):
                value = total + sign * d
                nxt[value] = nxt.get(value, 0) + count
        distribution = nxt
    return {'control_both_correct': sum(n == 2 for n in a.values()),
            'candidate_both_correct': sum(n == 2 for n in b.values()), 'score_changes': changes,
            'exact_sign_flip_p': sum(n for value, n in distribution.items() if abs(value) >= abs(sum(changes.values()))) / 2 ** len(diffs)}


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
            payload = decode(response)
            prediction = payload['final_answer'].lower() if exp.gate.verdict(payload) else None
            assert (row['id'], row['arm'], row['prediction'], row['status']) == (task['id'], arm, prediction, 'completed' if prediction is not None else 'invalid_verdict')
            assert row['model_calls'] == 1 and row['logical_new_searches'] == 0
            usage = response['usage']
            assert (row['input_tokens'], row['output_tokens']) == (usage['prompt_tokens'], usage['completion_tokens'])
            assert usage['total_tokens'] == usage['prompt_tokens'] + usage['completion_tokens']
            if arm == ARMS[2]:
                assert row['citation'] == citation_check(task, payload)
            for p in (path / 'request.json', path / 'response.json'):
                hashes[str(p.relative_to(ROOT))] = exp.pilot.sha(p)
            rows[arm].append(row)
    metrics = {a: exp.metrics(r, labels) for a, r in rows.items()}
    pairs = {a: {'responses': transfer.clue.previous.compare(rows[a], rows[ARMS[2]], labels),
                 'questions': question_comparison(rows[a], rows[ARMS[2]], manifest['tasks'], labels)} for a in ARMS[:2]}
    cited = rows[ARMS[2]]
    citations = {'valid': sum(r['citation']['valid'] for r in cited), 'attempted': len(cited),
                 'source_quotes': sum(r['citation']['reason'] == 'source_quote' for r in cited),
                 'background': sum(r['citation']['reason'] == 'background' for r in cited),
                 'none': sum(r['citation']['reason'] == 'none' for r in cited)}
    passed = all(v['valid'] == len(manifest['tasks']) for v in metrics.values())
    for arm in ARMS[:2]:
        passed = passed and pairs[arm]['responses']['net'] >= 2
        passed = passed and all(metrics[ARMS[2]]['confusion'][k] >= metrics[arm]['confusion'][k] for k in ('tp', 'tn'))
    q = pairs[ARMS[1]]['questions']
    passed = bool(passed and q['candidate_both_correct'] > q['control_both_correct'])
    replay_tokens = sum(exp.read(source_folder(t) / 'planner/calls/001/response.json')['usage']['total_tokens'] for t in manifest['tasks'])
    result = {'tasks': len(manifest['tasks']), 'questions': len(manifest['tasks']) // 2,
              'arms': metrics, 'binding_vs': pairs, 'citations': citations,
              'engineering_screen_passed': passed, 'new_searches': 0,
              'new_model_calls': sum(v['model_calls'] for v in metrics.values()),
              'logical_pipeline_tokens': {a: v['tokens'] + replay_tokens for a, v in metrics.items()},
              'replayed_searches_per_arm': len(manifest['tasks']), 'limitations': manifest['limitations']}
    assert result['new_model_calls'] == manifest['maximum_new_model_calls']
    exp.pilot.write(ROOT / 'summary.json', result)
    exp.pilot.write(ROOT / 'audit.json', {'records_valid': True, 'manifest_sha256': exp.pilot.sha(ROOT / 'manifest.json'), 'summary_sha256': exp.pilot.sha(ROOT / 'summary.json'), 'call_sha256': hashes})
    print(json.dumps({k: v for k, v in result.items() if k != 'limitations'}), flush=True)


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
