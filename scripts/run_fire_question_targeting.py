"""Matched-budget question-conditioned retrieval component diagnostic.

All arms see the restored question. This is not the full adaptive FIRE loop or
the complete EGAB compiler and feedback-ledger intervention.
"""
import argparse
import ast
from concurrent.futures import ThreadPoolExecutor, as_completed
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import signal
import socket
from urllib.request import ProxyHandler, Request, build_opener
from urllib.error import HTTPError

from fire_egab_adapter import EvidenceModel, ProviderUnavailable
import run_fire_context_repair as context
import run_fire_context_repair_relay as relay_base
import run_fire_evidence_gate as gate
import run_fire_pilot as pilot

ROOT = pilot.PROJECT / 'artifacts/fire-question-targeting-20261015'
ARMS = ('initial_only', 'generic_search', 'prose_prior', 'egab_prior')
SEARCH_ARMS = ARMS[1:]
QUERY_TEMPLATE = '''You are given an original QUESTION, a RESPONSE to fact-check, and existing KNOWLEDGE.
Propose ONE new Google search query that would provide additional evidence useful for deciding whether the response is factually accurate in the context of the question. Do not give a verdict.
{prior}
Return only a JSON object: {{"search_query": "your query"}}.

QUESTION:
{question}

RESPONSE TO VERIFY:
{response}

KNOWLEDGE:
{knowledge}'''
CARDS = [
    {'card_id': 'question-binding', 'source': 'FELM author data description: original prompt and response are separate fields.',
     'claim': 'The question may supply the relationship and scope needed to interpret a response.',
     'rival': 'A fact about the named candidate alone already resolves the response in context.',
     'test': 'Locate a specific question condition whose connection to the response is absent from the existing evidence.',
     'applicability': 'Use only conditions explicitly stated in the original question or response; do not invent a replacement question.',
     'falsification': 'If the condition is already directly addressed, select a different unresolved factual relation.',
     'abstain_if': 'An unclear question supplies no interpretable condition; use an ordinary relevant query instead.'},
    {'card_id': 'discriminating-query', 'source': 'Author-designed transfer hypothesis from exposed development diagnosis; not a validated literature result.',
     'claim': 'A query about an unresolved identifying condition may distinguish a correct candidate from a familiar namesake.',
     'rival': 'A general biography or existence search supplies the necessary distinguishing fact.',
     'test': 'Use the one-query budget to seek the response candidate together with a concrete unresolved role, event, origin, time or relationship from the question. Avoid a name-only biography query when it leaves that condition untested.',
     'applicability': 'A condition can be true or false; form the query without assuming that the response candidate satisfies it.',
     'falsification': 'A returned page about a different person, relation or period does not resolve the proposed distinction.',
     'abstain_if': 'No distinguishable condition is present; query the response factual claim directly.'},
    {'card_id': 'evidence-boundary', 'source': 'Author-designed conservative evidence-use policy; not an independent fact verdict.',
     'claim': 'A relevant result can still omit the relationship needed to check the answer.',
     'rival': 'Topic overlap is sufficient to establish the full answer.',
     'test': 'Prefer a query likely to return a direct record of the selected relationship, rather than another generic introduction.',
     'applicability': 'Keep the original date, place, quantity and attribution when they matter; do not silently update them to the present.',
     'falsification': 'Missing support is not a factual contradiction, and the question premises are not themselves verified facts.',
     'abstain_if': 'A false or ambiguous premise cannot be resolved by search alone; do not invent evidence.'}
]


def read(path):
    return json.loads(path.read_text())


def author_parser():
    path = pilot.UPSTREAM / 'common/utils.py'
    nodes = [n for n in ast.parse(path.read_text()).body
             if isinstance(n, ast.FunctionDef) and n.name == 'extract_json_from_output']
    assert len(nodes) == 1
    namespace = {'json': json, 're': re}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), str(path), 'exec'), namespace)
    return namespace['extract_json_from_output']


def prior_text(arm):
    if arm == 'generic_search':
        return 'Seek relevant information not already present in the knowledge.'
    if arm == 'prose_prior':
        return '\n\n'.join('\n'.join(card.values()) for card in CARDS)
    assert arm == 'egab_prior'
    return json.dumps(CARDS, ensure_ascii=False, indent=2)


