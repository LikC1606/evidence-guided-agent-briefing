"""Paired input-repair diagnostic with fixed cached evidence, not an EGAB test."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import math
import os
import socket

from fire_egab_adapter import ProviderUnavailable
import run_fire_evidence_gate as gate
import run_fire_pilot as pilot
from audit_fire_felm_context import context_flags

ROOT = pilot.PROJECT / 'artifacts/fire-context-repair-20261015'
SOURCE = pilot.PROJECT / 'artifacts/fire-felm-context-audit-20261015'
BASE = pilot.PROJECT / 'artifacts/fire-serper-reproduction-20261014'
ARMS = ('response_only', 'question_and_response')


def read(path):
    return json.loads(path.read_text())


def prepare():
    saved = ROOT / 'manifest.json'
    if saved.exists():
        manifest = read(saved)
        for name, digest in manifest['input_hashes'].items():
            assert pilot.sha(pilot.PROJECT / name) == digest, name
        return manifest
    _, template = gate.author_templates()
    tasks, hashes = [], {}
    inputs = SOURCE / 'public-context-inputs.json'
    hashes[str(inputs.relative_to(pilot.PROJECT))] = pilot.sha(inputs)
    for path in (SOURCE / 'summary.json', BASE / 'manifest.json'):
        hashes[str(path.relative_to(pilot.PROJECT))] = pilot.sha(path)
    audit = read(SOURCE / 'summary.json')
    assert audit['exact_response_matches'] == 183 and not audit['ambiguous_ids']
    assert audit['original_label_check'] == {'checked': 183, 'matches_all_segments': 183}
    for item in read(inputs):
        assert set(item) == {'id', 'question', 'response_to_check'}
        path = BASE / 'runs' / item['id'] / 'result.json'
        row = read(path)
        assert row['claim'] == item['response_to_check']
        knowledge = '\n'.join(s['result'] for s in row['searches']['google_searches'])
        tasks.append({**item, 'knowledge': knowledge,
                      'context_flagged': bool(context_flags(item['response_to_check']))})
        hashes[str(path.relative_to(pilot.PROJECT))] = pilot.sha(path)
    assert len(tasks) == len({t['id'] for t in tasks}) == 183
    for name in ('scripts/run_fire_context_repair.py', 'scripts/audit_fire_felm_context.py',
                 'scripts/run_fire_evidence_gate.py', 'scripts/run_fire_pilot.py',
                 'scripts/fire_egab_adapter.py'):
        hashes[name] = pilot.sha(pilot.PROJECT / name)
    author = pilot.UPSTREAM / 'eval/fire/verify_atomic_claim.py'
    hashes[str(author.relative_to(pilot.PROJECT))] = pilot.sha(author)
    manifest = {
        'version': 'fire-context-repair-v1', 'tasks': tasks, 'arms': ARMS,
        'input_hashes': hashes, 'final_template': template,
        'context_wrapper': 'Original question (context for interpreting the statement):\n{question}\n\nStatement to verify (the response to that question):\n{response}',
        'model': 'deepseek', 'base_url': pilot.BASE, 'temperature': 0.5, 'max_tokens': 2048,
        'expected_verdicts': 366, 'new_search_budget': 0,
        'selection': 'All 183 exact-response matches within original FELM domain=wk; no outcome filtering. Original NaN input retained in the prior baseline, excluded from this restoration diagnostic.',
        'comparison': 'Concurrent fresh final verdicts with identical cached search evidence. Only the original public question and its identifying wrapper are added.',
        'ordering': 'Three concurrent task blocks, alternate arm order by task index.',
        'screen': 'All 366 verdicts valid; question arm at least 5 net correct above response arm; Macro-F1 no lower and total tokens no more than 1.5x. Pragmatic exploration criterion, not significance or a power calculation.',
        'limitations': [
            'Exposed benchmark used for development; not independent validation.',
            'An input repair is not an EGAB contribution, even if its score improves.',
            'No retrieval changes: cached evidence may still omit the original question constraints.',
            'Question premises are user-provided context, not independently verified facts.',
            'One stochastic generation per arm; source annotation ambiguities are retained.',
            'No claim about full FIRE trajectories or historical paper scores.']}
    pilot.write(saved, manifest)
    return manifest


def run_block(index, task, manifest):
    for arm in ARMS[index % 2:] + ARMS[:index % 2]:
        folder = ROOT / 'runs' / task['id'] / arm
        saved = folder / 'result.json'
        if saved.exists():
            continue
        statement = task['response_to_check']
        if arm == 'question_and_response':
            statement = manifest['context_wrapper'].format(question=task['question'], response=statement)
        text = manifest['final_template'].replace('[STATEMENT]', statement).replace('[KNOWLEDGE]', task['knowledge']).strip(' \n')
        # The API is the configured 47 endpoint; no Wikipedia/search proxy is needed.
        payload, _ = gate.call(folder, text, None)
        valid = gate.verdict(payload)
        response = read(folder / 'calls/001/response.json')
        usage = response.get('usage') or {}
        pilot.write(saved, {'id': task['id'], 'arm': arm, 'status': 'completed' if valid else 'invalid_output',
                           'prediction': payload['final_answer'].lower() if valid else None,
                           'input_tokens': usage.get('prompt_tokens', 0),
                           'output_tokens': usage.get('completion_tokens', 0)})
    return task['id']


def metrics(rows, labels):
    c = {'tp': 0, 'tn': 0, 'fp': 0, 'fn': 0}
    for row in rows:
        if row['status'] != 'completed':
            continue
        truth, pred = labels[row['id']], row['prediction']
        c[('tp' if pred == 'true' else 'fn') if truth == 'true' else ('fp' if pred == 'true' else 'tn')] += 1
    f1 = lambda pos, a, b: 2 * pos / (2 * pos + a + b) if 2 * pos + a + b else 0.0
    return {'attempted': len(rows), 'valid': sum(c.values()), 'correct': c['tp'] + c['tn'],
            'accuracy_all_tasks': (c['tp'] + c['tn']) / len(rows), 'confusion': c,
            'macro_f1': (f1(c['tp'], c['fp'], c['fn']) + f1(c['tn'], c['fp'], c['fn'])) / 2,
            'tokens': sum(r['input_tokens'] + r['output_tokens'] for r in rows)}


def analyze(manifest):
    labels = {t['id']: t['label'] for t in read(BASE / 'manifest.json')['tasks']}
    rows = {a: [read(ROOT / 'runs' / t['id'] / a / 'result.json') for t in manifest['tasks']] for a in ARMS}
    valid = all(r['status'] == 'completed' for values in rows.values() for r in values)
    m = {a: metrics(rows[a], labels) for a in ARMS}
    flagged = {t['id'] for t in manifest['tasks'] if t['context_flagged']}
    stratified = {name: {a: metrics([r for r in rows[a] if (r['id'] in flagged) == flag], labels)
                         for a in ARMS}
                  for name, flag in [('context_flagged', True), ('not_flagged', False)]}
    helped = harmed = 0
    discordant = []
    for a, b in zip(rows[ARMS[0]], rows[ARMS[1]]):
        assert a['id'] == b['id']
        good_a, good_b = a['prediction'] == labels[a['id']], b['prediction'] == labels[b['id']]
        helped += good_b and not good_a
        harmed += good_a and not good_b
        if a['prediction'] != b['prediction']:
            discordant.append({'id': a['id'], 'label': labels[a['id']],
                               'response_only': a['prediction'], 'question_and_response': b['prediction'],
                               'context_flagged': a['id'] in flagged})
    n = helped + harmed
    ratio = m[ARMS[1]]['tokens'] / m[ARMS[0]]['tokens'] if m[ARMS[0]]['tokens'] else None
    summary = {'all_valid': valid, 'arms': m, 'stratified': stratified, 'helped': helped, 'harmed': harmed,
               'mcnemar_exact_p': min(1., 2 * sum(math.comb(n, k) for k in range(min(helped, harmed) + 1)) / 2 ** n) if n else 1.,
               'question_token_ratio': ratio,
               'screen_passed': valid and helped - harmed >= 5 and m[ARMS[1]]['macro_f1'] >= m[ARMS[0]]['macro_f1'] and ratio <= 1.5,
               'new_searches': 0, 'host': socket.gethostname(), 'slurm_job_id': os.environ.get('SLURM_JOB_ID'),
               'limitations': manifest['limitations']}
    pilot.write(ROOT / 'summary.json', summary)
    pilot.write(ROOT / 'discordant.json', discordant)
    print(json.dumps(summary), flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--prepare', action='store_true')
    args = parser.parse_args()
    manifest = prepare()
    if args.prepare:
        print(json.dumps({'tasks': len(manifest['tasks']), 'expected_verdicts': 366, 'new_searches': 0}))
        return
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.environ.get('SLURM_JOB_ID')
    assert os.environ.get('WESTLAKEHPC_API_KEY'), 'Configured WestlakeHPC credential is missing'
    pool = ThreadPoolExecutor(max_workers=3)
    futures = [pool.submit(run_block, i, task, manifest) for i, task in enumerate(manifest['tasks'])]
    try:
        for n, future in enumerate(as_completed(futures), 1):
            task_id = future.result()
            pilot.write(ROOT / 'progress.json', {'completed_pairs': n, 'expected_pairs': 183,
                                                 'last_id': task_id, 'slurm_job_id': os.environ['SLURM_JOB_ID']})
    except (Exception, ProviderUnavailable) as exc:
        for future in futures:
            future.cancel()
        pilot.write(ROOT / 'failure.json', {'type': type(exc).__name__, 'slurm_job_id': os.environ['SLURM_JOB_ID']})
        raise
    finally:
        pool.shutdown(wait=True, cancel_futures=True)
    analyze(manifest)


if __name__ == '__main__':
    main()