def prepare():
    path = ROOT / 'manifest.json'
    if path.exists():
        manifest = read(path)
        for name, digest in manifest['input_hashes'].items():
            assert pilot.sha(pilot.PROJECT / name) == digest, name
        assert manifest['cards'] == CARDS and manifest['query_template'] == QUERY_TEMPLATE
        return manifest
    source = context.ROOT / 'manifest.json'
    previous = read(source)
    tasks = [{key: t[key] for key in ('id', 'question', 'response_to_check', 'knowledge', 'context_flagged')}
             for t in previous['tasks']]
    assert len(tasks) == 183 and sum(t['context_flagged'] for t in tasks) == 20
    prose = prior_text('prose_prior')
    structured = prior_text('egab_prior')
    assert all(value in prose and value in structured for card in CARDS for value in card.values())
    names = ['scripts/run_fire_question_targeting.py', 'scripts/run_fire_context_repair.py',
             'scripts/run_fire_context_repair_relay.py', 'scripts/run_fire_evidence_gate.py',
             'scripts/run_fire_pilot.py', 'scripts/fire_egab_adapter.py',
             str(source.relative_to(pilot.PROJECT)),
             str((context.BASE / 'manifest.json').relative_to(pilot.PROJECT))]
    for rel in ('common/utils.py', 'eval/fire/query_serper.py', 'eval/fire/verify_atomic_claim.py'):
        names.append(str((pilot.UPSTREAM / rel).relative_to(pilot.PROJECT)))
    snapshot = pilot.PROJECT / 'artifacts/fire-felm-context-audit-20261015/source/felm-readme.md'
    quote = 'the prompt for generating response'
    text = snapshot.read_text()
    assert quote in text
    names.append(str(snapshot.relative_to(pilot.PROJECT)))
    manifest = {'version': 'fire-question-targeting-v1', 'tasks': tasks, 'arms': ARMS,
        'cards': CARDS, 'query_template': QUERY_TEMPLATE,
        'priors': {a: prior_text(a) for a in SEARCH_ARMS},
        'context_wrapper': previous['context_wrapper'], 'final_template': previous['final_template'],
        'input_hashes': {name: pilot.sha(pilot.PROJECT / name) for name in names},
        'source_evidence': {'path': str(snapshot.relative_to(pilot.PROJECT)), 'quote': quote,
                            'offset': text.index(quote), 'supports': 'Original questions exist; does not validate the proposed retrieval policy.'},
        'model': 'deepseek', 'base_url': pilot.BASE, 'temperature': 0.5, 'max_tokens': 2048,
        'expected_verdicts': 732, 'maximum_new_model_calls': 1281, 'maximum_new_searches': 549,
        'search_parameters': {'gl': 'us', 'hl': 'en', 'num': 3, 'k': 3},
        'search_parser': 'Unmodified author Serper parser, including answerBox, knowledgeGraph and organic attributes.',
        'selection': 'All 183 restored development tasks; no outcome filtering or relabeling.',
        'ordering': 'Three concurrent task blocks; rotate planner order and final verdict order by task index.',
        'budget': 'One planner and at most one new search per search arm; no new search in initial_only. All final prompts omit priors and include the identical original question wrapper.',
        'query_cache': 'Only identical queries within the same task share a response; each arm is charged one logical search. No sibling-arm output is exposed to the agent.',
        'primary': 'egab_prior vs prose_prior: same prior field values, different rendering. Static component only, no feedback ledger.',
        'secondary': 'Prior arms vs generic_search at equal query budget; all search arms vs concurrent initial_only.',
        'screen': {'validity': 'At least 180/183 valid per arm; missing outputs remain in accuracy denominator.',
                   'prior_content': 'prose_prior exceeds generic_search by >=5 correct, Macro-F1 does not decrease and tokens <=1.5x generic.',
                   'egab_component': 'egab_prior exceeds both prose_prior and generic_search by >=5 correct, Macro-F1 does not decrease and tokens <=1.5x each.',
                   'retrieval_value': 'A promoted search arm also exceeds initial_only by >=5 correct; cost is separately reported.',
                   'interpretation': 'Pragmatic exploratory floors, not statistical power or publication criteria.'},
        'limitations': ['Exposed historical benchmark, single stochastic run, no independent validation.',
                        'Fixed-budget continuation diagnostic, not original adaptive FIRE reproduction.',
                        'Static EGAB prior rendering only: no full compiler, independent review or feedback ledger.',
                        'Generic condition rules are transfer hypotheses, not newly established method novelty.',
                        'Question premises and benchmark labels may be ambiguous; retain all original labels.',
                        'New snippets do not by themselves prove factual truth or mechanism.']}
    pilot.write(path, manifest)
    print(json.dumps({'prepared_tasks': len(tasks), 'verdicts': 732, 'maximum_new_searches': 549}), flush=True)
    return manifest


def call(folder, prompt, proxy, parse):
    model = EvidenceModel(folder, 'fire', '', [], [], proxy, parse)
    try:
        content, _ = model.generate(prompt)
    finally:
        model.client.close()
    return parse(content)


def search(folder, query, relay_url, manifest):
    import requests
    saved = folder / 'sources.json'
    params = {'q': query, **manifest['search_parameters']}
    request = {'url': 'https://google.serper.dev/search', 'params': params,
               'credential': 'Relay-side configured SERPER_API_KEY; never persisted.'}
    request_path = folder / 'request.json'
    if request_path.exists():
        assert read(request_path) == request
    else:
        pilot.write(request_path, request)
    if saved.exists():
        return read(saved)
    session = requests.Session()
    session.trust_env = False
    try:
        response = session.post(relay_url + '/search', json=params, timeout=70)
        raw = response.json()
        pilot.write(folder / 'response.json', {'status': response.status_code, 'body': raw})
        response.raise_for_status()
        assert isinstance(raw, dict) and 'error' not in raw
    finally:
        session.close()
    path = pilot.UPSTREAM / 'eval/fire/query_serper.py'
    spec = importlib.util.spec_from_file_location('question_targeting_serper', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    parsed = module.SerperAPI('parser-only', k=3)._parse_results(raw)
    value = {'query': query, 'knowledge': parsed, 'sources': raw.get('organic', [])[:3]}
    pilot.write(saved, value)
    return value


def run_block(index, task, manifest, relay_url):
    folder = ROOT / 'runs' / task['id']
    if (folder / 'block.json').exists():
        return
    parse = author_parser()
    knowledge = {'initial_only': task['knowledge']}
    queries, cache = {}, {}
    for arm in SEARCH_ARMS[index % 3:] + SEARCH_ARMS[:index % 3]:
        prompt = QUERY_TEMPLATE.format(prior=manifest['priors'][arm], question=task['question'],
                                       response=task['response_to_check'], knowledge=task['knowledge'])
        payload = call(folder / arm / 'planner', prompt, relay_url, parse)
        query = payload.get('search_query') if isinstance(payload, dict) else None
        if not isinstance(query, str) or not query.strip() or payload.get('final_answer'):
            continue
        query = query.strip()
        if query not in cache:
            cache[query] = search(folder / arm / 'search', query, relay_url, manifest)
        extra = cache[query]
        pilot.write(folder / arm / 'acquired.json', extra)
        queries[arm] = query
        knowledge[arm] = '\n'.join(x for x in (task['knowledge'], extra['knowledge']) if x)
    statement = manifest['context_wrapper'].format(question=task['question'], response=task['response_to_check'])
    rows = []
    for arm in ARMS[index % 4:] + ARMS[:index % 4]:
        prediction, status = None, 'invalid_planner'
        if arm in knowledge:
            prompt = manifest['final_template'].replace('[STATEMENT]', statement).replace('[KNOWLEDGE]', knowledge[arm]).strip(' \n')
            payload = call(folder / arm / 'verdict', prompt, relay_url, parse)
            if gate.verdict(payload):
                prediction, status = payload['final_answer'].lower(), 'completed'
            else:
                status = 'invalid_verdict'
        responses = [read(p) for p in (folder / arm).glob('*/calls/*/response.json')]
        row = {'id': task['id'], 'arm': arm, 'status': status, 'prediction': prediction,
               'query': queries.get(arm), 'logical_new_searches': int(arm in queries),
               'model_calls': len(responses),
               'input_tokens': sum(r['usage']['prompt_tokens'] for r in responses),
               'output_tokens': sum(r['usage']['completion_tokens'] for r in responses)}
        pilot.write(folder / arm / 'result.json', row)
        rows.append(row)
    pilot.write(folder / 'block.json', rows)


def metrics(rows, labels):
    result = context.metrics(rows, labels)
    result['model_calls'] = sum(r['model_calls'] for r in rows)
    result['logical_new_searches'] = sum(r['logical_new_searches'] for r in rows)
    return result


def analyze(manifest):
    labels = {t['id']: t['label'] for t in read(context.BASE / 'manifest.json')['tasks']}
    rows = {a: [read(ROOT / 'runs' / t['id'] / a / 'result.json') for t in manifest['tasks']] for a in ARMS}
    scores = {a: metrics(values, labels) for a, values in rows.items()}
    pairs, discordant = {}, []
    comparisons = [('generic_search', a) for a in ('prose_prior', 'egab_prior')]
    comparisons += [('prose_prior', 'egab_prior')] + [('initial_only', a) for a in SEARCH_ARMS]
    for control, treatment in comparisons:
        helped = harmed = 0
        for a, b in zip(rows[control], rows[treatment]):
            assert a['id'] == b['id']
            ga, gb = a['prediction'] == labels[a['id']], b['prediction'] == labels[b['id']]
            helped += gb and not ga
            harmed += ga and not gb
            if a['prediction'] != b['prediction']:
                discordant.append({'id': a['id'], 'control': control, 'treatment': treatment,
                                   'control_prediction': a['prediction'], 'treatment_prediction': b['prediction'],
                                   'label': labels[a['id']]})
        n = helped + harmed
        pairs[treatment + '_vs_' + control] = {'helped': helped, 'harmed': harmed, 'net': helped - harmed,
            'mcnemar_exact_p': min(1., 2 * sum(math.comb(n, k) for k in range(min(helped, harmed) + 1)) / 2 ** n) if n else 1.,
            'token_ratio': scores[treatment]['tokens'] / scores[control]['tokens']}
    flagged = {t['id'] for t in manifest['tasks'] if t['context_flagged']}
    strata = {name: {a: metrics([r for r in rows[a] if (r['id'] in flagged) == flag], labels) for a in ARMS}
              for name, flag in [('context_flagged', True), ('not_flagged', False)]}
    valid = all(m['valid'] >= 180 for m in scores.values())
    def beats(a, b, cost=True):
        p = pairs[a + '_vs_' + b]
        return p['net'] >= 5 and scores[a]['macro_f1'] >= scores[b]['macro_f1'] and (not cost or p['token_ratio'] <= 1.5)
    summary = {'tasks': 183, 'arms': scores, 'pairs': pairs, 'stratified': strata,
               'quality_floor_passed': valid,
               'content_screen_passed': valid and beats('prose_prior', 'generic_search') and beats('prose_prior', 'initial_only', False),
               'egab_screen_passed': valid and beats('egab_prior', 'prose_prior') and beats('egab_prior', 'generic_search') and beats('egab_prior', 'initial_only', False),
               'unique_new_searches': len(list((ROOT / 'runs').glob('*/*/search/sources.json'))),
               'new_model_calls': sum(m['model_calls'] for m in scores.values()),
               'host': socket.gethostname(), 'slurm_job_id': os.environ.get('SLURM_JOB_ID'),
               'limitations': manifest['limitations']}
    pilot.write(ROOT / 'summary.json', summary)
    pilot.write(ROOT / 'discordant.json', discordant)
    print(json.dumps(summary), flush=True)


class RelayHandler(relay_base.Handler):
    def forward(self):
        if self.path != '/search':
            return super().forward()
        if self.client_address[0] != socket.gethostbyname('nv-h100-022'):
            self.send_error(403)
            return
        length = int(self.headers.get('Content-Length', 0))
        if self.command != 'POST' or not 0 < length <= 10000:
            self.send_error(400)
            return
        body = self.rfile.read(length)
        opener = build_opener(ProxyHandler({'https': 'http://127.0.0.1:24889'}))
        request = Request('https://google.serper.dev/search', data=body, headers={
            'X-API-KEY': os.environ['SERPER_API_KEY'], 'Content-Type': 'application/json'})
        try:
            response = opener.open(request, timeout=45)
        except HTTPError as exc:
            response = exc
        except OSError:
            self.send_error(502)
            return
        with response:
            result = response.read(2000001)
            self.send_response(response.status)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(result)))
            self.end_headers()
            self.wfile.write(result)

    do_GET = do_POST = forward


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--prepare', action='store_true')
    parser.add_argument('--relay', action='store_true')
    args = parser.parse_args()
    manifest = prepare()
    if args.prepare:
        return
    if args.relay:
        assert socket.gethostname().split('.')[0] == 'login01' and os.environ.get('SERPER_API_KEY')
        server = relay_base.ThreadingHTTPServer((socket.gethostbyname('login01'), 0), RelayHandler)
        pilot.write(ROOT / 'relay.json', {'url': f'http://{server.server_address[0]}:{server.server_address[1]}', 'pid': os.getpid()})
        signal.alarm(7200)
        server.serve_forever()
        return
    assert socket.gethostname().split('.')[0] == 'nv-h100-022' and os.environ.get('SLURM_JOB_ID')
    assert os.environ.get('WESTLAKEHPC_API_KEY')
    relay_url = read(ROOT / 'relay.json')['url']
    pilot.write(ROOT / 'runtime.json', {'host': socket.gethostname(), 'slurm_job_id': os.environ['SLURM_JOB_ID'],
                                       'relay_url': relay_url, 'manifest_sha256': pilot.sha(ROOT / 'manifest.json')})
    pool = ThreadPoolExecutor(max_workers=3)
    futures = [pool.submit(run_block, i, task, manifest, relay_url) for i, task in enumerate(manifest['tasks'])]
    try:
        for n, future in enumerate(as_completed(futures), 1):
            future.result()
            pilot.write(ROOT / 'progress.json', {'completed_blocks': n, 'expected_blocks': 183,
                                                 'slurm_job_id': os.environ['SLURM_JOB_ID']})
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
